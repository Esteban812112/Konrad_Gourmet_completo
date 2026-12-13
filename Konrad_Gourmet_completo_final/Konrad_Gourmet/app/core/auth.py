from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import ROLES_CON_SUCURSAL
from app.models.audit_log import AuditLog
from app.models.user import User


def registrar_acceso_denegado(db: Session, request: Request, user: User) -> None:
    """Deja en auditoría el intento de usar un recurso que el rol no tiene (nunca rompe la respuesta 403)."""
    try:
        db.add(AuditLog(
            user_id=user.id, action="ACCESO_DENEGADO", entity="Seguridad",
            detail=f"ACCESO_DENEGADO: {request.method} {request.url.path} (rol {user.role})"))
        db.commit()
    except Exception:  # pragma: no cover - la auditoría no debe impedir el 403
        db.rollback()


def require_roles(*roles: str):
    """Dependencia de autorización por rol (RNF-SEG-01).

    El administrador siempre tiene acceso. 401 si no hay sesión válida, 403 si el rol no alcanza.
    """
    allowed = set(roles) | {"administrador"}

    def dependency(request: Request, db: Session = Depends(get_db)) -> User:
        user_id = request.session.get("user_id")
        user = db.get(User, user_id) if user_id else None
        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="Debes iniciar sesión.")
        if user.role not in allowed:
            registrar_acceso_denegado(db, request, user)
            raise HTTPException(status_code=403, detail="Tu rol no tiene permiso para esta operación.")
        return user

    return dependency



def resolve_branch_id(user: User, requested: int | None) -> int:
    """Sucursal en la que opera una escritura: la del usuario; el administrador indica `branch_id`."""
    if user.role == "administrador":
        branch = requested or user.branch_id
    else:
        branch = user.branch_id
    if not branch:
        raise HTTPException(
            status_code=400,
            detail="Indica branch_id: tu usuario no tiene sucursal asignada." if user.role == "administrador"
            else "Tu usuario no tiene sucursal asignada.",
        )
    return branch


def visible_branch_id(user: User, requested: int | None = None) -> int | None:
    """Filtro de lectura: jefe de cocina y mesero solo ven su sucursal; los demás pueden filtrar."""
    if user.role in ROLES_CON_SUCURSAL:
        return user.branch_id
    return requested
