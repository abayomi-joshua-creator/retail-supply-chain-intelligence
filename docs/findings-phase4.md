# Phase 4 findings — late-delivery prediction & demand forecast

Tools actually used in this phase: Python (pandas, NumPy, scikit-learn,
matplotlib) on the Phase 1 SQLite warehouse. No Snowflake, dbt, Snowpark
or Power BI is claimed. All money values are Brazilian reais (R$).

Scripts: `src/late_delivery_model.py`, `src/demand_forecast.py`.
Result tables: `outputs/phase4_*.csv`. Charts: `charts/phase4_*.png`.

---

## Q7. Which orders are at risk of being delivered late?

### Setup — scored at dispatch, no leakage

The model scores each order at the moment the seller hands it to the
carrier. Features are only things knowable at that moment: dispatch
delay so far, the estimated delivery window, days of buffer remaining
until the estimate, customer/seller state, same-state flag,
straight-line distance proxy (zip-prefix centroids), primary category,
basket and freight values, item count, purchase month/weekday, and the
seller's historical late rate computed **only from that seller's orders
already delivered before this order was dispatched** (smoothed toward
the overall ~8% rate).

Deliberately excluded as leakage: delivered timestamp, actual delivery
days, days vs estimate, and review score — all known only after the
outcome.

Evaluation is time-based, not a random split: train on purchases
before 2018-06-01 (77,866 delivered orders, 8.7% late), test on
purchases from 2018-06-01 (18,603 orders, 5.5% late, 1,019 late
orders). One delivered order with no carrier timestamp was dropped
(it cannot be scored at dispatch). The test base rate is lower than
training because training contains the Feb–Mar 2018 late spike
(16–21% late by month, Phase 2) and the test period is calmer — this
drift matters for calibration, below.

### Results

| Model | ROC-AUC | PR-AUC | Brier | Top-10% precision | Top-10% recall | Top-20% precision | Top-20% recall |
|---|---|---|---|---|---|---|---|
| Logistic regression | 0.807 | 0.266 | 0.0549 | 20.4% | 37.3% | 16.0% | 58.6% |
| HistGradientBoosting | **0.870** | **0.492** | **0.0375** | **28.8%** | **52.5%** | **19.6%** | **71.7%** |

Test base late rate: 5.5%. PR-AUC baseline (random ranking) is the
base rate, 0.055, so both models rank far better than chance; the
tree model is clearly stronger.

Operational reading (tree model): flagging the riskiest 10% of orders
at dispatch means a worklist of 1,860 of the 18,603 test orders. Of
those, 535 really went late (28.8% precision — 5.3× the base rate)
and 1,325 were false alarms; the flag catches 52.5% of all late
orders. Widening to the riskiest 20% catches 71.7% of late orders at
19.6% precision. That is the honest trade-off operations would be
buying: proactive customer messaging or expediting on flagged orders
is mostly spent on orders that would have arrived on time, so the
intervention needs to be cheap (a message) rather than expensive
(a refund) unless the flag is narrowed further.

### Why the AUC is high — checked for leakage

An AUC of 0.87 on a delivery problem deserves suspicion, so the
feature set was ablated during development. The dominant signal is
**remaining buffer days** (estimated delivery date minus dispatch
date): on its own it ranks with AUC ≈ 0.85, and removing it drops the
tree model to ≈ 0.81. This is legitimate, not leakage: the estimate
and the dispatch time are both known at carrier handover, and the
buffer is simply how much slack the carrier has left versus typical
transit times. A small share of orders (465 of 96,469 scored) were
already past their estimate at dispatch and were, unsurprisingly,
always late — visible as the jump at the left edge of the ROC chart.
No post-outcome field is used anywhere; seller history uses only
deliveries completed before each dispatch.

Permutation importance agrees: shuffling remaining buffer days costs
≈ 0.37 AUC (inflated because it is correlated with dispatch delay and
estimated window — shuffling creates impossible combinations), then
dispatch days (≈ 0.013), estimated window (≈ 0.012), customer state
(≈ 0.005) and distance (≈ 0.004). Logistic coefficients tell the same
story in odds terms: each standard deviation more remaining buffer
multiplies late odds by 0.47; dispatch delay ×1.58 per SD; distance
×1.66 per SD; delivering to Alagoas (AL) ×3.41 and Pará (PA) ×2.62
versus the average state, while São Paulo (SP), Paraná (PR), Minas
Gerais (MG) and Distrito Federal (DF) sit near ×0.35. Seller prior
late rate helps only modestly (×1.09 per SD) once buffer, geography
and distance are in — most "bad seller" signal was really slow
dispatch eating the buffer, consistent with Phase 2.

### Calibration — ranking is strong, probabilities run high

Predicted probabilities overstate risk in the test period because the
base rate fell from 8.7% (train) to 5.5% (test): mean predicted
probability is 7.9% for the tree model and 12.2% for logistic
regression versus 5.5% actual. In the riskiest decile the tree model
predicts 37.7% late versus 28.7% actual; in the safest decile it
predicts 0.7% versus 0.2% actual (`outputs/phase4_risk_deciles.csv`).
So use the model to **rank and flag a top slice**, not to quote a
customer an exact probability, and recalibrate on recent months
before any production use. The Feb–Mar 2018 spike is exactly the kind
of regime change that breaks calibration while leaving ranking
largely intact.

