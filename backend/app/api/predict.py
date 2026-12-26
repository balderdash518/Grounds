from datetime import datetime
from uuid import uuid4

import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from app.db.mongo import CASES, PREDICTIONS, RUNS, db
from app.ml import features as F
from app.ml.scoring import model, predict_account, prediction_docs
from app.schemas.models import PredictRequest, PredictResponse

router = APIRouter(tags=["prediction"])


def _iso(v):
    return v.isoformat() if hasattr(v, "isoformat") else v


@router.post("/predict", response_model=PredictResponse, summary="Score one account-week",
             description="Returns the calibrated probability that the account sent laundered money in the review "
                         "week, the risk level from the model's thresholds, the likely typology and the five "
                         "largest SHAP contributions.")
def predict(req: PredictRequest):
    m = model()
    if req.features:
        missing = [f for f in F.MODEL_FEATURES if f not in req.features]
        if missing:
            raise HTTPException(422, f"missing features: {missing[:8]}{'...' if len(missing) > 8 else ''}")
        X = pd.DataFrame([{f: req.features[f] for f in F.MODEL_FEATURES}])
        r = m.predict(X)[0]
        doc = {"_id": f"vector-{uuid4().hex[:10]}", "account_id": req.account_id, **r, "summary": {},
               "model_version": m.version, "source": "api-features", "created_at": datetime.utcnow()}
        if req.store:
            db()[PREDICTIONS].insert_one(dict(doc))
    else:
        doc = predict_account(req.account_id, req.as_of, store=req.store)
        if doc is None:
            raise HTTPException(404, f"no payments sent by {req.account_id} in the week containing {req.as_of}")
    return PredictResponse(prediction_id=doc["_id"], account_id=doc.get("account_id"),
                           week_ending=doc.get("week_ending"), window_start=_iso(doc.get("window_start")),
                           thresholds=m.thresholds, model_version=m.version,
                           **{k: doc[k] for k in ("risk_probability", "risk_level", "typology", "top_factors")},
                           summary=doc.get("summary", {}))


@router.get("/weeks", summary="Review weeks that have batch scores")
def weeks():
    rows = db()[PREDICTIONS].aggregate([
        {"$match": {"source": "batch"}},
        {"$group": {"_id": "$week_ending", "week": {"$first": "$week"}, "accounts": {"$sum": 1},
                    "high": {"$sum": {"$cond": [{"$eq": ["$risk_level", "high"]}, 1, 0]}},
                    "medium": {"$sum": {"$cond": [{"$eq": ["$risk_level", "medium"]}, 1, 0]}}}},
        {"$sort": {"_id": -1}}])
    return [{"week_ending": r["_id"], **{k: r[k] for k in ("week", "accounts", "high", "medium")}} for r in rows]


@router.get("/predictions", summary="The review queue for one week")
def predictions(week_ending: str | None = None,
                min_level: str = Query("medium", pattern="^(low|medium|high)$"), limit: int = 200):
    if not week_ending:
        latest = db()[PREDICTIONS].find_one({"source": "batch"}, sort=[("week_ending", -1)])
        if not latest:
            return {"week_ending": None, "items": []}
        week_ending = latest["week_ending"]
    levels = {"low": ["low", "medium", "high"], "medium": ["medium", "high"], "high": ["high"]}[min_level]
    cur = db()[PREDICTIONS].find({"source": "batch", "week_ending": week_ending, "risk_level": {"$in": levels}},
                                 {"features": 0}).sort("risk_probability", -1).limit(limit)
    items = []
    for d in cur:
        d["prediction_id"] = d.pop("_id")
        for k in ("window_start", "window_end", "created_at"):
            d[k] = _iso(d.get(k))
        items.append(d)
    # what the agent did for each account in this week: its latest case, or the outcome of its latest run
    ids = [d["account_id"] for d in items]
    cases = {c["account_id"]: c for c in db()[CASES].find(
        {"account_id": {"$in": ids}, "week_ending": week_ending}, {"_id": 1, "account_id": 1, "status": 1},
        sort=[("created_at", 1)])}
    runs = {r["request"]["account_id"]: r for r in db()[RUNS].find(
        {"request.account_id": {"$in": ids}, "prediction.week_ending": week_ending},
        {"outcome": 1, "request.account_id": 1, "case_id": 1}, sort=[("created_at", 1)])}
    for d in items:
        c, r = cases.get(d["account_id"]), runs.get(d["account_id"])
        d["agent"] = ({"outcome": "case_drafted", "case_id": c["_id"], "status": c["status"]} if c else
                      {"outcome": r["outcome"], "run_id": r["_id"]} if r else {"outcome": "not_run"})
    counts = {lvl: db()[PREDICTIONS].count_documents({"source": "batch", "week_ending": week_ending, "risk_level": lvl})
              for lvl in ("high", "medium", "low")}
    return {"week_ending": week_ending, "counts": counts, "items": items}


@router.get("/overview", summary="Counts for the navigation: latest week, queue size, cases waiting")
def overview():
    latest = db()[PREDICTIONS].find_one({"source": "batch"}, sort=[("week_ending", -1)])
    week = latest["week_ending"] if latest else None
    queue = db()[PREDICTIONS].count_documents({"source": "batch", "week_ending": week,
                                               "risk_level": {"$in": ["medium", "high"]}}) if week else 0
    waiting = list(db()[CASES].find({"status": {"$in": ["awaiting_decision", "needs_review", "info_requested"]}},
                                    {"account_id": 1, "status": 1, "week_ending": 1}).sort("created_at", -1).limit(4))
    return {"latest_week": week, "queue": queue,
            "awaiting": db()[CASES].count_documents({"status": {"$in": ["awaiting_decision", "needs_review"]}}),
            "open_cases": [{"case_id": c["_id"], "account_id": c["account_id"], "status": c["status"]} for c in waiting]}


@router.get("/model/info", summary="Model card: algorithm, metrics, thresholds, score distribution")
def model_info():
    m = model()
    card = dict(m.artefact.get("card", {}))
    card["features"] = [{"name": f, "label": F.FEATURE_LABELS.get(f, f)} for f in m.features]
    return card
