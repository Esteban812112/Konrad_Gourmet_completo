# Konrad Gourmet — Sistema de abastecimiento para restaurantes

Aplicación web para gestionar el **abastecimiento de un restaurante**: menú y recetas, pedidos, inventario con alarmas, solicitudes de alimentos, cotizaciones a proveedores, validación de precios, órdenes de compra, indicadores (KPI) y promociones.

Está construida como un **monolito en capas, sin estado**, con **FastAPI** y **SQLAlchemy**, siguiendo el *Documento de Arquitectura de Software* (v2.0) y la *Especificación de Requerimientos No Funcionales* del proyecto.

---

## Tabla de contenido

1. [Características](#características)
2. [Tecnologías](#tecnologías)
3. [Arquitectura](#arquitectura)
4. [Estructura del proyecto](#estructura-del-proyecto)
5. [Requisitos](#requisitos)
6. [Instalación y ejecución local](#instalación-y-ejecución-local)
7. [Configuración (`.env`)](#configuración-env)
8. [Roles y permisos](#roles-y-permisos)
9. [Pantallas y API](#pantallas-y-api)
10. [Servicio SOAP](#servicio-soap)
11. [Pruebas](#pruebas)
12. [Despliegue con Docker](#despliegue-con-docker)
13. [Seguridad](#seguridad)
14. [Documentación adicional](#documentación-adicional)
15. [Estado y limitaciones](#estado-y-limitaciones)

---

## Características

| # | Módulo | Qué hace |
|---|--------|----------|
| — | **Usuarios, roles y auditoría** | Gestión de usuarios por sucursal, 6 roles con permisos validados en el servidor, política de contraseñas y registro de auditoría. |
| 1 | **Platos (menú)** | Alta y edición de platos con cantidad y unidad por ingrediente. |
| 2 | **Pedidos** | El mesero registra pedidos (mesa obligatoria). El inventario se descuenta al pasar a *PREPARADO* o *VENDIDO*, sin doble descuento. |
| 3 | **Solicitudes de alimentos** | El jefe de cocina solicita productos (categoría → producto → marca opcional) en unidades compatibles; se confirma por correo. |
| 4 | **Inventario y alarmas** | Descuento diario programado y alarma cuando el stock baja del 25 %, con campana visible para el jefe de cocina. |
| 5 | **Cotizaciones** | Genera la cotización con **PDF**, consulta el precio de referencia del Ministerio y envía correo al proveedor. |
| 6 | **Validación de cotizaciones** | El director de compras valida los precios con umbrales parametrizables (25 % / 50 %). |
| 7 | **Órdenes de compra** | Emisión de órdenes a partir de cotizaciones aprobadas. |
| 8 | **KPI (BAM)** | Plato y producto de mayor demanda del último mes y proveedor con mejores precios del último año. |
| — | **Promociones** | Descuentos sugeridos sobre los productos más solicitados, cruzados con tendencias externas; envío semanal y manual. |
| — | **Administración** | Parámetros del sistema, imagen corporativa, catálogos, auditoría, registro de errores y de correos. |
| — | **Integración SOAP** | Servicio web para que terceros consulten el estado de una solicitud. |

---

## Tecnologías

| Parte | Tecnología |
|-------|------------|
| Lenguaje | Python 3.12 o superior |
| Backend / API | FastAPI + Uvicorn |
| Validación y configuración | Pydantic, pydantic-settings, python-dotenv |
| Base de datos | SQLite (desarrollo) · PostgreSQL 16 (despliegue) |
| Acceso a datos | SQLAlchemy (ORM) con patrón Repositorio |
| Frontend | Plantillas Jinja2 + HTML + Bootstrap 5 + JavaScript (`fetch`) |
| Seguridad | Sesión por cookie firmada (itsdangerous), contraseñas con bcrypt (passlib) |
| Tareas programadas | APScheduler (con un *worker* aparte en despliegue) |
| PDF | ReportLab |
| Integraciones | Cliente SOAP con zeep (Ministerio), servidor SOAP propio, correo SMTP |
| Despliegue | Docker, Docker Compose, Nginx (TLS y balanceo) |
| Pruebas | pytest, httpx; Locust para carga |

---

## Arquitectura

Monolito en **4 capas**. Cada capa solo llama a la de abajo.

| Capa | Carpetas | Responsabilidad |
|------|----------|-----------------|
| 1. Presentación | `routes/`, `templates/`, `static/`, `soap/` | Recibe la petición, valida el rol y responde. |
| 2. Servicios | `services/`, `facades/`, `factories/`, `integrations/` | Reglas del negocio. |
| 3. Acceso a datos | `repositories/`, `models/` | Lectura y escritura en la base de datos. |
| 4. Almacenamiento | SQLite / PostgreSQL, PDF | Persistencia. |

Hay además componentes **transversales**: seguridad y permisos, auditoría y manejo de errores (decoradores), configuración y logger.

### Patrones de diseño

| Patrón | Dónde está | Para qué |
|--------|------------|----------|
| **Singleton** | `core/config.py` (`get_settings`), `core/database.py` (motor), `core/logger.py` | Una sola configuración, conexión y logger. |
| **Factory** | `factories/notificador.py` (`NotificadorFactory`) | Crea el notificador (correo o consola) sin que el servicio conozca el canal. |
| **Adapter** | `integrations/ministerio.py`, `integrations/tendencias.py` | Traduce servicios externos (SOAP, archivo) a una interfaz propia. |
| **Facade** | `facades/compra_facade.py` (`CompraFacade`) | Un único punto de entrada para el proceso de cotización. |
| **Decorator** | `decorators/auditoria.py`, `decorators/errores.py` | Auditoría y registro de errores sin repetir código. |
| **Repositorio** | `repositories/` | Aísla el acceso a datos del resto del sistema. |

---

## Estructura del proyecto

```
Konrad_Gourmet/
├── app/
│   ├── core/            # configuración, base de datos, seguridad, permisos, scheduler, logger
│   ├── models/          # entidades SQLAlchemy
│   ├── schemas/         # esquemas de entrada/salida (Pydantic)
│   ├── repositories/    # acceso a datos
│   ├── services/        # reglas del negocio
│   ├── facades/         # CompraFacade
│   ├── factories/       # NotificadorFactory
│   ├── integrations/    # adaptadores: Ministerio y tendencias
│   ├── decorators/      # @auditar, @registrar_errores
│   ├── routes/          # páginas y API REST
│   ├── soap/            # servicio SOAP propio
│   ├── templates/       # vistas Jinja2
│   ├── static/          # CSS, JS, imágenes
│   ├── main.py          # punto de entrada de FastAPI
│   ├── worker.py        # tareas programadas (despliegue)
│   └── init_db.py       # inicialización de la base de datos
├── data/                # tendencias_redes.json (fuente simulada)
├── deploy/nginx/        # configuración de Nginx
├── docs/                # documentación técnica
├── scripts/             # respaldo, pruebas de correo, usuarios de carga
├── tests/               # pruebas automatizadas y de carga
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── .env.example
```

---

## Requisitos

- **Python 3.12 o superior**
- **Git**
- **Visual Studio Code** (recomendado)
- *Opcional:* Docker Desktop, para el despliegue completo

---

## Instalación y ejecución local

Clona el repositorio y entra a la carpeta del proyecto (la que contiene `requirements.txt`).

### Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

> Si PowerShell bloquea la activación: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

### Configurar y arrancar

1. Edita `.env` y cambia **obligatoriamente** `SECRET_KEY`, `ADMIN_EMAIL` y `ADMIN_PASSWORD`.
2. Inicia el servidor:

```bash
uvicorn app.main:app --reload
```

3. Abre <http://127.0.0.1:8000/login> e inicia sesión con el administrador definido en `.env`.

El administrador inicial se crea automáticamente al arrancar si `ADMIN_EMAIL` y `ADMIN_PASSWORD` tienen valor; si el correo ya existe, no se sobrescribe. La base de datos SQLite (`konrad_gourmet.db`) se crea sola en el primer arranque.

Para generar una `SECRET_KEY` segura:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

---

## Configuración (`.env`)

Copia `.env.example` a `.env`. **Nunca subas `.env` al repositorio** (ya está en `.gitignore`).

| Variable | Descripción | Ejemplo / valor por defecto |
|----------|-------------|-----------------------------|
| `APP_NAME` | Nombre de la aplicación | `Konrad Gourmet` |
| `DEBUG` | Modo depuración | `false` |
| `SECRET_KEY` | Clave para firmar las sesiones (**cámbiala**) | cadena aleatoria larga |
| `DATABASE_URL` | Conexión a la base de datos | `sqlite:///./konrad_gourmet.db` |
| `COOKIE_SECURE` | Cookie solo por HTTPS (`true` en producción) | `false` |
| `ADMIN_NAME`, `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Administrador inicial | — |
| `EMAIL_BACKEND` | `log` (solo registra) o `smtp` (envía) | `log` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM` | Servidor de correo | `localhost`, `1025` |
| `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_STARTTLS` | Credenciales SMTP reales (p. ej. Gmail con contraseña de aplicación) | — |
| `SCHEDULER_ENABLED` | Activa las tareas programadas | `true` |
| `MINISTERIO_MODE` | `simulado` o `soap` | `simulado` |
| `MINISTERIO_WSDL`, `MINISTERIO_OPERATION` | Servicio SOAP del Ministerio | — / `ConsultarPrecio` |
| `SOAP_API_KEY` | Clave para el servicio SOAP propio (vacía = deshabilitado) | — |
| `APP_TIMEZONE` | Zona horaria de negocio | `America/Bogota` |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `UVICORN_WORKERS` | Solo para `docker compose` | — |

Para enviar correos reales, usa `EMAIL_BACKEND=smtp` y configura las variables `SMTP_*`. Puedes probarlo con:

```bash
python scripts/probar_correo.py tucorreo@ejemplo.com
```

---

## Roles y permisos

Hay seis roles. La matriz se define en `app/core/permissions.py`, se valida **en el servidor** y se puede consultar en `/admin/roles`.

| Rol | Qué hace principalmente |
|-----|-------------------------|
| **Administrador** | Gestiona usuarios, parámetros, catálogos, auditoría y logs; puede hacerlo todo. |
| **Jefe de cocina** | Solicitudes de alimentos, inventario y alarmas de su sucursal. |
| **Mesero** | Registra pedidos. |
| **Auxiliar de compras** | Genera cotizaciones. |
| **Director de compras** | Valida cotizaciones y emite órdenes de compra. |
| **Director comercial** | Consulta KPI y envía promociones. |

Detalle y supuestos en `docs/roles_y_permisos.md`.

---

## Pantallas y API

### Pantallas

| Ruta | Descripción |
|------|-------------|
| `/login` | Inicio de sesión |
| `/menu` | Gestión del menú y platos |
| `/pedidos` | Registro y consulta de pedidos |
| `/solicitudes` | Solicitudes de alimentos |
| `/inventario` | Inventario y alarmas |
| `/cotizaciones` | Cotizaciones y validación |
| `/ordenes-compra` | Órdenes de compra |
| `/kpis` | Tablero de indicadores (BAM) |
| `/promociones` | Promociones y tendencias |
| `/admin/usuarios` | Gestión de usuarios |
| `/admin/roles` | Matriz de roles y permisos |
| `/admin/parametros` | Parámetros e imagen corporativa |
| `/admin/catalogos` | Catálogos |
| `/admin/auditoria` · `/admin/errores` | Auditoría y errores |
| `/docs` | Documentación interactiva de la API (**solo administrador**) |

### Endpoints principales de la API

| Método y ruta | Rol | Función |
|---------------|-----|---------|
| `POST /api/orders` | Mesero | Registrar un pedido |
| `/api/requests` | Jefe de cocina | Solicitudes de alimentos |
| `/api/inventory` | Jefe de cocina | Inventario y alarmas |
| `POST /api/quotations` | Auxiliar de compras | Generar cotización |
| `/api/quotations/{id}/validate` | Director de compras | Validar cotización |
| `/api/purchase-orders` | Director de compras | Órdenes de compra |
| `GET /api/kpi` | Director comercial | Indicadores |
| `/api/admin/*` | Administrador | Parámetros, auditoría, logs, correos |
| `GET /health`, `GET /health/ready` | — | Chequeos de salud para el balanceador |

La documentación completa e interactiva está en `/docs` (con sesión de administrador).

---

## Servicio SOAP

Permite a terceros consultar el estado de una solicitud (RNF-INT-01).

- **WSDL:** `GET /soap`
- **Endpoint:** `POST /soap` (SOAP 1.1, document/literal)
- **Operación:** `ConsultarEstadoSolicitud(numero, clave)`
- Se habilita definiendo `SOAP_API_KEY` en `.env`; si está vacía, el servicio responde que no está habilitado.
- Implementado con la biblioteca estándar: rechaza DTD y entidades (XXE), limita el tamaño del mensaje, compara la clave en tiempo constante y no expone datos sensibles.

Ejemplo con zeep:

```python
import zeep
client = zeep.Client("http://localhost:8000/soap")
print(client.service.ConsultarEstadoSolicitud(numero=1, clave="TU_CLAVE"))
```

---

## Pruebas

Con el entorno virtual activo, desde la carpeta del proyecto:

```bash
pytest -q
```

El proyecto incluye 136 pruebas automatizadas que cubren roles y permisos, reglas de negocio, el servicio SOAP, promociones y la configuración de despliegue.

**Prueba de carga (Locust):**

```bash
pip install -r requirements-carga.txt
python scripts/crear_usuarios_carga.py        # solo en entornos de prueba
locust -f tests/carga/locustfile.py
```

> `crear_usuarios_carga.py` crea cuentas con contraseña conocida: **no lo uses en producción**.

---

## Despliegue con Docker

Levanta la arquitectura completa de demostración: Nginx con TLS, 2 instancias de la aplicación sin estado, un worker de tareas programadas, PostgreSQL, MailHog (bandeja de correos de prueba) y un respaldo diario.

```bash
cp .env.example .env        # en Windows: Copy-Item .env.example .env
# edita .env (define POSTGRES_PASSWORD, SECRET_KEY, etc.)
docker compose up --build
```

Abre <https://localhost> (el certificado de demostración es autofirmado). Los correos de prueba se ven en <http://127.0.0.1:8025>.

Más detalle sobre dimensionamiento, prueba de carga y recuperación ante desastres en `docs/despliegue_y_dimensionamiento.md`.

**Respaldo en SQLite:** `python scripts/backup_db.py` (conserva las últimas 7 copias).

---

## Seguridad

- Contraseñas con **bcrypt**; política de mínimo 8 caracteres con mayúscula, minúscula y número.
- Sesión por **cookie firmada**; usa `COOKIE_SECURE=true` detrás de HTTPS.
- **Permisos validados en el servidor** para cada ruta (no solo en el menú).
- `/docs` de la API restringido al administrador.
- Nginx con TLS 1.2/1.3, HSTS y límite de peticiones en `/login` y `/soap`.
- Auditoría de acciones y registro de errores.
- **No subas `.env`, la base de datos ni contraseñas al repositorio.** El `.gitignore` ya los excluye.

---

## Documentación adicional

| Documento | Contenido |
|-----------|-----------|
| `docs/roles_y_permisos.md` | Matriz de roles y supuestos |
| `docs/despliegue_y_dimensionamiento.md` | Despliegue, carga, dimensionamiento y recuperación |
| `docs/supuestos_grupo1.md` | Decisiones y supuestos del primer grupo de requerimientos |
| `docs/cambios_para_el_documento_de_arquitectura.md` | Cambios pendientes de reflejar en el documento de arquitectura |
| `CAMBIOS_REVISION.md` | Registro de la última revisión |

Principales supuestos de negocio:

- **KPI:** «demanda» se mide sobre las solicitudes de alimentos; «último mes» = 30 días y «último año» = 365. El proveedor con mejores precios usa el índice ponderado *ofrecido ÷ Ministerio × 100* sobre cotizaciones opcionadas.
- **Promociones:** descuento porcentual (parámetro `descuento_promocion`) sobre los productos más solicitados de los últimos 30 días; las tendencias vienen de `data/tendencias_redes.json` (simulado). Se envían los lunes y pueden enviarse manualmente desde `/kpis`.

---

## Estado y limitaciones

Todos los módulos del enunciado están implementados (API y pantalla). Quedan estos puntos pendientes o simulados:

- **Pendiente:** protección CSRF, migraciones con Alembic, probar `MinisterioSoapAdapter` contra el WSDL real del Ministerio y medir la prueba de carga a escala.
- **Por diseño / simulado:** el correo certificado (RNF-SEG-05) es una simulación; el centro de datos alterno (RNF-DES-04) es solo una propuesta; la disponibilidad y el rendimiento objetivo (RNF-DES-01 y DES-03) se sustentan con el diseño y una prueba de carga reducida.
- Ejecuta `pip-audit -r requirements.txt` antes de una entrega para revisar vulnerabilidades en las dependencias.

---

## Autores

Proyecto académico — **Konrad Gourmet**.
Equipo: *(completar con los nombres de los integrantes)*

## Licencia

*(Definir: por ejemplo, uso académico o MIT.)*
