# Despliegue, dimensionamiento y recuperación ante desastres

Evidencia para los RNF de desempeño (DES-01 a DES-04) y SEG-02. Léelo con una idea clara en mente:
**el `docker-compose.yml` demuestra la arquitectura y el comportamiento (balanceo, failover, HTTPS, respaldo), no las cifras
de 200.000 usuarios y 1000 TPS**. Esas cifras se sustentan con el dimensionamiento de la sección 4 y una prueba de carga reducida.

## 1. Qué levanta `docker compose up --build`

```
 navegador ──HTTPS──▶ Nginx (80→443, TLS, límites) ──┬─▶ app1 ─┐
                                                      └─▶ app2 ─┼─▶ PostgreSQL ──▶ backup diario (7 días)
            worker (tareas programadas, 1 solo) ───────────────┘        ▲
            init (crea tablas y datos, se ejecuta 1 vez) ───────────────┘
            mailhog (correos de demostración)        volumen compartido: PDFs de cotizaciones
```

| Servicio | Rol | RNF |
|---|---|---|
| `nginx` | Termina TLS, redirige HTTP→HTTPS, reparte con `least_conn`, aparta instancias caídas, limita `/login` y `/soap` | SEG-02, DES-01, DES-03 |
| `app1`, `app2` | Misma imagen, **sin estado** (sesión en cookie firmada con la misma `SECRET_KEY`), sin planificador | DES-01, DES-02 |
| `worker` | Único proceso con el planificador: descuento diario y promociones del lunes | DES-02 |
| `init` | Crea tablas, parámetros y administrador **antes** de arrancar las instancias (evita carreras) | — |
| `db` | PostgreSQL 16 con volumen persistente | ALM-03 |
| `backup` | `pg_dump` comprimido cada 24 h, retención de 7 días | ALM-02 |
| `certs` | Genera un certificado autofirmado de demostración si no existe | SEG-02 |

### Puesta en marcha
```bash
cp .env.example .env        # cambia SECRET_KEY, ADMIN_PASSWORD y POSTGRES_PASSWORD (sin caracteres especiales en la de BD)
docker compose up --build
# https://localhost  → el navegador avisa del certificado autofirmado: es esperado en la demo
# http://localhost   → redirige a https
# http://localhost:8025 → bandeja de correos (MailHog)
```

### Demostraciones para la sustentación
1. **Failover (DES-03):** abre la app e inicia sesión → `docker compose stop app1` → recarga y sigue funcionando por `app2` **sin volver a iniciar sesión** (la sesión viaja en la cookie). `docker compose start app1` y vuelve al balanceo.
2. **HTTPS (SEG-02):** `curl -I http://localhost` devuelve `301` a `https://`.
3. **PDF compartido (ALM-01):** genera una cotización y abre su PDF varias veces: lo sirve cualquier instancia porque el volumen es común.
4. **Respaldo (ALM-02):** `docker compose exec backup ls /backups`. Restaurar: `gunzip -c /ruta/archivo.sql.gz | docker compose exec -T db psql -U kg konrad_gourmet`.
5. **Una sola ejecución de tareas:** `docker compose logs worker` muestra las dos tareas; las instancias web no ejecutan ninguna.
6. **SOAP con límite:** `GET https://localhost/soap` devuelve el WSDL; ráfagas por encima de 10 req/s reciben `503` de Nginx.

## 2. Prueba de carga reducida (Locust)

```bash
docker compose run --rm init python scripts/crear_usuarios_carga.py     # usuarios y catálogo mínimo
pip install -r requirements-carga.txt
locust -f tests/carga/locustfile.py --host https://localhost --headless -u 200 -r 20 -t 2m --csv resultados
```
Modelo de tráfico (supuesto **A8**): jefes de cocina (crear/consultar solicitudes = "transacciones de compras"), auxiliares, meseros y dirección comercial, con pesos 4:3:3:1 y 1–3 s de espera entre acciones.

**Resultados medidos** (complétalos con tu corrida; no se incluyen cifras inventadas):

| Escenario | Usuarios | Req/s | p95 (ms) | % errores | Observación |
|---|---|---|---|---|---|
| 2 instancias | 200 | _medir_ | _medir_ | _medir_ | |
| 1 instancia (`stop app2`) | 200 | _medir_ | _medir_ | _medir_ | |
| Failover en caliente (`stop app1` a mitad de prueba) | 200 | _medir_ | _medir_ | _medir_ | errores durante ≈10 s |

El dato clave es **R = req/s sostenidos por instancia con p95 aceptable** (p. ej. < 500 ms): alimenta la tabla siguiente.

## 3. Disponibilidad del 99,7 % (DES-03)

