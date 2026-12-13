"""Pendientes de la revisión contra el enunciado: imagen corporativa parametrizable (GUI-01), alarma visible
en toda la aplicación (req. 4) y edición de platos desde la interfaz (req. 1)."""
import pytest
from fastapi.testclient import TestClient

from app.models.branch import Branch
from app.models.inventory import Alarm
from app.routes._ui import branding_context, page_context
from app.services.parameter_service import ParameterService


def _fijar(db, datos, clave, valor):
    return ParameterService(db).set_value(clave, valor, actor_id=datos["admin"].id)


# ---------- GUI-01: logo, color secundario y eslogan por parámetros ----------
def test_branding_por_defecto_no_redefine_el_acento(db, datos):
    marca = branding_context(db)
    assert marca["logo_url"] == "" and marca["acento"] is None
    assert marca["marca"] == "Konrad Gourmet" and marca["eslogan"]


def test_color_secundario_y_logo_se_aplican(db, datos):
    _fijar(db, datos, "color_secundario", "#336699")
    _fijar(db, datos, "logo_url", "https://cdn.ejemplo.co/logo.png")
    _fijar(db, datos, "eslogan", "Sabor de casa")
    marca = branding_context(db)
    assert marca["acento"]["color"] == "#336699" and marca["acento"]["rgb"] == "51, 102, 153"
    assert marca["acento"]["suave"].startswith("#") and len(marca["acento"]["profundo"]) == 7
    assert marca["logo_url"] == "https://cdn.ejemplo.co/logo.png" and marca["eslogan"] == "Sabor de casa"


@pytest.mark.parametrize("logo", [
    "javascript:alert(1)", "http://inseguro.co/logo.png", "data:image/png;base64,AAAA",
    "https://x.co/a b.png", 'https://x.co/"onerror="x', "//x.co/logo.png",
])
def test_logo_rechaza_direcciones_peligrosas(db, datos, logo):
    with pytest.raises(ValueError):
        _fijar(db, datos, "logo_url", logo)


def test_logo_vacio_vuelve_al_logo_por_defecto(db, datos):
    _fijar(db, datos, "logo_url", "/static/img/logo.png")
    assert branding_context(db)["logo_url"] == "/static/img/logo.png"
    _fijar(db, datos, "logo_url", "")
    assert branding_context(db)["logo_url"] == ""


def test_parametros_de_marca_validan_formato(db, datos):
    with pytest.raises(ValueError):
        _fijar(db, datos, "color_secundario", "dorado")
    with pytest.raises(ValueError):
        _fijar(db, datos, "eslogan", "   ")
    with pytest.raises(ValueError):
        _fijar(db, datos, "eslogan", "x" * 121)


def test_login_e_inicio_usan_la_marca_parametrizada(db, datos, cliente_por_rol):
    cliente_por_rol("mesero")   # deja la BD de pruebas conectada a la aplicación
    from app.main import app
    _fijar(db, datos, "nombre_marca", "Sabor Andino")
    _fijar(db, datos, "color_secundario", "#112233")
    _fijar(db, datos, "logo_url", "https://cdn.ejemplo.co/logo.png")
    anonimo = TestClient(app, follow_redirects=False)
    for ruta in ("/login", "/"):
        html = anonimo.get(ruta).text
        assert "Sabor Andino" in html, ruta
        assert "https://cdn.ejemplo.co/logo.png" in html, ruta
        assert "--kg-gold: #112233" in html, ruta


# ---------- Req. 4: alarma visible en toda la aplicación ----------
def _alarma(db, datos, sucursal=None, resuelta=False):
    a = Alarm(branch_id=(sucursal or datos["sucursal"]).id, ingredient_id=datos["arroz"].id,
              message="Arroz bajo el 25 %", is_resolved=resuelta)
    db.add(a)
    db.commit()
    return a


def test_contador_de_alarmas_por_rol_y_sucursal(db, datos):
    otra = Branch(name="Sede Norte", is_active=True)
    db.add(otra)
    db.commit()
    _alarma(db, datos)
    _alarma(db, datos, otra)
    _alarma(db, datos, resuelta=True)           # las resueltas no cuentan
    assert page_context(datos["jefe"], db)["alarmas_abiertas"] == 1      # solo su sucursal
    assert page_context(datos["admin"], db)["alarmas_abiertas"] == 2     # el administrador ve todas
    assert page_context(datos["mesero"], db)["alarmas_abiertas"] is None  # su rol no consulta inventario


def test_menu_marca_el_inventario_con_el_numero_de_alarmas(db, datos):
    _alarma(db, datos)
    nav = {i["href"]: i for i in page_context(datos["jefe"], db)["nav"]}
    assert nav["/inventario"]["badge"] == 1 and nav["/panel"]["badge"] is None


def test_campana_y_aviso_en_el_panel_del_jefe(db, datos, cliente_por_rol):
    jefe = cliente_por_rol("jefe_cocina")
    limpio = jefe.get("/panel").text
    assert "kg-bell" in limpio and "has-alarm" not in limpio and "alarma(s) de inventario abiertas" not in limpio
    _alarma(db, datos)
    html = jefe.get("/panel").text
    assert "has-alarm" in html and "1 alarma(s) de inventario abiertas" in html
    assert "Ver alarmas" in html


def test_mesero_no_ve_la_campana(cliente_por_rol):
    assert "kg-bell" not in cliente_por_rol("mesero").get("/panel").text


# ---------- Req. 1: editar platos ----------
def test_pantalla_de_edicion_de_platos_por_rol(db, datos, cliente_por_rol):
    ruta = f"/menu/{datos['plato'].id}/editar"
    assert cliente_por_rol("jefe_cocina").get(ruta).status_code == 200
    assert cliente_por_rol("administrador").get(ruta).status_code == 200
    assert cliente_por_rol("mesero").get(ruta).status_code == 403
    assert cliente_por_rol("auxiliar_compras").get(ruta).status_code == 403
    assert cliente_por_rol("jefe_cocina", correo="otro@acceso.test").get("/menu/999999/editar").status_code == 404


def test_jefe_no_edita_platos_de_otra_sucursal(db, datos, cliente_por_rol):
    otra = Branch(name="Sede Sur", is_active=True)
    db.add(otra)
    db.commit()
    ajeno = cliente_por_rol("jefe_cocina", sucursal=otra, correo="jefe.sur@acceso.test")
    assert ajeno.get(f"/menu/{datos['plato'].id}/editar").status_code == 403


def test_editar_receta_guarda_cantidad_y_unidad(db, datos, cliente_por_rol):
    jefe = cliente_por_rol("jefe_cocina")
    respuesta = jefe.put(f"/menu/api/dishes/{datos['plato'].id}", json={
        "name": "Arroz con pollo especial", "price": 22000,
        "ingredients": [{"ingredient_id": datos["arroz"].id, "quantity": 250, "unit": "g"},
                        {"ingredient_id": datos["pollo"].id, "quantity": 0.5}]})
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["name"] == "Arroz con pollo especial"
    recetas = {r["ingredient_id"]: r for r in cuerpo["ingredients"]}
    assert recetas[datos["arroz"].id]["unit"] == "g" and float(recetas[datos["arroz"].id]["quantity"]) == 250
    assert recetas[datos["pollo"].id]["unit"] == "kg"
    # Una unidad de otra familia se rechaza.
    malo = jefe.put(f"/menu/api/dishes/{datos['plato'].id}", json={
        "ingredients": [{"ingredient_id": datos["arroz"].id, "quantity": 1, "unit": "l"}]})
    assert malo.status_code == 400
