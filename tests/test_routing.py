"""Fallback and escalation behaviour of the router engine."""

import asyncio
import dataclasses

from app import db
from app.router.engine import route
from app.settings_store import get_settings
from tests.fakes import COMPLEX_PROMPT, MEDIUM_PROMPT, SIMPLE_PROMPT, FakeProvider, nothing_set_up, provider_set


def run(prompt, ps, **settings_overrides):
    s = dataclasses.replace(get_settings(), **settings_overrides)
    return asyncio.run(route(prompt, providers=ps, settings=s, persist=True))


def test_preferred_provider_answers_without_fallback():
    r = run(SIMPLE_PROMPT, provider_set())
    assert r["tier"] == "simple"
    assert r["provider"] == "ollama"
    assert not r["fallback_used"] and not r["escalated"]
    assert r["answer"].startswith("A full answer")
    assert len(r["attempts"]) == 1


def test_unavailable_preferred_provider_falls_back_to_next_tier():
    ps = provider_set(ollama=FakeProvider("ollama", "simple", "llama3.2:1b", up=False))
    r = run(SIMPLE_PROMPT, ps)
    assert r["provider"] == "gemini"
    assert r["fallback_used"]
    assert "ollama" in r["fallback_reason"]
    stored = db.get_request(r["id"])
    assert stored["fallback_used"] is True


def test_simulated_is_the_configured_route_when_nothing_is_set_up():
    for prompt, model in ((SIMPLE_PROMPT, "sim-small"), (MEDIUM_PROMPT, "sim-mid"), (COMPLEX_PROMPT, "sim-large")):
        r = run(prompt, nothing_set_up())
        assert r["provider"] == "simulated"
        assert r["model_used"] == model
        assert r["simulated"] is True
        assert r["fallback_used"] is False, prompt
        assert r["fallback_reason"] is None
        assert "configured route" in r["route_note"]
        stored = db.get_request(r["id"])
        assert stored["simulated"] is True and stored["fallback_used"] is False
        assert stored["route_note"] == r["route_note"]
    assert "Paris" in run(SIMPLE_PROMPT, nothing_set_up())["answer"]


def test_set_up_but_unavailable_preferred_provider_is_a_fallback():
    ps = nothing_set_up()
    ps.real["ollama"] = FakeProvider("ollama", "simple", "llama3.2:1b", up=False, configured=True)
    r = run(SIMPLE_PROMPT, ps)
    assert r["provider"] == "simulated"
    assert r["fallback_used"] is True
    assert "set up but down" in r["fallback_reason"]
    assert r["route_note"] is None


def test_real_provider_from_another_tier_is_a_fallback():
    # Only Gemini is set up: a complex prompt served by Gemini is a fallback (premium unavailable).
    ps = nothing_set_up()
    ps.real["gemini"] = FakeProvider("gemini", "medium", "gemini-3.8-flash")
    r = run(COMPLEX_PROMPT, ps)
    assert r["provider"] == "gemini"
    assert r["fallback_used"] is True
    assert "premium" in r["fallback_reason"]
    # ...and a medium prompt served by Gemini is not.
    r2 = run(MEDIUM_PROMPT, ps)
    assert r2["provider"] == "gemini" and r2["fallback_used"] is False


def test_provider_error_escalates_one_tier_up():
    ollama = FakeProvider("ollama", "simple", "llama3.2:1b", mode="error")
    ps = provider_set(ollama=ollama)
    r = run(SIMPLE_PROMPT, ps)
    assert r["escalated"]
    assert r["provider"] == "gemini"
    assert r["served_tier"] == "medium"
    assert "exploded" in r["escalation_reason"]
    assert [a["ok"] for a in r["attempts"]] == [False, True]
    assert r["error"] is None


def test_timeout_escalates():
    ollama = FakeProvider("ollama", "simple", "llama3.2:1b", mode="timeout")
    r = run(SIMPLE_PROMPT, provider_set(ollama=ollama), request_timeout_s=0.05)
    assert r["escalated"]
    assert "timed out" in r["escalation_reason"]
    assert r["provider"] == "gemini"


def test_short_or_empty_answer_escalates():
    for mode in ("short", "empty"):
        ollama = FakeProvider("ollama", "simple", "llama3.2:1b", mode=mode)
        r = run(SIMPLE_PROMPT, provider_set(ollama=ollama), min_answer_chars=5)
        assert r["escalated"], mode
        assert r["provider"] == "gemini"
        assert r["attempts"][0]["error"] in ("empty answer", "answer too short (2 characters)")


def test_escalation_retries_only_once():
    ps = provider_set(
        ollama=FakeProvider("ollama", "simple", "llama3.2:1b", mode="error"),
        gemini=FakeProvider("gemini", "medium", "g", mode="error"),
        premium=FakeProvider("premium", "complex", "p", mode="error"),
    )
    r = run(SIMPLE_PROMPT, ps)
    assert len(r["attempts"]) == 2
    assert r["answer"] == ""
    assert r["error"] and "No provider produced a usable answer" in r["error"]
    assert ps.real["premium"].calls == 0


