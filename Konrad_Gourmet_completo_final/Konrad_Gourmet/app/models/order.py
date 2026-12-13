from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.utils import utcnow
from app.models.enums import PedidoEstado


class Order(Base):
    """Pedido de una sucursal. Ciclo de vida: REGISTRADO → PREPARADO → VENDIDO (o CANCELADO antes de preparar)."""

    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), nullable=False, index=True)
    waiter_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # La mesa es obligatoria al registrar el pedido (el servicio lo valida). En bases anteriores puede ser NULL.
    table_label: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=PedidoEstado.REGISTRADO, index=True)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow, index=True)
    prepared_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sold_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # None = aún no descontado del inventario (descuento diario, A2). Evita el doble descuento.
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)

    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False, index=True)
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    order = relationship("Order", back_populates="items")
    dish = relationship("Dish")
    # Copia de la receta vigente al registrar el pedido: el descuento usa esto, no la receta actual.
    ingredients = relationship("OrderItemIngredient", back_populates="order_item", cascade="all, delete-orphan")


class OrderItemIngredient(Base):
    """Ingrediente y cantidad (por UNA unidad del plato) tal como estaban en la receta al hacer el pedido."""

    __tablename__ = "order_item_ingredients"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_item_id: Mapped[int] = mapped_column(ForeignKey("order_items.id"), nullable=False, index=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id"), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(30), nullable=False)

    order_item = relationship("OrderItem", back_populates="ingredients")
    ingredient = relationship("Ingredient")
