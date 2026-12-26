from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.db.mongo import CASES, db
from app.db.repositories import json_safe
from app.reports.case_pdf import write_case_report
from app.schemas.models import DecisionRequest, FileQuestionRequest

router = APIRouter(tags=["cases"])

STATUS = {"escalate": "escalated", "request_info": "info_requested", "close": "closed"}


def _get(case_id: str) -> dict:
    c = db()[CASES].find_one({"_id": case_id})
    if not c:
        raise HTTPException(404, f"no case {case_id}")
    return c


@router.get("/cases", summary="Saved cases, newest first")
def list_cases(status: str | None = None, limit: int = 100):
    q = {"status": status} if status else {}
    rows = db()[CASES].find(q, {"grounds": 0, "citations": 0, "questions": 0, "removed_citations": 0}) \
        .sort("created_at", -1).limit(limit)
    return [json_safe(r) for r in rows]


@router.get("/cases/{case_id}", summary="One case with grounds, citations, questions and decision")
def get_case(case_id: str):
    return json_safe(_get(case_id))


@router.patch("/cases/{case_id}/decision", summary="Record the analyst's decision")
def decide(case_id: str, req: DecisionRequest):
    _get(case_id)
    decision = {**req.model_dump(), "decided_at": datetime.utcnow()}
    db()[CASES].update_one({"_id": case_id}, {"$set": {"decision": decision, "status": STATUS[req.option],
                                                       "updated_at": datetime.utcnow()},
                                              "$unset": {"report_file": ""}})
    return json_safe(_get(case_id))


@router.post("/cases/{case_id}/questions", summary="File a guidance answer with the case")
def file_question(case_id: str, req: FileQuestionRequest):
    _get(case_id)
    q = {"question": req.question, "asked_by": "analyst", "answer": req.answer, "filed_at": datetime.utcnow()}
    db()[CASES].update_one({"_id": case_id}, {"$push": {"questions": q}, "$set": {"updated_at": datetime.utcnow()},
                                              "$unset": {"report_file": ""}})
    return json_safe(_get(case_id))


@router.post("/cases/{case_id}/report", summary="Create (or re-create) the PDF case report")
def make_report(case_id: str):
    path = write_case_report(_get(case_id))
    db()[CASES].update_one({"_id": case_id}, {"$set": {"report_file": str(path)}})
    return {"case_id": case_id, "report": f"/cases/{case_id}/report.pdf"}


@router.get("/cases/{case_id}/report.pdf", summary="Download the case report")
def get_report(case_id: str):
    c = _get(case_id)
    p = Path(c.get("report_file") or "")
    if not c.get("report_file") or not p.exists():
        p = write_case_report(c)
        db()[CASES].update_one({"_id": case_id}, {"$set": {"report_file": str(p)}})
    return FileResponse(p, media_type="application/pdf", filename=f"{case_id}.pdf")
