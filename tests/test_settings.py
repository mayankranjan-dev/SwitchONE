import io
import logging

from app import db
from app.logging_setup import JsonFormatter
from app.settings_store import get_settings, mask

RAW_KEY = "AIzaSy-THIS-IS-A-TEST-KEY-9f8e7d6c"


def test_mask_shows_only_last_four():
    assert mask("") == ""
    assert mask("short") == "••••"
    assert mask(RAW_KEY) == "••••" + RAW_KEY[-4:]
    assert RAW_KEY[:-4] not in mask(RAW_KEY)


def _capture_logs():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("switchone")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return stream, handler, logger


def test_keys_are_masked_in_every_response_and_never_logged(client):
    stream, handler, logger = _capture_logs()
    try:
        r = client.put("/settings", json={"gemini_api_key": RAW_KEY, "premium_api_key": RAW_KEY + "-p"})
        assert r.status_code == 200
        assert RAW_KEY not in r.text
        body = r.json()
        assert set(body["changed"]) == {"gemini_api_key", "premium_api_key"}
        assert body["settings"]["gemini_api_key"] == "••••" + RAW_KEY[-4:]
        assert body["settings"]["gemini_api_key_set"] is True

        g = client.get("/settings")
        assert RAW_KEY not in g.text
        assert g.json()["premium_api_key_set"] is True

        # Provider views and the route response never echo the key either.
        assert RAW_KEY not in client.get("/providers").text
        assert RAW_KEY not in client.get("/health").text
    finally:
        logger.removeHandler(handler)
    assert RAW_KEY not in stream.getvalue()
    assert "settings.updated" in stream.getvalue()

    # Stored locally (plain text, as documented) so providers can use it.
    assert db.get_all_settings()["gemini_api_key"] == RAW_KEY
    assert get_settings().gemini_api_key == RAW_KEY


def test_redaction_filter_scrubs_registered_keys(client):
    client.put("/settings", json={"gemini_api_key": RAW_KEY})
    stream, handler, logger = _capture_logs()
    try:
        logging.getLogger("switchone.test").info("oops %s", RAW_KEY)
    finally:
        logger.removeHandler(handler)
    assert RAW_KEY not in stream.getvalue()
    assert "[redacted]" in stream.getvalue()


def test_sending_masked_value_back_keeps_key_and_empty_clears(client):
    client.put("/settings", json={"gemini_api_key": RAW_KEY})
    masked = client.get("/settings").json()["gemini_api_key"]
    r = client.put("/settings", json={"gemini_api_key": masked})
    assert r.json()["changed"] == []
    assert get_settings().gemini_api_key == RAW_KEY

    r = client.put("/settings", json={"gemini_api_key": ""})
    assert r.json()["settings"]["gemini_api_key_set"] is False
    assert get_settings().gemini_api_key == ""


def test_setting_key_enables_provider(client):
    before = {p["name"]: p for p in client.get("/providers").json()["providers"] if not p["simulated"]}
    assert before["gemini"]["available"] is False
    assert before["premium"]["available"] is False
    client.put("/settings", json={"gemini_api_key": RAW_KEY})
    after = {p["name"]: p for p in client.get("/providers").json()["providers"] if not p["simulated"]}
    assert after["gemini"]["available"] is True
    assert after["premium"]["available"] is False


def test_validation_and_non_secret_fields(client):
    assert client.put("/settings", json={"ollama_url": "ftp://nope"}).status_code == 422
    assert client.put("/settings", json={"low_confidence_threshold": 2}).status_code == 422
    assert client.put("/settings", json={"gemini_model": "../evil?x=1"}).status_code == 422
    assert client.put("/settings", json={"unknown": 1}).status_code == 422
    r = client.put("/settings", json={"request_timeout_s": 12, "premium_provider": "anthropic", "premium_price_in": 5})
    s = r.json()["settings"]
    assert s["request_timeout_s"] == 12.0
    assert s["premium_provider"] == "anthropic"
    assert s["premium_effective_base_url"] == "https://api.anthropic.com/v1"
    assert s["premium_price_in"] == 5.0


def test_admin_token_guards_updates(client, monkeypatch):
    monkeypatch.setenv("SWITCHONE_ADMIN_TOKEN", "letmein-123")
    assert client.get("/settings").json()["admin_token_required"] is True
    assert client.put("/settings", json={"min_answer_chars": 3}).status_code == 401
    assert client.put("/settings", json={"min_answer_chars": 3}, headers={"X-Admin-Token": "wrong"}).status_code == 401
    ok = client.put("/settings", json={"min_answer_chars": 3}, headers={"X-Admin-Token": "letmein-123"})
    assert ok.status_code == 200
    assert ok.json()["settings"]["min_answer_chars"] == 3
