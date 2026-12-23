import time

import pytest

from app import db
from app.services.stats import compute_stats, p95


def _insert(ts, tier, model, provider, cost, baseline, latency, escalated=False, fallback=False, simulated=False):
    return db.insert_request({
        "ts": ts, "source": "api", "prompt": f"prompt {tier}", "answer": "answer", "tier": tier,
        "served_tier": tier, "classifier_tier": tier, "score": 0.5, "confidence": 0.9,
        "provider": provider, "model": model, "simulated": simulated, "latency_ms": latency,
        "tokens_in": 100, "tokens_out": 200, "tokens_estimated": False, "est_cost": cost,
        "baseline_cost": baseline, "escalated": escalated, "fallback_used": fallback, "attempts": [],
    })


def test_p95_nearest_rank():
    assert p95([]) == 0.0
    assert p95([5.0]) == 5.0
    assert p95(list(range(1, 101))) == 95
    assert p95([10, 20, 30, 40]) == 40


def test_stats_aggregates(client):
    now = time.time()
    _insert(now - 60, "simple", "llama3.2:1b", "ollama", 0.0, 0.003, 100)
    _insert(now - 120, "simple", "llama3.2:1b", "ollama", 0.0, 0.003, 200)
    _insert(now - 180, "medium", "gemini-3.8-flash", "gemini", 0.001, 0.004, 300, fallback=True)
    _insert(now - 240, "complex", "sim-large", "simulated", 0.004, 0.004, 900, escalated=True, simulated=True)
    _insert(now - 3 * 86400, "complex", "sim-large", "simulated", 0.004, 0.004, 1000, simulated=True)

    s = client.get("/stats", params={"range": "24h"}).json()
    assert s["request_count"] == 4
    assert s["escalations"] == 1
    assert s["fallbacks"] == 1
    assert s["simulated_count"] == 1
    assert s["total_spend"] == pytest.approx(0.005)
    assert s["baseline_spend"] == pytest.approx(0.014)
    assert s["savings"] == pytest.approx(0.009)
    assert s["savings_pct"] == pytest.approx((1 - 0.005 / 0.014) * 100, abs=0.01)
    assert s["avg_latency_ms"] == pytest.approx(375.0)
    assert s["p95_latency_ms"] == 900
    tiers = {t["tier"]: t for t in s["tier_distribution"]}
    assert tiers["simple"]["count"] == 2 and tiers["simple"]["pct"] == 50.0
    assert tiers["complex"]["escalated"] == 1
    models = {m["model"]: m for m in s["spend_by_model"]}
    assert models["llama3.2:1b"]["requests"] == 2
    assert models["gemini-3.8-flash"]["spend"] == pytest.approx(0.001)
    assert len(s["series"]) == 24
    assert sum(b["requests"] for b in s["series"]) == 4
    assert len(s["recent"]) == 4
    assert "hypothetical premium" in s["pricing"]["baseline_explained"]

    s7 = client.get("/stats", params={"range": "7d"}).json()
    assert s7["request_count"] == 5
    assert len(s7["series"]) == 14
    s30 = client.get("/stats", params={"range": "30d"}).json()
    assert len(s30["series"]) == 30


def test_stats_empty_database(client):
    s = client.get("/stats").json()
    assert s["range"] == "24h"
    assert s["request_count"] == 0
    assert s["savings_pct"] == 0.0
    assert s["p95_latency_ms"] == 0.0


def test_stats_rejects_unknown_range(client):
    assert client.get("/stats", params={"range": "1y"}).status_code == 422


def test_compute_stats_bucket_placement():
    now = time.time()
    _insert(now - 10, "simple", "m", "ollama", 0.0, 0.001, 50)
    s = compute_stats("24h", now=now)
    assert s["series"][-1]["requests"] + s["series"][-2]["requests"] == 1
