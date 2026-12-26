"""Agent endpoints. /agent runs and returns the result; /agent/stream sends each step as a server-sent event.

Accounts in one request are investigated one after another (a batch), each in its own agent run.
"""
import asyncio
import json
import queue
import threading
import uuid

from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

from app.agent.graph import run_agent
from app.db.mongo import RUNS, db
from app.db.repositories import json_safe
from app.schemas.models import AgentRequest

router = APIRouter(tags=["agent"])

_DONE = object()


def _run_batch(req: AgentRequest, emit) -> list[dict]:
    batch_id = f"batch-{uuid.uuid4().hex[:8]}"
    results = []
    if req.account_ids:
        emit("batch_started", {"batch_id": batch_id, "accounts": req.account_ids})
        for i, acc in enumerate(req.account_ids, 1):
            emit("account_started", {"batch_id": batch_id, "account_id": acc, "index": i, "of": len(req.account_ids)})
            results.append(run_agent(account_id=acc.strip(), as_of=req.as_of.isoformat(), instruction=req.instruction,
                                     emit=emit, batch_id=batch_id))
    else:
        results.append(run_agent(request=req.request, emit=emit, batch_id=batch_id))
    emit("batch_finished", {"batch_id": batch_id, "runs": [
        {k: r.get(k) for k in ("run_id", "outcome", "case_id", "seconds")} for r in results]})
    return results


@router.post("/agent", summary="Run the investigation agent and wait for the result")
def agent(req: AgentRequest):
    results = _run_batch(req, lambda *_: None)
    return json_safe({"runs": results})


@router.post("/agent/stream", summary="Run the agent and stream its steps (server-sent events)",
             description="Events: batch_started, account_started, run_started, step, guard, case_saved, "
                         "run_finished, batch_finished, error.")
async def agent_stream(req: AgentRequest):
    q: queue.Queue = queue.Queue()

    def emit(event: str, data: dict):
        q.put((event, data))

    def work():
        try:
            _run_batch(req, emit)
        except Exception as e:  # pragma: no cover - reported to the client
            q.put(("error", {"message": f"{type(e).__name__}: {str(e)[:300]}"}))
        finally:
            q.put(_DONE)

    threading.Thread(target=work, daemon=True).start()

    async def events():
        while True:
            item = await asyncio.to_thread(q.get)
            if item is _DONE:
                break
            event, data = item
            yield {"event": event, "data": json.dumps(json_safe(data), default=str)}

    return EventSourceResponse(events(), ping=15)


@router.get("/agent/runs", summary="Recent agent runs")
def runs(limit: int = 30):
    rows = db()[RUNS].find({}, {"messages": 0, "steps": 0}).sort("created_at", -1).limit(limit)
    return [json_safe(r) for r in rows]


@router.get("/agent/runs/{run_id}", summary="One agent run with its steps, tool calls and LLM calls")
def run(run_id: str):
    r = db()[RUNS].find_one({"_id": run_id})
    if not r:
        raise HTTPException(404, "not found")
    return json_safe(r)
