"""Pruebas de los requerimientos del enunciado que faltaban: categoría→producto→marca,
consulta filtrada de solicitudes, plazo de cotización y KPIs del tablero BAM."""

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, inspect, text

from app.core.migrations import ensure_columns
from app.core.utils import hoy_local, utcnow
from app.facades.compra_facade import CompraFacade
from app.models.branch import Branch
from app.models.category import Category
from app.models.ingredient import Ingredient
from app.models.purchasing import Supplier
from app.services.cotizacion_service import CotizacionService
from app.services.kpi_service import KpiService
from app.services.menu_service import MenuService
from app.services.pdf_service import PdfService
from app.services.solicitud_service import SolicitudService
from tests.test_negocio import PLAZO, PrecioFijo

D = Decimal


def _crear(db, datos, items, *, branch=None, dias_atras=0):
    """Crea una solicitud; `dias_atras` la envejece para probar rangos de fechas y ventanas de KPI."""
    solicitud = SolicitudService(db).create_request(
        branch_id=(branch or datos["sucursal"]).id, requested_by=datos["jefe"].id,
        items=items, actor_id=datos["jefe"].id)
    if dias_atras:
        solicitud.created_at = utcnow() - timedelta(days=dias_atras)
        db.commit()
    return solicitud


# ---------- Categoría → Producto (lista desplegable dependiente) ----------
def test_producto_pertenece_a_categoria_y_se_filtra(db, datos):
    menu = MenuService(db)
    proteinas = Category(name="Proteína"); granos = Category(name="Grano")
    db.add_all([proteinas, granos]); db.commit()
    res = menu.create_ingredient(SimpleNamespace(name="Res", unit="kg", category_id=proteinas.id), actor_id=datos["admin"].id)
    menu.create_ingredient(SimpleNamespace(name="Frijol", unit="kg", category_id=granos.id), actor_id=datos["admin"].id)
    assert res.category_id == proteinas.id
    assert [i.name for i in menu.list_ingredients(proteinas.id)] == ["Res"]
    assert {i.name for i in menu.list_ingredients()} >= {"Res", "Frijol", "Arroz", "Pollo"}   # sin filtro: todos


def test_producto_con_categoria_invalida_se_rechaza(db, datos):
    with pytest.raises(ValueError, match="Categoría"):
        MenuService(db).create_ingredient(SimpleNamespace(name="Raro", unit="kg", category_id=9999), actor_id=datos["admin"].id)
    assert db.query(Ingredient).filter_by(name="Raro").count() == 0


# ---------- Marca opcional en la solicitud ----------
def test_marca_es_opcional_y_se_guarda_por_linea(db, datos):
    menu = MenuService(db)
    marca = menu.create_brand(SimpleNamespace(name="Diana"), actor_id=datos["admin"].id)
    with pytest.raises(ValueError, match="marca"):
        menu.create_brand(SimpleNamespace(name="Diana"), actor_id=datos["admin"].id)   # duplicada
    s = _crear(db, datos, [(datos["arroz"].id, D("2"), marca.id), (datos["arroz"].id, D("3")), (datos["pollo"].id, D("1"))])
    lineas = {(i.ingredient.name, i.brand.name if i.brand else None): i.quantity for i in s.items}
    # el mismo producto con y sin marca son líneas distintas; con la misma marca se consolidan
    assert lineas == {("Arroz", "Diana"): D("2"), ("Arroz", None): D("3"), ("Pollo", None): D("1")}
    s2 = _crear(db, datos, [(datos["arroz"].id, D("1"), marca.id), (datos["arroz"].id, D("4"), marca.id)])
    assert len(s2.items) == 1 and s2.items[0].quantity == D("5")


def test_marca_invalida_se_rechaza_y_no_deja_solicitud(db, datos):
    antes = len(SolicitudService(db).list_requests())
    with pytest.raises(ValueError, match="marca"):
        _crear(db, datos, [(datos["arroz"].id, D("1"), 9999)])
    assert len(SolicitudService(db).list_requests()) == antes


