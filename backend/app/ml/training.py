"""Evaluation protocol shared by the notebook: time-based folds, metrics, thresholds, bootstrap."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, f1_score, precision_recall_curve, precision_score,
                             recall_score, roc_auc_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

TRAIN_WEEKS = range(4, 19)     # W04–W18
GAP_WEEKS = range(19, 21)      # W19–W20, dropped
TEST_WEEKS = range(21, 27)     # W21–W26, used once

# Expanding-window folds inside the training weeks, one week left out before each validation block.
CV_FOLDS: list[tuple[range, range]] = [
    (range(4, 11), range(12, 14)),
    (range(4, 13), range(14, 16)),
    (range(4, 15), range(16, 19)),
]


def fold_masks(weeks: pd.Series):
    for tr, va in CV_FOLDS:
        yield weeks.isin(list(tr)).to_numpy(), weeks.isin(list(va)).to_numpy()


@dataclass
class CVResult:
    pr_auc: list[float]
    roc_auc: list[float]
    oof: np.ndarray            # out-of-fold scores (NaN outside validation blocks)

    @property
    def summary(self) -> dict:
        return {"PR-AUC mean": np.mean(self.pr_auc), "PR-AUC std": np.std(self.pr_auc),
                "ROC-AUC mean": np.mean(self.roc_auc), "ROC-AUC std": np.std(self.roc_auc)}


def cross_validate(model, X: pd.DataFrame, y: np.ndarray, weeks: pd.Series,
                   fit_kwargs: Callable[[np.ndarray], dict] | None = None) -> CVResult:
    oof = np.full(len(y), np.nan)
    prs, rocs = [], []
    for tr, va in fold_masks(weeks):
        m = clone(model)
        m.fit(X[tr], y[tr], **(fit_kwargs(tr) if fit_kwargs else {}))
        p = m.predict_proba(X[va])[:, 1]
        oof[va] = p
        prs.append(average_precision_score(y[va], p))
        rocs.append(roc_auc_score(y[va], p))
    return CVResult(prs, rocs, oof)


def log1p_clip(a):
    """log(1 + x) for non-negative, right-skewed counts and amounts (module-level so it pickles)."""
    return np.log1p(np.clip(a, 0, None))


def log_scale_lr(features: list[str], C: float = 1.0, penalty: str = "l2") -> Pipeline:
    """Logistic regression with log1p on the (non-negative, skewed) features, then standard scaling."""
    pre = ColumnTransformer([("log", Pipeline([
        ("log1p", FunctionTransformer(log1p_clip, feature_names_out="one-to-one")),
        ("scale", StandardScaler()),
    ]), features)])
    lr = LogisticRegression(C=C, penalty=penalty, class_weight="balanced", max_iter=2000,
                            solver="saga" if penalty == "l1" else "lbfgs")
    return Pipeline([("pre", pre), ("lr", lr)])


def threshold_for_precision(y: np.ndarray, p: np.ndarray, target: float) -> float:
    prec, rec, thr = precision_recall_curve(y, p)
    ok = np.where(prec[:-1] >= target)[0]
    return float(thr[ok[0]]) if len(ok) else float(thr[-1])


def threshold_for_recall(y: np.ndarray, p: np.ndarray, target: float) -> float:
    prec, rec, thr = precision_recall_curve(y, p)
    ok = np.where(rec[:-1] >= target)[0]
    return float(thr[ok[-1]]) if len(ok) else float(thr[0])


def recall_at_precision(y: np.ndarray, p: np.ndarray, target: float = 0.5) -> float:
    prec, rec, _ = precision_recall_curve(y, p)
    ok = prec >= target
    return float(rec[ok].max()) if ok.any() else 0.0


def metrics_at(y: np.ndarray, p: np.ndarray, threshold: float, n_weeks: int) -> dict:
    yhat = (p >= threshold).astype(int)
    return {
        "PR-AUC": average_precision_score(y, p),
        "ROC-AUC": roc_auc_score(y, p),
        "Recall@P≥0.5": recall_at_precision(y, p, 0.5),
        "Precision": precision_score(y, yhat, zero_division=0),
        "Recall": recall_score(y, yhat),
        "F1": f1_score(y, yhat),
        "Alerts per week": yhat.sum() / n_weeks,
    }


def bootstrap_ci(y: np.ndarray, p: np.ndarray, metric=average_precision_score, n: int = 1000,
                 seed: int = 0) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    vals = []
    idx = np.arange(len(y))
    for _ in range(n):
        s = rng.choice(idx, len(idx), replace=True)
        if y[s].sum() == 0:
            continue
        vals.append(metric(y[s], p[s]))
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))
