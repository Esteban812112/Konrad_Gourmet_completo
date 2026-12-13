from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET = "cambia-esta-clave-en-tu-archivo-env"


class Settings(BaseSettings):
    """Configuración única de la aplicación (Singleton vía lru_cache)."""

    app_name: str = "Konrad Gourmet"
    debug: bool = False
    secret_key: str = DEFAULT_SECRET
    database_url: str = "sqlite:///./konrad_gourmet.db"
    cookie_secure: bool = False

    # Pool de conexiones por proceso (solo PostgreSQL). Total de conexiones = procesos × (pool + overflow).
    db_pool_size: int = 10
    db_max_overflow: int = 5

    # Administrador inicial (bootstrap)
    admin_name: str = "Administrador del sistema"
    admin_email: str = ""
    admin_password: str = ""

    # Sucursal por defecto para la demo
    default_branch_name: str = "Sede Principal"

    # Correo: "log" solo registra; "smtp" envía (p. ej. MailHog en localhost:1025)
    email_backend: str = "log"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_from: str = "no-reply@konradgourmet.local"
    # Para un servidor real (Gmail, Outlook...): cifrado STARTTLS y credenciales. Vacíos = MailHog local.
    smtp_starttls: bool = False
    smtp_user: str = ""
    smtp_password: str = ""

    # Zona horaria de negocio: define qué es "hoy" para plazos y filtros por fecha (la BD guarda UTC).
    app_timezone: str = "America/Bogota"

    # Planificador (en producción corre en un worker aparte)
    scheduler_enabled: bool = True

    # Cotizaciones en PDF (A5: solo la ruta va a la BD)
    pdf_dir: str = "storage/cotizaciones"

    # Ministerio de Comercio: "simulado" o "soap"
    ministerio_mode: str = "simulado"
    ministerio_wsdl: str = ""
    ministerio_operation: str = "ConsultarPrecio"

    # Tendencias de redes sociales (simulado, S3): archivo JSON
    tendencias_path: str = "data/tendencias_redes.json"

    # Servicio SOAP expuesto a terceros: sin clave queda deshabilitado (RNF-INT-01)
    soap_api_key: str = ""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
