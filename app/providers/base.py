"""Common provider interface.

Every provider implements:
    available() -> bool
    generate(prompt) -> {text, tokens_in, tokens_out, latency_ms, tokens_estimated}
plus status() for the Providers page, test() for "Test connection" and
test_model() for the "Test model" button.

Model rejections: when a provider says the configured model does not exist (or
the name is malformed), the router records it here. The provider then reports
itself unavailable, with the provider's own error message, until the model name
changes, the settings are saved, a Test model call succeeds, or
MODEL_REJECTION_TTL_S passes. This way a bad model name costs one failed call,
not one per request.
"""

from __future__ import annotations

import math
import re
import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from typing import Any, TypedDict

import httpx

from app.prices import CHARS_PER_TOKEN_ESTIMATE

# Tests inject an httpx.MockTransport here; None means real network I/O.
HTTP_TRANSPORT: httpx.AsyncBaseTransport | None = None

MODEL_REJECTION_TTL_S = 600.0
TEST_MODEL_PROMPT = "Reply with the single word: ok"
TEST_MODEL_MAX_TOKENS = 16

# Error kinds carried by ProviderError.
ERROR = "error"   # transient or unknown: timeouts, 5xx, network (escalate one tier up)
MODEL = "model"   # the model name was rejected (degrade to the next available provider)


def http_client(timeout: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=timeout, transport=HTTP_TRANSPORT)


class GenerateResult(TypedDict):
    text: str
    tokens_in: int
    tokens_out: int
    latency_ms: float
    tokens_estimated: bool


class ProviderError(Exception):
    """A provider call failed in an expected way (HTTP error, bad response, not configured).

    kind:             ERROR or MODEL (see above)
    status:           HTTP status code, when there was one
    provider_message: the provider's own error text, shown verbatim in the UI
    """

    def __init__(self, message: str, *, kind: str = ERROR, status: int | None = None,
                 provider_message: str | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.status = status
        self.provider_message = provider_message


_MODEL_WORD = re.compile(r"\bmodels?\b", re.I)
_MODEL_PROBLEM = re.compile(
    r"not found|does not exist|doesn't exist|invalid|unknown|unsupported|not supported|no such|"
    r"unexpected model name|not available|try pulling",
    re.I,
)


def is_model_error(status: int | None, message: str) -> bool:
    """True when an HTTP error means "this model name is wrong" rather than a transient failure.

    404 from a model endpoint means the model (or the base URL) does not exist. A 400/422
    counts only when the provider's message is about the model.
    """
    if status == 404:
        return True
    return bool(
        status in (400, 422) and _MODEL_WORD.search(message or "") and _MODEL_PROBLEM.search(message or "")
    )


def http_error(provider_label: str, resp: httpx.Response, provider_message: str) -> ProviderError:
    kind = MODEL if is_model_error(resp.status_code, provider_message) else ERROR
    return ProviderError(
        f"{provider_label} returned HTTP {resp.status_code}: {provider_message}",
        kind=kind,
        status=resp.status_code,
        provider_message=provider_message,
    )


# ------------------------------------------------------------ model rejections

_rejections: dict[tuple, tuple[float, str]] = {}


def reject_model(identity: tuple, message: str) -> None:
    _rejections[identity] = (time.monotonic(), message)


def model_rejection(identity: tuple) -> str | None:
    entry = _rejections.get(identity)
    if entry is None:
        return None
    if time.monotonic() - entry[0] > MODEL_REJECTION_TTL_S:
        _rejections.pop(identity, None)
        return None
    return entry[1]


def clear_model_rejections(identity: tuple | None = None) -> None:
    if identity is None:
        _rejections.clear()
    else:
        _rejections.pop(identity, None)


def all_rejections() -> dict[tuple, str]:
    return {k: v[1] for k, v in list(_rejections.items()) if model_rejection(k) is not None}


# ----------------------------------------------------------------- helpers

@dataclass
class ProviderStatus:
    name: str
    label: str
    tier: str
    model: str
    available: bool
    configured: bool
    simulated: bool
    reason: str
    how_to_enable: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def estimate_tokens(text: str) -> int:
    """Rough token estimate (about 4 characters per token) used when a provider reports none."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / CHARS_PER_TOKEN_ESTIMATE))


def finish(text: str, started: float, tokens_in: int | None, tokens_out: int | None, prompt: str) -> GenerateResult:
    """Build a GenerateResult, falling back to estimated token counts when none were reported."""
    estimated = tokens_in is None or tokens_out is None
    return GenerateResult(
        text=text or "",
        tokens_in=int(tokens_in) if tokens_in is not None else estimate_tokens(prompt),
        tokens_out=int(tokens_out) if tokens_out is not None else estimate_tokens(text or ""),
        latency_ms=round((time.perf_counter() - started) * 1000, 1),
        tokens_estimated=estimated,
    )


def short_error(exc: BaseException, limit: int = 300) -> str:
    text = str(exc) or exc.__class__.__name__
    return text if len(text) <= limit else text[: limit - 3] + "..."


def rejection_reason(model: str, message: str) -> str:
    return (
        f"Model '{model}' was rejected by the provider: {message} "
        "Fix the model name in Settings (use Test model to check it). SwitchOne skips this provider "
        "until the name changes, settings are saved, or 10 minutes pass."
    )


class Provider(ABC):
    name: str = "base"
    label: str = "Base"
    tier: str = "simple"
    simulated: bool = False
    model: str = ""

    def identity(self) -> tuple:
        """What a model rejection is keyed on. Providers with a URL include it."""
        return (self.name, self.model)

    def rejection(self) -> str | None:
        return None if self.simulated else model_rejection(self.identity())

    @abstractmethod
    async def available(self) -> bool: ...

    @abstractmethod
    async def status(self) -> ProviderStatus: ...

    @abstractmethod
    async def generate(self, prompt: str, max_tokens: int | None = None) -> GenerateResult: ...

    async def test(self) -> dict[str, Any]:
        """Live check used by POST /providers/test/{name}. Overridden where a cheaper check exists."""
        started = time.perf_counter()
        try:
            result = await self.generate("Reply with the single word: ready")
            ok = bool(result["text"].strip())
            message = "Connection works." if ok else "Connected, but the reply was empty."
        except Exception as exc:  # noqa: BLE001 - surfaced to the user as a message
            ok, message = False, short_error(exc)
        return {"ok": ok, "message": message, "latency_ms": round((time.perf_counter() - started) * 1000, 1)}

    async def test_model(self) -> dict[str, Any]:
        """Send one tiny request to the configured model and report the provider's own answer or error."""
        started = time.perf_counter()
        out: dict[str, Any] = {"model": self.model, "status": None, "provider_message": None}
        try:
            result = await self.generate(TEST_MODEL_PROMPT, max_tokens=TEST_MODEL_MAX_TOKENS)
            text = result["text"].strip()
            out["ok"] = True
            out["status"] = 200
            out["message"] = (
                f"Model {self.model} answered: \"{text[:80]}\"" if text
                else f"Model {self.model} accepted the request (the reply was empty at {TEST_MODEL_MAX_TOKENS} tokens)."
            )
            clear_model_rejections(self.identity())
        except ProviderError as exc:
            out["ok"] = False
            out["status"] = exc.status
            out["provider_message"] = exc.provider_message
            out["message"] = str(exc)
            out["model_error"] = exc.kind == MODEL
        except Exception as exc:  # noqa: BLE001 - never raise out of a test
            out["ok"] = False
            out["message"] = f"Unexpected error: {short_error(exc)}"
        out["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        out.setdefault("model_error", False)
        return out
