"""Definición única de roles y permisos de Konrad Gourmet.

Cada grupo lista los roles que pueden realizar la operación **además del administrador**, que
siempre tiene acceso total (`require_roles` lo agrega). Las rutas, el menú y la pantalla
«Roles y permisos» leen de aquí, así que la matriz no se puede desalinear del código.
"""

JEFE = "jefe_cocina"
MESERO = "mesero"
AUXILIAR = "auxiliar_compras"
DIR_COMPRAS = "director_compras"
DIR_COMERCIAL = "director_comercial"
ADMIN = "administrador"

ROLES_ORDEN = (JEFE, MESERO, AUXILIAR, DIR_COMPRAS, DIR_COMERCIAL, ADMIN)

# Roles que operan solo en su sucursal (jefe de cocina y mesero).
ROLES_CON_SUCURSAL = frozenset({JEFE, MESERO})

# --- Menú / platos -------------------------------------------------------------------------
MENU_LEER = (JEFE, MESERO)          # el mesero solo ve nombre, categoría y precio (sin recetas)
MENU_GESTIONAR = (JEFE,)            # crear, editar, activar/desactivar platos de su sucursal
RECETAS_LEER = (JEFE,)              # ingredientes de cada plato, categorías y productos

# --- Catálogo (categorías, productos, marcas, proveedores, sucursales) ---------------------
CATALOGO_LEER = (JEFE, AUXILIAR)    # listas desplegables de solicitudes y filtros de compras
CATALOGO_ADMINISTRAR = ()           # solo administrador

# --- Pedidos -------------------------------------------------------------------------------
PEDIDOS = (MESERO,)                 # crear pedidos (el mesero consulta los que registró)
PEDIDOS_LEER = (JEFE, MESERO)       # jefe: pedidos de su sucursal; mesero: solo los propios
PEDIDOS_PREPARAR = (JEFE,)          # cocina marca el pedido como PREPARADO (solo los de su sucursal)
PEDIDOS_VENDER_CANCELAR = (MESERO,)  # el mesero marca VENDIDO o cancela un pedido aún no preparado

# --- Inventario y solicitudes de alimentos -------------------------------------------------
INVENTARIO = (JEFE,)
SOLICITUDES_CREAR = (JEFE,)
SOLICITUDES_LEER = (JEFE, AUXILIAR)  # jefe: su sucursal; auxiliar: todas

# --- Compras -------------------------------------------------------------------------------
COTIZACIONES_CREAR = (AUXILIAR,)
COTIZACIONES_LEER = (AUXILIAR, DIR_COMPRAS)
COTIZACIONES_VALIDAR = (DIR_COMPRAS,)  # registrar precios recibidos y validar
PROVEEDORES_LEER = (AUXILIAR, DIR_COMPRAS)
PROVEEDORES_ADMINISTRAR = ()
ORDENES_COMPRA = (DIR_COMPRAS,)

# --- Dirección comercial -------------------------------------------------------------------
KPI = (DIR_COMERCIAL,)
PROMOCIONES_LEER = (JEFE, DIR_COMERCIAL)
PROMOCIONES_ENVIAR = (DIR_COMERCIAL,)

# --- Cuenta propia -------------------------------------------------------------------------
# Todo usuario autenticado puede ver y actualizar su propio perfil (/perfil).

# (funcionalidad, roles con acceso, roles con acceso limitado a su sucursal)
FUNCIONALIDADES = (
    ("Consultar menú", MENU_LEER, (JEFE, MESERO)),
    ("Crear y editar platos", MENU_GESTIONAR, (JEFE,)),
    ("Consultar pedidos", PEDIDOS_LEER, (JEFE, MESERO)),
    ("Crear pedidos", PEDIDOS, (MESERO,)),
    ("Marcar pedidos como preparados", PEDIDOS_PREPARAR, (JEFE,)),
    ("Marcar pedidos como vendidos o cancelarlos", PEDIDOS_VENDER_CANCELAR, (MESERO,)),
    ("Consultar inventario y alertas", INVENTARIO, (JEFE,)),
    ("Crear solicitudes de alimentos", SOLICITUDES_CREAR, (JEFE,)),
    ("Consultar solicitudes", SOLICITUDES_LEER, (JEFE,)),
    ("Crear cotizaciones", COTIZACIONES_CREAR, ()),
    ("Consultar cotizaciones", COTIZACIONES_LEER, ()),
    ("Registrar precios y validar cotizaciones", COTIZACIONES_VALIDAR, ()),
    ("Generar y consultar órdenes de compra", ORDENES_COMPRA, ()),
    ("Consultar tablero BAM", KPI, ()),
    ("Consultar promociones", PROMOCIONES_LEER, ()),
    ("Enviar promociones a jefes de cocina", PROMOCIONES_ENVIAR, ()),
    ("Administrar catálogos, proveedores y sucursales", CATALOGO_ADMINISTRAR, ()),
    ("Administrar usuarios y roles", (), ()),
    ("Administrar parámetros e imagen corporativa", (), ()),
    ("Consultar auditoría y logs", (), ()),
)


def celda_matriz(rol: str, roles: tuple, limitado: tuple) -> str:
    """Texto de una celda de la matriz: «Sí», «Limitado» o «No». El administrador siempre es «Sí»."""
    if rol == ADMIN:
        return "Sí"
    if rol in limitado:
        return "Limitado"
    return "Sí" if rol in roles else "No"


def matriz() -> list[dict]:
    return [
        {"funcionalidad": nombre, "celdas": [celda_matriz(r, roles, limitado) for r in ROLES_ORDEN]}
        for nombre, roles, limitado in FUNCIONALIDADES
    ]
