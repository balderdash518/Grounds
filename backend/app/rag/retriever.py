"""Vector search over the AUSTRAC chunks in MongoDB ($vectorSearch on the atlas-local image)."""
from __future__ import annotations

from app.config import get_settings
from app.db.mongo import CHUNKS, VECTOR_INDEX, db
from app.llm.client import embed


def search(query: str, k: int | None = None, doc: str | None = None, vector: list[float] | None = None) -> list[dict]:
    """Top-k chunks for a query. Score is MongoDB's cosine score, (1 + cos) / 2, so 0.5 means unrelated."""
    s = get_settings()
    k = k or s.rag_top_k
    stage: dict = {
        "index": VECTOR_INDEX,
        "path": "embedding",
        "queryVector": vector or embed([query], task="RETRIEVAL_QUERY")[0],
        "numCandidates": max(s.rag_num_candidates, k * 10),
        "limit": k,
    }
    if doc:
        stage["filter"] = {"file": {"$eq": doc}}
    pipeline = [
        {"$vectorSearch": stage},
        {"$project": {"embedding": 0, "score": {"$meta": "vectorSearchScore"}}},
    ]
    return list(db()[CHUNKS].aggregate(pipeline))
