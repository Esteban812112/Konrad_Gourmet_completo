
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import RedirectResponse

from app.core.bootstrap import ensure_initial_admin, seed_defaults
from app.core.config import DEFAULT_SECRET, settings
from app.core.logger import get_logger
from app.core.migrations import ensure_columns, migrar_datos_grupo1
from app.core.database import Base, engine, SessionLocal, get_db
from app.core.security import hash_password
from sqlalchemy.orm import Session
from app.routes._ui import branding_publico

# Modelos: necesarios para registrar las tablas en SQLAlchemy
from app import models
from app.models.user import User
from app.models.role import UserRole

# Rutas existentes
from app.routes.health import router as health_router
from app.routes.users import router as users_router
from app.routes.auth import router as auth_router
from app.routes.admin import router as admin_router

from app.routes.menu import router as menu_router
from app.routes.catalog import router as catalog_router
from app.routes.orders import router as orders_router
from app.routes.solicitudes import router as solicitudes_router
from app.routes.inventory import router as inventory_router
from app.routes.purchasing import router as purchasing_router
from app.routes.kpi import router as kpi_router
from app.routes.admin_api import router as admin_api_router
from app.routes.api_docs import router as api_docs_router
from app.routes.pages import router as pages_router
from app.routes.soap import router as soap_router
from app.routes.promociones import router as promociones_router
from app.routes.perfil import router as perfil_router


BASE_DIR = Path(__file__).resolve().parent

templates = Jinja2Templates(
    directory=str(BASE_DIR / "templates")
)


@asynccontextmanager
async def lifespan(app: FastAPI):

    # Crear tablas registradas en SQLAlchemy.
    # No elimina ni reinicia las tablas existentes.
    Base.metadata.create_all(bind=engine)
    ensure_columns(engine)

    if settings.secret_key == DEFAULT_SECRET:
        get_logger().warning("SECRET_KEY usa el valor por defecto: cámbiala en .env antes de usar el sistema.")

    # Administrador inicial, sucursal por defecto, parámetros iniciales y usuarios sin sucursal
    with SessionLocal() as db:
        ensure_initial_admin(db)
        seed_defaults(db)
        migrar_datos_grupo1(db)

    # Planificador del descuento diario (en producción corre en un worker aparte)
    scheduler = None
    if settings.scheduler_enabled:
        from app.core.scheduler import start_scheduler
        scheduler = start_scheduler()
    app.state.scheduler = scheduler

    yield

    if scheduler is not None:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title=settings.app_name,
    description="Sistema de abastecimiento Konrad Gourmet",
    version="0.6.0",
    lifespan=lifespan,
    # Documentación interactiva desactivada por defecto: se sirve desde
    # app/routes/api_docs.py, restringida al administrador.
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


# Sesiones
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key,
    session_cookie="konrad_session",
    max_age=3600,
    same_site="lax",
    https_only=settings.cookie_secure
)


# Archivos estáticos
app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "static")),
    name="static"
)


# Registro de rutas
app.include_router(health_router)
app.include_router(users_router)
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(menu_router)
app.include_router(catalog_router)
app.include_router(soap_router)
app.include_router(promociones_router)
app.include_router(orders_router)
app.include_router(solicitudes_router)
app.include_router(inventory_router)
app.include_router(purchasing_router)
app.include_router(kpi_router)
app.include_router(admin_api_router)
app.include_router(api_docs_router)
app.include_router(pages_router)
app.include_router(perfil_router)


# Pantallas HTML sin sesión → login; las rutas /api responden 401/403 en JSON.
@app.exception_handler(HTTPException)
async def auth_redirect_handler(request: Request, exc: HTTPException):
    es_api = "/api/" in request.url.path
    if exc.status_code == 401 and not es_api:
        return RedirectResponse("/login", status_code=303)
    if exc.status_code == 403 and not es_api:
        return templates.TemplateResponse(
            request=request, name="forbidden.html", context={}, status_code=403,
        )
    return await http_exception_handler(request, exc)


# Página principal
@app.get("/", include_in_schema=False)
def inicio(request: Request, db: Session = Depends(get_db)):

    if request.session.get("user_id"):
        return RedirectResponse(
            "/panel",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "app_name": settings.app_name,
            **branding_publico(db)
        }
    )
