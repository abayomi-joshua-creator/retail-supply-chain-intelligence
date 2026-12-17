# Phase 3 findings — customer analytics (adapted RFM + cohorts)

Delivered orders only: 96,470 orders, 93,350 customers
(`customer_unique_id`), R$13,220,248.93 revenue. All money is
Brazilian reais (R$). Snapshot date for recency: **2018-08-29**, the
last delivered purchase date — recency is measured against the end
of the data, not today. Queries: `sql/customer_analytics.sql`;
tables: `outputs/phase3_*.csv`.

## The headline: this is a one-time-buyer business

- **90,549 of 93,350 customers (97.00%) placed exactly one delivered
  order**, contributing R$12,491,840.18 (94.49% of revenue).
- 2,573 customers (2.76%) ordered twice; only **228 (0.24%) ordered
  3+ times**. Total repeat customers: 2,801 (3.00%).
- That is why this phase does **not** use textbook RFM frequency
  quintiles: with 97% of customers tied at frequency 1, quintiles
  would split identical customers into different "segments" by row
  order — noise dressed as insight. Instead, repeat buyers are
  segmented on proven behaviour and one-time buyers on recency
  (≤180 days vs >180 days from snapshot) × monetary tier
  (≥R$176 = top-quintile one-time spend; quintile range R$175.99–
  R$13,440, average R$390.03).
- The per-customer RFM base (`phase3_rfm_base.csv`) still carries
  R and M quintile scores (5 = most recent / highest spending) and a
  capped F score (1 / 2 / 3+), with the degeneracy stated in the SQL.

## Adapted segments

| Segment | Customers | Cust. share | Revenue | Rev. share | AOV | Avg recency |
|---|---:|---:|---:|---:|---:|---:|
| 1. Repeat loyal (3+ orders) | 228 | 0.24% | R$97,133.85 | 0.73% | R$125.33 | 202 days |
| 2. Repeat buyers (2 orders) | 2,573 | 2.76% | R$631,274.90 | 4.78% | R$122.67 | 221 days |
| 3. Recent high-value one-time | 7,433 | 7.96% | R$2,941,523.13 | 22.25% | R$395.74 | 94 days |
| 4. Recent one-time | 29,550 | 31.66% | R$2,242,726.55 | 16.96% | R$75.90 | 92 days |
| 5. Lapsed high-value one-time (win-back) | 10,674 | 11.43% | R$4,121,132.47 | 31.17% | R$386.09 | 342 days |
| 6. Lapsed one-time | 42,892 | 45.95% | R$3,186,458.03 | 24.10% | R$74.29 | 338 days |

Segments reconcile exactly: 93,350 customers, R$13,220,248.93.

Reading it:

- **High-value one-time buyers are the business.** Segments 3 + 5
  are 19.4% of customers but **53.4% of revenue**. Repeat buyers
  (segments 1 + 2) are only 5.5% of revenue — loyalty programmes
  aimed at existing repeaters cannot move the total; converting
  high-value one-time buyers is where the money is.
- Segment 5 (lapsed high-value, 10,674 customers, avg basket
  R$386.09, last order ~342 days before snapshot) is the win-back
  audience — but see the timing evidence below before spending:
  most second orders happen fast or never.
- Repeat buyers' AOV (R$122.67–R$125.33) is *below* the overall
  R$137.04: repeat behaviour here is smaller, more frequent baskets,
  not bigger ones.

## Cohorts: repeat behaviour is low and flat

Monthly first-order cohorts; repeat = another delivered order in
that calendar-month offset. Mature cohorts (2017-01 to 2018-02, full
6 months observed; customer-weighted):

- Repeat in month 1: **0.48%** of cohort; month 2: 0.36%;
  month 3: 0.26%; month 6: 0.23%.
- **Cumulative repeat by month 6: 1.76%.** Cohort range 1.41%
  (2017-02) to 2.29% (2017-08) — no cohort is dramatically more
  loyal, and there is no improving trend into 2018 (2018-01: 1.53%,
  2018-02: 1.69%). Black Friday's 2017-11 cohort repeated at 1.54%
  by month 6, below average: promotion-acquired customers did not
  stick better.
