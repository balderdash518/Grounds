"""The saved risk model and how the API uses it."""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .features import FEATURE_LABELS

TYPOLOGIES = ("structuring", "layering", "integration")


@dataclass
class RiskModel:
    artefact: dict

    @classmethod
    def load(cls, path: str | Path) -> "RiskModel":
        return cls(joblib.load(path))

    # --- metadata ---------------------------------------------------------------------------
    @property
    def version(self) -> str:
        return self.artefact["model_version"]

    @property
    def features(self) -> list[str]:
        return self.artefact["features"]

    @property
    def thresholds(self) -> dict[str, float]:
        return self.artefact["thresholds"]

    def level(self, p: float) -> str:
        t = self.thresholds
        return "high" if p >= t["high"] else "medium" if p >= t["medium"] else "low"

    # --- scoring ----------------------------------------------------------------------------
    def raw_score(self, X: pd.DataFrame) -> np.ndarray:
        return self.artefact["risk_model"].predict_proba(X[self.features])[:, 1]

    def probability(self, X: pd.DataFrame) -> np.ndarray:
        """Calibrated probability that the account-week contains laundering."""
        return np.clip(self.artefact["calibrator"].predict(self.raw_score(X)), 0.0, 1.0)

    def typology(self, X: pd.DataFrame) -> list[dict[str, float]]:
        m = self.artefact["typology_model"]
        P = m.predict_proba(X[self.artefact["typology_features"]])
        return [dict(zip(m.classes_, map(float, row))) for row in P]

    @cached_property
    def _explainer(self):
        import shap
        return shap.TreeExplainer(self.artefact["risk_model"])

    def top_factors(self, X: pd.DataFrame, k: int = 5) -> list[list[dict]]:
        sv = self._explainer.shap_values(X[self.features])
        sv = sv[1] if isinstance(sv, list) else sv
        out = []
        for i in range(len(X)):
            order = np.argsort(-np.abs(sv[i]))[:k]
            out.append([{
                "feature": self.features[j],
                "label": FEATURE_LABELS.get(self.features[j], self.features[j]),
                "value": float(X.iloc[i][self.features[j]]),
                "contribution": float(sv[i][j]),
                "direction": "up" if sv[i][j] > 0 else "down",
            } for j in order])
        return out

    def predict(self, X: pd.DataFrame, explain: bool = True) -> list[dict]:
        probs = self.probability(X)
        typ = self.typology(X)
        factors = self.top_factors(X) if explain else [[] for _ in range(len(X))]
        res = []
        for p, t, f in zip(probs, typ, factors):
            label = max(t, key=t.get)
            res.append({
                "risk_probability": float(p),
                "risk_level": self.level(float(p)),
                "typology": {"label": label, "probabilities": t},
                "top_factors": f,
            })
        return res
