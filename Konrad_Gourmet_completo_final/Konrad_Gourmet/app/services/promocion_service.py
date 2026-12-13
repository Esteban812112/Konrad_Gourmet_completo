import unicodedata
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logger import get_logger
from app.core.utils import utcnow
from app.decorators import auditar, registrar_errores
from app.factories.notificador import Notificador, NotificadorFactory
from app.integrations.tendencias import TendenciasArchivoAdapter, TendenciasNoDisponibles, TendenciasProvider
from app.models.ingredient import Ingredient
from app.models.user import User
from app.services.kpi_service import KpiService
from app.services.parameter_service import ParameterService

VENTANA_DIAS = 30
ASUNTO = "Konrad Gourmet · Promociones y productos destacados"


def _norm(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFD", texto)
    return "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn").lower().strip()


class PromocionService:
    """Tendencias y promociones para los jefes de cocina (requerimiento 7).

    1. Productos más solicitados (últimos 30 días) → promoción con descuento parametrizable.
    2. Tendencias de redes sociales → productos del catálogo que coinciden con sus palabras clave.
    """

    def __init__(self, db: Session, provider: TendenciasProvider | None = None, notificador: Notificador | None = None):
        self.db = db
        self.provider = provider or TendenciasArchivoAdapter()
        self.notificador = notificador or NotificadorFactory.crear("correo", db)
        self.parametros = ParameterService(db)

    def analizar(self) -> dict:
        productos = KpiService(self.db).ranking_productos(utcnow() - timedelta(days=VENTANA_DIAS))
        return {
            "descuento": self.parametros.get_decimal("descuento_promocion"),
            "mas_solicitados": productos,
            "tendencias": self._tendencias_con_productos(),
        }

    def _tendencias_con_productos(self) -> list[dict]:
        try:
            tendencias = self.provider.obtener()
        except TendenciasNoDisponibles as exc:   # la fuente externa puede caer: el resto del análisis sigue
            get_logger().warning("Tendencias no disponibles: %s", exc)
            return []
        catalogo = list(self.db.scalars(select(Ingredient.name).where(Ingredient.is_active == True).order_by(Ingredient.name)))
        resultado = []
        for t in sorted(tendencias, key=lambda t: (-t.menciones, t.tema)):
            claves = [_norm(k) for k in t.palabras_clave if len(_norm(k)) >= 3]
            coinciden = [n for n in catalogo if any(k in _norm(n) for k in claves)]
            if coinciden:
                resultado.append({"red": t.red, "tema": t.tema, "menciones": t.menciones, "productos": coinciden})
        return resultado

    @staticmethod
    def construir_mensaje(nombre: str, analisis: dict) -> str:
        lineas = [f"Hola {nombre},", ""]
        if analisis["mas_solicitados"]:
            lineas.append(f"Promoción: {analisis['descuento']:g}% de descuento sugerido en tu próxima compra de los productos "
                          "más solicitados del último mes:")
            lineas += [f"  - {p['producto']} ({p['solicitudes']} solicitudes)" for p in analisis["mas_solicitados"]]
            lineas.append("")
        if analisis["tendencias"]:
            lineas.append("Productos destacados por tendencias en redes sociales:")
            for t in analisis["tendencias"]:
                lineas.append(f"  - {t['red']} · {t['tema']} ({t['menciones']:,} menciones): {', '.join(t['productos'])}")
            lineas.append("")
        lineas.append("Equipo de abastecimiento Konrad Gourmet")
        return "\n".join(lineas)

    def destinatarios(self) -> list[User]:
        return list(self.db.scalars(
            select(User).where(User.role == "jefe_cocina", User.is_active == True).order_by(User.id)))

    @registrar_errores
    @auditar("ENVIAR_PROMOCIONES", "Promocion", detalle=lambda r: f"destinatarios={r['destinatarios']}, enviados={r['enviados']}")
    def enviar_promociones(self, *, actor_id: int | None = None) -> dict:
        """Envía un correo por jefe de cocina activo. Sin datos que ofrecer no se envía nada."""
        analisis = self.analizar()
        jefes = self.destinatarios()
        if not analisis["mas_solicitados"] and not analisis["tendencias"]:
            return {"destinatarios": len(jefes), "enviados": 0, "motivo": "No hay productos solicitados ni tendencias que ofrecer."}
        enviados = sum(
            1 for jefe in jefes
            if self.notificador.enviar(jefe.email, self.construir_mensaje(jefe.full_name, analisis), asunto=ASUNTO)
        )
        return {"destinatarios": len(jefes), "enviados": enviados, "motivo": None}