- Recent cohorts (2018-03 onwards) are flagged immature in the
  output: their lower cumulative rates are censoring (time ran
  out), not worse loyalty. Note month-offset counting also misses
  same-month second orders, which the next section shows are
  common — cohort month-1 rates understate fast repeats.

## Time to second order: the window is 30 days

Of the 2,801 repeat customers: **1,412 (50.4%) placed order two
within 30 days** (average 5.2 days in that band), 17.7% in 31–90
days, 14.6% in 91–180, 14.4% in 181–365, 2.9% after a year.
Implication: second-order marketing (post-purchase email, related
products, replenishment prompts) belongs in the **first 30 days**
after delivery. A win-back campaign aimed at customers lapsed
6+ months is fishing where only ~17% of historical second orders
ever happened — segment 5 is valuable on paper, but expectations
and spend should be set accordingly, ideally with a holdout test.

## What predicts a second order?

Design: first delivered order on/before 2018-02-28 (55,523
customers), repeat counted within 180 days — equal windows for
everyone, so censoring cannot fake an effect. Overall 180-day
repeat rate in this mature sample: 1.92% (1,066 of 55,523).
Association only, not causation.

- **First delivery late vs on time:** 1.55% repeat (66 of 4,266)
  vs **1.95%** (1,000 of 51,257) — a late first delivery is
  associated with ~20% lower repeat rate, and first-review score
  collapses with it (2.41 vs 4.27). Protecting the first delivery
  (dispatch speed, Phase 2) is also a retention lever.
- **First review:** 5 stars → 2.07% repeat; 4–4.9 → 1.75%;
  3–3.9 → 1.82%; under 3 → 1.61%; no review → 1.21%. Direction is
  sensible but the spread is modest — satisfaction helps, it does
  not transform behaviour.
- **First basket:** almost flat (1.90–1.94% from under R$50 to
  R$100–199; 2.09% at R$200–499) except **R$500+ baskets repeat
  least (1.37%)** — big-ticket first purchases look like one-off
  needs, not the start of a relationship. Do not assume high first
  spend means high lifetime value here.
- **First category** (priciest item in first order, ≥1,000 first
  customers): fashion_bags_accessories repeats most (**3.08%**),
  then sports_leisure 2.58%, bed_bath_table 2.49%, furniture_decor
  2.34%. Lowest: cool_stuff 1.05%, computers_accessories 1.48%,
  auto 1.54%. Home/fashion categories with natural follow-on
  purchases beat gadget categories. Category is the strongest
  first-order signal in this phase — stronger than review score.
- **State** (≥1,000 first customers): ES 2.43%, SP 2.19%, RJ 1.99%
  at the top; SC 1.43%, PR 1.45% at the bottom. Small absolute
  differences; treat as context, not a targeting lever on its own.

## Marketing implications (evidence-led)

1. **Spend on the first 30 days, not on win-back.** Half of all
   second orders land within a month. Post-purchase journeys should
   be timed to delivery + days, with category-relevant follow-ons
   (home, fashion, sports repeat best).
2. **Fix first-delivery lateness first.** It is the one lever that
   hits reviews (Phase 2) and repeat rate (this phase) together.
3. **Segment 3 (recent high-value one-time, 7,433 customers) is the
   priority audience** while they are still inside the repeat
   window; segment 5 win-back only as a measured test with a
   holdout, given the timing evidence.
4. **Do not build a loyalty programme for segment 1.** 228 customers
   and 0.73% of revenue cannot justify it; acquisition quality and
   first-order experience are the growth levers in this data.

## Caveats

- Snapshot recency: "recent" and "lapsed" are relative to
  2018-08-29, the end of the data. Segments describe behaviour in
  2016–2018, not a live customer list.
- Cohort censoring: immature cohorts are flagged, not compared;
  month-offset cohort rates exclude same-month repeats.
- One-time-buyer dominance may partly reflect the marketplace
  model (customers may buy from sellers directly afterwards, or
  return under a new identity the anonymised data cannot link).
  `customer_unique_id` is the best identity available, not perfect.
- Repeat predictors are associations in observational data;
  category, basket and delivery effects are confounded (e.g. late
  deliveries cluster in certain states/categories).
- First category = priciest item's category; multi-category first
  orders are labelled by that single item.
- Monetary = item prices only (freight excluded), delivered orders
  only, consistent with Phase 2.
