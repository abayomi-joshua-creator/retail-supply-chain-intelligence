"""Phase 4a: predict late delivery at dispatch time (Olist).

Question 7: which orders are at risk of being delivered late?

The model scores an order at the moment the seller hands it to the
carrier ("dispatch"). Every feature must be knowable at that moment:

  USED     dispatch delay so far, the estimated delivery window, days
           of buffer remaining until the estimate, customer/seller
           state, same-state flag, straight-line distance proxy,
           primary category, basket/freight values, item count,
           purchase month/weekday, and the seller's historical late
           rate computed ONLY from that seller's orders that had
           already been delivered before this order was dispatched.

  NOT USED delivered timestamp, actual delivery days, review score,
           days vs estimate — all only known after the outcome.
           Using them would be leakage: great offline scores, useless
           in production.

Evaluation is time-based, not random: train on purchases before
2018-06-01, test on purchases from 2018-06-01. A random split would
let the model "learn the future" (e.g. the Feb-Mar 2018 late spike)
and overstate real performance.

Two models are compared:
  * Logistic regression — interpretable; coefficients read as odds.
  * HistGradientBoosting — tree ensemble; usually ranks risk better.

Outputs (outputs/ and charts/):
  phase4_model_metrics.csv       AUC, PR-AUC, Brier, top-decile/
                                 quintile precision & recall, confusion
                                 counts at the top-decile threshold
  phase4_risk_deciles.csv        predicted vs actual late rate by
                                 risk decile (calibration check)
  phase4_feature_importance.csv  logistic coefficients + permutation
                                 importance for the tree model
  charts/phase4_roc_curve.png
  charts/phase4_risk_deciles.png

Run from the repo root, after Phase 1 has built the warehouse:
    python3 src/late_delivery_model.py
"""

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

try:
    from sklearn.compose import ColumnTransformer
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.inspection import permutation_importance
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import (average_precision_score, brier_score_loss,
                                 roc_auc_score, roc_curve)
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler
except ImportError:
    sys.exit(
        "scikit-learn is not installed in this Python environment.\n"
        "Install the project requirements first:\n"
        "    pip install -r requirements.txt\n"
        "(or just:  pip install scikit-learn)"
    )

REPO_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = REPO_ROOT / "data" / "warehouse.db"
OUTPUTS = REPO_ROOT / "outputs"
CHARTS = REPO_ROOT / "charts"

# Time-based split: last ~3 months of delivered purchases are the test
# set, mimicking "train on the past, score the future".
SPLIT_DATE = "2018-06-01"
RANDOM_STATE = 42

