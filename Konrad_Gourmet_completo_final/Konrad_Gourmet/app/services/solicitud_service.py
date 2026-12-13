from collections import OrderedDict
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.logger import get_logger
from app.core.units import convertir
from app.core.utils import utcnow
from app.decorators import auditar, registrar_errores
from app.factories.notificador import Notificador, NotificadorFactory
from app.models.branch import Branch
from app.models.food_request import FoodRequest, FoodRequestItem
from app.models.user import User
from app.repositories.menu_repository import MenuRepository
from app.repositories.purchasing_repository import PurchasingRepository


def recalcular_total_sugerido(request: FoodRequest) -> Decimal | None:
    """Total sugerido = Σ cantidad × precio estándar unitario de cada línea.

    Solo se fija cuando TODAS las líneas tienen precio del Ministerio; si falta alguno queda en NULL
    (no se muestra un total parcial como si fuera completo) y se recalcula al reintentar la consulta.
    """
    if request.items and all(i.standard_unit_price is not None for i in request.items):
        request.suggested_total = sum(
            (Decimal(str(i.standard_unit_price)) * Decimal(str(i.quantity)) for i in request.items), Decimal(0)
        ).quantize(Decimal("0.01"))
        request.suggested_total_at = utcnow()
    else:
        request.suggested_total = None
    return request.suggested_total


class SolicitudService:
    """Solicitud de alimentos del Jefe de cocina (requerimiento 3)."""

    def __init__(self, db: Session, notificador: Notificador | None = None):
        self.db = db
        self.repository = PurchasingRepository(db)
        self.menu = MenuRepository(db)
        self._notificador = notificador

    @registrar_errores
    @auditar("CREAR_SOLICITUD", "Solicitud")
    def create_request(
        self, *, branch_id: int, requested_by: int | None, items: list[tuple],
        notes: str | None = None, actor_id: int | None = None,
    ) -> FoodRequest:
        branch = self.db.get(Branch, branch_id)
        if not branch or not branch.is_active:
            raise ValueError("La sucursal no existe o está inactiva.")
        if not items:
            raise ValueError("La solicitud debe tener al menos un ingrediente.")
        # Cada ítem es (producto, cantidad[, marca[, unidad]]). Marca y unidad son opcionales: sin unidad se usa la
        # base del producto. Las solicitudes se guardan SIEMPRE en la unidad base (se convierte aquí).
        cantidades: "OrderedDict[tuple[int, int | None], Decimal]" = OrderedDict()
        for item in items:
            ingredient_id, qty = item[0], Decimal(str(item[1]))
            brand_id = item[2] if len(item) > 2 else None
            unit = ((item[3] if len(item) > 3 else None) or "").strip()
            if qty <= 0:
                raise ValueError("Las cantidades deben ser mayores que cero.")
            ingredient = self.menu.get_ingredient(ingredient_id)
            if not ingredient:
                raise ValueError(f"El ingrediente {ingredient_id} no es válido.")
            if unit:
                try:
                    qty = convertir(qty, unit, ingredient.unit)
                except ValueError:
                    raise ValueError(
                        f"La unidad «{unit}» no es compatible con la unidad base de «{ingredient.name}» "
                        f"({ingredient.unit})."
                    ) from None
            clave = (ingredient_id, brand_id)
            cantidades[clave] = cantidades.get(clave, Decimal(0)) + qty
        request = FoodRequest(branch_id=branch_id, requested_by=requested_by, notes=(notes or None))
        for (ingredient_id, brand_id), qty in cantidades.items():
            if brand_id is not None and not self.menu.get_brand(brand_id):
                raise ValueError(f"La marca {brand_id} no es válida.")
            qty = qty.quantize(Decimal("0.001"))   # precisión de la columna (3 decimales)
            if qty <= 0:
                raise ValueError("La cantidad es demasiado pequeña para la unidad base del producto.")
            request.items.append(FoodRequestItem(ingredient_id=ingredient_id, quantity=qty, brand_id=brand_id))
        self.repository.add_request(request)
        self.db.commit()
        # La solicitud ya quedó registrada en PENDIENTE: avisamos al solicitante (req. 3).
        self._notificar_registro(request)
        return request

    def _notificar_registro(self, request: FoodRequest) -> None:
        """Correo de confirmación al solicitante; un fallo de notificación nunca revierte la solicitud."""
        try:
            solicitante = self.db.get(User, request.requested_by) if request.requested_by else None
            if not solicitante or not solicitante.email:
                return
            lineas = []
            for item in request.items:
                marca = f" · marca {item.brand.name}" if item.brand else ""
                lineas.append(f"- {Decimal(str(item.quantity)).normalize():f} {item.ingredient.unit} de {item.ingredient.name}{marca}")
            mensaje = (
                f"Hola {solicitante.full_name},\n\n"
                f"Tu solicitud de alimentos N.º {request.id} fue registrada correctamente y quedó en estado "
                f"{request.status}.\n"
                f"Sucursal: {request.branch.name}\n"
                f"Productos solicitados:\n" + "\n".join(lineas)
                + (f"\n\nNotas: {request.notes}" if request.notes else "")
                + "\n\nCompras la revisará para cotizarla. Te avisaremos de los cambios.\n\nKonrad Gourmet"
            )
            notificador = self._notificador or NotificadorFactory.crear("correo", self.db)
            notificador.enviar(solicitante.email, mensaje, asunto=f"Solicitud N.º {request.id} registrada (PENDIENTE)")
        except Exception:
            get_logger().exception("No se pudo enviar la confirmación de la solicitud %s", request.id)

    def list_requests(
        self, branch_id: int | None = None, status: str | None = None, *,
        date_from: date | None = None, date_to: date | None = None,
        ingredient_id: int | None = None, brand_id: int | None = None,
    ) -> list[FoodRequest]:
        if date_from and date_to and date_from > date_to:
            raise ValueError("La fecha inicial no puede ser posterior a la final.")
        return self.repository.list_requests(
            branch_id, status, date_from=date_from, date_to=date_to,
            ingredient_id=ingredient_id, brand_id=brand_id,
        )

    def get_request(self, request_id: int) -> FoodRequest:
        request = self.repository.get_request(request_id)
        if not request:
            raise ValueError("La solicitud no existe.")
        return request

    def get_status(self, request_id: int) -> str:
        request = self.repository.get_request(request_id)
        if not request:
            raise ValueError("La solicitud no existe.")
        return request.status
