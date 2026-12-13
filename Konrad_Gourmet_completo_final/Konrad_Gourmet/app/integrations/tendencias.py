import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import settings


class TendenciasNoDisponibles(Exception):
    """La fuente de tendencias no respondió o su contenido no es válido."""


@dataclass(frozen=True)
class Tendencia:
    red: str
    tema: str
    palabras_clave: tuple[str, ...] = field(default_factory=tuple)
    menciones: int = 0


class TendenciasProvider(ABC):
    """Contrato interno: el negocio solo pide tendencias; no sabe de dónde salen (patrón Adapter)."""

    @abstractmethod
    def obtener(self) -> list[Tendencia]:
        ...


class TendenciasArchivoAdapter(TendenciasProvider):
    """Lee las tendencias de redes sociales de un archivo JSON simulado (supuesto S3)."""

    def __init__(self, ruta: str | None = None):
        self.ruta = Path(ruta or settings.tendencias_path)

    def obtener(self) -> list[Tendencia]:
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
            return [
                Tendencia(
                    red=str(t["red"]), tema=str(t["tema"]),
                    palabras_clave=tuple(str(k) for k in t.get("palabras_clave", [])),
                    menciones=int(t.get("menciones", 0)),
                )
                for t in datos["tendencias"]
            ]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise TendenciasNoDisponibles(f"No se pudo leer {self.ruta}: {exc}") from exc
