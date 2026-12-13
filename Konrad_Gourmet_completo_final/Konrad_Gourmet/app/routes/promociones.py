from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.core.auth import require_roles
from app.core.database import get_db
from app.models.user import User
from app.services.promocion_service import PromocionService

router = APIRouter(prefix="/api/promotions", tags=["Promociones y tendencias"])

_CONSULTA = require_roles(*perm.PROMOCIONES_LEER)
_ENVIO = require_roles(*perm.PROMOCIONES_ENVIAR)


@router.get("/preview")
def preview(user: User = Depends(_CONSULTA), db: Session = Depends(get_db)):
    """Qué se ofrece hoy (productos más solicitados y tendencias), sin enviar nada.

    Los destinatarios (nombres y correos de otros usuarios) solo los ve quien puede enviar la promoción.
    """
    servicio = PromocionService(db)
    analisis = servicio.analizar()
    if user.role in (*perm.PROMOCIONES_ENVIAR, perm.ADMIN):
        analisis["destinatarios"] = [{"nombre": u.full_name, "correo": u.email} for u in servicio.destinatarios()]
    else:
        analisis["destinatarios"] = []
    return analisis


@router.post("/send")
def send(user: User = Depends(_ENVIO), db: Session = Depends(get_db)):
    """Envía ya el correo de promociones a los jefes de cocina (además del envío semanal automático)."""
    return PromocionService(db).enviar_promociones(actor_id=user.id)
