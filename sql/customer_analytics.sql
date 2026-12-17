-- =====================================================================
-- Retail & Supply Chain Intelligence Platform — Phase 3: customer
-- analytics (adapted RFM + cohorts)
-- =====================================================================
-- Database : data/warehouse.db (SQLite star schema from Phase 1)
-- Currency : Brazilian reais (R$) everywhere. Never read these as USD.
--
-- Conventions (say these in an interview):
--   * A customer is a person = customer_unique_id, never customer_id
--     (unique per order in the raw data).
--   * Only delivered orders count (is_delivered = 1): 96,470 orders,
--     93,350 customers, R$13,220,248.93 revenue (items_total).
--   * Snapshot date = 2018-08-29, the last delivered purchase date.
--     Recency = days from a customer's last delivered purchase to
--     that snapshot. It is NOT "today" — the data ends in 2018.
--   * WHY THIS IS NOT TEXTBOOK RFM: ~97% of customers bought exactly
--     once, so frequency quintiles are degenerate (almost everyone
--     would score F=1 and the "segments" would be noise). Instead:
--     repeat buyers (2 orders, 3+ orders) are segmented separately,
--     and one-time buyers are split by recency band x monetary tier.
--     The frequency distribution query below shows the evidence.
--   * Censoring: a customer whose first order was in Aug 2018 has
--     had almost no time to repeat, so "what predicts a second
--     order" queries only use first orders up to 2018-02-28 and
--     count a repeat only within 180 days. Every customer compared
--     had the same 180-day window. Cohort rows carry a mature flag.
--
-- Each query starts with a "-- @query: name" marker; the runner
-- (src/run_customer_analytics.py) parses those markers, so this file
-- is the single source of truth.
-- =====================================================================


-- @query: frequency_distribution
-- The insight that shapes this whole phase: how many delivered
-- orders does each customer actually place?
WITH customer_orders AS (
    SELECT customer_unique_id,
           COUNT(*)        AS frequency,
           SUM(items_total) AS monetary_brl
    FROM fact_orders
    WHERE is_delivered = 1
    GROUP BY customer_unique_id
)
SELECT
    frequency                                   AS delivered_orders_per_customer,
    COUNT(*)                                    AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)
                                                AS customer_share_pct,
    ROUND(SUM(monetary_brl), 2)                 AS revenue_brl,
    ROUND(100.0 * SUM(monetary_brl) / SUM(SUM(monetary_brl)) OVER (), 2)
                                                AS revenue_share_pct
FROM customer_orders
GROUP BY frequency
ORDER BY frequency;


-- @query: rfm_base
-- One row per delivered customer: recency / frequency / monetary,
-- plus scores where a score is meaningful.
--   r_score: NTILE(5) over recency DESC, so 5 = most recent fifth.
--   m_score: NTILE(5) over monetary, so 5 = highest-spending fifth.
--   f_score: deliberately NOT a quintile — with 97% at frequency 1
--            a quintile would split identical customers arbitrarily.
--            It is capped behaviour: 1 = one order, 2 = two, 3 = 3+.
-- Monetary ties (many identical basket values) mean NTILE boundaries
-- can split equal spenders; treat scores as ranking aids, not truth.
WITH snapshot AS (
    SELECT MAX(purchase_date) AS snapshot_date
    FROM fact_orders WHERE is_delivered = 1
),
customer_rfm AS (
    SELECT
        o.customer_unique_id,
        CAST(julianday((SELECT snapshot_date FROM snapshot))
             - julianday(MAX(o.purchase_date)) AS INTEGER)
                                                AS recency_days,
        COUNT(*)                                AS frequency,
        ROUND(SUM(o.items_total), 2)            AS monetary_brl,
        ROUND(AVG(o.items_total), 2)            AS avg_order_value_brl,
        MIN(o.purchase_date)                    AS first_order_date,
        MAX(o.purchase_date)                    AS last_order_date,
        ROUND(AVG(o.is_late) * 100, 1)          AS pct_orders_late,
        ROUND(AVG(o.review_score), 2)           AS avg_review_score
    FROM fact_orders o
    WHERE o.is_delivered = 1
    GROUP BY o.customer_unique_id
)
SELECT
    customer_unique_id,
    recency_days,
    frequency,
    monetary_brl,
    avg_order_value_brl,
    first_order_date,
    last_order_date,
    pct_orders_late,
    avg_review_score,
    NTILE(5) OVER (ORDER BY recency_days DESC)  AS r_score,
    CASE WHEN frequency >= 3 THEN 3 ELSE frequency END
                                                AS f_score_capped,
    NTILE(5) OVER (ORDER BY monetary_brl)       AS m_score
