"""Inicialización de la base de datos (job de una sola ejecución antes de levantar las instancias).

Evita que varias instancias creen tablas y datos iniciales a la vez al arrancar.
Uso:  python -m app.init_db
"""

from app import models  # noqa: F401  (registra las tablas)
from app.core.bootstrap import ensure_initial_admin, seed_defaults
from app.core.database import Base, SessionLocal, engine
from app.core.logger import get_logger
from app.core.migrations import ensure_columns, migrar_datos_grupo1


def main() -> None:
    Base.metadata.create_all(bind=engine)
    ensure_columns(engine)
    with SessionLocal() as db:
        creado = ensure_initial_admin(db)
        seed_defaults(db)
        get_logger().info("Migración de datos (Grupo 1): %s", migrar_datos_grupo1(db))
    get_logger().info("Base de datos lista (administrador inicial creado: %s)", creado)


if __name__ == "__main__":
    main()
