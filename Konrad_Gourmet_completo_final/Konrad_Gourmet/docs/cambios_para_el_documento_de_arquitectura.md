# Cambios del código que debe reflejar el Documento de Arquitectura

| Sección | Cambiar | Por qué |
|---|---|---|
| 6.2 Factory | `crear('correo' \| 'alarma')` → `crear('correo' \| 'consola')`. La alarma en la aplicación se guarda en la tabla `Alarm` desde `InventarioService`. | Así está en `factories/notificador.py`. |
| 6.3, 11, 15 | La carpeta es `app/integrations/` (no `adapters/`); contiene `ministerio.py` y `tendencias.py`. | Código actual. |
| 6.4, 15 | `CompraFacade` vive en `app/facades/`. Firma: `generar_solicitud_cotizacion(request_ids, supplier_id, deadline)`. | `deadline` es la fecha máxima de plazo (req. 5). |
| 8 Modelo de datos | Agregar `Marca`; `Producto.category_id`; `SolicitudDetalle.brand_id`; `Cotización.deadline`. | Lista dependiente categoría→producto y marca opcional. |
| 11, 12, 13 (D8), 14 | **SOAP expuesto sin `spyne`**: `app/soap/` con SOAP 1.1 document/literal sobre la biblioteca estándar. `zeep` solo para consumir. | `spyne` depende de `lxml` y no tiene versiones recientes (riesgo con TEC-02); el servicio se puede probar por completo y se endurece contra XXE. |
| 5 Módulos | Agregar `PromocionService` (req. 7), `TendenciasArchivoAdapter` y la ruta `/api/promotions`. | Requerimiento 7. |
| 3 Supuestos | Agregar **A6** (demanda de KPIs medida sobre solicitudes; ventanas de 30 y 365 días; índice de precio del proveedor solo con OPCIONADAS) y **A7** (promoción = descuento parametrizable sobre lo más solicitado + tendencias del archivo simulado). | Ver README. |
| 7.2 | Agregar el envío semanal de promociones (lunes, hora parametrizable) al planificador. | `core/scheduler.py`. |
| 10 Seguridad | Agregar: servicio SOAP con clave de integración (`SOAP_API_KEY`), comparación en tiempo constante, rechazo de DTD/entidades y límite de 16 KB. | `app/soap/`. |
| 9, 14 | `scripts/backup_db.py` cubre ALM-02. Versiones fijadas en `requirements.txt` (TEC-02). | Ya implementado. |
| 9.1 / 9.2 Despliegue | Reemplazar los diagramas por `docker-compose.yml`: Nginx (TLS, `least_conn`, apartado de instancias), app1/app2, **worker** aparte, **init** previo, PostgreSQL, backup diario y volumen compartido de PDFs. El diagrama de demostración (un PC, SQLite) sigue siendo válido. | `docs/despliegue_y_dimensionamiento.md` |
| 9.1 DES-01 | Agregar el pool configurable (`DB_POOL_SIZE`, `DB_MAX_OVERFLOW`), PgBouncer en la arquitectura objetivo y el dimensionamiento con sus supuestos (A8). | Sección 4 de ese documento |
| 16 Riesgos | Agregar: Nginx y PostgreSQL son puntos únicos de falla en el compose; las cifras de desempeño no se miden a escala real. | Sección 3 y 6 |
| 15 Estructura | Agregar `app/soap/`, `app/worker.py`, `app/init_db.py`, `deploy/nginx/`, `tests/carga/`, `Dockerfile`, `docker-compose.yml`. | Árbol actual |
| 7.2 Req. 4 | La alarma también se muestra en toda la aplicación (campana en la barra superior, insignia en «Inventario» y aviso en el panel) además de la pantalla de inventario y el correo. | `routes/_ui.py` (`alarmas_abiertas`). |
| 8 Parámetros / GUI-01 | Parámetros de imagen corporativa: `nombre_marca`, `color_primario`, `color_secundario`, `logo_url`, `eslogan`. | `services/parameter_service.py`, `routes/_ui.py`. |
| 10 Seguridad | Política de contraseña = enunciado: 8 caracteres, mayúscula, minúscula y número (sin símbolo obligatorio). El logo solo admite `https://` o `/static/`. | `core/security.py`. |
| 6.2 / 7 Req. 3 | La solicitud lleva unidad (lista dependiente del producto) y se guarda siempre en la unidad base; confirma por correo al solicitante al quedar en PENDIENTE. | `SolicitudService`. |

