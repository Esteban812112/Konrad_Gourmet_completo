from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.utils import utcnow
from app.models.enums import CotizacionEstado, EnvioEstado, OrdenCompraEstado

quotation_requests = Table(
    "quotation_requests",
    Base.metadata,
    Column("quotation_id", ForeignKey("quotations.id"), primary_key=True),
    Column("request_id", ForeignKey("food_requests.id"), primary_key=True),
)

# Qué líneas de solicitud cubre cada línea de cotización (una línea de cotización puede consolidar
# varias líneas de solicitud del mismo producto y marca).
quotation_item_sources = Table(
    "quotation_item_sources",
    Base.metadata,
    Column("quotation_item_id", ForeignKey("quotation_items.id"), primary_key=True),
    Column("food_request_item_id", ForeignKey("food_request_items.id"), primary_key=True),
)


class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(160), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Quotation(Base):
    __tablename__ = "quotations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=CotizacionEstado.ENVIADA, index=True)
    pdf_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)  # fecha máxima de plazo (req. 5)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    validated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    # Resultado persistido del envío por correo (PENDIENTE / ENVIADO / FALLIDO), independiente del estado de la cotización.
    email_status: Mapped[str] = mapped_column(String(20), nullable=False, default=EnvioEstado.PENDIENTE)
    email_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    supplier = relationship("Supplier")
    items = relationship("QuotationItem", back_populates="quotation", cascade="all, delete-orphan")
    requests = relationship("FoodRequest", secondary=quotation_requests)


class QuotationItem(Base):
    __tablename__ = "quotation_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    quotation_id: Mapped[int] = mapped_column(ForeignKey("quotations.id"), nullable=False, index=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id"), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    # Marca solicitada (NULL = sin marca). Productos con marcas distintas van en líneas distintas.
    brand_id: Mapped[int | None] = mapped_column(ForeignKey("brands.id"), nullable=True, index=True)
    standard_unit_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    offered_unit_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    status: Mapped[str | None] = mapped_column(String(20), nullable=True)

    quotation = relationship("Quotation", back_populates="items")
    ingredient = relationship("Ingredient")
    brand = relationship("Brand")
    request_items = relationship("FoodRequestItem", secondary=quotation_item_sources)


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    quotation_id: Mapped[int] = mapped_column(ForeignKey("quotations.id"), unique=True, nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=OrdenCompraEstado.EMITIDA)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    quotation = relationship("Quotation")
