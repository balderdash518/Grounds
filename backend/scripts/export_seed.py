"""Write the transactions the running application needs into seed_data/transactions.parquet.

The application scores the test weeks W21–W26 (data the model never saw). Features need the review week
plus 8 weeks of history, so transactions from W13 onwards are exported (W10 onwards for a margin).
Labels (is_ml, typology) are not exported: the running system, like a bank, does not know them.

Usage: python -m scripts.export_seed
"""
import polars as pl

from app.config import ROOT_DIR, get_settings
from app.ml.features import TX_COLUMNS, week_end

FIRST_WEEK, LAST_WEEK = 10, 26

if __name__ == "__main__":
    tx = pl.read_parquet(ROOT_DIR / "data/processed/transactions.parquet", columns=TX_COLUMNS)
    tx = tx.filter((pl.col("ts") >= week_end(FIRST_WEEK - 1)) & (pl.col("ts") < week_end(LAST_WEEK)))
    tx = tx.drop("is_ml", "typology").with_columns(pl.col("type", "category").cast(pl.String))
    out = get_settings().seed_path / "transactions.parquet"
    tx.write_parquet(out, compression="zstd", compression_level=19)
    print(f"{tx.height:,} transactions, {tx['ts'].min()} to {tx['ts'].max()}, {out.stat().st_size / 1e6:.1f} MB -> {out}")
