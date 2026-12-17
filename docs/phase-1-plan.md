# Phase 1 plan — data, grains and traps to check before any analysis

## The nine files and their grain (one row = ?)

| File | One row is |
|---|---|
| olist_orders_dataset.csv | one order |
| olist_order_items_dataset.csv | one item inside an order |
| olist_order_payments_dataset.csv | one payment record (an order can have several) |
| olist_order_reviews_dataset.csv | one review (an order can appear more than once) |
| olist_customers_dataset.csv | one order-specific customer record |
| olist_products_dataset.csv | one product |
| olist_sellers_dataset.csv | one seller |
| olist_geolocation_dataset.csv | one zip-code-prefix coordinate record (many per prefix) |
| product_category_name_translation.csv | one category (Portuguese → English) |

## Traps that silently break this dataset

1. **Customer identity:** `customer_id` is unique per order. Repeat-customer
   work (RFM, cohorts, Q5) must use `customer_unique_id`, or every customer
   looks like a one-time buyer.
2. **Geolocation fan-out:** many rows share a zip prefix. Aggregate to one row
   per prefix before joining, or order counts explode.
3. **Payments and reviews fan-out:** aggregate to one row per order before
   joining to orders/items, or revenue double-counts.
4. **Late delivery definition (Q3/Q7):** delivered date after estimated date,
   delivered orders only — exclude cancelled/unavailable and undelivered.
5. **Partial months:** coverage starts late 2016 and ends Sep 2018, so the
   first/last months are incomplete. Flag or trim them in trends/forecasts (Q6),
   or demand looks like it crashes at the end.
6. **Category names** are Portuguese until joined to the translation table;
   some products have no category.

## Phase 1 checklist

- [ ] Create the GitHub repo and push this starter as the first commit
- [ ] Download the nine CSVs from Kaggle into `data/raw/` (gitignored)
- [ ] Run `python3 src/check_data.py` — all nine files OK
- [ ] Profile each table: row counts, date ranges, nulls, duplicates on keys
- [ ] Design fact/dimension tables (fact_order_items, dim_customer,
      dim_product, dim_seller, dim_date) and document them here
- [ ] Only then start Phase 2 SQL for the 10 business questions
