"""Despliegue: arranque idempotente, tareas programadas y coherencia de docker-compose / Nginx / Dockerfile."""

import ast
import re
from pathlib import Path

import pytest

from app.core.bootstrap import ensure_initial_admin
from app.core.config import settings
from app.models.dish import Dish
from app.models.user import User
from scripts.crear_usuarios_carga import ROLES_CARGA, correo_carga, crear_catalogo_minimo, crear_usuarios

RAIZ = Path(__file__).resolve().parent.parent


# ---------- Arranque ----------
def test_admin_inicial_se_crea_una_sola_vez(db, monkeypatch):
    monkeypatch.setattr(settings, "admin_email", "Root@Konrad.co")
    monkeypatch.setattr(settings, "admin_password", "ClaveSegura1!")
    assert ensure_initial_admin(db) is True
    assert ensure_initial_admin(db) is False          # varias instancias arrancando: no duplica
    admins = db.query(User).filter_by(email="root@konrad.co").all()
    assert len(admins) == 1 and admins[0].role == "administrador"


def test_sin_credenciales_no_se_crea_admin(db, monkeypatch):
    monkeypatch.setattr(settings, "admin_email", "")
    monkeypatch.setattr(settings, "admin_password", "")
    assert ensure_initial_admin(db) is False


def test_usuarios_de_carga_son_idempotentes(db):
    assert crear_catalogo_minimo(db) is True and crear_catalogo_minimo(db) is False
    assert len(crear_usuarios(db, "CargaTest1!")) == len(ROLES_CARGA)
    assert crear_usuarios(db, "CargaTest1!") == []
    assert {u.role for u in db.query(User).filter(User.email.like("carga_%"))} == set(ROLES_CARGA)
    assert db.query(Dish).filter_by(is_active=True).count() == 1


def test_no_pisa_el_catalogo_existente(db, datos):
    assert crear_catalogo_minimo(db) is False


def test_tareas_programadas_se_registran_con_sus_horarios():
    pytest.importorskip("apscheduler")
    from apscheduler.schedulers.background import BackgroundScheduler
    from app.core.scheduler import JOB_ID, JOB_PROMOCIONES, schedule_discount, schedule_promotions

    s = BackgroundScheduler()
    schedule_discount(s, "22:30"); schedule_promotions(s, "07:15")
    schedule_discount(s, "21:00")                        # reprogramar reemplaza, no duplica
    jobs = {j.id: str(j.trigger) for j in s.get_jobs()}
    assert set(jobs) == {JOB_ID, JOB_PROMOCIONES}
    assert "hour='21'" in jobs[JOB_ID] and "day_of_week='mon'" in jobs[JOB_PROMOCIONES]


def test_pool_de_conexiones_solo_aplica_a_postgresql():
    from app.core import database
    assert database.DATABASE_URL.startswith("sqlite") and database.pool_args == {}
    assert settings.db_pool_size > 0 and settings.db_max_overflow >= 0


def test_readiness_responde_503_si_la_bd_falla(db):
    pytest.importorskip("fastapi")
    from fastapi import HTTPException
    from app.routes.health import ready

    assert ready(db) == {"status": "ready"}

    class Caida:
        def execute(self, *_): raise RuntimeError("sin conexión")
    with pytest.raises(HTTPException) as e:
        ready(Caida())
    assert e.value.status_code == 503


# ---------- Coherencia de la infraestructura como código ----------
@pytest.fixture(scope="module")
def compose():
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load((RAIZ / "docker-compose.yml").read_text(encoding="utf-8"))["services"]


@pytest.fixture(scope="module")
def nginx():
    return (RAIZ / "deploy" / "nginx" / "nginx.conf").read_text(encoding="utf-8")


