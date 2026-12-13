from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.facades.compra_facade import CompraFacade
from app.integrations.ministerio import PrecioNoDisponible, PrecioSugeridoProvider
from app.models.audit_log import AuditLog
from app.models.purchasing import Supplier
from app.models.enums import CotizacionEstado, EnvioEstado, FaltanteMotivo, PedidoEstado, SolicitudEstado
from app.models.system_log import EmailLog, ErrorLog
from app.models.inventory import InventoryItem
from app.core.security import validate_password_policy
from app.services.cotizacion_service import CotizacionService, clasificar_precio
from app.services.inventario_service import InventarioService
from app.services.kpi_service import KpiService
from app.services.orden_compra_service import OrdenCompraService
from app.services.parameter_service import ParameterService
from app.services.pdf_service import PdfService
from app.services.pedido_service import PedidoService
from app.services.solicitud_service import SolicitudService
from app.services.user_service import UserService
from app.core.utils import hoy_local

D = Decimal
PLAZO = hoy_local() + timedelta(days=7)   # fecha máxima de plazo de las cotizaciones de prueba


class PrecioFijo(PrecioSugeridoProvider):
    def __init__(self, precio="1000"): self.precio = D(precio)
    def obtener_precio(self, nombre, unidad): return self.precio


class PrecioCaido(PrecioSugeridoProvider):
    def obtener_precio(self, nombre, unidad): raise PrecioNoDisponible("sin red")


# ---------- Req. 6: regla de clasificación ----------
@pytest.mark.parametrize("ofrecido,esperado", [
    ("1250", "OPCIONADA"), ("1250.01", "RECHAZADA"), ("500", "OPCIONADA"), ("499.99", "SOSPECHOSA"),
    ("1000", "OPCIONADA"), ("2000", "RECHAZADA"), ("100", "SOSPECHOSA"),
])
def test_clasificar_precio_limites(ofrecido, esperado):
    assert clasificar_precio(D(ofrecido), D("1000"), D(25), D(50)) == esperado


def test_umbrales_son_parametros(db):
    ParameterService(db).set_value("rechazo_sobreprecio", "10")
    assert clasificar_precio(D("1150"), D("1000"), ParameterService(db).get_decimal("rechazo_sobreprecio"), D(50)) == "RECHAZADA"


def test_parametros_validan(db):
    svc = ParameterService(db)
    for clave, valor in [("umbral_alarma_inventario", "abc"), ("umbral_alarma_inventario", "0"),
                         ("hora_descuento_diario", "25:00"), ("color_primario", "verde"), ("no_existe", "1")]:
        with pytest.raises(ValueError):
            svc.set_value(clave, valor)
    assert svc.set_value("hora_descuento_diario", "22:30").value == "22:30"


# ---------- Req. 2: pedidos ----------
def test_pedido_calcula_total_y_valida(db, datos):
    svc = PedidoService(db)
    pedido = svc.create_order(branch_id=datos["sucursal"].id, waiter_id=datos["mesero"].id,
                              items=[(datos["plato"].id, 2), (datos["plato"].id, 1)], table_label="12",
                              actor_id=datos["mesero"].id)
    assert pedido.total == D("60000") and len(pedido.items) == 1 and pedido.items[0].quantity == 3
    assert pedido.table_label == "12" and pedido.status == PedidoEstado.REGISTRADO
    with pytest.raises(ValueError):
        svc.create_order(branch_id=datos["sucursal"].id, waiter_id=None, items=[], table_label="1")
    with pytest.raises(ValueError, match="no está disponible"):
        svc.create_order(branch_id=datos["sucursal"].id, waiter_id=None, items=[(datos["inactivo"].id, 1)],
                         table_label="1")
    with pytest.raises(ValueError):
        svc.create_order(branch_id=datos["sucursal"].id, waiter_id=None, items=[(datos["plato"].id, 0)],
                         table_label="1")
    for sin_mesa in (None, "", "   "):
        with pytest.raises(ValueError, match="mesa"):
            svc.create_order(branch_id=datos["sucursal"].id, waiter_id=None, items=[(datos["plato"].id, 1)],
                             table_label=sin_mesa)
    assert db.query(AuditLog).filter_by(action="CREAR_PEDIDO").count() == 1


# ---------- Req. 4: descuento diario y alarma 25% ----------
def _pedido(db, datos, cantidad, estado=PedidoEstado.PREPARADO):
    """Pedido de `cantidad` platos; por defecto ya PREPARADO (consume inventario en el descuento diario)."""
    svc = PedidoService(db)
    pedido = svc.create_order(branch_id=datos["sucursal"].id, waiter_id=datos["mesero"].id,
                              items=[(datos["plato"].id, cantidad)], table_label="1", actor_id=datos["mesero"].id)
    if estado != PedidoEstado.REGISTRADO:
        svc.change_status(pedido.id, estado, actor_id=datos["jefe"].id)
    return pedido


