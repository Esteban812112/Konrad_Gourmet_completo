from fastapi import APIRouter, Depends, Request
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import JSONResponse

from app.core.auth import require_roles
from app.models.user import User

# Documentación interactiva de la API: solo el administrador (RNF-SEG-01).
# `require_roles()` sin roles adicionales deja pasar únicamente a "administrador".
# Sin sesión → 401 (el handler de main.py redirige a /login); otro rol → 403.
solo_admin = require_roles()

router = APIRouter(include_in_schema=False)


@router.get("/docs")
def swagger_ui(request: Request, user: User = Depends(solo_admin)):
    return get_swagger_ui_html(
        openapi_url="/openapi.json",
        title=f"{request.app.title} - API",
    )


@router.get("/redoc")
def redoc_ui(request: Request, user: User = Depends(solo_admin)):
    return get_redoc_html(
        openapi_url="/openapi.json",
        title=f"{request.app.title} - API (ReDoc)",
    )


@router.get("/openapi.json")
def openapi_schema(request: Request, user: User = Depends(solo_admin)):
    return JSONResponse(request.app.openapi())
