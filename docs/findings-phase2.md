# Phase 2 findings — SQL business analysis

All numbers below come from running `sql/business_questions.sql`
(via `python3 src/run_sql_analysis.py`) against the Phase 1 SQLite
warehouse. Full result tables are in `outputs/phase2_*.csv`.

**Definitions that apply everywhere**

- Currency is Brazilian reais (**R$**), never USD.
- "Delivered" = `is_delivered = 1`: **96,470** of 99,441 orders.
  Late rate = share of delivered orders delivered after the estimate:
  **8.1% (7,826 orders)** overall. Cancelled/undelivered orders are
  excluded from late-rate denominators, not counted as on time.
- Revenue = item prices (`items_total`) on delivered orders:
  **R$13,220,248.93** in total, average order value **R$137.04**.
  Freight is reported separately (R$2,198,145.90 on delivered orders).
- Customers are people (`customer_unique_id`): 96,096 in the
  warehouse, 93,350 with at least one delivered order.
- Purchases run 2016-09-04 to 2018-10-17, but late 2016 is a sparse
  start-up period (265 delivered orders in Oct 2016, none in Nov, 1 in
  Dec) and delivered orders effectively end with Aug 2018 purchases.
  Trend reading starts Jan 2017; partial/sparse months are flagged
  in the outputs, not silently dropped.
- Review score is the per-order average from Phase 1. Reviews exist
  for most delivered orders but not all, and unhappy customers may
  review more — treat scores as a satisfaction signal, not a census.

## Q1 — Which categories generate the most sales?

No single category dominates; the top five together are 39.8% of
delivered revenue.

| Rank | Category | Orders | Revenue (R$) | Share | Revenue/order |
|---|---|---|---|---|---|
| 1 | health_beauty | 8,647 | 1,233,131.72 | 9.3% | R$142.61 |
| 2 | watches_gifts | 5,493 | 1,165,898.98 | 8.8% | R$212.25 |
| 3 | bed_bath_table | 9,272 | 1,023,434.76 | 7.7% | R$110.38 |
| 4 | sports_leisure | 7,529 | 954,673.55 | 7.2% | R$126.80 |
| 5 | computers_accessories | 6,529 | 888,613.62 | 6.7% | R$136.10 |

Two different shapes of success: bed_bath_table wins on volume
(most orders, modest basket), watches_gifts on basket size
(R$212.25/order). Freight burden differs sharply — furniture_decor
freight is 23.7% of its revenue and office_furniture 25.0%, versus
8.4% for watches_gifts — so equal revenue does not mean equal
delivery economics. Caveat: an order containing two categories
counts in both, so category order counts overlap slightly.

## Q2 — Which sellers consistently underperform?

425 sellers have at least 50 delivered orders (the minimum-sample
guardrail); the worst late rates among them are roughly **four times
the 8.1% platform average**:

- Worst: a Paraná (PR) seller, 73 delivered orders, **30.1% late**,
  26.2 days average delivery, review score 3.14.
- Next: São Paulo sellers at 26.0% (96 orders, review 3.03) and
  25.0% late (64 orders).
- The largest genuinely poor performer is a Maranhão (MA) seller:
  389 delivered orders at **23.1% late** — big enough that this is
  not small-sample noise, and worth a direct operations conversation.

Caveat: late rate alone does not prove seller fault — a seller
shipping cross-country into the North/Northeast faces longer routes
(see Q3). Rank sellers within route/distance bands before penalising
anyone; the CSV keeps revenue, review score and delivery days
alongside so volume and customer impact are visible.

## Q3 — What factors contribute to late deliveries?

Four signals stand out, in rough order of strength:

1. **Dispatch delay is the strongest lever.** Orders handed to the
   carrier same/next day after approval: **4.7% late** (29,145
   orders). Dispatched after 9+ days: **28.3% late** (4,949 orders),
   with average delivery stretching from 9.8 to 24.1 days. Every
   dispatch band is worse than the one before it — a clean gradient,
   and the part of the chain sellers directly control.
