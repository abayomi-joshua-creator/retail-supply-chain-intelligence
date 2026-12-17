"""Phase 1: build a local SQLite warehouse from the nine raw Olist CSVs.

Run from the repo root:

    python3 src/build_warehouse.py

Reads:   data/raw/*.csv        (downloaded from Kaggle, never committed)
Writes:  data/warehouse.db     (SQLite, gitignored — rebuild any time)

Why SQLite? It is a real relational warehouse you can query with SQL,
it needs no account or server, and it runs anywhere Python runs.
Later phases can move the same star schema to a cloud warehouse;
the table design is what matters, not the engine.

Star schema built here:
    dim_customer          one row per real person (customer_unique_id)
    dim_product           one row per product, English category included
    dim_seller            one row per seller
    dim_date              one row per calendar day in the data range
    ref_geolocation_zip   one row per zip prefix (aggregated reference)
    fact_orders           one row per order
    fact_order_items      one row per item inside an order

The two rules that keep this dataset honest:
1. customer_id is unique PER ORDER. The real person is
   customer_unique_id, so dim_customer is keyed on that.
2. Payments, reviews and geolocation have many rows per order/zip.
   They are aggregated to one row BEFORE joining, so nothing
   double-counts (no "fan-out").
"""

from pathlib import Path
import sqlite3
import sys

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw"
DB_PATH = REPO_ROOT / "data" / "warehouse.db"

EXPECTED_FILES = {
    "customers": "olist_customers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "translation": "product_category_name_translation.csv",
}

ORDER_DATE_COLUMNS = [
    "order_purchase_timestamp",
    "order_approved_at",
    "order_delivered_carrier_date",
    "order_delivered_customer_date",
    "order_estimated_delivery_date",
]


# ----------------------------------------------------------------------
# Loading
# ----------------------------------------------------------------------
def load_raw_tables():
    """Read all nine CSVs, failing loudly if any file is missing."""
    missing = [name for name in EXPECTED_FILES.values()
               if not (RAW_DIR / name).exists()]
    if missing:
        print("ERROR: these raw files are missing from data/raw/:")
        for name in missing:
            print(f"  - {name}")
        print("\nDownload the dataset from")
        print("https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce")
        print("and unzip the nine CSVs directly into data/raw/ "
              "(not into a subfolder), then run this again.")
        sys.exit(1)

    tables = {}
    for key, filename in EXPECTED_FILES.items():
        # utf-8-sig strips the byte-order mark on the translation file,
        # which would otherwise corrupt its first column name.
        tables[key] = pd.read_csv(RAW_DIR / filename, encoding="utf-8-sig")
        print(f"loaded {filename}: {len(tables[key]):,} rows")
    return tables


def parse_dates(df, columns):
    """Turn text timestamps into real datetimes; bad values become NaT."""
    for column in columns:
        df[column] = pd.to_datetime(df[column], errors="coerce")
    return df


# ----------------------------------------------------------------------
# Dimension builders
# ----------------------------------------------------------------------
def build_dim_customer(customers):
    """One row per real person.

    The raw file has one row per order-specific customer_id, so a
    repeat buyer appears several times with the same
    customer_unique_id. We keep one row per unique_id. If a person's
    city/state differs between orders we keep the first seen —
    good enough for Phase 1, and documented in the schema doc.
    """
    dim = (
        customers.sort_values("customer_unique_id")
        .drop_duplicates(subset="customer_unique_id", keep="first")
        .rename(columns={
            "customer_zip_code_prefix": "zip_code_prefix",
            "customer_city": "city",
            "customer_state": "state",
        })
        [["customer_unique_id", "zip_code_prefix", "city", "state"]]
    )
    return dim.reset_index(drop=True)


def build_dim_product(products, translation):
    """One row per product, with the English category name joined in."""
    dim = products.merge(
        translation,
        on="product_category_name",
        how="left",  # keep products whose category has no translation
    )
    dim = dim.rename(columns={
        "product_category_name": "category_pt",
        "product_category_name_english": "category_en",
        "product_name_lenght": "name_length",          # raw file's spelling
        "product_description_lenght": "description_length",
        "product_photos_qty": "photos_qty",
        "product_weight_g": "weight_g",
        "product_length_cm": "length_cm",
        "product_height_cm": "height_cm",
        "product_width_cm": "width_cm",
    })
    columns = ["product_id", "category_pt", "category_en", "name_length",
               "description_length", "photos_qty", "weight_g",
               "length_cm", "height_cm", "width_cm"]
    return dim[columns].drop_duplicates(subset="product_id").reset_index(drop=True)


