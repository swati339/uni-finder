"""Sends email via SMTP (e.g. Gmail with an App Password). Free, no OAuth app needed.

For Gmail: enable 2FA on the account, then create an "App Password" at
https://myaccount.google.com/apppasswords and use it as smtp_password.
"""

from __future__ import annotations

import asyncio
import smtplib
from email.mime.text import MIMEText

from uni_finder.config.settings import settings
from uni_finder.domain.models import EmailDraft


class SMTPEmailSender:
    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        username: str | None = None,
        password: str | None = None,
        sender_name: str | None = None,
    ) -> None:
        self._host = host or settings.smtp_host
        self._port = port or settings.smtp_port
        self._username = username or settings.smtp_username
        self._password = password or settings.smtp_password
        self._sender_name = sender_name or settings.smtp_sender_name or self._username

    def _send_sync(self, draft: EmailDraft) -> None:
        message = MIMEText(draft.body, "plain")
        message["Subject"] = draft.subject
        message["From"] = f"{self._sender_name} <{self._username}>"
        message["To"] = draft.professor.email or ""

        if not message["To"]:
            raise ValueError(
                f"Professor {draft.professor.name} has no known email address; "
                "resolve it before sending."
            )

        with smtplib.SMTP(self._host, self._port) as server:
            server.starttls()
            server.login(self._username, self._password)
            server.send_message(message)

    async def send(self, draft: EmailDraft) -> None:
        await asyncio.to_thread(self._send_sync, draft)
