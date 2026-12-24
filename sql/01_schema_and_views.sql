-- Zippto Night Owl Analytics: DuckDB schema, calendar, and unit economics views
-- Built deterministically from Parquet outputs in data/cleaned/ and dims in data/raw/

-- Parameters table from cost_sheet.json
CREATE OR REPLACE TABLE cost_params (
    gross_margin_on_goods DOUBLE,
    packaging_cost_per_order DOUBLE,
    night_store_cost_per_store_per_night_inr DOUBLE,
    launch_date DATE,
    end_date DATE
);

-- Complete post-launch calendar (56 nights: 2026-09-28 through 2026-11-22)
CREATE OR REPLACE VIEW post_launch_calendar AS
SELECT
    CAST(gs.d AS DATE) AS order_date_ist,
    CAST(FLOOR(DATE_DIFF('day', p.launch_date, CAST(gs.d AS DATE)) / 7.0) AS INTEGER) + 9 AS week_num
FROM cost_params p,
generate_series(p.launch_date, p.end_date, INTERVAL 1 DAY) AS gs(d);

-- Cross join of every night-enabled store x every post-launch night (includes zero-order store-nights)
CREATE OR REPLACE VIEW night_store_calendar AS
SELECT
    c.order_date_ist,
    c.week_num,
    s.store_id,
    s.city,
    p.night_store_cost_per_store_per_night_inr AS store_night_fixed_cost
FROM post_launch_calendar c
CROSS JOIN dim_stores s
CROSS JOIN cost_params p
WHERE s.night_enabled = TRUE;

-- Store-night order counts and exact fixed-cost allocation
CREATE OR REPLACE VIEW night_store_night_facts AS
WITH night_orders AS (
    SELECT
        CAST(order_date_ist AS DATE) AS order_date_ist,
        store_id,
        COUNT(*) AS night_order_count,
        SUM(gmv) AS gross_gmv,
        SUM(refund_amount_abs) AS refund_gmv,
        SUM(net_gmv) AS net_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee
    FROM fact_delivered_orders
    WHERE is_post_launch = TRUE
      AND is_night = TRUE
    GROUP BY 1, 2
)
SELECT
    cal.order_date_ist,
    cal.week_num,
    cal.store_id,
    cal.city,
    cal.store_night_fixed_cost,
    COALESCE(no.night_order_count, 0) AS night_order_count,
    (COALESCE(no.night_order_count, 0) = 0) AS is_zero_order_store_night,
    CASE
        WHEN COALESCE(no.night_order_count, 0) > 0
            THEN cal.store_night_fixed_cost / no.night_order_count
        ELSE cal.store_night_fixed_cost
    END AS allocated_cost_per_order_or_idle,
    COALESCE(no.gross_gmv, 0.0) AS gross_gmv,
    COALESCE(no.refund_gmv, 0.0) AS refund_gmv,
    COALESCE(no.net_gmv, 0.0) AS net_gmv,
    COALESCE(no.total_discount, 0.0) AS total_discount,
    COALESCE(no.total_delivery_fee, 0.0) AS total_delivery_fee
FROM night_store_calendar cal
LEFT JOIN night_orders no
  ON cal.order_date_ist = no.order_date_ist
 AND cal.store_id = no.store_id;

-- Order-level economics view (delivered orders joined to dims, experiment, rider cost, allocated night store cost)
CREATE OR REPLACE VIEW v_order_economics AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    o.created_at_ist,
    CAST(o.order_date_ist AS DATE) AS order_date_ist,
    o.order_hour_ist,
    o.hour_band,
    o.week_num,
    o.is_night,
    CASE WHEN o.is_night THEN 'Night (00-04)' ELSE 'Day (04-24)' END AS daypart,
    o.is_post_launch,
    o.is_utc_raw,
    o.source_system,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    o.is_on_time,
    o.is_refunded,
    o.refund_order_id,
    o.refund_amount_abs,
    o.net_gmv,
    s.night_enabled,
    c.signup_date,
    e.experiment_group,
    e.assigned_at,
    -- Revenue & cost components (cost_sheet.json)
    p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
    p.gross_margin_on_goods * (o.gmv - o.discount - o.refund_amount_abs) + o.delivery_fee AS net_revenue_refund_margin_adj,
    rc.rider_cost_per_order AS rider_cost,
    p.packaging_cost_per_order AS packaging_cost,
    -- Per-order store cost (only spreads over orders on non-zero store-nights; idle zero-order store-nights tracked separately in night_store_night_facts)
    CASE
        WHEN o.is_post_launch AND o.is_night AND sn.night_order_count > 0
            THEN sn.store_night_fixed_cost / sn.night_order_count
        ELSE 0.0
    END AS allocated_night_store_cost_active_only,
    -- Variable contribution margin (before fixed store cost)
    (p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee)
        - rc.rider_cost_per_order
        - p.packaging_cost_per_order AS cm_before_store_cost,
    -- Fully allocated contribution margin (active store-nights spread to orders; zero-order store-nights handled in aggregate reconciliation)
    (p.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee)
        - rc.rider_cost_per_order
        - p.packaging_cost_per_order
        - CASE
            WHEN o.is_post_launch AND o.is_night AND sn.night_order_count > 0
                THEN sn.store_night_fixed_cost / sn.night_order_count
            ELSE 0.0
          END AS cm_after_active_store_cost,
    -- Refund-adjusted sensitivity (subtracts 22% margin lost on refunded GMV)
    (p.gross_margin_on_goods * (o.gmv - o.discount - o.refund_amount_abs) + o.delivery_fee)
        - rc.rider_cost_per_order
        - p.packaging_cost_per_order
        - CASE
            WHEN o.is_post_launch AND o.is_night AND sn.night_order_count > 0
                THEN sn.store_night_fixed_cost / sn.night_order_count
            ELSE 0.0
          END AS cm_after_active_store_cost_refund_margin_adj
FROM fact_delivered_orders o
CROSS JOIN cost_params p
JOIN dim_stores s ON o.store_id = s.store_id
JOIN dim_customers c ON o.customer_id = c.customer_id
JOIN dim_experiment e ON o.customer_id = e.customer_id
JOIN dim_rider_cost_by_hour rc ON o.order_hour_ist = rc.hour
LEFT JOIN night_store_night_facts sn
  ON CAST(o.order_date_ist AS DATE) = sn.order_date_ist
 AND o.store_id = sn.store_id
 AND o.is_post_launch = TRUE
 AND o.is_night = TRUE;
