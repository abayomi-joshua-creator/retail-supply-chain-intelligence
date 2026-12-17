"""Phase 4b: 30/60/90-day demand forecast (Olist).

Question 6: what will demand look like over the next 30, 60 and
90 days? With monthly data that means forecasting the next three
calendar months (Sep, Oct, Nov 2018) for delivered orders and
delivered revenue (Brazilian reais, R$).

Series construction, honestly:
  * Monthly delivered orders / item revenue by purchase month.
  * Training window Jan 2017 - Aug 2018 (20 months). 2016 is sparse
    start-up data (a handful of orders, no November at all).
  * Sep-Oct 2018 purchases are EXCLUDED: delivered orders in the
    snapshot end with Aug 2018 purchases because later orders had
    not been delivered when the data was extracted. Including them
    would fake a demand crash that never happened.

Methods compared (all implemented in numpy/pandas — no statsmodels):
  * seasonal_naive   same month last year
  * moving_average_3 mean of the last 3 months, held flat
  * linear_trend     least-squares trend extrapolated
  * damped_holt      Holt exponential smoothing with a damped trend,
                     smoothing parameters chosen by grid search on
                     one-step-ahead errors

Backtest before believing anything: train on Jan 2017 - May 2018,
forecast Jun-Aug 2018, and score MAPE/MAE against what actually
happened. The method with the lowest backtest MAPE is the chosen
forecast — even if a simple baseline wins. With only 20 months that
include hyper-growth then a plateau, and one Black Friday spike,
seasonal methods have almost nothing reliable to learn from; the
backtest is there to prove that, not to hide it.

Intervals are rough residual-based ranges (forecast +/- 1.28 x
backtest RMSE, an approximate 80% band), labelled as such. They do
not include event risk such as a Black Friday surge.

Also forecasts monthly item volume for the top 5 categories with the
chosen method.

Outputs:
  outputs/phase4_demand_forecast.csv    Sep-Nov 2018, all methods
  outputs/phase4_forecast_backtest.csv  Jun-Aug 2018 holdout scores
  outputs/phase4_category_forecast.csv  top-5 category item volume
  charts/phase4_demand_forecast.png     history, holdout, forecast

Run from the repo root, after Phase 1:
    python3 src/demand_forecast.py
"""

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = REPO_ROOT / "data" / "warehouse.db"
OUTPUTS = REPO_ROOT / "outputs"
CHARTS = REPO_ROOT / "charts"

FIRST_MONTH = "2017-01-01"   # first complete, non-sparse month
LAST_MONTH = "2018-08-01"    # last month with complete deliveries
HORIZON = 3                  # 30 / 60 / 90 days = next 3 months
HOLDOUT = 3                  # backtest on Jun-Aug 2018


# ----------------------------------------------------------------------
# Forecasting methods. Each takes a 1-D array of monthly values and a
# horizon, and returns that many forecast values.
# ----------------------------------------------------------------------
def seasonal_naive(values, horizon):
    """Same month last year. Needs at least 12 months of history."""
    return np.array([values[-12 + i] for i in range(horizon)], dtype=float)


def moving_average_3(values, horizon):
    """Mean of the last 3 months, held flat."""
    return np.repeat(values[-3:].mean(), horizon)


def linear_trend(values, horizon):
    """Least-squares straight line extrapolated. Dangerous after a
    growth phase: it assumes hyper-growth continues forever."""
    x = np.arange(len(values), dtype=float)
    design = np.vstack([np.ones_like(x), x]).T
    intercept, slope = np.linalg.lstsq(design, values, rcond=None)[0]
    future_x = len(values) + np.arange(horizon)
    return intercept + slope * future_x


def _holt_run(values, horizon, alpha, beta, phi):
    """One damped-Holt pass; returns (forecast, one-step SSE)."""
    level = values[0]
    trend = values[1] - values[0]
    sse = 0.0
    for value in values[1:]:
        prediction = level + phi * trend
        sse += (value - prediction) ** 2
        previous_level = level
        level = alpha * value + (1 - alpha) * (level + phi * trend)
        trend = beta * (level - previous_level) + (1 - beta) * phi * trend
    forecast = np.array([
        level + sum(phi ** i for i in range(1, k + 1)) * trend
        for k in range(1, horizon + 1)
    ])
    return forecast, sse


def damped_holt(values, horizon):
    """Holt smoothing with damped trend; parameters by grid search
    minimising one-step-ahead squared error on the training series.
    Damping (phi < 1) stops the trend extrapolating to infinity."""
    best = None
    for alpha in (0.1, 0.3, 0.5, 0.7, 0.9):
        for beta in (0.01, 0.05, 0.1, 0.3):
            for phi in (0.8, 0.9, 0.98, 1.0):
                forecast, sse = _holt_run(values, horizon, alpha, beta, phi)
                if best is None or sse < best[0]:
                    best = (sse, forecast)
    return best[1]


