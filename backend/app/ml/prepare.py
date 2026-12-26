"""Load the raw AMLNet CSV, parse the metadata field and produce a clean transaction table.

The metadata column is a Python dict literal (it contains ``datetime.datetime(...)`` calls),
so it cannot be read as JSON. Parsing it with ``eval`` would execute code from the file;
instead the fields we need are pulled out with regular expressions, which polars runs in
parallel over the 1.09 million rows. ``parse_metadata_literal`` gives an independent,
safe parse of single rows (``ast.literal_eval`` after the datetime calls are rewritten) and is
used in the notebook to check that the regex extraction agrees with it.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import polars as pl

# Keys that only appear in the metadata of laundering transactions. Their presence is the label.
TYPOLOGY_KEYS = ("structuring", "layering", "layering_sophistication", "integration_info", "sophistication")

# Fields the data generator computed from its own simulation state. A bank would not have them,
# so they are kept apart (prefix gen_) and used only in the leakage ablation.
GENERATOR_FIELDS = (
    "gen_amount_vs_average",
    "gen_customer_risk_score",
    "gen_category_risk",
    "gen_risk_score",
    "gen_sender_degree",
    "gen_sender_clustering",
)

_DT = re.compile(r"datetime\.datetime\(([^)]*)\)")


def parse_metadata_literal(text: str) -> dict:
    """Safely parse one metadata string into a dict (no code execution)."""
    def _iso(m: re.Match) -> str:
        parts = [int(p) for p in m.group(1).split(",")]
        parts += [0] * (7 - len(parts))
        y, mo, d, h, mi, s, us = parts
        return f"'{y:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}:{s:02d}.{us:06d}'"

    return ast.literal_eval(_DT.sub(_iso, text))


def _num(pattern: str) -> pl.Expr:
    return pl.col("metadata").str.extract(pattern, 1).cast(pl.Float64, strict=False)


def _str(pattern: str) -> pl.Expr:
    return pl.col("metadata").str.extract(pattern, 1)


def metadata_exprs() -> list[pl.Expr]:
    m = pl.col("metadata")
    ts_parts = r"datetime\.datetime\((\d+), (\d+), (\d+), (\d+), (\d+), (\d+)"
    return [
        pl.datetime(
            m.str.extract(ts_parts, 1).cast(pl.Int32),
            m.str.extract(ts_parts, 2).cast(pl.Int32),
            m.str.extract(ts_parts, 3).cast(pl.Int32),
            m.str.extract(ts_parts, 4).cast(pl.Int32),
            m.str.extract(ts_parts, 5).cast(pl.Int32),
            m.str.extract(ts_parts, 6).cast(pl.Int32),
        ).alias("ts"),
        _str(r"'city': '([^']*)'").alias("city"),
        _str(r"'state': '([^']*)'").alias("state"),
        _str(r"'country': '([^']*)'").alias("country"),
        _str(r"'device_info': \{'type': '([^']*)'").alias("device_type"),
        _str(r"'os': '([^']*)'").alias("device_os"),
        _str(r"'payment_method': '([^']*)'").alias("payment_method"),
        (~m.str.contains("'merchant_info': None", literal=True)).alias("has_merchant"),
        _num(r"'amount_vs_average': ([-0-9.eE+]+)").alias("gen_amount_vs_average"),
        _num(r"'customer_risk_score': ([-0-9.eE+]+)").alias("gen_customer_risk_score"),
        _str(r"'category_risk': '([^']*)'").alias("gen_category_risk"),
        _num(r"'risk_score': ([-0-9.eE+]+)").alias("gen_risk_score"),
        _num(r"'sender_degree': ([-0-9.eE+]+)").alias("gen_sender_degree"),
        _num(r"'sender_clustering': ([-0-9.eE+]+)").alias("gen_sender_clustering"),
        _str(r"'unusual_time': (True|False)").eq("True").alias("unusual_time"),
        _str(r"'unusual_location': (True|False)").eq("True").alias("unusual_location"),
        pl.any_horizontal([m.str.contains(f"'{k}':", literal=True) for k in TYPOLOGY_KEYS]).alias(
            "meta_has_typology_key"
        ),
    ]


def load_raw(csv_path: str | Path) -> pl.LazyFrame:
    return pl.scan_csv(
        csv_path,
        schema_overrides={"fraud_probability": pl.Float64},
        infer_schema_length=10_000,
    ).with_row_index("tx_id")


def parse(lf: pl.LazyFrame) -> pl.LazyFrame:
    """Raw rows with metadata fields extracted. Keeps every raw column (for quality checks)."""
    return lf.with_columns(metadata_exprs())


# Columns removed in the clean table, with the reason shown in the notebook.
DROPPED = {
    "step": "constant (always 0); time comes from metadata.timestamp",
    "isFraud": "identical to isMoneyLaundering on every row (label copy)",
    "fraud_probability": "generator output that separates the classes (label leak)",
    "metadata": "parsed into separate columns",
    "meta_has_typology_key": "typology sub-dicts exist only for laundering rows (label leak)",
    "country": "constant (Australia)",
    "unusual_time": "constant (False)",
    "unusual_location": "constant (False)",
    "hour": "derived again from ts",
    "day_of_week": "derived again from ts",
    "day_of_month": "derived again from ts",
    "month": "derived again from ts",
}


def clean(parsed: pl.LazyFrame) -> pl.LazyFrame:
    return (
        parsed.drop(list(DROPPED))
        .rename(
            {
                "nameOrig": "orig",
                "nameDest": "dest",
                "oldbalanceOrg": "old_balance",
                "newbalanceOrig": "new_balance",
                "isMoneyLaundering": "is_ml",
                "laundering_typology": "typology",
            }
        )
        .with_columns(
            pl.col("is_ml").cast(pl.Int8),
            pl.col("type").cast(pl.Categorical),
            pl.col("category").cast(pl.Categorical),
            pl.col("typology").cast(pl.Categorical),
        )
        .unique(subset=[c for c in ["orig", "dest", "ts", "amount", "type"]], keep="first", maintain_order=True)
        .sort("ts")
    )


def prepare(csv_path: str | Path, out_path: str | Path) -> pl.DataFrame:
    df = clean(parse(load_raw(csv_path))).collect()
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(out_path, compression="zstd")
    return df
