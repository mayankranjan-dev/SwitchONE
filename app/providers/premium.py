"""Premium provider (complex tier). Disabled until an API key is set.

One configurable provider, two supported API families:
- openai:    any OpenAI-compatible POST {base}/chat/completions (OpenAI, Azure-style proxies, OpenRouter, ...)
- anthropic: POST {base}/messages with the anthropic-version header
The model name and base URL are set on the Settings page. A rejected model name
(OpenAI "model_not_found", Anthropic "not_found_error", or a 400 about the model)
is a model error: SwitchOne degrades to the next available provider.
"""

from __future__ import annotations

import time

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

ANTHROPIC_VERSION = "2023-06-01"
MAX_OUTPUT_TOKENS = 1024


def _error_message(resp: httpx.Response) -> str:
    try:
        err = resp.json().get("error", {})
        text = err.get("message") if isinstance(err, dict) else str(err)
        return str(text or resp.text)[:300]
    except (ValueError, AttributeError):
        return resp.text[:300]


class PremiumProvider(Provider):
    name = "premium"
    tier = "complex"

    def __init__(self, family: str, base_url: str, model: str, api_key: str, timeout_s: float) -> None:
        self.family = family
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._key = api_key
        self.timeout_s = timeout_s
        self.label = f"Premium ({'OpenAI-compatible' if family == 'openai' else 'Anthropic'})"

    def identity(self) -> tuple:
        return (self.name, self.model, self.family, self.base_url)

    def _configured(self) -> bool:
        return bool(self._key)

    async def available(self) -> bool:
        return self._configured() and bool(self.model.strip()) and bool(self.base_url) and self.rejection() is None

    async def status(self) -> ProviderStatus:
        configured = self._configured()
        rejected = self.rejection()
        if not configured:
            reason = "Disabled: no API key set (premium is opt-in)."
        elif not self.model.strip():
            reason = "API key set, but the model name is empty."
        elif rejected:
            reason = rejection_reason(self.model, rejected)
        else:
            reason = "API key set."
        return ProviderStatus(
            name=self.name,
            label=self.label,
            tier=self.tier,
            model=self.model,
            available=await self.available(),
            configured=configured,
            simulated=False,
            reason=reason,
            how_to_enable=(
                "Choose the API family, confirm the base URL and model name, paste your API key and save. "
                "Premium calls are billed by your provider, so this tier stays off until you add a key."
            ),
        )

    def _request(self, prompt: str, max_tokens: int) -> tuple[str, dict, dict]:
        if self.family == "anthropic":
            return (
                f"{self.base_url}/messages",
                {"x-api-key": self._key, "anthropic-version": ANTHROPIC_VERSION, "content-type": "application/json"},
                {"model": self.model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]},
            )
        return (
            f"{self.base_url}/chat/completions",
            {"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"},
            {"model": self.model, "messages": [{"role": "user", "content": prompt}],
             "max_completion_tokens": max_tokens},
        )

    async def _post(self, prompt: str, max_tokens: int, timeout_s: float) -> httpx.Response:
        if not self._key:
            raise ProviderError("Premium API key is not set")
        if not self.model.strip():
            raise ProviderError("Premium model name is empty", kind=MODEL, provider_message="empty model name")
        url, headers, body = self._request(prompt, max_tokens)
        try:
            async with http_client(timeout_s) as client:
                return await client.post(url, json=body, headers=headers)
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Premium provider timed out after {timeout_s:.0f}s") from exc
        except httpx.InvalidURL as exc:
            raise ProviderError(f"Premium base URL '{self.base_url}' is not a valid URL",
                                kind=MODEL, provider_message=short_error(exc)) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Premium request failed: {short_error(exc)}") from exc

    async def generate(self, prompt: str, max_tokens: int | None = None) -> GenerateResult:
        started = time.perf_counter()
        resp = await self._post(prompt, max_tokens or MAX_OUTPUT_TOKENS, self.timeout_s)
        if resp.status_code != 200:
            raise http_error("Premium provider", resp, _error_message(resp))
        data = resp.json()
        if self.family == "anthropic":
            text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
            usage = data.get("usage") or {}
            return finish(text, started, usage.get("input_tokens"), usage.get("output_tokens"), prompt)
        choices = data.get("choices") or []
        text = ((choices[0].get("message") or {}).get("content") or "") if choices else ""
        usage = data.get("usage") or {}
        return finish(text, started, usage.get("prompt_tokens"), usage.get("completion_tokens"), prompt)

    async def test(self) -> dict:
        """A tiny completion; success means the key, URL and model are all accepted."""
        result = await self.test_model()
        if result["ok"]:
            result["message"] = f"Key accepted; {self.model} answered."
        return {"ok": result["ok"], "message": result["message"], "latency_ms": result["latency_ms"]}

    async def test_model(self) -> dict:
        if not self._key:
            return {"ok": False, "model": self.model, "status": None, "provider_message": None,
                    "model_error": False, "message": "No API key set. Enter a premium key first.", "latency_ms": 0.0}
        return await super().test_model()
