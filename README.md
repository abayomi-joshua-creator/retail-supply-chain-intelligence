# Retail & Supply Chain Intelligence Platform

End-to-end analytics on the real, anonymised Olist Brazilian e-commerce
dataset — **99,441 orders (2016–2018), 96,096 unique customers, nine
relational tables** — covering warehouse modelling, advanced SQL,
customer analytics, late-delivery prediction and demand forecasting.
Built with Python (pandas, NumPy, scikit-learn, matplotlib), a SQLite
star-schema warehouse and SQL. All money values are Brazilian reais (R$).

**Start here:** open [`dashboard/index.html`](dashboard/index.html) in a
browser for the executive dashboard, or read the headline findings below.
Full write-ups: [`docs/findings-phase2.md`](docs/findings-phase2.md) ·
[`docs/findings-phase3.md`](docs/findings-phase3.md) ·
[`docs/findings-phase4.md`](docs/findings-phase4.md)

## Headline findings

1. **8.1% of delivered orders were late** (7,826 of 96,470), on
   R$13,220,248.93 of delivered revenue (average order value R$137.04).
2. **Dispatch delay is the strongest late-delivery lever.** Orders handed
   to the carrier same/next day were **4.7% late**; dispatched after 9+
   days, **28.3% late** — a clean gradient in the part of the chain
   sellers directly control.
3. **Geography splits the platform.** Late rate runs from 23.9% in
   Alagoas (AL) and **13.5% in Rio de Janeiro (RJ, 12,350 orders — the
   biggest material problem)** down to 5.9% in São Paulo (SP, 40,496
   orders). Distance roughly doubles late risk (2,000+ km cross-state:
   13.6% late; same-state under 100 km: 6.4%).
4. **Lateness destroys reviews, non-linearly.** Average score **4.32**
   when 7+ days early, 3.77 when up to 3 days late, **1.71 when 15+
   days late** — breaking the estimate by 4+ days collapses the score
   below 2.4.
5. **Health & beauty is the top category** (R$1,233,131.72, 9.3% of
   delivered revenue, 8,647 orders), but no category dominates: the top
   five together are 39.8% of revenue. The worst large sellers run
   ~30.1% late — roughly four times the platform average (sellers with
   ≥50 delivered orders).
6. **97.0% of customers bought exactly once.** Textbook RFM frequency
   quintiles would be noise, so segmentation was adapted: repeat buyers
   separately, one-time buyers by recency × spend. **High-value one-time
   buyers are 19.4% of customers but 53.4% of revenue**; all repeat
   buyers together are only 5.5% of revenue. Segments reconcile exactly
   to 93,350 delivered customers and R$13,220,248.93.
7. **The second-order window is 30 days:** 50.4% of repeat customers
   placed order two within a month, while mature cohorts repeat at only
   1.76% cumulatively by month 6. A late first delivery is associated
   with repeat rate falling from **1.95% to 1.55%** (180-day window,
   equal observation time).
8. **Late orders can be flagged at dispatch.** A HistGradientBoosting
   model scored at carrier handover (no leakage features, time-based
   split) reached **ROC-AUC 0.870** on Jun–Aug 2018 purchases; flagging
   the riskiest 10% caught **52.5% of late orders at 28.8% precision**
   against a 5.5% test base rate. Remaining buffer days is the dominant
   signal — most "bad seller" signal was really slow dispatch eating the
   buffer.
9. **Demand had plateaued by mid-2018.** After hyper-growth through
   2017, a backtested 3-month moving average (orders MAPE 10.5%, beating
   linear trend, seasonal naive and damped Holt) forecasts a flat
   **6,201 orders and R$853,885 per month** for Sep–Nov 2018 — with a
   Black Friday upside warning for November (Nov 2017 spiked to 7,288
   orders / R$987,648).
10. **Small baskets carry the freight burden:** freight is 48.4% of
    basket value under R$50 versus 6.2% at R$500+; on 3,075 delivered
    orders freight exceeded the basket value, and those orders also had
    the worst late rate (9.7%) of any freight-share band.

## Business questions — where each is answered