FROM customer_rfm
ORDER BY monetary_brl DESC;


-- @query: segment_summary
-- Adapted segmentation. Repeat buyers first (behaviour already
-- proven), then one-time buyers by recency x monetary tier.
-- Monetary tier cut R$176 = top-quintile threshold for one-time
-- buyers (see findings doc). Recent = last order within 180 days
-- of the 2018-08-29 snapshot; lapsed = more than 180 days.
-- Segment customers must sum to 93,350 and revenue to
-- R$13,220,248.93 — the runner prints both totals as a check.
WITH snapshot AS (
    SELECT MAX(purchase_date) AS snapshot_date
    FROM fact_orders WHERE is_delivered = 1
),
customer_rfm AS (
    SELECT
        o.customer_unique_id,
        CAST(julianday((SELECT snapshot_date FROM snapshot))
             - julianday(MAX(o.purchase_date)) AS INTEGER)
                                                AS recency_days,
        COUNT(*)                                AS frequency,
        SUM(o.items_total)                      AS monetary_brl,
        AVG(o.is_late)                          AS late_rate,
        AVG(o.review_score)                     AS avg_review
    FROM fact_orders o
    WHERE o.is_delivered = 1
    GROUP BY o.customer_unique_id
),
segmented AS (
    SELECT *,
        CASE
            WHEN frequency >= 3 THEN '1. Repeat loyal (3+ orders)'
            WHEN frequency = 2  THEN '2. Repeat buyers (2 orders)'
            WHEN recency_days <= 180 AND monetary_brl >= 176
                THEN '3. Recent high-value one-time'
            WHEN recency_days <= 180
                THEN '4. Recent one-time'
            WHEN monetary_brl >= 176
                THEN '5. Lapsed high-value one-time (win-back)'
            ELSE '6. Lapsed one-time'
        END AS segment
    FROM customer_rfm
)
SELECT
    segment,
    COUNT(*)                                    AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)
                                                AS customer_share_pct,
    ROUND(SUM(monetary_brl), 2)                 AS revenue_brl,
    ROUND(100.0 * SUM(monetary_brl) / SUM(SUM(monetary_brl)) OVER (), 2)
                                                AS revenue_share_pct,
    ROUND(SUM(monetary_brl) / SUM(frequency), 2)
                                                AS avg_order_value_brl,
    ROUND(AVG(recency_days), 0)                 AS avg_recency_days,
    ROUND(AVG(frequency), 2)                    AS avg_frequency,
    ROUND(AVG(late_rate) * 100, 1)              AS pct_customers_orders_late,
    ROUND(AVG(avg_review), 2)                   AS avg_review_score
FROM segmented
GROUP BY segment
ORDER BY segment;


