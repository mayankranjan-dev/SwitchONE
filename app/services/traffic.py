"""Sample traffic: POST /simulate-traffic and first-start seeding."""

from __future__ import annotations

import asyncio
import random
import time
from collections import Counter
from pathlib import Path
from typing import Any

from app import config
from app.logging_setup import get_logger, log_event
from app.providers.registry import build_providers
from app.router.engine import route
from app.settings_store import get_settings

log = get_logger("traffic")

SEED_RECORDS = 90
SEED_DAYS = 30
CONCURRENCY = 4


def load_prompts(path: Path = config.TRAFFIC_PROMPTS_FILE) -> list[str]:
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _summary(results: list[dict[str, Any]], started: float) -> dict[str, Any]:
    return {
        "count": len(results),
        "by_tier": dict(Counter(r["tier"] for r in results)),
        "by_model": dict(Counter(r["model_used"] for r in results)),
        "escalations": sum(1 for r in results if r["escalated"]),
        "fallbacks": sum(1 for r in results if r["fallback_used"]),
        "simulated": sum(1 for r in results if r["simulated"]),
        "errors": sum(1 for r in results if r["error"]),
        "est_cost": round(sum(r["est_cost"] for r in results), 6),
        "baseline_cost": round(sum(r["baseline_cost"] for r in results), 6),
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
    }


async def simulate_traffic(count: int | None = None, seed: int | None = None) -> dict[str, Any]:
    """Route a varied, shuffled prompt set through the normal router (logged with source=traffic)."""
    started = time.perf_counter()
    prompts = load_prompts()
    rng = random.Random(seed)  # noqa: S311 - sample data generation, not cryptography
    rng.shuffle(prompts)
    if count is not None:
        prompts = (prompts * (count // len(prompts) + 1))[:count]
    settings = get_settings()
    providers = build_providers(settings, simulate_sleep=False)
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(p: str) -> dict[str, Any]:
        async with sem:
            return await route(p, source="traffic", providers=providers, settings=settings)

    results = await asyncio.gather(*(one(p) for p in prompts))
    summary = _summary(list(results), started)
    log_event(log, "traffic.done", **{k: v for k, v in summary.items() if k != "by_model"})
    return summary


async def seed_database(n: int = SEED_RECORDS, seed: int = 7) -> dict[str, Any]:
    """Fill an empty log with sample traffic spread over the last 30 days (source=seed).

    Timestamps are backdated so the 7d and 30d charts have shape; every record is
    labelled source=seed, and simulated=true whenever the simulated provider answered.
    """
    started = time.perf_counter()
    rng = random.Random(seed)  # noqa: S311 - reproducible demo data, not cryptography
    base = load_prompts()
    prompts = (base * (n // len(base) + 1))[:n]
    rng.shuffle(prompts)
    now = time.time()
    # Skew toward recent days: with u**2.5 about 25% of records land in the last 24 hours
    # and about 55% in the last 7 days.
    offsets = sorted((rng.random() ** 2.5) * SEED_DAYS * 86400 for _ in prompts)
    timestamps = sorted(now - o for o in offsets)
    settings = get_settings()
    providers = build_providers(settings, simulate_sleep=False)
    results = []
    for prompt, ts in zip(prompts, timestamps, strict=True):
        results.append(await route(prompt, source="seed", providers=providers, settings=settings, ts=ts))
    summary = _summary(results, started)
    log_event(log, "seed.done", **{k: v for k, v in summary.items() if k != "by_model"})
    return summary
