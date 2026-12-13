from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db

router = APIRouter(tags=["Estado del sistema"])


@router.get("/health")
def health():
    """Liveness: el proceso responde."""
    return {"status": "ok", "application": "Konrad Gourmet"}


@router.get("/health/ready")
def ready(db: Session = Depends(get_db)):
    """Readiness: además llega a la base de datos. 503 si no (sirve a Docker y al balanceador)."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="Base de datos no disponible.")
    return {"status": "ready"}
