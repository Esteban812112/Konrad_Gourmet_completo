"""Roles y permisos de Konrad Gourmet: la matriz del documento de roles, verificada contra las rutas reales.

Las pruebas de acceso denegado no ejecutan el handler (la autorización responde 403 antes), así que no
tienen efectos secundarios. Las de acceso permitido solo comprueban que la autorización deja pasar.
"""

from decimal import Decimal

import pytest

from app.core import permissions as perm
from app.models.audit_log import AuditLog
from app.models.branch import Branch
from app.models.dish import Dish
from app.models.dish_ingredient import DishIngredient
from app.models.user import User
from app.services.pedido_service import PedidoService
from app.services.solicitud_service import SolicitudService
from app.services.user_service import UserService

ROLES = perm.ROLES_ORDEN
ADMIN = perm.ADMIN


def _con_admin(*roles):
    return set(roles) | {ADMIN}


# ruta GET -> roles con acceso (el administrador siempre)
LECTURAS = {
    "/menu/api/dishes": _con_admin(perm.JEFE, perm.MESERO),
    "/menu/api/categories": _con_admin(perm.JEFE),
    "/menu/api/ingredients": _con_admin(perm.JEFE),
    "/menu/api/brands": _con_admin(perm.JEFE),
    "/api/catalog/categories": _con_admin(perm.JEFE, perm.AUXILIAR),
    "/api/catalog/ingredients": _con_admin(perm.JEFE, perm.AUXILIAR),
    "/api/catalog/brands": _con_admin(perm.JEFE, perm.AUXILIAR),
    "/api/orders": _con_admin(perm.JEFE, perm.MESERO),
    "/api/inventory": _con_admin(perm.JEFE),
    "/api/inventory/alarms": _con_admin(perm.JEFE),
    "/api/requests": _con_admin(perm.JEFE, perm.AUXILIAR),
    "/api/suppliers": _con_admin(perm.AUXILIAR, perm.DIR_COMPRAS),
    "/api/quotations": _con_admin(perm.AUXILIAR, perm.DIR_COMPRAS),
    "/api/purchase-orders": _con_admin(perm.DIR_COMPRAS),
    "/api/kpi": _con_admin(perm.DIR_COMERCIAL),
    "/api/promotions/preview": _con_admin(perm.JEFE, perm.DIR_COMERCIAL),
    "/api/admin/parameters": _con_admin(),
    "/api/admin/audit": _con_admin(),
    "/api/admin/errors": _con_admin(),
    "/api/admin/emails": _con_admin(),
    "/api/admin/branches": _con_admin(),
    "/api/users/": _con_admin(),
}

# (método, ruta, cuerpo) -> roles con acceso. Solo se prueba que los demás reciben 403.
ESCRITURAS = [
    ("POST", "/menu/api/dishes", {"name": "Sopa", "price": 5000, "category_id": 1,
                                  "ingredients": [{"ingredient_id": 1, "quantity": 1}]}, _con_admin(perm.JEFE)),
    ("POST", "/menu/api/categories", {"name": "Postres"}, _con_admin()),
    ("POST", "/menu/api/brands", {"name": "MarcaX"}, _con_admin()),
    ("POST", "/menu/api/ingredients", {"name": "Sal", "unit": "kg"}, _con_admin()),
    ("POST", "/api/suppliers", {"name": "Prov X", "email": "x@y.co"}, _con_admin()),
    ("POST", "/api/orders", {"items": [{"dish_id": 1, "quantity": 1}]}, _con_admin(perm.MESERO)),
    ("POST", "/api/requests", {"items": [{"ingredient_id": 1, "quantity": 1}]}, _con_admin(perm.JEFE)),
    ("PUT", "/api/inventory", {"ingredient_id": 1, "current_qty": 1, "reference_qty": 1}, _con_admin(perm.JEFE)),
    ("POST", "/api/inventory/run-daily-discount", None, _con_admin(perm.JEFE)),
    ("POST", "/api/quotations", {"request_ids": [1], "supplier_id": 1, "deadline": "2030-01-01"},
     _con_admin(perm.AUXILIAR)),
    ("POST", "/api/quotations/1/validate", {"prices": [{"item_id": 1, "offered_unit_price": 100}]},
     _con_admin(perm.DIR_COMPRAS)),
    ("POST", "/api/purchase-orders", {"quotation_id": 1}, _con_admin(perm.DIR_COMPRAS)),
    ("POST", "/api/promotions/send", None, _con_admin(perm.DIR_COMERCIAL)),
    ("POST", "/api/users/", {"full_name": "Ana Test", "email": "ana@t.co", "password": "Clave-Segura1!",
                             "role": "mesero"}, _con_admin()),
    ("PUT", "/api/admin/parameters/umbral_alarma_inventario", {"value": "10"}, _con_admin()),
    ("POST", "/api/admin/branches", {"name": "Sucursal Sur"}, _con_admin()),
]


