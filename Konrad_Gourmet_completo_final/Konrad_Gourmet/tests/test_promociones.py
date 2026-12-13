"""Requerimiento 7: tendencias y promociones por correo a los jefes de cocina."""

import json
from decimal import Decimal

import pytest

from app.factories.notificador import Notificador
from app.integrations.tendencias import (Tendencia, TendenciasArchivoAdapter, TendenciasNoDisponibles,
                                         TendenciasProvider)
from app.models.audit_log import AuditLog
from app.models.ingredient import Ingredient
from app.models.system_log import ErrorLog
from app.models.user import User
from app.services.parameter_service import ParameterService
from app.services.promocion_service import PromocionService
from app.services.solicitud_service import SolicitudService

D = Decimal


class Tendencias(TendenciasProvider):
    def __init__(self, *tendencias): self.tendencias = list(tendencias)
    def obtener(self): return self.tendencias


class Caidas(TendenciasProvider):
    def obtener(self): raise TendenciasNoDisponibles("sin red")


class Buzon(Notificador):
    def __init__(self, entrega=True): self.enviados, self.entrega = [], entrega
    def enviar(self, destino, mensaje, asunto="", adjunto=None):
        self.enviados.append((destino, mensaje, asunto)); return self.entrega


BOWLS = Tendencia("Instagram", "bowls saludables", ("arroz", "pollo", "aguacate"), 12400)
CASERO = Tendencia("TikTok", "almuerzo casero", ("frijol",), 9800)            # frijol no está en el catálogo
CORTA = Tendencia("X", "ruido", ("a", "ol"), 99999)                            # palabras demasiado cortas: no cuentan


def _solicitar(db, datos, ingrediente, veces=1):
    for _ in range(veces):
        SolicitudService(db).create_request(branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id,
                                            items=[(ingrediente.id, D("1"))], actor_id=datos["jefe"].id)


def test_tendencias_solo_cuentan_si_coinciden_con_el_catalogo(db, datos):
    analisis = PromocionService(db, Tendencias(BOWLS, CASERO, CORTA), Buzon()).analizar()
    assert [t["tema"] for t in analisis["tendencias"]] == ["bowls saludables"]
    assert analisis["tendencias"][0]["productos"] == ["Arroz", "Pollo"]


def test_coincidencia_ignora_tildes_y_mayusculas(db, datos):
    db.add(Ingredient(name="Plátano maduro", unit="kg")); db.commit()
    t = Tendencia("TikTok", "patacones", ("PLATANO",), 10)
    assert PromocionService(db, Tendencias(t), Buzon()).analizar()["tendencias"][0]["productos"] == ["Plátano maduro"]


def test_productos_mas_solicitados_y_descuento_parametrizado(db, datos):
    _solicitar(db, datos, datos["arroz"], 3); _solicitar(db, datos, datos["pollo"])
    ParameterService(db).set_value("descuento_promocion", "15")
    analisis = PromocionService(db, Tendencias(), Buzon()).analizar()
    assert analisis["mas_solicitados"][0]["producto"] == "Arroz" and analisis["descuento"] == D("15")


def test_envia_un_correo_por_jefe_activo_con_el_contenido(db, datos):
    db.add(User(full_name="Otra Jefa", email="jefa2@t.co", password_hash="x", role="jefe_cocina", is_active=True,
                branch_id=datos["sucursal"].id))
    db.add(User(full_name="Inactivo", email="off@t.co", password_hash="x", role="jefe_cocina", is_active=False,
                branch_id=datos["sucursal"].id)); db.commit()
    _solicitar(db, datos, datos["arroz"], 2)
    buzon = Buzon()
    r = PromocionService(db, Tendencias(BOWLS), buzon).enviar_promociones(actor_id=datos["director"].id)
    assert r == {"destinatarios": 2, "enviados": 2, "motivo": None}
    assert {d for d, _, _ in buzon.enviados} == {"jefe@t.co", "jefa2@t.co"}    # ni inactivos ni otros roles
    _, mensaje, asunto = buzon.enviados[0]
    assert "10% de descuento" in mensaje and "Arroz" in mensaje and "Instagram" in mensaje and "12,400" in mensaje
    assert "Promociones" in asunto
    assert db.query(AuditLog).filter_by(action="ENVIAR_PROMOCIONES").count() == 1


def test_sin_nada_que_ofrecer_no_envia_correos_vacios(db, datos):
    buzon = Buzon()
    r = PromocionService(db, Tendencias(), buzon).enviar_promociones()
    assert r["enviados"] == 0 and r["motivo"] and buzon.enviados == []


def test_fuente_de_tendencias_caida_no_impide_las_promociones(db, datos):
    _solicitar(db, datos, datos["arroz"])
    buzon = Buzon()
    r = PromocionService(db, Caidas(), buzon).enviar_promociones()
    assert r["enviados"] == 1 and "Productos destacados" not in buzon.enviados[0][1]
    assert db.query(ErrorLog).count() == 0


def test_cuenta_solo_los_correos_realmente_entregados(db, datos):
    _solicitar(db, datos, datos["arroz"])
    assert PromocionService(db, Tendencias(), Buzon(entrega=False)).enviar_promociones()["enviados"] == 0


def test_usa_el_notificador_de_correo_con_registro_y_hash(db, datos):
    from app.models.system_log import EmailLog
    _solicitar(db, datos, datos["arroz"])
    PromocionService(db, Tendencias()).enviar_promociones()          # notificador real por la Factory
    # El jefe también recibe la confirmación de su solicitud: aquí interesa el correo de promociones.
    log = db.query(EmailLog).filter(EmailLog.to_address == "jefe@t.co", EmailLog.subject.like("%Promociones%")).one()
    assert len(log.body_hash) == 64 and log.sent_at is not None


def test_adaptador_de_archivo(tmp_path):
    ok = tmp_path / "t.json"
    ok.write_text(json.dumps({"tendencias": [{"red": "X", "tema": "t", "palabras_clave": ["arroz"], "menciones": 5}]}))
    assert TendenciasArchivoAdapter(str(ok)).obtener() == [Tendencia("X", "t", ("arroz",), 5)]
    malo = tmp_path / "malo.json"; malo.write_text("{no es json")
    for ruta in (malo, tmp_path / "no_existe.json"):
        with pytest.raises(TendenciasNoDisponibles):
            TendenciasArchivoAdapter(str(ruta)).obtener()


def test_archivo_de_ejemplo_del_proyecto_es_valido():
    assert len(TendenciasArchivoAdapter("data/tendencias_redes.json").obtener()) >= 3


def test_parametros_de_promociones_validan(db):
    svc = ParameterService(db)
    for clave, valor in [("descuento_promocion", "0"), ("descuento_promocion", "101"), ("descuento_promocion", "x"),
                         ("hora_promociones", "8am")]:
        with pytest.raises(ValueError):
            svc.set_value(clave, valor)
    assert svc.set_value("descuento_promocion", "12.5").value == "12.5"
    assert svc.set_value("hora_promociones", "07:30").value == "07:30"