def build_dim_seller(sellers):
    dim = sellers.rename(columns={
        "seller_zip_code_prefix": "zip_code_prefix",
        "seller_city": "city",
        "seller_state": "state",
    })
    return dim[["seller_id", "zip_code_prefix", "city", "state"]] \
        .drop_duplicates(subset="seller_id").reset_index(drop=True)


def build_dim_date(orders):
    """One row per calendar day from first purchase to last estimate."""
    start = orders["order_purchase_timestamp"].min().normalize()
    end = orders["order_estimated_delivery_date"].max().normalize()
    days = pd.date_range(start=start, end=end, freq="D")
    dim = pd.DataFrame({"date": days})
    dim["year"] = dim["date"].dt.year
    dim["month"] = dim["date"].dt.month
    dim["month_name"] = dim["date"].dt.month_name()
    dim["quarter"] = dim["date"].dt.quarter
    dim["day"] = dim["date"].dt.day
    dim["day_of_week"] = dim["date"].dt.day_name()
    dim["is_weekend"] = (dim["date"].dt.weekday >= 5).astype(int)
    dim["date"] = dim["date"].dt.strftime("%Y-%m-%d")
    return dim


def build_ref_geolocation(geolocation):
    """Aggregate ~1M coordinate rows to one row per zip prefix.

    Joining the raw file to orders would multiply every order by the
    number of coordinate rows for its zip. Averaging first means a
    later join can never fan out.
    """
    ref = (
        geolocation.groupby("geolocation_zip_code_prefix")
        .agg(
            latitude=("geolocation_lat", "mean"),
            longitude=("geolocation_lng", "mean"),
            city=("geolocation_city", "first"),
            state=("geolocation_state", "first"),
            coordinate_records=("geolocation_lat", "size"),
        )
        .reset_index()
        .rename(columns={"geolocation_zip_code_prefix": "zip_code_prefix"})
    )
    return ref


# ----------------------------------------------------------------------
# Fact builders
# ----------------------------------------------------------------------
def build_fact_orders(orders, customers, payments, reviews, order_items):
    """One row per order — payments/reviews aggregated before joining."""
    fact = orders.copy()

    # Map each order to the real person behind its per-order customer_id.
    customer_map = customers[["customer_id", "customer_unique_id"]] \
        .drop_duplicates(subset="customer_id")
    fact = fact.merge(customer_map, on="customer_id", how="left")

    # An order can have several payment records (e.g. voucher + card).
    # Sum them to one payment_total per order first.
    payment_totals = (
        payments.groupby("order_id")
        .agg(payment_total=("payment_value", "sum"),
             payment_count=("payment_value", "size"),
             max_installments=("payment_installments", "max"))
        .reset_index()
    )
    fact = fact.merge(payment_totals, on="order_id", how="left")

    # An order can also have more than one review row; average the score.
    review_summary = (
        reviews.groupby("order_id")
        .agg(review_score=("review_score", "mean"),
             review_count=("review_score", "size"))
        .reset_index()
    )
    fact = fact.merge(review_summary, on="order_id", how="left")

    # Item count per order (the item detail lives in fact_order_items).
    item_counts = (
        order_items.groupby("order_id")
        .agg(item_count=("order_item_id", "size"),
             items_total=("price", "sum"),
             freight_total=("freight_value", "sum"))
        .reset_index()
    )
    fact = fact.merge(item_counts, on="order_id", how="left")

    # Delivery measures. "Late" only makes sense for delivered orders:
    # delivered after the estimated date. Undelivered orders get NULL
    # (None) so they are excluded from late-rate averages, not counted
    # as on time.
    fact["is_delivered"] = (
        fact["order_status"].eq("delivered")
        & fact["order_delivered_customer_date"].notna()
    ).astype(int)

    delivered = fact["is_delivered"].eq(1)
    fact["is_late"] = None
    fact.loc[delivered, "is_late"] = (
        fact.loc[delivered, "order_delivered_customer_date"]
        > fact.loc[delivered, "order_estimated_delivery_date"]
    ).astype(int)

    fact["delivery_days"] = (
        fact["order_delivered_customer_date"]
        - fact["order_purchase_timestamp"]
    ).dt.total_seconds() / 86400
    fact["days_vs_estimate"] = (
        fact["order_delivered_customer_date"]
        - fact["order_estimated_delivery_date"]
    ).dt.total_seconds() / 86400
    fact["purchase_date"] = fact["order_purchase_timestamp"].dt.strftime("%Y-%m-%d")

    fact = fact.rename(columns={
        "order_purchase_timestamp": "purchase_timestamp",
        "order_approved_at": "approved_timestamp",
        "order_delivered_carrier_date": "delivered_carrier_timestamp",
        "order_delivered_customer_date": "delivered_customer_timestamp",
        "order_estimated_delivery_date": "estimated_delivery_timestamp",
    })
    columns = [
        "order_id", "customer_unique_id", "order_status", "purchase_date",
        "purchase_timestamp", "approved_timestamp",
        "delivered_carrier_timestamp", "delivered_customer_timestamp",
        "estimated_delivery_timestamp", "is_delivered", "is_late",
        "delivery_days", "days_vs_estimate", "item_count", "items_total",
        "freight_total", "payment_total", "payment_count",
        "max_installments", "review_score", "review_count",
    ]
    return fact[columns].reset_index(drop=True)


