# Competition Walkthrough Q&A (Grounded in Actual Code)

### Q1. Why couldn't you just call `df.drop_duplicates()` on `orders.csv`?
In `src/clean.py` (`clean_orders_dataframe`), raw `orders.csv` has **1,133** exact duplicate rows, but **3,702** total semantic duplicates. The extra **2,569** duplicates came from the same order logged once by `app` (IST, canonical/varied city string) and once by `legacy_pos` (UTC `Z`, different city spelling). We normalize city names and convert UTC→IST *before* deduplicating on the 14 semantic order columns, deterministically keeping `app` rows first.

### Q2. How did you verify timezone conversion didn't introduce bugs?
`parse_timestamps_to_ist()` parses `source_system == 'legacy_pos'` (102,224 rows, 100% ending in `Z`) as UTC and converts to `Asia/Kolkata`, then strips tz-info to naive IST for clean DuckDB `TIMESTAMP` interoperability. Unit test `test_parse_timestamps_to_ist_boundary` checks the exact midnight boundary (`2026-09-27T18:30:00Z` → `2026-09-28 00:00:00 IST` vs `18:29:59Z` → `2026-09-27 23:59:59 IST`). Fixing timezones changed **17,710** night/day classifications and **201** launch-window classifications.

### Q3. How were refunds linked and treated?
Every `REFUNDED` row's `order_id` carries an `-R` suffix (`O0306630-R`). Direct joining matched **0** rows. Stripping `-R` in `src/clean.py` linked **10,005 / 10,005** valid refunds to delivered orders (0 unmatched, 0 linked to cancelled). For net GMV (Q2) and refund rate (Q9), we subtract `refund_amount_abs` from gross GMV. For contribution margin (Q6), primary CM strictly follows `cost_sheet.json` (`0.22 * (GMV - discount) + delivery_fee`), and we additionally publish a refund-margin-adjusted sensitivity (`−₹24.36/order` night vs `−₹21.52/order` primary).

### Q4. How do you ensure zero-order store-nights are never dropped?
In `sql/01_schema_and_views.sql`, `night_store_calendar` cross-joins `post_launch_calendar` (56 nights: `2026-09-28` to `2026-11-22`) with all `dim_stores WHERE night_enabled = TRUE` (16 stores = **896 store-nights**). Every store-night receives ₹2,300 fixed cost (**₹2,060,800** total). Verified in `tests/test_economics.py` that `active_cost + zero_order_cost == total_cost`.

### Q5. Why recommend NOT rolling out free delivery despite +14.85% lift?
In `src/experiment.py`, randomization passes SRM (`p = 0.339`) and city balance (`p = 0.492`). Although overall ITT lift is `+14.85%` (`0.7467` vs `0.6501` night orders/user, `p = 1.66e-10`), three facts kill the business case:
1. **Novelty decay**: weekly lift falls from **+36.57% (W9)** to **−0.03% (W16, `p = 0.994`)**.
2. **Zero new-user conversion lift**: `21.53%` vs `21.18%` (`p = 0.377`).
3. **Margin destruction**: night variable CM/user drops **−₹12.48/user (−30.96%, `p = 5.50e-48`)**.

### Q6. Is the `Ask the Data` chatbot safe against SQL injection or hallucination?
Yes. `src/chatbot.py` passes every query (LLM or deterministic) through `validate_readonly_sql()`, allowing only a single `SELECT`/`WITH` statement, blocking all DDL/DML (`DROP`, `DELETE`, `INSERT`, `COPY`, `ATTACH`, `PRAGMA`, etc.) and blocking direct filesystem reads (`.csv`, `.parquet`, `.duckdb`). DuckDB itself is also opened with `read_only=True`. Unsupported out-of-scope questions are refused explicitly.

### Q7. How do you know the dashboard matches the SQL report numbers?
`tests/test_dashboard_queries.py` executes `query_filtered_kpis()` directly against DuckDB with default filters and asserts exact reconciliation against `reports/economics/economics_summary.json` for total orders, net GMV, total contribution margin, and Hyderabad night CM/order (`−₹52.14`).