def test_dos_instancias_identicas_sin_planificador(compose):
    for nombre in ("app1", "app2"):
        env = compose[nombre]["environment"]
        assert env["SCHEDULER_ENABLED"] == "false", nombre          # si no, el descuento diario correría 2 veces
        assert env["COOKIE_SECURE"] == "true"
        assert env["DATABASE_URL"].startswith("postgresql+psycopg://")
        assert "pdf_data:/app/storage" in compose[nombre]["volumes"]    # PDFs compartidos (A5)
        assert compose[nombre]["healthcheck"]
    assert compose["app1"]["image"] == compose["app2"]["image"]
    assert compose["app1"]["env_file"] == compose["app2"]["env_file"]   # misma SECRET_KEY → sesión válida en ambas (D5)


def test_un_solo_worker_con_planificador(compose):
    assert compose["worker"]["environment"]["SCHEDULER_ENABLED"] == "true"
    assert compose["worker"]["command"] == ["python", "-m", "app.worker"]
    assert "deploy" not in compose["worker"] or "replicas" not in compose["worker"]["deploy"]


def test_inicializacion_antes_de_las_instancias(compose):
    assert compose["init"]["command"] == ["python", "-m", "app.init_db"]
    for nombre in ("app1", "app2", "worker"):
        assert compose[nombre]["depends_on"]["init"]["condition"] == "service_completed_successfully"
        assert compose[nombre]["depends_on"]["db"]["condition"] == "service_healthy"


def test_solo_nginx_publica_puertos_de_la_aplicacion(compose):
    assert set(compose["nginx"]["ports"]) == {"80:80", "443:443"}
    for nombre in ("db", "app1", "app2", "worker", "backup"):
        assert "ports" not in compose[nombre], nombre
    assert all(p.startswith("127.0.0.1:") for p in compose["mailhog"]["ports"])    # bandeja solo local


def test_respaldo_y_persistencia(compose):
    assert any("pg_dump" in c for c in compose["backup"]["command"])
    assert "-mtime +7" in compose["backup"]["command"][0]                      # retención
    assert any(v.startswith("pg_data:") for v in compose["db"]["volumes"])


def test_nginx_balancea_exactamente_las_instancias_del_compose(compose, nginx):
    servidores = set(re.findall(r"server (\w+):8000", nginx))
    assert servidores == {"app1", "app2"} and servidores <= set(compose)
    assert "max_fails" in nginx and "least_conn" in nginx


def test_nginx_exige_https(nginx):
    assert re.search(r"listen 80;.*?return 301 https://\$host\$request_uri;", nginx, re.S)
    assert "listen 443 ssl" in nginx and "ssl_protocols TLSv1.2 TLSv1.3;" in nginx
    assert "Strict-Transport-Security" in nginx
    assert "X-Forwarded-Proto $scheme" in nginx           # la app sabe que el cliente llegó por HTTPS


def test_nginx_no_reintenta_posts_y_limita_login_y_soap(nginx):
    assert "non_idempotent" not in nginx
    assert re.search(r"location = /login \{\s*limit_req zone=login", nginx)
    assert re.search(r"location /soap \{\s*limit_req zone=soap", nginx)


def test_imagen_sin_root_y_con_proxy_headers():
    dockerfile = (RAIZ / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"^USER kg$", dockerfile, re.M) and "--proxy-headers" in dockerfile
    ignorados = (RAIZ / ".dockerignore").read_text(encoding="utf-8").split()
    assert {".env", "venv/"} <= set(ignorados)            # ni secretos ni el entorno virtual entran a la imagen


def test_dependencias_de_produccion_fijadas():
    reqs = (RAIZ / "requirements.txt").read_text(encoding="utf-8")
    assert "psycopg" in reqs and "spyne" not in reqs
    sin_fijar = [l for l in reqs.splitlines() if l and not l.startswith("#") and "==" not in l]
    assert sin_fijar == ["apscheduler<4", "psycopg[binary]>=3.2,<4"]     # únicas excepciones deliberadas


def test_locustfile_es_python_valido_y_cubre_los_roles():
    fuente = (RAIZ / "tests" / "carga" / "locustfile.py").read_text(encoding="utf-8")
    ast.parse(fuente)
    roles = set(re.findall(r'^\s+rol(?:, weight)? = "(\w+)"', fuente, re.M))
    assert roles == set(ROLES_CARGA)                       # cada rol que crea el script tiene su flujo de carga
