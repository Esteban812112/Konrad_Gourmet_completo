from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.order import Order, OrderItem


class OrderRepository:
    def __init__(self, db: Session):
        self.db = db

    def add(self, order: Order) -> Order:
        self.db.add(order)
        self.db.flush()
        return order

    def get(self, order_id: int) -> Order | None:
        return self.db.get(Order, order_id)

    def list_orders(self, branch_id: int | None = None, limit: int = 100,
                    waiter_id: int | None = None) -> list[Order]:
        query = (
            select(Order)
            .options(joinedload(Order.items).joinedload(OrderItem.dish))
            .order_by(Order.id.desc())
            .limit(limit)
        )
        if branch_id is not None:
            query = query.where(Order.branch_id == branch_id)
        if waiter_id is not None:
            query = query.where(Order.waiter_id == waiter_id)
        return list(self.db.scalars(query).unique().all())
