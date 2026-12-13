from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.decorators import auditar, registrar_errores
from app.models.enums import CotizacionEstado
from app.models.purchasing import PurchaseOrder
from app.repositories.purchasing_repository import PurchasingRepository


class OrdenCompraService:
    """Órdenes de compra a partir de cotizaciones OPCIONADAS (requerimiento 7)."""

    def __init__(self, db: Session):
        self.db = db
        self.repository = PurchasingRepository(db)

    @registrar_errores
    @auditar("CREAR_ORDEN_COMPRA", "OrdenCompra")
    def create_from_quotation(self, quotation_id: int, *, actor_id: int | None = None) -> PurchaseOrder:
        quotation = self.repository.get_quotation(quotation_id)
        if not quotation:
            raise ValueError("La cotización no existe.")
        if quotation.status != CotizacionEstado.OPCIONADA:
            raise ValueError("Solo las cotizaciones OPCIONADAS pueden generar una orden de compra.")
        if self.repository.get_purchase_order_by_quotation(quotation_id):
            raise ValueError("Esta cotización ya tiene una orden de compra.")
        if any(i.offered_unit_price is None for i in quotation.items):
            raise ValueError("La cotización tiene líneas sin valor ofrecido.")
        total = sum((Decimal(i.offered_unit_price) * i.quantity for i in quotation.items), Decimal(0))
        order = PurchaseOrder(quotation_id=quotation_id, created_by=actor_id, total=total)
        try:
            self.repository.add_purchase_order(order)
            self.db.commit()
        except IntegrityError:   # otra petición generó la orden al mismo tiempo (quotation_id es único)
            self.db.rollback()
            raise ValueError("Esta cotización ya tiene una orden de compra.") from None
        return order

    def list_orders(self) -> list[PurchaseOrder]:
        return self.repository.list_purchase_orders()