def test_descuento_diario_alarma_e_idempotencia(db, datos):
    inv = InventarioService(db); sid = datos["sucursal"].id
    inv.set_stock(branch_id=sid, ingredient_id=datos["arroz"].id, current_qty=10, reference_qty=10)
    inv.set_stock(branch_id=sid, ingredient_id=datos["pollo"].id, current_qty=10, reference_qty=10)
    _pedido(db, datos, 10)   # arroz 2.0, pollo 3.0
    r = inv.run_daily_discount()
    stock = {i.ingredient.name: i.current_qty for i in inv.list_items(sid)}
    assert (stock["Arroz"], stock["Pollo"]) == (D("8"), D("7"))
    assert r.pedidos_procesados == 1 and r.alarmas_nuevas == 0
    # segundo run no vuelve a descontar
    assert inv.run_daily_discount().pedidos_procesados == 0
    assert {i.ingredient.name: i.current_qty for i in inv.list_items(sid)}["Arroz"] == D("8")
    # más consumo: pollo baja a 2.4 (≤ 25% de 10) → alarma + correo al jefe
    _pedido(db, datos, 15)   # pollo -4.5 → 2.5 (exactamente 25%: debe alarmar)
    r = inv.run_daily_discount()
    assert r.alarmas_nuevas >= 1
    alarmas = inv.list_alarms(sid)
    assert any(a.ingredient.name == "Pollo" for a in alarmas)
    assert db.query(EmailLog).filter_by(to_address="jefe@t.co").count() >= 1
    assert db.query(EmailLog).first().body_hash and len(db.query(EmailLog).first().body_hash) == 64
    # no duplica la alarma abierta
    n = len(alarmas); _pedido(db, datos, 1); inv.run_daily_discount()
    assert len(inv.list_alarms(sid)) == n
    # reponer stock resuelve la alarma
    inv.set_stock(branch_id=sid, ingredient_id=datos["pollo"].id, current_qty=10)
    assert not any(a.ingredient.name == "Pollo" for a in inv.list_alarms(sid))


def test_descuento_diario_detecta_stock_bajo_aunque_no_haya_pedidos(db, datos):
    inv = InventarioService(db)
    sid = datos["sucursal"].id
    # Simula datos preexistentes en BD, anteriores a la creación automática de alarmas.
    db.add(InventoryItem(branch_id=sid, ingredient_id=datos["arroz"].id,
                         current_qty=D("1"), reference_qty=D("10")))
    db.commit()
    assert inv.list_alarms(sid) == []
    resumen = inv.run_daily_discount()
    assert resumen.pedidos_procesados == 0
    assert resumen.alarmas_nuevas == 1
    assert any(a.ingredient.name == "Arroz" for a in inv.list_alarms(sid))


def test_descuento_sin_inventario_y_faltante(db, datos):
    inv = InventarioService(db); sid = datos["sucursal"].id
    inv.set_stock(branch_id=sid, ingredient_id=datos["arroz"].id, current_qty=1, reference_qty=10)
    _pedido(db, datos, 10)  # arroz necesita 2 (hay 1) → faltante; pollo sin inventario
    r = inv.run_daily_discount()
    assert "Arroz" in r.faltantes and any("Pollo" in s for s in r.sin_inventario)
    assert inv.list_items(sid)[0].current_qty == D("0")      # nunca negativo
    # los faltantes quedan guardados y se pueden consultar después de la ejecución
    faltantes = {(f.ingredient.name, f.reason): f.missing_qty for f in inv.list_shortages(sid)}
    assert faltantes == {("Arroz", FaltanteMotivo.STOCK_INSUFICIENTE): D("1.000"),
                         ("Pollo", FaltanteMotivo.SIN_INVENTARIO): D("3.000")}
    # ambos productos quedan con alarma abierta (el sin-registro también avisa) y correo al jefe
    assert {a.ingredient.name for a in inv.list_alarms(sid)} == {"Arroz", "Pollo"}
    assert db.query(EmailLog).filter_by(to_address="jefe@t.co").count() == 2
    # al reponer el stock se resuelven alarma y faltante de ese producto
    inv.set_stock(branch_id=sid, ingredient_id=datos["arroz"].id, current_qty=10)
    assert {f.ingredient.name for f in inv.list_shortages(sid)} == {"Pollo"}


# ---------- Req. 3 y 5: solicitudes + Facade ----------
def _solicitud(db, datos, arroz="5", pollo="2"):
    return SolicitudService(db).create_request(
        branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id,
        items=[(datos["arroz"].id, D(arroz)), (datos["pollo"].id, D(pollo))], actor_id=datos["jefe"].id)


