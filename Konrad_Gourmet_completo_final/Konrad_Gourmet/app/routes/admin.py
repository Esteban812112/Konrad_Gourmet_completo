from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.auth import require_roles
from app.core.database import get_db
from app.models.role import ROLE_LABELS
from app.models.user import User
from app.routes._ui import page_context, templates
from app.services.admin_service import AdminService
from app.services.user_service import UserService

router = APIRouter(prefix="/admin", tags=["Administración de usuarios"])

# Gestión de usuarios: solo administrador. Una sesión sin permiso recibe 401 (→ login) o 403 (pantalla
# «sin permiso»), igual que el resto de pantallas; el intento queda en auditoría.
solo_admin = require_roles()


def page_redirect(message: str):
    return RedirectResponse(f"/admin/usuarios?mensaje={quote_plus(message)}", status_code=303)


def _sucursal(valor: str) -> int | None:
    valor = (valor or "").strip()
    return int(valor) if valor.isdigit() else None


@router.get("/usuarios")
def users_page(request: Request, admin: User = Depends(solo_admin), db: Session = Depends(get_db)):
    sucursales = [b for b in AdminService(db).list_branches() if b.is_active]
    return templates.TemplateResponse(request=request, name="admin_users.html", context=page_context(
        admin, db, admin=admin, users=UserService(db).list_users(), roles=ROLE_LABELS,
        sucursales=sucursales, nombres_sucursal={b.id: b.name for b in sucursales},
        mensaje=request.query_params.get("mensaje"), audit=UserService(db).list_audit(30)))


@router.post("/usuarios/crear")
def create_user(full_name: str = Form(...), email: str = Form(...), password: str = Form(...),
                role: str = Form(...), branch_id: str = Form(""),
                admin: User = Depends(solo_admin), db: Session = Depends(get_db)):
    try:
        UserService(db).create_user(full_name=full_name, email=email, password=password, role=role,
                                    branch_id=_sucursal(branch_id), actor_id=admin.id)
        return page_redirect("Usuario creado correctamente")
    except ValueError as exc:
        return page_redirect(str(exc))


@router.post("/usuarios/{user_id}/actualizar")
def update_user(user_id: int, full_name: str = Form(...), role: str = Form(...), branch_id: str = Form(""),
                admin: User = Depends(solo_admin), db: Session = Depends(get_db)):
    try:
        UserService(db).update_user(user_id, full_name=full_name, role=role,
                                    branch_id=_sucursal(branch_id), actor_id=admin.id)
        return page_redirect("Usuario actualizado")
    except ValueError as exc:
        return page_redirect(str(exc))


@router.post("/usuarios/{user_id}/estado")
def toggle_user(user_id: int, active: str = Form(...),
                admin: User = Depends(solo_admin), db: Session = Depends(get_db)):
    try:
        UserService(db).set_active(user_id, active=active == "true", actor_id=admin.id)
        return page_redirect("Estado actualizado")
    except ValueError as exc:
        return page_redirect(str(exc))
