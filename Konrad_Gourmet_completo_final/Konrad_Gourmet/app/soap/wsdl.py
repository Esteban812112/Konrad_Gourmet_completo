from app.soap.protocol import NS

OPERACION = "ConsultarEstadoSolicitud"


def build_wsdl(endpoint: str) -> str:
    """WSDL 1.1 document/literal del servicio. `endpoint` es la URL pública del POST /soap."""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<definitions name="AbastecimientoService" targetNamespace="{NS}"
    xmlns="http://schemas.xmlsoap.org/wsdl/"
    xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/"
    xmlns:tns="{NS}"
    xmlns:xsd="http://www.w3.org/2001/XMLSchema">
  <types>
    <xsd:schema targetNamespace="{NS}" elementFormDefault="qualified">
      <xsd:element name="{OPERACION}">
        <xsd:complexType><xsd:sequence>
          <xsd:element name="numero" type="xsd:int"/>
          <xsd:element name="clave" type="xsd:string"/>
        </xsd:sequence></xsd:complexType>
      </xsd:element>
      <xsd:element name="{OPERACION}Response">
        <xsd:complexType><xsd:sequence>
          <xsd:element name="numero" type="xsd:int"/>
          <xsd:element name="estado" type="xsd:string"/>
          <xsd:element name="fechaCreacion" type="xsd:string"/>
        </xsd:sequence></xsd:complexType>
      </xsd:element>
    </xsd:schema>
  </types>
  <message name="{OPERACION}In"><part name="parameters" element="tns:{OPERACION}"/></message>
  <message name="{OPERACION}Out"><part name="parameters" element="tns:{OPERACION}Response"/></message>
  <portType name="AbastecimientoPortType">
    <operation name="{OPERACION}">
      <documentation>Estado (PENDIENTE o EN_TRAMITE) de una solicitud de alimentos. Requiere la clave de integración.</documentation>
      <input message="tns:{OPERACION}In"/>
      <output message="tns:{OPERACION}Out"/>
    </operation>
  </portType>
  <binding name="AbastecimientoBinding" type="tns:AbastecimientoPortType">
    <soap:binding style="document" transport="http://schemas.xmlsoap.org/soap/http"/>
    <operation name="{OPERACION}">
      <soap:operation soapAction="{NS}/{OPERACION}"/>
      <input><soap:body use="literal"/></input>
      <output><soap:body use="literal"/></output>
    </operation>
  </binding>
  <service name="AbastecimientoService">
    <port name="AbastecimientoPort" binding="tns:AbastecimientoBinding">
      <soap:address location="{endpoint}"/>
    </port>
  </service>
</definitions>
"""
