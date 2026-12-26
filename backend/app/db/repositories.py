"""Queries over stored transactions used by the interface (activity strip) and the agent (evidence)."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta

from app.db.mongo import TRANSACTIONS, db
from app.ml import features as F


def _rows(q: dict) -> list[dict]:
    return list(db()[TRANSACTIONS].find(q, {"_id": 0}).sort("ts", 1))


def account_activity(account_id: str, as_of: date, days: int = 28) -> dict:
    """Money in and out over `days` days up to the end of the review week, for the activity strip."""
    end = F.snapshot_for_date(as_of)
    start = end - timedelta(days=days)
    review_start = end - timedelta(days=F.WINDOW_DAYS)
    prior_dests = {r["dest"] for r in db()[TRANSACTIONS].find(
        {"orig": account_id, "ts": {"$gte": review_start - timedelta(days=F.PRIOR_DAYS), "$lt": review_start}},
        {"dest": 1})}
    txs = []
    for r in _rows({"$or": [{"orig": account_id}, {"dest": account_id}], "ts": {"$gte": start, "$lt": end}}):
        out = r["orig"] == account_id
        txs.append({
            "tx_id": r["tx_id"], "ts": r["ts"].isoformat(), "direction": "out" if out else "in",
            "amount": round(r["amount"], 2), "type": r["type"], "counterparty": r["dest"] if out else r["orig"],
            "near_threshold": out and r["type"] == "TRANSFER" and F.NEAR_LOW <= r["amount"] < F.THRESHOLD,
            "new_payee": out and r["ts"] >= review_start and r["dest"] not in prior_dests,
            "in_review_week": r["ts"] >= review_start,
        })
    return {"account_id": account_id, "start": start.isoformat(), "end": end.isoformat(),
            "review_start": review_start.isoformat(), "threshold": F.THRESHOLD, "near_low": F.NEAR_LOW,
            "transactions": txs}


def investigation_evidence(account_id: str, as_of: date) -> dict:
    """Facts the agent uses to write the grounds: what happened in the review week, against the account's history."""
    end = F.snapshot_for_date(as_of)
    start = end - timedelta(days=F.WINDOW_DAYS)
    hist_start = start - timedelta(days=F.PRIOR_DAYS)
    out = _rows({"orig": account_id, "ts": {"$gte": start, "$lt": end}})
    hist = _rows({"orig": account_id, "ts": {"$gte": hist_start, "$lt": start}})
    inc = _rows({"dest": account_id, "ts": {"$gte": start, "$lt": end}})
    if not out:
        return {"account_id": account_id, "found": False,
                "message": f"No payments sent by {account_id} in the week {start.date()} to {(end - timedelta(days=1)).date()}."}

    seen = {r["dest"] for r in hist}
    first_seen = min((r["ts"] for r in hist + out), default=start)

    def tx(r):
        return {"tx_id": r["tx_id"], "date": r["ts"].strftime("%d %b %Y %H:%M"), "amount": round(r["amount"], 2),
                "type": r["type"], "payee": r["dest"], "new_payee": r["dest"] not in seen,
                "method": r.get("payment_method"), "device": f"{r.get('device_type')} {r.get('device_os')}",
                "city": r.get("city"), "category": r.get("category")}

    near = [tx(r) for r in out if r["type"] == "TRANSFER" and F.NEAR_LOW <= r["amount"] < F.THRESHOLD]
    over = [tx(r) for r in out if r["amount"] >= F.THRESHOLD]
    largest = [tx(r) for r in sorted(out, key=lambda r: -r["amount"])[:5]]
    new_payees = sorted({r["dest"] for r in out if r["dest"] not in seen})
    # pass-through: payments sent within 48 h of receiving money
    in_times = sorted(r["ts"] for r in inc)
    passthrough = []
    for r in out:
        prev = [t for t in in_times if t <= r["ts"]]
        if prev and (r["ts"] - prev[-1]) <= timedelta(hours=48):
            passthrough.append({**tx(r), "hours_after_money_in": round((r["ts"] - prev[-1]).total_seconds() / 3600, 1)})
    hist_mean = sum(r["amount"] for r in hist) / len(hist) if hist else None
    out_sum = sum(r["amount"] for r in out)
    by_day = Counter(r["ts"].date() for r in out if r["type"] == "TRANSFER")
    return {
        "account_id": account_id, "found": True,
        "review_week": {"start": start.date().isoformat(), "end": (end - timedelta(days=1)).date().isoformat()},
        "first_activity_seen": first_seen.date().isoformat(),
        "home_city": Counter(r.get("city") for r in hist + out).most_common(1)[0][0],
        "balance_range": [round(min(r["old_balance"] for r in out), 2), round(max(r["old_balance"] for r in out), 2)],
        "payments_sent": len(out), "money_out": round(out_sum, 2),
        "payments_received": len(inc), "money_in": round(sum(r["amount"] for r in inc), 2),
        "history_8_weeks": {"payments": len(hist), "average_payment": round(hist_mean, 2) if hist_mean else None},
        "transfers_5k_to_10k": near, "payments_10k_or_more": over, "largest_payments": largest,
        "new_payees": new_payees, "payees_total": len({r["dest"] for r in out}),
        "days_with_two_or_more_transfers": sorted(d.isoformat() for d, n in by_day.items() if n >= 2),
        "sent_within_48h_of_money_in": passthrough[:10],
        "channels": dict(Counter(r.get("payment_method") for r in out)),
        "categories": dict(Counter(str(r.get("category")) for r in out)),
    }


def json_safe(d):
    if isinstance(d, dict):
        return {k: json_safe(v) for k, v in d.items()}
    if isinstance(d, list):
        return [json_safe(v) for v in d]
    if isinstance(d, (datetime, date)):
        return d.isoformat()
    return d
