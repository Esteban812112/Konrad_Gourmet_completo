from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.branch import Branch
from app.core.security import hash_password
from app.models.role import UserRole
from app.models.user import User
from app.services.parameter_service import ParameterService


def ensure_initial_admin(db: Session) -> bool:
    """Crea el administrador inicial si ADMIN_EMAIL y ADMIN_PASSWORD están definidos y no existe. Devuelve si lo creó."""
    if not (settings.admin_email and settings.admin_password):
        return False
    email = settings.admin_email.lower()
    if db.scalar(select(User).where(User.email == email)) is not None:
        return False
    db.add(User(full_name=settings.admin_name, email=email, password_hash=hash_password(settings.admin_password),
                role=UserRole.ADMINISTRADOR.value, is_active=True))
    db.commit()
    return True


def seed_defaults(db: Session) -> None:
    """Datos mínimos para operar: sucursal por defecto, parámetros y usuarios sin sucursal."""
    branch = db.scalar(select(Branch).order_by(Branch.id))
    if branch is None:
        branch = Branch(name=settings.default_branch_name)
        db.add(branch)
        db.commit()
    ParameterService(db).ensure_defaults()
    # Usuarios previos a la sucursal (excepto administradores) quedan en la sucursal por defecto.
    db.execute(
        update(User).where(User.branch_id.is_(None), User.role != "administrador").values(branch_id=branch.id)
    )
    db.commit()
