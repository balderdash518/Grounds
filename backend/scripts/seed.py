"""Load the seed data into MongoDB. Safe to run on every start: each step runs only when its collection is empty.

1. indexes
2. document chunks + the vector search index (waits until it can be queried)
3. transactions for weeks W10–W26 (no labels)
4. batch predictions for the test weeks W21–W26 (the weekly scoring job)

Usage: python -m scripts.seed [--force-predictions]
"""
import json
import logging
import sys
import time

import polars as pl
from pymongo.operations import SearchIndexModel

from app.config import get_settings
from app.db.mongo import CHUNKS, PREDICTIONS, TRANSACTIONS, VECTOR_INDEX, db, ensure_indexes, vector_index_definition
from app.ml import features as F
from app.ml.scoring import prediction_docs
from app.ml.training import TEST_WEEKS

logging.basicConfig(level=logging.INFO, format="%(asctime)s seed %(message)s")
log = logging.getLogger("seed")


def wait_for_mongo(seconds: int = 120) -> None:
    t = time.time()
    while True:
        try:
            db().command("ping")
            return
        except Exception as e:
            if time.time() - t > seconds:
                raise
            log.info("waiting for MongoDB (%s)", str(e)[:80])
            time.sleep(3)


def seed_chunks() -> None:
    s = get_settings()
    col = db()[CHUNKS]
    if col.estimated_document_count() == 0:
        rows = [json.loads(line) for line in (s.seed_path / "chunks.jsonl").open(encoding="utf-8")]
        col.insert_many(rows)
        log.info("inserted %d chunks", len(rows))
    names = {ix["name"] for ix in col.list_search_indexes()}
    if VECTOR_INDEX not in names:
        col.create_search_index(SearchIndexModel(definition=vector_index_definition(s.embed_dim),
                                                 name=VECTOR_INDEX, type="vectorSearch"))
        log.info("created vector index %s", VECTOR_INDEX)
    for _ in range(120):
        ix = next(iter(col.list_search_indexes(VECTOR_INDEX)), {})
        if ix.get("queryable"):
            log.info("vector index ready")
            return
        time.sleep(2)
    raise RuntimeError("vector index did not become queryable")


def seed_transactions() -> pl.DataFrame:
    s = get_settings()
    tx = pl.read_parquet(s.seed_path / "transactions.parquet")
    col = db()[TRANSACTIONS]
    if col.estimated_document_count() == 0:
        t = time.time()
        rows = tx.to_dicts()
        for i in range(0, len(rows), 20_000):
            col.insert_many(rows[i:i + 20_000], ordered=False)
        log.info("inserted %d transactions in %.0fs", len(rows), time.time() - t)
    return tx


def seed_predictions(tx: pl.DataFrame, force: bool = False) -> None:
    col = db()[PREDICTIONS]
    if not force and col.count_documents({"source": "batch"}) > 0:
        return
    t = time.time()
    tx = tx.with_columns(pl.col("type", "category").cast(pl.Categorical))
    snaps = F.build_snapshots(tx, TEST_WEEKS).to_pandas()
    docs = prediction_docs(snaps)
    col.delete_many({"source": "batch"})
    col.insert_many(docs)
    levels = pl.DataFrame({"l": [d["risk_level"] for d in docs]})["l"].value_counts().rows()
    log.info("scored %d account-weeks for weeks %s in %.0fs: %s", len(docs), list(TEST_WEEKS), time.time() - t, levels)


if __name__ == "__main__":
    wait_for_mongo()
    ensure_indexes()
    seed_chunks()
    tx = seed_transactions()
    seed_predictions(tx, force="--force-predictions" in sys.argv)
    log.info("seed complete")
