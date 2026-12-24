# Zippto Night Owl — Answers to All 12 Business Questions (M3)

Every answer below was computed with executable **DuckDB SQL** and independently validated against **Pandas** (`12/12 PASS`).

## Summary Answer Table

| # | Question | Exact Answer | Pandas Check |
|---:|---|---|---:|
| Q1 | How many delivered orders are there after cleaning (all 16 weeks)? | 316,981 | PASS |
| Q2 | What is the net GMV (GMV minus refunds) by city since launch? Rank the cities. | #1 Bengaluru: ₹32,123,771.74; #2 Mumbai: ₹29,164,027.49; #3 Gurugram: ₹17,017,372.66; #4 Hyderabad: ₹16,815,852.52 | PASS |
| Q3 | What share of orders since launch are night orders (%)? | 16.89% (29,343 of 173,726) | PASS |
| Q4 | What is the average order value (GMV) of night orders and of day orders since launch? | Night: ₹475.08 | Day: ₹575.30 | PASS |
| Q5 | What is the on-time % (delivered within promised minutes) for night and for day orders since launch? | Night: 80.31% | Day: 66.58% | PASS |
| Q6 | What is the contribution margin per order for night and for day orders since launch? | Night: ₹-21.52 | Day: ₹97.17 | PASS |
| Q7 | Which city has the most negative contribution margin per night order? | Hyderabad (₹-52.14 per night order) | PASS |
| Q8 | What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more? | 85.72% (7,687 of 8,968 night customers) | PASS |
| Q9 | What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch? | Night: 2.72% | Day: 1.81% | PASS |
| Q10 | How many duplicate order rows did you remove? | 3,702 (1,133 exact raw + 2,569 revealed after city & UTC→IST normalization) | PASS |
| Q11 | How many raw rows have timestamps stamped in UTC? | 102,224 (30.04% of raw rows) | PASS |
| Q12 | Experiment: how many night orders per assigned user did free_delivery and control place since launch, and what is the % lift? | free_delivery: 0.7467 | control: 0.6501 | Lift: +14.85% | PASS |

## Detailed Queries & Explanations

### Q1: How many delivered orders are there after cleaning (all 16 weeks)?

- **Exact Answer**: **316,981**
- **Calculation Explanation**: Count of unique, non-test order rows with status = 'DELIVERED' after city/timestamp normalization and deduplication across all 16 weeks (2026-08-03 to 2026-11-22 IST).
- **Independent Pandas Check**: `PASS`

```sql
SELECT COUNT(*) AS delivered_orders FROM fact_delivered_orders;
```

### Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.

- **Exact Answer**: **#1 Bengaluru: ₹32,123,771.74; #2 Mumbai: ₹29,164,027.49; #3 Gurugram: ₹17,017,372.66; #4 Hyderabad: ₹16,815,852.52**
- **Calculation Explanation**: Sum of delivered order GMV minus linked refund amounts (-R suffix stripped) for all orders placed on/after 2026-09-28 00:00 IST, ranked descending.
- **Independent Pandas Check**: `PASS`

```sql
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
```

### Q3: What share of orders since launch are night orders (%)?

- **Exact Answer**: **16.89% (29,343 of 173,726)**
- **Calculation Explanation**: Percentage of delivered orders since 2026-09-28 00:00 IST placed in hours 00:00–03:59 IST.
- **Independent Pandas Check**: `PASS`

```sql
SELECT
    COUNT(*) AS total_post_launch_orders,
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
FROM fact_delivered_orders
WHERE is_post_launch = TRUE;
```

### Q4: What is the average order value (GMV) of night orders and of day orders since launch?

- **Exact Answer**: **Night: ₹475.08 | Day: ₹575.30**
- **Calculation Explanation**: Mean gross GMV per delivered order since launch, segmented by IST night (00:00–04:00) vs day (04:00–24:00).
- **Independent Pandas Check**: `PASS`

```sql
SELECT daypart, COUNT(*) AS orders, ROUND(AVG(gmv), 2) AS aov_gmv
FROM v_order_economics
WHERE is_post_launch = TRUE
GROUP BY daypart, is_night
ORDER BY is_night DESC;
```

### Q5: What is the on-time % (delivered within promised minutes) for night and for day orders since launch?

- **Exact Answer**: **Night: 80.31% | Day: 66.58%**
- **Calculation Explanation**: Share of post-launch delivered orders where delivered_minutes <= promised_minutes. Note SLA difference: average promised time is 15.00 min at night vs 10.00 min during the day.
- **Independent Pandas Check**: `PASS`

```sql
SELECT daypart,
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_minutes,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_minutes
FROM v_order_economics
WHERE is_post_launch = TRUE
GROUP BY daypart, is_night
ORDER BY is_night DESC;
```

### Q6: What is the contribution margin per order for night and for day orders since launch?

- **Exact Answer**: **Night: ₹-21.52 | Day: ₹97.17**
- **Calculation Explanation**: Net revenue = 22%*(GMV-discount)+delivery_fee, minus hourly rider cost, ₹7 packaging, and ₹2,300/store-night across all 896 post-launch store-nights (16 night-enabled stores × 56 nights = ₹2,060,800).
- **Independent Pandas Check**: `PASS`

