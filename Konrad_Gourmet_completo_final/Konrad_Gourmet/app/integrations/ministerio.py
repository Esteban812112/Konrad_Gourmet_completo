import zlib
from abc import ABC, abstractmethod
from decimal import Decimal, InvalidOperation

from app.core.config import settings
from app.core.logger import get_logger


class PrecioNoDisponible(Exception):
    """El Ministerio no pudo entregar un precio sugerido."""


class PrecioSugeridoProvider(ABC):
    """Interfaz interna: el negocio solo necesita un valor numérico (patrón Adapter)."""

    @abstractmethod
    def obtener_precio(self, nombre: str, unidad: str) -> Decimal:
        ...


class MinisterioSimuladoAdapter(PrecioSugeridoProvider):
    """Precio determinista por producto, para demo y pruebas (sin red)."""

    def obtener_precio(self, nombre: str, unidad: str) -> Decimal:
        base = 2000 + (zlib.crc32(nombre.strip().lower().encode("utf-8")) % 80) * 250
        return Decimal(base).quantize(Decimal("0.01"))


class MinisterioSoapAdapter(PrecioSugeridoProvider):
    """Consume el servicio SOAP del Ministerio con zeep y lo traduce a un Decimal.

    NOTA: el nombre de la operación y sus parámetros dependen del WSDL real del Ministerio;
    se configuran con MINISTERIO_WSDL y MINISTERIO_OPERATION y deben ajustarse al contrato real.
    """

    def __init__(self, wsdl: str, operation: str):
        self.wsdl, self.operation, self._client = wsdl, operation, None

    def _get_client(self):
        if self._client is None:
            from zeep import Client
            from zeep.transports import Transport

            self._client = Client(self.wsdl, transport=Transport(timeout=10))
        return self._client

    def obtener_precio(self, nombre: str, unidad: str) -> Decimal:
        try:
            respuesta = getattr(self._get_client().service, self.operation)(nombre, unidad)
            return Decimal(str(respuesta))
        except (InvalidOperation, ValueError) as exc:
            raise PrecioNoDisponible(f"Respuesta no numérica del Ministerio para {nombre}") from exc
        except Exception as exc:
            get_logger().warning("Ministerio no disponible: %s", exc)
            raise PrecioNoDisponible("No se pudo consultar el servicio del Ministerio de Comercio") from exc


def get_precio_provider() -> PrecioSugeridoProvider:
    if settings.ministerio_mode == "soap" and settings.ministerio_wsdl:
        return MinisterioSoapAdapter(settings.ministerio_wsdl, settings.ministerio_operation)
    return MinisterioSimuladoAdapter()
