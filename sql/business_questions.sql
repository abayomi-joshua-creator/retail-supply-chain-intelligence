-- =====================================================================
-- Retail & Supply Chain Intelligence Platform — Phase 2: SQL analysis
-- =====================================================================
-- Database : data/warehouse.db (SQLite star schema from Phase 1)
-- Currency : Brazilian reais (R$) everywhere. Never read these as USD.
--
-- Conventions used in every query below (say these in an interview):
--   * "Delivered" means fact_orders.is_delivered = 1 (96,470 orders).
--     Late rate = AVG(is_late) over delivered orders only, because
--     is_late is NULL for undelivered orders — cancelled orders are
--     excluded from the denominator, not counted as on time.
--   * Revenue = SUM(price) on fact_order_items for delivered orders,
--     unless a query says otherwise. Freight is reported separately.
--   * Customers are people = customer_unique_id, never customer_id
--     (which is unique per order in the raw data).
--   * Small groups lie: seller/category/state rankings carry minimum
--     order thresholds so a seller with 2 orders and 1 late delivery
--     does not top a "worst" list at 50% late.
--   * Purchase months 2016-09 and 2018-10 are partial (data starts
--     2016-09-04, ends 2018-10-17) and are flagged, not hidden.
--
-- Each query starts with a "-- @query: name" marker. The runner
-- (src/run_sql_analysis.py) parses those markers, so this file is the
-- single source of truth — there is no second copy of the SQL in Python.
--
-- Scope honesty: Q6 (demand forecasting), Q7 (late-delivery
-- prediction) and Q10 (investment priorities) are later phases and
-- are NOT answered here. One descriptive risk-profile query is
-- included as Q7 groundwork and is labelled as such.
-- =====================================================================


-- @query: q1_top_categories
-- Q1: Which product categories generate the most sales?
-- Delivered orders only. AOV here = revenue per order containing the
-- category (an order can contain two categories, so category order
-- counts overlap slightly and do not sum to total orders).
-- revenue_share_pct uses a window SUM() OVER () — the grand total is
-- computed in the same pass, no second query or hard-coded total.
WITH category_sales AS (
    SELECT
        COALESCE(p.category_en, 'unknown')        AS category,
        COUNT(DISTINCT i.order_id)                AS orders,
        COUNT(*)                                  AS items_sold,
        SUM(i.price)                              AS revenue_brl,
        SUM(i.freight)                            AS freight_brl
    FROM fact_order_items i
    JOIN fact_orders  o ON o.order_id   = i.order_id
    JOIN dim_product  p ON p.product_id = i.product_id
    WHERE o.is_delivered = 1
    GROUP BY COALESCE(p.category_en, 'unknown')
)
SELECT
    RANK() OVER (ORDER BY revenue_brl DESC)              AS revenue_rank,
    category,
    orders,
    items_sold,
    ROUND(revenue_brl, 2)                                AS revenue_brl,
    ROUND(100.0 * revenue_brl / SUM(revenue_brl) OVER (), 2)
                                                         AS revenue_share_pct,
    ROUND(revenue_brl / orders, 2)                       AS revenue_per_order_brl,
    ROUND(revenue_brl / items_sold, 2)                   AS avg_item_price_brl,
    ROUND(100.0 * freight_brl / revenue_brl, 1)          AS freight_pct_of_revenue
FROM category_sales
ORDER BY revenue_brl DESC
LIMIT 20;


