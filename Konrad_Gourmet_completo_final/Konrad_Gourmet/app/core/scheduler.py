from apscheduler.schedulers.background import BackgroundScheduler

from app.core.database import SessionLocal
from app.core.logger import get_logger
from app.services.inventario_service import InventarioService
from app.services.parameter_service import ParameterService

JOB_ID = "descuento_diario_inventario"
JOB_PROMOCIONES = "promociones_semanales"


def run_daily_discount_job() -> None:
    """Tarea programada: descuenta el consumo de los pedidos pendientes de todas las sucursales."""
    with SessionLocal() as db:
        try:
            resumen = InventarioService(db).run_daily_discount()
            get_logger().info("Descuento diario ejecutado: %s", resumen)
        except Exception:  # ya registrado por @registrar_errores
            get_logger().error("Falló el descuento diario de inventario")


def run_weekly_promotions_job() -> None:
    """Tarea programada: correo semanal de promociones y tendencias a los jefes de cocina."""
    from app.services.promocion_service import PromocionService
    with SessionLocal() as db:
        try:
            resumen = PromocionService(db).enviar_promociones()
            get_logger().info("Promociones enviadas: %s", resumen)
        except Exception:  # ya registrado por @registrar_errores
            get_logger().error("Falló el envío semanal de promociones")


def schedule_promotions(scheduler: BackgroundScheduler, hora: str) -> None:
    hh, mm = hora.split(":")
    scheduler.add_job(run_weekly_promotions_job, "cron", day_of_week="mon", hour=int(hh), minute=int(mm),
                      id=JOB_PROMOCIONES, replace_existing=True)


def schedule_discount(scheduler: BackgroundScheduler, hora: str) -> None:
    hh, mm = hora.split(":")
    scheduler.add_job(run_daily_discount_job, "cron", hour=int(hh), minute=int(mm),
                      id=JOB_ID, replace_existing=True)


def start_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler()
    with SessionLocal() as db:
        parametros = ParameterService(db)
        hora, hora_promos = parametros.get("hora_descuento_diario"), parametros.get("hora_promociones")
    schedule_discount(scheduler, hora)
    schedule_promotions(scheduler, hora_promos)
    scheduler.start()
    return scheduler
