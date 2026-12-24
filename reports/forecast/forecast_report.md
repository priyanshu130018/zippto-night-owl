# Zippto Night Owl — 4-Week Daily Night Demand Forecast (Bonus)

History: **2026-09-28** to **2026-11-22** (56 days).  
Forecast horizon: **2026-11-23** to **2026-12-20** (28 days / 4 weeks).

## 1. Chronological Backtest Results (Final 14 Observed Days)

| Scope | Seasonal Naive MAE | Seasonal Naive RMSE | Seasonal Naive MAPE | ETS MAE | ETS RMSE | ETS MAPE | Selected Model | 28-Day Total Fcst |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| **All Cities** | 19.36 | 27.33 | 3.91% | 15.49 | 20.27 | 3.12% | Holt-Winters ETS (damped, seasonal=7) | 14,157 |
| Bengaluru | 10.50 | 13.99 | 6.29% | 10.05 | 12.02 | 6.06% | Holt-Winters ETS (damped, seasonal=7) | 4,754 |
| Gurugram | 6.79 | 8.23 | 7.56% | 6.89 | 8.75 | 7.82% | Seasonal Naive (7-day) | 2,476 |
| Hyderabad | 7.86 | 9.37 | 9.47% | 6.15 | 7.24 | 7.21% | Holt-Winters ETS (damped, seasonal=7) | 2,390 |
| Mumbai | 13.50 | 19.28 | 9.08% | 16.17 | 19.73 | 10.53% | Seasonal Naive (7-day) | 4,444 |

## 2. Limitations & Uncertainty Notes

- Only **56 post-launch days** (8 weekly cycles) are available; monthly seasonality, holidays, and weather shocks are not captured.
- 95% prediction intervals widen across the 28-day horizon based on residual variance scaling.
- Demand forecast assumes current store footprint, pricing, and promo cadence remain unchanged.
