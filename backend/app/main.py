"""Grounds API: risk prediction, cited AUSTRAC guidance, the investigation agent and case records."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import accounts, agent, ask, cases, documents, predict
from app.config import get_settings
from app.db.mongo import CASES, CHUNKS, PREDICTIONS, TRANSACTIONS, db, ensure_indexes

s = get_settings()
logging.basicConfig(level=s.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        ensure_indexes()
    except Exception as e:  # the API still starts; /health reports the problem
        logging.getLogger("grounds").warning("could not create indexes: %s", e)
    yield


app = FastAPI(
    title="Grounds API",
    version="1.0.0",
    description="Evidence-grounded AML investigation and SMR decision support. Scores account-weeks for "
                "money-laundering risk, answers questions from AUSTRAC guidance with verified quotes, and runs "
                "an agent that drafts cited grounds for suspicion for an analyst to decide on.",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in s.cors_origins.split(",") if o.strip()],
                   allow_methods=["*"], allow_headers=["*"])

for r in (predict, ask, agent, cases, accounts, documents):
    app.include_router(r.router)


@app.get("/health", tags=["health"], summary="Service status")
def health():
    out = {"status": "ok", "llm_configured": bool(s.gemini_api_key), "fallback_configured": bool(s.openrouter_api_key),
           "model_file": s.model_file.exists()}
    try:
        d = db()
        d.command("ping")
        out["mongo"] = "ok"
        out["counts"] = {c: d[c].estimated_document_count() for c in (TRANSACTIONS, PREDICTIONS, CHUNKS, CASES)}
    except Exception as e:
        out["status"] = "degraded"
        out["mongo"] = f"error: {type(e).__name__}"
    return out
