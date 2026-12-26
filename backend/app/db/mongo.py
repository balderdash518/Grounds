"""MongoDB connection and collection names.

One MongoDB (the atlas-local image) holds both the application data and the vector index:
transactions, predictions, doc_chunks (+ vector index), cases, agent_runs, questions.
"""
from __future__ import annotations

from functools import lru_cache

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database

from app.config import get_settings

TRANSACTIONS = "transactions"
PREDICTIONS = "predictions"
CHUNKS = "doc_chunks"
CASES = "cases"
RUNS = "agent_runs"
QUESTIONS = "questions"
COUNTERS = "counters"

VECTOR_INDEX = "chunk_vectors"


@lru_cache
def client() -> MongoClient:
    return MongoClient(get_settings().mongodb_uri, serverSelectionTimeoutMS=5000, tz_aware=False)


def db() -> Database:
    return client()[get_settings().mongodb_db]


def ensure_indexes() -> None:
    d = db()
    d[TRANSACTIONS].create_index([("orig", ASCENDING), ("ts", ASCENDING)])
    d[TRANSACTIONS].create_index([("dest", ASCENDING), ("ts", ASCENDING)])
    d[PREDICTIONS].create_index([("week_ending", DESCENDING), ("risk_probability", DESCENDING)])
    d[PREDICTIONS].create_index([("account_id", ASCENDING), ("week_ending", DESCENDING)])
    d[CASES].create_index([("status", ASCENDING), ("created_at", DESCENDING)])
    d[CASES].create_index([("account_id", ASCENDING)])
    d[RUNS].create_index([("created_at", DESCENDING)])
    d[QUESTIONS].create_index([("created_at", DESCENDING)])


def vector_index_definition(dim: int) -> dict:
    return {
        "fields": [
            {"type": "vector", "path": "embedding", "numDimensions": dim, "similarity": "cosine"},
            {"type": "filter", "path": "file"},
        ]
    }


def next_case_id(year: int) -> str:
    c = db()[COUNTERS].find_one_and_update(
        {"_id": f"case-{year}"}, {"$inc": {"n": 1}}, upsert=True, return_document=True
    )
    return f"AML-{year}-{c['n']:04d}"
