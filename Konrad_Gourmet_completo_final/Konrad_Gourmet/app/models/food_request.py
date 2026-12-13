from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.utils import utcnow
from app.models.enums import SolicitudEstado


class FoodRequest(Base):
    """Solicitud de alimentos de una sucursal (requerimiento 3)."""

    __tablename__ = "food_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    branch_id: Mapped[int] = mapped_column(ForeignKey("branches.id"), nullable=False, index=True)
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=SolicitudEstado.PENDIENTE, index=True)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    # Σ cantidad × precio estándar unitario de sus líneas (precios sugeridos del Ministerio).
    # NULL = aún no calculado; se recalcula cuando se consultan los precios.
    suggested_total: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    suggested_total_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    items = relationship("FoodRequestItem", back_populates="request", cascade="all, delete-orphan")
    branch = relationship("Branch")
    requester = relationship("User", foreign_keys=[requested_by])


class FoodRequestItem(Base):
    __tablename__ = "food_request_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("food_requests.id"), nullable=False, index=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id"), nullable=False)
    # Siempre en la unidad base del ingrediente (Ingredient.unit).
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    brand_id: Mapped[int | None] = mapped_column(ForeignKey("brands.id"), nullable=True, index=True)
    # Precio estándar unitario del Ministerio para esta línea (NULL si la consulta falló).
    standard_unit_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)

    request = relationship("FoodRequest", back_populates="items")
    ingredient = relationship("Ingredient")
    brand = relationship("Brand")