NUMERIC_FEATURES = [
    "dispatch_days",            # purchase -> carrier handover
    "estimated_window_days",    # purchase -> estimated delivery
    "remaining_buffer_days",    # carrier handover -> estimated delivery
    "item_count",
    "log_items_total",
    "log_freight_total",
    "freight_share",            # freight / (items + freight)
    "primary_weight_g",
    "log_distance_km",          # zip-prefix straight-line proxy
    "same_state",               # seller state == customer state
    "purchase_month",
    "purchase_weekday",
    "log_seller_prior_orders",  # seller orders delivered before dispatch
    "seller_prior_late_rate",   # smoothed, prior deliveries only
]
CATEGORICAL_FEATURES = ["customer_state", "seller_state", "primary_category"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES


def load_orders():
    """Delivered orders with dispatch-time features from the warehouse.

    The primary item (first item of the order) supplies seller and
    category; most orders have a single item (mean 1.14), and using
    the first item keeps one row per order with no fan-out.
    """
    if not DB_PATH.exists():
        sys.exit(
            f"Warehouse not found at {DB_PATH}.\n"
            "Run Phase 1 first:  python3 src/build_warehouse.py"
        )
    query = """
        WITH primary_item AS (
            SELECT *, ROW_NUMBER() OVER (
                PARTITION BY order_id ORDER BY order_item_id
            ) AS rn
            FROM fact_order_items
        )
        SELECT
            o.order_id, o.is_late, o.item_count, o.items_total,
            o.freight_total, o.purchase_timestamp,
            o.delivered_carrier_timestamp,
            o.delivered_customer_timestamp,
            o.estimated_delivery_timestamp,
            dc.state AS customer_state,
            ds.state AS seller_state,
            p.seller_id,
            dp.category_en AS primary_category,
            dp.weight_g AS primary_weight_g,
            cg.latitude AS customer_lat, cg.longitude AS customer_lon,
            sg.latitude AS seller_lat, sg.longitude AS seller_lon
        FROM fact_orders o
        JOIN dim_customer dc
          ON dc.customer_unique_id = o.customer_unique_id
        LEFT JOIN primary_item p
          ON p.order_id = o.order_id AND p.rn = 1
        LEFT JOIN dim_seller ds ON ds.seller_id = p.seller_id
        LEFT JOIN dim_product dp ON dp.product_id = p.product_id
        LEFT JOIN ref_geolocation_zip cg
          ON cg.zip_code_prefix = dc.zip_code_prefix
        LEFT JOIN ref_geolocation_zip sg
          ON sg.zip_code_prefix = ds.zip_code_prefix
        WHERE o.is_delivered = 1
    """
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql(
            query, conn,
            parse_dates=["purchase_timestamp", "delivered_carrier_timestamp",
                         "delivered_customer_timestamp",
                         "estimated_delivery_timestamp"],
        )
    return df


def add_seller_history(df):
    """Seller late rate from orders DELIVERED before this dispatch.

    This is the leakage-safe way to use seller history: at dispatch
    time, the only outcomes you can know are orders already delivered.
    For each seller we sort their deliveries and, for every order,
    count how many of that seller's orders were delivered strictly
    before this order's carrier handover, and how many were late.
    The rate is smoothed toward ~8% (the overall late rate) so a
    seller with one prior late order does not look like 100% risk:
    rate = (prior_late + 1) / (prior_orders + 12).
    """
    df = df.sort_values("delivered_carrier_timestamp").reset_index(drop=True)
    prior_orders = np.zeros(len(df))
    prior_late = np.zeros(len(df))
    for _, group in df.groupby("seller_id", sort=False):
        delivered = group.sort_values("delivered_customer_timestamp")
        delivered_times = delivered["delivered_customer_timestamp"].values \
            .astype("datetime64[ns]")
        cumulative_late = np.concatenate(
            [[0], np.cumsum(delivered["is_late"].values)])
        # Number of this seller's deliveries strictly before dispatch.
        idx = np.searchsorted(
            delivered_times,
            group["delivered_carrier_timestamp"].values
            .astype("datetime64[ns]"),
            side="left",
        )
        prior_orders[group.index] = idx
        prior_late[group.index] = cumulative_late[idx]
    df["seller_prior_orders"] = prior_orders
    df["seller_prior_late_rate"] = (prior_late + 1) / (prior_orders + 12)
    return df


def build_features(df):
    """Derive dispatch-time features. Nothing here uses the outcome."""
    df = df.copy()
    # One delivered order has no carrier timestamp; it cannot be
    # scored at dispatch, so it is dropped and reported.
    missing_dispatch = df["delivered_carrier_timestamp"].isna().sum()
    df = df[df["delivered_carrier_timestamp"].notna()].copy()
    if missing_dispatch:
        print(f"Dropped {missing_dispatch} delivered order(s) with no "
              "carrier/dispatch timestamp (cannot score at dispatch).")

    seconds_per_day = 86400
    # A few timestamps imply dispatch before purchase (data errors);
    # clip at 0, and cap extreme delays at 60 days so outliers do not
    # dominate the logistic regression.
    df["dispatch_days"] = (
        (df["delivered_carrier_timestamp"] - df["purchase_timestamp"])
        .dt.total_seconds() / seconds_per_day
    ).clip(lower=0, upper=60)
    df["estimated_window_days"] = (
        df["estimated_delivery_timestamp"] - df["purchase_timestamp"]
    ).dt.total_seconds() / seconds_per_day
    # Buffer left when the carrier takes over. Negative means the
    # order was already past its estimate at dispatch — knowable at
    # dispatch time, and a legitimate, powerful risk signal.
    df["remaining_buffer_days"] = (
        df["estimated_delivery_timestamp"]
        - df["delivered_carrier_timestamp"]
    ).dt.total_seconds() / seconds_per_day

    df["log_items_total"] = np.log1p(df["items_total"])
    df["log_freight_total"] = np.log1p(df["freight_total"])
    df["freight_share"] = df["freight_total"] / (
        df["items_total"] + df["freight_total"])
    df["same_state"] = (df["customer_state"] == df["seller_state"]).astype(int)
    df["purchase_month"] = df["purchase_timestamp"].dt.month
    df["purchase_weekday"] = df["purchase_timestamp"].dt.dayofweek

    # Straight-line distance between zip-prefix centroids (haversine).
    lat1, lon1, lat2, lon2 = map(
        np.radians,
        [df["customer_lat"], df["customer_lon"],
         df["seller_lat"], df["seller_lon"]],
    )
    a = (np.sin((lat2 - lat1) / 2) ** 2
         + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2)
    df["distance_km"] = 6371 * 2 * np.arcsin(np.sqrt(a))
    df["log_distance_km"] = np.log1p(df["distance_km"])

    df = add_seller_history(df)
    df["log_seller_prior_orders"] = np.log1p(df["seller_prior_orders"])
    return df


def make_pipeline(model, scale_numeric):
    """Impute + one-hot encode; scale numerics for logistic regression.

    Rare categories (<100 train orders) are grouped by the encoder so
    the model does not memorise tiny states/categories.
    """
    numeric_steps = [("imputer", SimpleImputer(strategy="median"))]
    if scale_numeric:
        numeric_steps.append(("scaler", StandardScaler()))
    preprocessor = ColumnTransformer([
        ("num", Pipeline(numeric_steps), NUMERIC_FEATURES),
        ("cat", Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore",
                                     min_frequency=100,
                                     sparse_output=False)),
        ]), CATEGORICAL_FEATURES),
    ])
    return Pipeline([("preprocess", preprocessor), ("model", model)])