# ---------- Consulta del auxiliar: fechas, producto, marca, estado ----------
def test_consulta_por_fechas_producto_marca_y_estado(db, datos):
    marca = MenuService(db).create_brand(SimpleNamespace(name="Roa"), actor_id=datos["admin"].id)
    vieja = _crear(db, datos, [(datos["arroz"].id, D("1"))], dias_atras=10)
    con_marca = _crear(db, datos, [(datos["pollo"].id, D("1"), marca.id)])
    reciente = _crear(db, datos, [(datos["arroz"].id, D("1"))])
    svc = SolicitudService(db)
    ids = lambda **f: {s.id for s in svc.list_requests(**f)}

    hoy = hoy_local()
    assert ids(date_from=hoy - timedelta(days=2)) == {con_marca.id, reciente.id}          # rango abierto
    assert ids(date_from=hoy - timedelta(days=11), date_to=hoy - timedelta(days=9)) == {vieja.id}
    assert ids(date_to=hoy) >= {vieja.id, con_marca.id, reciente.id}                       # el día final es inclusivo
    assert ids(ingredient_id=datos["arroz"].id) == {vieja.id, reciente.id}
    assert ids(brand_id=marca.id) == {con_marca.id}
    assert ids(ingredient_id=datos["pollo"].id, brand_id=marca.id) == {con_marca.id}
    assert ids(ingredient_id=datos["arroz"].id, brand_id=marca.id) == set()                # filtros se combinan (AND)
    reciente.status = "EN_TRAMITE"; db.commit()
    assert ids(status="EN_TRAMITE") == {reciente.id}
    with pytest.raises(ValueError, match="fecha inicial"):
        svc.list_requests(date_from=hoy, date_to=hoy - timedelta(days=1))


def test_detalle_de_solicitud(db, datos):
    s = _crear(db, datos, [(datos["arroz"].id, D("1"))])
    assert SolicitudService(db).get_request(s.id).id == s.id
    with pytest.raises(ValueError, match="no existe"):
        SolicitudService(db).get_request(9999)


# ---------- Plazo de la cotización ----------
def test_cotizacion_exige_plazo_valido_y_lo_guarda(db, datos, tmp_path):
    s = _crear(db, datos, [(datos["arroz"].id, D("1"))])
    facade = CompraFacade(db, provider=PrecioFijo(), pdf=PdfService(str(tmp_path)))
    base = dict(request_ids=[s.id], supplier_id=datos["prov"].id, actor_id=datos["aux"].id)
    with pytest.raises(ValueError, match="plazo"):
        facade.generar_solicitud_cotizacion(deadline=None, **base)
    with pytest.raises(ValueError, match="pasado"):
        facade.generar_solicitud_cotizacion(deadline=hoy_local() - timedelta(days=1), **base)
    db.refresh(s)
    assert s.status == "PENDIENTE"            # los rechazos no dejan nada a medias
    q = facade.generar_solicitud_cotizacion(deadline=PLAZO, **base)
    assert q.deadline == PLAZO
    q_hoy = facade.generar_solicitud_cotizacion(
        deadline=hoy_local(), request_ids=[_crear(db, datos, [(datos["pollo"].id, D("1"))]).id],
        supplier_id=datos["prov"].id)
    assert q_hoy.deadline == hoy_local()      # hoy es válido


# ---------- KPIs del tablero BAM ----------
def _validada(db, datos, tmp_path, proveedor, precio):
    s = _crear(db, datos, [(datos["arroz"].id, D("10"))])
    q = CompraFacade(db, provider=PrecioFijo("1000"), pdf=PdfService(str(tmp_path))).generar_solicitud_cotizacion(
        request_ids=[s.id], supplier_id=proveedor.id, deadline=PLAZO)
    return CotizacionService(db, provider=PrecioFijo("1000")).validate_quotation(q.id, {i.id: D(precio) for i in q.items})


def test_kpis_sin_datos_no_fallan(db, datos):
    k = KpiService(db).business_kpis()
    assert k["producto_mayor_demanda_mes"] is None
    assert k["restaurante_mayor_demanda_mes"] is None
    assert k["proveedor_mejores_precios_anio"] is None


