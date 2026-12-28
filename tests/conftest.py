import pytest

import app as server


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    server.files.clear()
    return server.app.test_client()
