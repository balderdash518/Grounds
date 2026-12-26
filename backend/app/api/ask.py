from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException

from app.db.mongo import CASES, QUESTIONS, db
from app.db.repositories import json_safe
from app.rag.answer import answer
from app.schemas.models import AskRequest

router = APIRouter(tags=["guidance"])


def case_context(case: dict) -> str:
    p = case.get("prediction", {})
    f = case.get("facts", {})
    w = case.get("review_week") or {}
    return (f"Case {case['_id']}: account {case['account_id']}, review week {w.get('start')} to {w.get('end')}. "
            f"Model risk {p.get('risk_probability', 0):.2f} ({p.get('risk_level')}), likely pattern "
            f"{(p.get('typology') or {}).get('label')}. {f.get('payments_sent')} payments sent totalling "
            f"${(f.get('money_out') or 0):,.0f}. Summary: {case.get('summary', '')}")


@router.post("/ask", summary="Ask the AUSTRAC documents a question",
             description="Retrieves passages with MongoDB vector search, writes an answer whose every sentence "
                         "carries an exact quote, checks each quote against its passage and removes any that "
                         "fail. Refuses when no passage is close enough to the question.")
def ask(req: AskRequest):
    context = None
    if req.case_id:
        case = db()[CASES].find_one({"_id": req.case_id})
        if not case:
            raise HTTPException(404, f"no case {req.case_id}")
        context = case_context(case)
    a = answer(req.question, context=context, doc=req.doc)
    a = json_safe(a)
    a["answer_id"] = f"q-{uuid4().hex[:10]}"
    db()[QUESTIONS].insert_one({"_id": a["answer_id"], **a, "case_id": req.case_id, "created_at": datetime.utcnow()})
    return a


@router.get("/questions", summary="Recently asked guidance questions")
def recent_questions(limit: int = 20):
    rows = db()[QUESTIONS].find({}, {"question": 1, "not_covered": 1, "case_id": 1, "created_at": 1}) \
        .sort("created_at", -1).limit(limit)
    return [json_safe(r) for r in rows]


@router.get("/questions/{answer_id}", summary="One stored answer")
def get_question(answer_id: str):
    r = db()[QUESTIONS].find_one({"_id": answer_id})
    if not r:
        raise HTTPException(404, "not found")
    return json_safe(r)
