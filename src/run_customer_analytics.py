"""
Phase 3 runner — execute sql/customer_analytics.sql (adapted RFM +
cohorts) against the warehouse.

What it does, step by step:
  1. Checks data/warehouse.db exists (run build_warehouse.py first).
  2. Reads sql/customer_analytics.sql and splits it into named queries
     using the "-- @query: name" markers. The .sql file is the single
     source of truth — no SQL is duplicated in Python.
  3. Runs each query, saves outputs/phase3_<name>.csv, prints headline
     previews. The rfm_base preview is short (one row per customer).
  4. Reconciliation check: segment customers must sum to the delivered
     unique-customer count and segment revenue to delivered revenue.
     Both totals are printed so you can verify them in Terminal.
  5. Draws three charts into charts/ (segment revenue share, mature
     cohort repeat curve, repeat rate by first-delivery experience).
     Skipped with a message if matplotlib is not installed.

Currency: Brazilian reais (R$), not USD. Only stdlib + pandas
(+ matplotlib for charts) are used.
"""

import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
WAREHOUSE = REPO_ROOT / "data" / "warehouse.db"
SQL_FILE = REPO_ROOT / "sql" / "customer_analytics.sql"
OUTPUTS = REPO_ROOT / "outputs"
CHARTS = REPO_ROOT / "charts"

PREVIEW_ROWS = 12


def parse_queries(sql_text):
    """Split the .sql file into {name: sql} using '-- @query: name'."""
    queries = {}
    current_name = None
    current_lines = []

    def flush():
        if current_name is not None:
            sql = "\n".join(current_lines).strip().rstrip(";")
            if sql:
                queries[current_name] = sql

    for line in sql_text.splitlines():
        marker = re.match(r"\s*--\s*@query:\s*(\w+)\s*$", line)
        if marker:
            flush()
            current_name = marker.group(1)
            current_lines = []
        elif current_name is not None:
            current_lines.append(line)
    flush()
    return queries


def run_queries(connection, queries):
    """Run every query, save a CSV per query, print headline previews."""
    OUTPUTS.mkdir(exist_ok=True)
    results = {}
    for name, sql in queries.items():
        frame = pd.read_sql_query(sql, connection)
        results[name] = frame
        out_path = OUTPUTS / f"phase3_{name}.csv"
        frame.to_csv(out_path, index=False)
        preview = 5 if name == "rfm_base" else PREVIEW_ROWS
        print(f"\n=== {name} ({len(frame)} rows -> outputs/{out_path.name}) ===")
        print(frame.head(preview).to_string(index=False))
    return results


def reconcile(results):
    """Segments must rebuild the delivered totals exactly.

    If these two lines do not match the Phase 1/2 totals (93,350
    customers, R$13,220,248.93), something fanned out or dropped
    rows — do not trust the segments until they reconcile.
    """
    segments = results["segment_summary"]
    print("\n=== reconciliation ===")
    print(f"Segment customers total : {segments['customers'].sum():,} "
          "(expected 93,350 delivered unique customers)")
    print(f"Segment revenue total   : R${segments['revenue_brl'].sum():,.2f} "
          "(expected R$13,220,248.93 delivered revenue)")
    freq = results["frequency_distribution"]
    repeaters = freq.loc[freq["delivered_orders_per_customer"] >= 2,
                         "customers"].sum()
    print(f"Repeat customers (2+ orders): {repeaters:,} "
          f"({100 * repeaters / freq['customers'].sum():.2f}% of customers)")


