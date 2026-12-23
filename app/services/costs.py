"""Cost estimates. Prices come from app/prices.py (estimates) and Settings."""

from __future__ import annotations

from app.prices import MODEL_PRICES, SIMULATED_PRICE_SOURCE
from app.settings_store import Settings


def price_for(provider: str, tier: str, settings: Settings) -> tuple[float, float]:
    """USD per 1M tokens (input, output) for a provider. Simulated borrows its tier's real price."""
    if provider == "simulated":
        provider = SIMULATED_PRICE_SOURCE[tier]
    if provider == "premium":
        return settings.premium_price_in, settings.premium_price_out
    price = MODEL_PRICES.get(provider, {"input": 0.0, "output": 0.0})
    return price["input"], price["output"]


def cost_usd(tokens_in: int, tokens_out: int, price_in: float, price_out: float) -> float:
    return (tokens_in * price_in + tokens_out * price_out) / 1_000_000


def baseline_cost_usd(tokens_in: int, tokens_out: int, settings: Settings) -> float:
    """What the same tokens would cost at the hypothetical always-premium price."""
    return cost_usd(tokens_in, tokens_out, settings.premium_price_in, settings.premium_price_out)


def savings_pct(actual: float, baseline: float) -> float:
    if baseline <= 0:
        return 0.0
    return (1 - actual / baseline) * 100
