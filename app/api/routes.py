"""HTTP endpoints for SwitchOne."""

from __future__ import annotations

import csv
import dataclasses
import hmac
import io
import time
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app import APP_NAME, VERSION, config, db
from app.classifier.model import get_model
from app.logging_setup import get_logger, log_event
from app.providers.base import clear_model_rejections
from app.providers.ollama import clear_probe_cache
from app.providers.registry import TIERS, build_providers
from app.router.engine import plan_route
from app.router.engine import route as run_route
from app.schemas import (
    ProviderTestResult,
    RouteRequest,
    RouteResponse,
    SettingsUpdate,
    SimulateTrafficRequest,
    TestModelRequest,
    TestModelResult,
)
from app.services import evaluation
from app.services.stats import RANGES, compute_stats, p95
from app.services.traffic import simulate_traffic
from app.settings_store import Settings, get_settings, public_settings, update_settings

router = APIRouter()
log = get_logger("api")

RangeKey = Literal["24h", "7d", "30d"]


def _since(range_key: str | None) -> float | None:
    if not range_key or range_key == "all":
        return None
    if range_key not in RANGES:
        raise HTTPException(422, f"range must be one of {', '.join(RANGES)} or all")
    return time.time() - RANGES[range_key][0]


# ------------------------------------------------------------------ route

@router.post("/route", response_model=RouteResponse)
async def route_prompt(body: RouteRequest) -> dict[str, Any]:
    return await run_route(body.prompt, source=body.source)


# ------------------------------------------------------------------ stats

@router.get("/stats")
async def stats(range: RangeKey = Query("24h")) -> dict[str, Any]:  # noqa: A002 - public query name
    return compute_stats(range)


# ------------------------------------------------------------------- logs

def _log_filters(
    tier: str | None, model: str | None, simulated: bool | None, escalated: bool | None, range_key: str | None
) -> dict[str, Any]:
    if tier and tier not in TIERS:
        raise HTTPException(422, f"tier must be one of {', '.join(TIERS)}")
    return {"tier": tier, "model": model, "simulated": simulated, "escalated": escalated, "since": _since(range_key)}


LIST_FIELDS = [
    "id", "ts", "source", "tier", "served_tier", "provider", "model", "simulated", "confidence", "score",
    "latency_ms", "tokens_in", "tokens_out", "tokens_estimated", "est_cost", "baseline_cost", "escalated",
    "fallback_used", "error",
]


@router.get("/logs")
async def logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    tier: str | None = None,
    model: str | None = None,
    simulated: bool | None = None,
    escalated: bool | None = None,
    range: str | None = Query(None, description="24h, 7d, 30d or all"),  # noqa: A002
) -> dict[str, Any]:
    filters = _log_filters(tier, model, simulated, escalated, range)
    rows, total = db.list_requests(filters, limit=page_size, offset=(page - 1) * page_size)
    items = []
    for r in rows:
        item = {k: r[k] for k in LIST_FIELDS}
        item["prompt"] = r["prompt"][:160]
        items.append(item)
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": max(1, -(-total // page_size)),
        "models": db.distinct_models(),
    }


CSV_FIELDS = [
    "id", "ts_iso", "source", "tier", "served_tier", "classifier_tier", "confidence", "score", "provider", "model",
    "simulated", "latency_ms", "tokens_in", "tokens_out", "tokens_estimated", "est_cost_usd", "baseline_cost_usd",
    "escalated", "escalation_reason", "fallback_used", "fallback_reason", "route_note", "error", "prompt",
]


@router.get("/logs/export")
async def export_logs(
    tier: str | None = None,
    model: str | None = None,
    simulated: bool | None = None,
    escalated: bool | None = None,
    range: str | None = Query("30d"),  # noqa: A002
) -> StreamingResponse:
    filters = _log_filters(tier, model, simulated, escalated, range)
    rows, _ = db.list_requests(filters, limit=100_000, offset=0)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_FIELDS)
    for r in rows:
        writer.writerow([
            r["id"], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(r["ts"])), r["source"], r["tier"],
            r["served_tier"], r["classifier_tier"], r["confidence"], r["score"], r["provider"], r["model"],
            r["simulated"], r["latency_ms"], r["tokens_in"], r["tokens_out"], r["tokens_estimated"],
            f"{r['est_cost']:.8f}", f"{r['baseline_cost']:.8f}", r["escalated"], r["escalation_reason"] or "",
            r["fallback_used"], r["fallback_reason"] or "", r["route_note"] or "", r["error"] or "", r["prompt"],
        ])
    filename = f"switchone-requests-{range or 'all'}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/logs/{request_id}")
async def log_detail(request_id: int) -> dict[str, Any]:
    row = db.get_request(request_id)
    if row is None:
        raise HTTPException(404, "Request not found")
    return row


# -------------------------------------------------------------- providers

