import asyncio
import math

import pytest

from app.prices import MODEL_PRICES
from app.providers.base import estimate_tokens
from app.router.engine import route
from app.services.costs import baseline_cost_usd, cost_usd, price_for, savings_pct
from app.settings_store import get_settings
from tests.fakes import SIMPLE_PROMPT, FakeProvider, provider_set


def test_cost_per_million_tokens():
    assert cost_usd(1_000_000, 0, 3.0, 15.0) == pytest.approx(3.0)
    assert cost_usd(0, 1_000_000, 3.0, 15.0) == pytest.approx(15.0)
    assert cost_usd(1000, 2000, 0.75, 3.75) == pytest.approx((1000 * 0.75 + 2000 * 3.75) / 1e6)


def test_price_lookup():
    s = get_settings()
    assert price_for("ollama", "simple", s) == (0.0, 0.0)
    assert price_for("gemini", "medium", s) == (MODEL_PRICES["gemini"]["input"], MODEL_PRICES["gemini"]["output"])
    assert price_for("premium", "complex", s) == (s.premium_price_in, s.premium_price_out)


def test_simulated_models_borrow_their_tier_price():
    s = get_settings()
    assert price_for("simulated", "simple", s) == price_for("ollama", "simple", s)
    assert price_for("simulated", "medium", s) == price_for("gemini", "medium", s)
    assert price_for("simulated", "complex", s) == price_for("premium", "complex", s)


def test_baseline_and_savings():
    s = get_settings()
    base = baseline_cost_usd(1000, 1000, s)
    assert base == pytest.approx((1000 * s.premium_price_in + 1000 * s.premium_price_out) / 1e6)
    assert savings_pct(0.25, 1.0) == pytest.approx(75.0)
    assert savings_pct(1.0, 0.0) == 0.0


def test_token_estimate_is_four_chars_per_token():
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("abcde") == 2
    assert estimate_tokens("x" * 400) == 100


def test_route_costs_use_reported_tokens():
    s = get_settings()
    gemini = FakeProvider("gemini", "medium", "gemini-3.8-flash", tokens=(1000, 3000))
    ps = provider_set(ollama=FakeProvider("ollama", "simple", "llama3.2:1b", up=False), gemini=gemini)
    r = asyncio.run(route(SIMPLE_PROMPT, providers=ps, settings=s, persist=False))
    assert r["provider"] == "gemini"
    assert r["tokens_in"] == 1000 and r["tokens_out"] == 3000 and not r["tokens_estimated"]
    expected = (1000 * 0.75 + 3000 * 3.75) / 1e6
    assert r["est_cost"] == pytest.approx(expected)
    assert r["baseline_cost"] == pytest.approx((1000 * s.premium_price_in + 3000 * s.premium_price_out) / 1e6)
    assert r["savings"] == pytest.approx(r["baseline_cost"] - r["est_cost"])


def test_free_local_model_costs_nothing():
    s = get_settings()
    r = asyncio.run(route(SIMPLE_PROMPT, providers=provider_set(), settings=s, persist=False))
    assert r["provider"] == "ollama"
    assert r["est_cost"] == 0.0
    assert r["baseline_cost"] > 0
    assert math.isclose(r["savings"], r["baseline_cost"])
