"""Shared pytest fixtures for SwitchOne.

Every test gets its own temporary SQLite database, seeding is off, model
rejections are cleared, and the Ollama probe is stubbed to "not detected" so
results do not depend on whether Ollama happens to run on the test machine.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ["SWITCHONE_SEED_ON_START"] = "0"
os.environ["SWITCHONE_LOG_LEVEL"] = "WARNING"
os.environ["SWITCHONE_OLLAMA_URL"] = "http://127.0.0.1:9"
os.environ.pop("SWITCHONE_ADMIN_TOKEN", None)
os.environ.pop("SWITCHONE_GEMINI_API_KEY", None)
os.environ.pop("SWITCHONE_PREMIUM_API_KEY", None)
os.environ.pop("SWITCHONE_GEMINI_MODEL", None)
os.environ.pop("SWITCHONE_PREMIUM_MODEL", None)

from app import db
from app.providers import base, ollama


def set_ollama_probe(monkeypatch, probe: ollama.Probe) -> None:
    async def fixed(self, key):
        ollama._probe_cache[key] = (time.monotonic(), probe)
        return probe

    monkeypatch.setattr(ollama.OllamaProvider, "_probe_now", fixed)
    ollama.clear_probe_cache()


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("SWITCHONE_DB_PATH", str(tmp_path / "switchone-test.db"))
    db.init_db()
    set_ollama_probe(monkeypatch, ollama.Probe(False, False, "Ollama not detected at http://127.0.0.1:9."))
    base.clear_model_rejections()
    yield tmp_path
    base.clear_model_rejections()


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


class FakeHTTP:
    """Records outgoing provider requests and answers them with `handler(request) -> httpx.Response`."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.handler = lambda request: httpx.Response(500, json={"error": {"message": "no handler"}})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.handler(request)

    def paths(self) -> list[str]:
        return [r.url.path for r in self.requests]


@pytest.fixture()
def fake_http(monkeypatch):
    """Route every provider HTTP call (httpx.AsyncClient via base.http_client) to a fake."""
    fake = FakeHTTP()
    monkeypatch.setattr(base, "HTTP_TRANSPORT", httpx.MockTransport(fake))
    return fake