-- @query: cohort_repeat
-- Monthly first-order cohorts (delivered orders). For each cohort:
-- % of customers placing another delivered order in month offset
-- 1, 2, 3 and 6 after their first-order month, and the cumulative
-- % who had repeated by month 6. Month offset uses calendar-month
-- arithmetic, the standard cohort convention.
-- mature_cohort = 1 when the cohort had a full 6 months of data
-- after its first month (cohort month <= 2018-02, snapshot
-- 2018-08-29). Compare mature cohorts with each other; recent
-- cohorts look worse only because time ran out (censoring).
WITH first_orders AS (
    SELECT customer_unique_id,
           MIN(purchase_date) AS first_date,
           substr(MIN(purchase_date), 1, 7) AS cohort_month
    FROM fact_orders
    WHERE is_delivered = 1
    GROUP BY customer_unique_id
),
repeat_orders AS (
    SELECT
        f.customer_unique_id,
        f.cohort_month,
        (CAST(substr(o.purchase_date, 1, 4) AS INTEGER)
         - CAST(substr(f.cohort_month, 1, 4) AS INTEGER)) * 12
        + (CAST(substr(o.purchase_date, 6, 2) AS INTEGER)
           - CAST(substr(f.cohort_month, 6, 2) AS INTEGER))
                                                AS month_offset
    FROM first_orders f
    JOIN fact_orders o
      ON o.customer_unique_id = f.customer_unique_id
     AND o.is_delivered = 1
     AND o.purchase_date > f.first_date
),
cohort_sizes AS (
    SELECT cohort_month, COUNT(*) AS cohort_customers
    FROM first_orders GROUP BY cohort_month
)
SELECT
    s.cohort_month,
    s.cohort_customers,
    CASE WHEN s.cohort_month <= '2018-02' THEN 1 ELSE 0 END
                                                AS mature_cohort,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN r.month_offset = 1
              THEN r.customer_unique_id END) / s.cohort_customers, 2)
                                                AS repeat_month_1_pct,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN r.month_offset = 2
              THEN r.customer_unique_id END) / s.cohort_customers, 2)
                                                AS repeat_month_2_pct,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN r.month_offset = 3
              THEN r.customer_unique_id END) / s.cohort_customers, 2)
                                                AS repeat_month_3_pct,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN r.month_offset = 6
              THEN r.customer_unique_id END) / s.cohort_customers, 2)
                                                AS repeat_month_6_pct,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN r.month_offset BETWEEN 1 AND 6
              THEN r.customer_unique_id END) / s.cohort_customers, 2)
                                                AS cumulative_repeat_by_month_6_pct
FROM cohort_sizes s
LEFT JOIN repeat_orders r ON r.cohort_month = s.cohort_month
GROUP BY s.cohort_month, s.cohort_customers
ORDER BY s.cohort_month;


-- @query: time_to_second_order
-- Among the customers who did repeat, how long until order two?
-- This sets the second-order marketing window. Note the bias:
-- late-period first buyers had less time to appear here at all.
WITH ranked AS (
    SELECT customer_unique_id, purchase_timestamp,
           ROW_NUMBER() OVER (PARTITION BY customer_unique_id
                              ORDER BY purchase_timestamp, order_id)
                                                AS order_rank
    FROM fact_orders WHERE is_delivered = 1
),
pairs AS (
    SELECT julianday(b.purchase_timestamp)
           - julianday(a.purchase_timestamp)    AS days_to_second
    FROM ranked a
    JOIN ranked b
      ON b.customer_unique_id = a.customer_unique_id
     AND a.order_rank = 1 AND b.order_rank = 2
)
SELECT
    CASE
        WHEN days_to_second <= 30  THEN '0-30 days'
        WHEN days_to_second <= 90  THEN '31-90 days'
        WHEN days_to_second <= 180 THEN '91-180 days'
        WHEN days_to_second <= 365 THEN '181-365 days'
        ELSE 'Over 365 days'
    END                                         AS time_to_second_band,
    COUNT(*)                                    AS repeat_customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)
                                                AS share_of_repeaters_pct,
    ROUND(AVG(days_to_second), 1)               AS avg_days_in_band
FROM pairs
GROUP BY time_to_second_band
ORDER BY MIN(days_to_second);


