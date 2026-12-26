from functools import lru_cache

import pymupdf as fitz
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

from app.config import get_settings
from app.db.mongo import CHUNKS, db
from app.rag.documents import BY_FILE, DOCS
from app.rag.verify import locate

router = APIRouter(tags=["documents"])


@lru_cache
def _pages(file: str) -> int:
    with fitz.open(get_settings().docs_path / file) as d:
        return d.page_count


@router.get("/documents", summary="The AUSTRAC documents in the knowledge base")
def documents():
    counts = {r["_id"]: r["n"] for r in db()[CHUNKS].aggregate([{"$group": {"_id": "$file", "n": {"$sum": 1}}}])}
    out = []
    for d in DOCS:
        exists = (get_settings().docs_path / d.file).exists()
        out.append({"file": d.file, "title": d.title, "short": d.short, "publisher": d.publisher_note, "url": d.url,
                    "pages": _pages(d.file) if exists else None, "chunks": counts.get(d.file, 0)})
    return out


@router.get("/documents/{file}", summary="Download a document (PDF)")
def document_file(file: str):
    if file not in BY_FILE:
        raise HTTPException(404, "unknown document")
    p = get_settings().docs_path / file
    if not p.exists():
        raise HTTPException(404, "file missing")
    return FileResponse(p, media_type="application/pdf", headers={"Cache-Control": "public, max-age=86400"})


@lru_cache(maxsize=64)
def _page_png(file: str, page: int) -> bytes:
    with fitz.open(get_settings().docs_path / file) as d:
        if not 1 <= page <= d.page_count:
            raise HTTPException(404, "no such page")
        return d[page - 1].get_pixmap(dpi=110).tobytes("png")


@router.get("/documents/{file}/pages/{page}.png", summary="One page rendered as an image (for the source drawer)")
def page_image(file: str, page: int):
    if file not in BY_FILE:
        raise HTTPException(404, "unknown document")
    return Response(_page_png(file, page), media_type="image/png",
                    headers={"Cache-Control": "public, max-age=86400"})


@router.get("/documents/{file}/locate", summary="Where a quote sits on a page (rectangles as page fractions)")
def locate_quote(file: str, page: int, quote: str):
    if file not in BY_FILE:
        raise HTTPException(404, "unknown document")
    pg, rects = locate(file, [page], quote)
    return {"file": file, "page": pg, "rects": rects}


@router.get("/chunks/{chunk_id}", summary="One stored passage")
def chunk(chunk_id: str):
    c = db()[CHUNKS].find_one({"_id": chunk_id}, {"embedding": 0})
    if not c:
        raise HTTPException(404, "not found")
    return c
