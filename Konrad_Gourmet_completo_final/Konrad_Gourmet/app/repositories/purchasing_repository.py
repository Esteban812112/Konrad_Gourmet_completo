from datetime import date, datetime, time, timedelta

from sqlalchemy import exists, select
from sqlalchemy.orm import Session, joinedload

from app.models.food_request import FoodRequest, FoodRequestItem
from app.models.enums import CotizacionEstado
from app.models.purchasing import PurchaseOrder, Quotation, QuotationItem, Supplier, quotation_item_sources
from app.core.utils import inicio_del_dia_utc


class PurchasingRepository:
    """Solicitudes, proveedores, cotizaciones y órdenes de compra."""

    def __init__(self, db: Session):
        self.db = db

    # --- solicitudes ---
    def add_request(self, request: FoodRequest) -> FoodRequest:
        self.db.add(request)
        self.db.flush()
        return request

    def get_requests(self, ids: list[int]) -> list[FoodRequest]:
        return list(
            self.db.scalars(
                select(FoodRequest)
                .options(
                    joinedload(FoodRequest.items).joinedload(FoodRequestItem.ingredient),
                    joinedload(FoodRequest.items).joinedload(FoodRequestItem.brand),
                )
                .where(FoodRequest.id.in_(ids))
            ).unique().all()
        )

    def get_request(self, request_id: int) -> FoodRequest | None:
        found = self.get_requests([request_id])
        return found[0] if found else None

    def list_requests(
        self, branch_id: int | None = None, status: str | None = None, *,
        date_from: date | None = None, date_to: date | None = None,
        ingredient_id: int | None = None, brand_id: int | None = None,
    ) -> list[FoodRequest]:
        """Consulta del auxiliar de compras: rango de fechas, producto, marca y estado (req. 5)."""
        query = (
            select(FoodRequest)
            .options(
                joinedload(FoodRequest.items).joinedload(FoodRequestItem.ingredient),
                joinedload(FoodRequest.items).joinedload(FoodRequestItem.brand),
            )
            .order_by(FoodRequest.id.desc())
        )
        if branch_id is not None:
            query = query.where(FoodRequest.branch_id == branch_id)
        if status:
            query = query.where(FoodRequest.status == status)
        if date_from is not None:
            query = query.where(FoodRequest.created_at >= inicio_del_dia_utc(date_from))
        if date_to is not None:  # el día final es inclusivo
            query = query.where(FoodRequest.created_at < inicio_del_dia_utc(date_to + timedelta(days=1)))
        if ingredient_id is not None or brand_id is not None:
            condiciones = [FoodRequestItem.request_id == FoodRequest.id]
            if ingredient_id is not None:
                condiciones.append(FoodRequestItem.ingredient_id == ingredient_id)
            if brand_id is not None:
                condiciones.append(FoodRequestItem.brand_id == brand_id)
            query = query.where(exists().where(*condiciones))
        return list(self.db.scalars(query).unique().all())

    # --- proveedores ---
    def get_supplier(self, supplier_id: int) -> Supplier | None:
        return self.db.get(Supplier, supplier_id)

    def get_supplier_by_name(self, name: str) -> Supplier | None:
        return self.db.scalar(select(Supplier).where(Supplier.name == name))

    def add_supplier(self, supplier: Supplier) -> Supplier:
        self.db.add(supplier)
        self.db.flush()
        return supplier

    def list_suppliers(self) -> list[Supplier]:
        return list(self.db.scalars(select(Supplier).order_by(Supplier.name)).all())

    # --- cotizaciones ---
    def add_quotation(self, quotation: Quotation) -> Quotation:
        self.db.add(quotation)
        self.db.flush()
        return quotation

    def get_quotation(self, quotation_id: int) -> Quotation | None:
        return (
            self.db.scalars(
                select(Quotation)
                .options(
                    joinedload(Quotation.items).joinedload(QuotationItem.ingredient),
                    joinedload(Quotation.items).joinedload(QuotationItem.brand),
                    joinedload(Quotation.items).joinedload(QuotationItem.request_items).joinedload(FoodRequestItem.request),
                    joinedload(Quotation.supplier),
                    joinedload(Quotation.requests),
                )
                .where(Quotation.id == quotation_id)
            )
            .unique()
            .first()
        )

    def list_quotations(self, status: str | None = None) -> list[Quotation]:
        query = (
            select(Quotation)
            .options(joinedload(Quotation.items).joinedload(QuotationItem.ingredient),
                     joinedload(Quotation.items).joinedload(QuotationItem.brand), joinedload(Quotation.supplier))
            .order_by(Quotation.id.desc())
        )
        if status:
            query = query.where(Quotation.status == status)
        return list(self.db.scalars(query).unique().all())

    def quoted_request_item_ids(self, request_item_ids: list[int]) -> set[int]:
        """Líneas de solicitud que ya están cubiertas por al menos una cotización (de cualquier proveedor)."""
        if not request_item_ids:
            return set()
        return set(self.db.scalars(
            select(quotation_item_sources.c.food_request_item_id)
            .where(quotation_item_sources.c.food_request_item_id.in_(request_item_ids))
        ).all())

    def find_open_duplicate(self, supplier_id: int, request_item_ids: set[int]) -> Quotation | None:
        """Cotización ENVIADA (aún sin validar) del mismo proveedor que cubre exactamente las mismas líneas."""
        abiertas = self.db.scalars(
            select(Quotation).options(joinedload(Quotation.items).joinedload(QuotationItem.request_items))
            .where(Quotation.supplier_id == supplier_id, Quotation.status == CotizacionEstado.ENVIADA)
        ).unique().all()
        for q in abiertas:
            if {r.id for i in q.items for r in i.request_items} == request_item_ids:
                return q
        return None

    # --- órdenes de compra ---
    def get_purchase_order_by_quotation(self, quotation_id: int) -> PurchaseOrder | None:
        return self.db.scalar(select(PurchaseOrder).where(PurchaseOrder.quotation_id == quotation_id))

    def add_purchase_order(self, order: PurchaseOrder) -> PurchaseOrder:
        self.db.add(order)
        self.db.flush()
        return order

    def list_purchase_orders(self) -> list[PurchaseOrder]:
        return list(self.db.scalars(select(PurchaseOrder).order_by(PurchaseOrder.id.desc())).all())