def test_facade_orquesta_cotizacion(db, datos, tmp_path):
    s1, s2 = _solicitud(db, datos), _solicitud(db, datos, "1", "1")
    facade = CompraFacade(db, provider=PrecioFijo(), pdf=PdfService(str(tmp_path)))
    q = facade.generar_solicitud_cotizacion(request_ids=[s1.id, s2.id], supplier_id=datos["prov"].id, deadline=PLAZO, actor_id=datos["aux"].id)
    assert q.status == "ENVIADA" and len(q.items) == 2
    assert {i.ingredient.name: i.quantity for i in q.items} == {"Arroz": D("6"), "Pollo": D("3")}   # consolidado
    assert all(i.standard_unit_price == D("1000") for i in q.items)
    assert q.pdf_path and (tmp_path / f"cotizacion_{q.id}.pdf").read_bytes().startswith(b"%PDF")
    assert s1.status == s2.status == SolicitudEstado.EN_TRAMITE
    assert q.email_status == EnvioEstado.ENVIADO and q.email_sent_at and q.email_error is None
    assert db.query(EmailLog).filter_by(to_address="prov@t.co").count() == 1
    assert db.query(AuditLog).filter_by(action="GENERAR_COTIZACION").count() == 1
    # una solicitud EN_TRAMITE sigue aceptando ofertas de otro proveedor, pero no la misma cotización repetida
    otro = Supplier(name="Otro proveedor", email="otro@t.co"); db.add(otro); db.commit()
    q2 = facade.generar_solicitud_cotizacion(request_ids=[s1.id, s2.id], supplier_id=otro.id, deadline=PLAZO)
    assert q2.id != q.id and q2.supplier_id == otro.id
    with pytest.raises(ValueError, match="mismas líneas"):
        facade.generar_solicitud_cotizacion(request_ids=[s1.id, s2.id], supplier_id=otro.id, deadline=PLAZO)


def test_facade_tolera_ministerio_caido_y_registra_errores_inesperados(db, datos, tmp_path):
    s = _solicitud(db, datos)
    q = CompraFacade(db, provider=PrecioCaido(), pdf=PdfService(str(tmp_path))).generar_solicitud_cotizacion(
        request_ids=[s.id], supplier_id=datos["prov"].id, deadline=PLAZO)
    assert all(i.standard_unit_price is None for i in q.items)
    # sin precio estándar no se puede validar mientras el Ministerio siga caído
    with pytest.raises(ValueError, match="precio estándar"):
        CotizacionService(db, provider=PrecioCaido()).validate_quotation(
            q.id, {i.id: D("1000") for i in q.items})
    # error inesperado → ErrorLog persistido y la excepción se propaga
    class Roto(PdfService):
        def generar_cotizacion(self, quotation): raise RuntimeError("disco lleno")
    s2 = _solicitud(db, datos)
    with pytest.raises(RuntimeError):
        CompraFacade(db, provider=PrecioFijo(), pdf=Roto(str(tmp_path))).generar_solicitud_cotizacion(
            request_ids=[s2.id], supplier_id=datos["prov"].id, deadline=PLAZO)
    assert db.query(ErrorLog).filter(ErrorLog.message.like("%disco lleno%")).count() == 1
    db.refresh(s2)
    assert s2.status == SolicitudEstado.PENDIENTE   # nada quedó a medias


# ---------- Req. 6 y 7: validación + orden de compra ----------
def _cotizacion(db, datos, tmp_path):
    s = _solicitud(db, datos)
    return CompraFacade(db, provider=PrecioFijo("1000"), pdf=PdfService(str(tmp_path))).generar_solicitud_cotizacion(
        request_ids=[s.id], supplier_id=datos["prov"].id, deadline=PLAZO, actor_id=datos["aux"].id)


def test_validacion_peor_caso_y_orden_de_compra(db, datos, tmp_path):
    svc = CotizacionService(db, provider=PrecioFijo())
    q = _cotizacion(db, datos, tmp_path)
    a, b = q.items
    out = svc.validate_quotation(q.id, {a.id: D("1100"), b.id: D("900")}, actor_id=datos["director"].id)
    assert out.status == CotizacionEstado.OPCIONADA and out.validated_by == datos["director"].id
    with pytest.raises(ValueError, match="ya fue validada"):
        svc.validate_quotation(q.id, {a.id: D("1"), b.id: D("1")})
    oc = OrdenCompraService(db).create_from_quotation(q.id, actor_id=datos["director"].id)
    assert oc.total == D("1100") * a.quantity + D("900") * b.quantity
    with pytest.raises(ValueError, match="ya tiene"):
        OrdenCompraService(db).create_from_quotation(q.id)


def test_cotizacion_rechazada_o_sospechosa_no_genera_oc(db, datos, tmp_path):
    svc = CotizacionService(db, provider=PrecioFijo())
    q1 = _cotizacion(db, datos, tmp_path); a, b = q1.items
    assert svc.validate_quotation(q1.id, {a.id: D("1100"), b.id: D("2000")}).status == "RECHAZADA"
    q2 = _cotizacion(db, datos, tmp_path); a, b = q2.items
    assert svc.validate_quotation(q2.id, {a.id: D("1100"), b.id: D("100")}).status == "SOSPECHOSA"
    q3 = _cotizacion(db, datos, tmp_path); a, b = q3.items
    assert svc.validate_quotation(q3.id, {a.id: D("2000"), b.id: D("100")}).status == "RECHAZADA"  # rechazo pesa más
    for q in (q1, q2, q3):
        with pytest.raises(ValueError, match="OPCIONADAS"):
            OrdenCompraService(db).create_from_quotation(q.id)
    q4 = _cotizacion(db, datos, tmp_path)
    with pytest.raises(ValueError, match="todas las líneas"):
        svc.validate_quotation(q4.id, {q4.items[0].id: D("1000")})


