"""Rules enforced in code before a case can be saved. The LLM is told about them, but does not enforce them.

1. A case needs a prediction from this run, and the prediction must be medium or high risk.
2. All six parts of the grounds must be written.
3. Every citation must point to a passage retrieved in this run, and its quote must appear in that passage.
   Citations that fail are removed; at least MIN_CITATIONS must survive, and "why" must keep one.
4. The risk score, level and typology are copied from the prediction; anything the LLM writes about them
   in the tool arguments is ignored.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.rag.verify import locate, quote_in_text

PARTS = ("who", "what", "when", "where", "why", "how")
MIN_CITATIONS = 2
MAX_SAVE_ATTEMPTS = 3


@dataclass
class GuardResult:
    ok: bool
    problems: list[str] = field(default_factory=list)
    grounds: dict = field(default_factory=dict)
    citations: list[dict] = field(default_factory=list)
    removed: list[dict] = field(default_factory=list)


def check_case(args: dict, prediction: dict | None, retrieved: dict[str, dict]) -> GuardResult:
    problems: list[str] = []
    if not prediction:
        return GuardResult(False, ["No prediction in this run: call predict_account_risk first."])
    if prediction["risk_level"] == "low":
        return GuardResult(False, ["The account is low risk: no case may be saved. Explain to the analyst instead."])

    grounds_in = args.get("grounds") or {}
    citations: list[dict] = []
    key_to_n: dict[tuple, int] = {}
    removed: list[dict] = []
    grounds: dict = {}
    for part in PARTS:
        sec = grounds_in.get(part) or {}
        if isinstance(sec, str):
            sec = {"text": sec, "citations": []}
        text = (sec.get("text") or "").strip()
        if len(text) < 15:
            problems.append(f"Write the '{part}' part of the grounds.")
        nums = []
        for c in sec.get("citations") or []:
            cid, quote = (c.get("chunk_id") or "").strip(), (c.get("quote") or "").strip().strip('"')
            chunk = retrieved.get(cid)
            if chunk is None:
                removed.append({"part": part, "chunk_id": cid, "quote": quote, "reason": "passage not retrieved in this run"})
                continue
            if not quote_in_text(quote, chunk["text"]):
                removed.append({"part": part, "chunk_id": cid, "quote": quote, "reason": "quote not found in the passage"})
                continue
            key = (cid, quote.lower())
            if key not in key_to_n:
                page, rects = locate(chunk["file"], chunk["pages"], quote)
                key_to_n[key] = len(citations) + 1
                citations.append({"n": key_to_n[key], "chunk_id": cid, "file": chunk["file"],
                                  "doc_title": chunk["doc_title"], "section": chunk["section"], "page": page,
                                  "quote": quote, "rects": rects, "verified": True})
            nums.append(key_to_n[key])
        grounds[part] = {"text": text, "cites": sorted(set(nums))}

    if len(citations) < MIN_CITATIONS:
        problems.append(f"At least {MIN_CITATIONS} verified citations are needed; {len(citations)} passed. "
                        "Cite chunk_ids returned by search_aml_guidance and copy quotes word for word.")
    if not grounds.get("why", {}).get("cites"):
        problems.append("The 'why' part must cite the guidance it relies on.")
    for r in removed[:5]:
        problems.append(f"Citation removed from '{r['part']}' ({r['chunk_id'] or 'no id'}): {r['reason']}.")
    ok = not [p for p in problems if not p.startswith("Citation removed")]
    return GuardResult(ok, problems, grounds, citations, removed)
