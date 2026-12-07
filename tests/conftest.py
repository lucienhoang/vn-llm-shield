import base64
import os

import pytest


@pytest.fixture(autouse=True)
def _log_env(tmp_path, monkeypatch):
    key = base64.urlsafe_b64encode(os.urandom(32)).decode()
    monkeypatch.setenv("LOG_ENCRYPTION_KEY", key)
    monkeypatch.setenv("LOG_PATH", str(tmp_path / "chat.log.enc"))
