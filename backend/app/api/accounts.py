from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Query

from pydantic import BaseModel, Field

from app.db.mongo import PREDICTIONS, TRANSACTIONS, db
from app.db.repositories import account_activity, investigation_evidence, json_safe
from app.ml import features as F

router = APIRouter(tags=["accounts"])


@router.get("/accounts/{account_id}/activity", summary="Money in and out before and during the review week")
def activity(account_id: str, as_of: date, days: int = Query(28, ge=7, le=63)):
    return account_activity(account_id, as_of, days)


@router.get("/accounts/{account_id}/evidence", summary="Facts of the review week used by the agent")
def evidence(account_id: str, as_of: date):
    ev = investigation_evidence(account_id, as_of)
    if not ev.get("found"):
        raise HTTPException(404, ev.get("message"))
    return json_safe(ev)


@router.get("/accounts/{account_id}/predictions", summary="Stored predictions for the account")
def account_predictions(account_id: str, limit: int = 20):
    rows = db()[PREDICTIONS].find({"account_id": account_id}, {"features": 0}).sort("week_ending", -1).limit(limit)
    return [json_safe(r) for r in rows]


class ActivityBatch(BaseModel):
    account_ids: list[str] = Field(..., max_length=300)
    as_of: date
    days: int = Field(28, ge=7, le=63)


@router.post("/accounts/activity", summary="Compact activity for many accounts (the queue's small strips)",
             description="For each account: [day offset, amount, direction (1 out, -1 in), kind] where kind is "
                         "'n' for a transfer of $5,000 to $9,999.99, 'b' for $10,000 or more and 'e' otherwise.")
def activity_batch(req: ActivityBatch):
    end = F.snapshot_for_date(req.as_of)
    start = end - timedelta(days=req.days)
    ids = set(req.account_ids)
    out: dict[str, list] = {a: [] for a in ids}
    cur = db()[TRANSACTIONS].find({"$or": [{"orig": {"$in": list(ids)}}, {"dest": {"$in": list(ids)}}],
                                   "ts": {"$gte": start, "$lt": end}},
                                  {"_id": 0, "orig": 1, "dest": 1, "ts": 1, "amount": 1, "type": 1})
    for r in cur:
        a = r["amount"]
        kind = "b" if a >= F.THRESHOLD else "n" if r["type"] == "TRANSFER" and a >= F.NEAR_LOW else "e"
        d = round((r["ts"] - start).total_seconds() / 86400, 3)
        if r["orig"] in ids:
            out[r["orig"]].append([d, round(a, 2), 1, kind])
        if r["dest"] in ids:
            out[r["dest"]].append([d, round(a, 2), -1, "b" if a >= F.THRESHOLD else "e"])
    return {"start": start.isoformat(), "end": end.isoformat(), "days": req.days,
            "review_start_day": req.days - F.WINDOW_DAYS, "accounts": out}
