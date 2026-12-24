# Zippto Night Owl — A/B Experiment Analysis (M4)

**Design**: Intention-to-treat (ITT) analysis on all **42,000** assigned users (`21,098` `free_delivery` vs `20,902` `control`, assigned `2026-09-28`).

## 1. Validity & Balance Checks

- **Sample Ratio Mismatch (SRM)**: `21,098` (50.23%) vs `20,902` (49.77%) — χ² = `0.915`, p = `0.3389` (PASS)
- **City balance**: χ² = `2.406`, p = `0.4925` (PASS)
- **Pre-launch orders/user (W1–W8)**: Treat `3.4076` vs Control `3.4141` (p = `0.8257`)
- **Pre-launch GMV/user (W1–W8)**: Treat ₹`1961.78` vs Control ₹`1972.91` (p = `0.5337`)
- **Delivery fee waiver compliance**: `free_delivery` night orders with ₹0 fee = **100.00%** vs `control` = **0.00%**

## 2. Primary & Secondary User-Level ITT Results

| Metric (per assigned user) | Control | Free Delivery | Diff | 95% CI | % Lift | p-value |
|---|---:|---:|---:|---|---:|---:|
| Night orders / user | 0.6501 | 0.7467 | +0.0966 | [+0.0670, +0.1262] | +14.85% | 1.661e-10 |
| Night conversion % | 21.18% | 21.53% | +0.35 pp | [-0.43, +1.14] pp | +1.67% | 3.773e-01 |
| Night GMV / user (₹) | ₹308.51 | ₹355.09 | ₹+46.57 | [₹+32.03, ₹+61.11] | +15.10% | 3.473e-10 |
| **Night variable CM / user (₹)** | ₹40.30 | ₹27.82 | ₹-12.48 | [₹-14.16, ₹-10.80] | -30.96% | 5.503e-48 |
| Day orders / user (cannibalization check) | 3.4213 | 3.4539 | +0.0326 | [-0.0260, +0.0912] | +0.95% | 2.752e-01 |
| Total post-launch orders / user | 4.0714 | 4.2006 | +0.1292 | [+0.0635, +0.1949] | +3.17% | 1.155e-04 |

> **Conditional (non-ITT) check — Night AOV per user among night orderers**: Treat ₹473.89 vs Control ₹474.34 (diff ₹-0.45, p = 0.8845). Reported for context only because conditioning on post-treatment ordering introduces selection bias.

## 3. City-Level Heterogeneous Treatment Effects

| City | Control Ord/User | Treat Ord/User | % Lift | p-value | Var CM Diff/User (₹) | Conv Diff (pp) |
|---|---:|---:|---:|---:|---:|---:|
| Bengaluru | 0.6646 | 0.7359 | +10.74% | 5.675e-03 | ₹-12.85 | -0.31 pp |
| Gurugram | 0.6280 | 0.7654 | +21.88% | 1.462e-04 | ₹-10.43 | +1.00 pp |
| Hyderabad | 0.6449 | 0.7124 | +10.47% | 5.577e-02 | ₹-14.23 | -0.35 pp |
| Mumbai | 0.6503 | 0.7681 | +18.12% | 2.051e-05 | ₹-12.26 | +1.13 pp |

## 4. Weekly Novelty Effect Check (W9–W16)

| Week | Control Ord/User | Treat Ord/User | % Lift | 95% CI (Diff) | p-value | Var CM Diff/User (₹) |
|---|---:|---:|---:|---|---:|---:|
| W9 | 0.0794 | 0.1084 | +36.57% | [+0.0222, +0.0358] | 5.608e-17 | ₹-0.77 |
| W10 | 0.0789 | 0.1003 | +27.19% | [+0.0149, +0.0280] | 1.307e-10 | ₹-1.18 |
| W11 | 0.0851 | 0.0954 | +12.05% | [+0.0037, +0.0169] | 2.333e-03 | ₹-1.76 |
| W12 | 0.0790 | 0.0904 | +14.42% | [+0.0051, +0.0177] | 3.788e-04 | ₹-1.50 |
| W13 | 0.0801 | 0.0883 | +10.19% | [+0.0019, +0.0145] | 1.123e-02 | ₹-1.65 |
| W14 | 0.0815 | 0.0917 | +12.51% | [+0.0038, +0.0166] | 1.745e-03 | ₹-1.63 |
| W15 | 0.0819 | 0.0880 | +7.47% | [-0.0003, +0.0125] | 6.195e-02 | ₹-1.83 |
| W16 | 0.0843 | 0.0842 | -0.03% | [-0.0063, +0.0063] | 9.940e-01 | ₹-2.17 |

## 5. Limitations & Guardrails

- **Unit-level vs household/network spillover (SUTVA)**: Users living in the same hostel/apartment or sharing devices could influence one another; interference cannot be ruled out.
- **Fixed store cost unchanged in short run**: Variable CM lift measures incremental margin *before* fixed night store cost; breakeven requires incremental volume above ₹2,300/store-night.
- **8-week horizon**: Novelty effects beyond week 16 cannot be observed from this dataset.
- **Multiple testing**: Secondary city and weekly slices are exploratory; unadjusted p-values should be interpreted alongside effect sizes and confidence intervals.
- **SRM note**: Always investigate any borderline SRM (p < 0.05) in logging/assignment pipelines before rolling out globally.
