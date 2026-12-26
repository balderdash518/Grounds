"""The investigation agent: a LangGraph loop in which the LLM chooses tools and code enforces the guardrails.

    START -> agent (LLM with tools) --tool calls--> tools (run + guard + events) -> agent ... -> END

Every step is reported through `emit` (server-sent events for the interface) and the whole run is stored in
the `agent_runs` collection: request, tool calls, results, LLM calls and outcome.
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Annotated, Any, Callable, Literal, TypedDict

import httpx
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

from app.config import get_settings
from app.db.mongo import CASES, RUNS, db, next_case_id
from app.db.repositories import investigation_evidence, json_safe
from app.llm.client import chat, invoke, text_of
from app.rag.answer import answer as rag_answer
from app.rag.retriever import search
from app.reports.case_pdf import write_case_report

from . import prompts
from .guardrails import MAX_SAVE_ATTEMPTS, check_case

log = logging.getLogger("grounds.agent")
Emit = Callable[[str, dict], None]


# ---------------------------------------------------------------------------------------------------
# Tool schemas shown to the LLM
# ---------------------------------------------------------------------------------------------------
class PredictArgs(BaseModel):
    account_id: str = Field(description="Account id, e.g. C4638")
    as_of: str = Field(description="A date in the review week, YYYY-MM-DD")


class InvestigateArgs(BaseModel):
    account_id: str
    as_of: str = Field(description="A date in the review week, YYYY-MM-DD")
    focus: str | None = Field(None, description="Optional aspect to look at, e.g. 'new payees'")


class SearchArgs(BaseModel):
    query: str = Field(description="What to look for in the AUSTRAC guidance")
    doc: str | None = Field(None, description="Optional file name to search only one document")


class AskArgs(BaseModel):
    question: str = Field(description="A specific question for the AUSTRAC guidance")


class Citation(BaseModel):
    chunk_id: str = Field(description="chunk_id returned by search_aml_guidance")
    quote: str = Field(description="6–30 words copied exactly from that chunk's text")


class Part(BaseModel):
    text: str
    citations: list[Citation] = Field(default_factory=list)


class Grounds(BaseModel):
    who: Part
    what: Part
    when: Part
    where: Part
    why: Part
    how: Part


class SaveArgs(BaseModel):
    grounds: Grounds
    summary: str = Field(description="Two or three sentences for the analyst")
    recommended_action: Literal["escalate", "request_info", "close"] = Field(
        description="Your recommendation; the analyst decides")


class ReportArgs(BaseModel):
    case_id: str


def _schema(name: str, desc: str, args: type[BaseModel]) -> StructuredTool:
    return StructuredTool.from_function(func=lambda **_: None, name=name, description=desc, args_schema=args)


TOOLS = [
    _schema("predict_account_risk", "Score the account's review week with the risk model (calls POST /predict). "
            "Returns probability, level (low/medium/high), likely typology and the top contributing factors.", PredictArgs),
    _schema("investigate_account_activity", "Facts of the review week from the transaction database: transfers "
            "between $5,000 and $10,000, payments of $10,000 or more, new payees, money sent on within 48 hours "
            "of money received, largest payments, channels, and the 8-week history.", InvestigateArgs),
    _schema("search_aml_guidance", "Search the AUSTRAC documents. Returns passages with chunk_id, document, page "
            "and text. Use the chunk_ids and exact quotes as citations.", SearchArgs),
    _schema("ask_guidance", "Ask the AUSTRAC documents one specific question; returns a cited answer that is "
            "filed with the case.", AskArgs),
    _schema("save_investigation_case", "Save the case draft for the analyst (action). Checked by guardrails: "
            "needs a medium/high prediction, all six parts and verified citations.", SaveArgs),
    _schema("generate_case_report", "Create the PDF case report for a saved case (action).", ReportArgs),
]


# ---------------------------------------------------------------------------------------------------
# Run context and state
# ---------------------------------------------------------------------------------------------------
@dataclass
class RunContext:
    run_id: str
    emit: Emit
    account_id: str | None = None
    as_of: str | None = None
    instruction: str | None = None
    prediction: dict | None = None
    evidence: dict | None = None
    retrieved: dict[str, dict] = field(default_factory=dict)
    questions: list[dict] = field(default_factory=list)
    case_id: str | None = None
    save_attempts: int = 0
    steps: list[dict] = field(default_factory=list)
    llm_calls: list[dict] = field(default_factory=list)
    tool_calls: int = 0
    guard_events: list[dict] = field(default_factory=list)
    started: float = field(default_factory=time.time)

    def step(self, title: str, tool: str, status: str, **kw) -> dict:
        if status == "running":
            s = {"n": len(self.steps) + 1, "title": title, "tool": tool, "status": status, **kw}
            self.steps.append(s)
        else:
            s = self.steps[-1]
            s.update({"title": title, "status": status, **kw})
        self.emit("step", {"run_id": self.run_id, **s})
        return s


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]


def _money(x: float) -> str:
    return f"${x:,.0f}"


# ---------------------------------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------------------------------
def t_predict(ctx: RunContext, account_id: str, as_of: str) -> dict:
    ctx.step("Scoring the account", "predict", "running")
    url = f"{get_settings().backend_self_url}/predict"
    r = httpx.post(url, json={"account_id": account_id, "as_of": as_of}, timeout=60)
    if r.status_code != 200:
        ctx.step("Could not score the account", "predict", "done", summary=r.json().get("detail", r.text)[:200])
        return {"error": r.json().get("detail", r.text)}
    p = r.json()
    ctx.prediction = p
    t = p["thresholds"]
    typ = p["typology"]
    lvl = p["risk_level"]
    decided = (f"Below the medium threshold of {t['medium']:.2f}, so it stopped here." if lvl == "low" else
               f"Above the {lvl} threshold of {t[lvl]:.2f}, so it moved on to the activity.")
    ctx.step("Scored the account", "predict", "done",
             summary=f"Risk {p['risk_probability']:.2f} ({lvl}), pattern {typ['label']} {typ['probabilities'][typ['label']]:.2f}.",
             decided=decided,
             prediction={"risk_probability": p["risk_probability"], "risk_level": lvl, "typology": typ,
                         "week_ending": p["week_ending"]})
    return {"prediction_id": p["prediction_id"], "risk_probability": round(p["risk_probability"], 3),
            "risk_level": lvl, "thresholds": t, "typology": typ, "week_ending": p["week_ending"],
            "top_factors": [{"factor": f["label"], "value": f["value"], "pushes": f["direction"]} for f in p["top_factors"]]}


def t_investigate(ctx: RunContext, account_id: str, as_of: str, focus: str | None = None) -> dict:
    ctx.step("Reviewing the week's activity", "investigate", "running")
    ev = investigation_evidence(account_id, date.fromisoformat(as_of))
    ctx.evidence = ev
    if not ev.get("found"):
        ctx.step("No activity found", "investigate", "done", summary=ev.get("message"))
        return ev
    near, new = len(ev["transfers_5k_to_10k"]), len(ev["new_payees"])
    summ = (f"{ev['payments_sent']} payments sent, {_money(ev['money_out'])} out; {near} transfers between "
            f"$5,000 and $10,000; {new} new payees; {len(ev['sent_within_48h_of_money_in'])} payments sent within "
            f"48 hours of money arriving.")
    ctx.step("Reviewed the week's activity", "investigate", "done", summary=summ)
    return ev


def _register(ctx: RunContext, chunks: list[dict]) -> None:
    for c in chunks:
        ctx.retrieved[c["_id"]] = c


def t_search(ctx: RunContext, query: str, doc: str | None = None) -> dict:
    ctx.step(f"Searching guidance: {query}", "search_guidance", "running")
    chunks = search(query, k=4, doc=doc)
    _register(ctx, chunks)
    top = chunks[0] if chunks else None
    ctx.step(f"Checked AUSTRAC guidance: {query}", "search_guidance", "done",
             summary=(f"Best match: {top['doc_title']}, page {top['page_start']} (score {top['score']:.2f})."
                      if top else "No passages found."),
             passages=[{"chunk_id": c["_id"], "doc_title": c["doc_title"], "page": c["page_start"],
                        "score": round(c["score"], 3)} for c in chunks])
    return {"passages": [{"chunk_id": c["_id"], "document": c["doc_title"], "section": c["section"],
                          "page": c["page_start"], "score": round(c["score"], 3), "text": c["text"][:1800]}
                         for c in chunks]}


def t_ask(ctx: RunContext, question: str) -> dict:
    ctx.step(f"Asking the guidance: {question}", "ask_guidance", "running")
    context = None
    if ctx.prediction:
        context = (f"Account {ctx.account_id}, risk {ctx.prediction['risk_level']} "
                   f"({ctx.prediction['risk_probability']:.2f}), likely {ctx.prediction['typology']['label']}.")
        if ctx.evidence and ctx.evidence.get("found"):
            e = ctx.evidence
            context += (f" Review week {e['review_week']['start']} to {e['review_week']['end']}: "
                        f"{e['payments_sent']} payments, {_money(e['money_out'])} out, "
                        f"{len(e['transfers_5k_to_10k'])} transfers $5k–$10k, {len(e['new_payees'])} new payees.")
    chunks = search(question)
    _register(ctx, chunks)
    a = rag_answer(question, context=context, chunks=chunks, calls=ctx.llm_calls)
    ctx.questions.append({"question": question, "asked_by": "agent", "answer": json_safe(a),
                          "filed_at": datetime.utcnow()})
    first = a["sentences"][0]["text"] if a["sentences"] else a["message"]
    ctx.step(f"Asked: {question}", "ask_guidance", "done", summary=first)
    return {"not_covered": a["not_covered"],
            "answer": " ".join(s["text"] for s in a["sentences"]) or a["message"],
            "citations": [{"chunk_id": c["chunk_id"], "document": c["doc_title"], "page": c["page"],
                           "quote": c["quote"]} for c in a["citations"]]}


def t_save(ctx: RunContext, grounds: dict, summary: str, recommended_action: str) -> dict:
    ctx.save_attempts += 1
    ctx.step("Drafting grounds for suspicion", "draft", "running")
    g = check_case({"grounds": grounds}, ctx.prediction, ctx.retrieved)
    n_cit = len(g.citations)
    if not g.ok and ctx.save_attempts < MAX_SAVE_ATTEMPTS:
        ctx.guard_events.append({"attempt": ctx.save_attempts, "problems": g.problems})
        ctx.emit("guard", {"run_id": ctx.run_id, "rule": "save_investigation_case", "problems": g.problems})
        ctx.step("Draft returned for correction", "draft", "done",
                 summary=f"Guardrail check failed: {g.problems[0]}")
        return {"saved": False, "problems": g.problems,
                "instruction": "Fix these problems and call save_investigation_case again."}
    if not ctx.prediction or ctx.prediction["risk_level"] == "low":
        ctx.step("Save refused", "draft", "done", summary=g.problems[0])
        return {"saved": False, "problems": g.problems}

    status = "awaiting_decision" if g.ok else "needs_review"
    ctx.step("Drafted grounds for suspicion", "draft", "done",
             summary=f"Six parts with {n_cit} citation{'s' if n_cit != 1 else ''}, each quote found word for word "
                     f"in its source passage."
                     + (f" {len(g.removed)} citation{'s' if len(g.removed) != 1 else ''} that could not be matched "
                        f"{'were' if len(g.removed) != 1 else 'was'} removed." if g.removed else ""))
    ctx.step("Saving the case", "save_case", "running")
    year = int((ctx.prediction.get("week_ending") or "2026")[:4])
    case_id = next_case_id(year)
    p = ctx.prediction
    ev = ctx.evidence or {}
    case = {
        "_id": case_id, "account_id": ctx.account_id, "week_ending": p.get("week_ending"),
        "review_week": ev.get("review_week"), "status": status,
        "prediction": {k: p[k] for k in ("prediction_id", "risk_probability", "risk_level", "typology",
                                          "top_factors", "thresholds", "model_version")},
        "facts": {k: ev.get(k) for k in ("first_activity_seen", "home_city", "balance_range", "payments_sent",
                                         "money_out", "payments_received", "money_in")},
        "grounds": g.grounds, "citations": g.citations, "removed_citations": g.removed,
        "questions": ctx.questions, "summary": summary.strip(), "recommended_action": recommended_action,
        "instruction": ctx.instruction, "run_id": ctx.run_id, "decision": None,
        "created_at": datetime.utcnow(), "updated_at": datetime.utcnow(),
    }
    db()[CASES].insert_one(case)
    ctx.case_id = case_id
    ctx.step(f"Saved case draft {case_id}", "save_case", "done",
             summary="Waiting for your decision." if status == "awaiting_decision" else
             "Saved for review: some guardrail checks still failed.")
    ctx.emit("case_saved", {"run_id": ctx.run_id, "case_id": case_id, "status": status})
    return {"saved": True, "case_id": case_id, "status": status, "citations_kept": n_cit,
            "citations_removed": len(g.removed)}


def t_report(ctx: RunContext, case_id: str) -> dict:
    ctx.step("Creating the case report", "generate_case_report", "running")
    case = db()[CASES].find_one({"_id": case_id})
    if not case:
        ctx.step("Report not created", "generate_case_report", "done", summary=f"No case {case_id}.")
        return {"error": f"no case {case_id}"}
    path = write_case_report(case)
    db()[CASES].update_one({"_id": case_id}, {"$set": {"report_file": str(path), "updated_at": datetime.utcnow()}})
    ctx.step("Created the case report", "generate_case_report", "done", summary=f"PDF report for {case_id}.")
    return {"report": f"/cases/{case_id}/report.pdf"}


IMPL: dict[str, Callable[..., dict]] = {
    "predict_account_risk": t_predict, "investigate_account_activity": t_investigate,
    "search_aml_guidance": t_search, "ask_guidance": t_ask, "save_investigation_case": t_save,
    "generate_case_report": t_report,
}


# ---------------------------------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------------------------------
def build_graph():
    llm = chat(TOOLS)
    s = get_settings()

    def agent_node(state: State, config) -> dict:
        ctx: RunContext = config["configurable"]["ctx"]
        if ctx.tool_calls >= s.agent_max_steps or time.time() - ctx.started > s.agent_timeout_seconds:
            return {"messages": [AIMessage("Stopped: the step or time limit was reached.")]}
        msg = invoke(llm, state["messages"], ctx.llm_calls, "agent")
        return {"messages": [msg]}

    def tools_node(state: State, config) -> dict:
        ctx: RunContext = config["configurable"]["ctx"]
        last: AIMessage = state["messages"][-1]
        out = []
        for call in last.tool_calls:
            ctx.tool_calls += 1
            fn = IMPL.get(call["name"])
            try:
                result = fn(ctx, **call["args"]) if fn else {"error": f"unknown tool {call['name']}"}
            except Exception as e:  # tool errors go back to the LLM instead of crashing the run
                log.exception("tool %s failed", call["name"])
                result = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
                if ctx.steps and ctx.steps[-1]["status"] == "running":
                    ctx.step(ctx.steps[-1]["title"], ctx.steps[-1]["tool"], "done", summary=result["error"])
            out.append(ToolMessage(json.dumps(json_safe(result), default=str)[:12000], tool_call_id=call["id"],
                                   name=call["name"]))
        return {"messages": out}

    def route(state: State) -> str:
        last = state["messages"][-1]
        return "tools" if isinstance(last, AIMessage) and last.tool_calls else END

    g = StateGraph(State)
    g.add_node("agent", agent_node)
    g.add_node("tools", tools_node)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", route, {"tools": "tools", END: END})
    g.add_edge("tools", "agent")
    return g.compile()


_GRAPH = None


def graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def _serialise(messages: list[AnyMessage]) -> list[dict]:
    out = []
    for m in messages:
        d = {"type": m.type, "content": text_of(m) if m.type == "ai" else (m.content if isinstance(m.content, str) else str(m.content))}
        if isinstance(m, AIMessage) and m.tool_calls:
            d["tool_calls"] = [{"name": c["name"], "args": c["args"]} for c in m.tool_calls]
        if isinstance(m, ToolMessage):
            d["name"] = m.name
            d["content"] = d["content"][:4000]
        out.append(d)
    return out


def run_agent(account_id: str | None = None, as_of: str | None = None, instruction: str | None = None,
              request: str | None = None, emit: Emit | None = None, batch_id: str | None = None) -> dict:
    emit = emit or (lambda *_: None)
    run_id = f"run-{uuid.uuid4().hex[:10]}"
    ctx = RunContext(run_id=run_id, emit=emit, account_id=account_id, as_of=as_of, instruction=instruction)
    task = prompts.account_task(account_id, as_of, instruction) if account_id else prompts.guidance_task(request)
    emit("run_started", {"run_id": run_id, "account_id": account_id, "as_of": as_of})
    messages: list[AnyMessage] = [SystemMessage(prompts.SYSTEM), HumanMessage(task)]
    error = None
    final: list[AnyMessage] = messages
    try:
        res = graph().invoke({"messages": messages},
                             config={"configurable": {"ctx": ctx}, "recursion_limit": 2 * get_settings().agent_max_steps + 6})
        final = res["messages"]
    except Exception as e:
        log.exception("agent run failed")
        error = f"{type(e).__name__}: {str(e)[:300]}"
    reply = text_of(final[-1]) if final and final[-1].type == "ai" else ""
    lvl = (ctx.prediction or {}).get("risk_level")
    outcome = ("error" if error else "case_drafted" if ctx.case_id else
               "stopped_low_risk" if lvl == "low" else "answered" if not account_id else "no_case")
    record = {
        "_id": run_id, "batch_id": batch_id, "request": {"account_id": account_id, "as_of": as_of,
                                                         "instruction": instruction, "request": request},
        "outcome": outcome, "case_id": ctx.case_id, "reply": reply, "error": error,
        "prediction": ctx.prediction, "steps": ctx.steps, "guard_events": ctx.guard_events,
        "questions": ctx.questions, "tool_calls": ctx.tool_calls, "llm_calls": ctx.llm_calls,
        "messages": _serialise(final), "seconds": round(time.time() - ctx.started, 1),
        "created_at": datetime.utcnow(),
    }
    db()[RUNS].insert_one(json_safe(record) | {"created_at": record["created_at"]})
    if ctx.case_id:
        db()[CASES].update_one({"_id": ctx.case_id}, {"$set": {"agent_reply": reply}})
    summary = {k: record[k] for k in ("outcome", "case_id", "reply", "error", "tool_calls", "seconds")}
    emit("run_finished", {"run_id": run_id, "account_id": account_id, **summary,
                          "llm_calls": len(ctx.llm_calls), "risk_level": lvl})
    return {"run_id": run_id, **summary, "steps": ctx.steps, "prediction": ctx.prediction,
            "llm_calls": ctx.llm_calls, "guard_events": ctx.guard_events}
