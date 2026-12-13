# Cambios aplicados en esta revisión

## Pedidos
- El jefe de cocina ya puede abrir la pantalla de Pedidos y consultar los pedidos de su sucursal.
- El jefe de cocina puede marcar pedidos como PREPARADO.
- El mesero conserva la creación y consulta de sus propios pedidos, y puede marcar VENDIDO o CANCELADO según las transiciones permitidas.
- El administrador conserva la gestión completa.
- Se agregaron los permisos de consulta de pedidos a la matriz y al menú.
- La pantalla ya recibe explícitamente las variables de permisos que usa `pedidos.html`.
- El JavaScript conserva la columna de acciones y ahora inserta texto de datos en celdas sin interpretarlo como HTML.

## Inventario y alertas
- El proceso de descuento diario ahora también revisa existencias bajo el umbral aunque no existan pedidos pendientes.
- No duplica alarmas abiertas para el mismo producto y sucursal.
- Se mantiene la creación de alarmas al ajustar manualmente el stock y al descontar pedidos.

## Pruebas
- Se actualizaron pruebas de permisos y se agregaron pruebas de regresión para el acceso de cocina a pedidos y para la detección de stock bajo sin pedidos.
- Se verificó la sintaxis de Python (`compileall`) y JavaScript (`node --check`).
- No fue posible ejecutar `pytest` en este entorno porque falta la dependencia `passlib` y no hay acceso a Internet para instalar las dependencias. Ejecuta las pruebas localmente con `pip install -r requirements.txt` y `pytest -q`.

## Importante
Por seguridad, este paquete no incluye el archivo `.env` con configuración/secretos. Conserva tu `.env` actual. Si no lo tienes, créalo copiando `.env.example` y configura tus credenciales y `SECRET_KEY`.
La base de datos SQLite del proyecto sí se conserva. Haz una copia de seguridad antes de reemplazar archivos.