# ---------- Req. 8: KPI ----------
def test_kpi_resumen(db, datos):
    _pedido(db, datos, 2); _pedido(db, datos, 1); _pedido(db, datos, 5, estado=PedidoEstado.REGISTRADO)
    k = KpiService(db).summary(days=7)
    assert k["pedidos"] == 3 and k["ventas_totales"] == D("160000")
    assert k["platos_mas_vendidos"][0] == {"plato": "Arroz con pollo", "unidades": 8}
    assert k["pedidos_pendientes_de_descuento"] == 2   # el REGISTRADO no cuenta: aún no consumió ingredientes and len(k["ventas_por_dia"]) == 1


# ---------- Seguridad / usuarios ----------
def test_politica_de_contrasenas():
    for mala in ["corta1A", "sinmayuscula1", "SINMINUSCULA1", "SinNumeroAqui"]:
        with pytest.raises(ValueError):
            validate_password_policy(mala)
    # El enunciado (RNF-SEG-03) no exige símbolo: mayúscula + minúscula + número + 8 caracteres bastan.
    validate_password_policy("Abcdefg1")
    validate_password_policy("ClaveSegura1!")


def test_crear_usuario_aplica_politica_y_sucursal(db, datos):
    svc = UserService(db)
    with pytest.raises(ValueError):
        svc.create_user(full_name="X Y", email="x@t.co", password="debil", role="mesero", actor_id=datos["admin"].id)
    u = svc.create_user(full_name="Nuevo", email="NUEVO@t.co", password="ClaveSegura1!", role="mesero", actor_id=datos["admin"].id)
    assert u.email == "nuevo@t.co" and u.branch_id == datos["sucursal"].id
    with pytest.raises(ValueError, match="último administrador"):
        svc.set_active(datos["admin"].id, active=False, actor_id=datos["jefe"].id)


# =====================================================================================================
# Grupo 1: correcciones de lógica del negocio
# =====================================================================================================
from app.core import units
from app.models.branch import Branch
from app.models.brand import Brand
from app.models.dish import Dish
from app.models.dish_ingredient import DishIngredient
from app.models.inventory import InventoryShortage
from app.models.order import OrderItemIngredient
from app.schemas.menu import DishCreate, IngredientItem
from app.services.menu_service import MenuService


# ---------- Menú por sucursal ----------
def test_cada_sucursal_tiene_su_propio_menu(db, datos):
    sur = Branch(name="Sur"); db.add(sur); db.commit()
    menu = MenuService(db)
    cuerpo = lambda nombre: DishCreate(name=nombre, price=D("9000"), category_id=datos["plato"].category_id,
                                       ingredients=[IngredientItem(ingredient_id=datos["arroz"].id, quantity=D("0.1"))])
    plato_sur = menu.create_dish(cuerpo("Sancocho Sur"), branch_id=sur.id, actor_id=datos["admin"].id)
    assert plato_sur.branch_id == sur.id
    assert {d.name for d in menu.list_dishes(sur.id)} == {"Sancocho Sur"}
    assert "Sancocho Sur" not in {d.name for d in menu.list_dishes(datos["sucursal"].id)}
    with pytest.raises(ValueError, match="sucursal"):
        menu.create_dish(cuerpo("Sin sucursal"), branch_id=None, actor_id=datos["admin"].id)


def test_pedido_rechaza_plato_de_otra_sucursal(db, datos):
    sur = Branch(name="Sur"); db.add(sur); db.commit()
    ajeno = MenuService(db).create_dish(
        DishCreate(name="Plato Sur", price=D("5000"), category_id=datos["plato"].category_id,
                   ingredients=[IngredientItem(ingredient_id=datos["arroz"].id, quantity=D("0.1"))]),
        branch_id=sur.id, actor_id=datos["admin"].id)
    with pytest.raises(ValueError, match="no pertenece"):
        PedidoService(db).create_order(branch_id=datos["sucursal"].id, waiter_id=None,
                                       items=[(ajeno.id, 1)], table_label="3")


