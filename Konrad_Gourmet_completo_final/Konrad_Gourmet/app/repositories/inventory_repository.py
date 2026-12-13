from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.enums import PedidoEstado
from app.models.inventory import Alarm, InventoryItem, InventoryShortage
from app.models.order import Order, OrderItem, OrderItemIngredient
from app.models.user import User


class InventoryRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_item(self, branch_id: int, ingredient_id: int) -> InventoryItem | None:
        return self.db.scalar(
            select(InventoryItem).where(
                InventoryItem.branch_id == branch_id, InventoryItem.ingredient_id == ingredient_id
            )
        )

    def add_item(self, item: InventoryItem) -> InventoryItem:
        self.db.add(item)
        self.db.flush()
        return item

    def list_items(self, branch_id: int | None = None) -> list[InventoryItem]:
        query = select(InventoryItem).options(joinedload(InventoryItem.ingredient)).order_by(InventoryItem.id)
        if branch_id is not None:
            query = query.where(InventoryItem.branch_id == branch_id)
        return list(self.db.scalars(query).all())

    def pending_orders(self, branch_id: int | None = None, up_to=None) -> list[Order]:
        """Pedidos que ya consumieron ingredientes (PREPARADO/VENDIDO) y aún no se descuentan."""
        query = (
            select(Order)
            .options(
                joinedload(Order.items).joinedload(OrderItem.ingredients).joinedload(OrderItemIngredient.ingredient),
                joinedload(Order.items).joinedload(OrderItem.dish),
            )
            .where(Order.processed_at.is_(None), Order.status.in_(PedidoEstado.CONSUMEN_INVENTARIO))
            .order_by(Order.id)
        )
        if branch_id is not None:
            query = query.where(Order.branch_id == branch_id)
        if up_to is not None:
            query = query.where(Order.created_at <= up_to)
        return list(self.db.scalars(query).unique().all())

    def open_alarm(self, branch_id: int, ingredient_id: int) -> Alarm | None:
        return self.db.scalar(
            select(Alarm).where(
                Alarm.branch_id == branch_id, Alarm.ingredient_id == ingredient_id, Alarm.is_resolved.is_(False)
            )
        )

    def add_alarm(self, alarm: Alarm) -> Alarm:
        self.db.add(alarm)
        self.db.flush()
        return alarm

    def list_alarms(self, branch_id: int | None = None, only_open: bool = True) -> list[Alarm]:
        query = select(Alarm).options(joinedload(Alarm.ingredient)).order_by(Alarm.id.desc())
        if branch_id is not None:
            query = query.where(Alarm.branch_id == branch_id)
        if only_open:
            query = query.where(Alarm.is_resolved.is_(False))
        return list(self.db.scalars(query).all())

    def count_open_alarms(self, branch_id: int | None = None) -> int:
        query = select(func.count()).select_from(Alarm).where(Alarm.is_resolved.is_(False))
        if branch_id is not None:
            query = query.where(Alarm.branch_id == branch_id)
        return int(self.db.scalar(query) or 0)

    def kitchen_chiefs(self, branch_id: int) -> list[User]:
        return list(
            self.db.scalars(
                select(User).where(User.role == "jefe_cocina", User.is_active.is_(True), User.branch_id == branch_id)
            ).all()
        )

    def branch_ids_with_pending_orders(self) -> list[int]:
        return list(self.db.scalars(select(Order.branch_id)
            .where(Order.processed_at.is_(None), Order.status.in_(PedidoEstado.CONSUMEN_INVENTARIO)).distinct()).all())

    # --- faltantes persistentes ---
    def add_shortage(self, shortage: InventoryShortage) -> InventoryShortage:
        self.db.add(shortage)
        self.db.flush()
        return shortage

    def list_shortages(self, branch_id: int | None = None, only_open: bool = True) -> list[InventoryShortage]:
        query = select(InventoryShortage).options(joinedload(InventoryShortage.ingredient)).order_by(
            InventoryShortage.id.desc())
        if branch_id is not None:
            query = query.where(InventoryShortage.branch_id == branch_id)
        if only_open:
            query = query.where(InventoryShortage.is_resolved.is_(False))
        return list(self.db.scalars(query).all())

    def open_shortages(self, branch_id: int, ingredient_id: int) -> list[InventoryShortage]:
        return list(self.db.scalars(select(InventoryShortage).where(
            InventoryShortage.branch_id == branch_id, InventoryShortage.ingredient_id == ingredient_id,
            InventoryShortage.is_resolved.is_(False))).all())