def evaluate(name, y_true, y_prob):
    """Ranking + operational metrics at top-decile/quintile flags.

    Operations cannot act on a probability alone; they act on a
    worklist. So the headline operational question is: if we flag
    the riskiest 10% (or 20%) of orders at dispatch, what share of
    flagged orders really go late (precision), and what share of all
    late orders do we catch (recall)?
    """
    y_true = np.asarray(y_true)
    order = np.argsort(-y_prob)
    metrics = {
        "model": name,
        "test_orders": len(y_true),
        "test_late_orders": int(y_true.sum()),
        "test_base_late_rate": y_true.mean(),
        "roc_auc": roc_auc_score(y_true, y_prob),
        "pr_auc": average_precision_score(y_true, y_prob),
        "brier_score": brier_score_loss(y_true, y_prob),
        "mean_predicted_probability": y_prob.mean(),
    }
    for label, fraction in [("top_decile", 0.10), ("top_quintile", 0.20)]:
        k = int(round(len(y_true) * fraction))
        flagged = order[:k]
        metrics[f"{label}_threshold"] = y_prob[flagged].min()
        metrics[f"{label}_precision"] = y_true[flagged].mean()
        metrics[f"{label}_recall"] = y_true[flagged].sum() / y_true.sum()
    # Confusion counts at the top-decile threshold.
    threshold = metrics["top_decile_threshold"]
    predicted = (y_prob >= threshold).astype(int)
    metrics["confusion_threshold"] = threshold
    metrics["true_positives"] = int(((predicted == 1) & (y_true == 1)).sum())
    metrics["false_positives"] = int(((predicted == 1) & (y_true == 0)).sum())
    metrics["false_negatives"] = int(((predicted == 0) & (y_true == 1)).sum())
    metrics["true_negatives"] = int(((predicted == 0) & (y_true == 0)).sum())
    return metrics


def risk_deciles(name, y_true, y_prob):
    """Predicted vs actual late rate by risk decile (calibration)."""
    frame = pd.DataFrame({"actual": np.asarray(y_true), "prob": y_prob})
    frame["decile"] = pd.qcut(frame["prob"], 10, labels=False,
                               duplicates="drop") + 1
    grouped = frame.groupby("decile").agg(
        orders=("actual", "size"),
        mean_predicted_probability=("prob", "mean"),
        actual_late_rate=("actual", "mean"),
        late_orders=("actual", "sum"),
    ).reset_index()
    grouped.insert(0, "model", name)
    return grouped


