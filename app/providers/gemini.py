"""Gemini provider (medium tier).

Uses the Gemini API generateContent REST method, checked against
https://ai.google.dev/gemini-api/docs (September 2026):

    POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent
    header x-goog-api-key: <key>
    body   {"contents": [{"parts": [{"text": "..."}]}]}

Default model gemini-3.8-flash, which has a free tier. The key is sent only in
the header, never in the URL, so it cannot end up in access logs. A wrong model
name comes back as HTTP 404 ("models/... is not found"); SwitchOne treats that
as a model error and degrades to the next available provider.
"""

from __future__ import annotations

import time
from urllib.parse import quote

import httpx

from app.providers.base import (
    MODEL,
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

API_BASE = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MAX_TOKENS = 2048


def _error_message(resp: httpx.Response) -> str:
    try:
        return str(resp.json().get("error", {}).get("message", ""))[:300] or resp.text[:300]
    except (ValueError, AttributeError):
        return resp.text[:300]


class GeminiProvider(Provider):
    name = "gemini"
    label = "Google Gemini"
    tier = "medium"

    def __init__(self, api_key: str, model: str, timeout_s: float) -> None:
        self._key = api_key
        self.model = model
        self.timeout_s = timeout_s

    def _headers(self) -> dict[str, str]:
        return {"x-goog-api-key": self._key, "Content-Type": "application/json"}

    def _model_path(self) -> str:
        # Quote the name so even a malformed one (e.g. from an env var) yields a valid URL
        # and a clear 4xx from the API instead of a client-side crash.
        return quote(self.model.strip(), safe="-._~")

    async def available(self) -> bool:
        return bool(self._key) and self.rejection() is None

    async def status(self) -> ProviderStatus:
        configured = bool(self._key)
        rejected = self.rejection()
        if not configured:
            reason = "No API key set."
        elif rejected:
            reason = rejection_reason(self.model, rejected)
        else:
            reason = "API key set."
        return ProviderStatus(
            name=self.name,
            label=self.label,
            tier=self.tier,
            model=self.model,
            available=configured and rejected is None,
            configured=configured,
            simulated=False,
            reason=reason,
            how_to_enable=(
                "Create a free API key in Google AI Studio (aistudio.google.com, API keys page), paste it "
                "into the Gemini key field below and save. The free tier is rate-limited."
            ),
        )

    async def generate(self, prompt: str, max_tokens: int | None = None) -> GenerateResult:
        if not self._key:
            raise ProviderError("Gemini API key is not set")
        if not self.model.strip():
            raise ProviderError("Gemini model name is empty", kind=MODEL, provider_message="empty model name")
        started = time.perf_counter()
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": max_tokens or DEFAULT_MAX_TOKENS},
        }
        url = f"{API_BASE}/models/{self._model_path()}:generateContent"
        try:
            async with http_client(self.timeout_s) as client:
                resp = await client.post(url, json=body, headers=self._headers())
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Gemini timed out after {self.timeout_s:.0f}s") from exc
        except httpx.InvalidURL as exc:
            raise ProviderError(f"Gemini model name '{self.model}' is not usable in a request URL",
                                kind=MODEL, provider_message=short_error(exc)) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Gemini request failed: {short_error(exc)}") from exc
        if resp.status_code != 200:
            raise http_error("Gemini", resp, _error_message(resp))
        data = resp.json()
        candidates = data.get("candidates") or []
        text = ""
        if candidates:
            parts = (candidates[0].get("content") or {}).get("parts") or []
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        usage = data.get("usageMetadata") or {}
        tokens_out = None
        if "candidatesTokenCount" in usage or "thoughtsTokenCount" in usage:
            # Thinking tokens are billed as output, so count them.
            tokens_out = int(usage.get("candidatesTokenCount", 0)) + int(usage.get("thoughtsTokenCount", 0))
        return finish(text, started, usage.get("promptTokenCount"), tokens_out, prompt)

    async def test(self) -> dict:
        """GET the model resource: checks key and model name without spending tokens."""
        started = time.perf_counter()
        if not self._key:
            return {"ok": False, "message": "No API key set.", "latency_ms": 0.0}
        try:
            async with http_client(min(self.timeout_s, 15)) as client:
                resp = await client.get(f"{API_BASE}/models/{self._model_path()}", headers=self._headers())
            if resp.status_code == 200:
                ok, message = True, f"Key accepted; model {self.model} is available."
            else:
                ok, message = False, f"HTTP {resp.status_code}: {_error_message(resp)}"
        except httpx.HTTPError as exc:
            ok, message = False, f"Could not reach the Gemini API: {short_error(exc)}"
        return {"ok": ok, "message": message, "latency_ms": round((time.perf_counter() - started) * 1000, 1)}

    async def test_model(self) -> dict:
        if not self._key:
            return {"ok": False, "model": self.model, "status": None, "provider_message": None,
                    "model_error": False, "message": "No API key set. Enter a Gemini key first.", "latency_ms": 0.0}
        return await super().test_model()
