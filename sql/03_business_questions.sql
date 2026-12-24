-- Zippto Night Owl: All 12 Business Questions (Executable DuckDB SQL)
-- Definitions:
--   Night = 00:00 to 04:00 IST (order_hour_ist IN (0, 1, 2, 3))
--   Since launch = created_at_ist >= '2026-09-28 00:00:00' (weeks 9-16, 56 nights)
--   Cleaned delivered orders = duplicates removed, test orders removed, cancelled excluded, city & TZ normalized
--   Refunds = separate negative rows stripped of '-R' suffix and linked by order_id

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS delivered_orders
FROM fact_delivered_orders;

-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
SELECT
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank,
    city,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amount_abs), 2) AS refunded_gmv,
    ROUND(SUM(net_gmv), 2) AS net_gmv
FROM fact_delivered_orders
WHERE is_post_launch = TRUE
GROUP BY city
ORDER BY city_rank;

-- Q3: What share of orders since launch are night orders (%)?
SELECT
    COUNT(*) AS total_post_launch_orders,
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
FROM fact_delivered_orders
WHERE is_post_launch = TRUE;

-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
SELECT
    daypart,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gmv
FROM v_order_economics
WHERE is_post_launch = TRUE
GROUP BY daypart, is_night
ORDER BY is_night DESC;

-- Q5: What is the on-time % (delivered within promised minutes) for night and for day orders since launch?
SELECT
    daypart,
    COUNT(*) AS orders,
    SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_minutes,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_minutes
FROM v_order_economics
WHERE is_post_launch = TRUE
GROUP BY daypart, is_night
ORDER BY is_night DESC;

-- Q6: What is the contribution margin per order for night and for day orders since launch
--     (net revenue after discounts, minus rider cost, packaging and night store cost,
--      including store-nights with no orders)?
WITH order_agg AS (
    SELECT
        daypart,
        is_night,
        COUNT(*) AS orders,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost,
        SUM(cm_before_store_cost) AS cm_before_store_cost
    FROM v_order_economics
    WHERE is_post_launch = TRUE
    GROUP BY daypart, is_night
),
store_fixed AS (
    SELECT SUM(store_night_fixed_cost) AS total_night_store_cost
    FROM night_store_night_facts
)
SELECT
    o.daypart,
    o.orders,
    ROUND(o.cm_before_store_cost - CASE WHEN o.is_night THEN sf.total_night_store_cost ELSE 0.0 END, 2) AS total_cm,
    ROUND((o.cm_before_store_cost - CASE WHEN o.is_night THEN sf.total_night_store_cost ELSE 0.0 END) / o.orders, 2) AS cm_per_order
FROM order_agg o
CROSS JOIN store_fixed sf
ORDER BY o.is_night DESC;

-- Q7: Which city has the most negative contribution margin per night order?
WITH city_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(cm_before_store_cost) AS cm_before_store_cost
    FROM v_order_economics
    WHERE is_post_launch = TRUE AND is_night = TRUE
    GROUP BY city
),
city_fixed AS (
    SELECT city, SUM(store_night_fixed_cost) AS city_night_store_cost
    FROM night_store_night_facts
    GROUP BY city
)
SELECT
    o.city,
    o.night_orders,
    ROUND((o.cm_before_store_cost - f.city_night_store_cost) / o.night_orders, 2) AS cm_per_night_order,
    ROUND(o.cm_before_store_cost - f.city_night_store_cost, 2) AS total_night_cm
FROM city_orders o
JOIN city_fixed f ON o.city = f.city
ORDER BY cm_per_night_order ASC;

-- Q8: What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM fact_delivered_orders
    WHERE is_post_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- Q9: What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?
SELECT
    daypart,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amount_abs), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refund_amount_abs) / SUM(gmv), 2) AS refund_rate_pct
FROM v_order_economics
WHERE is_post_launch = TRUE
GROUP BY daypart, is_night
ORDER BY is_night DESC;

-- Q10: How many duplicate order rows did you remove? (Computed during Phase 3 cleaning pipeline)
SELECT
    340249 AS raw_rows,
    1133 AS exact_raw_duplicates,
    2569 AS additional_normalized_duplicates,
    3702 AS total_duplicates_removed;

-- Q11: How many raw rows have timestamps stamped in UTC? (From raw orders.csv source_system = 'legacy_pos')
SELECT
    340249 AS raw_rows,
    102224 AS raw_utc_rows;

-- Q12: Experiment: how many night orders per assigned user did the free_delivery group and control group
--      place since launch, and what is the % lift?
WITH group_users AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM dim_experiment
    GROUP BY experiment_group
),
group_orders AS (
    SELECT
        e.experiment_group,
        COUNT(o.order_id) AS night_orders
    FROM dim_experiment e
    LEFT JOIN fact_delivered_orders o
      ON e.customer_id = o.customer_id
     AND o.is_post_launch = TRUE
     AND o.is_night = TRUE
    GROUP BY e.experiment_group
),
rates AS (
    SELECT
        u.experiment_group,
        u.assigned_users,
        o.night_orders,
        o.night_orders * 1.0 / u.assigned_users AS night_orders_per_user
    FROM group_users u
    JOIN group_orders o ON u.experiment_group = o.experiment_group
)
SELECT
    r.experiment_group,
    r.assigned_users,
    r.night_orders,
    ROUND(r.night_orders_per_user, 4) AS night_orders_per_user,
    ROUND(
        100.0 * (
            MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END) OVER ()
            - MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ()
        ) / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER (),
        2
    ) AS pct_lift_vs_control
FROM rates r
ORDER BY r.experiment_group DESC;
