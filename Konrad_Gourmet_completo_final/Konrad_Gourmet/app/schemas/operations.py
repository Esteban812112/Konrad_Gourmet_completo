from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class OrderItemIn(BaseModel):
    dish_id: int
    quantity: int = Field(gt=0)


class OrderCreate(BaseModel):
    items: list[OrderItemIn] = Field(min_length=1)
    table_label: str = Field(min_length=1, max_length=30)  # mesa obligatoria
    branch_id: Optional[int] = None  # solo lo usa el administrador


class OrderStatusUpdate(BaseModel):
    status: str = Field(pattern="^(PREPARADO|VENDIDO|CANCELADO)$")


class RequestItemIn(BaseModel):
    ingredient_id: int
    quantity: Decimal = Field(gt=0)
    brand_id: Optional[int] = None  # marca opcional
    # Unidad en la que se expresa la cantidad; si se omite se usa la unidad base del producto.
    unit: Optional[str] = Field(default=None, max_length=30)


class FoodRequestCreate(BaseModel):
    items: list[RequestItemIn] = Field(min_length=1)
    notes: Optional[str] = Field(default=None, max_length=255)
    branch_id: Optional[int] = None


class StockSet(BaseModel):
    ingredient_id: int
    current_qty: Decimal = Field(ge=0)
    reference_qty: Optional[Decimal] = Field(default=None, gt=0)
    branch_id: Optional[int] = None


class QuotationCreate(BaseModel):
    request_ids: list[int] = Field(min_length=1)
    supplier_id: int
    deadline: date  # fecha máxima de plazo para cotizar (obligatoria)
    request_item_ids: Optional[list[int]] = None  # cotizar solo algunas líneas (por defecto, todas)


class PriceIn(BaseModel):
    item_id: int
    offered_unit_price: Decimal = Field(gt=0)


class QuotationValidate(BaseModel):
    prices: list[PriceIn] = Field(min_length=1)


class PurchaseOrderCreate(BaseModel):
    quotation_id: int


class ParameterUpdate(BaseModel):
    value: str = Field(min_length=1, max_length=255)


class BranchCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    address: Optional[str] = Field(default=None, max_length=255)


class SupplierCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
