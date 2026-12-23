"""Model names: the Test model endpoint and graceful degradation on a bad model name.

Real provider classes are exercised; their HTTP calls go to a fake transport
(see conftest.fake_http), so no network is used.
"""

import httpx

from app.providers import ollama
from tests.conftest import set_ollama_probe
from tests.fakes import MEDIUM_PROMPT, SIMPLE_PROMPT

GEMINI_KEY = "AIzaSy-TEST-KEY-000000000000"
GEMINI_404 = "models/gemini-nope is not found for API version v1beta, or is not supported for generateContent."


def gemini_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.raw_path.decode()  # still percent-encoded, as the API server sees it
    if "gemini-nope" in path:
        return httpx.Response(404, json={"error": {"code": 404, "message": GEMINI_404, "status": "NOT_FOUND"}})
    if "%20" in path or "%2F" in path:
        return httpx.Response(400, json={"error": {
            "code": 400, "status": "INVALID_ARGUMENT",
            "message": "* GenerateContentRequest.model: unexpected model name format\n"}})
    if path.endswith(":generateContent"):
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": "ok, a real Gemini-shaped answer."}]}}],
            "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 9},
        })
    return httpx.Response(404, json={"error": {"message": "unexpected path"}})


# ----------------------------------------------------------------- Test model