# ---------- Estados del pedido y descuento ----------
def test_pedido_registrado_no_descuenta_y_preparado_si(db, datos):
    inv = InventarioService(db); sid = datos["sucursal"].id
    inv.set_stock(branch_id=sid, ingredient_id=datos["arroz"].id, current_qty=10, reference_qty=10)
    inv.set_stock(branch_id=sid, ingredient_id=datos["pollo"].id, current_qty=10, reference_qty=10)
    pedido = _pedido(db, datos, 10, estado=PedidoEstado.REGISTRADO)
    assert inv.run_daily_discount().pedidos_procesados == 0 and pedido.processed_at is None
    PedidoService(db).change_status(pedido.id, PedidoEstado.PREPARADO, actor_id=datos["jefe"].id)
    assert pedido.prepared_at is not None
    assert inv.run_daily_discount().pedidos_procesados == 1
    stock = {i.ingredient.name: i.current_qty for i in inv.list_items(sid)}
    assert (stock["Arroz"], stock["Pollo"]) == (D("8"), D("7"))
    # pasar a VENDIDO después de descontado no vuelve a descontar
    PedidoService(db).change_status(pedido.id, PedidoEstado.VENDIDO, actor_id=datos["mesero"].id)
    assert inv.run_daily_discount().pedidos_procesados == 0
    assert {i.ingredient.name: i.current_qty for i in inv.list_items(sid)}["Arroz"] == D("8")


def test_pedido_vendido_directo_descuenta_una_sola_vez_y_cancelado_no(db, datos):
    inv = InventarioService(db); sid = datos["sucursal"].id
    inv.set_stock(branch_id=sid, ingredient_id=datos["arroz"].id, current_qty=10, reference_qty=10)
    inv.set_stock(branch_id=sid, ingredient_id=datos["pollo"].id, current_qty=10, reference_qty=10)
    _pedido(db, datos, 5, estado=PedidoEstado.VENDIDO)       # REGISTRADO → VENDIDO
    cancelado = _pedido(db, datos, 50, estado=PedidoEstado.CANCELADO)
    assert cancelado.cancelled_at is not None
    assert inv.run_daily_discount().pedidos_procesados == 1
    assert {i.ingredient.name: i.current_qty for i in inv.list_items(sid)}["Arroz"] == D("9")


def test_transiciones_invalidas_de_pedido(db, datos):
    svc = PedidoService(db)
    preparado = _pedido(db, datos, 1)
    with pytest.raises(ValueError, match="PREPARADO a CANCELADO"):
        svc.change_status(preparado.id, PedidoEstado.CANCELADO)       # ya consumió ingredientes
    vendido = _pedido(db, datos, 1, estado=PedidoEstado.VENDIDO)
    with pytest.raises(ValueError):
        svc.change_status(vendido.id, PedidoEstado.PREPARADO)
    with pytest.raises(ValueError, match="no existe"):
        svc.change_status(vendido.id, PedidoEstado.VENDIDO, branch_id=9999)


# ---------- Receta copiada y unidades ----------
def test_pedido_descuenta_la_receta_vigente_al_registrarlo(db, datos):
    inv = InventarioService(db); sid = datos["sucursal"].id
    inv.set_stock(branch_id=sid, ingredient_id=datos["arroz"].id, current_qty=10, reference_qty=10)
    inv.set_stock(branch_id=sid, ingredient_id=datos["pollo"].id, current_qty=10, reference_qty=10)
    pedido = _pedido(db, datos, 10)                    # receta: arroz 0.2, pollo 0.3 por plato
    copia = {(c.ingredient_id): c.quantity for c in pedido.items[0].ingredients}
    assert copia == {datos["arroz"].id: D("0.200"), datos["pollo"].id: D("0.300")}
    for receta in datos["plato"].ingredients:          # el jefe cambia la receta DESPUÉS del pedido
        receta.quantity = D("5")
    db.commit()
    inv.run_daily_discount()
    stock = {i.ingredient.name: i.current_qty for i in inv.list_items(sid)}
    assert (stock["Arroz"], stock["Pollo"]) == (D("8"), D("7"))   # se usó la receta original


def test_descuento_respeta_unidades_de_medida(db, datos):
    inv = InventarioService(db); sid = datos["sucursal"].id
    inv.set_stock(branch_id=sid, ingredient_id=datos["arroz"].id, current_qty=10, reference_qty=10)   # kg
    plato = Dish(name="Arroz solo", price=D("3000"), category_id=datos["plato"].category_id, is_active=True,
                 branch_id=sid)
    plato.ingredients.append(DishIngredient(ingredient_id=datos["arroz"].id, quantity=D("200"), unit="g"))
    db.add(plato); db.commit()
    svc = PedidoService(db)
    pedido = svc.create_order(branch_id=sid, waiter_id=datos["mesero"].id, items=[(plato.id, 5)], table_label="2")
    svc.change_status(pedido.id, PedidoEstado.PREPARADO)
    inv.run_daily_discount()
    assert inv.list_items(sid)[0].current_qty == D("9")       # 5 × 200 g = 1 kg


def test_receta_con_unidad_incompatible_se_rechaza(db, datos):
    with pytest.raises(ValueError, match="no es compatible"):
        MenuService(db).create_dish(
            DishCreate(name="Raro", price=D("1000"), category_id=datos["plato"].category_id,
                       ingredients=[IngredientItem(ingredient_id=datos["arroz"].id, quantity=D("2"), unit="unidad")]),
            branch_id=datos["sucursal"].id, actor_id=datos["jefe"].id)


