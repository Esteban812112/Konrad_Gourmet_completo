import traceback
from functools import wraps

from sqlalchemy.orm import Session

from app.core.logger import get_logger
from app.models.system_log import ErrorLog


def _persistir_error(servicio, origen: str, exc: Exception) -> None:
    """Guarda el error en BD con una sesión aparte; nunca debe ocultar la excepción original."""
    db = getattr(servicio, "db", None)
    if db is None:
        return
    try:
        db.rollback()
        with Session(bind=db.get_bind()) as sesion:
            sesion.add(ErrorLog(origin=origen, message=str(exc)[:2000], traceback=traceback.format_exc()))
            sesion.commit()
    except Exception:  # pragma: no cover - el log de errores no debe romper el flujo
        get_logger().exception("No se pudo persistir el error en BD")


def registrar_errores(func):
    """Captura excepciones inesperadas, las registra en log y BD, y las vuelve a lanzar (RNF-MAN-02).

    Los ValueError son errores de validación de negocio (esperados): no se guardan como fallos del sistema.
    """

    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except ValueError:
            raise
        except Exception as exc:
            origen = f"{func.__module__}.{func.__qualname__}"
            get_logger().exception("Error en %s", origen)
            if args:
                _persistir_error(args[0], origen, exc)
            raise

    return wrapper