| # | Question | Answered in |
|---|---|---|
| Q1 | Which product categories generate the most sales? | [`sql/business_questions.sql`](sql/business_questions.sql) · [`docs/findings-phase2.md`](docs/findings-phase2.md) |
| Q2 | Which sellers consistently underperform? | [`sql/business_questions.sql`](sql/business_questions.sql) · [`docs/findings-phase2.md`](docs/findings-phase2.md) |
| Q3 | What factors contribute to late deliveries? | [`sql/business_questions.sql`](sql/business_questions.sql) · [`docs/findings-phase2.md`](docs/findings-phase2.md) |
| Q4 | How does delivery performance affect customer satisfaction? | [`sql/business_questions.sql`](sql/business_questions.sql) · [`docs/findings-phase2.md`](docs/findings-phase2.md) |
| Q5 | Which customers are most valuable to the business? | [`sql/business_questions.sql`](sql/business_questions.sql) · [`sql/customer_analytics.sql`](sql/customer_analytics.sql) · [`docs/findings-phase3.md`](docs/findings-phase3.md) |
| Q6 | What will product demand look like over the next 30, 60 and 90 days? | [`src/demand_forecast.py`](src/demand_forecast.py) · [`docs/findings-phase4.md`](docs/findings-phase4.md) |
| Q7 | Which orders are at risk of being delivered late? | [`src/late_delivery_model.py`](src/late_delivery_model.py) · [`docs/findings-phase4.md`](docs/findings-phase4.md) |
| Q8 | Which geographical locations require operational improvements? | [`sql/business_questions.sql`](sql/business_questions.sql) · [`docs/findings-phase2.md`](docs/findings-phase2.md) |
| Q9 | What is the relationship between shipping costs and order value? | [`sql/business_questions.sql`](sql/business_questions.sql) · [`docs/findings-phase2.md`](docs/findings-phase2.md) |
| Q10 | Where should management prioritise investment? | [`dashboard/index.html`](dashboard/index.html) (Recommendations) — synthesised from Q1–Q9 evidence |

## How it works

```mermaid
flowchart LR
    A[Nine Olist CSVs<br/>data/raw - not committed] --> B[src/check_data.py<br/>validate files]
    B --> C[src/build_warehouse.py<br/>clean + star schema]
    C --> D[(SQLite warehouse<br/>data/warehouse.db)]
    D --> E[sql/business_questions.sql<br/>16 queries - Phase 2]
    D --> F[sql/customer_analytics.sql<br/>RFM + cohorts - Phase 3]
    D --> G[src/late_delivery_model.py<br/>scikit-learn - Phase 4]
    D --> H[src/demand_forecast.py<br/>backtested forecast - Phase 4]
    E --> I[outputs/phase2_*.csv<br/>charts/]
    F --> J[outputs/phase3_*.csv<br/>charts/]
    G --> K[outputs/phase4_*.csv<br/>charts/]
    H --> K
    I --> L[dashboard/index.html<br/>executive dashboard]
    J --> L
    K --> L
```

**Warehouse (Phase 1):** SQLite star schema — `dim_customer` (keyed by
`customer_unique_id`), `dim_product`, `dim_seller`, `dim_date`,
`ref_geolocation_zip`, `fact_orders` (one row per order, late flag,
aggregated payment/review totals), `fact_order_items` — with printed
data-quality checks. Design detail:
[`docs/warehouse-schema.md`](docs/warehouse-schema.md).

**SQL analysis (Phase 2):** 16 commented queries using CTEs, window
functions, NTILE deciles and 3-month rolling averages, executed by
`src/run_sql_analysis.py`.

**Customer analytics (Phase 3):** adapted RFM segmentation, monthly
cohort repeat rates with censoring flags, time-to-second-order and
first-order repeat predictors, executed by
`src/run_customer_analytics.py`.

**Prediction (Phase 4):** late-delivery model scored at dispatch
(logistic regression + HistGradientBoosting) and a demand forecast chosen
by backtest, not by sophistication.

**Dashboard (Phase 5):** a self-contained HTML executive dashboard (no
external dependencies) plus the Q10 investment recommendations. See
[`docs/dashboard-guide.md`](docs/dashboard-guide.md).

## Repository structure

```
├── dashboard/index.html        # executive dashboard (open in a browser)
├── data/raw/                   # nine Olist CSVs go here (gitignored)
├── docs/                       # schema, findings per phase, guides
├── sql/                        # business_questions.sql, customer_analytics.sql
├── src/                        # check, build, analysis, model, forecast scripts
├── outputs/                    # phase2_*.csv, phase3_*.csv, phase4_*.csv
├── charts/                     # PNG charts from Phases 2-4
├── requirements.txt
└── README.md
```

## How to reproduce

1. Download the nine CSVs from Kaggle (link below; free account) and put
   them in `data/raw/`.