def main():
    OUTPUTS.mkdir(exist_ok=True)
    CHARTS.mkdir(exist_ok=True)

    df = build_features(load_orders())
    train = df[df["purchase_timestamp"] < SPLIT_DATE]
    test = df[df["purchase_timestamp"] >= SPLIT_DATE]
    print(f"Delivered orders scored: {len(df):,}")
    print(f"Train (purchases before {SPLIT_DATE}): {len(train):,} orders, "
          f"late rate {train['is_late'].mean():.1%}")
    print(f"Test  (purchases from   {SPLIT_DATE}): {len(test):,} orders, "
          f"late rate {test['is_late'].mean():.1%}")
    print("Note the base-rate drift: the test period is calmer than "
          "training (which contains the Feb-Mar 2018 late spike), so "
          "predicted probabilities will run high. Ranking quality "
          "(AUC, top-decile capture) is the fairer test.\n")

    models = {
        "logistic_regression": make_pipeline(
            LogisticRegression(max_iter=1000), scale_numeric=True),
        "hist_gradient_boosting": make_pipeline(
            HistGradientBoostingClassifier(random_state=RANDOM_STATE),
            scale_numeric=False),
    }

    all_metrics, all_deciles, probabilities = [], [], {}
    fitted = {}
    for name, pipeline in models.items():
        pipeline.fit(train[FEATURES], train["is_late"])
        prob = pipeline.predict_proba(test[FEATURES])[:, 1]
        fitted[name] = pipeline
        probabilities[name] = prob
        metrics = evaluate(name, test["is_late"], prob)
        all_metrics.append(metrics)
        all_deciles.append(risk_deciles(name, test["is_late"], prob))
        print(f"=== {name} ===")
        print(f"  ROC-AUC {metrics['roc_auc']:.3f}   "
              f"PR-AUC {metrics['pr_auc']:.3f}   "
              f"Brier {metrics['brier_score']:.4f}")
        print(f"  Flag riskiest 10%: precision "
              f"{metrics['top_decile_precision']:.1%} "
              f"(vs {metrics['test_base_late_rate']:.1%} base rate), "
              f"recall {metrics['top_decile_recall']:.1%} of all late orders")
        print(f"  Flag riskiest 20%: precision "
              f"{metrics['top_quintile_precision']:.1%}, "
              f"recall {metrics['top_quintile_recall']:.1%}\n")

    metrics_df = pd.DataFrame(all_metrics)
    metrics_df.to_csv(OUTPUTS / "phase4_model_metrics.csv", index=False)
    deciles_df = pd.concat(all_deciles, ignore_index=True)
    deciles_df.to_csv(OUTPUTS / "phase4_risk_deciles.csv", index=False)

    # --- Feature importance -------------------------------------------
    # Logistic coefficients: positive = higher late odds, holding the
    # rest fixed. Numerics are standardised, so magnitudes compare.
    logreg = fitted["logistic_regression"]
    feature_names = logreg.named_steps["preprocess"].get_feature_names_out()
    coefficients = pd.DataFrame({
        "feature": [name.split("__", 1)[-1] for name in feature_names],
        "logistic_coefficient": logreg.named_steps["model"].coef_[0],
    })
    coefficients["odds_ratio"] = np.exp(coefficients["logistic_coefficient"])

    # Permutation importance for the tree model: shuffle one feature
    # at a time on the test set and measure the AUC drop. Bigger drop
    # = the model relies on that feature more.
    print("Measuring permutation importance (tree model)...")
    permutation = permutation_importance(
        fitted["hist_gradient_boosting"], test[FEATURES], test["is_late"],
        n_repeats=3, random_state=RANDOM_STATE, scoring="roc_auc",
    )
    importance = pd.DataFrame({
        "feature": FEATURES,
        "permutation_auc_drop": permutation.importances_mean,
    })
    importance = importance.merge(
        coefficients, on="feature", how="outer")
    importance = importance.sort_values(
        "permutation_auc_drop", ascending=False)
    importance.to_csv(OUTPUTS / "phase4_feature_importance.csv", index=False)
    print(importance.head(10).round(3).to_string(index=False))
    print("\nStrongest logistic coefficients (odds ratios):")
    print(coefficients.reindex(
        coefficients["logistic_coefficient"].abs()
        .sort_values(ascending=False).index).head(10)
        .round(3).to_string(index=False))

    # --- Charts ---------------------------------------------------------
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(7, 5))
        for name, prob in probabilities.items():
            fpr, tpr, _ = roc_curve(test["is_late"], prob)
            auc = roc_auc_score(test["is_late"], prob)
            ax.plot(fpr, tpr, label=f"{name} (AUC {auc:.3f})")
        ax.plot([0, 1], [0, 1], linestyle="--", color="grey",
                label="random ranking (AUC 0.500)")
        ax.set_xlabel("False positive rate")
        ax.set_ylabel("True positive rate (share of late orders caught)")
        ax.set_title("Late-delivery risk ranking — test period "
                     f"(purchases from {SPLIT_DATE})")
        ax.legend(loc="lower right")
        fig.tight_layout()
        fig.savefig(CHARTS / "phase4_roc_curve.png", dpi=150)
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(7, 5))
        for name, group in deciles_df.groupby("model"):
            ax.plot(group["decile"], group["actual_late_rate"] * 100,
                    marker="o", label=f"{name}: actual")
            ax.plot(group["decile"],
                    group["mean_predicted_probability"] * 100,
                    marker="s", linestyle="--", label=f"{name}: predicted")
        ax.axhline(test["is_late"].mean() * 100, color="grey",
                   linestyle=":", label="test base rate")
        ax.set_xlabel("Risk decile (1 = safest, 10 = riskiest)")
        ax.set_ylabel("Late rate (%)")
        ax.set_xticks(range(1, 11))
        ax.set_title("Predicted vs actual late rate by risk decile")
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(CHARTS / "phase4_risk_deciles.png", dpi=150)
        plt.close(fig)
        print("\nCharts written to charts/phase4_roc_curve.png and "
              "charts/phase4_risk_deciles.png")
    except ImportError:
        print("\nmatplotlib not available — CSV outputs still written.")

    print("Metrics: outputs/phase4_model_metrics.csv")
    print("Deciles: outputs/phase4_risk_deciles.csv")
    print("Importance: outputs/phase4_feature_importance.csv")


if __name__ == "__main__":
    main()
