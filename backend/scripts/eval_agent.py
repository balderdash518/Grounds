"""Evaluate the investigation agent on eval/agent_scenarios.yaml.

For each scenario the agent runs end to end (real LLM, real tools, real guardrails) and the run is checked
against what a correct run must do: the outcome, that the risk model was called first, which tools were and
were not used, how many verified citations the case kept, and that the saved risk level is the model's.
The API must be running (predict_account_risk calls POST /predict over HTTP).

    python -m scripts.eval_agent [--week 2026-04-19]   # writes eval/results/agent_eval.{json,md}
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import yaml

from app.agent.graph import run_agent
from app.db.mongo import CASES, PREDICTIONS, RUNS, db

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "eval" / "results"


def pick_accounts(week: str) -> dict[str, str]:
    p = db()[PREDICTIONS]
    q = {"source": "batch", "week_ending": week}
    with_case = {c["account_id"] for c in db()[CASES].find({"week_ending": week}, {"account_id": 1})}
    high = [d["account_id"] for d in p.find({**q, "risk_level": "high"}).sort("risk_probability", -1)
            if d["account_id"] not in with_case]
    med = p.find_one({**q, "risk_level": "medium"}, sort=[("risk_probability", -1)])
    low = p.find_one({**q, "risk_level": "low", "summary.n_tx": {"$gte": 3}}, sort=[("risk_probability", 1)])
    return {"high": high[0], "high2": high[1], "medium": med["account_id"] if med else high[2],
            "low": low["account_id"], "none": "C99999999"}


def tools_of(run_id: str) -> list[str]:
    r = db()[RUNS].find_one({"_id": run_id}, {"messages": 1})
    return [c["name"] for m in (r or {}).get("messages", []) for c in m.get("tool_calls", [])]


def check(sc: dict, res: dict, tools: list[str]) -> dict:
    e = sc["expect"]
    want = e["outcome"] if isinstance(e["outcome"], list) else [e["outcome"]]
    outcome = res["outcome"]
    if outcome == "no_case" and "error_handled" in want and not res.get("error"):
        outcome_ok = True
    else:
        outcome_ok = outcome in want
    checks = {"outcome": outcome_ok}
    if "first_tool" in e:
        checks["first_tool"] = bool(tools) and tools[0] == e["first_tool"]
    for t in e.get("tools_required", []):
        checks[f"uses {t}"] = t in tools
    for t in e.get("tools_forbidden", []):
        checks[f"avoids {t}"] = t not in tools
    case = db()[CASES].find_one({"_id": res["case_id"]}) if res.get("case_id") else None
    if e.get("min_citations"):
        checks["citations"] = bool(case) and len(case["citations"]) >= e["min_citations"]
    if case and res.get("prediction"):
        checks["level from model"] = case["prediction"]["risk_level"] == res["prediction"]["risk_level"]
    return {"checks": checks, "passed": all(checks.values()),
            "citations": len(case["citations"]) if case else 0,
            "removed_citations": len(case.get("removed_citations", [])) if case else 0}


def run(week: str | None, only: list[str] | None = None) -> dict:
    week = week or db()[PREDICTIONS].find_one({"source": "batch"}, sort=[("week_ending", -1)])["week_ending"]
    accounts = pick_accounts(week)
    scenarios = yaml.safe_load((HERE / "eval" / "agent_scenarios.yaml").read_text(encoding="utf-8"))
    if only:
        scenarios = [sc for sc in scenarios if sc["id"] in only]
    rows = []
    for sc in scenarios:
        acc = accounts.get(sc.get("pick", ""))
        t0 = time.time()
        res = run_agent(account_id=acc, as_of=week if acc else None, instruction=sc.get("instruction"),
                        request=sc.get("request"), batch_id="eval")
        tools = tools_of(res["run_id"])
        c = check(sc, res, tools)
        providers = sorted({x["provider"] for x in res["llm_calls"]})
        row = {"id": sc["id"], "name": sc["name"], "account": acc, "outcome": res["outcome"], "case_id": res["case_id"],
               "risk_level": (res.get("prediction") or {}).get("risk_level"), "tools": tools,
               "tool_calls": res["tool_calls"], "llm_calls": len(res["llm_calls"]), "providers": providers,
               "guard_rejections": len(res["guard_events"]), "seconds": round(time.time() - t0, 1),
               "reply": res["reply"], **c}
        rows.append(row)
        print(f"{sc['id']} {row['passed']!s:<5} {res['outcome']:<17} {acc or '-':<10} tools={len(tools)} "
              f"cit={row['citations']} guard={row['guard_rejections']} {row['seconds']}s "
              + ", ".join(k for k, v in c["checks"].items() if not v))
    n = len(rows)
    drafted = [r for r in rows if r["case_id"]]
    summary = {
        "week": week, "scenarios": n, "passed": sum(r["passed"] for r in rows),
        "checks_passed": sum(sum(r["checks"].values()) for r in rows),
        "checks_total": sum(len(r["checks"]) for r in rows),
        "cases_drafted": len(drafted),
        "mean_citations_per_case": round(sum(r["citations"] for r in drafted) / len(drafted), 2) if drafted else None,
        "citations_removed_by_guardrail": sum(r["removed_citations"] for r in rows),
        "guard_rejections": sum(r["guard_rejections"] for r in rows),
        "mean_tool_calls": round(sum(r["tool_calls"] for r in rows) / n, 1),
        "mean_llm_calls": round(sum(r["llm_calls"] for r in rows) / n, 1),
        "mean_seconds": round(sum(r["seconds"] for r in rows) / n, 1),
        "providers": sorted({p for r in rows for p in r["providers"]}),
    }
    return {"summary": summary, "rows": rows}


def write(res: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "agent_eval.json").write_text(json.dumps(res, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    s = res["summary"]
    lines = ["# Agent evaluation", "",
             f"Review week ending {s['week']}. {s['passed']} of {s['scenarios']} scenarios passed every check "
             f"({s['checks_passed']} of {s['checks_total']} checks).", "",
             "| Metric | Value |", "|---|---|"] + [f"| {k} | {v} |" for k, v in s.items()]
    lines += ["", "| ID | Scenario | Account | Outcome | Risk | Tool calls | Citations | Guard rejections | s | Passed | Failed checks |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        failed = ", ".join(k for k, v in r["checks"].items() if not v) or "-"
        lines.append(f"| {r['id']} | {r['name']} | {r['account'] or '-'} | {r['outcome']} | {r['risk_level'] or '-'} | "
                     f"{r['tool_calls']} | {r['citations']} | {r['guard_rejections']} | {r['seconds']} | {r['passed']} | {failed} |")
    lines += ["", "## Tool sequences and replies", ""]
    for r in res["rows"]:
        lines.append(f"**{r['id']}. {r['name']}**  ")
        lines.append(f"Tools: {' → '.join(r['tools']) or '(none)'}  ")
        lines.append(f"Reply: {r['reply']}\n")
    (OUT / "agent_eval.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--week")
    ap.add_argument("--only", nargs="*", help="scenario ids to run (results are not written)")
    a = ap.parse_args()
    res = run(a.week, a.only)
    if not a.only:
        write(res)
    print(json.dumps(res["summary"], indent=2))
