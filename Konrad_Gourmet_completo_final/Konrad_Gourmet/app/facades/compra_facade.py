from collections import OrderedDict
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logger import get_logger
from app.core.utils import hoy_local, utcnow
from app.decorators import auditar, registrar_errores
from app.factories.notificador import NotificadorFactory
from app.integrations.ministerio import PrecioNoDisponible, PrecioSugeridoProvider, get_precio_provider
from app.models.enums import CotizacionEstado, EnvioEstado, SolicitudEstado
from app.models.purchasing import Quotation, QuotationItem
from app.models.system_log import EmailLog
from app.repositories.purchasing_repository import PurchasingRepository
from app.services.pdf_service import PdfService
from app.services.solicitud_service import recalcular_total_sugerido

_ESTADOS_COTIZABLES = (SolicitudEstado.PENDIENTE, SolicitudEstado.EN_TRAMITE)


class CompraFacade:
    """Orquesta la generación de la solicitud de cotización (requerimiento 5, patrón Facade)."""

    def __init__(self, db: Session, provider: PrecioSugeridoProvider | None = None, pdf: PdfService | None = None):
        self.db = db
        self.repository = PurchasingRepository(db)
        self.provider = provider or get_precio_provider()
        self.pdf = pdf or PdfService()

    @registrar_errores
    @auditar("GENERAR_COTIZACION", "Cotizacion")
    def generar_solicitud_cotizacion(
        self, *, request_ids: list[int], supplier_id: int, deadline: date,
        request_item_ids: list[int] | None = None, actor_id: int | None = None,
    ) -> Quotation:
        """`deadline` es la fecha máxima de plazo que el auxiliar da al proveedor para cotizar.

        Una solicitud puede cotizarse con varios proveedores (cada uno es una cotización distinta) mientras
        siga PENDIENTE o EN_TRAMITE. `request_item_ids` permite cotizar solo algunas de sus líneas.
        """
        ids = sorted(set(request_ids))
        if not ids:
            raise ValueError("Selecciona al menos una solicitud.")
        if deadline is None:
            raise ValueError("Indica la fecha máxima de plazo para la cotización.")
        if deadline < hoy_local():
            raise ValueError("La fecha máxima de plazo no puede estar en el pasado.")
        supplier = self.repository.get_supplier(supplier_id)
        if not supplier or not supplier.is_active:
            raise ValueError("El proveedor no existe o está inactivo.")
        requests = self.repository.get_requests(ids)
        if len(requests) != len(ids):
            raise ValueError("Alguna de las solicitudes no existe.")
        if any(r.status not in _ESTADOS_COTIZABLES for r in requests):
            raise ValueError("Solo se pueden cotizar solicitudes en estado PENDIENTE o EN_TRAMITE.")

        lineas = [item for r in requests for item in r.items]
        if request_item_ids is not None:
            elegidas = set(request_item_ids)
            if not elegidas or not elegidas <= {i.id for i in lineas}:
                raise ValueError("Las líneas indicadas no pertenecen a las solicitudes seleccionadas.")
            lineas = [i for i in lineas if i.id in elegidas]
        if not lineas:
            raise ValueError("Las solicitudes no tienen productos para cotizar.")
        if self.repository.find_open_duplicate(supplier.id, {i.id for i in lineas}):
            raise ValueError("Ya existe una cotización pendiente de respuesta de este proveedor con las mismas líneas.")

        # Paso 1: crear la cotización (ENVIADA). Se consolida por (producto, marca): productos con marcas
        # distintas —o con y sin marca— van en líneas separadas y cada línea recuerda de qué solicitudes viene.
        grupos: "OrderedDict[tuple[int, int | None], list]" = OrderedDict()
        for item in lineas:
            grupos.setdefault((item.ingredient_id, item.brand_id), []).append(item)
        quotation = Quotation(supplier_id=supplier.id, created_by=actor_id, status=CotizacionEstado.ENVIADA,
                              deadline=deadline, email_status=EnvioEstado.PENDIENTE)
        quotation.supplier = supplier
        quotation.requests = requests
        for (ingredient_id, brand_id), fuentes in grupos.items():
            linea = QuotationItem(ingredient_id=ingredient_id, brand_id=brand_id,
                                  quantity=sum((Decimal(str(f.quantity)) for f in fuentes), Decimal(0)))
            linea.ingredient = fuentes[0].ingredient
            linea.brand = fuentes[0].brand
            linea.request_items = list(fuentes)
            quotation.items.append(linea)
        self.repository.add_quotation(quotation)

        # Paso 2: PDF
        quotation.pdf_path = self.pdf.generar_cotizacion(quotation)

        # Paso 4: precio estándar del Ministerio (si no responde, se reintenta al validar).
        # Se guarda en la línea de cotización y en cada línea de solicitud, y se recalcula el total sugerido.
        precios: dict[int, Decimal | None] = {}
        for r in requests:
            for item in r.items:
                if item.ingredient_id not in precios:
                    precios[item.ingredient_id] = self._precio(item.ingredient)
                if precios[item.ingredient_id] is not None:
                    item.standard_unit_price = precios[item.ingredient_id]
            recalcular_total_sugerido(r)
        for linea in quotation.items:
            linea.standard_unit_price = precios.get(linea.ingredient_id)

        # Paso 5: una solicitud pasa a EN_TRAMITE cuando CADA una de sus líneas tiene al menos una cotización
        self.db.flush()
        cubiertas = self.repository.quoted_request_item_ids([i.id for r in requests for i in r.items])
        for r in requests:
            if r.status == SolicitudEstado.PENDIENTE and r.items and all(i.id in cubiertas for i in r.items):
                r.status = SolicitudEstado.EN_TRAMITE
        self.db.commit()

        # Paso 3: correo al proveedor, ya con la cotización persistida (un fallo de correo no la revierte)
        self._enviar_correo(quotation, supplier, deadline)
        return quotation

    def _precio(self, ingredient) -> Decimal | None:
        try:
            return self.provider.obtener_precio(ingredient.name, ingredient.unit)
        except PrecioNoDisponible as exc:
            get_logger().warning("Sin precio estándar para %s: %s", ingredient.name, exc)
            return None

    def _enviar_correo(self, quotation: Quotation, supplier, deadline: date) -> None:
        lineas = "\n".join(
            f"- {i.ingredient.name} | Marca: {i.brand.name if i.brand else 'Sin marca'} | "
            f"{i.quantity:g} {i.ingredient.unit}" for i in quotation.items)
        mensaje = (f"Solicitud de cotización N.º {quotation.id} de Konrad Gourmet.\n\n{lineas}\n\n"
                   f"Fecha máxima para responder: {deadline:%Y-%m-%d}.\n"
                   "Adjuntamos el detalle en PDF. Agradecemos su valor unitario por producto.")
        asunto = f"Solicitud de cotización #{quotation.id}"
        error = None
        try:
            entregado = NotificadorFactory.crear("correo", self.db).enviar(
                supplier.email, mensaje, asunto=asunto, adjunto=quotation.pdf_path)
            if not entregado:
                registro = self.db.scalars(
                    select(EmailLog).where(EmailLog.to_address == supplier.email, EmailLog.subject == asunto)
                    .order_by(EmailLog.id.desc())).first()
                error = (registro.error if registro and registro.error else "No se pudo entregar el correo.")[:255]
        except Exception as exc:   # el correo nunca revierte la cotización, pero el fallo queda registrado
            entregado, error = False, str(exc)[:255]
            get_logger().exception("Error enviando la cotización %s", quotation.id)
        quotation.email_status = EnvioEstado.ENVIADO if entregado else EnvioEstado.FALLIDO
        quotation.email_error = None if entregado else error
        quotation.email_sent_at = utcnow() if entregado else None
        self.db.commit()