def test_top_tier_failure_retries_next_provider():
    premium = FakeProvider("premium", "complex", "p", mode="error")
    r = run(COMPLEX_PROMPT, provider_set(premium=premium))
    assert r["tier"] == "complex"
    assert r["escalated"]
    assert r["provider"] == "gemini"
    assert "top tier" in r["escalation_reason"]


def test_availability_check_crash_is_not_fatal():
    class Broken(FakeProvider):
        async def available(self):
            raise RuntimeError("probe blew up")

    r = run(SIMPLE_PROMPT, provider_set(ollama=Broken("ollama", "simple", "llama3.2:1b")))
    assert r["provider"] == "gemini"
    assert r["fallback_used"]


def test_simulated_small_model_empty_answer_escalates_to_mid():
    # sim-small gives up on some long multi-part prompts; that must escalate, never crash,
    # and (with nothing set up) it is an escalation but not a fallback.
    ps = nothing_set_up()
    small = ps.simulated["simple"]

    async def empty(prompt, max_tokens=None):
        return {"text": "", "tokens_in": 5, "tokens_out": 0, "latency_ms": 100.0, "tokens_estimated": True}

    small.generate = empty
    r = run(SIMPLE_PROMPT, ps)
    assert r["escalated"]
    assert r["model_used"] == "sim-mid"
    assert r["simulated"]
    assert r["fallback_used"] is False


# ------------------------------------------------------------- bad model names

def test_bad_model_on_preferred_provider_degrades_to_next_available():
    gemini = FakeProvider("gemini", "medium", "gemini-typo", mode="bad_model")
    ps = provider_set(gemini=gemini)
    r = run(MEDIUM_PROMPT, ps)
    assert r["error"] is None and r["answer"]
    assert r["provider"] == "premium"          # next candidate for the medium tier
    assert r["escalated"] is False              # degrading does not use the escalation retry
    assert r["fallback_used"] is True
    assert "gemini-typo" in r["fallback_reason"] and "does not exist" in r["fallback_reason"]
    first = r["attempts"][0]
    assert first["degraded"] and first["error_kind"] == "model"
    assert "does not exist" in first["provider_message"]
    stored = db.get_request(r["id"])
    assert stored["fallback_used"] is True and "gemini-typo" in stored["fallback_reason"]


def test_rejected_model_is_skipped_on_later_requests():
    gemini = FakeProvider("gemini", "medium", "gemini-typo", mode="bad_model")
    ps = provider_set(gemini=gemini)
    run(MEDIUM_PROMPT, ps)
    run(MEDIUM_PROMPT, ps)
    assert gemini.calls == 1                    # the bad name costs one failed call, not one per request
    r = run(MEDIUM_PROMPT, ps)
    assert r["provider"] == "premium"
    assert r["fallback_used"] is True
    assert "rejected" in r["fallback_reason"]


def test_bad_model_everywhere_still_answers_with_simulated():
    ps = provider_set(
        ollama=FakeProvider("ollama", "simple", "o-typo", mode="bad_model"),
        gemini=FakeProvider("gemini", "medium", "g-typo", mode="bad_model"),
        premium=FakeProvider("premium", "complex", "p-typo", mode="bad_model"),
    )
    r = run(SIMPLE_PROMPT, ps)
    assert r["error"] is None
    assert r["provider"] == "simulated" and r["model_used"] == "sim-small"
    assert r["fallback_used"] is True           # set-up providers were broken, so this is a real fallback
    for typo in ("o-typo", "g-typo", "p-typo"):
        assert typo in r["fallback_reason"]
    assert [a["degraded"] for a in r["attempts"]] == [True, True, True, False]


def test_bad_model_during_escalation_retry_degrades():
    ps = provider_set(
        ollama=FakeProvider("ollama", "simple", "llama3.2:1b", mode="error"),
        gemini=FakeProvider("gemini", "medium", "g-typo", mode="bad_model"),
    )
    r = run(SIMPLE_PROMPT, ps)
    assert r["escalated"] is True
    assert r["provider"] == "premium"
    assert r["fallback_used"] is True
    assert "escalation retry" in r["fallback_reason"]
    assert r["error"] is None


def test_unexpected_exception_from_model_never_crashes():
    class Weird(FakeProvider):
        async def generate(self, prompt, max_tokens=None):
            raise ValueError("model name made the client library explode")

    r = run(MEDIUM_PROMPT, provider_set(gemini=Weird("gemini", "medium", "bad name/../x")))
    assert r["error"] is None
    assert r["escalated"] is True               # unknown errors escalate one tier up
    assert r["provider"] == "premium"
