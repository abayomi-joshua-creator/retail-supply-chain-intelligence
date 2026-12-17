# Warehouse schema — Phase 1

A local **SQLite** star schema built from the nine raw Olist CSVs by
`src/build_warehouse.py`. SQLite is a real relational database that
needs no account or server; the design below is what would move to a
cloud warehouse in a later phase. No cloud tools are claimed yet —
this phase is Python (pandas) + SQLite only.

## How to run

```bash
# from the repo root, with the nine CSVs in data/raw/
python3 src/check_data.py       # confirm the raw files are present
python3 src/build_warehouse.py  # builds data/warehouse.db
```

`data/warehouse.db` is gitignored: it is rebuilt from the raw CSVs on
every run, so it never needs to be committed. Query it from Python
with `sqlite3.connect("data/warehouse.db")` or any SQLite browser.

## Tables and grain

| Table | Grain (one row =) | Key |
|---|---|---|
| `dim_customer` | one real person | `customer_unique_id` |
| `dim_product` | one product | `product_id` |
| `dim_seller` | one seller | `seller_id` |
| `dim_date` | one calendar day | `date` |
| `ref_geolocation_zip` | one zip-code prefix | `zip_code_prefix` |
| `fact_orders` | one order | `order_id` |
| `fact_order_items` | one item inside an order | (`order_id`, `order_item_id`) |

### dim_customer
`customer_unique_id`, `zip_code_prefix`, `city`, `state`.
Keyed on `customer_unique_id`, **not** `customer_id`: in the raw data
`customer_id` is unique per order, so keying on it would make every
repeat buyer look like several one-time buyers and would break RFM
and cohort analysis. If a person's city/state differs between orders,
the first record seen is kept.

### dim_product
`product_id`, `category_pt`, `category_en`, `name_length`,
`description_length`, `photos_qty`, `weight_g`, `length_cm`,
`height_cm`, `width_cm`. `category_en` comes from the translation
file; some products have no category, so it can be null.

### dim_seller
`seller_id`, `zip_code_prefix`, `city`, `state`.

### dim_date
`date`, `year`, `month`, `month_name`, `quarter`, `day`,
`day_of_week`, `is_weekend`. Covers first purchase date to last
estimated delivery date. Join via `fact_orders.purchase_date`.

### ref_geolocation_zip
`zip_code_prefix`, `latitude`, `longitude`, `city`, `state`,
`coordinate_records`. The raw geolocation file has roughly a million
rows with many coordinate records per zip prefix. It is averaged to
one row per prefix **before** any join, so joining it to customers or
sellers can never multiply rows (fan-out). It is a reference table,
not a dimension joined into the facts in this phase.

### fact_orders
One row per order: `order_id`, `customer_unique_id`, `order_status`,
`purchase_date`, the five order timestamps (purchase, approved,
carrier, delivered, estimated), `is_delivered`, `is_late`,
`delivery_days`, `days_vs_estimate`, `item_count`, `items_total`,
`freight_total`, `payment_total`, `payment_count`,
`max_installments`, `review_score`, `review_count`.

### fact_order_items
One row per item: `order_id`, `order_item_id`, `product_id`,
`seller_id`, `shipping_limit_timestamp`, `price`, `freight`.
Category and seller analysis joins this fact to the dimensions.

## Key decisions

1. **Customer identity.** `customer_unique_id` is the person;
   `customer_id` is per-order and is used only to map orders to
   people during the build. It is not kept in the warehouse.
2. **Aggregate before joining.** Payments (several records per order)
   are summed to `payment_total`; reviews (sometimes several per
   order) are averaged to `review_score` with `review_count` kept so
   the averaging is visible; geolocation is averaged per zip prefix.
   Every join in the build is therefore one-to-one or many-to-one.
3. **Late definition.** `is_late = 1` when a delivered order's
   delivered timestamp is after its estimated delivery timestamp.
   It is only set for delivered orders (`is_delivered = 1`) and is
   null otherwise, so late-rate averages exclude cancelled and
   undelivered orders instead of counting them as on time.
4. **Partial months.** Orders run from late 2016 to October 2018
   (purchases to early October 2018; the bulk ends September 2018),
   so the first and last months are incomplete. Trend and forecast
   work must flag or trim them, or demand appears to crash at the end.
5. **Types.** Timestamps are parsed to real datetimes in Python and
   stored as ISO text in SQLite (SQLite has no native datetime type);
   prices, freight, payments and scores are stored as numbers.
   Unparseable values become null and surface in the quality checks.
6. **Rebuild, don't patch.** The script deletes and recreates
   `data/warehouse.db` on every run, so the warehouse always matches
   the current raw files and the current code.

## Data-quality checks

The build prints PASS/WARN lines for: duplicate keys in
`dim_customer`, `fact_orders` and `fact_order_items`; orphan foreign
keys (orders without a customer, items without an order/product/
seller); and missing purchase, delivered and estimated timestamps.
A WARN flags rows to exclude or explain in analysis — for example,
cancelled orders have no delivery date by design.

## Source

Brazilian E-Commerce Public Dataset by Olist, via Kaggle
(https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce),
CC BY-NC-SA 4.0. Raw CSVs are downloaded locally and never committed.