def make_charts(results):
    """Three charts from results already computed above."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("\nmatplotlib not installed — skipping charts "
              "(pip install matplotlib to enable them).")
        return

    CHARTS.mkdir(exist_ok=True)

    # 1) Segment revenue share vs customer share.
    seg = results["segment_summary"].iloc[::-1]  # segment 1 on top
    labels = [s.split(". ", 1)[1] for s in seg["segment"]]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    y = range(len(seg))
    ax.barh([i + 0.2 for i in y], seg["revenue_share_pct"], height=0.4,
            label="Revenue share %")
    ax.barh([i - 0.2 for i in y], seg["customer_share_pct"], height=0.4,
            label="Customer share %")
    ax.set_yticks(list(y), labels)
    ax.set_xlabel("Share (%)")
    ax.set_title("Adapted RFM segments: customer share vs revenue share")
    ax.legend()
    fig.tight_layout()
    fig.savefig(CHARTS / "segment_customer_vs_revenue_share.png", dpi=150)
    plt.close(fig)

    # 2) Mature-cohort repeat curve: customer-weighted average % of a
    # cohort repeating in month 1/2/3/6 and cumulatively by month 6.
    # Only mature cohorts (full 6 months observed) are averaged.
    cohort = results["cohort_repeat"]
    mature = cohort[(cohort["mature_cohort"] == 1)
                    & (cohort["cohort_month"] >= "2017-01")]
    weights = mature["cohort_customers"]
    months = [1, 2, 3, 6]
    in_month = [(mature[f"repeat_month_{m}_pct"] * weights).sum()
                / weights.sum() for m in months]
    cumulative = (mature["cumulative_repeat_by_month_6_pct"] * weights).sum() \
        / weights.sum()
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar([str(m) for m in months], in_month)
    ax.axhline(cumulative, linestyle="--",
               label=f"Cumulative repeat by month 6: {cumulative:.2f}%")
    ax.set_xlabel("Months after first-order month")
    ax.set_ylabel("% of cohort placing another order")
    ax.set_title("Repeat purchases by cohort age (mature cohorts, "
                 "2017-01 to 2018-02)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(CHARTS / "cohort_repeat_curve.png", dpi=150)
    plt.close(fig)

    # 3) Repeat rate by first-delivery experience and first review.
    delivery = results["repeat_by_first_delivery"]
    review = results["repeat_by_first_review"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))
    axes[0].bar(delivery["first_delivery"],
                delivery["repeat_rate_180d_pct"])
    axes[0].set_ylabel("Repeat within 180 days (%)")
    axes[0].set_title("By first delivery")
    axes[1].bar(review["first_review_band"],
                review["repeat_rate_180d_pct"])
    axes[1].set_title("By first review")
    plt.setp(axes[1].get_xticklabels(), rotation=30, ha="right")
    fig.suptitle("What predicts a second order? (first orders to "
                 "2018-02-28, 180-day window)")
    fig.tight_layout()
    fig.savefig(CHARTS / "repeat_by_first_experience.png", dpi=150)
    plt.close(fig)

    print("\nCharts written to charts/: "
          "segment_customer_vs_revenue_share.png, "
          "cohort_repeat_curve.png, repeat_by_first_experience.png")


def main():
    if not WAREHOUSE.exists():
        print(f"Warehouse not found at {WAREHOUSE}.\n"
              "Run this first:  python3 src/build_warehouse.py\n"
              "(it builds data/warehouse.db from the CSVs in data/raw/)")
        return 1
    if not SQL_FILE.exists():
        print(f"SQL file not found at {SQL_FILE}.")
        return 1

    queries = parse_queries(SQL_FILE.read_text())
    print(f"Running {len(queries)} Phase 3 queries from "
          f"sql/{SQL_FILE.name} ...")
    with sqlite3.connect(WAREHOUSE) as connection:
        # Indexes make the customer self-joins (cohorts, repeat
        # windows) fast. They live in the gitignored warehouse file
        # and are recreated on every run — safe to add here.
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_fact_orders_customer "
            "ON fact_orders (customer_unique_id)")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_fact_items_order "
            "ON fact_order_items (order_id)")
        results = run_queries(connection, queries)
    reconcile(results)
    make_charts(results)
    print("\nDone. Full results in outputs/phase3_*.csv — "
          "findings write-up: docs/findings-phase3.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
