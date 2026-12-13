from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.utils import utcnow
from app.decorators import auditar, registrar_errores
from app.decorators.errores import _persistir_error
from app.services.solicitud_service import recalcular_total_sugerido
from app.integrations.ministerio import PrecioNoDisponible, PrecioSugeridoProvider, get_precio_provider
from app.models.enums import CotizacionEstado
from app.models.purchasing import Quotation
from app.repositories.purchasing_repository import PurchasingRepository
from app.services.parameter_service import ParameterService

_GRAVEDAD = {CotizacionEstado.OPCIONADA: 0, CotizacionEstado.SOSPECHOSA: 1, CotizacionEstado.RECHAZADA: 2}


def clasificar_precio(ofrecido: Decimal, estandar: Decimal, rechazo_pct: Decimal, sospechosa_pct: Decimal) -> str:
    """Regla del requerimiento 6.

    - ofrecido > estándar × (1 + rechazo%)      → RECHAZADA  (por defecto, más del 25 % por encima)
    - ofrecido < estándar × (1 − sospechosa%)    → SOSPECHOSA (por defecto, más del 50 % por debajo)
    - cualquier otro caso                        → OPCIONADA
    """
    if ofrecido > estandar * (1 + rechazo_pct / 100):
        return CotizacionEstado.RECHAZADA
    if ofrecido < estandar * (1 - sospechosa_pct / 100):
        return CotizacionEstado.SOSPECHOSA
    return CotizacionEstado.OPCIONADA


class CotizacionService:
    """Validación de cotizaciones del Director de compras (requerimiento 6)."""

    def __init__(self, db: Session, provider: PrecioSugeridoProvider | None = None):
        self.db = db
        self.repository = PurchasingRepository(db)
        self.parametros = ParameterService(db)
        self.provider = provider or get_precio_provider()

    def list_quotations(self, status: str | None = None) -> list[Quotation]:
        return self.repository.list_quotations(status)

    def get_quotation(self, quotation_id: int) -> Quotation:
        quotation = self.repository.get_quotation(quotation_id)
        if not quotation:
            raise ValueError("La cotización no existe.")
        return quotation

    @registrar_errores
    @auditar("VALIDAR_COTIZACION", "Cotizacion", detalle=lambda q: f"cotizacion_id={q.id}, estado={q.status}")
    def validate_quotation(
        self, quotation_id: int, prices: dict[int, Decimal], *, actor_id: int | None = None
    ) -> Quotation:
        """`prices` mapea id de línea de cotización → valor unitario ofrecido por el proveedor."""
        quotation = self.get_quotation(quotation_id)
        if quotation.status != CotizacionEstado.ENVIADA:
            raise ValueError(f"La cotización ya fue validada (estado {quotation.status}).")
        ids = {i.id for i in quotation.items}
        if set(prices) != ids:
            raise ValueError("Debes informar el valor ofrecido de todas las líneas de la cotización.")

        rechazo = self.parametros.get_decimal("rechazo_sobreprecio")
        sospechosa = self.parametros.get_decimal("sospechosa_descuento")

        # 1) Todos los precios ofrecidos deben ser válidos y todos los precios estándar deben existir ANTES de
        #    clasificar nada: nunca se inventa un precio y la validación es todo o nada.
        for item in quotation.items:
            if Decimal(str(prices[item.id])) <= 0:
                raise ValueError("Los valores ofrecidos deben ser mayores que cero.")
        estandar: dict[int, Decimal] = {}
        for item in quotation.items:
            if item.standard_unit_price is not None:
                estandar[item.id] = Decimal(str(item.standard_unit_price))
                continue
            try:
                estandar[item.id] = Decimal(str(self.provider.obtener_precio(item.ingredient.name, item.ingredient.unit)))
            except PrecioNoDisponible as exc:
                # La consulta fallida queda registrada (ErrorLog) y se puede reintentar cuando el servicio vuelva.
                _persistir_error(self, "CotizacionService.precio_ministerio", exc)
                raise ValueError(
                    f"No hay precio estándar del Ministerio para «{item.ingredient.name}»; reintenta más tarde."
                ) from None

        # 2) Estado por producto y estado general = el más grave (RECHAZADA > SOSPECHOSA > OPCIONADA).
        #    Supuesto del proyecto: el porcentaje se aplica a cada producto, no al total de la cotización.
        peor = CotizacionEstado.OPCIONADA
        for item in quotation.items:
            ofrecido = Decimal(str(prices[item.id]))
            item.standard_unit_price = estandar[item.id]
            item.offered_unit_price = ofrecido
            item.status = clasificar_precio(ofrecido, estandar[item.id], rechazo, sospechosa)
            if _GRAVEDAD[item.status] > _GRAVEDAD[peor]:
                peor = item.status
            for origen in item.request_items:   # el precio estándar también queda en la línea solicitada
                if origen.standard_unit_price is None:
                    origen.standard_unit_price = estandar[item.id]
        for solicitud in {o.request for i in quotation.items for o in i.request_items}:
            recalcular_total_sugerido(solicitud)
        quotation.status = peor
        quotation.validated_at = utcnow()
        quotation.validated_by = actor_id
        self.db.commit()
        return quotation
