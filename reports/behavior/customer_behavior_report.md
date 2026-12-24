# Zippto Night Owl — Customer Day vs Night Behavior Analysis (Bonus)

**Question**: Do customers who order at night also order more during the day — and is that a causal lift or pre-existing selection?

## 1. Pre-Launch vs Post-Launch Daytime Orders (Unadjusted & DiD)

| Metric (per user) | Night Users (n=8,968) | Non-Night Users (n=33,032) | Diff | 95% CI | p-value |
|---|---:|---:|---:|---|---:|
| Pre-launch day orders (W1–W8) | 3.4539 | 3.3991 | +0.0548 | [-0.0162, +0.1258] | 1.302e-01 |
| Post-launch day orders (W9–W16) | 3.4391 | 3.4373 | +0.0018 | [-0.0694, +0.0731] | 9.602e-01 |
| **DiD change (Post − Pre day orders)** | **-0.0148** | **+0.0382** | **-0.0530** | **[-0.1141, +0.0081]** | **8.890e-02** |
| Pre-launch day GMV (₹) | ₹1,991.08 | ₹1,960.87 | ₹+30.21 | [₹-12.35, ₹+72.77] | 1.641e-01 |
| Post-launch day GMV (₹) | ₹1,976.54 | ₹1,978.02 | ₹-1.48 | [₹-44.07, ₹+41.12] | 9.458e-01 |

## 2. Segment Breakdown by Post-Launch Night Ordering Frequency

| Segment | Users | Pre Day Ord/User | Post Day Ord/User | Δ Day Orders | Avg Night Orders |
|---|---:|---:|---:|---:|---:|
| Non-night (0) | 33,032 | 3.399 | 3.437 | +0.038 | 0.00 |
| One-time night (1) | 1,281 | 3.340 | 3.425 | +0.086 | 1.00 |
| Moderate night (2-3) | 4,116 | 3.479 | 3.448 | -0.031 | 2.50 |
| Power night (4+) | 3,571 | 3.466 | 3.434 | -0.032 | 4.98 |

## 3. Causal Caution & Interpretation

- **Correlation (Pre-day vs Post-night)**: r = `0.0082` (p = `9.232e-02`).
- **Correlation (Day Δ vs Post-night)**: r = `-0.0088` (p = `7.257e-02`).
- **Randomized experiment check (Day Δ: free_delivery − control)**: `+0.0392` orders/user (p = `0.1252`).
- **Takeaway**: Comparing night users vs non-night users *observational-only* conflates **selection bias** (heavy users may adopt new features earlier) with any true cross-daypart halo. Rely on the **difference-in-differences change** and the **randomized experiment check** rather than raw post-launch day comparisons before claiming causality.
