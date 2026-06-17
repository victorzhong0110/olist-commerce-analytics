-- Stage 4: order-level analysis frame for the causal study (late delivery -> review).
-- One row per delivered order with a review. Distance computed in-SQL via haversine
-- over zip-prefix centroids. Loaded by src/causal_psm.py.
WITH zip_centroid AS (
    SELECT geolocation_zip_code_prefix AS zip,
           AVG(geolocation_lat) AS lat,
           AVG(geolocation_lng) AS lng
    FROM geolocation
    GROUP BY 1
),
item_agg AS (
    SELECT oi.order_id,
           SUM(oi.price)                          AS price,
           SUM(oi.freight_value)                  AS freight,
           COUNT(*)                               AS n_items,
           COUNT(DISTINCT oi.seller_id)           AS n_sellers,
           SUM(COALESCE(p.product_weight_g, 0))   AS weight_g,
           SUM(COALESCE(p.product_length_cm, 0) * COALESCE(p.product_height_cm, 0)
               * COALESCE(p.product_width_cm, 0)) AS volume_cm3,
           arg_max(oi.seller_id, oi.price)        AS rep_seller_id,   -- seller of priciest item
           arg_max(p.product_category_name, oi.price) AS category     -- dominant category
    FROM order_items oi
    LEFT JOIN products p USING (product_id)
    GROUP BY oi.order_id
),
order_review AS (
    SELECT order_id, AVG(review_score) AS review_score
    FROM order_reviews
    GROUP BY order_id
)
SELECT
    o.order_id,
    CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date
         THEN 1 ELSE 0 END                                          AS is_late,
    orv.review_score,
    ia.price, ia.freight, ia.n_items, ia.n_sellers,
    ia.weight_g, ia.volume_cm3, ia.category,
    date_diff('day', o.order_purchase_timestamp, o.order_estimated_delivery_date) AS est_window_days,
    strftime(o.order_purchase_timestamp, '%Y-%m')                   AS purchase_month,
    2 * 6371 * asin(sqrt(
        pow(sin(radians(sc.lat - cc.lat) / 2), 2)
        + cos(radians(cc.lat)) * cos(radians(sc.lat))
          * pow(sin(radians(sc.lng - cc.lng) / 2), 2)
    ))                                                              AS distance_km
FROM orders o
JOIN order_review orv USING (order_id)
JOIN item_agg ia      USING (order_id)
JOIN customers c ON c.customer_id = o.customer_id
JOIN sellers   s ON s.seller_id   = ia.rep_seller_id
LEFT JOIN zip_centroid cc ON cc.zip = c.customer_zip_code_prefix
LEFT JOIN zip_centroid sc ON sc.zip = s.seller_zip_code_prefix
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_estimated_delivery_date IS NOT NULL;