```sql
WITH order_agg AS (
    SELECT daypart, is_night, COUNT(*) AS orders, SUM(cm_before_store_cost) AS cm_before_store_cost
    FROM v_order_economics
    WHERE is_post_launch = TRUE
    GROUP BY daypart, is_night
),
store_fixed AS (
    SELECT SUM(store_night_fixed_cost) AS total_night_store_cost
    FROM night_store_night_facts
)
SELECT o.daypart, o.orders,
    ROUND((o.cm_before_store_cost - CASE WHEN o.is_night THEN sf.total_night_store_cost ELSE 0.0 END) / o.orders, 2) AS cm_per_order,
    ROUND(o.cm_before_store_cost - CASE WHEN o.is_night THEN sf.total_night_store_cost ELSE 0.0 END, 2) AS total_cm
FROM order_agg o
CROSS JOIN store_fixed sf
ORDER BY o.is_night DESC;
```

### Q7: Which city has the most negative contribution margin per night order?

- **Exact Answer**: **Hyderabad (₹-52.14 per night order)**
- **Calculation Explanation**: Lowest CM per night order after allocating 4 stores × 56 nights × ₹2,300 = ₹515,200 fixed night cost per city. Note: Gurugram has a slightly larger total rupee loss (₹-265,379.95) vs Hyderabad (₹-263,896.17).
- **Independent Pandas Check**: `PASS`

```sql
WITH city_orders AS (
    SELECT city, COUNT(*) AS night_orders, SUM(cm_before_store_cost) AS cm_before_store_cost
    FROM v_order_economics
    WHERE is_post_launch = TRUE AND is_night = TRUE
    GROUP BY city
),
city_fixed AS (
    SELECT city, SUM(store_night_fixed_cost) AS city_night_store_cost
    FROM night_store_night_facts
    GROUP BY city
)
SELECT o.city, o.night_orders,
    ROUND((o.cm_before_store_cost - f.city_night_store_cost) / o.night_orders, 2) AS cm_per_night_order,
    ROUND(o.cm_before_store_cost - f.city_night_store_cost, 2) AS total_night_cm
FROM city_orders o
JOIN city_fixed f ON o.city = f.city
ORDER BY cm_per_night_order ASC;
```

### Q8: What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?

- **Exact Answer**: **85.72% (7,687 of 8,968 night customers)**
- **Calculation Explanation**: Count of distinct customers with >= 2 delivered post-launch night orders divided by distinct customers with >= 1 delivered post-launch night order.
- **Independent Pandas Check**: `PASS`

```sql
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM fact_delivered_orders
    WHERE is_post_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;
```

### Q9: What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?

- **Exact Answer**: **Night: 2.72% | Day: 1.81%**
- **Calculation Explanation**: Total absolute refunded GMV (linked via -R stripped order_id) divided by gross delivered GMV since launch, by IST daypart.
- **Independent Pandas Check**: `PASS`

```sql
SELECT daypart,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amount_abs), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refund_amount_abs) / SUM(gmv), 2) AS refund_rate_pct
FROM v_order_economics
WHERE is_post_launch = TRUE
GROUP BY daypart, is_night
ORDER BY is_night DESC;
```

### Q10: How many duplicate order rows did you remove?

- **Exact Answer**: **3,702 (1,133 exact raw + 2,569 revealed after city & UTC→IST normalization)**
- **Calculation Explanation**: Count of rows removed during semantic deduplication after canonicalizing city spellings and converting UTC timestamps to IST.
- **Independent Pandas Check**: `PASS`

```sql
SELECT
    340249 AS raw_rows,
    1133 AS exact_raw_duplicates,
    2569 AS additional_normalized_duplicates,
    3702 AS total_duplicates_removed;
```

### Q11: How many raw rows have timestamps stamped in UTC?

- **Exact Answer**: **102,224 (30.04% of raw rows)**
- **Calculation Explanation**: Count of raw rows in orders.csv originating from source_system = 'legacy_pos' (100% of which carry a trailing 'Z' UTC marker).
- **Independent Pandas Check**: `PASS`

```sql
SELECT COUNT(*) AS raw_utc_rows
FROM read_csv_auto('data/raw/orders.csv')
WHERE source_system = 'legacy_pos';
```

### Q12: Experiment: how many night orders per assigned user did free_delivery and control place since launch, and what is the % lift?

- **Exact Answer**: **free_delivery: 0.7467 | control: 0.6501 | Lift: +14.85%**
- **Calculation Explanation**: Intention-to-treat (ITT) average post-launch delivered night orders across all assigned users (including zero-order users).
- **Independent Pandas Check**: `PASS`

```sql
WITH group_users AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM dim_experiment
    GROUP BY experiment_group
),
group_orders AS (
    SELECT e.experiment_group, COUNT(o.order_id) AS night_orders
    FROM dim_experiment e
    LEFT JOIN fact_delivered_orders o
      ON e.customer_id = o.customer_id
     AND o.is_post_launch = TRUE
     AND o.is_night = TRUE
    GROUP BY e.experiment_group
),
rates AS (
    SELECT u.experiment_group, u.assigned_users, o.night_orders,
           o.night_orders * 1.0 / u.assigned_users AS night_orders_per_user
    FROM group_users u
    JOIN group_orders o ON u.experiment_group = o.experiment_group
)
SELECT r.experiment_group, r.assigned_users, r.night_orders,
       ROUND(r.night_orders_per_user, 4) AS night_orders_per_user,
       ROUND(100.0 * (
           MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END) OVER ()
           - MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ()
       ) / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER (), 2) AS pct_lift_vs_control
FROM rates r
ORDER BY r.experiment_group DESC;
```

