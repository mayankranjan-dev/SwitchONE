"""Executes a routing decision: choose a provider, call it, escalate once, log.

Flow for one prompt:
1. decide() picks a tier locally (classifier + thresholds in decision.py).
2. The first available provider in that tier's candidate order is called
   (preferred provider, then real providers of higher tiers, then lower tiers,
   then the tier's simulated stand-in).
3. Model errors degrade: if a provider rejects its configured model name (for
   example HTTP 404 "model not found"), the rejection is recorded with the
   provider's own message, that provider is skipped, and the next available
   candidate for the SAME tier is tried. This does not use up the escalation retry.
4. Other failures escalate: if the call raises, times out, or returns fewer than
   min_answer_chars characters, SwitchOne retries ONCE one tier up (excluding the
   provider that just failed). At the top tier the retry goes to the next
   available provider instead.
5. The request, costs and every attempt are written to SQLite.
A provider failure never raises out of route(); the result carries `error`.

When is a request a fallback? (fallback_info below)
- Served by the tier's preferred provider: not a fallback.
- Served by the tier's simulated stand-in while NO real provider in the tier's
  candidate list is set up (no key, Ollama not running): not a fallback. The
  simulated stand-in is simply the configured route for that tier, and the
  record gets a route_note saying so.
- Otherwise (the preferred provider was unavailable and a different provider
  answered, including when a set-up provider is broken or its model was
  rejected): a fallback, with the reason for every skipped provider.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any

from app import db
from app.logging_setup import get_logger, log_event
from app.providers.base import (
    MODEL,
    GenerateResult,
    Provider,
    ProviderError,
    estimate_tokens,
    reject_model,
    rejection_reason,
    short_error,
)
from app.providers.registry import PREFERRED, ProviderSet, build_providers
from app.router.decision import decide, is_answer_too_short, tier_up
from app.services.costs import baseline_cost_usd, cost_usd, price_for
from app.settings_store import Settings, get_settings

log = get_logger("router")


def _key(p: Provider) -> tuple[str, str]:
    return (p.name, p.model)


@dataclass
class Skip:
    """A candidate that was not used, and why."""

    provider: str
    model: str
    simulated: bool
    configured: bool   # set up by the user (key saved / Ollama reachable)
    reason: str

    def text(self) -> str:
        return f"{self.provider} ({self.model}): {self.reason}"


async def _check(p: Provider) -> tuple[bool, Skip | None]:
    """Is the provider usable right now? If not, how set up is it and why is it unavailable?"""
    try:
        ok = await p.available()
    except Exception as exc:  # noqa: BLE001 - an availability probe must never break routing
        return False, Skip(p.name, p.model, p.simulated, True, f"availability check failed ({short_error(exc)})")
    rejected = p.rejection()
    if ok and rejected is None:
        return True, None
    if rejected is not None:
        return False, Skip(p.name, p.model, p.simulated, True, rejection_reason(p.model, rejected))
    try:
        status = await p.status()
        return False, Skip(p.name, p.model, p.simulated, bool(status.configured), status.reason)
    except Exception as exc:  # noqa: BLE001
        return False, Skip(p.name, p.model, p.simulated, True, f"status check failed ({short_error(exc)})")


async def _select(
    providers: ProviderSet, tier: str, exclude: dict[tuple[str, str], str]
) -> tuple[Provider, list[Skip]]:
    """First available candidate for the tier, plus a Skip for every candidate passed over."""
    skipped: list[Skip] = []
    candidates = providers.candidates(tier)
    for p in candidates:
        if _key(p) in exclude:
            skipped.append(Skip(p.name, p.model, p.simulated, True, exclude[_key(p)]))
            continue
        ok, skip = await _check(p)
        if ok:
            return p, skipped
        if skip is not None:
            skipped.append(skip)
    return candidates[-1], skipped  # simulated stand-in (always available)


def fallback_info(tier: str, provider: Provider, skipped: list[Skip]) -> tuple[bool, str | None, str | None]:
    """(fallback_used, fallback_reason, route_note) for the provider chosen for a tier."""
    preferred = PREFERRED[tier]
    if provider.name == preferred and not provider.simulated:
        return False, None, None
    real = [s for s in skipped if not s.simulated]
    if provider.simulated and not any(s.configured for s in real):
        note = (
            f"No real provider is set up for the {tier} tier, so its simulated stand-in "
            f"{provider.model} is the configured route."
        )
        return False, None, note
    details = "; ".join(s.text() for s in real) or f"{preferred}: unavailable"
    reason = (
        f"Preferred provider {preferred} for the {tier} tier was not used ({details}). "
        f"Served by {provider.name} ({provider.model})."
    )
    return True, reason, None


async def plan_route(providers: ProviderSet, tier: str) -> dict[str, Any]:
    """Which provider would serve this tier right now, and would that be a fallback?"""
    provider, skipped = await _select(providers, tier, {})
    fallback, reason, note = fallback_info(tier, provider, skipped)
    return {
        "tier": tier,
        "preferred": PREFERRED[tier],
        "active_provider": provider.name,
        "active_model": provider.model,
        "simulated": provider.simulated,
        "fallback": fallback,
        "fallback_reason": reason,
        "route_note": note,
    }


async def _attempt(
    p: Provider, prompt: str, tier: str, settings: Settings
) -> tuple[GenerateResult | None, str | None, dict[str, Any]]:
    started = time.perf_counter()
    result: GenerateResult | None = None
    error: str | None = None
    kind: str | None = None
    provider_message: str | None = None
    try:
        result = await asyncio.wait_for(p.generate(prompt), timeout=settings.request_timeout_s)
    except TimeoutError:
        error, kind = f"timed out after {settings.request_timeout_s:g}s", "timeout"
    except ProviderError as exc:
        error, kind, provider_message = short_error(exc), exc.kind, exc.provider_message
    except Exception as exc:  # noqa: BLE001 - never crash on provider failure
        error, kind = f"unexpected error: {short_error(exc)}", "error"
        log_event(log, "provider.unexpected_error", level=logging.WARNING, provider=p.name, error=error)
    if result is not None and error is None and is_answer_too_short(result["text"], settings.min_answer_chars):
        n = len(result["text"].strip())
        error = "empty answer" if n == 0 else f"answer too short ({n} characters)"
        kind = "short"
    wall_ms = round((time.perf_counter() - started) * 1000, 1)
    latency = result["latency_ms"] if result is not None else wall_ms
    price_in, price_out = price_for(p.name, tier if p.simulated else p.tier, settings)
    tokens_in = result["tokens_in"] if result else 0
    tokens_out = result["tokens_out"] if result else 0
    record = {
        "provider": p.name,
        "model": p.model,
        "tier": tier,
        "simulated": p.simulated,
        "ok": error is None,
        "error": error,
        "error_kind": kind,
        "provider_message": provider_message,
        "degraded": False,
        "latency_ms": latency,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "tokens_estimated": bool(result["tokens_estimated"]) if result else True,
        "cost": round(cost_usd(tokens_in, tokens_out, price_in, price_out), 8),
    }
    return result, error, record


@dataclass
class Served:
    provider: Provider
    result: GenerateResult | None
    error: str | None
    skipped: list[Skip]
    degraded: list[str]


async def _serve(
    providers: ProviderSet, tier: str, prompt: str, settings: Settings,
    exclude: dict[tuple[str, str], str], attempts: list[dict[str, Any]],
) -> Served:
    """Pick and call a provider for the tier, degrading past rejected model names."""
    degraded: list[str] = []
    limit = len(providers.candidates(tier)) + 1  # every real candidate can be excluded at most once
    for _ in range(limit):
        provider, skipped = await _select(providers, tier, exclude)
        result, error, record = await _attempt(provider, prompt, tier, settings)
        attempts.append(record)
        if error is not None and record["error_kind"] == MODEL and not provider.simulated:
            message = record["provider_message"] or error
            reject_model(provider.identity(), message)
            exclude[_key(provider)] = f"model '{provider.model}' rejected: {message}"
            record["degraded"] = True
            degraded.append(f"{provider.name} rejected model '{provider.model}' ({message})")
            log_event(log, "provider.model_rejected", level=logging.WARNING, provider=provider.name,
                      model=provider.model, message=message, action="degrading to the next available provider")
            continue
        return Served(provider, result, error, skipped, degraded)
    return Served(provider, result, error, skipped, degraded)


async def route(
    prompt: str,
    *,
    source: str = "api",
    persist: bool = True,
    providers: ProviderSet | None = None,
    settings: Settings | None = None,
    simulate_sleep: bool = True,
    ts: float | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    providers = providers or build_providers(settings, simulate_sleep=simulate_sleep)
    decision = decide(prompt, settings.low_confidence_threshold)

    attempts: list[dict[str, Any]] = []
    exclude: dict[tuple[str, str], str] = {}
    tier = decision.tier

    first = await _serve(providers, tier, prompt, settings, exclude, attempts)
    fallback_used, fallback_reason, route_note = fallback_info(tier, first.provider, first.skipped)
    provider, result, error = first.provider, first.result, first.error

    escalated = False
    escalation_reason = None
    tier_served = tier
    if error is not None:
        exclude[_key(provider)] = f"failed: {error}"
        up = tier_up(tier)
        retry_tier = up or tier
        retry = await _serve(providers, retry_tier, prompt, settings, exclude, attempts)
        escalated = True
        if up:
            escalation_reason = (
                f"{provider.name} ({provider.model}) failed: {error}. Retried once one tier up "
                f"({retry_tier}) with {retry.provider.name} ({retry.provider.model})."
            )
        else:
            escalation_reason = (
                f"{provider.name} ({provider.model}) failed: {error}. Already at the top tier, so retried "
                f"once with the next available provider, {retry.provider.name} ({retry.provider.model})."
            )
        if retry.degraded:
            fallback_used = True
            extra = "During the escalation retry " + "; ".join(retry.degraded) + "."
            fallback_reason = f"{fallback_reason} {extra}" if fallback_reason else extra
        provider, result, error = retry.provider, retry.result, retry.error
        tier_served = retry_tier

    final = attempts[-1]
    tokens_in = sum(a["tokens_in"] for a in attempts)
    tokens_out = sum(a["tokens_out"] for a in attempts)
    est_cost = sum(a["cost"] for a in attempts)
    base_in = final["tokens_in"] or estimate_tokens(prompt)
    baseline = baseline_cost_usd(base_in, final["tokens_out"], settings)
    latency_ms = round(sum(a["latency_ms"] for a in attempts), 1)
    answer = result["text"].strip() if (result is not None and error is None) else ""
    final_error = None
    if error is not None:
        final_error = (
            f"No provider produced a usable answer. Last attempt ({provider.name}, {provider.model}): {error}."
        )

    reasoning = decision.reasoning + f" Served by {provider.name} ({provider.model})"
    reasoning += " [simulated]." if provider.simulated else "."
    if route_note:
        reasoning += " Route: " + route_note
    if fallback_used:
        reasoning += " Fallback: " + (fallback_reason or "")
    if escalated:
        reasoning += " Escalation: " + (escalation_reason or "")

    response: dict[str, Any] = {
        "id": None,
        "answer": answer,
        "model_used": provider.model,
        "provider": provider.name,
        "tier": decision.tier,
        "served_tier": tier_served,
        "classifier_tier": decision.classifier_tier,
        "score": decision.score,
        "confidence": decision.confidence,
        "probabilities": decision.probabilities,
        "low_confidence_bump": decision.low_confidence_bump,
        "reasoning": reasoning,
        "top_features": decision.top_features,
        "features": decision.features,
        "latency_ms": latency_ms,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "tokens_estimated": any(a["tokens_estimated"] for a in attempts),
        "est_cost": round(est_cost, 8),
        "baseline_cost": round(baseline, 8),
        "savings": round(baseline - est_cost, 8),
        "escalated": escalated,
        "escalation_reason": escalation_reason,
        "fallback_used": fallback_used,
        "fallback_reason": fallback_reason,
        "route_note": route_note,
        "simulated": provider.simulated,
        "attempts": attempts,
        "error": final_error,
        "source": source,
    }

    if persist:
        response["id"] = db.insert_request(
            {
                "ts": ts if ts is not None else time.time(),
                "source": source,
                "prompt": prompt,
                "answer": answer,
                "tier": decision.tier,
                "served_tier": tier_served,
                "classifier_tier": decision.classifier_tier,
                "score": decision.score,
                "confidence": decision.confidence,
                "probabilities": decision.probabilities,
                "reasoning": reasoning,
                "top_features": decision.top_features,
                "features": decision.features,
                "provider": provider.name,
                "model": provider.model,
                "simulated": provider.simulated,
                "latency_ms": latency_ms,
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
                "tokens_estimated": response["tokens_estimated"],
                "est_cost": response["est_cost"],
                "baseline_cost": response["baseline_cost"],
                "escalated": escalated,
                "escalation_reason": escalation_reason,
                "fallback_used": fallback_used,
                "fallback_reason": fallback_reason,
                "route_note": route_note,
                "attempts": attempts,
                "error": final_error,
            }
        )

    log_event(
        log,
        "route.completed",
        # Bulk runs (seed, sample traffic, eval) log per-request lines at DEBUG to keep the log readable;
        # each bulk run writes its own INFO summary line.
        level=logging.INFO if source in ("api", "playground") else logging.DEBUG,
        id=response["id"],
        source=source,
        prompt_chars=len(prompt),
        tier=decision.tier,
        confidence=decision.confidence,
        provider=provider.name,
        model=provider.model,
        simulated=provider.simulated,
        latency_ms=latency_ms,
        escalated=escalated,
        fallback_used=fallback_used,
        degraded=sum(1 for a in attempts if a["degraded"]),
        error=bool(final_error),
    )
    return response