def _autorizado(db, cliente, metodo, ruta, **kwargs) -> bool:
    """True si la autorización deja pasar (aunque el handler falle después por la BD vacía de la prueba)."""
    try:
        return cliente.request(metodo, ruta, **kwargs).status_code not in (401, 403)
    except Exception:
        db.rollback()
        return True


def test_lecturas_segun_matriz(db, cliente_por_rol):
    clientes = {rol: cliente_por_rol(rol) for rol in ROLES}
    for ruta, permitidos in LECTURAS.items():
        for rol, cliente in clientes.items():
            assert _autorizado(db, cliente, "GET", ruta) == (rol in permitidos), (rol, ruta)


def test_escrituras_denegadas_a_quien_no_corresponde(cliente_por_rol):
    clientes = {rol: cliente_por_rol(rol) for rol in ROLES}
    for metodo, ruta, cuerpo, permitidos in ESCRITURAS:
        for rol, cliente in clientes.items():
            if rol in permitidos:
                continue
            kwargs = {"json": cuerpo} if cuerpo is not None else {}
            respuesta = cliente.request(metodo, ruta, **kwargs)
            assert respuesta.status_code == 403, (rol, metodo, ruta, respuesta.status_code)


def test_sin_sesion_las_apis_responden_401():
    from fastapi.testclient import TestClient

    from app.main import app

    anonimo = TestClient(app, follow_redirects=False)
    for ruta in LECTURAS:
        assert anonimo.get(ruta).status_code == 401, ruta


def test_administrador_puede_todo_lo_de_la_matriz():
    for _, roles, _ in perm.FUNCIONALIDADES:
        assert perm.celda_matriz(ADMIN, roles, ()) == "Sí"
    for fila in perm.matriz():
        assert fila["celdas"][-1] == "Sí"  # última columna = administrador


def test_acceso_denegado_queda_en_auditoria(db, cliente_por_rol):
    mesero = cliente_por_rol("mesero")
    assert mesero.get("/api/inventory").status_code == 403
    registro = db.query(AuditLog).filter_by(action="ACCESO_DENEGADO").one()
    assert registro.user_id == mesero.user.id
    assert "/api/inventory" in registro.detail


# --- Mesero ---------------------------------------------------------------------------------------
def test_mesero_solo_ve_sus_pedidos(db, datos, cliente_por_rol):
    mesero = cliente_por_rol("mesero")
    sucursal = datos["sucursal"].id
    servicio = PedidoService(db)
    servicio.create_order(branch_id=sucursal, waiter_id=mesero.user.id, table_label="1",
                          items=[(datos["plato"].id, 1)], actor_id=mesero.user.id)
    servicio.create_order(branch_id=sucursal, waiter_id=datos["mesero"].id, table_label="2",
                          items=[(datos["plato"].id, 2)], actor_id=datos["mesero"].id)

    propios = mesero.get("/api/orders").json()
    assert {o["waiter_id"] for o in propios} == {mesero.user.id}
    todos = cliente_por_rol("administrador").get("/api/orders").json()
    assert len(todos) == 2


def test_jefe_consulta_pedidos_de_su_sucursal_y_puede_prepararlos(db, datos, sucursal_sur, cliente_por_rol):
    mesero = cliente_por_rol("mesero")
    pedido = PedidoService(db).create_order(
        branch_id=datos["sucursal"].id,
        waiter_id=mesero.user.id,
        table_label="8",
        items=[(datos["plato"].id, 1)],
        actor_id=mesero.user.id,
    )
    jefe = cliente_por_rol("jefe_cocina")
    assert jefe.get("/pedidos").status_code == 200
    assert pedido.id in {p["id"] for p in jefe.get("/api/orders").json()}
    respuesta = jefe.patch(f"/api/orders/{pedido.id}/status", json={"status": "PREPARADO"})
    assert respuesta.status_code == 200
    assert respuesta.json()["status"] == "PREPARADO"
    # Cocina no puede vender ni cancelar: esas acciones pertenecen al mesero.
    assert jefe.patch(f"/api/orders/{pedido.id}/status", json={"status": "VENDIDO"}).status_code == 403