def build_fact_order_items(order_items):
    """One row per item inside an order — the finest grain we keep."""
    fact = order_items.rename(columns={
        "shipping_limit_date": "shipping_limit_timestamp",
        "freight_value": "freight",
    })
    columns = ["order_id", "order_item_id", "product_id", "seller_id",
               "shipping_limit_timestamp", "price", "freight"]
    return fact[columns].reset_index(drop=True)


# ----------------------------------------------------------------------
# Writing to SQLite
# ----------------------------------------------------------------------
TABLE_DDL = {
    "dim_customer": """
        CREATE TABLE dim_customer (
            customer_unique_id TEXT PRIMARY KEY,
            zip_code_prefix INTEGER,
            city TEXT,
            state TEXT
        )""",
    "dim_product": """
        CREATE TABLE dim_product (
            product_id TEXT PRIMARY KEY,
            category_pt TEXT,
            category_en TEXT,
            name_length REAL,
            description_length REAL,
            photos_qty REAL,
            weight_g REAL,
            length_cm REAL,
            height_cm REAL,
            width_cm REAL
        )""",
    "dim_seller": """
        CREATE TABLE dim_seller (
            seller_id TEXT PRIMARY KEY,
            zip_code_prefix INTEGER,
            city TEXT,
            state TEXT
        )""",
    "dim_date": """
        CREATE TABLE dim_date (
            date TEXT PRIMARY KEY,
            year INTEGER,
            month INTEGER,
            month_name TEXT,
            quarter INTEGER,
            day INTEGER,
            day_of_week TEXT,
            is_weekend INTEGER
        )""",
    "ref_geolocation_zip": """
        CREATE TABLE ref_geolocation_zip (
            zip_code_prefix INTEGER PRIMARY KEY,
            latitude REAL,
            longitude REAL,
            city TEXT,
            state TEXT,
            coordinate_records INTEGER
        )""",
    "fact_orders": """
        CREATE TABLE fact_orders (
            order_id TEXT PRIMARY KEY,
            customer_unique_id TEXT REFERENCES dim_customer(customer_unique_id),
            order_status TEXT,
            purchase_date TEXT REFERENCES dim_date(date),
            purchase_timestamp TEXT,
            approved_timestamp TEXT,
            delivered_carrier_timestamp TEXT,
            delivered_customer_timestamp TEXT,
            estimated_delivery_timestamp TEXT,
            is_delivered INTEGER,
            is_late INTEGER,
            delivery_days REAL,
            days_vs_estimate REAL,
            item_count INTEGER,
            items_total REAL,
            freight_total REAL,
            payment_total REAL,
            payment_count INTEGER,
            max_installments INTEGER,
            review_score REAL,
            review_count INTEGER
        )""",
    "fact_order_items": """
        CREATE TABLE fact_order_items (
            order_id TEXT REFERENCES fact_orders(order_id),
            order_item_id INTEGER,
            product_id TEXT REFERENCES dim_product(product_id),
            seller_id TEXT REFERENCES dim_seller(seller_id),
            shipping_limit_timestamp TEXT,
            price REAL,
            freight REAL,
            PRIMARY KEY (order_id, order_item_id)
        )""",
}