2. Install dependencies and run the pipeline in order:

```bash
pip install -r requirements.txt        # pandas, numpy, matplotlib, scikit-learn
python3 src/check_data.py              # validate the nine raw files
python3 src/build_warehouse.py         # build data/warehouse.db (gitignored)
python3 src/run_sql_analysis.py        # Phase 2 -> outputs/phase2_*.csv + charts
python3 src/run_customer_analytics.py  # Phase 3 -> outputs/phase3_*.csv + charts
python3 src/late_delivery_model.py     # Phase 4 -> model metrics + charts
python3 src/demand_forecast.py         # Phase 4 -> forecast + chart
```

3. Open `dashboard/index.html` in any browser (it references the chart
   images in `charts/`, so keep the folder structure intact).

Raw CSVs and `data/warehouse.db` are gitignored and never committed; the
warehouse is rebuilt from source on every run.

## Methods notes (the decisions that matter)

- **Customer identity:** `customer_unique_id` is the person;
  `customer_id` is unique per order in the raw data. Keying on
  `customer_id` would make every repeat buyer look like several one-time
  buyers and silently break RFM/cohorts. The warehouse keeps only the
  person-level key (96,096 unique customers behind 99,441 orders).
- **Aggregate before joining:** payments (several records per order) are
  summed, reviews averaged (count kept), and ~1M geolocation rows
  averaged to one row per zip prefix — all *before* joining to orders,
  so no join can fan out and inflate revenue. Totals reconcile to the
  cent across phases (R$13,220,248.93 delivered revenue).
- **Late definition:** delivered after the estimated delivery timestamp,
  delivered orders only (96,470). Cancelled/undelivered orders are
  excluded from denominators, never counted as on time. Eight
  delivered-status orders missing a delivered timestamp are excluded and
  flagged by the quality checks.
- **Adapted RFM:** with 97.0% one-time buyers, frequency quintiles would
  split identical customers by row order. Repeat buyers are segmented on
  proven behaviour; one-time buyers on recency (≤180 days vs >180 days
  from the 2018-08-29 snapshot) × monetary tier (≥R$176).
- **Leakage controls (model):** scored at carrier handover using only
  what is knowable then — dispatch delay, estimated window, remaining
  buffer days, states, distance proxy, category, basket/freight, and
  seller history computed only from deliveries completed *before* each
  dispatch. Delivered timestamp, actual delivery days and review score
  are excluded. The high AUC was ablation-checked: remaining buffer
  days alone ranks at AUC ≈ 0.85 and is legitimate at dispatch time.
- **Time-based evaluation:** train on purchases before 2018-06-01
  (77,866 delivered, 8.7% late), test from 2018-06-01 (18,603, 5.5%
  late). Ranking stays strong under drift; probabilities run high after
  the base rate fell, so the model is for flagging a top slice, not
  quoting exact probabilities.
- **Forecast honesty:** four methods backtested on Jun–Aug 2018 before
  forecasting; the 3-month moving average won (orders MAPE 10.5%)
  because the series hyper-grew then plateaued. Sparse 2016 and
  truncated Sep–Oct 2018 purchases are excluded so the snapshot does not
  fake a demand crash.

## Limitations

- Observational, anonymised marketplace data (2016–2018): associations,
  not proven causation; repeat behaviour may be undercounted if
  customers returned under a new identity or bought from sellers directly.
- Review scores exist for most but not all delivered orders, and unhappy
  customers may review more — a satisfaction signal, not a census.
- Distance is a straight-line zip-prefix proxy, not road distance or
  carrier routing; multi-seller orders are approximated by their primary
  item in the model (mean basket 1.14 items).
- The forecast has 20 monthly observations and one Black Friday: no
  method can estimate seasonality credibly from that, and November is
  flagged as upside risk rather than predicted precisely.
- Recommendations (Q10) are prioritised by evidence strength and
  expected mechanism; this dataset contains no intervention costs, so
  they are not a costed business case. Each should be tested with a
  holdout before scaling.
- Tools actually used: Python (pandas, NumPy, scikit-learn, matplotlib),
  SQLite and SQL. A cloud warehouse (e.g. Snowflake), dbt transformations
  and a BI tool are **future work, not yet done** — they are not claimed
  anywhere in this project.

## Data

Brazilian E-Commerce Public Dataset by Olist, via Kaggle:
https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
Licence: CC BY-NC-SA 4.0. This is a real public dataset used for an
independent portfolio project — not client or employer work.
