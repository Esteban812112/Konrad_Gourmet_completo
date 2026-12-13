from pydantic import BaseModel, Field
from typing import Optional, List
from decimal import Decimal


class IngredientItem(BaseModel):
    ingredient_id: int
    quantity: Decimal = Field(gt=0)
    # Unidad de la cantidad; si se omite se usa la unidad base del ingrediente.
    unit: Optional[str] = Field(default=None, max_length=30)


class DishCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: Optional[str] = None
    price: Decimal = Field(gt=0)
    category_id: int
    ingredients: List[IngredientItem]
    # Solo lo usa el administrador (el jefe de cocina siempre crea en su sucursal). Obligatorio para el administrador.
    branch_id: Optional[int] = None


class DishUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    price: Optional[Decimal] = Field(default=None, gt=0)
    category_id: Optional[int] = None
    ingredients: Optional[List[IngredientItem]] = None


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: Optional[str] = None


class IngredientCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    unit: str = Field(min_length=1, max_length=30)
    category_id: Optional[int] = None


class BrandCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
