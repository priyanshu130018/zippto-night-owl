# Zippto Night Owl — Data Cleaning Audit Report (M1)

Raw files in `data/raw/` remain untouched. All transformations are deterministic and tested.

## 1. Step-by-Step Row Reconciliation

| Step | Description | Rows Before | Removed | Rows After |
|---|---|---:|---:|---:|
| `1_raw_load` | Original raw order rows | 340,249 | 0 | 340,249 |
| `2_normalize_city` | Normalized 102,359 rows with non-canonical city spellings | 340,249 | 0 | 340,249 |
| `3_normalize_timestamps` | Converted 102,224 UTC rows to IST (17,710 night flips, 201 launch flips) | 340,249 | 0 | 340,249 |
| `4_deduplicate_semantic` | Removed 3,702 semantic duplicate rows (1,133 exact raw + 2,569 revealed after normalization) | 340,249 | 3,702 | 336,547 |
| `5_remove_test_orders` | Removed 900 unique test order rows (917 raw test rows) | 336,547 | 900 | 335,647 |
| `6_split_statuses_and_link_refunds` | Isolated 316,981 delivered orders; excluded 8,661 cancelled orders and separated 10,005 refund rows (10,005 linked to delivered via -R strip) | 335,647 | 18,666 | 316,981 |

## 2. Critical Quality Findings Resolved

| Metric | Count |
|---|---:|
| Raw transaction rows | 340,249 |
| Exact duplicate rows (raw `drop_duplicates()`) | 1,133 |
| Additional duplicates revealed after city + UTC→IST normalization | 2,569 |
| **Total duplicate rows removed** | **3,702** |
| Conflicting duplicate `order_id`s | 0 |
| Non-canonical city rows normalized | 102,359 |
| Raw rows stamped in UTC (`legacy_pos`) | 102,224 |
| Rows changing night/day classification after UTC→IST | 17,710 |
| Rows changing pre/post-launch classification after UTC→IST | 201 |
| Raw test rows (`is_test=True`) | 917 |
| Unique test rows removed | 900 |
| Unique cancelled orders excluded from delivered metrics | 8,661 |
| Valid refund transactions linked via `-R` suffix removal | 10,005 |
| Unmatched refund rows (after dedup & test removal) | 0 |
| **Cleaned delivered orders (all 16 weeks)** | **316,981** |
| Cleaned delivered orders since launch (`>= 2026-09-28 00:00 IST`) | 173,726 |
| Delivered night orders since launch (`00:00–04:00 IST`) | 29,343 |
| Delivered day orders since launch | 144,383 |
| Date range (delivered, IST) | `2026-08-03` to `2026-11-22` |
| Delivered rows with `week_num > 16` | 0 |

## 3. Refund Linkage & Treatment Audit

- **Refund ID convention**: every refund record ends with `-R` (e.g., `O0306630-R` → `O0306630`).
- **Valid links to delivered orders**: 10,005 / 10,005 (0 unmatched, 0 linked to cancelled).
- **Max refunds per order**: 1
- **Exact match (`refund_amount == order GMV`)**: 0.66%
- **Total refunded GMV (all weeks)**: ₹3,374,553.45
- **Total refunded GMV (post-launch orders)**: ₹1,882,781.03

## 4. Integrity Checks on Cleaned Delivered Orders

- Missing customer FKs: `0`
- Missing store FKs: `0`
- Missing rider FKs: `0`
- Null `delivered_minutes`: `0`
- Non-positive GMV: `0`
