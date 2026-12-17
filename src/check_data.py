"""Phase 1 check: confirm the nine Olist CSVs are in data/raw/ and readable.

Run from the repo root:  python3 src/check_data.py
Prints row/column counts only — no analysis, no findings.
"""
from pathlib import Path
import csv
import sys

EXPECTED = [
    "olist_customers_dataset.csv",
    "olist_geolocation_dataset.csv",
    "olist_order_items_dataset.csv",
    "olist_order_payments_dataset.csv",
    "olist_order_reviews_dataset.csv",
    "olist_orders_dataset.csv",
    "olist_products_dataset.csv",
    "olist_sellers_dataset.csv",
    "product_category_name_translation.csv",
]

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"


def main() -> int:
    missing = []
    for name in EXPECTED:
        path = RAW / name
        if not path.exists():
            missing.append(name)
            print(f"MISSING  {name}")
            continue
        with path.open(newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            header = next(reader, [])
            rows = sum(1 for _ in reader)
        print(f"OK       {name}: {rows:,} rows, {len(header)} columns")
    if missing:
        print(f"\n{len(missing)} file(s) missing. Download the dataset from")
        print("https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce")
        print("and unzip the CSVs into data/raw/ (not into a subfolder).")
        return 1
    print("\nAll nine files present. Phase 1 data check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
