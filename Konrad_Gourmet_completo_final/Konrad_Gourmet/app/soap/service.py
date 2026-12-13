import hmac

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logger import get_logger
from app.decorators import registrar_errores
from app.services.solicitud_service import SolicitudService
from app.soap.protocol import SoapFault, build_fault, build_response, parse_request
from app.soap.wsdl import OPERACION


class SoapService:
    """Adaptador entre SOAP y la capa de servicios: valida, delega y traduce la respuesta.

    Solo expone lo mínimo (número, estado y fecha): no revela sucursal, solicitante ni productos.
    """

    def __init__(self, db: Session):
        self.db = db

    def handle(self, body: bytes) -> tuple[int, bytes]:
        """Devuelve (código HTTP, XML). Por SOAP 1.1 los Fault viajan con HTTP 500."""
        try:
            operacion, params = parse_request(body)
            self._autenticar(params.get("clave", ""))
            if operacion != OPERACION:
                raise SoapFault(f"Operación desconocida: {operacion[:60]}")
            return 200, build_response(operacion, self._consultar_estado(params.get("numero", "")))
        except SoapFault as fault:
            return 500, build_fault(fault.mensaje, client=fault.client)
        except Exception:  # ya registrado por @registrar_errores; al cliente no se le filtran detalles
            return 500, build_fault("Error interno del servicio.", client=False)

    @staticmethod
    def _autenticar(clave: str) -> None:
        esperada = settings.soap_api_key
        if not esperada:
            raise SoapFault("El servicio SOAP no está habilitado.", client=False)
        if not hmac.compare_digest(clave.encode("utf-8"), esperada.encode("utf-8")):
            get_logger().warning("SOAP: clave de integración inválida")
            raise SoapFault("Clave de integración inválida.")

    @registrar_errores
    def _consultar_estado(self, numero: str) -> dict:
        try:
            solicitud_id = int(numero)
        except ValueError:
            raise SoapFault("El campo 'numero' debe ser un entero.") from None
        if solicitud_id <= 0:
            raise SoapFault("El campo 'numero' debe ser positivo.")
        try:
            solicitud = SolicitudService(self.db).get_request(solicitud_id)
        except ValueError:
            raise SoapFault("La solicitud no existe.") from None
        return {
            "numero": solicitud.id,
            "estado": solicitud.status,
            "fechaCreacion": solicitud.created_at.isoformat() if solicitud.created_at else "",
        }
