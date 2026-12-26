"""Document preprocessing and chunking.

1. PyMuPDF reads each page as text blocks with font sizes and line positions.
2. Noise is removed: running headers and footers (lines repeated on many pages), page numbers, and the
   web-page furniture of the saved AUSTRAC pages (contents lists, "Related pages", disclaimers).
3. Headings are recognised by font size, so every block knows the section it belongs to. A heading that
   only introduces the next one ("Money laundering" + "Read our list of indicators...") is folded into it.
4. List structure is kept: a line that stops well short of the block's right edge ends an item.
5. Sections are cut into chunks of about CHUNK_WORDS words with OVERLAP_WORDS words of overlap, ending at
   a sentence or item boundary when one is near. When a section opens with a short lead-in ("A customer:"),
   the lead-in is repeated at the start of every chunk of the section, so the second half of an
   indicator list still makes sense when it is retrieved on its own.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from .documents import DOCS, Doc

CHUNK_WORDS = 350
OVERLAP_WORDS = 50
NL = "\n"

NOISE_SECTIONS = {"on this page", "related pages", "your industry", "contents", "disclaimer", "copyright",
                  "acknowledgement of country", "acknowledgment of country"}
NOISE_LINE = re.compile(r"^(\d{1,3}(\s*/\s*\d{1,3})?|page \d+( of \d+)?|back to top|print pdf)$", re.I)
DISCLAIMER = re.compile(r"(This guidance provides general information|ultimately responsible for interpreting these laws|"
                        r"The examples and scenarios in this guidance)", re.I)
SPACES = re.compile(r"[ \t\r\f\v]+")


@dataclass
class Block:
    page: int
    text: str
    heading: str


@dataclass
class Chunk:
    id: str
    file: str
    doc_title: str
    section: str
    pages: list[int]
    text: str
    words: int = 0
    embedding: list[float] = field(default_factory=list)

    def embed_text(self) -> str:
        return f"{self.doc_title}. {self.section}{NL}{self.text}"

    def to_doc(self) -> dict:
        return {"_id": self.id, "file": self.file, "doc_title": self.doc_title, "section": self.section,
                "page_start": self.pages[0], "page_end": self.pages[-1], "pages": self.pages,
                "text": self.text, "words": self.words, "embedding": self.embedding}


def _clean(s: str) -> str:
    s = s.replace("­", "").replace("ﬁ", "fi").replace("ﬂ", "fl").replace(" ", " ")
    s = re.sub(r"(\w)-\s+(\w)", r"\1\2", s)          # hyphenated line breaks
    return SPACES.sub(" ", s).strip()


def read_blocks(path: Path) -> list[Block]:
    pdf = pymupdf.open(path)
    pages = []
    sizes: Counter = Counter()
    for pno, page in enumerate(pdf, start=1):
        blocks = []
        for b in page.get_text("dict", sort=True)["blocks"]:
            lines = []
            for line in b.get("lines", []):
                t = "".join(s["text"] for s in line["spans"]).strip()
                if t:
                    size = max(s["size"] for s in line["spans"])
                    lines.append((t, size, line["bbox"][0], line["bbox"][2]))
                    sizes[round(size)] += len(t)
            if lines:
                blocks.append(lines)
        pages.append((pno, blocks))

    body = sizes.most_common(1)[0][0]
    # running headers/footers: identical short lines on at least 30% of pages
    line_pages: Counter = Counter()
    for _, blocks in pages:
        for t in {ln[0] for b in blocks for ln in b}:
            line_pages[t] += 1
    repeated = {t for t, n in line_pages.items() if len(pages) >= 4 and n >= 0.3 * len(pages) and len(t) < 90}

    out: list[Block] = []
    heading, skip = "", False
    for pno, blocks in pages:
        for lines in blocks:
            kept = [ln for ln in lines if ln[0] not in repeated and not NOISE_LINE.match(ln[0].strip())]
            if not kept:
                continue
            x0 = min(ln[2] for ln in kept)
            right = max(ln[3] for ln in kept)
            text = _clean(kept[0][0])
            for prev, ln in zip(kept, kept[1:]):
                ends_early = prev[3] < x0 + 0.8 * (right - x0)
                text += (NL if ends_early else " ") + _clean(ln[0])
            is_heading = kept[0][1] >= body * 1.25 and len(text) < 120 and len(kept) <= 3
            if is_heading:
                heading = text.replace(NL, " ")
                skip = heading.lower().strip(" :") in NOISE_SECTIONS
                continue
            if skip or DISCLAIMER.search(text) or len(text) < 3:
                continue
            out.append(Block(pno, text, heading))
    return out


def _sections(doc: Doc, blocks: list[Block]) -> list[tuple[str, list[Block]]]:
    groups: list[list[Block]] = []
    for b in blocks:
        if groups and groups[-1][0].heading == b.heading:
            groups[-1].append(b)
        else:
            groups.append([b])
    folded: list[tuple[str, list[Block]]] = []
    carry: tuple[str, list[Block]] | None = None
    for i, g in enumerate(groups):
        name, blks = g[0].heading or doc.title, g
        if carry:
            name, blks = f"{carry[0]}: {name}", carry[1] + blks
            carry = None
        if sum(len(b.text.split()) for b in blks) < 40 and i < len(groups) - 1:
            carry = (name, blks)
            continue
        folded.append((name, blks))
    if carry:
        folded.append(carry)
    return folded


def chunk_document(doc: Doc, path: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for name, sec in _sections(doc, read_blocks(path)):
        lead = sec[0].text if len(sec) > 1 and len(sec[0].text.split()) <= 25 else ""
        # tokens: words, plus NL tokens that keep list items and paragraphs apart
        toks: list[tuple[str, int]] = []
        for b in sec:
            for line in b.text.split(NL):
                toks.extend((w, b.page) for w in line.split())
                toks.append((NL, b.page))
        start = 0
        while start < len(toks):
            end = min(len(toks), start + CHUNK_WORDS)
            if end < len(toks):  # finish at a sentence or item end when one is near
                for k in range(end, max(start + CHUNK_WORDS // 2, end - 60), -1):
                    w = toks[k - 1][0]
                    if w == NL or w.endswith((".", ":", ";")):
                        end = k
                        break
            piece = toks[start:end]
            lines, cur = [], []
            for w, _ in piece:
                if w == NL:
                    if cur:
                        lines.append(" ".join(cur))
                    cur = []
                else:
                    cur.append(w)
            if cur:
                lines.append(" ".join(cur))
            text = NL.join(lines)
            if start > 0 and lead and not text.startswith(lead):
                text = f"{lead}{NL}… {text}"
            chunks.append(Chunk(id=f"{doc.file.removesuffix('.pdf')}#{len(chunks) + 1:03d}", file=doc.file,
                                doc_title=doc.title, section=name, pages=sorted({p for _, p in piece}),
                                text=text, words=sum(1 for w, _ in piece if w != NL)))
            if end >= len(toks):
                break
            start = max(end - OVERLAP_WORDS, start + 1)
    # merge very small trailing chunks into their predecessor within the same section
    merged: list[Chunk] = []
    for c in chunks:
        if merged and c.words < 40 and merged[-1].section == c.section:
            m = merged[-1]
            m.text += NL + c.text
            m.words += c.words
            m.pages = sorted(set(m.pages) | set(c.pages))
        else:
            merged.append(c)
    return merged


def chunk_all(docs_dir: Path) -> list[Chunk]:
    out = []
    for d in DOCS:
        out.extend(chunk_document(d, docs_dir / d.file))
    return out