-- The four "repeat_by_first_*" queries share one design: first
-- delivered order on/before 2018-02-28, repeat = another delivered
-- order within 180 days of the first. Equal windows, no censoring
-- advantage. Association only — not proof of causation.

-- @query: repeat_by_first_delivery
-- Did a late first delivery kill the second order?
WITH ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY customer_unique_id
                              ORDER BY purchase_timestamp, order_id)
                                                AS order_rank,
           LEAD(purchase_date) OVER (PARTITION BY customer_unique_id
                              ORDER BY purchase_timestamp, order_id)
                                                AS next_order_date
    FROM fact_orders WHERE is_delivered = 1
),
firsts AS (
    SELECT r.*,
           CASE WHEN julianday(r.next_order_date)
                         - julianday(r.purchase_date) BETWEEN 1 AND 180
                     THEN 1 ELSE 0 END
                                                AS repeated_180d
    FROM ranked r
    WHERE r.order_rank = 1 AND r.purchase_date <= '2018-02-28'
)
SELECT
    CASE WHEN is_late = 1 THEN 'First order late'
         ELSE 'First order on time' END         AS first_delivery,
    COUNT(*)                                    AS first_customers,
    SUM(repeated_180d)                          AS repeated_within_180d,
    ROUND(AVG(repeated_180d) * 100, 2)         AS repeat_rate_180d_pct,
    ROUND(AVG(review_score), 2)                 AS avg_first_review_score
FROM firsts
GROUP BY first_delivery
ORDER BY first_delivery DESC;


-- @query: repeat_by_first_review
-- Repeat rate by the review score left on the first order.
WITH ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY customer_unique_id
                              ORDER BY purchase_timestamp, order_id)
                                                AS order_rank,
           LEAD(purchase_date) OVER (PARTITION BY customer_unique_id
                              ORDER BY purchase_timestamp, order_id)
                                                AS next_order_date
    FROM fact_orders WHERE is_delivered = 1
),
firsts AS (
    SELECT r.*,
           CASE WHEN julianday(r.next_order_date)
                         - julianday(r.purchase_date) BETWEEN 1 AND 180
                     THEN 1 ELSE 0 END
                                                AS repeated_180d
    FROM ranked r
    WHERE r.order_rank = 1 AND r.purchase_date <= '2018-02-28'
)
SELECT
    CASE
        WHEN review_score IS NULL THEN 'No review'
        WHEN review_score >= 5    THEN '5 stars'
        WHEN review_score >= 4    THEN '4-4.9 stars'
        WHEN review_score >= 3    THEN '3-3.9 stars'
        ELSE 'Under 3 stars'
    END                                         AS first_review_band,
    COUNT(*)                                    AS first_customers,
    SUM(repeated_180d)                          AS repeated_within_180d,
    ROUND(AVG(repeated_180d) * 100, 2)         AS repeat_rate_180d_pct
FROM firsts
GROUP BY first_review_band
ORDER BY MIN(COALESCE(review_score, -1)) DESC;


-- @query: repeat_by_first_basket
-- Repeat rate by first-order basket value (items_total, R$).
WITH ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY customer_unique_id
                              ORDER BY purchase_timestamp, order_id)
                                                AS order_rank,
           LEAD(purchase_date) OVER (PARTITION BY customer_unique_id
                              ORDER BY purchase_timestamp, order_id)
                                                AS next_order_date
    FROM fact_orders WHERE is_delivered = 1
),
firsts AS (
    SELECT r.*,
           CASE WHEN julianday(r.next_order_date)
                         - julianday(r.purchase_date) BETWEEN 1 AND 180
                     THEN 1 ELSE 0 END
                                                AS repeated_180d
    FROM ranked r
    WHERE r.order_rank = 1 AND r.purchase_date <= '2018-02-28'
)
SELECT
    CASE
        WHEN items_total < 50  THEN 'Under R$50'
        WHEN items_total < 100 THEN 'R$50-99'
        WHEN items_total < 200 THEN 'R$100-199'
        WHEN items_total < 500 THEN 'R$200-499'
        ELSE 'R$500+'
    END                                         AS first_basket_band,
    COUNT(*)                                    AS first_customers,
    SUM(repeated_180d)                          AS repeated_within_180d,
    ROUND(AVG(repeated_180d) * 100, 2)         AS repeat_rate_180d_pct,
    ROUND(AVG(items_total), 2)                  AS avg_first_basket_brl