def test_conversion_de_unidades():
    assert units.convertir(200, "g", "kg") == D("0.2")
    assert units.convertir(1.5, "kg", "g") == D("1500")
    assert units.convertir(500, "ml", "l") == D("0.5")
    assert units.convertir(3, "unidades", "u") == D("3")
    with pytest.raises(ValueError):
        units.convertir(1, "kg", "unidad")
    assert units.a_unidad_de_familia(250, "g") == (D("0.25"), "kg")


# ---------- Marcas, varios proveedores y cobertura ----------
def test_cotizacion_conserva_marcas_por_separado(db, datos, tmp_path):
    diana, roa = Brand(name="Diana"), Brand(name="Roa"); db.add_all([diana, roa]); db.commit()
    s = SolicitudService(db).create_request(
        branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id, actor_id=datos["jefe"].id,
        items=[(datos["arroz"].id, D("10"), diana.id), (datos["arroz"].id, D("5"), roa.id),
               (datos["arroz"].id, D("3")), (datos["arroz"].id, D("2"), diana.id)])
    q = CompraFacade(db, provider=PrecioFijo(), pdf=PdfService(str(tmp_path))).generar_solicitud_cotizacion(
        request_ids=[s.id], supplier_id=datos["prov"].id, deadline=PLAZO)
    lineas = {(i.brand.name if i.brand else None): i.quantity for i in q.items}
    assert lineas == {"Diana": D("12"), "Roa": D("5"), None: D("3")}     # misma marca se suma; sin marca aparte
    for i in q.items:                                                       # cada línea recuerda su origen
        assert {r.brand_id for r in i.request_items} == {i.brand_id}


def test_correo_y_pdf_incluyen_la_marca(db, datos, tmp_path, monkeypatch):
    from app.core.config import settings
    diana = Brand(name="Diana"); db.add(diana); db.commit()
    monkeypatch.setattr(settings, "email_backend", "log")
    s = SolicitudService(db).create_request(
        branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id, actor_id=datos["jefe"].id,
        items=[(datos["arroz"].id, D("10"), diana.id), (datos["pollo"].id, D("2"))])
    enviados = []
    class Espia:
        def enviar(self, destino, mensaje, asunto="", adjunto=None):
            enviados.append(mensaje); return True
    from app.factories.notificador import NotificadorFactory
    monkeypatch.setattr(NotificadorFactory, "crear", staticmethod(lambda tipo, db=None: Espia()))
    q = CompraFacade(db, provider=PrecioFijo(), pdf=PdfService(str(tmp_path))).generar_solicitud_cotizacion(
        request_ids=[s.id], supplier_id=datos["prov"].id, deadline=PLAZO)
    assert "Marca: Diana" in enviados[0] and "Marca: Sin marca" in enviados[0]
    assert (tmp_path / f"cotizacion_{q.id}.pdf").stat().st_size > 0


def test_solicitud_pasa_a_en_tramite_solo_cuando_todas_sus_lineas_estan_cotizadas(db, datos, tmp_path):
    s = _solicitud(db, datos)
    arroz = next(i for i in s.items if i.ingredient_id == datos["arroz"].id)
    pollo = next(i for i in s.items if i.ingredient_id == datos["pollo"].id)
    facade = CompraFacade(db, provider=PrecioFijo(), pdf=PdfService(str(tmp_path)))
    facade.generar_solicitud_cotizacion(request_ids=[s.id], supplier_id=datos["prov"].id, deadline=PLAZO,
                                        request_item_ids=[arroz.id])
    db.refresh(s)
    assert s.status == SolicitudEstado.PENDIENTE                # falta cotizar el pollo
    otro = Supplier(name="Otro", email="otro@t.co"); db.add(otro); db.commit()
    facade.generar_solicitud_cotizacion(request_ids=[s.id], supplier_id=otro.id, deadline=PLAZO,
                                        request_item_ids=[pollo.id])
    db.refresh(s)
    assert s.status == SolicitudEstado.EN_TRAMITE
    with pytest.raises(ValueError, match="no pertenecen"):
        facade.generar_solicitud_cotizacion(request_ids=[s.id], supplier_id=datos["prov"].id, deadline=PLAZO,
                                            request_item_ids=[999999])


# ---------- Precios del Ministerio: total sugerido ----------
def test_total_sugerido_de_la_solicitud(db, datos, tmp_path):
    s = _solicitud(db, datos, arroz="10", pollo="5")
    assert s.suggested_total is None
    CompraFacade(db, provider=PrecioFijo("4000"), pdf=PdfService(str(tmp_path))).generar_solicitud_cotizacion(
        request_ids=[s.id], supplier_id=datos["prov"].id, deadline=PLAZO)
    db.refresh(s)
    assert s.suggested_total == D("60000.00") and s.suggested_total_at is not None   # (10 + 5) × 4000
    assert all(i.standard_unit_price == D("4000") for i in s.items)


