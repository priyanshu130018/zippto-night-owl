-- Zippto Night Owl Analytics: Unit Economics & Store-Night Cost Reconciliation (Post-Launch)

-- 1. Cost reconciliation: active store-night cost + zero-order store-night cost == total calendar cost
SELECT
    COUNT(*) AS total_store_nights,
    SUM(CASE WHEN night_order_count > 0 THEN 1 ELSE 0 END) AS active_store_nights,
    SUM(CASE WHEN night_order_count = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
    SUM(night_order_count) AS total_night_orders_in_enabled_stores,
    SUM(store_night_fixed_cost) AS total_fixed_night_store_cost,
    SUM(CASE WHEN night_order_count > 0 THEN store_night_fixed_cost ELSE 0.0 END) AS allocated_active_store_cost,
    SUM(CASE WHEN night_order_count = 0 THEN store_night_fixed_cost ELSE 0.0 END) AS unallocated_zero_order_store_cost
FROM night_store_night_facts;

-- 2. Summary by daypart (post-launch) including zero-order store-nights in night fixed cost
WITH order_agg AS (
    SELECT
        daypart,
        is_night,
        COUNT(*) AS orders,
        SUM(gmv) AS gross_gmv,
        SUM(refund_amount_abs) AS refund_gmv,
        SUM(net_gmv) AS net_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost,
        SUM(cm_before_store_cost) AS cm_before_store_cost,
        SUM(cm_after_active_store_cost) AS cm_after_active_store_cost,
        AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0 AS on_time_pct,
        SUM(refund_amount_abs) / NULLIF(SUM(gmv), 0) * 100.0 AS refund_rate_pct
    FROM v_order_economics
    WHERE is_post_launch = TRUE
    GROUP BY 1, 2
),
fixed_cost AS (
    SELECT
        SUM(store_night_fixed_cost) AS total_night_fixed_cost,
        SUM(CASE WHEN night_order_count = 0 THEN store_night_fixed_cost ELSE 0.0 END) AS zero_order_cost
    FROM night_store_night_facts
)
SELECT
    o.daypart,
    o.orders,
    ROUND(o.gross_gmv, 2) AS gross_gmv,
    ROUND(o.refund_gmv, 2) AS refund_gmv,
    ROUND(o.net_gmv, 2) AS net_gmv,
    ROUND(o.gross_gmv / o.orders, 2) AS aov_gmv,
    ROUND(o.net_revenue / o.orders, 2) AS net_rev_per_order,
    ROUND(o.rider_cost / o.orders, 2) AS rider_cost_per_order,
    ROUND(o.packaging_cost / o.orders, 2) AS packaging_cost_per_order,
    ROUND(CASE WHEN o.is_night THEN fc.total_night_fixed_cost ELSE 0.0 END, 2) AS total_night_store_cost,
    ROUND(CASE WHEN o.is_night THEN fc.total_night_fixed_cost / o.orders ELSE 0.0 END, 2) AS night_store_cost_per_order,
    ROUND(o.cm_before_store_cost / o.orders, 2) AS cm_before_store_per_order,
    ROUND((o.cm_before_store_cost - CASE WHEN o.is_night THEN fc.total_night_fixed_cost ELSE 0.0 END), 2) AS total_contribution_margin,
    ROUND((o.cm_before_store_cost - CASE WHEN o.is_night THEN fc.total_night_fixed_cost ELSE 0.0 END) / o.orders, 2) AS contribution_margin_per_order,
    ROUND(o.on_time_pct, 2) AS on_time_pct,
    ROUND(o.refund_rate_pct, 2) AS refund_rate_pct
FROM order_agg o
CROSS JOIN fixed_cost fc
ORDER BY o.is_night DESC;

-- 3. Night unit economics by city (post-launch, includes zero-order store-nights)
WITH city_orders AS (
    SELECT
        city,
        COUNT(*) AS orders,
        SUM(gmv) AS gross_gmv,
        SUM(refund_amount_abs) AS refund_gmv,
        SUM(net_gmv) AS net_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost,
        SUM(cm_before_store_cost) AS cm_before_store_cost,
        AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0 AS on_time_pct
    FROM v_order_economics
    WHERE is_post_launch = TRUE AND is_night = TRUE
    GROUP BY 1
),
city_store_cost AS (
    SELECT
        city,
        COUNT(*) AS store_nights,
        SUM(CASE WHEN night_order_count = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
        SUM(store_night_fixed_cost) AS total_night_store_cost
    FROM night_store_night_facts
    GROUP BY 1
)
SELECT
    o.city,
    o.orders,
    sc.store_nights,
    sc.zero_order_store_nights,
    ROUND(o.gross_gmv, 2) AS gross_gmv,
    ROUND(o.net_gmv, 2) AS net_gmv,
    ROUND(o.gross_gmv / o.orders, 2) AS aov_gmv,
    ROUND(o.net_revenue / o.orders, 2) AS net_rev_per_order,
    ROUND(o.rider_cost / o.orders, 2) AS rider_cost_per_order,
    ROUND(o.packaging_cost / o.orders, 2) AS packaging_cost_per_order,
    ROUND(sc.total_night_store_cost / o.orders, 2) AS night_store_cost_per_order,
    ROUND(sc.total_night_store_cost, 2) AS total_night_store_cost,
    ROUND((o.cm_before_store_cost - sc.total_night_store_cost), 2) AS total_cm,
    ROUND((o.cm_before_store_cost - sc.total_night_store_cost) / o.orders, 2) AS cm_per_order,
    ROUND(o.on_time_pct, 2) AS on_time_pct,
    ROUND(o.refund_gmv / NULLIF(o.gross_gmv, 0) * 100.0, 2) AS refund_rate_pct
FROM city_orders o
JOIN city_store_cost sc ON o.city = sc.city
ORDER BY cm_per_order ASC;