async def _provider_payload() -> dict[str, Any]:
    settings = get_settings()
    providers = build_providers(settings)
    statuses = [(await p.status()).to_dict() for p in providers.all()]
    real = {s["name"]: s for s in statuses if not s["simulated"]}
    notices = []
    ollama = real["ollama"]
    if not ollama["available"]:
        notices.append({"level": "warn" if ollama["configured"] else "info", "provider": "ollama",
                        "text": ollama["reason"]})
    for name, label, tier in (("gemini", "Gemini", "medium"), ("premium", "Premium", "complex")):
        s = real[name]
        if s["available"]:
            continue
        next_provider = f"{tier.capitalize()} prompts go to the next available provider."
        if s["configured"]:
            notices.append({"level": "warn", "provider": name,
                            "text": f"{label} is set up but unavailable: {s['reason']}"})
        elif name == "gemini":
            notices.append({"level": "info", "provider": name,
                            "text": f"Gemini key not set. {next_provider}"})
        else:
            notices.append({"level": "info", "provider": name,
                            "text": f"Premium is off (opt-in). {next_provider}"})
    only_simulated = not any(s["available"] for s in real.values())
    if only_simulated:
        notices.append({
            "level": "warn", "provider": "simulated",
            "text": "Only the simulated provider is available. Answers are templates, not real model output.",
        })
    routing = [await plan_route(providers, tier) for tier in TIERS]
    recent = db.requests_since(time.time() - 86400)
    return {
        "providers": statuses,
        "routing": routing,
        "notices": notices,
        "only_simulated": only_simulated,
        "on_render": config.on_render(),
        "p95_latency_ms_24h": round(p95([r["latency_ms"] for r in recent]), 1),
    }


@router.get("/providers")
async def providers() -> dict[str, Any]:
    return await _provider_payload()


@router.post("/providers/test/{name}", response_model=ProviderTestResult)
async def test_provider(name: str) -> dict[str, Any]:
    if name not in ("ollama", "gemini", "premium", "simulated"):
        raise HTTPException(404, "Unknown provider")
    if name == "ollama":
        clear_probe_cache()
    provider = build_providers(get_settings()).get(name)
    assert provider is not None
    result = await provider.test()
    return {"name": name, **result}


def _settings_for_model_test(name: str, body: TestModelRequest) -> Settings:
    """Saved settings with the form's unsaved values for one provider laid over them."""
    s = get_settings()
    changes: dict[str, Any] = {}
    key = body.api_key if body.api_key and not body.api_key.startswith("••••") else None
    if name == "ollama":
        if body.model:
            changes["ollama_model"] = body.model
        if body.url:
            changes["ollama_url"] = body.url
    elif name == "gemini":
        if body.model:
            changes["gemini_model"] = body.model
        if key:
            changes["gemini_api_key"] = key
    else:
        if body.model:
            changes["premium_model"] = body.model
        if body.premium_provider:
            changes["premium_provider"] = body.premium_provider
            if body.url is None and body.premium_provider != s.premium_provider:
                changes["premium_base_url"] = ""  # use the new family's default URL
        if body.url:
            changes["premium_base_url"] = body.url
        if key:
            changes["premium_api_key"] = key
    return dataclasses.replace(s, **changes)


@router.post("/providers/test-model/{name}", response_model=TestModelResult)
async def test_model(name: str, body: TestModelRequest | None = None) -> dict[str, Any]:
    """Send one tiny request to the given (possibly unsaved) model name and return the provider's
    actual answer or error message. Never changes saved settings."""
    if name not in ("ollama", "gemini", "premium"):
        raise HTTPException(404, "Model tests are available for ollama, gemini and premium")
    settings = _settings_for_model_test(name, body or TestModelRequest())
    provider = build_providers(settings).get(name)
    assert provider is not None
    if not provider.model.strip():
        return {"name": name, "model": "", "ok": False, "message": "Enter a model name first.",
                "status": None, "provider_message": None, "model_error": True, "latency_ms": 0.0}
    result = await provider.test_model()
    log_event(log, "provider.model_test", provider=name, model=provider.model, ok=result["ok"],
              status=result.get("status"), model_error=result.get("model_error"))
    return {"name": name, **result}


# --------------------------------------------------------------- settings

def _check_admin(token: str | None) -> None:
    expected = config.admin_token()
    if expected is None:
        return
    if not token or not hmac.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(401, "This deployment requires an admin token to change settings.")


@router.get("/settings")
async def read_settings() -> dict[str, Any]:
    return public_settings()


@router.put("/settings")
async def write_settings(body: SettingsUpdate, x_admin_token: str | None = Header(None)) -> dict[str, Any]:
    _check_admin(x_admin_token)
    changed = update_settings(body.model_dump(exclude_unset=True))
    clear_probe_cache()
    clear_model_rejections()  # saving settings gives every provider a fresh chance
    return {"changed": changed, "settings": public_settings()}


# ------------------------------------------------------- traffic and eval

@router.post("/simulate-traffic")
async def simulate(body: SimulateTrafficRequest | None = None) -> dict[str, Any]:
    count = body.count if body else None
    return await simulate_traffic(count=count)


@router.get("/eval/latest")
async def eval_latest() -> dict[str, Any]:
    latest = db.latest_eval()
    finished = db.latest_finished_eval()
    return {"running": evaluation.is_running(), "latest": latest, "latest_finished": finished}


@router.post("/eval/run", status_code=202)
async def eval_run() -> dict[str, Any]:
    eval_id = evaluation.start_background_eval()
    if eval_id is None:
        raise HTTPException(409, "An eval is already running.")
    return {"id": eval_id, "status": "running"}


# ----------------------------------------------------------------- health

@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    bundle = get_model()
    state = getattr(request.app.state, "switchone", {})
    try:
        count = db.count_requests()
        db_ok = True
    except Exception:  # noqa: BLE001 - reported, not raised
        count, db_ok = 0, False
    return {
        "status": "ok" if db_ok else "degraded",
        "app": APP_NAME,
        "version": VERSION,
        "database": "ok" if db_ok else "error",
        "requests_logged": count,
        "classifier": {
            "samples": bundle.get("n_samples"),
            "cv_accuracy": bundle.get("cv_accuracy"),
            "trained_at": bundle.get("trained_at"),
        },
        "seeding": bool(state.get("seeding")),
        "eval_running": evaluation.is_running(),
        "time": time.time(),
    }
