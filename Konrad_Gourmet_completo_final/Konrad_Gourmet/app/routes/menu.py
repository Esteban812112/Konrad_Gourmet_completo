from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.core.auth import ROLES_CON_SUCURSAL, registrar_acceso_denegado, require_roles, visible_branch_id
from app.core.database import get_db
from app.models.dish import Dish
from app.models.user import User
from app.routes._common import bad_request
from app.routes._ui import page_context, templates
from app.schemas.menu import BrandCreate, CategoryCreate, DishCreate, DishUpdate, IngredientCreate
from app.schemas.serializers import brand_dict, category_dict, dish_dict, dish_public_dict, ingredient_dict
from app.services.menu_service import MenuService

router = APIRouter(prefix="/menu", tags=["Menú"])

# Quién puede qué (el administrador siempre puede; ver app/core/permissions.py):
#  - Consultar platos: Jefe de cocina y Mesero, de su sucursal. El mesero recibe una vista sin recetas.
#  - Crear/editar/activar platos: Jefe de cocina, solo en su sucursal.
#  - Categorías, productos y marcas: se consultan para armar recetas (Jefe de cocina); crearlos es del administrador.
leer_menu = require_roles(*perm.MENU_LEER)
gestionar_menu = require_roles(*perm.MENU_GESTIONAR)
leer_recetas = require_roles(*perm.RECETAS_LEER)
administrar_catalogo = require_roles(*perm.CATALOGO_ADMINISTRAR)


def _plato_visible(user: User, dish: Dish) -> bool:
    """El jefe de cocina y el mesero solo ven los platos de su sucursal."""
    return user.role not in ROLES_CON_SUCURSAL or dish.branch_id == user.branch_id


def _vista(user: User, dish: Dish) -> dict:
    return dish_public_dict(dish) if user.role == perm.MESERO else dish_dict(dish)


def _plato_editable(dish_id: int, request: Request, user: User, db: Session) -> None:
    """Un jefe de cocina solo modifica platos de su sucursal."""
    try:
        dish = MenuService(db).get_dish(dish_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))
    if user.role in ROLES_CON_SUCURSAL and dish.branch_id != user.branch_id:
        registrar_acceso_denegado(db, request, user)
        raise HTTPException(status_code=403, detail="Este plato no pertenece a tu sucursal.")


# --- Pantallas ---------------------------------------------------------------
@router.get("")
def menu_page(request: Request, user: User = Depends(leer_menu), db: Session = Depends(get_db)):
    if user.role == perm.MESERO:
        return templates.TemplateResponse(
            request=request, name="menu_consulta.html", context=page_context(user, db))
    return templates.TemplateResponse(request=request, name="menu.html", context=page_context(user, db))


@router.get("/nuevo")
def new_dish_page(request: Request, user: User = Depends(gestionar_menu), db: Session = Depends(get_db)):
    return templates.TemplateResponse(request=request, name="dish_form.html", context=page_context(user, db))


@router.get("/{dish_id}/editar")
def edit_dish_page(dish_id: int, request: Request, user: User = Depends(gestionar_menu), db: Session = Depends(get_db)):
    _plato_editable(dish_id, request, user, db)   # 404 si no existe; 403 si es de otra sucursal
    return templates.TemplateResponse(
        request=request, name="dish_form.html", context=page_context(user, db, dish_id=dish_id))


# --- Platos ------------------------------------------------------------------
@router.get("/api/dishes")
def list_dishes(branch_id: int | None = None, user: User = Depends(leer_menu), db: Session = Depends(get_db)):
    platos = MenuService(db).list_dishes(visible_branch_id(user, branch_id))
    return [_vista(user, d) for d in platos]


@router.get("/api/dishes/{dish_id}")
def get_dish(dish_id: int, user: User = Depends(leer_menu), db: Session = Depends(get_db)):
    try:
        dish = MenuService(db).get_dish(dish_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))
    if not _plato_visible(user, dish):
        raise HTTPException(status_code=404, detail="El plato no existe")
    return _vista(user, dish)


@router.post("/api/dishes", status_code=201)
def create_dish(data: DishCreate, user: User = Depends(gestionar_menu), db: Session = Depends(get_db)):
    if user.role in ROLES_CON_SUCURSAL:
        if not user.branch_id:
            raise HTTPException(status_code=400, detail="Tu usuario no tiene sucursal asignada.")
        branch_id = user.branch_id
    else:
        branch_id = data.branch_id  # administrador: debe indicar la sucursal (el servicio lo exige)
    try:
        return dish_dict(MenuService(db).create_dish(data, branch_id=branch_id, actor_id=user.id))
    except ValueError as error:
        raise bad_request(error)


@router.put("/api/dishes/{dish_id}")
def update_dish(dish_id: int, data: DishUpdate, request: Request, user: User = Depends(gestionar_menu),
                db: Session = Depends(get_db)):
    _plato_editable(dish_id, request, user, db)
    try:
        return dish_dict(MenuService(db).update_dish(dish_id, data, actor_id=user.id))
    except ValueError as error:
        raise bad_request(error)


@router.patch("/api/dishes/{dish_id}/toggle")
def toggle_dish(dish_id: int, request: Request, user: User = Depends(gestionar_menu), db: Session = Depends(get_db)):
    _plato_editable(dish_id, request, user, db)
    try:
        return dish_dict(MenuService(db).toggle_dish(dish_id, actor_id=user.id))
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


# --- Categorías, marcas e ingredientes (lectura para recetas; alta solo administrador) --------------
@router.get("/api/categories")
def list_categories(user: User = Depends(leer_recetas), db: Session = Depends(get_db)):
    return [category_dict(c) for c in MenuService(db).list_categories()]


@router.post("/api/categories", status_code=201)
def create_category(data: CategoryCreate, user: User = Depends(administrar_catalogo), db: Session = Depends(get_db)):
    try:
        return category_dict(MenuService(db).create_category(data, actor_id=user.id))
    except ValueError as error:
        raise bad_request(error, 409)


@router.get("/api/ingredients")
def list_ingredients(category_id: int | None = None, user: User = Depends(leer_recetas), db: Session = Depends(get_db)):
    return [ingredient_dict(i) for i in MenuService(db).list_ingredients(category_id)]


@router.get("/api/brands")
def list_brands(user: User = Depends(leer_recetas), db: Session = Depends(get_db)):
    return [brand_dict(b) for b in MenuService(db).list_brands()]


@router.post("/api/brands", status_code=201)
def create_brand(data: BrandCreate, user: User = Depends(administrar_catalogo), db: Session = Depends(get_db)):
    try:
        return brand_dict(MenuService(db).create_brand(data, actor_id=user.id))
    except ValueError as error:
        raise bad_request(error, 409)


@router.post("/api/ingredients", status_code=201)
def create_ingredient(data: IngredientCreate, user: User = Depends(administrar_catalogo), db: Session = Depends(get_db)):
    try:
        return ingredient_dict(MenuService(db).create_ingredient(data, actor_id=user.id))
    except ValueError as error:
        raise bad_request(error, 409)