def test_total_sugerido_se_completa_al_validar_si_el_ministerio_estaba_caido(db, datos, tmp_path):
    s = _solicitud(db, datos, arroz="2", pollo="1")
    q = CompraFacade(db, provider=PrecioCaido(), pdf=PdfService(str(tmp_path))).generar_solicitud_cotizacion(
        request_ids=[s.id], supplier_id=datos["prov"].id, deadline=PLAZO)
    db.refresh(s)
    assert s.suggested_total is None                                   # sin precios no se inventa un total
    CotizacionService(db, provider=PrecioFijo("1000")).validate_quotation(q.id, {i.id: D("1000") for i in q.items})
    db.refresh(s)
    assert s.suggested_total == D("3000.00")
    assert db.query(ErrorLog).filter(ErrorLog.origin.like("%precio_ministerio%")).count() == 0


def test_consulta_fallida_al_validar_queda_registrada_y_no_cambia_nada(db, datos, tmp_path):
    q = CompraFacade(db, provider=PrecioCaido(), pdf=PdfService(str(tmp_path))).generar_solicitud_cotizacion(
        request_ids=[_solicitud(db, datos).id], supplier_id=datos["prov"].id, deadline=PLAZO)
    with pytest.raises(ValueError, match="precio estándar"):
        CotizacionService(db, provider=PrecioCaido()).validate_quotation(q.id, {i.id: D("1000") for i in q.items})
    db.refresh(q)
    assert q.status == CotizacionEstado.ENVIADA and all(i.offered_unit_price is None for i in q.items)
    assert db.query(ErrorLog).filter(ErrorLog.origin.like("%precio_ministerio%")).count() == 1


# ---------- Correo: resultado persistente ----------
def test_fallo_de_correo_queda_registrado_en_la_cotizacion(db, datos, tmp_path, monkeypatch):
    from app.core.config import settings
    solicitud = _solicitud(db, datos)      # antes de simular el fallo: su correo de confirmación sí se entrega
    monkeypatch.setattr(settings, "email_backend", "smtp")
    monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
    monkeypatch.setattr(settings, "smtp_port", 1)            # nadie escucha: la entrega falla
    q = CompraFacade(db, provider=PrecioFijo(), pdf=PdfService(str(tmp_path))).generar_solicitud_cotizacion(
        request_ids=[solicitud.id], supplier_id=datos["prov"].id, deadline=PLAZO)
    db.refresh(q)
    assert q.email_status == EnvioEstado.FALLIDO and q.email_error and q.email_sent_at is None
    assert q.status == CotizacionEstado.ENVIADA              # la cotización existe aunque el correo falló
    assert db.query(EmailLog).filter_by(delivered=False).count() == 1


# ---------- Orden de compra ----------
def test_orden_de_compra_solo_con_cotizacion_opcionada_y_total_correcto(db, datos, tmp_path):
    svc = CotizacionService(db, provider=PrecioFijo())
    q = _cotizacion(db, datos, tmp_path)
    with pytest.raises(ValueError, match="OPCIONADAS"):
        OrdenCompraService(db).create_from_quotation(q.id)           # aún ENVIADA
    a, b = q.items
    svc.validate_quotation(q.id, {a.id: D("1250"), b.id: D("500")})  # límites exactos: ambas OPCIONADAS
    assert [i.status for i in q.items] == ["OPCIONADA", "OPCIONADA"]
    oc = OrdenCompraService(db).create_from_quotation(q.id)
    assert oc.total == D("1250") * a.quantity + D("500") * b.quantity


# ---------- Inventario: sin registro ----------
def test_ingrediente_sin_registro_de_inventario_deja_faltante_y_alarma(db, datos):
    inv = InventarioService(db); sid = datos["sucursal"].id
    _pedido(db, datos, 10)                                  # no hay inventario de nada
    r = inv.run_daily_discount()
    assert r.pedidos_procesados == 1 and r.faltantes_registrados == 2
    assert {(f.ingredient.name, f.reason) for f in inv.list_shortages(sid)} == {
        ("Arroz", FaltanteMotivo.SIN_INVENTARIO), ("Pollo", FaltanteMotivo.SIN_INVENTARIO)}
    assert len(inv.list_alarms(sid)) == 2
    assert inv.run_daily_discount().pedidos_procesados == 0   # no se reprocesa ni se duplican alarmas
    assert len(inv.list_alarms(sid)) == 2


# ---------- BAM: demanda por cantidad total ----------
def test_demanda_se_mide_por_cantidad_total_y_no_por_numero_de_solicitudes(db, datos):
    sp = SolicitudService(db)
    for _ in range(10):
        sp.create_request(branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id, actor_id=datos["jefe"].id,
                          items=[(datos["arroz"].id, D("10"))])           # 10 solicitudes, 100 kg
    for _ in range(5):
        sp.create_request(branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id, actor_id=datos["jefe"].id,
                          items=[(datos["pollo"].id, D("40"))])           # 5 solicitudes, 200 kg
    k = KpiService(db).business_kpis()
    top = k["producto_mayor_demanda_mes"]
    assert top["producto"] == "Pollo" and top["cantidad"] == D("200") and top["solicitudes"] == 5
    arroz = next(p for p in k["ranking_productos_mes"] if p["producto"] == "Arroz")
    assert arroz["cantidad"] == D("100") and arroz["solicitudes"] == 10
    sucursal = k["restaurante_mayor_demanda_mes"]
    assert sucursal["cantidad"] == D("300") and sucursal["solicitudes"] == 15 and sucursal["unidad"] == "kg"