### Limitations

- Scored at dispatch: it cannot help orders before the seller ships,
  and dispatch delay is already realised by then. An order-time model
  would be weaker but earlier; that trade-off is a business choice.
- Primary item supplies seller/category; multi-seller orders are
  approximated by their first item (mean basket is 1.14 items, so
  this affects few orders).
- Distance is a straight-line zip-prefix proxy, not road distance or
  carrier routing.
- One test window (Jun–Aug 2018 purchases) in a drifting series;
  performance in a spike month like Mar 2018 would differ, mainly in
  calibration.
- Association, not causation: flagging high-risk orders does not by
  itself prove an intervention will save them — that needs a holdout
  experiment.

---

## Q6. What will demand look like over the next 30, 60 and 90 days?

### Series and methods

Monthly delivered orders and delivered item revenue by purchase
month, Jan 2017 – Aug 2018 (20 months). 2016 is excluded as sparse
start-up data. Sep–Oct 2018 purchases are excluded because delivered
orders in the snapshot end with Aug 2018 purchases — later orders had
not been delivered at extraction, so including them would fake a
demand crash.

Four methods were backtested before forecasting: train Jan 2017 –
May 2018, forecast Jun–Aug 2018 (actual orders 6,096 / 6,156 /
6,351; actual revenue R$855,592 / R$867,486 / R$838,577), score
MAPE/MAE. Methods: seasonal naive (same month last year), 3-month
moving average, linear trend, and damped Holt exponential smoothing
implemented in NumPy with grid-searched parameters (no statsmodels
dependency).

### Backtest — the simple baseline wins, honestly

| Method | Orders MAPE | Orders MAE | Revenue MAPE | Revenue MAE |
|---|---|---|---|---|
| **3-month moving average** | **10.5%** | **649** | **13.4%** | **R$114,260** |
| Damped Holt | 18.8% | 1,168 | 18.0% | R$153,255 |
| Linear trend | 36.9% | 2,294 | 35.9% | R$306,368 |
| Seasonal naive | 39.9% | 2,468 | 43.0% | R$367,809 |

Why the fancy methods lose: the series hyper-grew through 2017 (750
orders in Jan 2017 to ~7,000/month by early 2018) and then plateaued
around 6,100–6,400. A linear trend extrapolates the growth phase and
overshoots badly; seasonal naive repeats last year's much smaller
months; damped Holt still carries too much upward trend. With 20
months and one Black Friday, there is not enough stable seasonality
to learn — the backtest proves it rather than assuming it. The
3-month moving average is therefore the chosen forecast for both
series.

### Forecast — Sep, Oct, Nov 2018 (30 / 60 / 90 days)

| Month | Horizon | Delivered orders | Rough 80% range | Delivered revenue | Rough 80% range |
|---|---|---|---|---|---|
| 2018-09 | 30 days | 6,201 | 5,359 – 7,043 | R$853,885 | R$706,846 – R$1,000,924 |
| 2018-10 | 60 days | 6,201 | 5,359 – 7,043 | R$853,885 | R$706,846 – R$1,000,924 |
| 2018-11 | 90 days | 6,201 | 5,359 – 7,043 | R$853,885 | R$706,846 – R$1,000,924 |

Flat by construction (moving average of Jun–Aug 2018). Ranges are
rough residual-based bands (forecast ± 1.28 × backtest RMSE), not
formal prediction intervals, and they do not widen with horizon.

**November warning:** Nov 2017 spiked to 7,288 orders / R$987,648
(+63% orders vs Oct 2017) on Black Friday. A flat forecast will miss
a repeat spike; treat November as upside risk for capacity planning,
not as a precise prediction. The honest statement is "about 6,200
orders and R$0.85M in a normal month, with November event upside the
data is too short to quantify reliably."

### Top-5 category item volume (same chosen method)

Monthly items, forecast flat for Sep–Nov 2018
(`outputs/phase4_category_forecast.csv`):

| Category | Jun–Aug 2018 items | Forecast items/month |
|---|---|---|
| bed_bath_table | 764 / 617 / 655 | 679 |
| health_beauty | 875 / 770 / 835 | 827 |
| sports_leisure | 419 / 460 / 471 | 450 |
| furniture_decor | 402 / 436 / 430 | 423 |
| computers_accessories | 400 / 418 / 415 | 411 |

Category volume is counted in items, not orders, since an order can
span categories.

### Limitations

- 20 monthly observations, one Black Friday, a growth-then-plateau
  shape: no method can estimate seasonality credibly from this.
- No exogenous variables (marketing spend, promotions, prices,
  macro conditions) — the forecast is pure extrapolation of recent
  level.
- Backtest is a single 3-month holdout in a calm period; MAPE in a
  spike or shock month would be far worse.
- Revenue is delivered item revenue (excludes freight), consistent
  with Phase 2's R$13.22M delivered total.
- The forecast target months (Sep–Nov 2018) are beyond the snapshot's
  delivered data, so they cannot be scored against this dataset.

---

## How to run

```bash
pip install -r requirements.txt   # pandas, numpy, matplotlib, scikit-learn
python3 src/build_warehouse.py    # Phase 1, if warehouse.db is missing
python3 src/late_delivery_model.py
python3 src/demand_forecast.py
```
