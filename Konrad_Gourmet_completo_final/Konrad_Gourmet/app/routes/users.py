from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import require_roles
from app.core.database import get_db
from app.models.user import User
from app.schemas.user import UserCreate, UserRead
from app.services.user_service import UserService

router = APIRouter(prefix="/api/users", tags=["Usuarios"])

# Usuarios, perfiles y roles: solo administrador (401 sin sesión, 403 con otro rol).


@router.post("/", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, admin: User = Depends(require_roles()), db: Session = Depends(get_db)):
    try:
        return UserService(db).create_user(full_name=payload.full_name, email=str(payload.email), password=payload.password,
                                           role=payload.role, branch_id=payload.branch_id, actor_id=admin.id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/", response_model=list[UserRead])
def list_users(admin: User = Depends(require_roles()), db: Session = Depends(get_db)):
    return UserService(db).list_users()
