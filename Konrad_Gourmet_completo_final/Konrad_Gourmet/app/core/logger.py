import logging
import sys

_LOGGER_NAME = "konrad_gourmet"


class AppLogger:
    """Singleton del registro centralizado de logs (RNF-MAN-02)."""

    _instance: logging.Logger | None = None

    @classmethod
    def get(cls) -> logging.Logger:
        if cls._instance is None:
            logger = logging.getLogger(_LOGGER_NAME)
            if not logger.handlers:
                handler = logging.StreamHandler(sys.stdout)
                handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
                logger.addHandler(handler)
            logger.setLevel(logging.INFO)
            cls._instance = logger
        return cls._instance


def get_logger() -> logging.Logger:
    return AppLogger.get()
