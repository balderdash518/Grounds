"""Account-window features. One function serves both training (all accounts, every week)
and the API (one account, one date), so training and serving compute exactly the same thing.

Unit of analysis: one origin account over one review week (the 7 days before a snapshot time),
with the 8 weeks before that used as the account's own history. A snapshot is taken at the end of
each week (Sunday 24:00, i.e. Monday 00:00). Windows of consecutive snapshots do not overlap, so
each labelled row is independent of the next one.

Window length was chosen by experiment (notebook B1): with a 28-day feature window and a 7-day label
the test PR-AUC was 0.06, because laundering in earlier weeks made negative rows look positive;
matching the feature window to the label week raised it to 0.72.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import polars as pl

WINDOW_DAYS = 7          # review window = label window
PRIOR_DAYS = 56          # history used for "compared with before" features
LABEL_DAYS = 7           # label: laundering in the review window
DATA_START = date(2025, 10, 13)   # Monday of week 1

THRESHOLD = 10_000.0     # AUSTRAC threshold transaction report
NEAR_LOW = 5_000.0       # lower edge of the "just under the threshold" band (chosen from EDA, figure F4)
HIGH_RISK_CATEGORIES = ("Shell Company", "Property Investment", "Cryptocurrency")

# feature name -> label shown to analysts (used by SHAP explanations and the UI)
FEATURE_LABELS: dict[str, str] = {
    "n_tx": "Payments made in the window",
    "n_transfer": "Transfers made",
    "share_transfer": "Share of payments that are transfers",
    "out_sum": "Money out",
    "out_mean": "Average payment",
    "out_std": "Spread of payment amounts",
    "out_max": "Largest payment",
    "out_median": "Typical payment",
    "n_near_threshold": "Transfers between $5,000 and $10,000",
    "share_near_threshold": "Share of transfers between $5,000 and $10,000",
    "n_over_threshold": "Payments of $10,000 or more",
    "max_daily_near_threshold": "Most $5,000–$10,000 transfers in one day",
    "active_days": "Days with payments",
    "tx_per_active_day": "Payments per active day",
    "max_tx_per_day": "Most payments in one day",
    "n_days_2plus_transfers": "Days with two or more transfers",
    "n_unique_dest": "Different payees",
    "share_new_dest": "Payees not paid in the 8 weeks before",
    "dest_hhi": "Concentration of money on a few payees",
    "in_n": "Payments received",
    "in_sum": "Money received",
    "in_out_ratio": "Money received against money sent",
    "share_out_48h_after_in": "Money sent on within 48 hours of receiving funds",
    "median_hours_in_to_out": "Typical hours between receiving and sending",
    "n_counterparties": "Different counterparties, in and out",
    "has_prior": "Account has earlier history",
    "out_mean_vs_prior": "Average payment against the 8 weeks before",
    "n_tx_vs_prior": "Number of payments against the 8 weeks before",
    "balance_mean": "Average balance",
    "out_sum_over_balance": "Money out against the balance",
    "n_payment_methods": "Payment methods used",
    "n_device_types": "Device types used",
    "n_device_os": "Operating systems used",
    "n_cities": "Cities payments were made from",
    "share_payid": "Share of payments by PayID",
    "share_night": "Share of payments between midnight and 6 am",
    "n_categories": "Spending categories used",
    "share_high_risk_category": "Share in high-risk categories (shell company, property, crypto)",
    "share_payment_type": "Share of PAYMENT-type transactions",
    "gen_risk_score_mean": "Simulator risk score (ablation only)",
    "gen_customer_risk_score_mean": "Simulator customer risk score (ablation only)",
    "gen_amount_vs_average_max": "Simulator amount-vs-average (ablation only)",
    "gen_sender_degree_mean": "Simulator sender degree (ablation only)",
}

GROUPS: dict[str, list[str]] = {
    "volume": ["n_tx", "n_transfer", "share_transfer", "out_sum", "out_mean", "out_std", "out_max", "out_median"],
    "threshold": ["n_near_threshold", "share_near_threshold", "n_over_threshold", "max_daily_near_threshold"],
    "frequency": ["active_days", "tx_per_active_day", "max_tx_per_day", "n_days_2plus_transfers"],
    "counterparties": ["n_unique_dest", "share_new_dest", "dest_hhi", "n_counterparties"],
    "flow": ["in_n", "in_sum", "in_out_ratio", "share_out_48h_after_in", "median_hours_in_to_out"],
    "change": ["has_prior", "out_mean_vs_prior", "n_tx_vs_prior"],
    "balance": ["balance_mean", "out_sum_over_balance"],
    "channel": ["n_payment_methods", "n_device_types", "n_device_os", "n_cities", "share_payid", "share_night"],
    "category": ["n_categories", "share_high_risk_category", "share_payment_type"],
    "generator": ["gen_risk_score_mean", "gen_customer_risk_score_mean", "gen_amount_vs_average_max",
                  "gen_sender_degree_mean"],
}
# The production model uses everything a bank records itself; the simulator's own scores are excluded.
MODEL_FEATURES: list[str] = [f for g, fs in GROUPS.items() if g != "generator" for f in fs]
ALL_FEATURES: list[str] = [f for fs in GROUPS.values() for f in fs]

TX_COLUMNS = ["tx_id", "ts", "type", "amount", "category", "orig", "dest", "old_balance", "new_balance",
              "payment_method", "device_type", "device_os", "city", "is_ml", "typology",
              "gen_amount_vs_average", "gen_customer_risk_score", "gen_risk_score", "gen_sender_degree"]


def week_end(week: int) -> datetime:
    """Snapshot time for week number `week` (1-based): Monday 00:00 after that week."""
    return datetime.combine(DATA_START, datetime.min.time()) + timedelta(days=7 * week)


def week_of(d: date | datetime) -> int:
    """Week number whose snapshot covers date d (the week that contains d)."""
    if isinstance(d, datetime):
        d = d.date()
    return (d - DATA_START).days // 7 + 1


def snapshot_for_date(as_of: date) -> datetime:
    """The end of the week containing `as_of` (as used by /predict)."""
    return week_end(week_of(as_of))


def compute_features(tx: pl.DataFrame, end: datetime, accounts: list[str] | None = None) -> pl.DataFrame:
    """Features for every origin account active in the review window ending at `end`.

    `tx` must contain the account's outgoing transactions from end-63 days to end and the incoming
    transactions (rows where the account is `dest`) for the review window. Extra rows are ignored.
    Returns one row per account with columns: account_id, window_start, window_end, features..., and,
    when `is_ml` is present, the labels y_risk and y_typology.
    """
    start = end - timedelta(days=WINDOW_DAYS)
    prior_start = start - timedelta(days=PRIOR_DAYS)
    label_start = end - timedelta(days=LABEL_DAYS)

    win = tx.filter((pl.col("ts") >= start) & (pl.col("ts") < end))
    out = win if accounts is None else win.filter(pl.col("orig").is_in(accounts))
    if out.height == 0:
        return pl.DataFrame()
    accts = out.select(pl.col("orig").unique())
    prior = tx.filter((pl.col("ts") >= prior_start) & (pl.col("ts") < start)).join(accts, on="orig", how="semi")
    inc = win.rename({"dest": "account_id"}).join(accts.rename({"orig": "account_id"}), on="account_id", how="semi")

    is_transfer = pl.col("type") == "TRANSFER"
    near = is_transfer & (pl.col("amount") >= NEAR_LOW) & (pl.col("amount") < THRESHOLD)
    out = out.with_columns(
        pl.col("ts").dt.date().alias("day"),
        near.alias("near"),
        is_transfer.alias("is_transfer"),
    )

    base = out.group_by("orig").agg(
        pl.len().alias("n_tx"),
        pl.col("is_transfer").sum().alias("n_transfer"),
        pl.col("amount").sum().alias("out_sum"),
        pl.col("amount").mean().alias("out_mean"),
        pl.col("amount").std().fill_null(0).alias("out_std"),
        pl.col("amount").max().alias("out_max"),
        pl.col("amount").median().alias("out_median"),
        pl.col("near").sum().alias("n_near_threshold"),
        (pl.col("amount") >= THRESHOLD).sum().alias("n_over_threshold"),
        pl.col("day").n_unique().alias("active_days"),
        pl.col("dest").n_unique().alias("n_unique_dest"),
        pl.col("old_balance").mean().alias("balance_mean"),
        pl.col("old_balance").max().alias("_balance_max"),
        pl.col("payment_method").n_unique().alias("n_payment_methods"),
        pl.col("device_type").n_unique().alias("n_device_types"),
        pl.col("device_os").n_unique().alias("n_device_os"),
        pl.col("city").n_unique().alias("n_cities"),
        (pl.col("payment_method") == "PayID").mean().alias("share_payid"),
        (pl.col("ts").dt.hour() < 6).mean().alias("share_night"),
        pl.col("category").n_unique().alias("n_categories"),
        pl.col("category").cast(pl.String).is_in(HIGH_RISK_CATEGORIES).mean().alias("share_high_risk_category"),
        (pl.col("type") == "PAYMENT").mean().alias("share_payment_type"),
        pl.col("gen_risk_score").mean().alias("gen_risk_score_mean"),
        pl.col("gen_customer_risk_score").mean().alias("gen_customer_risk_score_mean"),
        pl.col("gen_amount_vs_average").max().alias("gen_amount_vs_average_max"),
        pl.col("gen_sender_degree").mean().alias("gen_sender_degree_mean"),
    )

    daily = out.group_by("orig", "day").agg(
        pl.len().alias("n"), pl.col("is_transfer").sum().alias("t"), pl.col("near").sum().alias("nr")
    ).group_by("orig").agg(
        pl.col("n").max().alias("max_tx_per_day"),
        (pl.col("t") >= 2).sum().alias("n_days_2plus_transfers"),
        pl.col("nr").max().alias("max_daily_near_threshold"),
    )

    by_dest = out.group_by("orig", "dest").agg(pl.col("amount").sum().alias("a"))
    hhi = by_dest.with_columns((pl.col("a") / pl.col("a").sum().over("orig")).pow(2).alias("s")).group_by(
        "orig").agg(pl.col("s").sum().alias("dest_hhi"))
    prior_pairs = prior.select("orig", "dest").unique().with_columns(pl.lit(True).alias("seen"))
    new_dest = by_dest.join(prior_pairs, on=["orig", "dest"], how="left").group_by("orig").agg(
        pl.col("seen").is_null().mean().alias("share_new_dest"))

    prior_stats = prior.group_by("orig").agg(
        pl.len().alias("_prior_n"), pl.col("amount").mean().alias("_prior_mean"))

    incoming = inc.group_by("account_id").agg(
        pl.len().alias("in_n"), pl.col("amount").sum().alias("in_sum"),
        pl.col("orig").n_unique().alias("_n_senders")).rename({"account_id": "orig"})

    # time from the latest incoming payment to each outgoing payment (layering: money passes through)
    in_times = inc.select(pl.col("account_id").alias("orig"), pl.col("ts").alias("in_ts")).sort("in_ts")
    passthrough = (
        out.select("orig", "ts", "amount").sort("ts")
        .join_asof(in_times, left_on="ts", right_on="in_ts", by="orig", strategy="backward", check_sortedness=False)
        .with_columns(((pl.col("ts") - pl.col("in_ts")).dt.total_seconds() / 3600).alias("h"))
        .group_by("orig").agg(
            (pl.col("amount") * (pl.col("h") <= 48).fill_null(False)).sum().alias("_amt_48h"),
            pl.col("h").median().alias("median_hours_in_to_out"),
        )
    )
    counterparties = pl.concat([
        out.select("orig", pl.col("dest").alias("cp")),
        inc.select(pl.col("account_id").alias("orig"), pl.col("orig").alias("cp")),
    ]).group_by("orig").agg(pl.col("cp").n_unique().alias("n_counterparties"))

    f = (
        base.join(daily, on="orig", how="left")
        .join(hhi, on="orig", how="left")
        .join(new_dest, on="orig", how="left")
        .join(prior_stats, on="orig", how="left")
        .join(incoming, on="orig", how="left")
        .join(passthrough, on="orig", how="left")
        .join(counterparties, on="orig", how="left")
        .with_columns(
            pl.col("in_n", "in_sum").fill_null(0),
            pl.col("median_hours_in_to_out").fill_null(24.0 * WINDOW_DAYS),
        )
        .with_columns(
            (pl.col("n_transfer") / pl.col("n_tx")).alias("share_transfer"),
            (pl.col("n_near_threshold") / pl.col("n_transfer").clip(lower_bound=1)).alias("share_near_threshold"),
            (pl.col("n_tx") / pl.col("active_days")).alias("tx_per_active_day"),
            (pl.col("in_sum") / (pl.col("out_sum") + 1)).alias("in_out_ratio"),
            (pl.col("_amt_48h").fill_null(0) / pl.col("out_sum").clip(lower_bound=1)).alias("share_out_48h_after_in"),
            pl.col("_prior_n").is_not_null().cast(pl.Int8).alias("has_prior"),
            (pl.col("out_mean") / pl.col("_prior_mean")).fill_null(1.0).alias("out_mean_vs_prior"),
            (pl.col("n_tx") / (pl.col("_prior_n") * WINDOW_DAYS / PRIOR_DAYS)).fill_null(1.0).alias("n_tx_vs_prior"),
            (pl.col("out_sum") / (pl.col("_balance_max") + 1)).alias("out_sum_over_balance"),
        )
        .rename({"orig": "account_id"})
        .with_columns(pl.lit(start).alias("window_start"), pl.lit(end).alias("window_end"))
    )

    cols = ["account_id", "window_start", "window_end"] + ALL_FEATURES
    if "is_ml" in out.columns:
        lab = out.filter(pl.col("ts") >= label_start).group_by("orig").agg(
            (pl.col("is_ml").max()).alias("y_risk"),
            pl.col("typology").cast(pl.String).filter(pl.col("is_ml") == 1).mode().first().alias("y_typology"),
        ).rename({"orig": "account_id"})
        f = f.join(lab, on="account_id", how="left").with_columns(pl.col("y_risk").fill_null(0).cast(pl.Int8))
        cols += ["y_risk", "y_typology"]
    return f.select(cols).with_columns(pl.col(ALL_FEATURES).cast(pl.Float64)).sort("account_id")


def build_snapshots(tx: pl.DataFrame, weeks: range) -> pl.DataFrame:
    frames = []
    for w in weeks:
        f = compute_features(tx, week_end(w))
        frames.append(f.with_columns(pl.lit(w).alias("week")))
    return pl.concat(frames, how="vertical_relaxed")