- 0,3 % de 8.760 h = **26,3 h de caída permitida al año** (≈ 2,2 h/mes, 131 min).
- Con instancias independientes de 99 % cada una, N = 2 da 99,99 % y N = 3 da 99,9999 % **teóricos**. Es solo la capa web: la disponibilidad real la limitan los componentes únicos.
- **Puntos únicos de falla en este compose:** Nginx y PostgreSQL. En la arquitectura objetivo se eliminan con dos balanceadores (IP virtual / balanceador del proveedor) y PostgreSQL con réplica y conmutación automática (p. ej. Patroni).

## 4. Dimensionamiento para 200.000 usuarios concurrentes y 1000 TPS (DES-01, DES-02)

Supuestos (declarados porque el enunciado no los da): cada usuario concurrente genera **1 petición por minuto** de media (A8) y las instancias se operan al **70 %** de su capacidad para absorber picos.

- Carga web: 200.000 / 60 ≈ **3.333 req/s**.
- Instancias necesarias = ⌈ 3.333 / (R × 0,7) ⌉, con R el valor medido en la sección 2:

| R (req/s por instancia) | Instancias | Conexiones a BD con el pool actual (2 procesos × 15) |
|---|---|---|
| 100 | 48 | 1.440 |
| 250 | 20 | 600 |
| 500 | 10 | 300 |

- **Conexiones:** PostgreSQL no admite ese número directamente (por defecto 100). La arquitectura objetivo coloca **PgBouncer** (modo transacción) delante de la BD; el pool por proceso se ajusta con `DB_POOL_SIZE` y `DB_MAX_OVERFLOW`.
- **1000 TPS de compras:** con 20 instancias son 50 TPS por instancia. Cada transacción escribe la operación y su fila de auditoría; se valida midiendo escrituras/s en la prueba de carga contra PostgreSQL. Si la BD primaria se satura, las lecturas pesadas (tablero BAM) pasan a la réplica.
- **Escalado:** `docker compose up -d --scale app1=…` no aplica a este archivo (las instancias están nombradas para Nginx); en Kubernetes/Swarm el mismo contenedor se replica con un `Deployment` y un `Service` en lugar de `app1/app2`.
- **Sin estado:** lo que permite todo lo anterior —ni sesión, ni archivos, ni tareas viven en la instancia (decisiones D1, D5, D7).

## 5. Recuperación ante desastres y centro de datos alterno (DES-04)

Diseño objetivo (no incluido en el compose):

| Elemento | Centro principal | Centro alterno |
|---|---|---|
| Aplicación | N instancias + Nginx | Mismo despliegue, en espera (o activo-activo) |
| Base de datos | PostgreSQL primaria | Réplica por *streaming replication* (asíncrona) |
| Archivos (PDF) | Almacenamiento compartido | Copia periódica (rsync / replicación de objetos) |
| Respaldos | `pg_dump` diario | Copia fuera del sitio |
| Tráfico | DNS / balanceador global | Se redirige al alterno al declarar el desastre |

Procedimiento de conmutación: (1) declarar el desastre; (2) promover la réplica (`pg_ctl promote`); (3) arrancar el worker **solo** en el alterno; (4) cambiar el DNS/balanceador; (5) validar con `/health/ready`.
- **RPO** (pérdida máxima de datos): con réplica asíncrona, segundos a pocos minutos; sin ella, hasta 24 h (respaldo diario). **RTO**: minutos con la réplica lista; horas restaurando desde respaldo. Usa los valores comprometidos en el supuesto **S10** de tu especificación.

## 6. Qué se demuestra y qué no

| Se demuestra con el código y el compose | Se sustenta solo con diseño y cálculo |
|---|---|
| Aplicación sin estado y varias instancias | 200.000 usuarios concurrentes |
| Balanceo, apartado de instancias caídas, failover | 1000 TPS sostenidos |
| HTTPS obligatorio, límites en login y SOAP | 99,7 % real (requiere eliminar los puntos únicos) |
| Tareas programadas una sola vez (worker) | Centro de datos alterno y réplica |
| Respaldo diario con retención, restauración | |

> Para cerrar la brecha: ejecuta la sección 2, completa las tablas y, si el profesor lo pide, repite la prueba con más usuarios en una máquina más potente.

## Preguntas probables
- **¿Cómo se comparten las sesiones entre instancias?** No se comparten: van en una cookie firmada con la misma `SECRET_KEY`; por eso un failover no cierra la sesión.
- **¿Por qué un worker aparte?** Con N instancias, un planificador dentro de cada una ejecutaría N veces el descuento diario y el correo de promociones.
- **¿Qué pasa con un POST si una instancia cae?** Nginx no lo reintenta (podría duplicar un pedido); el cliente ve el error y repite.
- **¿Y si cae Nginx o la BD?** Son los puntos únicos del compose; la arquitectura objetivo los duplica (sección 3).