def test_mesero_ve_platos_sin_recetas(datos, cliente_por_rol):
    plato_mesero = cliente_por_rol("mesero").get("/menu/api/dishes").json()[0]
    assert "ingredients" not in plato_mesero and plato_mesero["name"]
    plato_jefe = cliente_por_rol("jefe_cocina").get("/menu/api/dishes").json()[0]
    assert plato_jefe["ingredients"]


# --- Sucursales -----------------------------------------------------------------------------------
@pytest.fixture()
def sucursal_sur(db):
    sur = Branch(name="Sucursal Sur")
    db.add(sur)
    db.commit()
    return sur


def _plato_en(db, datos, sucursal, nombre):
    plato = Dish(name=nombre, price=9000, category_id=datos["plato"].category_id, is_active=True,
                 branch_id=sucursal.id)
    plato.ingredients.append(DishIngredient(ingredient_id=datos["arroz"].id, quantity=0.1))
    db.add(plato)
    db.commit()
    return plato


def test_jefe_solo_ve_y_edita_platos_de_su_sucursal(db, datos, sucursal_sur, cliente_por_rol):
    propio = _plato_en(db, datos, datos["sucursal"], "Plato Norte")
    ajeno = _plato_en(db, datos, sucursal_sur, "Plato Sur")
    jefe = cliente_por_rol("jefe_cocina")

    nombres = {p["name"] for p in jefe.get("/menu/api/dishes").json()}
    assert "Plato Norte" in nombres and "Plato Sur" not in nombres
    assert "Arroz con pollo" in nombres  # el plato base del escenario pertenece a la sucursal del jefe

    assert jefe.put(f"/menu/api/dishes/{propio.id}", json={"name": "Plato Norte 2"}).status_code == 200
    assert jefe.put(f"/menu/api/dishes/{ajeno.id}", json={"name": "Hack"}).status_code == 403
    assert jefe.patch(f"/menu/api/dishes/{ajeno.id}/toggle").status_code == 403
    assert jefe.get(f"/menu/api/dishes/{ajeno.id}").status_code == 404
    assert cliente_por_rol("administrador").patch(f"/menu/api/dishes/{ajeno.id}/toggle").status_code == 200


def test_jefe_crea_platos_en_su_sucursal(db, datos, sucursal_sur, cliente_por_rol):
    jefe = cliente_por_rol("jefe_cocina")
    cuerpo = {"name": "Sancocho", "price": 18000, "category_id": datos["plato"].category_id,
              "ingredients": [{"ingredient_id": datos["arroz"].id, "quantity": 1}],
              "branch_id": sucursal_sur.id}  # el jefe no elige sucursal: se ignora
    respuesta = jefe.post("/menu/api/dishes", json=cuerpo)
    assert respuesta.status_code == 201
    assert respuesta.json()["branch_id"] == datos["sucursal"].id


def test_pedido_rechaza_platos_de_otra_sucursal(db, datos, sucursal_sur):
    ajeno = _plato_en(db, datos, sucursal_sur, "Plato Sur")
    with pytest.raises(ValueError, match="no pertenece"):
        PedidoService(db).create_order(branch_id=datos["sucursal"].id, waiter_id=datos["mesero"].id,
                                       items=[(ajeno.id, 1)], table_label="1", actor_id=datos["mesero"].id)


def test_jefe_no_consulta_solicitudes_de_otra_sucursal(db, datos, sucursal_sur, cliente_por_rol):
    ajena = SolicitudService(db).create_request(
        branch_id=sucursal_sur.id, requested_by=datos["jefe"].id,
        items=[(datos["arroz"].id, Decimal("1"))], actor_id=datos["jefe"].id)
    jefe = cliente_por_rol("jefe_cocina")
    assert jefe.get(f"/api/requests/{ajena.id}").status_code == 404
    assert jefe.get(f"/api/requests/{ajena.id}/status").status_code == 404
    assert ajena.id not in {s["id"] for s in jefe.get("/api/requests").json()}
    # el auxiliar de compras ve las de todas las sucursales
    auxiliar = cliente_por_rol("auxiliar_compras")
    assert auxiliar.get(f"/api/requests/{ajena.id}").status_code == 200
    assert auxiliar.get(f"/api/requests/{ajena.id}/status").status_code == 200


