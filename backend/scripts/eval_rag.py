"""Evaluate the cited-answer pipeline on eval/rag_questions.yaml.

Measures, per question and overall:
  retrieval  - hit@k: an expected document is among the retrieved passages; reciprocal rank of the first one
  answer     - required phrases present; the answer is refused only when it should be
  grounding  - citations kept vs removed by quote verification; cited documents are expected ones
  cost       - seconds and LLM provider
It also prints the top retrieval score of every question so RAG_MIN_SCORE can be set between the in-scope
and out-of-scope questions.

    python -m scripts.eval_rag                # writes eval/results/rag_eval.{json,md}
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import yaml

from app.config import get_settings
from app.rag.answer import answer
from app.rag.retriever import search

HERE = Path(__file__).resolve().parents[1]
QUESTIONS = HERE / "eval" / "rag_questions.yaml"
OUT = HERE / "eval" / "results"


def phrases_ok(text: str, groups: list[list[str]]) -> tuple[int, int]:
    t = text.lower().replace("’", "'")
    hit = sum(any(p.lower() in t for p in g) for g in groups)
    return hit, len(groups)


def run() -> dict:
    s = get_settings()
    qs = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    rows = []
    for q in qs:
        t0 = time.time()
        chunks = search(q["question"])
        files = [c["file"] for c in chunks]
        exp = set(q.get("expected_files") or [])
        rank = next((i + 1 for i, f in enumerate(files) if f in exp), None)
        a = answer(q["question"], context=q.get("context"), chunks=chunks)
        text = " ".join(x["text"] for x in a["sentences"])
        refused = a["not_covered"]
        should_refuse = bool(q.get("expect_refusal"))
        row = {"id": q["id"], "category": q["category"], "question": q["question"],
               "top_score": round(max((c["score"] for c in chunks), default=0), 4),
               "refused": refused, "refusal_correct": refused == should_refuse,
               "seconds": round(time.time() - t0, 2),
               "provider": (a["llm_calls"][-1]["provider"] if a["llm_calls"] else None), "answer": text}
        if not should_refuse:
            hit, n = phrases_ok(text, q.get("must_include") or [])
            cited_files = [c["file"] for c in a["citations"]]
            row.update({
                "hit_at_k": rank is not None, "reciprocal_rank": round(1 / rank, 3) if rank else 0.0,
                "phrases": f"{hit}/{n}", "phrase_recall": round(hit / n, 3) if n else 1.0,
                "citations_kept": a.get("verification", {}).get("kept_citations", 0),
                "citations_removed": a.get("verification", {}).get("rejected_citations", 0),
                "cited_expected_doc": bool(cited_files) and all(f in exp for f in cited_files),
                "correct": (not refused) and hit == n,
            })
        else:
            row["correct"] = refused
        rows.append(row)
        print(f"{q['id']} {q['category']:<12} top={row['top_score']:.3f} refused={refused!s:<5} "
              f"correct={row['correct']!s:<5} {row.get('phrases', '')} {row['seconds']}s")
        time.sleep(2)   # stay inside the free-tier request rate

    ins = [r for r in rows if r["category"] != "out_of_scope"]
    outs = [r for r in rows if r["category"] == "out_of_scope"]
    kept = sum(r["citations_kept"] for r in ins)
    removed = sum(r["citations_removed"] for r in ins)
    summary = {
        "questions": len(rows), "in_scope": len(ins), "out_of_scope": len(outs),
        "rag_min_score": s.rag_min_score, "top_k": s.rag_top_k, "llm": s.gemini_chat_model,
        "hit_at_k": round(sum(r["hit_at_k"] for r in ins) / len(ins), 3),
        "mrr": round(sum(r["reciprocal_rank"] for r in ins) / len(ins), 3),
        "answer_correct": round(sum(r["correct"] for r in ins) / len(ins), 3),
        "phrase_recall": round(sum(r["phrase_recall"] for r in ins) / len(ins), 3),
        "refusal_correct": round(sum(r["refusal_correct"] for r in rows) / len(rows), 3),
        "false_refusals": sum(r["refused"] for r in ins),
        "citations_kept": kept, "citations_removed": removed,
        "citation_precision": round(kept / (kept + removed), 3) if kept + removed else None,
        "cited_expected_doc": round(sum(r["cited_expected_doc"] for r in ins) / len(ins), 3),
        "mean_seconds": round(sum(r["seconds"] for r in rows) / len(rows), 2),
        "score_in_scope_min": min(r["top_score"] for r in ins),
        "score_out_of_scope_max": max((r["top_score"] for r in outs), default=None),
    }
    return {"summary": summary, "rows": rows}


def write(res: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "rag_eval.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    s = res["summary"]
    lines = ["# RAG evaluation", "",
             f"{s['questions']} questions ({s['in_scope']} answerable, {s['out_of_scope']} out of scope); "
             f"top-k {s['top_k']}, minimum score {s['rag_min_score']}, model {s['llm']}.", "",
             "| Metric | Value |", "|---|---|"]
    for k in ("hit_at_k", "mrr", "answer_correct", "phrase_recall", "refusal_correct", "false_refusals",
              "citation_precision", "citations_kept", "citations_removed", "cited_expected_doc", "mean_seconds",
              "score_in_scope_min", "score_out_of_scope_max"):
        lines.append(f"| {k} | {s[k]} |")
    lines += ["", "| ID | Category | Top score | Refused | Hit@k | Phrases | Citations kept/removed | Correct | s |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in res["rows"]:
        lines.append(f"| {r['id']} | {r['category']} | {r['top_score']:.3f} | {r['refused']} | {r.get('hit_at_k', '-')} | "
                     f"{r.get('phrases', '-')} | {r.get('citations_kept', '-')}/{r.get('citations_removed', '-')} | "
                     f"{r['correct']} | {r['seconds']} |")
    lines += ["", "## Answers", ""]
    for r in res["rows"]:
        lines.append(f"**{r['id']}. {r['question']}**  ")
        lines.append((r["answer"] or "_Refused: not covered by the loaded documents._") + "\n")
    (OUT / "rag_eval.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    res = run()
    write(res)
    print(json.dumps(res["summary"], indent=2))
