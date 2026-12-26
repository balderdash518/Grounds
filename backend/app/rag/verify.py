"""Citation checks. A quote counts only if it really appears in the passage it cites, and its page is
located in the PDF so the interface can highlight it."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import pymupdf
from rapidfuzz import fuzz

from app.config import get_settings

_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})


def normalise(s: str) -> str:
    s = s.translate(_QUOTES).replace("…", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def quote_in_text(quote: str, text: str, min_ratio: float = 95.0) -> bool:
    """Exact match after normalising spaces and quote marks; near-exact (>= 95) allowed for long quotes
    to tolerate a dropped comma or a ligature, never for short ones."""
    q, t = normalise(quote), normalise(text)
    if len(q) < 12:
        return False
    if q in t:
        return True
    return len(q) >= 40 and fuzz.partial_ratio(q, t) >= min_ratio


@lru_cache(maxsize=16)
def _pdf(file: str) -> pymupdf.Document:
    return pymupdf.open(Path(get_settings().docs_path) / file)


def locate(file: str, pages: list[int], quote: str) -> tuple[int, list[dict]]:
    """Find the page of `quote` among `pages` and its rectangles, as fractions of the page size.

    The quote is searched in pieces of up to eight words because PyMuPDF matches within lines;
    the first piece that is found decides the page."""
    try:
        pdf = _pdf(file)
    except Exception:
        return pages[0], []
    words = quote.translate(_QUOTES).split()
    pieces = [" ".join(words[i:i + 8]) for i in range(0, len(words), 8)] or [quote]
    for pno in pages:
        page = pdf[pno - 1]
        w, h = page.rect.width, page.rect.height
        rects = []
        for piece in pieces:
            for r in page.search_for(piece):
                rects.append({"x": r.x0 / w, "y": r.y0 / h, "w": (r.x1 - r.x0) / w, "h": (r.y1 - r.y0) / h})
        if rects:
            return pno, rects
    return pages[0], []
