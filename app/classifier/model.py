"""Training, loading and scoring for the complexity classifier.

Model: StandardScaler -> LogisticRegression (multinomial via lbfgs), trained on
data/labeled_prompts.csv and saved to models/classifier.joblib.
"""

from __future__ import annotations

import csv
import threading
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app import config
from app.classifier.features import FEATURE_LABELS, FEATURE_NAMES, extract_features
from app.logging_setup import get_logger, log_event

log = get_logger("classifier")

CLASSES = ["simple", "medium", "complex"]

_lock = threading.Lock()
_bundle: dict[str, Any] | None = None


def load_dataset(path: Path = config.LABELED_CSV) -> tuple[np.ndarray, np.ndarray, list[str]]:
    prompts: list[str] = []
    labels: list[str] = []
    with path.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            prompt = (row.get("prompt") or "").strip()
            label = (row.get("label") or "").strip()
            if prompt and label in CLASSES:
                prompts.append(prompt)
                labels.append(label)
    X = np.array([[extract_features(p)[n] for n in FEATURE_NAMES] for p in prompts], dtype=float)
    y = np.array(labels)
    return X, y, prompts


def build_pipeline() -> Pipeline:
    return Pipeline(
        [
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000, random_state=0)),
        ]
    )


def train(save_path: Path | None = config.MODEL_PATH, cv_accuracy: float | None = None) -> dict[str, Any]:
    X, y, _ = load_dataset()
    pipeline = build_pipeline()
    pipeline.fit(X, y)
    bundle = {
        "pipeline": pipeline,
        "feature_names": FEATURE_NAMES,
        "classes": list(pipeline.classes_),
        "n_samples": len(y),
        "cv_accuracy": cv_accuracy,
        "trained_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sklearn_version": sklearn.__version__,
    }
    if save_path is not None:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(bundle, save_path)
    return bundle


def _load_from_disk() -> dict[str, Any] | None:
    path = config.MODEL_PATH
    if not path.is_file():
        return None
    try:
        bundle = joblib.load(path)
    except Exception as exc:  # noqa: BLE001 - any unpickling failure means "retrain from scratch"
        log_event(log, "classifier.load_failed", error=str(exc))
        return None
    if bundle.get("feature_names") != FEATURE_NAMES or bundle.get("sklearn_version") != sklearn.__version__:
        log_event(log, "classifier.stale", reason="feature set or scikit-learn version changed")
        return None
    return bundle


def get_model() -> dict[str, Any]:
    """Return the loaded model bundle, training one if the file is missing or stale."""
    global _bundle
    with _lock:
        if _bundle is None:
            bundle = _load_from_disk()
            if bundle is None:
                log_event(log, "classifier.training", reason="model file missing or stale")
                try:
                    bundle = train()
                except OSError:
                    bundle = train(save_path=None)
            _bundle = bundle
            log_event(
                log,
                "classifier.ready",
                samples=bundle.get("n_samples"),
                cv_accuracy=bundle.get("cv_accuracy"),
                trained_at=bundle.get("trained_at"),
            )
        return _bundle


def reset_model_cache() -> None:
    global _bundle
    with _lock:
        _bundle = None


def score_prompt(prompt: str) -> dict[str, Any]:
    """Probabilities per class plus per-feature contributions for the predicted class."""
    bundle = get_model()
    pipeline: Pipeline = bundle["pipeline"]
    feats = extract_features(prompt)
    x = np.array([[feats[n] for n in FEATURE_NAMES]], dtype=float)
    proba = pipeline.predict_proba(x)[0]
    classes = list(pipeline.classes_)
    probabilities = {c: float(proba[classes.index(c)]) for c in CLASSES}

    predicted = max(probabilities, key=lambda label: probabilities[label])
    scaled = pipeline.named_steps["scaler"].transform(x)[0]
    coef = pipeline.named_steps["clf"].coef_[classes.index(predicted)]
    contributions = {n: float(coef[i] * scaled[i]) for i, n in enumerate(FEATURE_NAMES)}
    return {
        "predicted": predicted,
        "probabilities": probabilities,
        "features": feats,
        "contributions": contributions,
    }


def top_features(contributions: dict[str, float], features: dict[str, float], k: int = 3) -> list[dict[str, Any]]:
    """The k features that pushed hardest toward the predicted class."""
    ranked = sorted(contributions.items(), key=lambda kv: kv[1], reverse=True)
    positive = [kv for kv in ranked if kv[1] > 0][:k]
    if not positive:
        positive = sorted(contributions.items(), key=lambda kv: abs(kv[1]), reverse=True)[:1]
    return [
        {
            "name": name,
            "label": FEATURE_LABELS[name],
            "value": round(features[name], 3),
            "contribution": round(value, 3),
        }
        for name, value in positive
    ]