def test_kpi_producto_y_restaurante_con_mayor_demanda_del_ultimo_mes(db, datos):
    centro = Branch(name="Sede Centro"); db.add(centro); db.commit()
    _crear(db, datos, [(datos["arroz"].id, D("5")), (datos["pollo"].id, D("1"))])
    _crear(db, datos, [(datos["arroz"].id, D("2"))])
    _crear(db, datos, [(datos["arroz"].id, D("1"))])
    _crear(db, datos, [(datos["pollo"].id, D("9"))], branch=centro)
    # Fuera de la ventana de 30 días: no debe contar aunque sea enorme.
    for _ in range(4):
        _crear(db, datos, [(datos["pollo"].id, D("500"))], branch=centro, dias_atras=45)

    k = KpiService(db).business_kpis()
    # La demanda es la cantidad total: Pollo suma 10 kg en 2 solicitudes y Arroz 8 kg en 3 → gana Pollo.
    top = k["producto_mayor_demanda_mes"]
    assert top["producto"] == "Pollo" and top["solicitudes"] == 2 and top["cantidad"] == D("10")
    arroz = next(p for p in k["ranking_productos_mes"] if p["producto"] == "Arroz")
    assert arroz["solicitudes"] == 3 and arroz["cantidad"] == D("8")
    # Sede principal: 9 kg (8 arroz + 1 pollo) en 3 solicitudes; Centro: 9 kg en 1 solicitud en el mes
    # (las de hace 45 días no cuentan). Empatan en cantidad y desempata el nº de solicitudes.
    assert k["restaurante_mayor_demanda_mes"]["sucursal"] == datos["sucursal"].name
    assert k["restaurante_mayor_demanda_mes"]["solicitudes"] == 3
    assert k["restaurante_mayor_demanda_mes"]["cantidad"] == D("9")
    assert {r["sucursal"]: r["solicitudes"] for r in k["ranking_sucursales_mes"]} == {datos["sucursal"].name: 3, "Sede Centro": 1}


def test_kpi_producto_con_mas_cantidad_gana(db, datos):
    _crear(db, datos, [(datos["arroz"].id, D("1"))])
    _crear(db, datos, [(datos["pollo"].id, D("7"))])        # misma frecuencia (1 solicitud), más cantidad
    assert KpiService(db).business_kpis()["producto_mayor_demanda_mes"]["producto"] == "Pollo"


def test_kpi_proveedor_con_mejores_precios_del_ultimo_anio(db, datos, tmp_path):
    barato, caro, estafa, rechazado = (Supplier(name=n, email=f"{n}@t.co") for n in ("Barato", "Caro", "Sospechoso", "Abusivo"))
    db.add_all([barato, caro, estafa, rechazado]); db.commit()
    _validada(db, datos, tmp_path, barato, "900")       # índice 90  → OPCIONADA
    _validada(db, datos, tmp_path, caro, "1200")        # índice 120 → OPCIONADA
    assert _validada(db, datos, tmp_path, estafa, "100").status == "SOSPECHOSA"      # no cuenta
    assert _validada(db, datos, tmp_path, rechazado, "5000").status == "RECHAZADA"   # no cuenta

    k = KpiService(db).business_kpis()
    assert k["proveedor_mejores_precios_anio"] == {"proveedor": "Barato", "indice_precio": D("90.00"), "lineas": 1}
    assert [r["proveedor"] for r in k["ranking_proveedores_anio"]] == ["Barato", "Caro"]


def test_kpi_proveedor_ignora_cotizaciones_de_mas_de_un_anio(db, datos, tmp_path):
    q = _validada(db, datos, tmp_path, datos["prov"], "900")
    q.validated_at = utcnow() - timedelta(days=400); db.commit()
    assert KpiService(db).business_kpis()["proveedor_mejores_precios_anio"] is None


def test_summary_incluye_kpis_de_negocio(db, datos):
    assert "kpis_negocio" in KpiService(db).summary(days=7)


# ---------- Migración de una BD existente ----------
def test_migracion_agrega_columnas_nuevas_sin_perder_datos():
    engine = create_engine("sqlite://")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT)"))
        c.execute(text("CREATE TABLE ingredients (id INTEGER PRIMARY KEY, name TEXT, unit TEXT)"))
        c.execute(text("CREATE TABLE food_request_items (id INTEGER PRIMARY KEY, request_id INTEGER, ingredient_id INTEGER, quantity NUMERIC)"))
        c.execute(text("CREATE TABLE quotations (id INTEGER PRIMARY KEY, supplier_id INTEGER)"))
        c.execute(text("INSERT INTO ingredients (id, name, unit) VALUES (1, 'Arroz', 'kg')"))
    ensure_columns(engine); ensure_columns(engine)          # idempotente
    insp = inspect(engine)
    assert "category_id" in {c["name"] for c in insp.get_columns("ingredients")}
    assert "brand_id" in {c["name"] for c in insp.get_columns("food_request_items")}
    assert "deadline" in {c["name"] for c in insp.get_columns("quotations")}
    assert "branch_id" in {c["name"] for c in insp.get_columns("users")}
    with engine.connect() as c:
        assert c.execute(text("SELECT name, category_id FROM ingredients")).one() == ("Arroz", None)