FROM firsts
GROUP BY first_basket_band
ORDER BY MIN(items_total);


-- @query: repeat_by_first_category
-- Repeat rate by first-order category = category of the highest-
-- priced item in the first order (orders can span categories; the
-- priciest item is the best single label). Minimum 1,000 first
-- customers so small categories do not top the list by luck.
WITH ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY customer_unique_id
                              ORDER BY purchase_timestamp, order_id)
                                                AS order_rank,
           LEAD(purchase_date) OVER (PARTITION BY customer_unique_id
                              ORDER BY purchase_timestamp, order_id)
                                                AS next_order_date
    FROM fact_orders WHERE is_delivered = 1
),
firsts AS (
    SELECT r.customer_unique_id, r.order_id,
           CASE WHEN julianday(r.next_order_date)
                         - julianday(r.purchase_date) BETWEEN 1 AND 180
                     THEN 1 ELSE 0 END
                                                AS repeated_180d
    FROM ranked r
    WHERE r.order_rank = 1 AND r.purchase_date <= '2018-02-28'
),
priciest_item AS (
    -- Highest-priced item per order, via a window function instead
    -- of a correlated subquery (much faster, same answer).
    SELECT i.order_id,
           COALESCE(p.category_en, 'unknown')   AS first_category,
           ROW_NUMBER() OVER (PARTITION BY i.order_id
                              ORDER BY i.price DESC) AS item_rank
    FROM fact_order_items i
    JOIN dim_product p ON p.product_id = i.product_id
),
first_category AS (
    SELECT f.*, pi.first_category
    FROM firsts f
    JOIN priciest_item pi
      ON pi.order_id = f.order_id AND pi.item_rank = 1
)
SELECT
    first_category,
    COUNT(*)                                    AS first_customers,
    SUM(repeated_180d)                          AS repeated_within_180d,
    ROUND(AVG(repeated_180d) * 100, 2)         AS repeat_rate_180d_pct
FROM first_category
GROUP BY first_category
HAVING COUNT(*) >= 1000
ORDER BY repeat_rate_180d_pct DESC;


-- @query: repeat_by_state
-- Repeat rate by customer state (dim_customer state), minimum
-- 1,000 mature first customers. Small states are excluded rather
-- than ranked on a handful of repeaters.
WITH ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY customer_unique_id
                              ORDER BY purchase_timestamp, order_id)
                                                AS order_rank,
           LEAD(purchase_date) OVER (PARTITION BY customer_unique_id
                              ORDER BY purchase_timestamp, order_id)
                                                AS next_order_date
    FROM fact_orders WHERE is_delivered = 1
),
firsts AS (
    SELECT r.customer_unique_id,
           CASE WHEN julianday(r.next_order_date)
                         - julianday(r.purchase_date) BETWEEN 1 AND 180
                     THEN 1 ELSE 0 END
                                                AS repeated_180d
    FROM ranked r
    WHERE r.order_rank = 1 AND r.purchase_date <= '2018-02-28'
)
SELECT
    c.state                                     AS customer_state,
    COUNT(*)                                    AS first_customers,
    SUM(f.repeated_180d)                        AS repeated_within_180d,
    ROUND(AVG(f.repeated_180d) * 100, 2)         AS repeat_rate_180d_pct
FROM firsts f
JOIN dim_customer c
  ON c.customer_unique_id = f.customer_unique_id
GROUP BY c.state
HAVING COUNT(*) >= 1000
ORDER BY repeat_rate_180d_pct DESC;
