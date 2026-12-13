from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_inicio():
    response = client.get("/")
    assert response.status_code == 200
    assert "Konrad Gourmet" in response.text


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# --- Acceso a la documentación de la API y a la gestión del menú -------------
ROLES = ("administrador", "jefe_cocina", "mesero", "auxiliar_compras", "director_compras", "director_comercial")


def test_docs_requieren_sesion():
    for ruta in ("/docs", "/redoc", "/openapi.json"):
        r = TestClient(app, follow_redirects=False).get(ruta)
        assert r.status_code == 303 and r.headers["location"] == "/login"


def test_docs_solo_administrador(cliente_por_rol):
    for rol in ROLES:
        c = cliente_por_rol(rol)
        esperado = 200 if rol == "administrador" else 403
        for ruta in ("/docs", "/redoc", "/openapi.json"):
            assert c.get(ruta).status_code == esperado, (rol, ruta)


def test_gestion_menu_solo_quien_lo_necesita(cliente_por_rol):
    for rol in ROLES:
        c = cliente_por_rol(rol)
        puede_gestionar = rol in ("administrador", "jefe_cocina")
        puede_consultar = rol in ("administrador", "jefe_cocina", "mesero")
        assert (c.get("/menu").status_code == 200) == puede_consultar, rol  # el mesero ve la versión de consulta
        assert (c.get("/menu/nuevo").status_code == 200) == puede_gestionar, rol
        assert (c.get("/menu/api/dishes").status_code == 200) == puede_consultar, rol


PANTALLAS = {
    "/pedidos": {"administrador", "jefe_cocina", "mesero"},
    "/solicitudes": {"administrador", "jefe_cocina", "auxiliar_compras"},
    "/inventario": {"administrador", "jefe_cocina"},
    "/cotizaciones": {"administrador", "auxiliar_compras", "director_compras"},
    "/ordenes-compra": {"administrador", "director_compras"},
    "/kpis": {"administrador", "director_comercial"},
    "/promociones": {"administrador", "jefe_cocina", "director_comercial"},
    "/perfil": set(ROLES),
    "/admin/parametros": {"administrador"},
    "/admin/auditoria": {"administrador"},
    "/admin/errores": {"administrador"},
    "/admin/roles": {"administrador"},
    "/admin/catalogos": {"administrador"},
}

TITULOS = {
    "/pedidos": "Pedidos",
    "/solicitudes": "Solicitudes de alimentos",
    "/inventario": "Inventario y alertas",
    "/cotizaciones": "Cotizaciones",
    "/ordenes-compra": "Órdenes de compra",
    "/kpis": "Tablero de indicadores",
    "/promociones": "Productos destacados y tendencias",
    "/perfil": "Mi perfil",
    "/admin/roles": "Roles y permisos",
    "/admin/catalogos": "Catálogos",
    "/admin/parametros": "Parámetros",
    "/admin/auditoria": "Auditoría",
    "/admin/errores": "Logs de error",
}


def test_pantallas_sin_sesion_van_al_login():
    cliente = TestClient(app, follow_redirects=False)
    for ruta in PANTALLAS:
        respuesta = cliente.get(ruta)
        assert respuesta.status_code == 303, ruta
        assert respuesta.headers["location"] == "/login"


def test_pantallas_respetan_el_rol(cliente_por_rol):
    clientes = {rol: cliente_por_rol(rol) for rol in ROLES}
    for ruta, permitidos in PANTALLAS.items():
        for rol, cliente in clientes.items():
            respuesta = cliente.get(ruta)
            if rol in permitidos:
                assert respuesta.status_code == 200, (rol, ruta)
                assert TITULOS[ruta] in respuesta.text
            else:
                assert respuesta.status_code == 403, (rol, ruta)
                assert "No tienes permiso" in respuesta.text


def test_cotizacion_pdf_se_abre_desde_compras(db, datos, tmp_path, monkeypatch, cliente_por_rol):
    from decimal import Decimal

    from app.core.config import settings
    from app.facades.compra_facade import CompraFacade
    from app.services.pdf_service import PdfService
    from app.services.solicitud_service import SolicitudService
    from tests.test_negocio import PLAZO, PrecioFijo

    monkeypatch.setattr(settings, "pdf_dir", str(tmp_path))
    solicitud = SolicitudService(db).create_request(
        branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id,
        items=[(datos["arroz"].id, Decimal("1"))], actor_id=datos["jefe"].id)
    cotizacion = CompraFacade(db, provider=PrecioFijo(), pdf=PdfService(str(tmp_path))).generar_solicitud_cotizacion(
        request_ids=[solicitud.id], supplier_id=datos["prov"].id, deadline=PLAZO, actor_id=datos["aux"].id)

    respuesta = cliente_por_rol("auxiliar_compras").get(f"/api/quotations/{cotizacion.id}/pdf")
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("application/pdf")
    assert respuesta.content.startswith(b"%PDF")
    assert cliente_por_rol("mesero").get(f"/api/quotations/{cotizacion.id}/pdf").status_code == 403


def test_panel_muestra_modulos_del_rol(cliente_por_rol):
    html = cliente_por_rol("mesero").get("/panel").text
    assert "Pedidos" in html
    assert "Indicadores" not in html
    assert "Parámetros" not in html

    panel = cliente_por_rol("administrador").get("/panel").text
    for titulo in ("Pedidos", "Solicitudes", "Inventario", "Cotizaciones", "Órdenes de compra", "Indicadores", "Parámetros"):
        assert titulo in panel
