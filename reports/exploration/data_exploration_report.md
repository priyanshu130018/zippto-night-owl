# Zippto Night Owl — Raw Data Exploration Report

All nine input files in `data/raw/` were inspected read-only without modification.

## 1. File Inventory & Profiles

| File | Size (bytes) | Rows | Columns | Exact Duplicates |
|---|---:|---:|---:|---:|
| `orders.csv` | 36,922,116 | 340,249 | 15 | 1,133 |
| `customers.csv` | 1,172,579 | 42,000 | 3 | 0 |
| `stores.csv` | 628 | 28 | 3 | 0 |
| `riders.csv` | 4,094 | 240 | 2 | 0 |
| `experiment_assignment.csv` | 1,260,629 | 42,000 | 3 | 0 |
| `cost_sheet.json` | 324 | — | — | — |
| `cost_rider_by_hour.csv` | 208 | 24 | 2 | 0 |
| `questions.md` | 1,811 | — | — | — |
| `README.md` | 810 | — | — | — |

## 2. Schemas & Missing Values (`orders.csv`)

| Column | Dtype | Missing |
|---|---|---:|
| `order_id` | `object` | 0 |
| `customer_id` | `object` | 0 |
| `store_id` | `object` | 0 |
| `rider_id` | `object` | 0 |
| `city` | `object` | 0 |
| `created_at` | `object` | 0 |
| `source_system` | `object` | 0 |
| `status` | `object` | 0 |
| `gmv` | `float64` | 0 |
| `discount` | `float64` | 0 |
| `delivery_fee` | `float64` | 0 |
| `promo_code` | `object` | 280,899 |
| `promised_minutes` | `int64` | 0 |
| `delivered_minutes` | `float64` | 18,921 |
| `is_test` | `bool` | 0 |

## 3. Data Quality Highlights

- **Raw order rows**: 340,249
- **Exact duplicate rows**: 1,133
- **Unique raw `order_id`s**: 336,547 (duplicate IDs: 3,702)
- **Non-canonical city rows**: 102,359 (unmapped values: [])
- **Timestamp column**: `created_at` | Values with `Z` or explicit offset: 102,224 | `legacy_pos` (UTC) rows: 102,224
- **Date range (IST)**: `2026-08-03 06:00:31+05:30` to `2026-11-23 05:03:47+05:30` (unparseable timestamps: 0)
- **Night classification changes after UTC→IST**: 17,710 rows
- **Launch classification changes after UTC→IST**: 201 rows
- **Raw test rows (`is_test=True`)**: 917 | Unique test `order_id`s: 900
- **Semantic duplicates (after city + timestamp normalization, ignoring raw `created_at`/`source_system`)**: 3,702
- **Duplicate `order_id`s**: 3,702
- **Source system counts**: `{'app': 238025, 'legacy_pos': 102224}`
- **Refund rows (raw)**: 10,128 | IDs ending with `-R`: 10,128
- **Refund direct join matches**: 0 vs **stripped `-R` matches**: 10,005

### Order Status Breakdown (Raw)

| Status | Count |
|---|---:|
| `DELIVERED` | 321,328 |
| `REFUNDED` | 10,128 |
| `CANCELLED` | 8,793 |

### City Spellings (Raw)

| Raw City | Row Count |
|---|---:|
| `Bengaluru` | 80,300 |
| `Mumbai` | 72,839 |
| `Gurugram` | 42,640 |
| `Hyderabad` | 42,111 |
| `Bombay` | 15,687 |
| `mumbai` | 15,577 |
| `bengaluru ` | 11,624 |
| `Bangalore` | 11,578 |
| `BLR` | 11,501 |
| `Gurgaon` | 9,228 |
| `gurugram` | 9,088 |
| `hyderabad ` | 9,041 |
| `Hyd` | 9,035 |

### Foreign Key & Dimension Integrity

- `customers.csv` PK unique: `True` | missing FK from orders: 917
- `stores.csv` PK unique: `True` | missing FK from orders: 0
- `riders.csv` PK unique: `True` | null `rider_id` in orders: 0 | non-null missing FK: 0
- `experiment_assignment.csv` PK unique: `True` | groups: `{'free_delivery': 21098, 'control': 20902}`
- Customers missing from experiment: 0 | Experiment users missing from customers: 0

### Cost Rules (`cost_sheet.json`)

```json
{
  "gross_margin_on_goods": 0.22,
  "packaging_cost_per_order": 7.0,
  "night_store_cost_per_store_per_night_inr": 2300.0,
  "notes": "Net revenue = 22% of (GMV - discount) + delivery fee. Night store cost applies to night-enabled stores for every night (00:00-04:00 IST) since launch, spread over that store-night's orders."
}
```

### Rider Cost by Hour (`cost_rider_by_hour.csv`)

| Hours | Rider Cost / Order (INR) |
|---|---:|
| [6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21] | ₹34.00 |
| [4, 5, 22, 23] | ₹42.00 |
| [0, 1, 2, 3] | ₹58.00 |