-- @query: q2_underperforming_sellers
-- Q2: Which sellers consistently underperform?
-- Guardrails first: only sellers with >= 50 delivered orders are
-- ranked (a late rate from a handful of orders is noise). "Worst" is
-- ranked by late rate, but review score and revenue sit alongside so
-- a high-volume seller with mediocre service is visible too.
-- NTILE(10) puts each seller in a late-rate decile among qualifying
-- sellers (decile 10 = worst tenth).
WITH seller_orders AS (
    -- One row per seller per order first, so a 3-item order does not
    -- count three times in the seller's late rate.
    SELECT
        i.seller_id,
        i.order_id,
        SUM(i.price)                                     AS order_revenue_brl,
        MAX(o.is_late)                                   AS is_late,
        MAX(o.review_score)                              AS review_score,
        MAX(o.delivery_days)                             AS delivery_days
    FROM fact_order_items i
    JOIN fact_orders o ON o.order_id = i.order_id
    WHERE o.is_delivered = 1
    GROUP BY i.seller_id, i.order_id
),
seller_stats AS (
    SELECT
        so.seller_id,
        s.state                                          AS seller_state,
        COUNT(*)                                         AS delivered_orders,
        SUM(so.order_revenue_brl)                        AS revenue_brl,
        AVG(so.is_late)                                  AS late_rate,
        AVG(so.review_score)                             AS avg_review_score,
        AVG(so.delivery_days)                            AS avg_delivery_days
    FROM seller_orders so
    JOIN dim_seller s ON s.seller_id = so.seller_id
    GROUP BY so.seller_id, s.state
    HAVING COUNT(*) >= 50
)
SELECT
    seller_id,
    seller_state,
    delivered_orders,
    ROUND(revenue_brl, 2)                                AS revenue_brl,
    ROUND(100.0 * late_rate, 1)                          AS late_rate_pct,
    NTILE(10) OVER (ORDER BY late_rate)                  AS late_rate_decile,
    ROUND(avg_review_score, 2)                           AS avg_review_score,
    ROUND(avg_delivery_days, 1)                          AS avg_delivery_days
FROM seller_stats
ORDER BY late_rate DESC, delivered_orders DESC
LIMIT 20;


-- @query: q3_late_by_customer_state
-- Q3a: Late deliveries by customer state (where the parcel goes).
-- Minimum 200 delivered orders per state. The overall late rate
-- (8.1%) is the benchmark to compare each state against.
SELECT
    c.state                                              AS customer_state,
    COUNT(*)                                             AS delivered_orders,
    ROUND(100.0 * AVG(o.is_late), 1)                     AS late_rate_pct,
    ROUND(AVG(o.delivery_days), 1)                       AS avg_delivery_days,
    ROUND(AVG(o.days_vs_estimate), 1)                    AS avg_days_vs_estimate,
    ROUND(AVG(o.review_score), 2)                        AS avg_review_score
FROM fact_orders o
JOIN dim_customer c
  ON c.customer_unique_id = o.customer_unique_id
WHERE o.is_delivered = 1
GROUP BY c.state
HAVING COUNT(*) >= 200
ORDER BY late_rate_pct DESC;


-- @query: q3_late_by_category
-- Q3b: Late deliveries by product category.
-- Minimum 500 delivered items. Note the grain: this is item-level,
-- so a multi-item order contributes once per item. Bulky/fragile
-- categories are the usual suspects; the numbers decide.
SELECT
    COALESCE(p.category_en, 'unknown')                   AS category,
    COUNT(*)                                             AS delivered_items,
    COUNT(DISTINCT i.order_id)                           AS delivered_orders,
    ROUND(100.0 * AVG(o.is_late), 1)                     AS late_rate_pct,
    ROUND(AVG(o.delivery_days), 1)                       AS avg_delivery_days,
    ROUND(AVG(p.weight_g), 0)                            AS avg_weight_g
FROM fact_order_items i
JOIN fact_orders o ON o.order_id   = i.order_id
JOIN dim_product p ON p.product_id = i.product_id
WHERE o.is_delivered = 1
GROUP BY COALESCE(p.category_en, 'unknown')
HAVING COUNT(*) >= 500
ORDER BY late_rate_pct DESC
LIMIT 20;


-- @query: q3_late_by_freight_band
-- Q3c: Does freight cost predict lateness? Freight is partly a proxy
-- for distance and weight, so bands of freight_total per order.
SELECT
    CASE
        WHEN freight_total < 10  THEN '1. under R$10'
        WHEN freight_total < 20  THEN '2. R$10-20'
        WHEN freight_total < 35  THEN '3. R$20-35'
        WHEN freight_total < 60  THEN '4. R$35-60'
        ELSE                          '5. R$60+'
    END                                                  AS freight_band,
    COUNT(*)                                             AS delivered_orders,
    ROUND(100.0 * AVG(is_late), 1)                       AS late_rate_pct,
    ROUND(AVG(delivery_days), 1)                         AS avg_delivery_days,
    ROUND(AVG(items_total), 2)                           AS avg_items_total_brl
