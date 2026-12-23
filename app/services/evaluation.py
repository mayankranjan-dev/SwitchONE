"""Quality eval: how much does routing save, and how much answer quality is kept?

For each prompt in data/eval_prompts.txt (50 prompts):
1. Route it normally (not written to the request log).
2. Get a reference answer from the best available provider directly
   (premium > gemini > ollama; the simulated sim-large if none is available).
   If the router already used that same model, its answer is the reference.
3. Score the routed answer against the reference:
   - LLM judge (the reference provider rates 0-10) when a real provider exists;
   - otherwise a deterministic similarity check (cosine similarity over
     content-word counts). The method used is stored with the result.
Quality retained = mean score. Savings = 1 - routed cost / cost of the reference
tokens at the hypothetical premium price.
"""

from __future__ import annotations

import asyncio
import math
import re
import time
from collections import Counter
from typing import Any

from app import config, db
from app.logging_setup import get_logger, log_event
from app.providers.base import Provider, short_error
from app.providers.registry import ProviderSet, build_providers
from app.providers.simulated_answers import strip_label
from app.router.engine import route
from app.services.costs import baseline_cost_usd
from app.settings_store import get_settings

log = get_logger("eval")

CONCURRENCY = 4
_running: asyncio.Task | None = None

# Common words ignored by the deterministic similarity check, so the score reflects content words.
_STOP = {
    "a", "an", "the", "and", "or", "but", "if", "of", "to", "in", "on", "at", "for", "with", "by",
    "from", "as", "is", "are", "was", "were", "be", "been", "it", "this", "that", "these", "those",
    "i", "you", "he", "she", "we", "they", "them", "his", "her", "its", "our", "your", "their",
    "not", "no", "so", "do", "does", "did", "can", "could", "should", "would", "will", "just",
    "than", "then", "there", "here", "what", "which", "who", "whom", "how", "when", "where", "why",
    "all", "any", "each", "few", "more", "most", "other", "some", "such", "only", "own", "same",
    "too", "very", "s", "t", "into", "over", "under", "about",
}
_WORD = re.compile(r"[a-z0-9']+")


def load_eval_prompts() -> list[str]:
    text = config.EVAL_PROMPTS_FILE.read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip()]


def similarity(a: str, b: str) -> float:
    """Cosine similarity of content-word counts, 0..1. Deterministic and dependency-free."""
    ca = Counter(w for w in _WORD.findall(a.lower()) if w not in _STOP)
    cb = Counter(w for w in _WORD.findall(b.lower()) if w not in _STOP)
    if not ca or not cb:
        return 1.0 if not ca and not cb else 0.0
    dot = sum(ca[w] * cb[w] for w in ca.keys() & cb.keys())
    norm = math.sqrt(sum(v * v for v in ca.values())) * math.sqrt(sum(v * v for v in cb.values()))
    return min(1.0, dot / norm) if norm else 0.0  # clamp float rounding (1.0000000000000002)


JUDGE_TEMPLATE = (
    "You are grading an answer against a reference answer.\n\n"
    "Question:\n{prompt}\n\nReference answer:\n{reference}\n\nCandidate answer:\n{candidate}\n\n"
    "On a scale from 0 to 10, how well does the candidate answer the question compared with the "
    "reference? 10 means as good as or better than the reference. Reply with only the number."
)


def parse_judge_score(text: str) -> float | None:
    m = re.search(r"\b(10(?:\.0+)?|[0-9](?:\.[0-9]+)?)\b", text or "")
    if not m:
        return None
    return max(0.0, min(10.0, float(m.group(1)))) / 10


async def best_reference(providers: ProviderSet) -> Provider:
    for name in ("premium", "gemini", "ollama"):
        p = providers.real.get(name)
        if p is not None and await p.available():
            return p
    return providers.simulated["complex"]


async def run_eval(eval_id: int | None = None, prompts: list[str] | None = None) -> dict[str, Any]:
    started = time.time()
    eval_id = eval_id or db.create_eval()
    try:
        result = await _run(prompts or load_eval_prompts())
        db.update_eval(eval_id, status="done", finished_ts=time.time(), **result)
        log_event(log, "eval.done", id=eval_id, summary=result["summary"], method=result["method"],
                  seconds=round(time.time() - started, 1))
    except Exception as exc:  # noqa: BLE001 - stored and shown in the UI
        db.update_eval(eval_id, status="error", finished_ts=time.time(), error=short_error(exc))
        log_event(log, "eval.failed", id=eval_id, error=short_error(exc))
    return db.latest_eval() or {}


