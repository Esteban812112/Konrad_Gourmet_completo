from functools import wraps

from app.models.audit_log import AuditLog


def auditar(accion: str, entidad: str = "Usuario", detalle=None):
    """Registra la operación exitosa en la tabla transversal de auditoría (RNF-MAN-01).

    Requiere que el servicio tenga `self.db` y que se pase `actor_id` como argumento con nombre.
    `detalle` es opcional: función que recibe el resultado y devuelve el texto del detalle.
    """

    def decorator(func):
        @wraps(func)
        def wrapper(self, *args, **kwargs):
            actor_id = kwargs.get("actor_id")
            result = func(self, *args, **kwargs)
            if detalle is not None:
                texto = f"{accion}: {detalle(result)}"
            else:
                texto = f"{accion}: {entidad.lower()}_id={getattr(result, 'id', 'N/A')}"
            self.db.add(AuditLog(user_id=actor_id, action=accion, entity=entidad, detail=texto))
            self.db.commit()
            return result

        return wrapper

    return decorator
