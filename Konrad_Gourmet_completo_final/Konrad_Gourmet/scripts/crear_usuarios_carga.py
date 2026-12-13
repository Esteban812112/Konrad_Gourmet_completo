"""Crea los usuarios (y un catálogo mínimo) que necesita la prueba de carga de Locust.

Uso local:   python scripts/crear_usuarios_carga.py [--password ClaveSegura1!]
Con Docker:  docker compose run --rm init python scripts/crear_usuarios_carga.py
No lo use en producción: crea cuentas con una contraseña conocida.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app import models  # noqa: F401,E402
from app.core.database import SessionLocal  # noqa: E402
from app.models.branch import Branch  # noqa: E402
from app.models.category import Category  # noqa: E402
from app.models.dish import Dish  # noqa: E402
from app.models.dish_ingredient import DishIngredient  # noqa: E402
from app.models.ingredient import Ingredient  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.user_service import UserService  # noqa: E402

ROLES_CARGA = ("mesero", "jefe_cocina", "auxiliar_compras", "director_comercial")


def correo_carga(rol: str) -> str:
    return f"carga_{rol}@carga.test"


def crear_catalogo_minimo(db) -> bool:
    """Un plato con receta y dos productos, solo si el sistema no tiene platos activos."""
    if db.scalar(select(Dish).where(Dish.is_active == True).limit(1)) is not None:
        return False
    sucursal = db.scalar(select(Branch).where(Branch.is_active == True).order_by(Branch.id).limit(1))
    if sucursal is None:
        sucursal = Branch(name="Sucursal de carga")
        db.add(sucursal); db.flush()
    cat = Category(name="Carga")
    arroz, pollo = Ingredient(name="Arroz (carga)", unit="kg", category=cat), Ingredient(name="Pollo (carga)", unit="kg", category=cat)
    plato = Dish(name="Plato de carga", price=20000, category=cat, is_active=True, branch_id=sucursal.id)
    db.add_all([cat, arroz, pollo, plato]); db.flush()
    plato.ingredients.append(DishIngredient(ingredient_id=arroz.id, quantity=0.2))
    plato.ingredients.append(DishIngredient(ingredient_id=pollo.id, quantity=0.3))
    db.commit()
    return True


def crear_usuarios(db, password: str) -> list[str]:
    """Idempotente: devuelve los correos creados en esta ejecución."""
    creados = []
    for rol in ROLES_CARGA:
        if db.scalar(select(User).where(User.email == correo_carga(rol))) is None:
            UserService(db).create_user(full_name=f"Carga {rol}", email=correo_carga(rol), password=password, role=rol)
            creados.append(correo_carga(rol))
    return creados


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--password", default="CargaTest1!")
    args = parser.parse_args()
    with SessionLocal() as db:
        catalogo = crear_catalogo_minimo(db)
        creados = crear_usuarios(db, args.password)
    print(f"Usuarios creados: {creados or 'ninguno (ya existían)'}; catálogo mínimo: {'creado' if catalogo else 'ya había platos'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
