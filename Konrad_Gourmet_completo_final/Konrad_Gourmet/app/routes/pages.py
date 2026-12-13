"""Pantallas HTML. La autorización es la misma que la de cada API; el HTML no contiene reglas de negocio."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.core.auth import ROLES_CON_SUCURSAL, require_roles
from app.core.database import get_db
from app.models.user import User
from app.routes._ui import page_context, templates
from app.services.admin_service import AdminService
from app.services.parameter_service import ParameterService

router = APIRouter(include_in_schema=False)


def _sucursales(db: Session) -> list[dict]:
    return [{"id": b.id, "name": b.name} for b in AdminService(db).list_branches() if b.is_active]


def _render(request: Request, name: str, user: User, db: Session, **extra):
    return templates.TemplateResponse(request=request, name=name, context=page_context(user, db, **extra))


@router.get("/pedidos")
def pedidos_page(request: Request,
                 user: User = Depends(require_roles(*perm.PEDIDOS_LEER)),
                 db: Session = Depends(get_db)):
    elegir = user.role == "administrador"
    filtrar = user.role not in ROLES_CON_SUCURSAL
    return _render(
        request, "pedidos.html", user, db,
        puede_crear=user.role in {*perm.PEDIDOS, "administrador"},
        puede_preparar=user.role in {*perm.PEDIDOS_PREPARAR, "administrador"},
        puede_vender_cancelar=user.role in {*perm.PEDIDOS_VENDER_CANCELAR, "administrador"},
        puede_elegir_sucursal=elegir, puede_filtrar_sucursal=filtrar,
        sucursales=_sucursales(db) if elegir or filtrar else [],
    )


@router.get("/solicitudes")
def solicitudes_page(request: Request,
                     user: User = Depends(require_roles(*perm.SOLICITUDES_LEER)),
                     db: Session = Depends(get_db)):
    elegir = user.role == "administrador"
    filtrar = user.role not in ROLES_CON_SUCURSAL
    return _render(
        request, "solicitudes.html", user, db,
        puede_crear=user.role in {"jefe_cocina", "administrador"},
        puede_elegir_sucursal=elegir, puede_filtrar_sucursal=filtrar,
        sucursales=_sucursales(db) if elegir or filtrar else [],
    )


@router.get("/inventario")
def inventario_page(request: Request,
                    user: User = Depends(require_roles(*perm.INVENTARIO)),
                    db: Session = Depends(get_db)):
    elegir = user.role == "administrador"
    filtrar = user.role not in ROLES_CON_SUCURSAL
    return _render(
        request, "inventario.html", user, db,
        puede_editar=user.role in {"jefe_cocina", "administrador"},
        puede_descontar=user.role in {"jefe_cocina", "administrador"},
        puede_elegir_sucursal=elegir, puede_filtrar_sucursal=filtrar,
        sucursales=_sucursales(db) if elegir or filtrar else [],
        umbral=ParameterService(db).get("umbral_alarma_inventario"),
    )


@router.get("/cotizaciones")
def cotizaciones_page(request: Request, user: User = Depends(require_roles(*perm.COTIZACIONES_LEER)),
                      db: Session = Depends(get_db)):
    return _render(
        request, "cotizaciones.html", user, db,
        puede_crear=user.role in {*perm.COTIZACIONES_CREAR, "administrador"},
        puede_validar=user.role in {*perm.COTIZACIONES_VALIDAR, "administrador"},
        puede_proveedor=user.role == "administrador",
    )


@router.get("/ordenes-compra")
def ordenes_page(request: Request, user: User = Depends(require_roles(*perm.ORDENES_COMPRA)),
                 db: Session = Depends(get_db)):
    return _render(
        request, "ordenes.html", user, db,
        puede_emitir=True,  # quien llega aquí (director de compras o administrador) puede emitir
    )


@router.get("/kpis")
def kpis_page(request: Request, user: User = Depends(require_roles(*perm.KPI)),
              db: Session = Depends(get_db)):
    return _render(
        request, "kpis.html", user, db,
        puede_filtrar_sucursal=True,
        sucursales=_sucursales(db),
    )


@router.get("/promociones")
def promociones_page(request: Request, user: User = Depends(require_roles(*perm.PROMOCIONES_LEER)),
                     db: Session = Depends(get_db)):
    return _render(
        request, "promociones.html", user, db,
        puede_enviar=user.role in {*perm.PROMOCIONES_ENVIAR, "administrador"},
    )


@router.get("/admin/roles")
def roles_page(request: Request, user: User = Depends(require_roles()), db: Session = Depends(get_db)):
    from app.models.role import ROLE_LABELS
    return _render(
        request, "admin_roles.html", user, db,
        columnas=[ROLE_LABELS[r] for r in perm.ROLES_ORDEN], filas=perm.matriz(),
    )


@router.get("/admin/catalogos")
def catalogos_page(request: Request, user: User = Depends(require_roles()), db: Session = Depends(get_db)):
    return _render(request, "admin_catalogos.html", user, db)


@router.get("/admin/parametros")
def parametros_page(request: Request, user: User = Depends(require_roles()), db: Session = Depends(get_db)):
    return _render(request, "admin_parametros.html", user, db)


@router.get("/admin/auditoria")
def auditoria_page(request: Request, user: User = Depends(require_roles()), db: Session = Depends(get_db)):
    return _render(request, "admin_auditoria.html", user, db)


@router.get("/admin/errores")
def errores_page(request: Request, user: User = Depends(require_roles()), db: Session = Depends(get_db)):
    return _render(request, "admin_errores.html", user, db)
