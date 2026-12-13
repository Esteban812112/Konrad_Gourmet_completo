"""Servicio SOAP expuesto (RNF-INT-01): contrato, autenticación y protección contra XML malicioso."""

import xml.etree.ElementTree as ET
from decimal import Decimal

import pytest

from app.core.config import settings
from app.models.system_log import ErrorLog
from app.services.solicitud_service import SolicitudService
from app.soap.protocol import MAX_BYTES, NS, NS_SOAP
from app.soap.service import SoapService
from app.soap.wsdl import build_wsdl

CLAVE = "clave-de-prueba-123"


@pytest.fixture(autouse=True)
def clave(monkeypatch):
    monkeypatch.setattr(settings, "soap_api_key", CLAVE)


def sobre(numero="1", clave=CLAVE, operacion="ConsultarEstadoSolicitud") -> bytes:
    return (f'<?xml version="1.0" encoding="utf-8"?>'
            f'<soap:Envelope xmlns:soap="{NS_SOAP}" xmlns:tns="{NS}"><soap:Body>'
            f'<tns:{operacion}><tns:numero>{numero}</tns:numero><tns:clave>{clave}</tns:clave></tns:{operacion}>'
            f'</soap:Body></soap:Envelope>').encode("utf-8")


def fault(xml: bytes) -> str:
    return ET.fromstring(xml).find(f"{{{NS_SOAP}}}Body/{{{NS_SOAP}}}Fault/faultstring").text


@pytest.fixture()
def solicitud(db, datos):
    return SolicitudService(db).create_request(
        branch_id=datos["sucursal"].id, requested_by=datos["jefe"].id,
        items=[(datos["arroz"].id, Decimal("1"))], actor_id=datos["jefe"].id)


def test_consulta_estado_ok(db, solicitud):
    status, xml = SoapService(db).handle(sobre(solicitud.id))
    assert status == 200
    resp = ET.fromstring(xml).find(f"{{{NS_SOAP}}}Body/{{{NS}}}ConsultarEstadoSolicitudResponse")
    assert resp.find(f"{{{NS}}}estado").text == "PENDIENTE"
    assert resp.find(f"{{{NS}}}numero").text == str(solicitud.id)
    assert resp.find(f"{{{NS}}}fechaCreacion").text.startswith(str(solicitud.created_at.year))


def test_refleja_el_cambio_de_estado(db, solicitud):
    solicitud.status = "EN_TRAMITE"; db.commit()
    _, xml = SoapService(db).handle(sobre(solicitud.id))
    assert b"EN_TRAMITE" in xml


def test_no_filtra_datos_internos(db, solicitud):
    _, xml = SoapService(db).handle(sobre(solicitud.id))
    for secreto in (b"jefe@t.co", b"Arroz", b"branch", CLAVE.encode()):
        assert secreto not in xml


@pytest.mark.parametrize("clave_enviada", ["", "otra", CLAVE + "x"])
def test_clave_incorrecta_se_rechaza(db, solicitud, clave_enviada):
    status, xml = SoapService(db).handle(sobre(solicitud.id, clave=clave_enviada))
    assert status == 500 and "Clave" in fault(xml) and b"PENDIENTE" not in xml


def test_sin_clave_configurada_el_servicio_esta_deshabilitado(db, solicitud, monkeypatch):
    monkeypatch.setattr(settings, "soap_api_key", "")
    status, xml = SoapService(db).handle(sobre(solicitud.id, clave=""))   # ni siquiera con clave vacía
    assert status == 500 and "no está habilitado" in fault(xml)
    assert b"<faultcode>soap:Server" in xml


@pytest.mark.parametrize("numero,texto", [("9999", "no existe"), ("abc", "entero"), ("-3", "positivo"), ("", "entero")])
def test_numero_invalido_o_inexistente(db, numero, texto):
    status, xml = SoapService(db).handle(sobre(numero))
    assert status == 500 and texto in fault(xml)
    assert db.query(ErrorLog).count() == 0          # errores del cliente no son fallos del sistema


def test_operacion_desconocida(db):
    status, xml = SoapService(db).handle(sobre(operacion="BorrarTodo"))
    assert status == 500 and "desconocida" in fault(xml)


@pytest.mark.parametrize("cuerpo", [
    b"esto no es xml",
    b"<a><b></a>",
    b'<?xml version="1.0"?><root/>',
    f'<soap:Envelope xmlns:soap="{NS_SOAP}"><soap:Body/></soap:Envelope>'.encode(),
    "\ufeff<x>".encode("utf-16"),
])
def test_mensajes_mal_formados(db, cuerpo):
    status, xml = SoapService(db).handle(cuerpo)
    assert status == 500 and ET.fromstring(xml).find(f"{{{NS_SOAP}}}Body/{{{NS_SOAP}}}Fault") is not None


def test_rechaza_dtd_y_entidades_xxe_y_billion_laughs(db):
    xxe = (b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>'
           b'<soap:Envelope xmlns:soap="' + NS_SOAP.encode() + b'"><soap:Body>&e;</soap:Body></soap:Envelope>')
    laughs = (b'<?xml version="1.0"?><!doctype lolz [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
              b'<lolz>&b;</lolz>')
    for cuerpo in (xxe, laughs):
        status, xml = SoapService(db).handle(cuerpo)
        assert status == 500 and "DTD" in fault(xml) and b"root:" not in xml


def test_mensaje_demasiado_grande(db):
    status, xml = SoapService(db).handle(sobre("1").replace(b"</soap:Body>", b"<!--" + b"x" * MAX_BYTES + b"--></soap:Body>"))
    assert status == 500 and "tamaño" in fault(xml)


def test_error_inesperado_no_filtra_detalles_y_queda_en_el_log(db, solicitud, monkeypatch):
    def roto(self, request_id): raise RuntimeError("secreto interno de BD")
    monkeypatch.setattr(SolicitudService, "get_request", roto)
    status, xml = SoapService(db).handle(sobre(solicitud.id))
    assert status == 500 and b"secreto" not in xml and b"<faultcode>soap:Server" in xml
    assert db.query(ErrorLog).filter(ErrorLog.message.like("%secreto interno%")).count() == 1


def test_wsdl_es_xml_valido_y_describe_la_operacion():
    wsdl = ET.fromstring(build_wsdl("https://ejemplo.test/soap"))
    ns = {"w": "http://schemas.xmlsoap.org/wsdl/", "s": "http://schemas.xmlsoap.org/wsdl/soap/"}
    assert wsdl.get("targetNamespace") == NS
    assert wsdl.find("w:portType/w:operation", ns).get("name") == "ConsultarEstadoSolicitud"
    assert wsdl.find("w:service/w:port/s:address", ns).get("location") == "https://ejemplo.test/soap"
    assert wsdl.find("w:binding/s:binding", ns).get("style") == "document"
