from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.auth import require_roles
from app.core.database import get_db
from app.models.user import User
from app.routes._common import bad_request
from app.schemas.operations import BranchCreate, ParameterUpdate
from app.schemas.serializers import audit_dict, branch_dict, email_dict, error_dict, parameter_dict
from app.services.admin_service import AdminService
from app.services.parameter_service import ParameterService

router = APIRouter(prefix="/api/admin", tags=["Administración del sistema"])


@router.get("/parameters")
def list_parameters(user: User = Depends(require_roles()), db: Session = Depends(get_db)):
    return [parameter_dict(p) for p in ParameterService(db).list_parameters()]


@router.put("/parameters/{key}")
def update_parameter(key: str, payload: ParameterUpdate, request: Request,
                     user: User = Depends(require_roles()), db: Session = Depends(get_db)):
    try:
        parameter = ParameterService(db).set_value(key, payload.value, actor_id=user.id)
    except ValueError as exc:
        raise bad_request(exc)
    if key in ("hora_descuento_diario", "hora_promociones"):
        scheduler = getattr(request.app.state, "scheduler", None)
        if scheduler is not None:
            from app.core.scheduler import schedule_discount, schedule_promotions
            (schedule_discount if key == "hora_descuento_diario" else schedule_promotions)(scheduler, parameter.value)
    return parameter_dict(parameter)


@router.get("/audit")
def audit(limit: int = Query(100, ge=1, le=1000), user: User = Depends(require_roles()), db: Session = Depends(get_db)):
    return [audit_dict(a) for a in AdminService(db).list_audit(limit)]


@router.get("/errors")
def errors(limit: int = Query(100, ge=1, le=1000), user: User = Depends(require_roles()), db: Session = Depends(get_db)):
    return [error_dict(e) for e in AdminService(db).list_errors(limit)]


@router.get("/emails")
def emails(limit: int = Query(100, ge=1, le=1000), user: User = Depends(require_roles()), db: Session = Depends(get_db)):
    return [email_dict(e) for e in AdminService(db).list_emails(limit)]


@router.get("/branches")
def branches(user: User = Depends(require_roles()), db: Session = Depends(get_db)):
    return [branch_dict(b) for b in AdminService(db).list_branches()]


@router.post("/branches", status_code=201)
def create_branch(payload: BranchCreate, user: User = Depends(require_roles()), db: Session = Depends(get_db)):
    try:
        return branch_dict(AdminService(db).create_branch(name=payload.name, address=payload.address, actor_id=user.id))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
