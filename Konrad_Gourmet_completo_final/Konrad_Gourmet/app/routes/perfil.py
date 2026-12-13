"""Mi perfil: todo usuario con sesión consulta sus datos y actualiza los que le corresponden (nombre y contraseña)."""

from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.core.auth import require_roles
from app.core.database import get_db
from app.models.branch import Branch
from app.models.user import User
from app.routes._ui import page_context, templates
from app.services.user_service import UserService

router = APIRouter(tags=["Mi perfil"], include_in_schema=False)

# Cualquier rol (el administrador ya está incluido); el rol y la sucursal no se pueden cambiar desde aquí.
cualquier_usuario = require_roles(*perm.ROLES_ORDEN)


def _volver(mensaje: str, ok: bool = True):
    return RedirectResponse(f"/perfil?mensaje={quote_plus(mensaje)}&ok={'1' if ok else '0'}", status_code=303)


@router.get("/perfil")
def perfil_page(request: Request, user: User = Depends(cualquier_usuario), db: Session = Depends(get_db)):
    sucursal = db.get(Branch, user.branch_id) if user.branch_id else None
    return templates.TemplateResponse(request=request, name="perfil.html", context=page_context(
        user, db, sucursal=sucursal.name if sucursal else None,
        mensaje=request.query_params.get("mensaje"), mensaje_ok=request.query_params.get("ok") != "0"))


@router.post("/perfil/datos")
def actualizar_datos(full_name: str = Form(...), user: User = Depends(cualquier_usuario),
                     db: Session = Depends(get_db)):
    try:
        UserService(db).update_profile(user.id, full_name=full_name, actor_id=user.id)
        return _volver("Datos actualizados.")
    except ValueError as exc:
        return _volver(str(exc), False)


@router.post("/perfil/clave")
def cambiar_clave(current_password: str = Form(...), new_password: str = Form(...),
                  user: User = Depends(cualquier_usuario), db: Session = Depends(get_db)):
    try:
        UserService(db).change_password(user.id, current_password=current_password,
                                        new_password=new_password, actor_id=user.id)
        return _volver("Contraseña actualizada.")
    except ValueError as exc:
        return _volver(str(exc), False)
