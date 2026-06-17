-- Stage 1: core business metrics. Definitions live here so reruns give same numbers.
-- Run:  duckdb data/olist.duckdb < sql/10_metrics_core.sql

-- GMV = merchandise value (sum of item price, excl. freight). One row per order_item.
-- AOV = GMV / distinct delivered orders.
WITH delivered AS (
    SELECT order_id
    FROM orders
    WHERE order_status = 'delivered'
),
order_value AS (
    SELECT oi.order_id, SUM(oi.price) AS order_gmv, SUM(oi.freight_value) AS order_freight
    FROM order_items oi
    JOIN delivered d USING (order_id)
    GROUP BY oi.order_id
)
SELECT '01_overview' AS metric_block,
       COUNT(*)                              AS delivered_orders,
       ROUND(SUM(order_gmv), 2)              AS gmv_brl,
       ROUND(AVG(order_gmv), 2)              AS aov_brl,
       ROUND(SUM(order_freight), 2)          AS freight_brl
FROM order_value;

-- Monthly GMV trend (delivered orders, by purchase month)
SELECT '02_monthly_gmv' AS metric_block,
       strftime(o.order_purchase_timestamp, '%Y-%m') AS month,
       COUNT(DISTINCT oi.order_id)                   AS orders,
       ROUND(SUM(oi.price), 2)                        AS gmv_brl
FROM order_items oi
JOIN orders o USING (order_id)
WHERE o.order_status = 'delivered'
GROUP BY month
ORDER BY month;

-- Repeat-purchase rate: customers (by customer_unique_id) with >1 delivered order
WITH cust_orders AS (
    SELECT c.customer_unique_id, COUNT(DISTINCT o.order_id) AS n_orders
    FROM orders o
    JOIN customers c USING (customer_id)
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
)
SELECT '03_repeat_rate' AS metric_block,
       COUNT(*)                                                      AS customers,
       SUM(CASE WHEN n_orders > 1 THEN 1 ELSE 0 END)                 AS repeat_customers,
       ROUND(100.0 * SUM(CASE WHEN n_orders > 1 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_rate_pct
FROM cust_orders;

-- Delivery SLA: share of delivered orders that arrived AFTER the estimated date
SELECT '04_delivery_sla' AS metric_block,
       COUNT(*)                                                                 AS delivered_orders,
       SUM(CASE WHEN order_delivered_customer_date > order_estimated_delivery_date THEN 1 ELSE 0 END) AS late_orders,
       ROUND(100.0 * SUM(CASE WHEN order_delivered_customer_date > order_estimated_delivery_date THEN 1 ELSE 0 END) / COUNT(*), 2) AS late_pct,
       ROUND(AVG(date_diff('day', order_purchase_timestamp, order_delivered_customer_date)), 2) AS avg_days_to_deliver
FROM orders
WHERE order_status = 'delivered'
  AND order_delivered_customer_date IS NOT NULL
  AND order_estimated_delivery_date IS NOT NULL;

-- Review score distribution + naive (uncontrolled) late-vs-ontime gap.
-- NOTE: this naive gap is the BIASED baseline that stage-4 PSM exists to correct.
SELECT '05_review_naive_gap' AS metric_block,
       CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date
            THEN 'late' ELSE 'on_time' END AS delivery_bucket,
       COUNT(*)                            AS n_reviews,
       ROUND(AVG(r.review_score), 3)       AS avg_review_score
FROM order_reviews r
JOIN orders o USING (order_id)
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_estimated_delivery_date IS NOT NULL
GROUP BY delivery_bucket
ORDER BY delivery_bucket;
