"""Gửi email: console (in ra log, dùng cho dev/test) hoặc Resend (httpx)."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from apps.api.pii import mask_pii
from apps.api.settings import Settings

log = logging.getLogger("email")


@dataclass
class Email:
    to: str
    subject: str
    text: str


class EmailSender(Protocol):
    async def send(self, to: str, subject: str, text: str) -> None: ...


@dataclass
class ConsoleEmailSender:
    """Không gửi thật: in nội dung ra stdout. `outbox` giữ email đã gửi (để test đọc link)."""
    outbox: list[Email] = field(default_factory=list)

    async def send(self, to: str, subject: str, text: str) -> None:
        self.outbox.append(Email(to, subject, text))
        # Nội dung email chứa link một lần: chỉ in ở console sender (dev), không bao giờ ở production.
        print(f"[email] to={mask_pii(to)} subject={subject}\n{text}\n", flush=True)


class ResendEmailSender:
    def __init__(self, api_key: str, sender: str):
        self.api_key, self.sender = api_key, sender

    async def send(self, to: str, subject: str, text: str) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post("https://api.resend.com/emails",
                                  headers={"Authorization": f"Bearer {self.api_key}"},
                                  json={"from": self.sender, "to": [to], "subject": subject, "text": text})
            if r.status_code >= 400:
                log.error("resend lỗi %s: %s", r.status_code, r.text[:200])
                r.raise_for_status()


def make_email_sender(settings: Settings) -> EmailSender:
    if settings.EMAIL_PROVIDER == "resend" and settings.RESEND_API_KEY:
        return ResendEmailSender(settings.RESEND_API_KEY, settings.EMAIL_FROM)
    return ConsoleEmailSender()
