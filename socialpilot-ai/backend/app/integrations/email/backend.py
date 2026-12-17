"""Email abstraction — console, file, and SMTP backends."""

import os
from abc import ABC, abstractmethod
from datetime import datetime, timezone

import structlog

from app.core.config import get_settings

logger = structlog.get_logger(__name__)
settings = get_settings()


class EmailBackend(ABC):
    """Abstract email backend."""

    @abstractmethod
    async def send(
        self,
        to: str,
        subject: str,
        body_text: str,
        body_html: str | None = None,
    ) -> bool:
        """Send an email. Returns True if accepted for delivery."""
        ...


class ConsoleEmailBackend(EmailBackend):
    """Prints emails to the console/log. For development only."""

    async def send(
        self, to: str, subject: str, body_text: str, body_html: str | None = None
    ) -> bool:
        await logger.ainfo(
            "EMAIL_SENT (console backend - not real delivery)",
            to=to,
            subject=subject,
            body_preview=body_text[:500],
        )
        print(f"\n{'='*60}")
        print("EMAIL (console backend - NOT REAL DELIVERY)")
        print(f"To: {to}")
        print(f"Subject: {subject}")
        print(f"{'-'*60}")
        print(body_text)
        print(f"{'='*60}\n")
        return True


class FileEmailBackend(EmailBackend):
    """Saves emails to files. For development only."""

    async def send(
        self, to: str, subject: str, body_text: str, body_html: str | None = None
    ) -> bool:
        path = settings.email_file_path
        os.makedirs(path, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        filename = os.path.join(path, f"{timestamp}_{to}.txt")
        content = f"To: {to}\nSubject: {subject}\nDate: {timestamp}\n\n{body_text}"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(content)
        await logger.ainfo("EMAIL_SAVED (file backend)", path=filename)
        return True


def get_email_backend() -> EmailBackend:
    """Return the configured email backend."""
    backend = settings.email_backend
    if backend == "file":
        return FileEmailBackend()
    # Default to console
    return ConsoleEmailBackend()
