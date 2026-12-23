"""The SwitchOne routing decision: which tier should answer this prompt?

Everything here is local and deterministic. No LLM is called to decide.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.classifier.features import FEATURE_LABELS
from app.classifier.model import score_prompt, top_features

TIERS = ["simple", "medium", "complex"]

# Weight of each class in the 0..1 complexity score. A prompt the model is sure
# is simple scores 0.0, sure-complex scores 1.0, and a medium lands around 0.5.
# The score is for display and sorting only; the tier comes from the class.
SCORE_WEIGHTS = {"simple": 0.0, "medium": 0.5, "complex": 1.0}

# If the winning class has a probability below this, the model is unsure, so we
# pay a little more and route ONE tier up rather than risk a weak answer.
# With three classes, 0.33 is a coin toss; 0.55 means "clearly ahead of the
# other two". Editable on the Settings page (low_confidence_threshold).
DEFAULT_LOW_CONFIDENCE = 0.55

# An answer shorter than this many characters (after trimming) counts as a
# failed attempt and triggers one escalation. 5 lets through terse but valid
# answers such as "Paris" and catches empty strings and stray tokens.
# Editable on the Settings page (min_answer_chars).
DEFAULT_MIN_ANSWER_CHARS = 5

# How many contributing features to report with each decision.
TOP_FEATURES = 3


@dataclass
class Decision:
    tier: str                    # tier we will route to (after any low-confidence bump)
    classifier_tier: str         # the class the model predicted
    score: float                 # 0..1 complexity score
    confidence: float            # probability of the predicted class
    probabilities: dict[str, float]
    top_features: list[dict[str, Any]]
    features: dict[str, float]
    low_confidence_bump: bool
    reasoning: str = field(default="")


def tier_up(tier: str) -> str | None:
    i = TIERS.index(tier)
    return TIERS[i + 1] if i + 1 < len(TIERS) else None


def decide(prompt: str, low_confidence: float = DEFAULT_LOW_CONFIDENCE) -> Decision:
    scored = score_prompt(prompt)
    probs: dict[str, float] = scored["probabilities"]
    predicted: str = scored["predicted"]
    confidence = probs[predicted]
    score = sum(probs[t] * SCORE_WEIGHTS[t] for t in TIERS)
    top = top_features(scored["contributions"], scored["features"], k=TOP_FEATURES)

    tier = predicted
    bumped = False
    if confidence < low_confidence and tier_up(predicted) is not None:
        tier = tier_up(predicted)  # type: ignore[assignment]
        bumped = True

    signals = ", ".join(f"{f['label']} ({f['contribution']:+.2f})" for f in top) or "none"
    reasoning = (
        f"Classifier predicted {predicted} with {confidence:.0%} confidence "
        f"(complexity score {score:.2f}). Strongest signals: {signals}."
    )
    if bumped:
        reasoning += (
            f" Confidence is below the {low_confidence:.0%} threshold, so the prompt is routed "
            f"one tier up to {tier}."
        )
    else:
        reasoning += f" Routed to the {tier} tier."

    return Decision(
        tier=tier,
        classifier_tier=predicted,
        score=round(score, 4),
        confidence=round(confidence, 4),
        probabilities={k: round(v, 4) for k, v in probs.items()},
        top_features=top,
        features={k: round(v, 4) for k, v in scored["features"].items()},
        low_confidence_bump=bumped,
        reasoning=reasoning,
    )


def is_answer_too_short(text: str, min_chars: int = DEFAULT_MIN_ANSWER_CHARS) -> bool:
    return len((text or "").strip()) < min_chars


__all__ = ["FEATURE_LABELS", "TIERS", "Decision", "decide", "is_answer_too_short", "tier_up"]