# --- Menú por rol ---------------------------------------------------------------------------------
ENLACES = {
    perm.JEFE: {"/menu", "/pedidos", "/inventario", "/solicitudes", "/promociones", "/perfil"},
    perm.MESERO: {"/menu", "/pedidos", "/perfil"},
    perm.AUXILIAR: {"/solicitudes", "/cotizaciones", "/perfil"},
    perm.DIR_COMPRAS: {"/cotizaciones", "/ordenes-compra", "/perfil"},
    perm.DIR_COMERCIAL: {"/kpis", "/promociones", "/perfil"},
}
TODOS_LOS_ENLACES = {"/menu", "/pedidos", "/inventario", "/solicitudes", "/cotizaciones", "/ordenes-compra",
                     "/kpis", "/promociones", "/perfil", "/admin/usuarios", "/admin/roles", "/admin/catalogos",
                     "/admin/parametros", "/admin/auditoria", "/admin/errores"}


def test_menu_de_cada_rol(cliente_por_rol):
    from app.routes._ui import enlaces_nav

    for rol, esperados in ENLACES.items():
        href = {e["href"] for e in enlaces_nav(rol)} - {"/panel"}
        assert href == esperados, rol
    assert {e["href"] for e in enlaces_nav(ADMIN)} - {"/panel"} == TODOS_LOS_ENLACES


# --- Usuarios, sucursal y perfil ----------------------------------------------------------------
def test_mesero_actualiza_su_nombre_pero_no_su_rol(db, cliente_por_rol):
    mesero = cliente_por_rol("mesero")
    respuesta = mesero.post("/perfil/datos", data={"full_name": "Nombre Nuevo", "role": "administrador"})
    assert respuesta.status_code == 303
    db.refresh(mesero.user)
    assert mesero.user.full_name == "Nombre Nuevo"
    assert mesero.user.role == "mesero"


def test_cambio_de_clave_exige_la_actual(db):
    servicio = UserService(db)
    usuario = servicio.create_user(full_name="Luis Perez", email="luis@t.co", password="Clave-Segura1!",
                                   role="mesero", actor_id=None)
    with pytest.raises(ValueError, match="actual"):
        servicio.change_password(usuario.id, current_password="otra", new_password="Nueva-Clave2!", actor_id=usuario.id)
    with pytest.raises(ValueError, match="contraseña debe tener"):
        servicio.change_password(usuario.id, current_password="Clave-Segura1!", new_password="corta", actor_id=usuario.id)
    servicio.change_password(usuario.id, current_password="Clave-Segura1!", new_password="Nueva-Clave2!", actor_id=usuario.id)


def test_jefe_y_mesero_exigen_sucursal(db, datos):
    servicio = UserService(db)
    sin_sucursal = servicio.create_user(full_name="Admin Dos", email="admin2@t.co", password="Clave-Segura1!",
                                        role="administrador", actor_id=None)
    assert sin_sucursal.branch_id is None
    with pytest.raises(ValueError, match="sucursal"):
        servicio.update_user(sin_sucursal.id, full_name="Admin Dos", role="jefe_cocina", actor_id=datos["admin"].id)
    asignado = servicio.update_user(sin_sucursal.id, full_name="Admin Dos", role="jefe_cocina",
                                    branch_id=datos["sucursal"].id, actor_id=datos["admin"].id)
    assert asignado.role == "jefe_cocina" and asignado.branch_id == datos["sucursal"].id


def test_pantalla_de_roles_muestra_la_matriz(cliente_por_rol):
    html = cliente_por_rol("administrador").get("/admin/roles").text
    assert "Jefe de cocina" in html and "Limitado" in html


# --- Estados del pedido por rol ----------------------------------------------------------------------
def test_estados_de_pedido_por_rol(db, datos, cliente_por_rol):
    pedido = PedidoService(db).create_order(
        branch_id=datos["sucursal"].id, waiter_id=datos["mesero"].id, table_label="4",
        items=[(datos["plato"].id, 1)], actor_id=datos["mesero"].id)
    url = f"/api/orders/{pedido.id}/status"
    mesero, jefe = cliente_por_rol("mesero"), cliente_por_rol("jefe_cocina")
    assert mesero.patch(url, json={"status": "PREPARADO"}).status_code == 403     # prepara cocina
    assert jefe.patch(url, json={"status": "VENDIDO"}).status_code == 403         # vende el mesero
    assert jefe.patch(url, json={"status": "PREPARADO"}).json()["status"] == "PREPARADO"
    assert mesero.patch(url, json={"status": "CANCELADO"}).status_code == 400     # ya consumió ingredientes
    assert mesero.patch(url, json={"status": "VENDIDO"}).json()["status"] == "VENDIDO"
    assert cliente_por_rol("auxiliar_compras").patch(url, json={"status": "VENDIDO"}).status_code == 403
