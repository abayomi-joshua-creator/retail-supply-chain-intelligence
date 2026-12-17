"""
Phase 2 runner — execute sql/business_questions.sql against the warehouse.

What it does, step by step:
  1. Checks data/warehouse.db exists (run build_warehouse.py first if not).
  2. Reads sql/business_questions.sql and splits it into named queries
     using the "-- @query: name" markers in that file. The .sql file is
     the single source of truth — no SQL is duplicated in Python, so the
     two can never drift apart.
  3. Runs each query, saves the full result to outputs/phase2_<name>.csv,
     and prints the top rows so you can see the headline answer in the
     terminal without opening the CSVs.
  4. Draws three charts into charts/ from the query results (monthly
     revenue trend, late rate by customer state, review score by
     delivery band). Charts are skipped with a message if matplotlib
     is not installed — the CSVs are the important output.

Currency note: every money value is Brazilian reais (R$), not USD.
Only stdlib + pandas (+ matplotlib for charts) are used.
"""

import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd

# Paths are relative to the repo root (the folder containing src/),
# so the script works wherever the repo is cloned.
REPO_ROOT = Path(__file__).resolve().parent.parent
WAREHOUSE = REPO_ROOT / "data" / "warehouse.db"
SQL_FILE = REPO_ROOT / "sql" / "business_questions.sql"
OUTPUTS = REPO_ROOT / "outputs"
CHARTS = REPO_ROOT / "charts"

# How many rows of each result to print as the "headline" preview.
PREVIEW_ROWS = 10


def parse_queries(sql_text):
    """Split the .sql file into {name: sql} using '-- @query: name' markers.

    Comment lines inside a query are kept (SQLite ignores them); only
    the marker line itself is consumed as the query name.
    """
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
        out_path = OUTPUTS / f"phase2_{name}.csv"
        frame.to_csv(out_path, index=False)
        print(f"\n=== {name} ({len(frame)} rows -> outputs/{out_path.name}) ===")
        # to_string keeps the preview aligned and readable in Terminal.
        print(frame.head(PREVIEW_ROWS).to_string(index=False))
    return results


def make_charts(results):
    """Draw three charts from results already computed above.

    Kept deliberately simple and honest: partial months are dropped
    from the trend chart (they would fake a crash at both ends), and
    every axis is labelled with units (R$, %).
    """
    try:
        import matplotlib
        matplotlib.use("Agg")  # no display needed; save straight to PNG
        import matplotlib.pyplot as plt
    except ImportError:
        print("\nmatplotlib not installed — skipping charts "
              "(pip install matplotlib to enable them).")
        return

    CHARTS.mkdir(exist_ok=True)

    # 1) Monthly revenue with 3-month rolling average.
    trend = results["monthly_trend_rolling"]
    trend = trend[trend["month_flag"] == ""]
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(trend["purchase_month"], trend["revenue_brl"] / 1e6,
            marker="o", label="Monthly revenue")
    ax.plot(trend["purchase_month"],
            trend["revenue_3m_rolling_avg_brl"] / 1e6,
            linewidth=2.5, label="3-month rolling average")
    ax.set_ylabel("Revenue (R$ millions, delivered orders)")
    ax.set_xlabel("Purchase month (sparse 2016 and partial Oct 2018 excluded)")
    ax.set_title("Olist monthly revenue, 2016-2018")
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    ax.legend()
    fig.tight_layout()
    fig.savefig(CHARTS / "monthly_revenue_trend.png", dpi=150)
    plt.close(fig)

    # 2) Late rate by customer state: worst 8 vs best 8 (min 200 orders
    #    is already enforced in the SQL).
    states = results["q8_geography_states"].sort_values("late_rate_pct")
    shown = pd.concat([states.head(8), states.tail(8)])
    fig, ax = plt.subplots(figsize=(10, 5))
    colours = ["#c0392b" if v >= 8.1 else "#2471a3"
               for v in shown["late_rate_pct"]]
    ax.barh(shown["customer_state"], shown["late_rate_pct"], color=colours)
    ax.axvline(8.1, linestyle="--", color="grey",
               label="Overall late rate 8.1%")
    ax.set_xlabel("Late deliveries (% of delivered orders)")
    ax.set_title("Late rate by customer state — best 8 vs worst 8")
    ax.legend()
    fig.tight_layout()
    fig.savefig(CHARTS / "late_rate_by_state.png", dpi=150)
    plt.close(fig)

    # 3) Review score by delivery band (Q4's story in one picture).
    bands = results["q4_review_by_delivery_band"]
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.bar(bands["delivery_band"], bands["avg_review_score"],
           color="#2471a3")
    ax.set_ylim(0, 5)
    ax.set_ylabel("Average review score (1-5)")
    ax.set_title("Customer satisfaction collapses when delivery is late")
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    fig.tight_layout()
    fig.savefig(CHARTS / "review_by_delivery_band.png", dpi=150)
    plt.close(fig)

    print("\nCharts written to charts/: monthly_revenue_trend.png, "
          "late_rate_by_state.png, review_by_delivery_band.png")


def main():
    if not WAREHOUSE.exists():
        print("ERROR: data/warehouse.db not found.\n"
              "Build it first:\n"
              "  python3 src/check_data.py\n"
              "  python3 src/build_warehouse.py\n"
              "(The nine Olist CSVs must be in data/raw/ — see README.)")
        return 1
    if not SQL_FILE.exists():
        print(f"ERROR: {SQL_FILE} not found. Run from the repo root "
              "with the Phase 2 pack unzipped over the project.")
        return 1

    queries = parse_queries(SQL_FILE.read_text(encoding="utf-8"))
    if not queries:
        print("ERROR: no '-- @query:' markers found in the SQL file.")
        return 1
    print(f"Found {len(queries)} queries in sql/business_questions.sql")

    connection = sqlite3.connect(WAREHOUSE)
    try:
        results = run_queries(connection, queries)
    finally:
        connection.close()

    make_charts(results)
    print("\nDone. Full results are in outputs/phase2_*.csv — "
          "findings write-up: docs/findings-phase2.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
