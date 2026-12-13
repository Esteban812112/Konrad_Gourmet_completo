import hashlib
import smtplib
from abc import ABC, abstractmethod
from email.message import EmailMessage
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logger import get_logger
from app.models.system_log import EmailLog


class Notificador(ABC):
    """Interfaz común: el código emisor no conoce el canal (patrón Factory)."""

    @abstractmethod
    def enviar(self, destino: str, mensaje: str, asunto: str = "", adjunto: str | None = None) -> bool:
        ...


class NotificadorConsola(Notificador):
    def enviar(self, destino: str, mensaje: str, asunto: str = "", adjunto: str | None = None) -> bool:
        get_logger().info("NOTIFICACIÓN a %s | %s | %s", destino, asunto, mensaje)
        return True


class NotificadorCorreo(Notificador):
    """Envía por SMTP (MailHog en demo) o solo registra, según EMAIL_BACKEND.

    Cada intento deja un RegistroCorreo con hash SHA-256 y marca UTC (RNF-SEG-05, simulado).
    Un fallo de entrega NO lanza excepción: se registra y se devuelve False.
    """

    def __init__(self, db: Session):
        self.db = db

    def enviar(self, destino: str, mensaje: str, asunto: str = "", adjunto: str | None = None) -> bool:
        entregado, error = True, None
        if settings.email_backend == "smtp":
            try:
                msg = EmailMessage()
                msg["From"], msg["To"], msg["Subject"] = settings.smtp_from, destino, asunto or "Konrad Gourmet"
                msg.set_content(mensaje)
                if adjunto and Path(adjunto).is_file():
                    msg.add_attachment(
                        Path(adjunto).read_bytes(), maintype="application", subtype="pdf", filename=Path(adjunto).name
                    )
                with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
                    if settings.smtp_starttls:
                        smtp.starttls()
                    if settings.smtp_user:
                        smtp.login(settings.smtp_user, settings.smtp_password)
                    smtp.send_message(msg)
            except Exception as exc:
                entregado, error = False, str(exc)[:500]
                get_logger().warning("Fallo enviando correo a %s: %s", destino, exc)
        else:
            get_logger().info("CORREO (modo log) a %s | %s | %s", destino, asunto, mensaje)

        digest = hashlib.sha256(f"{destino}|{asunto}|{mensaje}".encode("utf-8")).hexdigest()
        self.db.add(
            EmailLog(to_address=destino, subject=(asunto or "Konrad Gourmet")[:200], body_hash=digest,
                     delivered=entregado, error=error)
        )
        self.db.commit()
        return entregado


class NotificadorFactory:
    @staticmethod
    def crear(tipo: str, db: Session | None = None) -> Notificador:
        if tipo == "correo":
            if db is None:
                raise ValueError("El notificador de correo requiere una sesión de BD.")
            return NotificadorCorreo(db)
        if tipo == "consola":
            return NotificadorConsola()
        raise ValueError(f"Tipo de notificador desconocido: {tipo}")
