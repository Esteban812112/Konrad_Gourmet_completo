"""Prueba el envío de correo con la configuración REAL del proyecto (.env).

Uso (desde la carpeta del proyecto, la misma donde está el .env):
    python scripts/probar_correo.py tucorreo@gmail.com
Guárdalo como scripts/probar_correo.py.
"""
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.config import settings  # noqa: E402

destino = sys.argv[1] if len(sys.argv) > 1 else (settings.smtp_user or "")

print("Carpeta desde la que corres :", Path.cwd())
print(".env existe en esta carpeta :", Path(".env").is_file())
print("EMAIL_BACKEND               :", settings.email_backend)
print("SMTP_HOST / PORT            :", settings.smtp_host, "/", settings.smtp_port)
print("SMTP_STARTTLS               :", settings.smtp_starttls)
print("SMTP_USER                   :", settings.smtp_user or "(vacío)")
print("SMTP_PASSWORD               :", f"{len(settings.smtp_password)} caracteres" if settings.smtp_password else "(vacía)")
print("SMTP_FROM                   :", settings.smtp_from)
print("Destino de la prueba        :", destino or "(falta: pásalo como argumento)")
print("-" * 60)

if settings.email_backend != "smtp":
    print("PROBLEMA: EMAIL_BACKEND no es 'smtp', así que la aplicación solo escribe el correo en el log.")
    print("Causa habitual: no hay .env en esta carpeta, o corres el comando desde otra carpeta.")
    sys.exit(1)
if not destino:
    print("Indica el correo de destino:  python scripts/probar_correo.py tucorreo@gmail.com")
    sys.exit(1)

mensaje = EmailMessage()
mensaje["From"], mensaje["To"], mensaje["Subject"] = settings.smtp_from, destino, "Prueba de correo - Konrad Gourmet"
mensaje.set_content("Si lees esto, el envío de correo del proyecto funciona.")

try:
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        if settings.smtp_starttls:
            smtp.starttls()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(mensaje)
    print("OK: correo enviado a", destino, "(revisa la bandeja y el spam).")
except smtplib.SMTPAuthenticationError as exc:
    print("PROBLEMA de autenticación:", exc)
    print("Revisa SMTP_USER y que SMTP_PASSWORD sea la contraseña de APLICACIÓN (16 letras, sin espacios).")
    sys.exit(1)
except smtplib.SMTPNotSupportedError as exc:
    print("PROBLEMA: el servidor no admite esa opción:", exc)
    print("Si usas MailHog, pon SMTP_STARTTLS=false y deja SMTP_USER y SMTP_PASSWORD vacíos.")
    sys.exit(1)
except Exception as exc:
    print("PROBLEMA de conexión:", type(exc).__name__, exc)
    print("Revisa SMTP_HOST y SMTP_PORT, tu internet o un firewall/antivirus que bloquee el puerto 587.")
    sys.exit(1)
