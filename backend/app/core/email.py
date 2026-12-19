from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from collections.abc import Sequence
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from email_validator import EmailNotValidError, validate_email

from app.core.config import Settings, get_settings

logger = logging.getLogger("app.email")

_AYIRICI_VE_BOSLUK = frozenset(",;\r\n\t ")


def tekil_alici(adres: object) -> str | None:
    if not isinstance(adres, str) or not adres or any(karakter in _AYIRICI_VE_BOSLUK for karakter in adres):
        return None
    try:
        return validate_email(adres, check_deliverability=False).normalized
    except EmailNotValidError:
        return None


@dataclass(frozen=True)
class EkDosya:
    ad: str
    icerik: bytes
    mime: str = "application/octet-stream"


class EmailSender(Protocol):
    async def send(self, to: str, subject: str, body_text: str, ekler: Sequence[EkDosya] = ()) -> None: ...


class DisabledEmailSender:
    async def send(self, to: str, subject: str, body_text: str, ekler: Sequence[EkDosya] = ()) -> None:
        logger.warning("email backend disabled; message %r not sent", subject)


class ConsoleEmailSender:
    def __init__(self, settings: Settings | None = None) -> None:
        if (settings or get_settings()).app_env != "development":
            raise RuntimeError("ConsoleEmailSender is only allowed when APP_ENV=development")
        if logger.level == logging.NOTSET or logger.level > logging.INFO:
            logger.setLevel(logging.INFO)
        if not logger.handlers:
            logger.addHandler(logging.StreamHandler())

    async def send(self, to: str, subject: str, body_text: str, ekler: Sequence[EkDosya] = ()) -> None:
        ek_ozeti = [(e.ad, len(e.icerik)) for e in ekler]
        logger.info("EMAIL to=%s subject=%s ekler=%s\n%s", to, subject, ek_ozeti, body_text)


class SmtpEmailSender:
    def __init__(self, settings: Settings | None = None) -> None:
        s = settings or get_settings()
        if not (s.smtp_host and s.smtp_from):
            raise RuntimeError("SMTP_HOST and SMTP_FROM are required")
        self._host = s.smtp_host
        self._port = s.smtp_port
        self._user = s.smtp_user
        self._password = s.smtp_password
        self._from = s.smtp_from

    def _send_sync(
        self, to: str, subject: str, body_text: str, ekler: Sequence[EkDosya], message_id: str | None = None
    ) -> None:
        msg = EmailMessage()
        msg["From"] = self._from
        msg["To"] = to
        msg["Subject"] = subject
        if message_id is not None:
            msg["Message-ID"] = message_id
        msg.set_content(body_text)
        for ek in ekler:
            ana, alt = ek.mime.split("/", 1)
            msg.add_attachment(ek.icerik, maintype=ana, subtype=alt, filename=ek.ad)
        with smtplib.SMTP(self._host, self._port, timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if self._user:
                smtp.login(self._user, self._password)
            smtp.send_message(msg)

    async def send(
        self,
        to: str,
        subject: str,
        body_text: str,
        ekler: Sequence[EkDosya] = (),
        message_id: str | None = None,
    ) -> None:
        if tekil_alici(to) is None:
            raise ValueError("Geçersiz alıcı adresi")
        await asyncio.to_thread(self._send_sync, to, subject, body_text, tuple(ekler), message_id)


def build_sender(settings: Settings | None = None) -> EmailSender:
    s = settings or get_settings()
    if s.email_backend == "console":
        return ConsoleEmailSender(s)
    if s.email_backend == "smtp":
        return SmtpEmailSender(s)
    return DisabledEmailSender()


_sender: EmailSender | None = None


def get_email_sender() -> EmailSender:
    global _sender
    if _sender is None:
        _sender = build_sender()
    return _sender


def reset_email_sender() -> None:
    global _sender
    _sender = None


async def safe_send(to: str, subject: str, body_text: str) -> None:
    try:
        await get_email_sender().send(to, subject, body_text)
    except Exception:
        logger.error("email delivery failed (subject=%r)", subject)
