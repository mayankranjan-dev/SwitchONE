"""Ollama provider (simple tier, default model llama3.2:1b).

Available only if the configured URL answers GET /api/tags and the model is in
the returned list. "Configured" means Ollama is reachable at the URL: a running
Ollama without the model counts as configured but unavailable (a bad or missing
model name), while no Ollama at all counts as not set up.

The probe result is cached per URL+model; after 10 seconds the cached answer is
still used while a background probe refreshes it, so routing never waits on a
network round trip except for the very first probe (which the app runs at startup).
"""

from __future__ import annotations

import asyncio
import time
from typing import NamedTuple

import httpx

from app import config
from app.providers.base import (
    GenerateResult,
    Provider,
    ProviderError,
    ProviderStatus,
    finish,
    http_client,
    http_error,
    rejection_reason,
    short_error,
)

PROBE_TIMEOUT_S = 1.5
PROBE_TTL_S = 10.0
DEFAULT_MAX_TOKENS = 768


class Probe(NamedTuple):
    ok: bool          # reachable and the model is installed
    reachable: bool   # Ollama answered at the URL
    reason: str


_probe_cache: dict[tuple[str, str], tuple[float, Probe]] = {}
_refreshing: set[tuple[str, str]] = set()


def clear_probe_cache() -> None:
    _probe_cache.clear()


def _model_matches(wanted: str, installed: str) -> bool:
    if installed == wanted:
        return True
    # a bare "llama3.2" should match "llama3.2:latest"
    return ":" not in wanted and installed == f"{wanted}:latest"


def _error_message(resp: httpx.Response) -> str:
    try:
        return str(resp.json().get("error", ""))[:300] or resp.text[:300]
    except ValueError:
        return resp.text[:300]


class OllamaProvider(Provider):
    name = "ollama"
    label = "Ollama (local)"
    tier = "simple"

    def __init__(self, url: str, model: str, timeout_s: float) -> None:
        self.url = url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s

    def identity(self) -> tuple:
        return (self.name, self.model, self.url)

    def _unreachable_reason(self) -> str:
        if config.on_render():
            return (
                "Running on Render: there is no Ollama server on this host, so the simple tier "
                "uses the next available provider. Ollama only works when SwitchOne runs on a "
                "machine that also runs Ollama."
            )
        return f"Ollama not detected at {self.url}."

    async def _probe(self, force: bool = False) -> Probe:
        """Cached probe. A stale entry is returned immediately and refreshed in the background,
        so a missing Ollama never adds connection-timeout delay to routed requests."""
        key = (self.url, self.model)
        cached = _probe_cache.get(key)
        now = time.monotonic()
        if cached and not force:
            if now - cached[0] >= PROBE_TTL_S and key not in _refreshing:
                _refreshing.add(key)
                task = asyncio.get_running_loop().create_task(self._probe_now(key))
                task.add_done_callback(lambda _t: _refreshing.discard(key))
            return cached[1]
        return await self._probe_now(key)

    async def _probe_now(self, key: tuple[str, str]) -> Probe:
        now = time.monotonic()
        try:
            async with http_client(PROBE_TIMEOUT_S) as client:
                resp = await client.get(f"{self.url}/api/tags")
            resp.raise_for_status()
            names = [m.get("name", "") for m in resp.json().get("models", [])]
            if any(_model_matches(self.model, n) for n in names):
                result = Probe(True, True, f"Connected to {self.url}; {self.model} is installed.")
            else:
                installed = ", ".join(names[:6]) or "none"
                result = Probe(
                    False, True,
                    f"Ollama is running at {self.url} but model '{self.model}' is not installed "
                    f"(installed: {installed}). Run: ollama pull {self.model}, or fix the model name.",
                )
        except (httpx.HTTPError, ValueError):
            result = Probe(False, False, self._unreachable_reason())
        _probe_cache[key] = (now, result)
        return result

    async def available(self) -> bool:
        return (await self._probe()).ok and self.rejection() is None

    async def status(self) -> ProviderStatus:
        probe = await self._probe()
        rejected = self.rejection()
        reason = rejection_reason(self.model, rejected) if (probe.ok and rejected) else probe.reason
        return ProviderStatus(
            name=self.name,
            label=self.label,
            tier=self.tier,
            model=self.model,
            available=probe.ok and rejected is None,
            configured=probe.reachable,
            simulated=False,
            reason=reason,
            how_to_enable=(
                "Install Ollama from ollama.com, run `ollama pull llama3.2:1b`, and keep Ollama running. "
                "SwitchOne detects it automatically at the URL below. Free, runs on your machine."
            ),
        )

    async def generate(self, prompt: str, max_tokens: int | None = None) -> GenerateResult:
        started = time.perf_counter()
        body = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"num_predict": max_tokens or DEFAULT_MAX_TOKENS},
        }
        try:
            async with http_client(self.timeout_s) as client:
                resp = await client.post(f"{self.url}/api/generate", json=body)
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Ollama timed out after {self.timeout_s:.0f}s") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama request failed: {short_error(exc)}") from exc
        if resp.status_code != 200:
            raise http_error("Ollama", resp, _error_message(resp))
        data = resp.json()
        return finish(data.get("response", ""), started, data.get("prompt_eval_count"), data.get("eval_count"), prompt)

    async def test(self) -> dict:
        started = time.perf_counter()
        probe = await self._probe(force=True)
        return {"ok": probe.ok, "message": probe.reason, "latency_ms": round((time.perf_counter() - started) * 1000, 1)}
