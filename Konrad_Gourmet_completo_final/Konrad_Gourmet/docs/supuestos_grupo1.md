# Supuestos y decisiones del proyecto — Grupo 1 (lógica del negocio)

Reglas que el enunciado no fija con detalle y que el proyecto adopta. Cada una indica dónde vive en el código.

## Pedidos e inventario

| Tema | Decisión | Código |
|---|---|---|
| Ciclo de vida del pedido | `REGISTRADO → PREPARADO → VENDIDO`. `CANCELADO` solo desde `REGISTRADO`. Venta directa `REGISTRADO → VENDIDO` permitida. | `PedidoService.change_status` |
| Quién cambia el estado | Cocina (jefe de cocina) marca `PREPARADO`; el mesero marca `VENDIDO` o cancela. Cada uno en su sucursal; el administrador puede todo. | `PATCH /api/orders/{id}/status` |
| Cuándo se descuenta | El descuento diario (enunciado) toma los pedidos `PREPARADO`/`VENDIDO` con `processed_at` vacío. `REGISTRADO` y `CANCELADO` no consumen. `processed_at` evita descontar dos veces (p. ej. al pasar de PREPARADO a VENDIDO). | `InventoryRepository.pending_orders` |
| Mesa | Obligatoria al registrar el pedido. Pedidos para llevar no existen (si se agregan, serán un supuesto nuevo). | `PedidoService.create_order` |
| Platos por sucursal | `Dish.branch_id` obligatorio; cada sucursal ve y administra solo su menú; un pedido solo acepta platos de su sucursal. | `MenuService`, `MenuRepository` |
| Receta usada | Al crear el pedido se copian los ingredientes de la receta (`OrderItemIngredient`); cambiar la receta después no altera lo que ese pedido descuenta. Pedidos antiguos sin copia usan la receta actual. | `PedidoService`, `InventarioService._consumo_del_pedido` |
| Unidades | Cada ingrediente tiene una unidad base; inventario, solicitudes y cotizaciones van en ella. Una receta puede usar otra unidad de la misma familia (g↔kg, ml↔l, unidad↔docena) y se convierte automáticamente. Familias distintas (kg↔unidad) se rechazan. | `app/core/units.py` |
| Stock insuficiente | El inventario nunca queda negativo; el faltante se guarda (`InventoryShortage`), se crea alarma y se avisa al jefe de cocina. | `InventarioService.run_daily_discount` |
| Ingrediente sin registro de inventario | Se guarda un faltante `SIN_INVENTARIO` con alarma y correo; el consumo no se da por descontado en silencio. El pedido se marca procesado porque el faltante ya quedó persistido. | idem |
| Alarma | Stock ≤ 25 % de la referencia (parámetro). Una sola alarma abierta por producto y sucursal; se resuelve (junto con sus faltantes) al reponer por encima del umbral. | `InventarioService.set_stock` |

## Solicitudes y cotizaciones

| Tema | Decisión |
|---|---|
| Marcas | La cotización consolida por (producto, marca): marcas distintas, o con y sin marca, van en líneas distintas; la misma marca se suma. Cada línea guarda `brand_id` y sus líneas de solicitud de origen (`quotation_item_sources`). |
| Varios proveedores | Una solicitud `PENDIENTE` o `EN_TRAMITE` puede recibir cotizaciones de varios proveedores. Se rechaza repetir la misma cotización (mismo proveedor y mismas líneas) mientras la anterior siga `ENVIADA`. |
| Cobertura | La solicitud pasa a `EN_TRAMITE` cuando **cada** una de sus líneas tiene al menos una cotización. Se puede cotizar solo algunas líneas (`request_item_ids`). |
| Total sugerido | Σ cantidad × precio estándar de cada línea. Solo se fija cuando todas las líneas tienen precio del Ministerio; si el servicio cayó queda vacío y se completa al validar la cotización. |
| Correo | `Quotation.email_status` = `ENVIADO` / `FALLIDO` / `PENDIENTE`, con `email_error` y `email_sent_at`. Un fallo de correo no revierte la cotización. El PDF y el correo muestran la marca («Sin marca» cuando no tiene). |

## Validación y compras

- Límites: más del 25 % por encima del precio del Ministerio → `RECHAZADA`; más del 50 % por debajo → `SOSPECHOSA`; los límites exactos son `OPCIONADA` (parámetros `rechazo_sobreprecio` y `sospechosa_descuento`).
- **Estado general de la cotización = el más grave de sus productos** (`RECHAZADA` > `SOSPECHOSA` > `OPCIONADA`). El porcentaje se evalúa por producto, no sobre el total.
- La validación es todo o nada: si falta algún precio estándar no se valida nada, no se inventa ningún precio, la consulta fallida queda en el registro de errores y se puede reintentar.
- Solo una cotización `OPCIONADA` genera orden de compra, una sola por cotización; el total es Σ cantidad × precio ofrecido.

## Indicadores BAM

- **Demanda = cantidad total solicitada** en el periodo (no el número de solicitudes, que se muestra aparte). Las cantidades se normalizan a la unidad de referencia de su familia (kg, l, unidad). Productos de familias distintas no se comparan entre sí: el ranking pone primero la familia con más demanda total.
- Sucursal de mayor demanda: misma regla, sumando por familia y ordenando por la familia dominante; desempata el número de solicitudes.
- Proveedor con mejores precios: índice = Σ(ofrecido × cantidad) ÷ Σ(estándar × cantidad) × 100 sobre cotizaciones `OPCIONADA`; menor es mejor.
- Periodos móviles: último mes = 30 días, último año = 365 días (no mes/año calendario).

## Datos anteriores a estos cambios

`python -m app.init_db` (y el arranque de la aplicación) ejecuta `migrar_datos_grupo1`: agrega las columnas nuevas, asigna los platos sin sucursal a la primera sucursal activa y los copia (con receta) a las demás, pone «SIN MESA» a pedidos sin mesa y marca `VENDIDO` los pedidos que ya estaban descontados.