def test_test_model_shows_the_providers_actual_error(client, fake_http):
    fake_http.handler = gemini_handler
    client.put("/settings", json={"gemini_api_key": GEMINI_KEY})
    r = client.post("/providers/test-model/gemini", json={"model": "gemini-nope"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False
    assert body["status"] == 404
    assert body["provider_message"] == GEMINI_404
    assert GEMINI_404 in body["message"]
    assert body["model_error"] is True
    assert body["model"] == "gemini-nope"
    # exactly one tiny request was sent
    assert len(fake_http.requests) == 1
    assert b'"maxOutputTokens":16' in fake_http.requests[0].content.replace(b" ", b"")
    # testing never changes saved settings
    assert client.get("/settings").json()["gemini_model"] == "gemini-3.8-flash"


def test_test_model_success_and_unsaved_key(client, fake_http):
    fake_http.handler = gemini_handler
    r = client.post("/providers/test-model/gemini", json={"model": "gemini-3.8-flash"})
    assert r.json()["ok"] is False and "No API key" in r.json()["message"]
    assert fake_http.requests == []
    r = client.post("/providers/test-model/gemini", json={"model": "gemini-3.8-flash", "api_key": GEMINI_KEY})
    body = r.json()
    assert body["ok"] is True and body["status"] == 200
    assert "answered" in body["message"]
    assert fake_http.requests[0].headers["x-goog-api-key"] == GEMINI_KEY
    assert client.get("/settings").json()["gemini_api_key_set"] is False  # the typed key was not saved
    assert GEMINI_KEY not in r.text


def test_test_model_premium_openai_and_anthropic(client, fake_http):
    def handler(request):
        if request.url.path.endswith("/chat/completions"):
            return httpx.Response(404, json={"error": {
                "message": "The model `gpt-typo` does not exist or you do not have access to it.",
                "type": "invalid_request_error", "code": "model_not_found"}})
        return httpx.Response(404, json={"type": "error", "error": {
            "type": "not_found_error", "message": "model: claude-typo"}})

    fake_http.handler = handler
    client.put("/settings", json={"premium_api_key": "sk-test-000000000000"})
    oa = client.post("/providers/test-model/premium", json={"model": "gpt-typo"}).json()
    assert oa["ok"] is False and oa["status"] == 404 and oa["model_error"] is True
    assert "gpt-typo` does not exist" in oa["provider_message"]
    an = client.post("/providers/test-model/premium",
                     json={"model": "claude-typo", "premium_provider": "anthropic"}).json()
    assert an["ok"] is False and an["provider_message"] == "model: claude-typo"
    assert str(fake_http.requests[-1].url).startswith("https://api.anthropic.com/v1/messages")


def test_test_model_ollama_reports_ollama_error(client, fake_http):
    fake_http.handler = lambda req: httpx.Response(
        404, json={"error": 'model "llama9:7b" not found, try pulling it first'})
    body = client.post("/providers/test-model/ollama", json={"model": "llama9:7b", "url": "http://127.0.0.1:11434"}).json()
    assert body["ok"] is False
    assert body["provider_message"] == 'model "llama9:7b" not found, try pulling it first'
    assert body["model_error"] is True
    assert fake_http.requests[0].url.host == "127.0.0.1"


def test_test_model_validation(client):
    assert client.post("/providers/test-model/simulated", json={}).status_code == 404
    assert client.post("/providers/test-model/gemini", json={"url": "ftp://x"}).status_code == 422
    assert client.post("/providers/test-model/gemini", json={"nope": 1}).status_code == 422


# ------------------------------------------------------ degrade on a bad model

def test_bad_gemini_model_degrades_and_logs_reason(client, fake_http):
    fake_http.handler = gemini_handler
    client.put("/settings", json={"gemini_api_key": GEMINI_KEY, "gemini_model": "gemini-nope"})

    r = client.post("/route", json={"prompt": MEDIUM_PROMPT})
    assert r.status_code == 200
    body = r.json()
    assert body["error"] is None and body["answer"]
    assert body["provider"] == "simulated" and body["model_used"] == "sim-mid"
    assert body["escalated"] is False
    assert body["fallback_used"] is True
    assert GEMINI_404 in body["fallback_reason"]
    assert body["attempts"][0]["provider"] == "gemini" and body["attempts"][0]["degraded"] is True

    detail = client.get(f"/logs/{body['id']}").json()
    assert detail["fallback_used"] is True and GEMINI_404 in detail["fallback_reason"]

    providers = client.get("/providers").json()
    gem = next(p for p in providers["providers"] if p["name"] == "gemini")
    assert gem["configured"] is True and gem["available"] is False
    assert GEMINI_404 in gem["reason"]
    assert any(n["provider"] == "gemini" and n["level"] == "warn" for n in providers["notices"])
    medium = next(t for t in providers["routing"] if t["tier"] == "medium")
    assert medium["fallback"] is True

    # The rejected model is skipped (no second HTTP call) but still counted as a fallback.
    calls = len(fake_http.requests)
    again = client.post("/route", json={"prompt": MEDIUM_PROMPT}).json()
    assert len(fake_http.requests) == calls
    assert again["fallback_used"] is True and again["error"] is None

    # Fixing the model name in Settings clears the rejection; Gemini serves again, no fallback.
    client.put("/settings", json={"gemini_model": "gemini-3.8-flash"})
    fixed = client.post("/route", json={"prompt": MEDIUM_PROMPT}).json()
    assert fixed["provider"] == "gemini" and fixed["fallback_used"] is False
    assert fixed["tokens_in"] == 7 and fixed["tokens_estimated"] is False

    stats = client.get("/stats").json()
    assert stats["fallbacks"] == 2 and stats["request_count"] == 3


def test_malformed_model_name_from_environment_never_crashes(client, fake_http, monkeypatch):
    # Settings validation blocks names like this, but an env var can still supply one.
    monkeypatch.setenv("SWITCHONE_GEMINI_MODEL", "bad name/../x")
    fake_http.handler = gemini_handler
    client.put("/settings", json={"gemini_api_key": GEMINI_KEY})
    r = client.post("/route", json={"prompt": MEDIUM_PROMPT})
    assert r.status_code == 200
    body = r.json()
    assert body["error"] is None and body["answer"]
    assert body["fallback_used"] is True
    assert "unexpected model name format" in body["fallback_reason"]
    sent = fake_http.requests[0].url.raw_path.decode()
    assert "bad%20name%2F..%2Fx" in sent       # the name was quoted, not injected into the path


def test_ollama_running_without_the_model_is_a_fallback(client, monkeypatch):
    set_ollama_probe(monkeypatch, ollama.Probe(
        False, True, "Ollama is running at http://127.0.0.1:9 but model 'llama3.2:1b' is not installed."))
    body = client.post("/route", json={"prompt": SIMPLE_PROMPT}).json()
    assert body["model_used"] == "sim-small"
    assert body["fallback_used"] is True
    assert "not installed" in body["fallback_reason"]
    p = client.get("/providers").json()
    assert next(x for x in p["providers"] if x["name"] == "ollama")["configured"] is True


def test_zero_config_requests_are_not_fallbacks(client):
    for prompt in (SIMPLE_PROMPT, MEDIUM_PROMPT):
        body = client.post("/route", json={"prompt": prompt}).json()
        assert body["simulated"] is True
        assert body["fallback_used"] is False
        assert "configured route" in body["route_note"]
    routing = client.get("/providers").json()["routing"]
    assert all(t["fallback"] is False and t["route_note"] for t in routing)
    assert client.get("/stats").json()["fallbacks"] == 0
    csv = client.get("/logs/export").text.splitlines()
    assert "route_note" in csv[0]