async def _run(prompts: list[str]) -> dict[str, Any]:
    settings = get_settings()
    providers = build_providers(settings, simulate_sleep=False)
    reference = await best_reference(providers)
    use_judge = not reference.simulated
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(prompt: str) -> dict[str, Any]:
        async with sem:
            routed = await route(prompt, persist=False, providers=providers, settings=settings, source="eval")
            same = (routed["provider"] == reference.name and routed["model_used"] == reference.model
                    and not routed["error"])
            item: dict[str, Any] = {
                "prompt": prompt[:160],
                "tier": routed["tier"],
                "routed_model": routed["model_used"],
                "routed_provider": routed["provider"],
                "routed_cost": routed["est_cost"],
                "escalated": routed["escalated"],
                "same_model": same,
            }
            if same:
                ref_text = routed["answer"]
                final = routed["attempts"][-1]
                ref_in, ref_out = final["tokens_in"], final["tokens_out"]
            else:
                try:
                    ref = await asyncio.wait_for(reference.generate(prompt), timeout=settings.request_timeout_s)
                except Exception as exc:  # noqa: BLE001 - item is skipped and recorded
                    item.update(score=None, method="skipped", error=f"reference failed: {short_error(exc)}")
                    return item
                ref_text, ref_in, ref_out = ref["text"], ref["tokens_in"], ref["tokens_out"]
            item["baseline_cost"] = baseline_cost_usd(ref_in, ref_out, settings)

            if routed["error"] or not routed["answer"]:
                item.update(score=0.0, method="no answer")
            elif same:
                item.update(score=1.0, method="same model")
            elif use_judge:
                judged = None
                try:
                    verdict = await asyncio.wait_for(
                        reference.generate(JUDGE_TEMPLATE.format(prompt=prompt, reference=ref_text[:4000],
                                                                 candidate=routed["answer"][:4000])),
                        timeout=settings.request_timeout_s,
                    )
                    judged = parse_judge_score(verdict["text"])
                except Exception as exc:  # noqa: BLE001 - fall back to similarity for this item
                    item["judge_error"] = short_error(exc)
                if judged is None:
                    item.update(score=similarity(strip_label(ref_text), strip_label(routed["answer"])),
                                method="similarity (judge fallback)")
                else:
                    item.update(score=judged, method="llm judge")
            else:
                item.update(score=similarity(strip_label(ref_text), strip_label(routed["answer"])), method="similarity")
            item["score"] = round(item["score"], 4)
            return item

    items = await asyncio.gather(*(one(p) for p in prompts))
    scored = [i for i in items if i.get("score") is not None]
    if not scored:
        raise RuntimeError("No eval prompt produced a comparable reference answer.")
    quality = sum(i["score"] for i in scored) / len(scored) * 100
    routed_cost = sum(i["routed_cost"] for i in scored)
    baseline = sum(i["baseline_cost"] for i in scored)
    saved = (1 - routed_cost / baseline) * 100 if baseline > 0 else 0.0
    methods = Counter(i["method"] for i in scored)
    judge_fallbacks = methods.get("similarity (judge fallback)", 0)
    if use_judge:
        method = "llm_judge"
        judge = f"{reference.name} ({reference.model})"
        if judge_fallbacks:
            judge += f"; similarity used for {judge_fallbacks} items the judge could not score"
    else:
        method = "similarity"
        judge = "Deterministic cosine similarity over content words (no real provider available to judge)"
    simulated_demo = reference.simulated
    summary = f"{saved:.0f}% saved at {quality:.0f}% quality retained"
    if simulated_demo:
        summary += " (simulated demonstration)"
    return {
        "method": method,
        "judge": judge,
        "simulated_demo": simulated_demo,
        "n": len(scored),
        "quality_retained": round(quality, 2),
        "savings_pct": round(saved, 2),
        "routed_cost": round(routed_cost, 8),
        "baseline_cost": round(baseline, 8),
        "reference_provider": reference.name,
        "reference_model": reference.model,
        "summary": summary,
        "details": {
            "items": items,
            "methods": dict(methods),
            "skipped": len(items) - len(scored),
            "same_model_items": sum(1 for i in scored if i.get("same_model")),
        },
    }


def is_running() -> bool:
    return _running is not None and not _running.done()


def start_background_eval() -> int | None:
    """Start an eval task unless one is already running. Returns the new eval id or None."""
    global _running
    if is_running():
        return None
    eval_id = db.create_eval()
    _running = asyncio.get_running_loop().create_task(run_eval(eval_id))
    return eval_id
