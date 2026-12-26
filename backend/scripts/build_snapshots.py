"""transactions.parquet -> account-week feature table.  Usage: python -m scripts.build_snapshots"""
import time
from pathlib import Path

import polars as pl

from app.ml.features import TX_COLUMNS, build_snapshots

ROOT = Path(__file__).resolve().parents[2]
FIRST_WEEK, LAST_WEEK = 4, 26   # W01–W03 have less than 3 weeks of history; W27–W29 are the simulator tail

if __name__ == "__main__":
    t = time.time()
    tx = pl.read_parquet(ROOT / "data/processed/transactions.parquet", columns=TX_COLUMNS)
    snaps = build_snapshots(tx, range(FIRST_WEEK, LAST_WEEK + 1))
    snaps.write_parquet(ROOT / "data/processed/snapshots.parquet", compression="zstd")
    print(f"{snaps.height:,} account-weeks, {snaps['y_risk'].sum()} positive, {time.time() - t:.0f}s")
    print(snaps.group_by("week").agg(pl.len(), pl.col("y_risk").sum()).sort("week"))
