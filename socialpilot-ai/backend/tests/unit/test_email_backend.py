import io
import sys

import pytest

from app.integrations.email.backend import ConsoleEmailBackend


@pytest.mark.asyncio
async def test_console_email_backend_supports_windows_console_encoding(monkeypatch):
    output = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", output)

    sent = await ConsoleEmailBackend().send(
        to="user@example.com",
        subject="Verify your email",
        body_text="Verification link",
    )

    assert sent is True
