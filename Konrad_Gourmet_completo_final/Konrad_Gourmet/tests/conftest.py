import base64
import json
import os

# Antes de importar la app: sin planificador ni envío real de correo.
os.environ.setdefault("SCHEDULER_ENABLED", "false")
os.environ.setdefault("EMAIL_BACKEND", "log")

import itsdangerous
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app import models  # noqa: F401  (registra todas las tablas)
from app.core.bootstrap import seed_defaults
from app.models.branch import Branch
from app.models.category import Category
from app.models.dish import Dish
from app.models.dish_ingredient import DishIngredient
from app.models.ingredient import Ingredient
from app.models.purchasing import Supplier
from app.models.user import User


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def _fk(dbapi_connection, _):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        seed_defaults(session)
        yield session
    engine.dispose()


@pytest.fixture()
def datos(db):
    """Escenario base: 1 sucursal, usuarios, 2 ingredientes, 1 plato con receta y 1 proveedor."""
    sucursal = db.query(Branch).first()
    def usuario(email, rol):
        u = User(full_name=email, email=email, password_hash="x", role=rol, is_active=True, branch_id=sucursal.id)
        db.add(u); db.flush(); return u
    admin = usuario("admin@t.co", "administrador")
    mesero = usuario("mesero@t.co", "mesero")
    jefe = usuario("jefe@t.co", "jefe_cocina")
    aux = usuario("aux@t.co", "auxiliar_compras")
    director = usuario("dir@t.co", "director_compras")
    cat = Category(name="Fuertes"); db.add(cat); db.flush()
    arroz = Ingredient(name="Arroz", unit="kg"); pollo = Ingredient(name="Pollo", unit="kg")
    db.add_all([arroz, pollo]); db.flush()
    plato = Dish(name="Arroz con pollo", price=20000, category_id=cat.id, is_active=True,
                 branch_id=sucursal.id)
    plato.ingredients.append(DishIngredient(ingredient_id=arroz.id, quantity=0.2))
    plato.ingredients.append(DishIngredient(ingredient_id=pollo.id, quantity=0.3))
    inactivo = Dish(name="Plato apagado", price=1000, category_id=cat.id, is_active=False,
                    branch_id=sucursal.id)
    inactivo.ingredients.append(DishIngredient(ingredient_id=arroz.id, quantity=0.1))
    prov = Supplier(name="Proveedor SA", email="prov@t.co")
    db.add_all([plato, inactivo, prov]); db.commit()
    return dict(sucursal=sucursal, admin=admin, mesero=mesero, jefe=jefe, aux=aux, director=director,
                arroz=arroz, pollo=pollo, plato=plato, inactivo=inactivo, prov=prov)


@pytest.fixture()
def cliente_por_rol(db):
    """Devuelve una función (rol, sucursal=None, correo=None) -> cliente con sesión iniciada, sobre la BD de pruebas."""
    from fastapi.testclient import TestClient

    from app.core.config import settings
    from app.core.database import get_db
    from app.main import app

    app.dependency_overrides[get_db] = lambda: db

    def crear(rol, sucursal=None, correo=None):
        sucursal = sucursal or db.query(Branch).first()
        user = User(full_name=rol, email=correo or f"{rol}@acceso.test", password_hash="x",
                    role=rol, is_active=True, branch_id=sucursal.id)
        db.add(user)
        db.commit()
        firmador = itsdangerous.TimestampSigner(settings.secret_key)
        cookie = firmador.sign(base64.b64encode(json.dumps({"user_id": user.id}).encode())).decode()
        cliente = TestClient(app, follow_redirects=False)
        cliente.cookies.set("konrad_session", cookie)
        cliente.user = user
        return cliente

    yield crear
    app.dependency_overrides.clear()