FROM fact_orders
WHERE is_delivered = 1
GROUP BY freight_band
ORDER BY freight_band;


-- @query: q3_late_by_dispatch_delay
-- Q3d: Seller dispatch delay — days from payment approval to the
-- carrier receiving the parcel (delivered_carrier_timestamp).
-- This separates "seller was slow to hand over" from "carrier was
-- slow in transit", which need different fixes.
WITH dispatch AS (
    SELECT
        order_id,
        is_late,
        delivery_days,
        julianday(delivered_carrier_timestamp)
            - julianday(approved_timestamp)              AS dispatch_days
    FROM fact_orders
    WHERE is_delivered = 1
      AND approved_timestamp IS NOT NULL
      AND delivered_carrier_timestamp IS NOT NULL
)
SELECT
    CASE
        WHEN dispatch_days <= 1 THEN '1. same/next day'
        WHEN dispatch_days <= 3 THEN '2. 2-3 days'
        WHEN dispatch_days <= 5 THEN '3. 4-5 days'
        WHEN dispatch_days <= 8 THEN '4. 6-8 days'
        ELSE                         '5. 9+ days'
    END                                                  AS dispatch_band,
    COUNT(*)                                             AS delivered_orders,
    ROUND(100.0 * AVG(is_late), 1)                       AS late_rate_pct,
    ROUND(AVG(delivery_days), 1)                         AS avg_delivery_days
FROM dispatch
GROUP BY dispatch_band
ORDER BY dispatch_band;


-- @query: q3_late_by_distance_proxy
-- Q3e: Distance proxy. ref_geolocation_zip gives average coordinates
-- per zip prefix for customer and seller; the straight-line distance
-- below is approximate (111 km per degree of latitude, longitude
-- scaled by cos(latitude)) — good enough for banding, not routing.
-- Same-state vs cross-state is shown alongside as a simpler signal.
WITH order_distance AS (
    SELECT
        o.order_id,
        o.is_late,
        o.delivery_days,
        CASE WHEN c.state = s.state THEN 'same state'
             ELSE 'cross state' END                      AS route_type,
        SQRT(
            POWER((cg.latitude - sg.latitude) * 111.0, 2)
            + POWER((cg.longitude - sg.longitude) * 111.0
                    * COS(RADIANS(cg.latitude)), 2)
        )                                                AS approx_distance_km
    FROM fact_orders o
    JOIN dim_customer c
      ON c.customer_unique_id = o.customer_unique_id
    -- One seller per order for this proxy: the seller of item 1.
    -- (Most orders are single-item; this avoids fan-out.)
    JOIN fact_order_items i
      ON i.order_id = o.order_id AND i.order_item_id = 1
    JOIN dim_seller s ON s.seller_id = i.seller_id
    LEFT JOIN ref_geolocation_zip cg
      ON cg.zip_code_prefix = c.zip_code_prefix
    LEFT JOIN ref_geolocation_zip sg
      ON sg.zip_code_prefix = s.zip_code_prefix
    WHERE o.is_delivered = 1
)
SELECT
    route_type,
    CASE
        WHEN approx_distance_km IS NULL THEN '0. unknown'
        WHEN approx_distance_km < 100   THEN '1. under 100 km'
        WHEN approx_distance_km < 500   THEN '2. 100-500 km'
        WHEN approx_distance_km < 1000  THEN '3. 500-1000 km'
        WHEN approx_distance_km < 2000  THEN '4. 1000-2000 km'
        ELSE                                 '5. 2000+ km'
    END                                                  AS distance_band,
    COUNT(*)                                             AS delivered_orders,
    ROUND(100.0 * AVG(is_late), 1)                       AS late_rate_pct,
    ROUND(AVG(delivery_days), 1)                         AS avg_delivery_days
FROM order_distance
GROUP BY route_type, distance_band
ORDER BY route_type, distance_band;


