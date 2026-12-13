
from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


# --------------------------------------------------
# BASE DE DATOS
# --------------------------------------------------

class Base(DeclarativeBase):
    pass


# --------------------------------------------------
# CONFIGURACIÓN DE CONEXIÓN
# --------------------------------------------------

DATABASE_URL = settings.database_url

connect_args = {}

if DATABASE_URL.startswith("sqlite"):
    connect_args = {
        "check_same_thread": False,
        "timeout": 30,
    }


# --------------------------------------------------
# MOTOR DE SQLALCHEMY
# --------------------------------------------------

# SQLite (demo) no usa pool dimensionable; PostgreSQL sí (RNF-DES-01).
pool_args = {} if DATABASE_URL.startswith("sqlite") else {
    "pool_size": settings.db_pool_size,
    "max_overflow": settings.db_max_overflow,
}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    echo=settings.debug,
    pool_pre_ping=True,
    **pool_args,
)


# --------------------------------------------------
# ACTIVAR CLAVES FORÁNEAS EN SQLITE
# --------------------------------------------------

if DATABASE_URL.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


# --------------------------------------------------
# FÁBRICA DE SESIONES
# --------------------------------------------------

SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


# --------------------------------------------------
# DEPENDENCIA PARA FASTAPI
# --------------------------------------------------

def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
