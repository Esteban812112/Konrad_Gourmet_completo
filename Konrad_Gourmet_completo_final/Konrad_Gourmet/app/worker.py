"""Worker de tareas programadas: un único proceso aparte de los servidores web (RNF-DES-02).

Así las N instancias web escalan sin duplicar el descuento diario ni el correo de promociones.
Uso:  python -m app.worker   (con SCHEDULER_ENABLED=false en las instancias web)
"""

import signal
import threading

from app.core.logger import get_logger
from app.core.scheduler import start_scheduler


def main() -> None:
    scheduler = start_scheduler()
    log = get_logger()
    log.info("Worker iniciado. Tareas: %s", ", ".join(sorted(j.id for j in scheduler.get_jobs())))
    detener = threading.Event()
    for senal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(senal, lambda *_: detener.set())
    detener.wait()
    scheduler.shutdown(wait=False)
    log.info("Worker detenido.")


if __name__ == "__main__":
    main()
