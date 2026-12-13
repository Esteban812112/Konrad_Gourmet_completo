from datetime import date, datetime, time, timedelta, timezone


def utcnow() -> datetime:
    """Fecha/hora UTC sin zona (consistente con las columnas DateTime de la BD)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


_RESPALDO_COLOMBIA = timezone(timedelta(hours=-5))   # si el sistema no tiene base de zonas horarias


def _zona():
    try:
        from zoneinfo import ZoneInfo

        from app.core.config import settings
        return ZoneInfo(settings.app_timezone)
    except Exception:
        return _RESPALDO_COLOMBIA


def hoy_local() -> date:
    """Fecha de hoy en la zona horaria del negocio (no la del servidor ni UTC)."""
    return datetime.now(_zona()).date()


def inicio_del_dia_utc(dia: date) -> datetime:
    """Medianoche local de `dia` expresada en UTC sin zona, como las columnas DateTime de la BD."""
    local = datetime.combine(dia, time.min, tzinfo=_zona())
    return local.astimezone(timezone.utc).replace(tzinfo=None)
