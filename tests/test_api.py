"""API smoke tests: every endpoint answers with the documented shape."""

import time

from app.services.evaluation import parse_judge_score, similarity

ROUTE_FIELDS = {
    "answer", "model_used", "provider", "tier", "confidence", "reasoning", "top_features", "latency_ms",
    "tokens_in", "tokens_out", "est_cost", "escalated", "fallback_used", "simulated",
}


def wait_for(fn, timeout=30.0):
    end = time.time() + timeout
    while time.time() < end:
        value = fn()
        if value:
            return value
        time.sleep(0.2)
    raise AssertionError("condition not met in time")


def test_health(client):
    h = client.get("/health").json()
    assert h["status"] == "ok"
    assert h["app"] == "SwitchOne"
    assert h["classifier"]["samples"] >= 140


def test_route_returns_documented_fields(client):
    r = client.post("/route", json={"prompt": "What is 12 times 8?"})
    assert r.status_code == 200
    body = r.json()
    assert set(body) >= ROUTE_FIELDS
    assert body["simulated"] is True  # no keys, no Ollama in tests
    assert "96" in body["answer"]
    assert body["id"] is not None
    assert "[Simulated answer" in body["answer"]


def test_route_validation(client):
    assert client.post("/route", json={"prompt": ""}).status_code == 422
    assert client.post("/route", json={"prompt": "   "}).status_code == 422
    assert client.post("/route", json={"prompt": "x" * 20001}).status_code == 422
    assert client.post("/route", json={"prompt": "hi", "extra": 1}).status_code == 422
    assert client.post("/route", json={}).status_code == 422


def test_logs_list_filters_detail_and_export(client):
    for p in ["What is the capital of Japan?", "Explain how a hash table works.",
              "Compare microservices and monoliths for a small team, evaluate cost, velocity and "
              "failure modes, and recommend one."]:
        assert client.post("/route", json={"prompt": p}).status_code == 200
    page = client.get("/logs", params={"page": 1, "page_size": 2}).json()
    assert page["total"] == 3 and page["pages"] == 2 and len(page["items"]) == 2
    assert set(page["models"]) <= {"sim-small", "sim-mid", "sim-large"}
    simple = client.get("/logs", params={"tier": "simple"}).json()
    assert all(i["tier"] == "simple" for i in simple["items"])
    assert client.get("/logs", params={"simulated": "false"}).json()["total"] == 0
    assert client.get("/logs", params={"escalated": "true", "range": "24h"}).status_code == 200
    assert client.get("/logs", params={"tier": "huge"}).status_code == 422

    first = page["items"][0]["id"]
    detail = client.get(f"/logs/{first}").json()
    assert detail["features"] and "char_length" in detail["features"]
    assert detail["attempts"]
    assert client.get("/logs/999999").status_code == 404

    csv = client.get("/logs/export", params={"range": "24h"})
    assert csv.status_code == 200
    assert csv.headers["content-type"].startswith("text/csv")
    lines = csv.text.strip().splitlines()
    assert lines[0].startswith("id,ts_iso")
    assert len(lines) == 4


def test_providers_and_tests(client):
    p = client.get("/providers").json()
    names = [x["name"] for x in p["providers"]]
    assert {"ollama", "gemini", "premium", "simulated"} <= set(names)
    assert p["only_simulated"] is True
    assert any("Ollama not detected" in n["text"] for n in p["notices"])
    assert [r["tier"] for r in p["routing"]] == ["simple", "medium", "complex"]
    assert client.post("/providers/test/simulated").json()["ok"] is True
    assert client.post("/providers/test/gemini").json()["ok"] is False
    assert client.post("/providers/test/premium").json()["ok"] is False
    assert client.post("/providers/test/ollama").json()["ok"] is False
    assert client.post("/providers/test/nope").status_code == 404


def test_simulate_traffic(client):
    r = client.post("/simulate-traffic", json={"count": 6}).json()
    assert r["count"] == 6
    assert r["simulated"] == 6
    assert sum(r["by_tier"].values()) == 6
    assert client.get("/stats").json()["request_count"] == 6
    assert client.post("/simulate-traffic", json={"count": 0}).status_code == 422


def test_eval_run_and_latest(client):
    assert client.get("/eval/latest").json()["latest"] is None
    r = client.post("/eval/run")
    assert r.status_code == 202
    done = wait_for(lambda: client.get("/eval/latest").json()["latest_finished"])
    assert done["status"] == "done"
    assert done["simulated_demo"] is True
    assert done["method"] == "similarity"
    assert "saved at" in done["summary"] and "quality retained" in done["summary"]
    assert done["n"] >= 45
    assert 0 <= done["quality_retained"] <= 100


def test_eval_helpers():
    assert similarity("the cat sat on the mat", "the cat sat on the mat") == 1.0
    assert similarity("alpha beta", "gamma delta") == 0.0
    assert 0 < similarity("paris is the capital of france", "the capital of france is paris, a large city") < 1
    assert parse_judge_score("8") == 0.8
    assert parse_judge_score("Score: 10/10") == 1.0
    assert parse_judge_score("no idea") is None


def test_static_dashboard(client):
    html = client.get("/")
    assert html.status_code == 200
    assert "<title>SwitchOne</title>" in html.text
    for path in ["/static/css/app.css", "/static/js/app.js", "/static/js/views/overview.js",
                 "/static/js/views/playground.js", "/static/js/views/logs.js", "/static/js/views/settings.js",
                 "/static/js/chart.js", "/static/js/util.js", "/static/favicon.svg"]:
        assert client.get(path).status_code == 200, path
    assert html.headers["x-content-type-options"] == "nosniff"
    assert "script-src 'self'" in html.headers["content-security-policy"]
    docs = client.get("/docs")
    assert docs.status_code == 200 and "content-security-policy" not in docs.headers


def test_cors_is_off_by_default(client):
    r = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}


def test_first_start_seeds_and_runs_eval(monkeypatch):
    from fastapi.testclient import TestClient

    from app import db
    from app.main import app

    monkeypatch.setenv("SWITCHONE_SEED_ON_START", "1")
    with TestClient(app) as c:
        wait_for(lambda: (h := c.get("/health").json())["requests_logged"] >= 90 and not h["seeding"], timeout=60)
        rows, total = db.list_requests({}, limit=500, offset=0)
        assert total == 90
        assert all(r["source"] == "seed" for r in rows)
        assert all(r["simulated"] for r in rows if r["provider"] == "simulated")
        oldest = min(r["ts"] for r in rows)
        assert time.time() - oldest > 86400  # spread over past days
        # Zero-config seed: the simulated stand-ins are each tier's configured route, not fallbacks.
        assert not any(r["fallback_used"] for r in rows)
        assert all(r["route_note"] for r in rows)
        assert c.get("/stats", params={"range": "30d"}).json()["fallbacks"] == 0
        done = wait_for(lambda: c.get("/eval/latest").json()["latest_finished"], timeout=60)
        assert done["simulated_demo"] is True
