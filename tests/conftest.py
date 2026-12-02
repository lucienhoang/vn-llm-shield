import base64
import os

import pytest


@pytest.fixture(autouse=True)
def _isolated_crypto_log(tmp_path, monkeypatch):
    """Every test gets a fresh key and a temp log file, never the real logs/ dir."""
    monkeypatch.setenv("LOG_ENCRYPTION_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
    monkeypatch.setenv("LOG_PATH", str(tmp_path / "chat.log.enc"))
