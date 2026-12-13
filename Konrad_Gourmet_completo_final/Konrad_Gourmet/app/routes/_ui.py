"""Contexto compartido de las pantallas HTML (marca, color y menú por rol)."""

import re

from fastapi.templating import Jinja2Templates
from pathlib import Path

from app.core import permissions as perm
from app.models.role import ROLE_LABELS
from app.services.parameter_service import ParameterService

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

_COLOR_OK = re.compile(r"#[0-9a-fA-F]{6}")

# href, etiqueta, roles que la ven además del administrador (None = todos los usuarios con sesión).
# Los roles salen de app/core/permissions.py: el menú y la autorización de cada ruta usan la misma fuente.
_MENU = (
    ("/panel", "Inicio", None),
    ("/menu", "Menú", perm.MENU_LEER),
    ("/pedidos", "Pedidos", perm.PEDIDOS_LEER),
    ("/inventario", "Inventario", perm.INVENTARIO),
    ("/solicitudes", "Solicitudes", perm.SOLICITUDES_LEER),
    ("/cotizaciones", "Cotizaciones", perm.COTIZACIONES_LEER),
    ("/ordenes-compra", "Órdenes de compra", perm.ORDENES_COMPRA),
    ("/kpis", "Indicadores", perm.KPI),
    ("/promociones", "Promociones", perm.PROMOCIONES_LEER),
    ("/admin/usuarios", "Usuarios", ()),
    ("/admin/roles", "Roles y permisos", ()),
    ("/admin/catalogos", "Catálogos", ()),
    ("/admin/parametros", "Parámetros", ()),
    ("/admin/auditoria", "Auditoría", ()),
    ("/admin/errores", "Logs de error", ()),
    ("/perfil", "Mi perfil", None),
)

# Presentación del menú: sección, icono (Bootstrap Icons) y descripción corta para las tarjetas del panel.
_VISTA = {
    "/panel": ("Principal", "bi-house-door", "Tu espacio de trabajo."),
    "/menu": ("Cocina y sala", "bi-journal-richtext", "Carta de platos, precios y recetas de la sucursal."),
    "/pedidos": ("Cocina y sala", "bi-receipt", "Registra y sigue los pedidos de cada mesa."),
    "/inventario": ("Cocina y sala", "bi-box-seam", "Existencias, referencias y alertas de stock."),
    "/solicitudes": ("Abastecimiento", "bi-clipboard2-check", "Pide productos y consulta lo que está en trámite."),
    "/cotizaciones": ("Abastecimiento", "bi-file-earmark-text", "Cotiza con proveedores y compara precios."),
    "/ordenes-compra": ("Abastecimiento", "bi-bag-check", "Emite órdenes desde cotizaciones opcionadas."),
    "/kpis": ("Análisis", "bi-graph-up-arrow", "Ventas, platos estrella y salud del abastecimiento."),
    "/promociones": ("Análisis", "bi-stars", "Productos destacados y tendencias del momento."),
    "/admin/usuarios": ("Administración", "bi-people", "Cuentas, roles y acceso del equipo."),
    "/admin/roles": ("Administración", "bi-shield-lock", "Matriz vigente de permisos por perfil."),
    "/admin/catalogos": ("Administración", "bi-collection", "Categorías, productos, marcas y proveedores."),
    "/admin/parametros": ("Administración", "bi-sliders", "Umbrales, horarios, marca y color."),
    "/admin/auditoria": ("Administración", "bi-journal-check", "Historial de acciones de negocio."),
    "/admin/errores": ("Administración", "bi-bug", "Fallos capturados, con módulo y traza."),
    "/perfil": ("Cuenta", "bi-person-circle", "Tus datos y tu contraseña."),
}

# El color por defecto anterior (verde Bootstrap) se sustituye por el de la nueva identidad gourmet,
# así las bases de datos ya creadas se ven bien sin tocar el parámetro. Cualquier otro color elegido se respeta.
COLOR_BASE = "#7a2433"
_COLOR_LEGADO = "#198754"


def enlaces_nav(role: str) -> list[dict]:
    items = []
    for href, label, roles in _MENU:
        if roles is None or role == "administrador" or role in roles:
            grupo, icono, descripcion = _VISTA.get(href, ("Otros", "bi-dot", ""))
            items.append({"href": href, "label": label, "group": grupo, "icon": icono, "desc": descripcion})
    return items


COLOR_SECUNDARIO_BASE = "#b8935a"
_LOGO_OK = re.compile(r"(https://|/static/)[^\s\"'<>\\]+")


def _rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _mezclar(color: str, destino: tuple[int, int, int], peso: float) -> str:
    """Mezcla `color` con `destino` (blanco o negro) para derivar los tonos claro y oscuro del acento."""
    r, g, b = (round(c + (d - c) * peso) for c, d in zip(_rgb(color), destino))
    return f"#{r:02x}{g:02x}{b:02x}"


def branding_context(db) -> dict:
    """Imagen corporativa parametrizada (RNF-GUI-01). No requiere sesión: también la usan login e inicio."""
    parametros = ParameterService(db)
    color = parametros.get("color_primario")
    if not _COLOR_OK.fullmatch(color or "") or color.lower() == _COLOR_LEGADO:
        color = COLOR_BASE
    secundario = parametros.get("color_secundario")
    if not _COLOR_OK.fullmatch(secundario or ""):
        secundario = COLOR_SECUNDARIO_BASE
    logo = parametros.get("logo_url")
    context = {
        "marca": parametros.get("nombre_marca"),
        "eslogan": parametros.get("eslogan"),
        "logo_url": logo if logo and _LOGO_OK.fullmatch(logo) else "",
        "color_primario": color,
        "color_rgb": "%d, %d, %d" % _rgb(color),
        "acento": None,   # solo se redefine el acento si el administrador cambió el color secundario
    }
    if secundario.lower() != COLOR_SECUNDARIO_BASE:
        context["acento"] = {
            "color": secundario, "rgb": "%d, %d, %d" % _rgb(secundario),
            "suave": _mezclar(secundario, (255, 255, 255), 0.58), "profundo": _mezclar(secundario, (0, 0, 0), 0.25),
        }
    return context


def branding_publico(db) -> dict:
    """Branding para páginas sin sesión (inicio, login): si la BD no responde, usa los valores por defecto."""
    try:
        return branding_context(db)
    except Exception:
        return {"marca": "Konrad Gourmet", "eslogan": DEFAULTS_ESLOGAN, "logo_url": "", "color_primario": COLOR_BASE,
                "color_rgb": "%d, %d, %d" % _rgb(COLOR_BASE), "acento": None}


DEFAULTS_ESLOGAN = "Cocina de autor, compras con criterio"


def alarmas_abiertas(user, db) -> int | None:
    """Alarmas de inventario abiertas visibles para el usuario; None si su rol no consulta inventario."""
    if user.role != "administrador" and user.role not in perm.INVENTARIO:
        return None
    from app.services.inventario_service import InventarioService
    sucursal = user.branch_id if user.role in perm.ROLES_CON_SUCURSAL else None
    return InventarioService(db).count_open_alarms(sucursal)


def page_context(user, db, **extra) -> dict:
    alarmas = alarmas_abiertas(user, db)
    nav = enlaces_nav(user.role)
    for item in nav:
        item["badge"] = alarmas if item["href"] == "/inventario" and alarmas else None
    context = {
        "user": user,
        "rol_label": ROLE_LABELS.get(user.role, user.role),
        "nav": nav,
        "alarmas_abiertas": alarmas,
        **branding_context(db),
    }
    context.update(extra)
    return context
