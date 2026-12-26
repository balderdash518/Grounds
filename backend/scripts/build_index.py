"""Documents -> chunks -> Gemini embeddings -> seed_data/chunks.jsonl (run once, offline).

The embeddings are computed here rather than when the containers start, so starting the application
never spends API quota and always loads the same index.

Usage: python -m scripts.build_index [--copy]   (--copy first copies the PDFs from data/docs)
"""
import json
import shutil
import sys
import time

from app.config import ROOT_DIR, get_settings
from app.llm.client import embed
from app.rag.documents import DOCS
from app.rag.ingest import chunk_all

if __name__ == "__main__":
    s = get_settings()
    s.docs_path.mkdir(parents=True, exist_ok=True)
    if "--copy" in sys.argv:
        for d in DOCS:
            shutil.copy(ROOT_DIR / "data/docs" / d.source, s.docs_path / d.file)
    t = time.time()
    chunks = chunk_all(s.docs_path)
    vecs = embed([c.embed_text() for c in chunks], task="RETRIEVAL_DOCUMENT")
    for c, v in zip(chunks, vecs):
        c.embedding = v
    out = s.seed_path / "chunks.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c.to_doc(), ensure_ascii=False) + "\n")
    print(f"{len(chunks)} chunks from {len(DOCS)} documents, {len(vecs[0])}-d embeddings, {time.time() - t:.0f}s -> {out}")
