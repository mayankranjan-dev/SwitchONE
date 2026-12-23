"""Aggregate stats for the dashboard (GET /stats)."""

from __future__ import annotations

import math
import time
from collections import defaultdict
from typing import Any

from app import db
from app.prices import PRICE_NOTES, PRICES_AS_OF
from app.services.costs import savings_pct
from app.settings_store import get_settings

TIERS = ["simple", "medium", "complex"]

# range -> (window seconds, bucket seconds)
RANGES: dict[str, tuple[int, int]] = {
    "24h": (24 * 3600, 3600),
    "7d": (7 * 86400, 12 * 3600),
    "30d": (30 * 86400, 86400),
}


def p95(values: list[float]) -> float:
    """95th percentile, nearest-rank method."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(0.95 * len(ordered)))
    return float(ordered[rank - 1])


def compute_stats(range_key: str = "24h", now: float | None = None) -> dict[str, Any]:
    window, bucket = RANGES[range_key]
    now = now if now is not None else time.time()
    # Align the window end to the next bucket boundary so buckets are stable between refreshes.
    end = (math.floor(now / bucket) + 1) * bucket
    start = end - window
    rows = db.requests_since(start)

    latencies = [r["latency_ms"] for r in rows]
    spend = sum(r["est_cost"] for r in rows)
    baseline = sum(r["baseline_cost"] for r in rows)

    by_model: dict[tuple[str, str], dict[str, Any]] = {}
    tiers: dict[str, dict[str, Any]] = {
        t: {"tier": t, "count": 0, "spend": 0.0, "escalated": 0} for t in TIERS
    }
    n_buckets = window // bucket
    series = [
        {"start": start + i * bucket, "requests": 0, "spend": 0.0, "baseline": 0.0, "savings": 0.0, "escalations": 0}
        for i in range(n_buckets)
    ]
    latency_by_model: dict[tuple[str, str], list[float]] = defaultdict(list)

    for r in rows:
        key = (r["provider"], r["model"])
        m = by_model.setdefault(
            key,
            {"model": r["model"], "provider": r["provider"], "simulated": bool(r["simulated"]),
             "requests": 0, "spend": 0.0, "baseline": 0.0, "tokens_in": 0, "tokens_out": 0},
        )
        m["requests"] += 1
        m["spend"] += r["est_cost"]
        m["baseline"] += r["baseline_cost"]
        m["tokens_in"] += r["tokens_in"]
        m["tokens_out"] += r["tokens_out"]
        latency_by_model[key].append(r["latency_ms"])

        t = tiers.get(r["tier"])
        if t is not None:
            t["count"] += 1
            t["spend"] += r["est_cost"]
            t["escalated"] += 1 if r["escalated"] else 0

        idx = int((r["ts"] - start) // bucket)
        if 0 <= idx < n_buckets:
            b = series[idx]
            b["requests"] += 1
            b["spend"] += r["est_cost"]
            b["baseline"] += r["baseline_cost"]
            b["savings"] += r["baseline_cost"] - r["est_cost"]
            b["escalations"] += 1 if r["escalated"] else 0

    total = len(rows)
    for t in tiers.values():
        t["pct"] = round(t["count"] / total * 100, 1) if total else 0.0
        t["spend"] = round(t["spend"], 6)
    models = []
    for key, m in by_model.items():
        m["spend"] = round(m["spend"], 6)
        m["baseline"] = round(m["baseline"], 6)
        m["avg_latency_ms"] = round(sum(latency_by_model[key]) / len(latency_by_model[key]), 1)
        models.append(m)
    models.sort(key=lambda m: (-m["requests"], m["model"]))
    for b in series:
        b["spend"] = round(b["spend"], 6)
        b["baseline"] = round(b["baseline"], 6)
        b["savings"] = round(b["savings"], 6)

    recent = sorted(rows, key=lambda r: (r["ts"], r["id"]), reverse=True)[:12]
    settings = get_settings()
    return {
        "range": range_key,
        "since": start,
        "until": end,
        "bucket_seconds": bucket,
        "generated_at": now,
        "request_count": total,
        "escalations": sum(1 for r in rows if r["escalated"]),
        "fallbacks": sum(1 for r in rows if r["fallback_used"]),
        "errors": sum(1 for r in rows if r["error"]),
        "simulated_count": sum(1 for r in rows if r["simulated"]),
        "seeded_count": sum(1 for r in rows if r["source"] == "seed"),
        "total_spend": round(spend, 6),
        "baseline_spend": round(baseline, 6),
        "savings": round(baseline - spend, 6),
        "savings_pct": round(savings_pct(spend, baseline), 2),
        "avg_latency_ms": round(sum(latencies) / total, 1) if total else 0.0,
        "p95_latency_ms": round(p95(latencies), 1),
        "spend_by_model": models,
        "tier_distribution": [tiers[t] for t in TIERS],
        "series": series,
        "recent": [
            {
                "id": r["id"], "ts": r["ts"], "tier": r["tier"], "provider": r["provider"], "model": r["model"],
                "latency_ms": r["latency_ms"], "escalated": bool(r["escalated"]),
                "fallback_used": bool(r["fallback_used"]), "simulated": bool(r["simulated"]),
                "error": bool(r["error"]), "source": r["source"], "est_cost": r["est_cost"],
            }
            for r in recent
        ],
        "pricing": {
            "as_of": PRICES_AS_OF,
            "premium_price_in": settings.premium_price_in,
            "premium_price_out": settings.premium_price_out,
            "notes": PRICE_NOTES,
            "baseline_explained": (
                "Savings compare each request's estimated cost with the same tokens priced at a hypothetical "
                f"premium model (${settings.premium_price_in:.2f} input / ${settings.premium_price_out:.2f} "
                "output per 1M tokens). All prices are estimates."
            ),
        },
    }
