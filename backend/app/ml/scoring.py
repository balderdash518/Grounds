"""Turning features into stored predictions, for one account (API) or every account in a week (batch)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache

import pandas as pd
import polars as pl

from app.config import get_settings
from app.db.mongo import PREDICTIONS, TRANSACTIONS, db

from . import features as F
from .model import RiskModel

SUMMARY = ["n_tx", "n_transfer", "n_near_threshold", "n_over_threshold", "out_sum", "in_sum", "n_unique_dest",
           "share_new_dest", "share_out_48h_after_in", "active_days"]


@lru_cache
def model() -> RiskModel:
    return RiskModel.load(get_settings().model_file)


def account_transactions(account_id: str, end: datetime) -> pl.DataFrame:
    """The account's outgoing payments over the window plus history, and its incoming payments in the window."""
    start = end - timedelta(days=F.WINDOW_DAYS)
    hist = end - timedelta(days=F.WINDOW_DAYS + F.PRIOR_DAYS)
    q = {"$or": [{"orig": account_id, "ts": {"$gte": hist, "$lt": end}},
                 {"dest": account_id, "ts": {"$gte": start, "$lt": end}}]}
    rows = list(db()[TRANSACTIONS].find(q, {"_id": 0}))
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame(rows, infer_schema_length=None)


def summary_of(row: dict) -> dict:
    s = {k: float(row[k]) for k in SUMMARY if k in row}
    if "share_new_dest" in s and "n_unique_dest" in s:
        s["n_new_payees"] = round(s["share_new_dest"] * s["n_unique_dest"])
    return s


def prediction_docs(feats: pd.DataFrame, explain_levels=("medium", "high"), source: str = "batch") -> list[dict]:
    """Score a feature table; SHAP factors are computed only for the levels in `explain_levels`."""
    m = model()
    base = m.predict(feats, explain=False)
    need = [i for i, r in enumerate(base) if r["risk_level"] in explain_levels]
    if need:
        factors = m.top_factors(feats.iloc[need])
        for i, f in zip(need, factors):
            base[i]["top_factors"] = f
    docs = []
    for (_, row), r in zip(feats.iterrows(), base):
        end = pd.Timestamp(row["window_end"]).to_pydatetime()
        week = F.week_of(end - timedelta(days=1))
        docs.append({
            # batch scores and on-demand (API) scores are kept apart, so an API call never replaces the queue entry
            "_id": f"{row['account_id']}-W{week:02d}" + ("" if source == "batch" else f"-{source}"),
            "account_id": row["account_id"], "week": week,
            "window_start": pd.Timestamp(row["window_start"]).to_pydatetime(), "window_end": end,
            "week_ending": (end - timedelta(days=1)).date().isoformat(),
            **r, "summary": summary_of(row), "model_version": m.version, "source": source,
            "created_at": datetime.utcnow(),
        })
    return docs


def predict_account(account_id: str, as_of: date, store: bool = True) -> dict | None:
    end = F.snapshot_for_date(as_of)
    tx = account_transactions(account_id, end)
    if tx.height == 0:
        return None
    feats = F.compute_features(tx, end, accounts=[account_id])
    if feats.height == 0:
        return None
    doc = prediction_docs(feats.to_pandas(), explain_levels=("low", "medium", "high"), source="api")[0]
    doc["features"] = {k: float(feats[k][0]) for k in F.MODEL_FEATURES}
    if store:
        db()[PREDICTIONS].replace_one({"_id": doc["_id"]}, {k: v for k, v in doc.items() if k != "features"},
                                      upsert=True)
    return doc