# --- Req. 3: correo de confirmación al registrar la solicitud ---------------------------------------
class _NotificadorFalso:
    def __init__(self, falla=False):
        self.enviados, self.falla = [], falla

    def enviar(self, destino, mensaje, asunto="", adjunto=None):
        if self.falla:
            raise RuntimeError("SMTP caído")
        self.enviados.append((destino, asunto, mensaje))
        return True


def test_solicitud_envia_correo_de_confirmacion_al_solicitante(db, datos):
    from app.services.solicitud_service import SolicitudService
    falso = _NotificadorFalso()
    solicitud = SolicitudService(db, notificador=falso).create_request(
        branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id,
        items=[(datos["arroz"].id, 5)], actor_id=datos["jefe"].id)
    assert solicitud.status == "PENDIENTE"
    assert len(falso.enviados) == 1
    destino, asunto, mensaje = falso.enviados[0]
    assert destino == "jefe@t.co"
    assert f"N.º {solicitud.id}" in asunto and "PENDIENTE" in asunto
    assert "Arroz" in mensaje and "5 kg" in mensaje


def test_fallo_del_correo_no_revierte_la_solicitud(db, datos):
    from app.services.solicitud_service import SolicitudService
    solicitud = SolicitudService(db, notificador=_NotificadorFalso(falla=True)).create_request(
        branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id,
        items=[(datos["arroz"].id, 2)], actor_id=datos["jefe"].id)
    assert SolicitudService(db).get_request(solicitud.id).status == "PENDIENTE"


def test_solicitud_deja_registro_de_correo(db, datos):
    from app.models.system_log import EmailLog
    from app.services.solicitud_service import SolicitudService
    SolicitudService(db).create_request(
        branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id,
        items=[(datos["arroz"].id, 1)], actor_id=datos["jefe"].id)
    log = db.query(EmailLog).filter(EmailLog.to_address == "jefe@t.co").one()
    assert "PENDIENTE" in log.subject and log.delivered


# --- Req. 3: unidad de la cantidad en la solicitud (lista desplegable) -------------------------------
def test_solicitud_convierte_la_unidad_a_la_base_del_producto(db, datos):
    from decimal import Decimal
    from app.services.solicitud_service import SolicitudService
    sol = SolicitudService(db).create_request(
        branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id, actor_id=datos["jefe"].id,
        items=[(datos["arroz"].id, 500, None, "g"), (datos["pollo"].id, 2, None, "lb")])
    cantidades = {i.ingredient.name: Decimal(str(i.quantity)) for i in sol.items}
    assert cantidades["Arroz"] == Decimal("0.500")      # 500 g = 0,5 kg
    assert cantidades["Pollo"] == Decimal("0.907")      # 2 lb ≈ 0,907 kg


def test_solicitud_sin_unidad_usa_la_base(db, datos):
    from decimal import Decimal
    from app.services.solicitud_service import SolicitudService
    sol = SolicitudService(db).create_request(
        branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id, actor_id=datos["jefe"].id,
        items=[(datos["arroz"].id, 3)])
    assert Decimal(str(sol.items[0].quantity)) == Decimal("3")


def test_solicitud_suma_lineas_repetidas_en_unidades_distintas(db, datos):
    from decimal import Decimal
    from app.services.solicitud_service import SolicitudService
    sol = SolicitudService(db).create_request(
        branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id, actor_id=datos["jefe"].id,
        items=[(datos["arroz"].id, 1, None, "kg"), (datos["arroz"].id, 500, None, "g")])
    assert len(sol.items) == 1
    assert Decimal(str(sol.items[0].quantity)) == Decimal("1.500")


def test_solicitud_rechaza_unidad_incompatible_y_no_deja_registro(db, datos):
    import pytest
    from app.models.food_request import FoodRequest
    from app.services.solicitud_service import SolicitudService
    antes = db.query(FoodRequest).count()
    with pytest.raises(ValueError, match="no es compatible"):
        SolicitudService(db).create_request(
            branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id, actor_id=datos["jefe"].id,
            items=[(datos["arroz"].id, 2, None, "litros")])
    assert db.query(FoodRequest).count() == antes


def test_esquema_de_solicitud_acepta_unidad_opcional():
    from app.schemas.operations import FoodRequestCreate
    con = FoodRequestCreate(items=[{"ingredient_id": 1, "quantity": "2", "unit": "lb"}])
    sin = FoodRequestCreate(items=[{"ingredient_id": 1, "quantity": "2"}])
    assert con.items[0].unit == "lb" and sin.items[0].unit is None
