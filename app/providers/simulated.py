"""Simulated provider: always available, no network, clearly labelled.

One instance per tier (sim-small, sim-mid, sim-large). Behaviour differs by tier
the way real model tiers tend to differ:

- latency grows with tier and with answer length;
- answers get longer and more complete (see simulated_answers.py);
- sim-small sometimes returns an empty answer on long, multi-part prompts
  (which triggers SwitchOne's escalation), and sim-mid occasionally returns a
  simulated upstream error.

Randomness is seeded from the prompt, so the same prompt behaves the same way
every time. Latency is reported per call; the artificial sleep can be switched
off for bulk runs (seeding, eval) without changing the reported numbers.
"""

from __future__ import annotations

import asyncio
import hashlib
import random

from app.providers.base import GenerateResult, Provider, ProviderError, ProviderStatus, estimate_tokens
from app.providers.simulated_answers import TIER_MODEL, compose

# (base latency ms, ms per output token) per tier
LATENCY = {"simple": (160, 2.0), "medium": (420, 4.5), "complex": (800, 7.0)}


class SimulatedProvider(Provider):
    name = "simulated"
    simulated = True

    def __init__(self, tier: str, sleep: bool = True) -> None:
        self.tier = tier
        self.model = TIER_MODEL[tier]
        self.label = f"Simulated ({self.model})"
        self.sleep = sleep

    def _rng(self, prompt: str) -> random.Random:
        # Seeded from the prompt so the demo provider is deterministic: the same prompt always
        # produces the same answer, latency and give-up behaviour. Not security-sensitive.
        digest = hashlib.sha256(f"{self.model}|{prompt}".encode()).hexdigest()
        return random.Random(int(digest[:16], 16))  # noqa: S311 - simulation, not cryptography

    async def available(self) -> bool:
        return True

    async def status(self) -> ProviderStatus:
        return ProviderStatus(
            name=self.name,
            label=self.label,
            tier=self.tier,
            model=self.model,
            available=True,
            configured=True,
            simulated=True,
            reason="Always available. Returns labelled template answers, not real model output.",
            how_to_enable=(
                "Nothing to do. It is the configured route for any tier with no real provider set up, "
                "and the last resort when a set-up provider is unavailable."
            ),
        )

    async def generate(self, prompt: str, max_tokens: int | None = None) -> GenerateResult:  # noqa: ARG002
        # max_tokens is part of the Provider interface; the template answers are already short,
        # so there is nothing to truncate.
        rng = self._rng(prompt)
        hard = len(prompt) > 140 or prompt.count(",") >= 3
        text = compose(prompt, self.tier)

        if self.tier == "simple" and ((hard and rng.random() < 0.45) or rng.random() < 0.03):
            text = ""  # the small model "gives up": escalation should kick in
        if self.tier == "medium" and rng.random() < 0.05:
            raise ProviderError(f"Simulated upstream error from {self.model} (HTTP 503)")

        tokens_in = estimate_tokens(prompt)
        tokens_out = estimate_tokens(text)
        base, per_token = LATENCY[self.tier]
        latency = (base + per_token * tokens_out) * rng.uniform(0.8, 1.25)
        if self.sleep:
            await asyncio.sleep(latency / 1000)
        return GenerateResult(
            text=text,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=round(latency, 1),
            tokens_estimated=True,
        )

    async def test(self) -> dict:
        return {"ok": True, "message": "Simulated provider is built in and always works.", "latency_ms": 0.0}
