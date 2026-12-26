"""CSV -> data/processed/transactions.parquet.  Usage: python -m scripts.prepare_data"""
import time
from pathlib import Path

from app.ml.prepare import prepare

ROOT = Path(__file__).resolve().parents[2]

if __name__ == "__main__":
    t = time.time()
    df = prepare(ROOT / "data/raw/AMLNet_v2_transactions.csv", ROOT / "data/processed/transactions.parquet")
    print(f"{df.height:,} rows, {df.width} columns in {time.time() - t:.0f}s")
    print(df.schema)
