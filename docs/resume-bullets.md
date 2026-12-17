# Resume bullets — Retail & Supply Chain Intelligence Platform

Honest CV material for this project. Every number below comes from the
phase findings docs in this repo; nothing is rounded into a different
value. Use the bullets as-is or shorten them — do not upgrade the tools
or the results.

## Project title line

**Retail & Supply Chain Intelligence Platform** — Independent project ·
Python (pandas, NumPy, scikit-learn, matplotlib), SQL, SQLite ·
github.com/abayomi-joshua-creator/retail-supply-chain-intelligence

## Bullets (pick 4–6)

- Built an end-to-end analytics platform on the real Olist Brazilian
  e-commerce dataset (99,441 orders, 96,096 unique customers, nine
  relational tables, 2016–2018): validated raw files, modelled a SQLite
  star-schema warehouse (customer/product/seller/date dimensions,
  order and order-item facts) with data-quality checks, and documented
  the schema and key decisions.
- Answered 10 business questions with advanced SQL (CTEs, window
  functions, NTILE deciles, rolling averages), finding that dispatch
  delay is the strongest late-delivery lever (4.7% late when dispatched
  same/next day vs 28.3% after 9+ days) and that Rio de Janeiro
  (12,350 orders, 13.5% late) is the largest material delivery problem
  against an 8.1% platform late rate.
- Quantified the satisfaction cost of lateness: average review score
  falls from 4.32 when delivery is 7+ days early to 1.71 when 15+ days
  late, with the collapse concentrated beyond 4 days past the estimate.
- Adapted RFM segmentation to a one-time-buyer business (97.0% of
  customers ordered once, making frequency quintiles meaningless):
  high-value one-time buyers are 19.4% of customers but 53.4% of the
  R$13,220,248.93 delivered revenue; cohort analysis showed 50.4% of
  second orders land within 30 days and a late first delivery is
  associated with repeat rate falling from 1.95% to 1.55%.
- Trained a late-delivery prediction model scored at carrier handover
  (logistic regression vs HistGradientBoosting, leakage-controlled
  features, time-based train/test split): ROC-AUC 0.870 on held-out
  Jun–Aug 2018 orders, with the riskiest-10% flag capturing 52.5% of
  late orders at 28.8% precision against a 5.5% base rate.
- Forecast 30/60/90-day demand by backtesting four methods and
  selecting on evidence: a 3-month moving average (orders MAPE 10.5%)
  beat linear trend, seasonal naive and damped Holt, forecasting
  6,201 orders and R$853,885 per month with a Black Friday upside
  warning; delivered findings as a self-contained HTML executive
  dashboard with prioritised, measurable recommendations.

## Two-sentence summary (LinkedIn / GitHub profile)

Data analyst project on ~100K real Olist e-commerce orders: I built a
SQLite star-schema warehouse, answered 10 business questions in advanced
SQL, adapted RFM/cohort analysis to a 97% one-time-buyer customer base,
and trained a leakage-controlled late-delivery model (ROC-AUC 0.870,
time-based test) alongside a backtested demand forecast. Headline
result: dispatch delay drives lateness (4.7% vs 28.3%), high-value
one-time buyers drive 53.4% of revenue, and the second-order window is
30 days.

## Interview talking points

**1. "Why `customer_unique_id` — what goes wrong with `customer_id`?"**
In the raw Olist data, `customer_id` is unique per order, not per
person. Keying the customer dimension on it makes every repeat buyer
look like several one-time buyers: 99,441 orders would appear as
~99K "customers" and repeat rate would read as ~0% by construction,
silently breaking RFM and cohorts. `customer_unique_id` is the person
(96,096 unique customers; 93,350 with a delivered order), so the
warehouse keys `dim_customer` on it and uses `customer_id` only to map
orders to people during the build. Even then, 97.0% bought once — but
that is a real finding about the business, not an artefact of the key.

**2. "How did you avoid leakage in the late-delivery model?"**
The model is scored at the moment the seller hands the order to the
carrier, and every feature must be knowable at that moment: dispatch
delay so far, estimated window, remaining buffer days, states, distance
proxy, category, basket/freight, and seller history computed only from
that seller's deliveries completed *before* each dispatch. Delivered
timestamp, actual delivery days, days-vs-estimate and review score are
excluded because they are known only after the outcome. Evaluation is
time-based (train before 2018-06-01, test after), not a random split.
The AUC of 0.870 was suspicious enough to ablate: remaining buffer days
alone ranks at AUC ≈ 0.85, and it is legitimate — estimate and dispatch
time are both known at handover. Calibration still drifted when the
base rate fell from 8.7% to 5.5%, so the model is for flagging a top
slice, not quoting exact probabilities.

**3. "Why did a moving average beat fancier forecasting methods?"**
The series hyper-grew through 2017 (750 orders in Jan 2017 to
~7,000/month by early 2018) and then plateaued around 6,100–6,400.
Linear trend extrapolates the growth phase and overshoots (MAPE 36.9%);
seasonal naive repeats last year's much smaller months (39.9%); damped
Holt still carries too much trend (18.8%). With 20 monthly observations
and one Black Friday there is not enough stable seasonality to learn,
so the 3-month moving average — which just tracks the recent level —
won the Jun–Aug 2018 backtest at 10.5% MAPE. Choosing the simple model
*because the backtest proved it*, and flagging November Black Friday
upside the flat forecast will miss, is the honest analyst call.

## Tools NOT to claim yet

Do **not** list Snowflake, Snowpark, dbt or Power BI for this project —
none of them was used. The warehouse is SQLite, transformations are
Python/SQL scripts, and the dashboard is hand-built HTML (Power BI
Desktop does not run on macOS). Claiming them would collapse under the
first interview question. What would earn each claim later:

- **Snowflake / Snowpark:** load the nine tables into a Snowflake trial
  account, rebuild the star schema there, and run the Phase 2 SQL
  against it (documenting dialect changes).
- **dbt:** express the warehouse build as dbt models with schema tests
  (unique/not-null/relationships) replacing the script's quality checks.
- **Power BI:** rebuild the dashboard views as a .pbix on a Windows
  machine or VM, connected to the warehouse, with DAX measures matching
  the KPI definitions here.

Until one of those is actually done and committed, the stack line stays:
Python, SQL, SQLite, scikit-learn.
