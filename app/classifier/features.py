"""Hand-built prompt features for the complexity classifier.

Each feature is cheap to compute (regex and word lists only) so routing adds
well under a millisecond. The order of FEATURE_NAMES is the column order the
model is trained on; do not reorder without retraining.
"""

from __future__ import annotations

import math
import re

FEATURE_NAMES = [
    "char_length",
    "word_count",
    "code_markers",
    "math_markers",
    "q_factual",
    "q_explain",
    "q_task",
    "reasoning_keywords",
    "multi_step_cues",
    "sentence_count",
]

FEATURE_LABELS = {
    "char_length": "character length",
    "word_count": "word count",
    "code_markers": "code markers",
    "math_markers": "math markers",
    "q_factual": "factual question",
    "q_explain": "explanation request",
    "q_task": "task / build request",
    "reasoning_keywords": "reasoning keywords",
    "multi_step_cues": "multi-step cues",
    "sentence_count": "sentence count",
}

_WORD = re.compile(r"[A-Za-z0-9']+")

_CODE_PATTERNS = [
    r"```", r"\bdef\b", r"\bclass\b", r"\bfunction\b", r"=>", r"\bimport\b", r"[{};]",
    r"\b(python|javascript|typescript|java|golang|go|rust|c\+\+|c#|php|sql|bash|css|html|react|"
    r"node\.?js|kubernetes|docker|regex|regular expression)\b",
    r"\b(code|script|api|endpoint|query|bug|debug|refactor|compile|compiler|algorithm|implement|"
    r"implementation|unit tests?|repository|database|schema)\b",
]
_MATH_PATTERNS = [
    r"\d+\s*[-+*/^x]\s*\d+",
    r"\b(calculate|solve|equation|integral|derivative|derive|probability|variance|expected value|"
    r"prove|proof|theorem|formula|sum of|average|percent)\b",
    r"%", r"\bf\(x\)", r"\^", r"\b(times|plus|minus|divided by|square root)\b",
]
_FACTUAL_START = re.compile(
    r"^\s*(what|who|when|where|which|how many|how much|is|are|does|do|name|define|spell|convert|round|translate|say)\b",
    re.I,
)
_EXPLAIN = re.compile(r"\b(explain|why|how does|how do|describe|what causes|difference between)\b", re.I)
_TASK = re.compile(
    r"\b(write|create|build|design|implement|develop|draft|rewrite|refactor|plan|outline|generate|compose|propose|formulate)\b",
    re.I,
)
_REASONING = [
    "analyze", "analyse", "evaluate", "compare", "trade-off", "trade-offs", "tradeoff", "pros and cons",
    "justify", "justification", "critique", "critically", "assess", "implications", "argue", "reason",
    "reasoned", "consider", "considering", "weigh", "weighing", "recommend", "derive", "prove", "why",
    "sensitive", "risks", "strategy", "architecture", "scalable", "optimize",
]
_MULTISTEP = [
    r"\bfirst\b", r"\bthen\b", r"\bfinally\b", r"\bnext\b", r"\bafter that\b", r"step[- ]by[- ]step",
    r"\bsteps?\b", r"\bplan\b", r"\binclud(e|ing)\b", r"\bcover(ing)?\b", r"^\s*\d+[.)]", r"\band (then|finally)\b",
    r"\bas well as\b", r"\bgeneralize\b",
]
_SENTENCE_SPLIT = re.compile(r"[.!?]+(?:\s|$)")


def _count(patterns: list[str], text: str) -> int:
    return sum(len(re.findall(p, text, flags=re.I | re.M)) for p in patterns)


def extract_features(prompt: str) -> dict[str, float]:
    text = prompt.strip()
    lower = text.lower()
    words = _WORD.findall(text)
    sentences = [s for s in _SENTENCE_SPLIT.split(text) if s.strip()]
    commas = text.count(",")
    return {
        # log scale so a 2,000-character prompt is not 100x "more complex" than a 20-character one
        "char_length": math.log1p(len(text)),
        "word_count": math.log1p(len(words)),
        "code_markers": float(_count(_CODE_PATTERNS, text)),
        "math_markers": float(_count(_MATH_PATTERNS, text)),
        "q_factual": 1.0 if _FACTUAL_START.search(text) and len(words) <= 14 else 0.0,
        "q_explain": 1.0 if _EXPLAIN.search(text) else 0.0,
        "q_task": 1.0 if _TASK.search(text) else 0.0,
        "reasoning_keywords": float(sum(lower.count(k) for k in _REASONING)),
        # commas separating clauses are a strong hint of enumerated sub-tasks
        "multi_step_cues": float(_count(_MULTISTEP, text) + max(0, commas - 1) * 0.5),
        "sentence_count": float(max(1, len(sentences))),
    }


def feature_vector(prompt: str) -> list[float]:
    feats = extract_features(prompt)
    return [feats[name] for name in FEATURE_NAMES]