-- @query: q3_late_by_month
-- Q3f: Seasonality — late rate by purchase month. Partial first/last
-- months are flagged. Watch November (Black Friday volume) and
-- December (Christmas) against the 8.1% overall benchmark.
SELECT
    SUBSTR(purchase_date, 1, 7)                          AS purchase_month,
    CASE WHEN SUBSTR(purchase_date, 1, 7) <= '2016-12'
              THEN 'sparse start-up period'
         WHEN SUBSTR(purchase_date, 1, 7) = '2018-10'
              THEN 'partial month' ELSE '' END           AS month_flag,
    COUNT(*)                                             AS delivered_orders,
    ROUND(100.0 * AVG(is_late), 1)                       AS late_rate_pct,
    ROUND(AVG(delivery_days), 1)                         AS avg_delivery_days
FROM fact_orders
WHERE is_delivered = 1
GROUP BY purchase_month
ORDER BY purchase_month;


-- @query: q4_review_by_delivery_band
-- Q4: How does delivery performance affect satisfaction?
-- days_vs_estimate < 0 means early, > 0 means late. Review score is
-- the per-order average built in Phase 1 (review_count kept there).
-- Only delivered orders with a review are included.
SELECT
    CASE
        WHEN days_vs_estimate <= -7 THEN '1. 7+ days early'
        WHEN days_vs_estimate <= 0  THEN '2. early / on time'
        WHEN days_vs_estimate <= 3  THEN '3. up to 3 days late'
        WHEN days_vs_estimate <= 7  THEN '4. 4-7 days late'
        WHEN days_vs_estimate <= 14 THEN '5. 8-14 days late'
        ELSE                             '6. 15+ days late'
    END                                                  AS delivery_band,
    COUNT(*)                                             AS reviewed_orders,
    ROUND(AVG(review_score), 2)                          AS avg_review_score,
    ROUND(100.0 * AVG(CASE WHEN review_score <= 2
                           THEN 1.0 ELSE 0.0 END), 1)    AS pct_low_reviews_1_2,
    ROUND(100.0 * AVG(CASE WHEN review_score = 5
                           THEN 1.0 ELSE 0.0 END), 1)    AS pct_five_star
FROM fact_orders
WHERE is_delivered = 1
  AND review_score IS NOT NULL
GROUP BY delivery_band
ORDER BY delivery_band;


-- @query: q5_customer_value_deciles
-- Q5a: How concentrated is customer value? Customers (people, via
-- customer_unique_id) are split into spend deciles with NTILE(10);
-- decile 10 = top 10% of spenders. Delivered orders only.
-- Expectation to test: repeat buying is rare on this marketplace,
-- so "most valuable" may mostly mean "biggest single basket".
WITH customer_spend AS (
    SELECT
        customer_unique_id,
        COUNT(*)                                         AS delivered_orders,
        SUM(items_total)                                 AS spend_brl,
        SUM(freight_total)                               AS freight_brl
    FROM fact_orders
    WHERE is_delivered = 1
    GROUP BY customer_unique_id
),
deciled AS (
    SELECT
        *,
        NTILE(10) OVER (ORDER BY spend_brl)              AS spend_decile
    FROM customer_spend
)
SELECT
    spend_decile,
    COUNT(*)                                             AS customers,
    ROUND(MIN(spend_brl), 2)                             AS min_spend_brl,
    ROUND(MAX(spend_brl), 2)                             AS max_spend_brl,
    ROUND(SUM(spend_brl), 2)                             AS total_spend_brl,
    ROUND(100.0 * SUM(spend_brl)
          / SUM(SUM(spend_brl)) OVER (), 2)              AS spend_share_pct,
    ROUND(AVG(delivered_orders), 2)                      AS avg_orders_per_customer,
    ROUND(100.0 * AVG(CASE WHEN delivered_orders > 1
                           THEN 1.0 ELSE 0.0 END), 1)    AS pct_repeat_buyers
FROM deciled
GROUP BY spend_decile
ORDER BY spend_decile;