def write_warehouse(tables):
    """Recreate data/warehouse.db from scratch (idempotent rebuild)."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()  # fresh build every run — no stale half-states

    connection = sqlite3.connect(DB_PATH)
    try:
        for name, ddl in TABLE_DDL.items():
            connection.execute(ddl)
            frame = tables[name].copy()
            # SQLite stores timestamps as ISO text; convert datetimes.
            for column in frame.columns:
                if pd.api.types.is_datetime64_any_dtype(frame[column]):
                    frame[column] = frame[column].dt.strftime("%Y-%m-%d %H:%M:%S")
            frame.to_sql(name, connection, if_exists="append", index=False)
        connection.commit()
    finally:
        connection.close()


# ----------------------------------------------------------------------
# Summary and data-quality checks
# ----------------------------------------------------------------------
def check(label, problem_count):
    status = "PASS" if problem_count == 0 else "WARN"
    print(f"  [{status}] {label}: {problem_count:,}")
    return problem_count


def print_summary(tables, raw):
    print("\n=== Warehouse summary ===")
    for name, frame in tables.items():
        print(f"  {name:<22} {len(frame):>10,} rows")

    fact = tables["fact_orders"]
    purchase = pd.to_datetime(fact["purchase_timestamp"])
    print(f"\n  Order purchase range: {purchase.min()} to {purchase.max()}")
    print("  (First/last months are partial — flag them in trend work.)")

    delivered = fact[fact["is_delivered"] == 1]
    late_rate = delivered["is_late"].mean() * 100
    print(f"  Delivered orders: {len(delivered):,} of {len(fact):,}")
    print(f"  Late among delivered: {late_rate:.1f}% "
          f"({int(delivered['is_late'].sum()):,} orders)")

    print("\n=== Data-quality checks (0 problems = PASS) ===")
    check("duplicate customer_unique_id in dim_customer",
          tables["dim_customer"]["customer_unique_id"].duplicated().sum())
    check("duplicate order_id in fact_orders",
          fact["order_id"].duplicated().sum())
    check("duplicate (order_id, order_item_id) in fact_order_items",
          tables["fact_order_items"]
          .duplicated(subset=["order_id", "order_item_id"]).sum())
    check("fact_orders rows with no matching customer",
          (~fact["customer_unique_id"]
           .isin(tables["dim_customer"]["customer_unique_id"])).sum())
    items = tables["fact_order_items"]
    check("order items with no matching order",
          (~items["order_id"].isin(fact["order_id"])).sum())
    check("order items with no matching product",
          (~items["product_id"]
           .isin(tables["dim_product"]["product_id"])).sum())
    check("order items with no matching seller",
          (~items["seller_id"]
           .isin(tables["dim_seller"]["seller_id"])).sum())
    check("orders missing a purchase timestamp",
          fact["purchase_timestamp"].isna().sum())
    check("delivered-status orders missing a delivered timestamp",
          ((fact["order_status"] == "delivered")
           & fact["delivered_customer_timestamp"].isna()).sum())
    check("delivered orders missing an estimated date",
          (delivered["estimated_delivery_timestamp"].isna()).sum())
    print("\nWARN is not always a bug — it flags rows to exclude or "
          "explain in analysis (e.g. cancelled orders have no "
          "delivery date by design).")


def main():
    raw = load_raw_tables()

    # Clean types once, up front, so builders stay simple.
    raw["orders"] = parse_dates(raw["orders"], ORDER_DATE_COLUMNS)
    raw["order_items"] = parse_dates(raw["order_items"], ["shipping_limit_date"])
    for column in ["price", "freight_value"]:
        raw["order_items"][column] = pd.to_numeric(
            raw["order_items"][column], errors="coerce")
    raw["payments"]["payment_value"] = pd.to_numeric(
        raw["payments"]["payment_value"], errors="coerce")
    raw["reviews"]["review_score"] = pd.to_numeric(
        raw["reviews"]["review_score"], errors="coerce")

    tables = {
        "dim_customer": build_dim_customer(raw["customers"]),
        "dim_product": build_dim_product(raw["products"], raw["translation"]),
        "dim_seller": build_dim_seller(raw["sellers"]),
        "dim_date": build_dim_date(raw["orders"]),
        "ref_geolocation_zip": build_ref_geolocation(raw["geolocation"]),
        "fact_orders": build_fact_orders(
            raw["orders"], raw["customers"], raw["payments"],
            raw["reviews"], raw["order_items"]),
        "fact_order_items": build_fact_order_items(raw["order_items"]),
    }

    write_warehouse(tables)
    print_summary(tables, raw)
    print(f"\nWarehouse written to {DB_PATH}")
    print("Query it with any SQLite tool, or from Python: "
          "sqlite3.connect('data/warehouse.db')")
    return 0


if __name__ == "__main__":
    sys.exit(main())
