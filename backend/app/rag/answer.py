"""Cited answers from the AUSTRAC documents.

question -> retrieve top-k passages -> refuse if nothing is close enough -> LLM writes short sentences,
each with exact quotes from numbered passages -> every quote is checked against its passage ->
unsupported citations and sentences are removed -> answer with numbered citations.
"""
from __future__ import annotations

import json
import re
import time

from langchain_core.messages import HumanMessage, SystemMessage

from app.config import get_settings
from app.llm.client import chat, invoke, text_of

from .retriever import search
from .verify import locate, quote_in_text

NOT_COVERED = ("The loaded AUSTRAC documents do not cover this question. "
               "Try naming the obligation, the indicator or the document.")

SYSTEM = """You answer questions for anti-money-laundering analysts at an Australian bank, using only the
numbered AUSTRAC passages you are given.

Rules:
- Use only facts stated in the passages. Do not add outside knowledge, dates, numbers or advice.
- Write 1 to 5 short, plain sentences in British English. Answer the question directly first.
- Every sentence must cite at least one passage, with a quote copied word for word from that passage
  (between 6 and 30 words, no ellipses, no changes). Quote the passage text only, never its heading line.
- Set "not_covered" to true (and leave "sentences" empty) only when no passage is relevant to the question.
  If the passages answer part of it, answer that part.
- If case context is given, say which points in the passages apply to the case (for example which
  indicators the activity matches and what the guidance says to do next). Take case facts only from the
  context and guidance only from the passages.
- Do not mention passage numbers in the sentences; the citations carry the sources.

Reply with JSON only, in this shape:
{"not_covered": false,
 "sentences": [{"text": "...", "citations": [{"passage": 1, "quote": "exact words from passage 1"}]}]}"""


def _passages_block(chunks: list[dict]) -> str:
    parts = []
    for i, c in enumerate(chunks, 1):
        pages = f"p. {c['page_start']}" + (f"–{c['page_end']}" if c["page_end"] != c["page_start"] else "")
        parts.append(f"[Passage {i}] {c['doc_title']}, {c['section']} ({pages})\n{c['text']}")
    return "\n\n".join(parts)


def _parse_json(text: str) -> dict:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    m = re.search(r"\{.*\}", t, re.S)
    return json.loads(m.group(0) if m else t)


def answer(question: str, context: str | None = None, doc: str | None = None,
           chunks: list[dict] | None = None, calls: list[dict] | None = None) -> dict:
    s = get_settings()
    t0 = time.time()
    calls = calls if calls is not None else []
    chunks = chunks if chunks is not None else search(question, doc=doc)
    top = max((c["score"] for c in chunks), default=0.0)
    base = {"question": question, "context": context, "doc_filter": doc,
            "process": {"searched": "1 document" if doc else "all documents", "retrieved": len(chunks),
                        "top_score": round(top, 4)},
            "retrieved": [{"chunk_id": c["_id"], "file": c["file"], "score": round(c["score"], 4)} for c in chunks]}

    if not chunks or top < s.rag_min_score:
        return {**base, "not_covered": True, "sentences": [], "citations": [], "message": NOT_COVERED,
                "llm_calls": calls, "seconds": round(time.time() - t0, 2)}

    user = f"Question: {question}\n"
    if context:
        user += f"\nCase context (facts about the case under review):\n{context}\n"
    user += f"\nPassages:\n\n{_passages_block(chunks)}"
    msg = invoke(chat(), [SystemMessage(SYSTEM), HumanMessage(user)], calls, "rag_answer")
    try:
        data = _parse_json(text_of(msg))
    except Exception:
        data = {"not_covered": True, "sentences": []}

    citations: list[dict] = []          # unique (chunk, quote) -> numbered citation
    key_to_n: dict[tuple, int] = {}
    sentences = []
    rejected = 0
    for sent in data.get("sentences", []) or []:
        nums = []
        for c in sent.get("citations", []) or []:
            try:
                ch = chunks[int(c.get("passage")) - 1]
            except (TypeError, ValueError, IndexError):
                rejected += 1
                continue
            quote = (c.get("quote") or "").strip().strip('"')
            if not quote_in_text(quote, ch["text"]):
                rejected += 1
                continue
            key = (ch["_id"], quote.lower())
            if key not in key_to_n:
                page, rects = locate(ch["file"], ch["pages"], quote)
                key_to_n[key] = len(citations) + 1
                citations.append({"n": key_to_n[key], "chunk_id": ch["_id"], "file": ch["file"],
                                  "doc_title": ch["doc_title"], "section": ch["section"], "page": page,
                                  "quote": quote, "rects": rects, "verified": True})
            nums.append(key_to_n[key])
        if nums:   # a sentence with no verified citation is dropped
            sentences.append({"text": sent.get("text", "").strip(), "cites": sorted(set(nums))})

    not_covered = bool(data.get("not_covered")) or not sentences
    return {**base, "not_covered": not_covered, "sentences": sentences, "citations": citations,
            "message": NOT_COVERED if not_covered else None,
            "verification": {"rejected_citations": rejected,
                             "kept_citations": sum(len(x["cites"]) for x in sentences)},
            "llm_calls": calls, "seconds": round(time.time() - t0, 2)}
