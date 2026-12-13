"""Lectura y escritura de sobres SOAP 1.1 (document/literal) con la biblioteca estándar.

Se descartan DTD y entidades antes de interpretar el XML: evita XXE y ataques de expansión
de entidades ("billion laughs"), y el tamaño del mensaje está acotado.
"""

import xml.etree.ElementTree as ET

NS = "http://konradgourmet.local/abastecimiento"
NS_SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
MAX_BYTES = 16 * 1024

ET.register_namespace("soap", NS_SOAP)
ET.register_namespace("tns", NS)


class SoapFault(ValueError):
    """Error esperado que se devuelve al cliente como <soap:Fault> (ValueError: no es un fallo del sistema). `client=True` si la culpa es de la petición."""

    def __init__(self, mensaje: str, *, client: bool = True):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.client = client


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_request(body: bytes) -> tuple[str, dict[str, str]]:
    """Devuelve (operación, parámetros) o lanza SoapFault."""
    if len(body) > MAX_BYTES:
        raise SoapFault("El mensaje supera el tamaño permitido.")
    try:
        texto = body.decode("utf-8")
    except UnicodeDecodeError:
        raise SoapFault("El mensaje debe estar codificado en UTF-8.") from None
    mayus = texto.upper()
    if "<!DOCTYPE" in mayus or "<!ENTITY" in mayus:
        raise SoapFault("No se permiten DTD ni entidades en el mensaje.")
    try:
        raiz = ET.fromstring(texto)
    except ET.ParseError:
        raise SoapFault("El mensaje no es un XML válido.") from None
    if raiz.tag != f"{{{NS_SOAP}}}Envelope":
        raise SoapFault("Se esperaba un sobre SOAP 1.1 (soap:Envelope).")
    cuerpo = raiz.find(f"{{{NS_SOAP}}}Body")
    if cuerpo is None or len(cuerpo) != 1:
        raise SoapFault("El cuerpo SOAP debe contener exactamente una operación.")
    operacion = cuerpo[0]
    if operacion.tag != f"{{{NS}}}{_local(operacion.tag)}":
        raise SoapFault(f"La operación debe estar en el espacio de nombres {NS}.")
    return _local(operacion.tag), {_local(p.tag): (p.text or "").strip() for p in operacion}


def _envelope(contenido: ET.Element) -> bytes:
    sobre = ET.Element(f"{{{NS_SOAP}}}Envelope")
    ET.SubElement(sobre, f"{{{NS_SOAP}}}Body").append(contenido)
    return ET.tostring(sobre, encoding="utf-8", xml_declaration=True)


def build_response(operacion: str, valores: dict[str, object]) -> bytes:
    respuesta = ET.Element(f"{{{NS}}}{operacion}Response")
    for nombre, valor in valores.items():
        ET.SubElement(respuesta, f"{{{NS}}}{nombre}").text = "" if valor is None else str(valor)
    return _envelope(respuesta)


def build_fault(mensaje: str, *, client: bool = True) -> bytes:
    fault = ET.Element(f"{{{NS_SOAP}}}Fault")
    # Sin prefijos de espacio de nombres en estos hijos, como exige SOAP 1.1.
    ET.SubElement(fault, "faultcode").text = "soap:Client" if client else "soap:Server"
    ET.SubElement(fault, "faultstring").text = mensaje
    return _envelope(fault)