2. **Geography.** Customer-state late rates run from 23.9% in
   Alagoas (AL, 397 orders, 24.5-day average delivery) and 19.6% in
   Maranhão (MA) down to 5.9% in São Paulo (SP, 40,496 orders,
   8.8 days) and 5.0% in Paraná (PR). The Northeast/North states
   cluster at the bad end; the Southeast/South at the good end.
3. **Distance.** Cross-state orders travelling 2,000+ km (zip-prefix
   coordinate proxy): **13.6% late**, 21.2 days average. Same-state
   orders under 100 km: **6.4% late**, 6.5 days. Distance roughly
   doubles late risk, but note estimates already allow more time for
   far orders (average days-vs-estimate is negative everywhere), so
   this is lateness *despite* longer promises.
4. **Season/volume shocks.** Late rate was 3–5% through most of
   2017, spiked to **14.3% in Nov 2017** (Black Friday; orders
   jumped to 7,288 from 4,478 the month before), and peaked at
   **21.4% in Mar 2018** (16.0% in Feb 2018) before falling back to
   1.4% by Jun 2018. The Feb–Mar 2018 spike at stable volume looks
   like an operational disruption, not demand growth — worth
   investigating before blaming seasonality alone.

Weaker signals: category matters little (worst large category,
electronics, 9.7% late vs 8.1% overall; office_furniture is slow —
20.8 days — but estimates apparently allow for it, 8.9% late).
Freight band rises gently with lateness (6.2% under R$10 freight to
9.7% at R$60+), consistent with freight proxying distance/weight
rather than causing delay itself.

## Q4 — How does delivery performance affect satisfaction?

Sharply, and non-linearly. Average review score by delivery band
(delivered orders with a review):

| Band | Orders | Avg score | % 1–2 star | % 5 star |
|---|---|---|---|---|
| 7+ days early | 70,929 | 4.32 | 8.9% | 63.6% |
| Early / on time | 17,234 | 4.20 | 10.2% | 57.4% |
| Up to 3 days late | 2,636 | 3.77 | 19.1% | 43.1% |
| 4–7 days late | 1,773 | 2.32 | 61.3% | 18.1% |
| 8–14 days late | 1,748 | 1.75 | 78.0% | 7.9% |
| 15+ days late | 1,504 | 1.71 | 78.7% | 7.0% |

Being a little late costs ~0.4 stars; being 4+ days late collapses
the score below 2.4 and makes a 1–2 star review the majority
outcome. The practical reading: the estimate is a promise, and
breaking it by more than a few days is what customers punish —
which also means honest, slightly longer estimates could protect
scores even at the same physical delivery speed. Caveat: this is
association, not proof of causation (product quality etc. also drive
reviews), but the dose-response shape is hard to explain away.

## Q5 — Which customers are most valuable?

Value is concentrated, but loyalty is rare:

- The top spend decile (9,335 customers spending R$279.99+) accounts
  for **41.1% of delivered revenue** (R$5,433,695.58 of
  R$13,220,248.93). The bottom half of customers together account
  for only 16.7%.
- Yet only **3.0% of customers (2,801 of 93,350) ever placed a
  second delivered order**, and even in the top decile only 8.6%
  are repeat buyers (1.11 orders each on average).
- The single biggest customer spent R$13,440.00 in one order; most
  of the top 20 are one-off large baskets, not frequent buyers.

So "most valuable" here mostly means "biggest basket", not "loyal
regular". Any retention programme has to create repeat behaviour
that barely exists today — which is exactly what the Phase 3
RFM/cohort work will quantify properly. Do not build a VIP programme
around the top-20 list; it is one-off purchases.

## Q8 — Which geographies need operational improvement?

