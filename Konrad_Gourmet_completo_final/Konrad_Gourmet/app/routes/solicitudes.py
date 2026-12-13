from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.core.auth import ROLES_CON_SUCURSAL, require_roles, resolve_branch_id, visible_branch_id
from app.core.database import get_db
from app.models.user import User
from app.routes._common import bad_request
from app.schemas.operations import FoodRequestCreate
from app.schemas.serializers import request_dict
from app.services.solicitud_service import SolicitudService

router = APIRouter(prefix="/api/requests", tags=["Solicitudes de alimentos"])


@router.post("", status_code=201)
def create_request(payload: FoodRequestCreate, user: User = Depends(require_roles(*perm.SOLICITUDES_CREAR)),
                   db: Session = Depends(get_db)):
    try:
        request = SolicitudService(db).create_request(
            branch_id=resolve_branch_id(user, payload.branch_id), requested_by=user.id,
            items=[(i.ingredient_id, i.quantity, i.brand_id, i.unit) for i in payload.items], notes=payload.notes, actor_id=user.id)
        return request_dict(request)
    except ValueError as exc:
        raise bad_request(exc)


@router.get("")
def list_requests(status: str | None = None, branch_id: int | None = None,
                  date_from: date | None = None, date_to: date | None = None,
                  ingredient_id: int | None = None, brand_id: int | None = None,
                  user: User = Depends(require_roles(*perm.SOLICITUDES_LEER)),
                  db: Session = Depends(get_db)):
    """Consulta por rango de fechas, producto, marca y estado (req. 5)."""
    try:
        solicitudes = SolicitudService(db).list_requests(
            visible_branch_id(user, branch_id), status, date_from=date_from, date_to=date_to,
            ingredient_id=ingredient_id, brand_id=brand_id)
    except ValueError as exc:
        raise bad_request(exc)
    return [request_dict(r) for r in solicitudes]


@router.get("/{request_id}")
def get_request(request_id: int,
                user: User = Depends(require_roles(*perm.SOLICITUDES_LEER)),
                db: Session = Depends(get_db)):
    """Detalle de una solicitud. El jefe de cocina solo ve las de su sucursal."""
    try:
        solicitud = SolicitudService(db).get_request(request_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    if user.role in ROLES_CON_SUCURSAL and solicitud.branch_id != user.branch_id:
        raise HTTPException(status_code=404, detail="La solicitud no existe.")
    return request_dict(solicitud)


@router.get("/{request_id}/status")
def request_status(request_id: int, user: User = Depends(require_roles(*perm.SOLICITUDES_LEER)),
                   db: Session = Depends(get_db)):
    """Estado de una solicitud. El jefe de cocina solo consulta las de su sucursal."""
    try:
        servicio = SolicitudService(db)
        solicitud = servicio.get_request(request_id)
        if user.role in ROLES_CON_SUCURSAL and solicitud.branch_id != user.branch_id:
            raise HTTPException(status_code=404, detail="La solicitud no existe.")
        return {"id": request_id, "status": servicio.get_status(request_id)}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
