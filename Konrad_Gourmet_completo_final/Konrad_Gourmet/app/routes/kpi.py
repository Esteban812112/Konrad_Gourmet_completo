from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.core.auth import require_roles
from app.core.database import get_db
from app.models.user import User
from app.services.kpi_service import KpiService

router = APIRouter(prefix="/api/kpi", tags=["Tablero KPI (BAM)"])


@router.get("")
def kpi_summary(days: int = Query(30, ge=1, le=365), branch_id: int | None = None,
                user: User = Depends(require_roles(*perm.KPI)), db: Session = Depends(get_db)):
    return KpiService(db).summary(days=days, branch_id=branch_id)