Combining late rate, delivery time, reviews and volume (states with
≥200 delivered orders; full table in the CSV):

- **Alagoas (AL)** is the worst on service: 23.9% late, 24.5-day
  average delivery, review 3.85 — but small (397 orders,
  R$78,855.72 revenue).
- **Rio de Janeiro (RJ)** is the biggest *material* problem:
  12,350 delivered orders (second-largest state), 13.5% late,
  R$1,759,467.75 revenue, review 3.97. Fixing RJ moves the platform
  average; fixing AL alone does not.
- The Northeast cluster (MA 19.6%, PI 16.0%, CE 15.3%, SE 15.3%,
  BA 14.0% late) plus Pará (PA, 12.4% late, 23.8 days) needs
  route/carrier attention; several of these states also have
  above-average order values (AL R$198.63, PB R$218.13), so the
  customers being failed are not low-value.
- Benchmarks: SP 5.9% late / 8.8 days / 4.25 review on 40,496
  orders shows what the network can do near the seller base
  (most sellers are in SP). Rondônia's 2.9% late rate comes with
  19.4-day delivery — very padded estimates, not fast delivery;
  late rate alone would mislead here.

## Q9 — Shipping cost vs order value

Freight rises with basket size but far less than proportionally
(Pearson correlation between items_total and freight_total on
delivered orders: **0.41**):

| Basket | Orders | Avg basket | Avg freight | Freight share |
|---|---|---|---|---|
| Under R$50 | 28,790 | R$31.84 | R$15.40 | 48.4% |
| R$50–100 | 27,726 | R$75.45 | R$19.14 | 25.4% |
| R$100–200 | 25,307 | R$143.68 | R$24.94 | 17.4% |
| R$200–500 | 11,147 | R$297.92 | R$35.12 | 11.8% |
| R$500+ | 3,500 | R$929.92 | R$57.57 | 6.2% |

Small baskets carry a heavy delivery burden: on 3,075 delivered
orders freight literally exceeded the basket value (average basket
R$21.34, average freight R$29.27), and those orders also have the
worst late rate (9.7%) and lowest review score (4.03) of any
freight-share band. A free-shipping threshold somewhere around
R$100–200 — where freight share falls to ~17% — is the obvious
commercial experiment, but this dataset has no conversion data, so
that is a hypothesis to test, not a conclusion.

## Monthly trend

Delivered revenue grew from R$111,798.36 (750 orders, Jan 2017) to a
2017 peak of R$987,648.07 in Nov 2017 (Black Friday, +52% month on
month, late rate 14.3%), and ran at roughly R$0.84–0.98M/month
through Jan–Aug 2018 (3-month rolling average peaking at
R$968,145.01 in May 2018). Growth flattened in mid-2018 while late
rate improved to 1.4–4.5% (Jun–Jul 2018) before rising again to
10.4% in Aug 2018 — the last month with substantial delivered
orders. Do not read Sep–Oct 2018 as a demand crash: those purchases
are mostly not yet delivered in this snapshot.

## Q7 groundwork (descriptive only — not a prediction model)

Historical late rate by route × dispatch speed: cross-state +
dispatched after 4+ days = **14.0% late** (19,691 orders) versus
same-state + dispatched within a day = **3.3%** (10,616 orders).
These two signals, known before delivery completes, separate risk
by ~4x. The actual late-delivery prediction model is Phase 4;
nothing here scores future orders.

## Not answered yet (later phases)

- **Q6** 30/60/90-day demand forecasting — Phase 4.
- **Q7** late-delivery prediction model — Phase 4 (groundwork above).
- **Q10** investment priorities — needs Q6/Q7 plus costs this dataset
  does not contain; Phase 5 write-up.
- RFM segmentation and cohort retention — Phase 3.

Tools used in this phase: SQL (SQLite dialect) + Python (pandas,
matplotlib) only. No Snowflake, dbt or Power BI claims — those are
not used yet.
