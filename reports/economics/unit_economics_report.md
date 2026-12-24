# Zippto Night Owl — Database & Unit Economics Report (M2)

DuckDB Warehouse: `data/warehouse/zippto_night_owl.duckdb`  
Post-launch window: **2026-09-28** to **2026-11-22** (56 nights, 16 night-enabled stores = 896 store-nights).

## 1. Cost Sheet Formula & Refund Treatment

- **Net revenue (primary, per `cost_sheet.json`)**: `0.22 × (GMV − discount) + delivery_fee`
- **Packaging cost**: `₹7.00` per delivered order
- **Rider cost**: `₹58.00` (00–03 IST), `₹42.00` (04–05, 22–23 IST), `₹34.00` (06–21 IST)
- **Night store fixed cost**: `₹2,300.00` per night-enabled store per night, regardless of order volume (zero-order store-nights included!)
- **Refund treatment**: Primary contribution margin strictly matches the `cost_sheet.json` specification (`net revenue = 22% of (GMV − discount) + delivery fee`). We also report a **refund-margin-adjusted sensitivity** (`0.22 × (GMV − discount − refund_amount_abs) + delivery_fee`) below so finance stakeholders can see the incremental impact of refunds. Gross GMV minus refunds = Net GMV (reported explicitly in Q2 and Q9).

## 2. Store-Night Fixed Cost Reconciliation

- Total store-nights (`16 stores × 56 nights`): **896**
- Active store-nights (>0 orders): **896** → allocated ₹2,060,800.00
- Zero-order store-nights (=0 orders): **0** → unallocated ₹0.00
- Total fixed night store cost: **₹2,060,800.00** (reconciliation diff: ₹0.000000)
- Night orders at non-night-enabled stores: **0**

## 3. Unit Economics by Daypart (Post-Launch)

| Daypart | Orders | AOV (GMV) | Net Rev/Ord | Rider/Ord | Pack/Ord | Store/Ord | CM/Ord | CM/Ord (Ref-Adj) | On-Time % | Refund % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Night (00-04) | 29,343 | ₹475.08 | ₹113.71 | ₹58.00 | ₹7.00 | ₹70.23 | ₹-21.52 | ₹-24.36 | 80.31% | 2.72% |
| Day (04-24) | 144,383 | ₹575.30 | ₹138.99 | ₹34.81 | ₹7.00 | ₹0.00 | ₹97.17 | ₹94.88 | 66.58% | 1.81% |

## 4. Night Unit Economics by City (Post-Launch)

| City | Orders | Store-Nights | Zero-Ord Nights | AOV (GMV) | Net Rev/Ord | Store Cost/Ord | Total CM | CM/Ord | CM/Ord (Ref-Adj) | On-Time % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Hyderabad | 5,061 | 224 | 0 | ₹478.21 | ₹114.65 | ₹101.80 | ₹-263,896.17 | ₹-52.14 | ₹-54.67 | 80.08% |
| Gurugram | 5,239 | 224 | 0 | ₹471.39 | ₹112.68 | ₹98.34 | ₹-265,379.95 | ₹-50.65 | ₹-53.49 | 79.92% |
| Mumbai | 8,973 | 224 | 0 | ₹472.94 | ₹113.01 | ₹57.42 | ₹-84,421.58 | ₹-9.41 | ₹-12.34 | 80.73% |
| Bengaluru | 10,070 | 224 | 0 | ₹477.32 | ₹114.39 | ₹51.16 | ₹-17,815.72 | ₹-1.77 | ₹-4.69 | 80.26% |

## 5. Unit Economics by Hour Band (Post-Launch)

| Hour Band | Orders | AOV (GMV) | Net Rev/Ord | Rider/Ord | Pack/Ord | Store/Ord | CM/Ord | On-Time % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Night (00-04) | 29,343 | ₹475.08 | ₹113.71 | ₹58.00 | ₹7.00 | ₹70.23 | ₹-21.52 | 80.31% |
| Morning (06-12) | 30,545 | ₹573.51 | ₹138.61 | ₹34.00 | ₹7.00 | ₹0.00 | ₹97.61 | 66.46% |
| Afternoon (12-18) | 49,634 | ₹577.25 | ₹139.42 | ₹34.00 | ₹7.00 | ₹0.00 | ₹98.42 | 66.91% |
| Evening (18-22) | 49,548 | ₹574.40 | ₹138.77 | ₹34.00 | ₹7.00 | ₹0.00 | ₹97.77 | 66.11% |
| Late Evening (22-24) | 14,656 | ₹575.48 | ₹139.02 | ₹42.00 | ₹7.00 | ₹0.00 | ₹90.02 | 67.34% |

## 6. Night Unit Economics by Week (Post-Launch)

| Week | Night Orders | Store-Nights | Zero-Ord Nights | Net Rev/Ord | Store Cost/Ord | Total CM | CM/Ord | On-Time % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| W9 | 3,946 | 112 | 0 | ₹111.32 | ₹65.28 | ₹-74,807.40 | ₹-18.96 | 80.77% |
| W10 | 3,766 | 112 | 0 | ₹114.31 | ₹68.40 | ₹-71,907.15 | ₹-19.09 | 80.03% |
| W11 | 3,791 | 112 | 0 | ₹113.53 | ₹67.95 | ₹-73,619.05 | ₹-19.42 | 80.32% |
| W12 | 3,560 | 112 | 0 | ₹113.54 | ₹72.36 | ₹-84,807.77 | ₹-23.82 | 80.42% |
| W13 | 3,538 | 112 | 0 | ₹114.09 | ₹72.81 | ₹-83,929.25 | ₹-23.72 | 80.55% |
| W14 | 3,637 | 112 | 0 | ₹114.42 | ₹70.83 | ₹-77,843.32 | ₹-21.40 | 80.51% |
| W15 | 3,567 | 112 | 0 | ₹113.62 | ₹72.22 | ₹-84,179.62 | ₹-23.60 | 79.93% |
| W16 | 3,538 | 112 | 0 | ₹115.08 | ₹72.81 | ₹-80,419.86 | ₹-22.73 | 79.93% |
