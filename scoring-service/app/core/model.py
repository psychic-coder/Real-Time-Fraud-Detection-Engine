"""Pure River online-learning core. No FastAPI / Redis imports."""
from __future__ import annotations

import threading
from typing import Any

from river import compose, linear_model, preprocessing


class OnlineFraudModel:
    def __init__(self) -> None:
        self._pipeline = compose.Pipeline(
            preprocessing.StandardScaler(),
            linear_model.LogisticRegression(),
        )
        # Lock guards concurrent access from /score and the consumer task.
        self._lock = threading.Lock()

    def predict_proba_one(self, features: dict[str, float]) -> float:
        with self._lock:
            proba = self._pipeline.predict_proba_one(features)
        # River returns {} before any learning, else {False: p0, True: p1}.
        score = proba.get(True, proba.get(1, 0.0))
        return min(1.0, max(0.0, float(score)))

    def learn_one(self, features: dict[str, float], label: Any) -> None:
        y = bool(int(label)) if label not in (None, "") else False
        with self._lock:
            self._pipeline.learn_one(features, y)
