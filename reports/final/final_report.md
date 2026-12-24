# Zippto Night Owl Analytics — Comprehensive Final Report (M6 & M7)

**Dataset**: Zippto Night Owl (v1.1), 16 weeks (`2026-08-03` to `2026-11-22` IST; post-launch W9–W16 = 56 nights).  
**Pipeline**: Reproducible Python + DuckDB + Streamlit + Plotly + pytest (all automated checks passing).

---

## 1. Executive Summary & CFO One-Page Memo

See standalone memo at [`reports/final/cfo_memo.md`](cfo_memo.md). Key headline:
- **Night variable CM**: `+₹48.71/order` | **Fixed store cost**: `₹70.23/order` (`₹20.61L` total) | **Night net CM**: `−₹21.52/order` (`−₹6.32L` total)
- **Day net CM**: `+₹97.17/order` (`+₹1.40 Cr` total)
- **Experiment**: `+14.85%` order lift overall (`p = 1.66e-10`), fading to **−0.03% in W16 (`p = 0.994`)**, while cutting variable CM by **−₹12.48/user (−30.96%)**

---

## 2. Data Quality & Cleaning Audit (M1)

| Stage | Count | Key Finding |
|---|---:|---|
| Original raw rows (`orders.csv`) | 340,249 | 9 input files verified untouched |
| Exact raw duplicates | 1,133 | Naive `drop_duplicates()` misses 2,569 semantic dupes |
| Additional dupes after city + UTC→IST norm | 2,569 | Caused by mixed `app` (IST) vs `legacy_pos` (UTC) & city spellings |
| **Total duplicates removed** | **3,702** | 0 conflicting duplicate `order_id`s |
| Non-canonical city spellings normalized | 102,359 | e.g., `Bombay`, `BLR`, `Bangalore`, `Gurgaon`, `Hyd`, trailing spaces |
| Raw UTC timestamps (`legacy_pos`) | 102,224 | 17,710 night flips & 201 launch flips corrected |
| Unique test rows removed | 900 | 917 raw test rows; 100% of missing customer FKs |
| Cancelled orders excluded | 8,661 | Excluded from delivered KPIs |
| Valid linked refunds (`-R` suffix stripped) | 10,005 | Direct join matched 0; suffix-stripped matched 100% (0 unmatched) |
| **Cleaned delivered orders (16 weeks)** | **316,981** | Post-launch: 173,726 (29,343 night + 144,383 day) |

---

## 3. Profitability & Unit Economics (M2)

- **Primary Formula (`cost_sheet.json`)**: `Net revenue = 22% × (GMV − discount) + delivery fee`.
- **Variable Costs**: Rider cost `₹58` (00–03 IST), `₹42` (04–05, 22–23 IST), `₹34` (06–21 IST); Packaging `₹7/order`.
- **Fixed Night Store Cost**: `₹2,300/store-night` × 16 night-enabled stores × 56 nights = `896` store-nights = **`₹2,060,800.00`** (diff = `₹0.00`).
- **Refund Treatment**: Primary CM follows `cost_sheet.json` verbatim; refund-margin-adjusted sensitivity (`0.22 × (GMV − discount − refund_abs) + delivery_fee`) is also reported (`−₹24.36/order` night vs `−₹21.52/order` primary).

### Daypart Comparison (Post-Launch)

| Daypart | Orders | AOV (GMV) | Net Rev/Ord | Rider/Ord | Pack/Ord | Store/Ord | CM/Ord | CM/Ord (Ref-Adj) | On-Time % | Refund % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Night (00-04) | 29,343 | ₹475.08 | ₹113.71 | ₹58.00 | ₹7.00 | ₹70.23 | ₹-21.52 | ₹-24.36 | 80.31% | 2.72% |
| Day (04-24) | 144,383 | ₹575.30 | ₹138.99 | ₹34.81 | ₹7.00 | ₹0.00 | ₹97.17 | ₹94.88 | 66.58% | 1.81% |

### Night Unit Economics by City (Post-Launch)

| City | Night Orders | Store-Nights | AOV | Net Rev/Ord | Store Cost/Ord | Total CM | CM/Ord | CM/Ord (Ref-Adj) | On-Time % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Hyderabad | 5,061 | 224 | ₹478.21 | ₹114.65 | ₹101.80 | ₹-263,896.17 | ₹-52.14 | ₹-54.67 | 80.08% |
| Gurugram | 5,239 | 224 | ₹471.39 | ₹112.68 | ₹98.34 | ₹-265,379.95 | ₹-50.65 | ₹-53.49 | 79.92% |
| Mumbai | 8,973 | 224 | ₹472.94 | ₹113.01 | ₹57.42 | ₹-84,421.58 | ₹-9.41 | ₹-12.34 | 80.73% |
| Bengaluru | 10,070 | 224 | ₹477.32 | ₹114.39 | ₹51.16 | ₹-17,815.72 | ₹-1.77 | ₹-4.69 | 80.26% |

> **SLA Note**: Night on-time % (`80.31%`) appears higher than Day (`66.58%`) largely because promised delivery SLA is looser at night (`15 min` vs `10 min` during the day).

---

## 4. All 12 Business Questions (M3)

Full SQL queries are available in [`sql/03_business_questions.sql`](../../sql/03_business_questions.sql) and [`reports/questions/answers_table.md`](../questions/answers_table.md).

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

---

## 5. A/B Experiment Analysis — Free Delivery (M4)

