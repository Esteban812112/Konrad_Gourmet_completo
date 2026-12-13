from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.utils import utcnow
from app.models.enums import FaltanteMotivo


class InventoryItem(Base):
    """Stock de un ingrediente en una sucursal; reference_qty es la base del umbral de alarma."""

    __tablename__ = "inventory_items"
    __table_args__ = (UniqueConstraint("branch_id", "ingredient_id", name="uq_inventory_branch_ingredient"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), nullable=False, index=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id"), nullable=False)
    current_qty: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=0)
    reference_qty: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=0)

    ingredient = relationship("Ingredient")


class Alarm(Base):
    __tablename__ = "alarms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), nullable=False, index=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id"), nullable=False)
    message: Mapped[str] = mapped_column(String(255), nullable=False)
    is_resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    ingredient = relationship("Ingredient")


class InventoryShortage(Base):
    """Faltante persistente detectado en el descuento diario (para que el jefe de cocina lo consulte después)."""

    __tablename__ = "inventory_shortages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), nullable=False, index=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id"), nullable=False, index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"), nullable=True)
    # Cantidad que no pudo descontarse, en la unidad base del ingrediente.
    missing_qty: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    reason: Mapped[str] = mapped_column(String(30), nullable=False, default=FaltanteMotivo.STOCK_INSUFICIENTE)
    is_resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    ingredient = relationship("Ingredient")
