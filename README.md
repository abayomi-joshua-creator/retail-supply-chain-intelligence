# Retail & Supply Chain Intelligence Platform

**Status: work in progress — Phases 1–2 done (warehouse + SQL analysis).**
Findings below are claimed only where the phase that produced them is
built and checked; later phases are listed as not yet done.

End-to-end analytics on the real, anonymised Olist Brazilian e-commerce
dataset (99,441 orders, 2016–2018): warehouse modelling, advanced SQL,
customer analytics (RFM and cohorts), late-delivery prediction and
demand forecasting.

## Headline findings so far (Phase 2, delivered orders)

- **8.1% of delivered orders were late** (7,826 of 96,470), on
  R$13.22M of delivered revenue (average order value R$137.04).
  All money values are Brazilian reais (R$).
- **Dispatch delay is the strongest late-delivery lever:** orders
  handed to the carrier same/next day were 4.7% late; dispatched
  after 9+ days, 28.3% late.
- **Geography matters:** late rate runs from 23.9% in Alagoas and
  13.5% in Rio de Janeiro (12,350 orders — the biggest material
  problem) down to 5.9% in São Paulo.
- **Lateness destroys reviews:** average score 4.32 when 7+ days
  early, 3.77 when up to 3 days late, and 1.71 when 15+ days late.
- **Value is concentrated, loyalty is rare:** the top 10% of
  customers by spend drive 41.1% of revenue, yet only 3.0% of
  customers ever placed a second delivered order.

Full write-up with caveats: [`docs/findings-phase2.md`](docs/findings-phase2.md).
Result tables: `outputs/phase2_*.csv`. Charts: `charts/`.

## Business questions

1. Which product categories generate the most sales? — **answered (Phase 2)**
2. Which sellers consistently underperform? — **answered (Phase 2)**
3. What factors contribute to late deliveries? — **answered (Phase 2)**
4. How does delivery performance affect customer satisfaction? — **answered (Phase 2)**
5. Which customers are most valuable to the business? — **answered (Phase 2, descriptive; RFM in Phase 3)**
6. What will product demand look like over the next 30, 60 and 90 days? — not yet (Phase 4)
7. Which orders are at risk of being delivered late? — descriptive groundwork only; model in Phase 4
8. Which geographical locations require operational improvements? — **answered (Phase 2)**
9. What is the relationship between shipping costs and order value? — **answered (Phase 2)**
10. Where should management prioritise investment? — not yet (Phase 5)

## Phases

1. **Data + warehouse — done.** Nine Olist CSVs validated; SQLite
   star schema (`dim_customer` keyed by `customer_unique_id`,
   `dim_product`, `dim_seller`, `dim_date`, `fact_orders`,
   `fact_order_items`) with data-quality checks.
   See [`docs/warehouse-schema.md`](docs/warehouse-schema.md).
2. **SQL analysis — done.** 16 commented queries (CTEs, window
   functions, NTILE deciles, 3-month rolling averages) in
   [`sql/business_questions.sql`](sql/business_questions.sql),
   executed by `src/run_sql_analysis.py`.
3. **Customer analytics** — RFM segmentation, cohort retention. Not yet done.
4. **Prediction** — late-delivery model, 30/60/90-day demand forecast. Not yet done.
5. **Dashboards + write-up** — executive views, recommendations (Q10). Not yet done.

Tools actually used so far: Python (pandas, matplotlib) and SQL
(SQLite). No cloud warehouse or BI tool is claimed until it is used.

## How to run

```bash
# 1. Download the nine CSVs from Kaggle (link below) into data/raw/
python3 src/check_data.py        # validate the raw files
python3 src/build_warehouse.py   # build data/warehouse.db (gitignored)
python3 src/run_sql_analysis.py  # run Phase 2 SQL -> outputs/ + charts/
```

## Data

Brazilian E-Commerce Public Dataset by Olist, via Kaggle:
https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
Licence: CC BY-NC-SA 4.0. Raw CSVs are not committed to this repo
(see `.gitignore`); download them into `data/raw/` and run
`python3 src/check_data.py` to validate the nine files.
