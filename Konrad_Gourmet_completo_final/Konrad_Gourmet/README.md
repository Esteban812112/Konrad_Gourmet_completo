# Konrad Gourmet — Sistema de abastecimiento

Monolito en capas (FastAPI + SQLAlchemy) según el documento de arquitectura. Versión 0.6.

## Requisitos
- Python 3.12+
- Visual Studio Code

## Instalación (Windows PowerShell)
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```
Edita `.env` y cambia obligatoriamente `SECRET_KEY`, `ADMIN_EMAIL` y `ADMIN_PASSWORD` antes de usar el sistema. El administrador inicial se crea automáticamente al iniciar la aplicación si esas dos variables tienen valor; si el correo ya existe, no se sobrescribe.

```powershell
uvicorn app.main:app --reload
```
Abre http://127.0.0.1:8000/login. El usuario inicial es el definido en `.env`. La pantalla de gestión está en `/admin/usuarios` y solo admite usuarios autenticados con rol `administrador`.

**Roles y permisos:** seis roles (jefe de cocina, mesero, auxiliar de compras, director de compras, director comercial y administrador; este último puede hacerlo todo). La matriz se define en `app/core/permissions.py`, se valida en el servidor y se puede consultar en `/admin/roles`. Detalle y supuestos en `docs/roles_y_permisos.md`.


## Estado frente al documento de arquitectura

| Requerimiento | Estado | Dónde |
| --- | --- | --- |
| Usuarios, roles, auditoría | Listo (+ política de contraseñas SEG-03, sucursal por usuario) | `UserService`, `/admin/usuarios` |
| 1. Platos (menú) | Listo: alta y edición con cantidad y unidad por ingrediente | `MenuService`, `/menu` |
| 2. Pedidos | Listo (API + pantalla) | `PedidoService`, `POST /api/orders` (mesero) |
| 3. Solicitudes de alimentos | Listo (API + pantalla, con correo de confirmación) | `SolicitudService`, `/api/requests` (jefe de cocina) |
| 4. Descuento diario + alarma 25 % | Listo (API + pantalla + APScheduler) | `InventarioService`, `/api/inventory` |
| 5. Cotizaciones | Listo (API + pantalla; Facade, PDF, correo, Adapter del Ministerio) | `CompraFacade`, `POST /api/quotations` (auxiliar de compras) |
| 6. Validación de cotizaciones | Listo (API + pantalla), umbrales parametrizables | `CotizacionService`, `/api/quotations/{id}/validate` (director de compras) |
| 7. Órdenes de compra | Listo (API + pantalla) | `OrdenCompraService`, `/api/purchase-orders` |
| 8. KPI (BAM) | Listo (API + tablero con gráficos) | `KpiService`, `GET /api/kpi` (director comercial) |
| Parámetros, auditoría, logs, correos | Listo (API + pantallas) | `/api/admin/*` (administrador) |

**Imagen corporativa (RNF-GUI-01):** además del nombre y el color primario, el administrador parametriza el color secundario (acento), el logo (`logo_url`: `https://…` o `/static/…`, vacío = logo por defecto) y el eslogan del menú, desde `/admin/parametros`. Aplican también al inicio y al login. El logo solo admite `https://` o rutas propias.

**Alarma de inventario visible (req. 4):** el jefe de cocina (de su sucursal) y el administrador (todas) ven una campana con el número de alarmas abiertas en la barra superior, una insignia en «Inventario» y un aviso en el panel.

**Contraseña (RNF-SEG-03):** mínimo 8 caracteres con mayúscula, minúscula y número, tal como pide el enunciado (no se exige símbolo).

**Solicitudes y platos:** la solicitud de alimentos incluye la unidad (lista dependiente del producto, solo unidades de la misma familia) y se guarda siempre en la unidad base; confirma por correo al solicitante al quedar en PENDIENTE. «Nuevo plato» captura cantidad y unidad por ingrediente.

**Hecho en esta iteración:** categoría → producto → marca (opcional) en solicitudes, consulta por fechas/producto/marca/estado con detalle, fecha máxima de plazo en la cotización (PDF y correo), los 3 KPIs del enunciado en el tablero BAM, servicio SOAP expuesto y promociones/tendencias.

**Supuesto A6 (KPIs):** «demanda» se mide sobre las solicitudes de alimentos (frecuencia; la cantidad desempata). «Último mes» = 30 días y «último año» = 365. El proveedor con mejores precios usa el índice ponderado ofrecido ÷ Ministerio × 100 solo sobre cotizaciones OPCIONADAS.

**Supuesto A7 (promociones):** la promoción es un descuento porcentual sugerido (parámetro `descuento_promocion`) sobre los productos más solicitados de los últimos 30 días. Las tendencias salen de `data/tendencias_redes.json` (simulado, S3) y solo cuentan si coinciden con un producto del catálogo. Se envían los lunes (hora en `hora_promociones`) y el director comercial puede enviarlas ya desde `/kpis`.

## Servicio SOAP (RNF-INT-01)

- WSDL: `GET /soap` · Endpoint: `POST /soap` (SOAP 1.1, document/literal) · Operación: `ConsultarEstadoSolicitud(numero, clave)`.
- Se habilita definiendo `SOAP_API_KEY` en `.env`; si está vacía el servicio responde que no está habilitado.
- Está hecho con la biblioteca estándar (no `spyne`): rechaza DTD y entidades (XXE / billion laughs), limita el tamaño a 16 KB, compara la clave en tiempo constante y no expone sucursal, solicitante ni productos.
- Prueba rápida con zeep: `zeep.Client("http://localhost:8000/soap").service.ConsultarEstadoSolicitud(numero=1, clave="...")`.

## Despliegue (docker compose)

`cp .env.example .env` → `docker compose up --build` → https://localhost. Levanta Nginx con TLS (80→443), 2 instancias sin estado, un worker de tareas programadas, PostgreSQL y un respaldo diario. Detalle, demostraciones, prueba de carga (Locust), dimensionamiento y recuperación ante desastres: `docs/despliegue_y_dimensionamiento.md`.

**Pendiente:** CSRF, Alembic, probar `MinisterioSoapAdapter` contra el WSDL real, y medir la prueba de carga (el compose y Docker no se han ejecutado en el entorno donde se escribió).