METHODS = {
    "seasonal_naive": seasonal_naive,
    "moving_average_3": moving_average_3,
    "linear_trend": linear_trend,
    "damped_holt": damped_holt,
}


def load_monthly_series():
    """Monthly delivered orders + revenue, Jan 2017 - Aug 2018."""
    if not DB_PATH.exists():
        sys.exit(
            f"Warehouse not found at {DB_PATH}.\n"
            "Run Phase 1 first:  python3 src/build_warehouse.py"
        )
    with sqlite3.connect(DB_PATH) as conn:
        orders = pd.read_sql(
            "SELECT purchase_timestamp, items_total FROM fact_orders "
            "WHERE is_delivered = 1",
            conn, parse_dates=["purchase_timestamp"],
        )
    orders["month"] = orders["purchase_timestamp"].dt.to_period("M") \
        .dt.to_timestamp()
    monthly = orders.groupby("month").agg(
        orders=("items_total", "size"),
        revenue=("items_total", "sum"),
    )
    full_index = pd.date_range(FIRST_MONTH, LAST_MONTH, freq="MS")
    monthly = monthly.reindex(full_index)
    if monthly.isna().any().any():
        sys.exit("Monthly series has gaps inside the training window; "
                 "check the warehouse build before forecasting.")
    monthly.index.name = "month"
    return monthly


def backtest(series):
    """Forecast the last HOLDOUT months from everything before them."""
    values = series.values.astype(float)
    train, actual = values[:-HOLDOUT], values[-HOLDOUT:]
    rows = []
    for name, method in METHODS.items():
        forecast = method(train, HOLDOUT)
        rows.append({
            "method": name,
            "mape_pct": np.mean(np.abs(actual - forecast) / actual) * 100,
            "mae": np.mean(np.abs(actual - forecast)),
            "rmse": np.sqrt(np.mean((actual - forecast) ** 2)),
            "holdout_forecast": forecast,
        })
    return rows, actual


