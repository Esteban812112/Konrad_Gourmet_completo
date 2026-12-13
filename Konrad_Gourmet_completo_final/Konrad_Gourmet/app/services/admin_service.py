from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.decorators import auditar, registrar_errores
from app.models.audit_log import AuditLog
from app.models.branch import Branch
from app.models.purchasing import Supplier
from app.models.system_log import EmailLog, ErrorLog


class AdminService:
    """Auditoría, logs, sucursales y proveedores (requerimiento 8 · administración)."""

    def __init__(self, db: Session):
        self.db = db

    def list_audit(self, limit: int = 100) -> list[AuditLog]:
        return list(self.db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).all())

    def list_errors(self, limit: int = 100) -> list[ErrorLog]:
        return list(self.db.scalars(select(ErrorLog).order_by(ErrorLog.id.desc()).limit(limit)).all())

    def list_emails(self, limit: int = 100) -> list[EmailLog]:
        return list(self.db.scalars(select(EmailLog).order_by(EmailLog.id.desc()).limit(limit)).all())

    def list_branches(self) -> list[Branch]:
        return list(self.db.scalars(select(Branch).order_by(Branch.id)).all())

    def list_suppliers(self) -> list[Supplier]:
        return list(self.db.scalars(select(Supplier).order_by(Supplier.name)).all())

    @registrar_errores
    @auditar("CREAR_SUCURSAL", "Sucursal")
    def create_branch(self, *, name: str, address: str | None = None, actor_id: int | None = None) -> Branch:
        branch = Branch(name=name.strip(), address=address)
        self.db.add(branch)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ValueError("Ya existe una sucursal con ese nombre.") from None
        return branch

    @registrar_errores
    @auditar("CREAR_PROVEEDOR", "Proveedor")
    def create_supplier(self, *, name: str, email: str, actor_id: int | None = None) -> Supplier:
        supplier = Supplier(name=name.strip(), email=email.strip().lower())
        self.db.add(supplier)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ValueError("Ya existe un proveedor con ese nombre.") from None
        return supplier
