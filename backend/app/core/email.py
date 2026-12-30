"""Sends plain text emails over SMTP, which every email provider supports."""

import smtplib
import ssl
from collections.abc import Callable
from email.message import EmailMessage

from app.core.config import Settings, get_settings

# to, subject, text
Mailer = Callable[[str, str, str], None]
TIMEOUT_SECONDS = 15


def get_mailer() -> Mailer | None:
    """None means that this server has no email account. Tests replace this with a fake."""
    settings = get_settings()
    if settings.smtp_host is None:
        return None
    return lambda to, subject, text: send_email(settings, to, subject, text)


def send_email(settings: Settings, to: str, subject: str, text: str) -> None:
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)

    address = (settings.smtp_host, settings.smtp_port)
    if settings.smtp_security == "ssl":
        server = smtplib.SMTP_SSL(
            *address, timeout=TIMEOUT_SECONDS, context=ssl.create_default_context()
        )
    else:
        server = smtplib.SMTP(*address, timeout=TIMEOUT_SECONDS)
    with server:
        if settings.smtp_security == "starttls":
            server.starttls(context=ssl.create_default_context())
        if settings.smtp_username and settings.smtp_password:
            server.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        server.send_message(message)
