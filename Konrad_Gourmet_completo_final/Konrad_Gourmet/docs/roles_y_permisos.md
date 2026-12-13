# Roles y permisos de Konrad Gourmet

La definición vive en **un solo lugar**: `app/core/permissions.py`. Las rutas (`require_roles(*perm.X)`), el menú
(`app/routes/_ui.py`) y la pantalla **Administración → Roles y permisos** (`/admin/roles`) leen de ahí, así que la matriz
no puede quedar distinta del código. **El administrador siempre tiene acceso total** (`require_roles` lo agrega).

## Matriz

| Funcionalidad | Jefe cocina | Mesero | Aux. compras | Dir. compras | Dir. comercial | Admin |
|---|---|---|---|---|---|---|
| Consultar menú | Limitado | Limitado (sin recetas) | No | No | No | Sí |
| Crear/editar platos | Limitado (su sucursal) | No | No | No | No | Sí |
| Crear y consultar pedidos | No | Limitado (solo los suyos) | No | No | No | Sí |
| Marcar pedidos como preparados | Limitado (su sucursal) | No | No | No | No | Sí |
| Marcar pedidos como vendidos o cancelarlos | No | Limitado (su sucursal) | No | No | No | Sí |
| Inventario y alertas | Limitado | No | No | No | No | Sí |
| Crear solicitudes de alimentos | Sí | No | No | No | No | Sí |
| Consultar solicitudes | Limitado (su sucursal) | No | Sí (todas) | No | No | Sí |
| Crear cotizaciones | No | No | Sí | No | No | Sí |
| Consultar cotizaciones | No | No | Sí | Sí | No | Sí |
| Registrar precios / validar cotizaciones | No | No | No | Sí | No | Sí |
| Órdenes de compra | No | No | No | Sí | No | Sí |
| Tablero BAM | No | No | No | No | Sí | Sí |
| Consultar promociones | Sí | No | No | No | Sí | Sí |
| Enviar promociones | No | No | No | No | Sí | Sí |
| Catálogos, proveedores, sucursales | No | No | No | No | No | Sí |
| Usuarios, parámetros, auditoría, logs | No | No | No | No | No | Sí |
| Mi perfil (nombre y contraseña) | Sí | Sí | Sí | Sí | Sí | Sí |

## Reglas que se validan en el servidor (no solo ocultando botones)

- Sin sesión: 401 (las pantallas redirigen al login). Con sesión pero sin permiso: 403.
- Cada 403 de rol queda en **Auditoría** como `ACCESO_DENEGADO` (usuario, método, ruta, rol).
- Jefe de cocina y mesero operan solo en su sucursal: platos, inventario, solicitudes y pedidos.
  El mesero, además, solo ve los pedidos que él registró y recibe los platos sin recetas.
- Todo plato pertenece a una sucursal (`dishes.branch_id`, obligatorio): cada sucursal ve y administra solo su menú y un
  pedido no admite platos de otra sucursal. Los platos «generales» anteriores se reparten al migrar (ver `docs/supuestos_grupo1.md`).
- Jefe de cocina y mesero deben tener sucursal asignada (la pantalla de usuarios la pide y la valida).
- Crear categorías, productos, marcas, proveedores y sucursales es solo del administrador.

## Decisiones tomadas (para documentar como supuestos)

- La matriz original marcaba algunas filas como «No» para el administrador (crear platos, crear pedidos, BAM...).
  Se siguió la instrucción de que **el administrador puede hacer todo**.
- El director de compras ya no ve solicitudes ni inventario, ni crea proveedores; el auxiliar de compras ya no ve
  inventario ni órdenes de compra; el jefe de cocina y el director comercial ya no consultan pedidos.
  Todo según el documento de roles.

## Pendiente / fuera de alcance de este cambio

- Catálogos: se pueden **crear y consultar**; editar o desactivar registros existentes no está implementado.
- «Unidades de medida» es el campo `unit` de cada producto (texto libre con sugerencias), no una tabla propia.
- «Imagen corporativa»: nombre y color se cambian en Parámetros; subir un logo no está implementado.
- Los roles son los seis fijos del sistema; no hay editor dinámico de permisos (la pantalla `/admin/roles` es de consulta).
- «Notificaciones» del jefe de cocina: ve las alarmas en Inventario y las promociones en `/promociones`.
