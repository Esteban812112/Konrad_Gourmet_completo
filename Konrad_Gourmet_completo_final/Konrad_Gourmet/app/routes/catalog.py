"""Catálogo de solo lectura para las listas desplegables (categoría → producto, marca).

Lo consultan quienes lo necesitan para formularios y filtros: Jefe de cocina (solicitudes) y
Auxiliar de compras (filtros de la consulta de solicitudes). Crear o editar es del administrador (/menu/api/*).
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.core.auth import require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.serializers import brand_dict, category_dict, ingredient_dict
from app.services.menu_service import MenuService

router = APIRouter(prefix="/api/catalog", tags=["Catálogo"])

_LECTORES = perm.CATALOGO_LEER


@router.get("/categories")
def categories(user: User = Depends(require_roles(*_LECTORES)), db: Session = Depends(get_db)):
    return [category_dict(c) for c in MenuService(db).list_categories()]


@router.get("/ingredients")
def ingredients(category_id: int | None = None, user: User = Depends(require_roles(*_LECTORES)),
                db: Session = Depends(get_db)):
    """Productos; con `category_id` devuelve solo los de esa categoría (lista dependiente)."""
    return [ingredient_dict(i) for i in MenuService(db).list_ingredients(category_id)]


@router.get("/brands")
def brands(user: User = Depends(require_roles(*_LECTORES)), db: Session = Depends(get_db)):
    return [brand_dict(b) for b in MenuService(db).list_brands()]
