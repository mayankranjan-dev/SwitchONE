"""Fake providers for routing tests."""

from __future__ import annotations

import asyncio

from app.providers.base import MODEL, GenerateResult, Provider, ProviderError, ProviderStatus
from app.providers.registry import ProviderSet
from app.providers.simulated import SimulatedProvider


class FakeProvider(Provider):
    """mode: ok | error | timeout | short | empty | bad_model

    up:         available() result
    configured: whether the user set it up (defaults to `up`); configured=True with up=False
                models "set up but currently unavailable".
    """

    def __init__(self, name: str, tier: str, model: str, *, up: bool = True, mode: str = "ok",
                 configured: bool | None = None, tokens: tuple[int, int] = (100, 200)) -> None:
        self.name = name
        self.tier = tier
        self.model = model
        self.label = name
        self.up = up
        self.configured = up if configured is None else configured
        self.mode = mode
        self.tokens = tokens
        self.calls = 0

    async def available(self) -> bool:
        return self.up and self.rejection() is None

    async def status(self) -> ProviderStatus:
        reason = "fake: available" if self.up else ("fake: set up but down" if self.configured else "fake: not set up")
        return ProviderStatus(self.name, self.label, self.tier, self.model, self.up, self.configured, False,
                              reason, "fake")

    async def generate(self, prompt: str, max_tokens: int | None = None) -> GenerateResult:
        self.calls += 1
        if self.mode == "error":
            raise ProviderError(f"{self.name} exploded")
        if self.mode == "bad_model":
            msg = f"The model `{self.model}` does not exist or you do not have access to it."
            raise ProviderError(f"{self.name} returned HTTP 404: {msg}", kind=MODEL, status=404, provider_message=msg)
        if self.mode == "timeout":
            await asyncio.sleep(5)
        text = {"short": "ok", "empty": ""}.get(self.mode, f"A full answer from {self.name}.")
        return GenerateResult(text=text, tokens_in=self.tokens[0], tokens_out=self.tokens[1],
                              latency_ms=12.5, tokens_estimated=False)


def provider_set(ollama=None, gemini=None, premium=None) -> ProviderSet:
    return ProviderSet(
        real={
            "ollama": ollama or FakeProvider("ollama", "simple", "llama3.2:1b"),
            "gemini": gemini or FakeProvider("gemini", "medium", "gemini-3.8-flash"),
            "premium": premium or FakeProvider("premium", "complex", "big-model"),
        },
        simulated={t: SimulatedProvider(t, sleep=False) for t in ("simple", "medium", "complex")},
    )


def nothing_set_up() -> ProviderSet:
    return provider_set(
        ollama=FakeProvider("ollama", "simple", "llama3.2:1b", up=False),
        gemini=FakeProvider("gemini", "medium", "gemini-3.8-flash", up=False),
        premium=FakeProvider("premium", "complex", "big-model", up=False),
    )


SIMPLE_PROMPT = "What is the capital of France?"
MEDIUM_PROMPT = "Explain how a hash table works."
COMPLEX_PROMPT = (
    "Design a scalable URL shortener service. Describe the architecture, data model, how you would handle "
    "10,000 writes per second, caching, and the trade-offs of each choice."
)