-- @query: q5_top_customers
-- Q5b: The 20 highest-spending customers (IDs are already anonymised
-- hashes; shown truncated). Frequency sits next to spend so a
-- one-off big basket is not mistaken for loyalty.
SELECT
    SUBSTR(o.customer_unique_id, 1, 8) || '...'          AS customer_id_short,
    c.state                                              AS customer_state,
    COUNT(*)                                             AS delivered_orders,
    ROUND(SUM(o.items_total), 2)                         AS spend_brl,
    ROUND(AVG(o.items_total), 2)                         AS avg_order_value_brl,
    MIN(o.purchase_date)                                 AS first_order,
    MAX(o.purchase_date)                                 AS last_order
FROM fact_orders o
JOIN dim_customer c
  ON c.customer_unique_id = o.customer_unique_id
WHERE o.is_delivered = 1
GROUP BY o.customer_unique_id, c.state
ORDER BY spend_brl DESC
LIMIT 20;


-- @query: q8_geography_states
-- Q8: Which geographies need operational improvement?
-- Customer state view combining volume, late rate, delivery time,
-- review score and order value. Minimum 200 delivered orders.
-- RANK() windows let a reader sort by pain, not just alphabet.
WITH state_stats AS (
    SELECT
        c.state                                          AS customer_state,
        COUNT(*)                                         AS delivered_orders,
        AVG(o.is_late)                                   AS late_rate,
        AVG(o.delivery_days)                             AS avg_delivery_days,
        AVG(o.review_score)                              AS avg_review_score,
        AVG(o.items_total)                               AS avg_order_value_brl,
        SUM(o.items_total)                               AS revenue_brl
    FROM fact_orders o
    JOIN dim_customer c
      ON c.customer_unique_id = o.customer_unique_id
    WHERE o.is_delivered = 1
    GROUP BY c.state
    HAVING COUNT(*) >= 200
)
SELECT
    customer_state,
    delivered_orders,
    ROUND(revenue_brl, 2)                                AS revenue_brl,
    ROUND(avg_order_value_brl, 2)                        AS avg_order_value_brl,
    ROUND(100.0 * late_rate, 1)                          AS late_rate_pct,
    RANK() OVER (ORDER BY late_rate DESC)                AS worst_late_rank,
    ROUND(avg_delivery_days, 1)                          AS avg_delivery_days,
    ROUND(avg_review_score, 2)                           AS avg_review_score
FROM state_stats
ORDER BY late_rate DESC;


-- @query: q9_freight_share_bands
-- Q9a: Shipping cost vs order value — freight as a share of the
-- basket (freight_total / items_total). High share = delivery costs
-- nearly as much as the product: a conversion and satisfaction risk.
SELECT
    CASE
        WHEN freight_total / items_total < 0.10 THEN '1. freight under 10% of basket'
        WHEN freight_total / items_total < 0.20 THEN '2. 10-20%'
        WHEN freight_total / items_total < 0.35 THEN '3. 20-35%'
        WHEN freight_total / items_total < 0.60 THEN '4. 35-60%'
        WHEN freight_total / items_total < 1.00 THEN '5. 60-100%'
        ELSE                                         '6. freight exceeds basket'
    END                                                  AS freight_share_band,
    COUNT(*)                                             AS delivered_orders,
    ROUND(AVG(items_total), 2)                           AS avg_items_total_brl,
    ROUND(AVG(freight_total), 2)                         AS avg_freight_brl,
    ROUND(100.0 * AVG(is_late), 1)                       AS late_rate_pct,
    ROUND(AVG(review_score), 2)                          AS avg_review_score
FROM fact_orders
WHERE is_delivered = 1
  AND items_total > 0
GROUP BY freight_share_band
ORDER BY freight_share_band;


