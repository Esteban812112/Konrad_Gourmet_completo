from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.core.permissions import ROLES_CON_SUCURSAL
from app.core.security import hash_password, validate_password_policy, verify_password
from app.models.branch import Branch
from app.models.user import User
from app.models.audit_log import AuditLog
from app.models.role import UserRole
from app.repositories.user_repository import UserRepository
from app.decorators import auditar, registrar_errores

class UserService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = UserRepository(db)

    @registrar_errores
    @auditar("CREAR_USUARIO")
    def create_user(self, *, full_name: str, email: str, password: str, role: str,
                    branch_id: int | None = None, actor_id: int | None = None) -> User:
        normalized_email = email.strip().lower()
        if self.repository.get_by_email(normalized_email): raise ValueError("Ya existe un usuario con ese correo.")
        self._validate_role(role)
        validate_password_policy(password)
        if branch_id is not None and not self.db.get(Branch, branch_id):
            raise ValueError("La sucursal indicada no existe.")
        if branch_id is None and role != UserRole.ADMINISTRADOR.value:
            branch_id = self.db.scalar(select(Branch.id).where(Branch.is_active.is_(True)).order_by(Branch.id))
        user = User(full_name=full_name.strip(), email=normalized_email, branch_id=branch_id,
                    password_hash=hash_password(password), role=role, is_active=True)
        return self.repository.create(user)

    @registrar_errores
    @auditar("ACTUALIZAR_USUARIO")
    def update_user(self, user_id: int, *, full_name: str, role: str, actor_id: int,
                    branch_id: int | None = None) -> User:
        user = self.repository.get_by_id(user_id)
        if not user: raise ValueError("El usuario no existe.")
        self._validate_role(role)
        # branch_id None = conservar la sucursal actual. Jefe de cocina y mesero siempre deben tener una.
        nueva_sucursal = branch_id if branch_id is not None else user.branch_id
        if nueva_sucursal is not None and not self.db.get(Branch, nueva_sucursal):
            raise ValueError("La sucursal indicada no existe.")
        if role in ROLES_CON_SUCURSAL and nueva_sucursal is None:
            raise ValueError("Este rol necesita una sucursal asignada.")
        if user.role == UserRole.ADMINISTRADOR.value and user.is_active and role != UserRole.ADMINISTRADOR.value:
            active_admins = self.db.scalar(select(func.count(User.id)).where(User.role == UserRole.ADMINISTRADOR.value, User.is_active.is_(True))) or 0
            if active_admins <= 1:
                raise ValueError("No puedes quitar el rol al último administrador activo.")
        if user.id == actor_id and role != UserRole.ADMINISTRADOR.value:
            raise ValueError("No puedes quitarte tu propio rol de administrador.")
        user.full_name = full_name.strip(); user.role = role; user.branch_id = nueva_sucursal
        return self.repository.save(user)

    @registrar_errores
    @auditar("ACTUALIZAR_PERFIL")
    def update_profile(self, user_id: int, *, full_name: str, actor_id: int) -> User:
        """Autoservicio: cada usuario solo cambia sus datos personales permitidos (nombre). Rol y sucursal no."""
        user = self.repository.get_by_id(user_id)
        if not user: raise ValueError("El usuario no existe.")
        nombre = full_name.strip()
        if len(nombre) < 2 or len(nombre) > 120: raise ValueError("El nombre debe tener entre 2 y 120 caracteres.")
        user.full_name = nombre
        return self.repository.save(user)

    @registrar_errores
    @auditar("CAMBIAR_CLAVE")
    def change_password(self, user_id: int, *, current_password: str, new_password: str, actor_id: int) -> User:
        user = self.repository.get_by_id(user_id)
        if not user: raise ValueError("El usuario no existe.")
        if not verify_password(current_password, user.password_hash): raise ValueError("La contraseña actual no es correcta.")
        validate_password_policy(new_password)
        user.password_hash = hash_password(new_password)
        return self.repository.save(user)

    @registrar_errores
    @auditar("CAMBIAR_ESTADO_USUARIO")
    def set_active(self, user_id: int, *, active: bool, actor_id: int) -> User:
        user = self.repository.get_by_id(user_id)
        if not user: raise ValueError("El usuario no existe.")
        if user.id == actor_id and not active: raise ValueError("No puedes desactivar tu propia cuenta.")
        if user.role == UserRole.ADMINISTRADOR.value and user.is_active and not active:
            active_admins = self.db.scalar(select(func.count(User.id)).where(User.role == UserRole.ADMINISTRADOR.value, User.is_active.is_(True))) or 0
            if active_admins <= 1: raise ValueError("No puedes desactivar el último administrador activo.")
        user.is_active = active
        return self.repository.save(user)

    def list_users(self) -> list[User]: return self.repository.list_all()
    def list_audit(self, limit: int = 100):
        return list(self.db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all())

    @staticmethod
    def _validate_role(role: str):
        allowed = {r.value for r in UserRole}
        if role not in allowed: raise ValueError("El rol seleccionado no es válido.")