def main():
    OUTPUTS.mkdir(exist_ok=True)
    CHARTS.mkdir(exist_ok=True)
    monthly = load_monthly_series()
    print(f"Monthly delivered series: {monthly.index.min():%Y-%m} to "
          f"{monthly.index.max():%Y-%m} ({len(monthly)} months)")
    print(monthly.tail(6).round(0).to_string())
    print("\nSep-Oct 2018 purchases excluded: deliveries in the "
          "snapshot end with Aug 2018 purchases (extraction artefact, "
          "not a demand crash).\n")

    forecast_months = pd.date_range(
        monthly.index.max() + pd.offsets.MonthBegin(1),
        periods=HORIZON, freq="MS")
    holdout_months = monthly.index[-HOLDOUT:]

    backtest_rows, forecast_rows, chosen = [], [], {}
    for series_name in ["orders", "revenue"]:
        series = monthly[series_name]
        results, actual = backtest(series)
        # Chosen method = lowest backtest MAPE for this series.
        winner = min(results, key=lambda r: r["mape_pct"])
        chosen[series_name] = winner
        print(f"=== {series_name}: backtest Jun-Aug 2018 "
              f"(actual {np.round(actual, 0)}) ===")
        for row in sorted(results, key=lambda r: r["mape_pct"]):
            marker = "  <- chosen" if row is winner else ""
            print(f"  {row['method']:<18} MAPE {row['mape_pct']:5.1f}%  "
                  f"MAE {row['mae']:>10,.0f}{marker}")
            for month, act, fc in zip(holdout_months, actual,
                                      row["holdout_forecast"]):
                backtest_rows.append({
                    "series": series_name,
                    "month": month.strftime("%Y-%m"),
                    "method": row["method"],
                    "actual": act,
                    "forecast": fc,
                    "abs_pct_error": abs(act - fc) / act * 100,
                    "method_mape_pct": row["mape_pct"],
                    "method_mae": row["mae"],
                })
        # Refit every method on the full series and forecast ahead.
        values = series.values.astype(float)
        print(f"  Forecast Sep-Nov 2018 ({winner['method']} chosen):")
        for name, method in METHODS.items():
            forecast = method(values, HORIZON)
            # Rough ~80% band from the chosen method's backtest RMSE;
            # only attached to the chosen method's rows.
            half_width = 1.28 * winner["rmse"] if name == winner["method"] \
                else np.nan
            for i, (month, value) in enumerate(
                    zip(forecast_months, forecast)):
                forecast_rows.append({
                    "series": series_name,
                    "month": month.strftime("%Y-%m"),
                    "horizon_days": (i + 1) * 30,
                    "method": name,
                    "forecast": value,
                    "lower_80": value - half_width,
                    "upper_80": value + half_width,
                    "is_chosen_method": name == winner["method"],
                })
            if name == winner["method"]:
                for month, value in zip(forecast_months, forecast):
                    print(f"    {month:%Y-%m}: {value:,.0f} "
                          f"(rough 80% range {value - half_width:,.0f} - "
                          f"{value + half_width:,.0f})")
        print()

    pd.DataFrame(backtest_rows).to_csv(
        OUTPUTS / "phase4_forecast_backtest.csv", index=False)
    forecast_df = pd.DataFrame(forecast_rows)
    forecast_df.to_csv(OUTPUTS / "phase4_demand_forecast.csv", index=False)

    # --- Top-5 category item-volume forecasts (chosen method) --------
    # Category demand is counted in items (an order can contain items
    # from several categories), so this is item volume, not orders.
    with sqlite3.connect(DB_PATH) as conn:
        items = pd.read_sql(
            """
            SELECT o.purchase_timestamp, dp.category_en
            FROM fact_orders o
            JOIN fact_order_items i ON i.order_id = o.order_id
            JOIN dim_product dp ON dp.product_id = i.product_id
            WHERE o.is_delivered = 1 AND dp.category_en IS NOT NULL
            """,
            conn, parse_dates=["purchase_timestamp"],
        )
    items["month"] = items["purchase_timestamp"].dt.to_period("M") \
        .dt.to_timestamp()
    top_categories = items["category_en"].value_counts().head(5).index
    # Use the orders-series winner for category volume too, for one
    # consistent, backtested method across the pack.
    category_method_name = chosen["orders"]["method"]
    category_method = METHODS[category_method_name]
    category_rows = []
    print(f"Top-5 category monthly item volume "
          f"(method: {category_method_name}):")
    for category in top_categories:
        series = items[items["category_en"] == category] \
            .groupby("month").size() \
            .reindex(monthly.index, fill_value=0)
        forecast = category_method(series.values.astype(float), HORIZON)
        print(f"  {category:<28} last 3m "
              f"{series.values[-3:]} -> forecast "
              f"{np.round(forecast, 0)}")
        for i, (month, value) in enumerate(zip(forecast_months, forecast)):
            category_rows.append({
                "category": category,
                "month": month.strftime("%Y-%m"),
                "horizon_days": (i + 1) * 30,
                "method": category_method_name,
                "forecast_items": value,
            })
    pd.DataFrame(category_rows).to_csv(
        OUTPUTS / "phase4_category_forecast.csv", index=False)

    # --- Chart: history + holdout + chosen forecast -------------------
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, axes = plt.subplots(2, 1, figsize=(9, 7), sharex=True)
        for ax, series_name, ylabel in [
                (axes[0], "orders", "Delivered orders / month"),
                (axes[1], "revenue", "Delivered revenue / month (R$)")]:
            winner = chosen[series_name]
            chosen_rows = forecast_df[
                (forecast_df["series"] == series_name)
                & (forecast_df["is_chosen_method"])]
            ax.plot(monthly.index, monthly[series_name],
                    marker="o", label="actual")
            ax.plot(holdout_months, winner["holdout_forecast"],
                    marker="s", linestyle="--",
                    label=f"backtest ({winner['method']}, "
                          f"MAPE {winner['mape_pct']:.1f}%)")
            ax.plot(forecast_months, chosen_rows["forecast"],
                    marker="^", label=f"forecast ({winner['method']})")
            ax.fill_between(forecast_months, chosen_rows["lower_80"],
                            chosen_rows["upper_80"], alpha=0.2,
                            label="rough 80% range")
            ax.set_ylabel(ylabel)
            ax.legend(fontsize=8)
            ax.grid(alpha=0.3)
        axes[0].set_title("Olist monthly demand: history, backtest, "
                          "30/60/90-day forecast")
        fig.tight_layout()
        fig.savefig(CHARTS / "phase4_demand_forecast.png", dpi=150)
        plt.close(fig)
        print("\nChart written to charts/phase4_demand_forecast.png")
    except ImportError:
        print("\nmatplotlib not available — CSV outputs still written.")

    print("Forecast: outputs/phase4_demand_forecast.csv")
    print("Backtest: outputs/phase4_forecast_backtest.csv")
    print("Categories: outputs/phase4_category_forecast.csv")
    print("\nCaveat: November contains Black Friday. Nov 2017 spiked "
          "to 7,288 orders (+63% vs Oct 2017). A flat moving-average "
          "forecast will miss a repeat spike — treat November as "
          "upside risk, not as a precise prediction.")


if __name__ == "__main__":
    main()