-- @query: q9_freight_by_order_value_band
-- Q9b: The same relationship from the other direction — average
-- freight and freight share by basket-size band. If freight were
-- proportional to value, the share column would be flat; a falling
-- share means small baskets carry a heavier delivery burden.
-- (Correlation itself is computed in the findings from these
-- aggregates / raw columns; SQL bands show the shape honestly.)
SELECT
    CASE
        WHEN items_total < 50   THEN '1. basket under R$50'
        WHEN items_total < 100  THEN '2. R$50-100'
        WHEN items_total < 200  THEN '3. R$100-200'
        WHEN items_total < 500  THEN '4. R$200-500'
        ELSE                         '5. R$500+'
    END                                                  AS basket_band,
    COUNT(*)                                             AS delivered_orders,
    ROUND(AVG(items_total), 2)                           AS avg_items_total_brl,
    ROUND(AVG(freight_total), 2)                         AS avg_freight_brl,
    ROUND(100.0 * SUM(freight_total) / SUM(items_total), 1)
                                                         AS freight_share_pct,
    ROUND(AVG(item_count), 2)                            AS avg_items_per_order
FROM fact_orders
WHERE is_delivered = 1
  AND items_total > 0
GROUP BY basket_band
ORDER BY basket_band;


-- @query: monthly_trend_rolling
-- Monthly trend with a 3-month rolling average (window function:
-- AVG(...) OVER (ORDER BY month ROWS BETWEEN 2 PRECEDING AND
-- CURRENT ROW)). Revenue = items_total on delivered orders.
-- Partial first/last months are flagged; the rolling average at the
-- very start averages fewer than 3 months, which is normal.
WITH monthly AS (
    SELECT
        SUBSTR(purchase_date, 1, 7)                      AS purchase_month,
        COUNT(*)                                         AS delivered_orders,
        SUM(items_total)                                 AS revenue_brl,
        AVG(is_late)                                     AS late_rate
    FROM fact_orders
    WHERE is_delivered = 1
    GROUP BY purchase_month
)
SELECT
    purchase_month,
    CASE WHEN purchase_month <= '2016-12'
              THEN 'sparse start-up period'
         WHEN purchase_month = '2018-10'
              THEN 'partial month' ELSE '' END           AS month_flag,
    delivered_orders,
    ROUND(revenue_brl, 2)                                AS revenue_brl,
    ROUND(AVG(revenue_brl) OVER (
              ORDER BY purchase_month
              ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2)
                                                         AS revenue_3m_rolling_avg_brl,
    ROUND(AVG(delivered_orders) OVER (
              ORDER BY purchase_month
              ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 0)
                                                         AS orders_3m_rolling_avg,
    ROUND(100.0 * late_rate, 1)                          AS late_rate_pct,
    ROUND(revenue_brl
          / NULLIF(LAG(revenue_brl) OVER
                       (ORDER BY purchase_month), 0) - 1, 3)
                                                         AS revenue_mom_change
FROM monthly
ORDER BY purchase_month;


-- @query: q7_risk_profile_descriptive
-- Q7 GROUNDWORK ONLY — descriptive, NOT predictive. This segments
-- delivered orders by two signals known at purchase/dispatch time
-- (cross-state route, dispatch delay) and shows the historical late
-- rate in each segment. It does not score future orders; the
-- late-delivery prediction model is Phase 4.
WITH segments AS (
    SELECT
        o.is_late,
        CASE WHEN c.state = s.state THEN 'same state'
             ELSE 'cross state' END                      AS route_type,
        CASE
            WHEN julianday(o.delivered_carrier_timestamp)
                 - julianday(o.approved_timestamp) <= 1
                THEN 'dispatched <=1 day'
            WHEN julianday(o.delivered_carrier_timestamp)
                 - julianday(o.approved_timestamp) <= 3
                THEN 'dispatched 2-3 days'
            ELSE 'dispatched 4+ days'
        END                                              AS dispatch_band
    FROM fact_orders o
    JOIN dim_customer c
      ON c.customer_unique_id = o.customer_unique_id
    JOIN fact_order_items i
      ON i.order_id = o.order_id AND i.order_item_id = 1
    JOIN dim_seller s ON s.seller_id = i.seller_id
    WHERE o.is_delivered = 1
      AND o.approved_timestamp IS NOT NULL
      AND o.delivered_carrier_timestamp IS NOT NULL
)
SELECT
    route_type,
    dispatch_band,
    COUNT(*)                                             AS delivered_orders,
    ROUND(100.0 * AVG(is_late), 1)                       AS historical_late_rate_pct
FROM segments
GROUP BY route_type, dispatch_band
ORDER BY historical_late_rate_pct DESC;
