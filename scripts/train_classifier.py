"""Train the SwitchOne complexity classifier.

Prints 5-fold cross-validated accuracy and a confusion matrix, then fits on all
rows and saves models/classifier.joblib.

Usage: python scripts/train_classifier.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import StratifiedKFold, cross_val_predict, cross_val_score

from app import APP_NAME, config
from app.classifier.model import CLASSES, build_pipeline, load_dataset, train


def main() -> int:
    X, y, _ = load_dataset()
    counts = {c: int((y == c).sum()) for c in CLASSES}
    print(f"[{APP_NAME}] Training on {len(y)} labelled prompts: {counts}")

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    scores = cross_val_score(build_pipeline(), X, y, cv=cv, scoring="accuracy")
    print(f"[{APP_NAME}] 5-fold cross-validated accuracy: {scores.mean():.3f} (+/- {scores.std():.3f})")
    print(f"[{APP_NAME}] Per-fold: {', '.join(f'{s:.3f}' for s in scores)}")

    predicted = cross_val_predict(build_pipeline(), X, y, cv=cv)
    matrix = confusion_matrix(y, predicted, labels=CLASSES)
    width = max(len(c) for c in CLASSES) + 2
    print(f"[{APP_NAME}] Confusion matrix (rows = true label, columns = predicted):")
    print(" " * width + "".join(c.rjust(width) for c in CLASSES))
    for label, row in zip(CLASSES, matrix, strict=True):
        print(label.ljust(width) + "".join(str(v).rjust(width) for v in row))

    bundle = train(save_path=config.MODEL_PATH, cv_accuracy=float(np.round(scores.mean(), 4)))
    print(f"[{APP_NAME}] Saved model to {config.MODEL_PATH.relative_to(config.ROOT)} "
          f"(scikit-learn {bundle['sklearn_version']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