- **Randomization & Integrity**: SRM `p = 0.3389` (PASS), City Balance `p = 0.4925` (PASS), Pre-launch orders `p = 0.8257` (PASS), Fee waiver compliance = `100.0%` vs `0.0%`.
- **Orders/User (ITT)**: `0.7467` vs `0.6501` (`+14.85%`, 95% CI `[+0.0670, +0.1262]`, `p = 1.661e-10`).
- **Conversion % (ITT)**: `21.53%` vs `21.18%` (`+0.35 pp`, `p = 0.3773`, **NS**).
- **Variable CM/User (ITT)**: `₹27.82` vs `₹40.30` (`₹-12.48`, `-30.96%`, `p = 5.503e-48`).

### Weekly Novelty Decay (W9–W16)

| Week | Control Ord/User | Treat Ord/User | Lift % | p-value | Var CM Diff/User |
|---|---:|---:|---:|---:|---:|
| W9 | 0.0794 | 0.1084 | +36.57% | 5.608e-17 | ₹-0.77 |
| W10 | 0.0789 | 0.1003 | +27.19% | 1.307e-10 | ₹-1.18 |
| W11 | 0.0851 | 0.0954 | +12.05% | 2.333e-03 | ₹-1.76 |
| W12 | 0.0790 | 0.0904 | +14.42% | 3.788e-04 | ₹-1.50 |
| W13 | 0.0801 | 0.0883 | +10.19% | 1.123e-02 | ₹-1.65 |
| W14 | 0.0815 | 0.0917 | +12.51% | 1.745e-03 | ₹-1.63 |
| W15 | 0.0819 | 0.0880 | +7.47% | 6.195e-02 | ₹-1.83 |
| W16 | 0.0843 | 0.0842 | -0.03% | 9.940e-01 | ₹-2.17 |

---

## 6. Bonus Analyses

### 6.1 Customer Behavior (Night vs Day Ordering)
- Pre-launch day orders/user: `3.454` (night buyers) vs `3.399` (non-night), `p = 0.130` (NS).
- Post-launch day orders/user: `3.439` vs `3.437`, `p = 0.960` (NS).
- DiD delta (Post − Pre): `-0.0530`, `p = 0.089` (NS). No causal halo claim is supported.

### 6.2 4-Week Daily Night Demand Forecast (`2026-11-23` → `2026-12-20`)
- **All Cities**: 14-day holdout backtest — **Holt-Winters ETS** (RMSE `20.27`, MAPE **`3.12%`**) beat Seasonal Naive (RMSE `27.33`, MAPE `3.91%`). Projected 28-day total: **`14,157`** orders (`505.6`/day).
- **City Model Selection**: ETS selected in Bengaluru (`6.06%` MAPE) and Hyderabad (`7.21%` MAPE); **Seasonal Naive** retained in Gurugram (`7.56%` MAPE) and Mumbai (`9.08%` MAPE) where it beat ETS out-of-sample.

### 6.3 Ask the Data Chatbot
- Built in `src/chatbot.py` and exposed in the Streamlit `Ask the Data` view. Validates every query as a single read-only `SELECT`/`WITH`, blocks DDL/DML/filesystem probing, displays executed SQL evidence, and refuses unsupported questions honestly without hallucinating.

---

## 7. Limitations

1. **8-week post-launch window** limits long-run retention, seasonal holiday, and post-novelty steady-state inference.
2. **SUTVA / interference**: Shared households or devices may create minor spillover across randomized user arms.
3. **Partial vs full refunds**: Only `0.66%` of refunds equal full order GMV; exact fee-refund policy is not separately itemized in `cost_sheet.json`.
4. **External & SKU gaps**: Competitor promos, rider shift availability, weather, and product-level margins are absent from the dataset.

---

## 8. Honest AI Judgment Log

| Decision / Moment | Naive Trap | Verified Analytical Choice |
|---|---|---|
| Deduplication | Running `df.drop_duplicates()` removes only 1,133 rows | Normalized city spellings + UTC→IST timestamps FIRST, uncovering all **3,702** semantic duplicates (+2,569 missed!) |
| Refund linkage | Direct `order_id` join returns **0** matches | Stripped `-R` suffix to link all **10,005** valid refunds (0 unmatched) |
| Timezone conversion | Ignoring `source_system = 'legacy_pos'` UTC flag | Converted **102,224** UTC rows to IST, fixing **17,710** night/day flips and **201** launch-boundary flips |
| Experiment verdict | Celebrating headline `+14.85%` order lift and recommending rollout | Decomposed lift weekly and by CM/user: caught **novelty decay to −0.03% by W16** and **−₹12.48/user variable CM loss** |
| City worst-performer nuance | Naming only one city without checking total vs per-order | Clarified **Hyderabad** is worst *per order* (`−₹52.14`) while **Gurugram** is slightly larger *total loss* (`−₹265.4k` vs `−₹263.9k`) |
| Forecasting model selection | Forcing ETS globally even where it underperforms | Kept **Seasonal Naive** for Gurugram and Mumbai based on honest chronological 14-day holdout RMSE |
| Daytime halo claim | Interpreting raw correlations as cross-daypart lift | Ran DiD + randomized experiment check; refused to claim an unsupported daytime halo |
| On-time SLA comparison | Claiming night ops outperform day (`80.3%` vs `66.6%`) | Highlighted SLA asymmetry (`15 min` night promise vs `10 min` day promise) |
