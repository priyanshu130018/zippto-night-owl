"""Phase 9 (Bonus): 4-week daily night demand forecast with chronological backtesting."""

from __future__ import annotations

import json
import warnings

import duckdb
import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from src.config import DB_PATH, REPORTS_DIR, ensure_dirs

warnings.filterwarnings("ignore")


def _metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    err = y_true - y_pred
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err**2)))
    mape = float(np.mean(np.abs(err) / np.maximum(y_true, 1e-6)) * 100.0)
    return {"mae": round(mae, 2), "rmse": round(rmse, 2), "mape_pct": round(mape, 2)}


def _forecast_series(y: pd.Series, horizon: int = 28) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, str]:
    """Return (naive_fc, ets_fc, ci_low, ci_high, best_model_name)."""
    vals = y.values.astype(float)
    # Seasonal naive (7-day lag)
    last_week = vals[-7:]
    naive_fc = np.tile(last_week, int(np.ceil(horizon / 7)))[:horizon]

    # Holt-Winters additive weekly seasonality (damped trend)
    try:
        ets_fit = ExponentialSmoothing(
            vals,
            trend="add",
            damped_trend=True,
            seasonal="add",
            seasonal_periods=7,
            initialization_method="estimated",
        ).fit(optimized=True)
        ets_fc = np.maximum(ets_fit.forecast(horizon), 0.0)
        resid_std = float(np.std(ets_fit.resid, ddof=1))
    except Exception:
        ets_fc = naive_fc.copy()
        resid_std = float(np.std(vals - np.mean(vals), ddof=1))

    # Expanding 95% uncertainty band around forecast (sqrt(h) scaling capped smoothly)
    steps = np.arange(1, horizon + 1)
    band = 1.96 * resid_std * np.sqrt(1.0 + 0.08 * (steps - 1))
    ci_low = np.maximum(ets_fc - band, 0.0)
    ci_high = ets_fc + band
    return naive_fc, ets_fc, ci_low, ci_high, "Holt-Winters ETS (damped, seasonal=7)"


def _backtest(y: pd.Series, test_days: int = 14) -> dict:
    """Chronological holdout backtest on final `test_days` of observed history."""
    train = y.iloc[:-test_days]
    test = y.iloc[-test_days:]
    naive_pred, ets_pred, _, _, model_name = _forecast_series(train, horizon=test_days)
    # Also compute naive-based CI width using training residuals of seasonal naive
    m_naive = _metrics(test.values, naive_pred)
    m_ets = _metrics(test.values, ets_pred)
    winner = model_name if m_ets["rmse"] <= m_naive["rmse"] else "Seasonal Naive (7-day)"
    return {
        "train_days": int(len(train)),
        "test_days": int(test_days),
        "test_start": str(test.index[0].date()),
        "test_end": str(test.index[-1].date()),
        "seasonal_naive": m_naive,
        "ets": m_ets,
        "winner": winner,
        "dates": [str(d.date()) for d in test.index],
        "actual": [float(v) for v in test.values],
        "pred_naive": [round(float(v), 2) for v in naive_pred],
        "pred_ets": [round(float(v), 2) for v in ets_pred],
    }


def run_forecast() -> dict:
    ensure_dirs()
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        daily_total = con.execute("""
            SELECT c.order_date_ist, COALESCE(COUNT(o.order_id), 0) AS night_orders
            FROM post_launch_calendar c
            LEFT JOIN fact_delivered_orders o
              ON c.order_date_ist = CAST(o.order_date_ist AS DATE)
             AND o.is_post_launch = TRUE AND o.is_night = TRUE
            GROUP BY 1
            ORDER BY 1
        """).df()

        daily_city = con.execute("""
            SELECT c.order_date_ist, s.city, COALESCE(COUNT(o.order_id), 0) AS night_orders
            FROM post_launch_calendar c
            CROSS JOIN (SELECT DISTINCT city FROM dim_stores) s
            LEFT JOIN fact_delivered_orders o
              ON c.order_date_ist = CAST(o.order_date_ist AS DATE)
             AND s.city = o.city
             AND o.is_post_launch = TRUE AND o.is_night = TRUE
            GROUP BY 1, 2
            ORDER BY 2, 1
        """).df()
    finally:
        con.close()

    daily_total["order_date_ist"] = pd.to_datetime(daily_total["order_date_ist"])
    daily_city["order_date_ist"] = pd.to_datetime(daily_city["order_date_ist"])

    # Overall forecast (4 weeks = 28 days)
    y_all = daily_total.set_index("order_date_ist")["night_orders"]
    bt_all = _backtest(y_all, test_days=14)
    naive_28, ets_28, ci_lo_28, ci_hi_28, ets_label = _forecast_series(y_all, horizon=28)
    future_dates = pd.date_range(y_all.index[-1] + pd.Timedelta(days=1), periods=28, freq="D")

    use_ets_all = bt_all["winner"] == ets_label
    selected_28 = ets_28 if use_ets_all else naive_28
    # If naive wins, build symmetric residual band from 7-day seasonal differences
    if not use_ets_all:
        sdiff = (y_all - y_all.shift(7)).dropna().values
        r_std = float(np.std(sdiff, ddof=1)) if len(sdiff) > 1 else 10.0
        steps = np.arange(1, 29)
        band = 1.96 * r_std * np.sqrt(1.0 + 0.05 * (steps - 1))
        ci_lo_28 = np.maximum(selected_28 - band, 0.0)
        ci_hi_28 = selected_28 + band

    hist_rows = pd.DataFrame(
        {
            "date": y_all.index,
            "city": "All Cities",
            "actual": y_all.values.astype(float),
            "forecast": np.nan,
            "ci_low": np.nan,
            "ci_high": np.nan,
            "naive_forecast": np.nan,
            "ets_forecast": np.nan,
            "series_type": "history",
        }
    )
    fc_rows = pd.DataFrame(
        {
            "date": future_dates,
            "city": "All Cities",
            "actual": np.nan,
            "forecast": np.round(selected_28, 2),
            "ci_low": np.round(ci_lo_28, 2),
            "ci_high": np.round(ci_hi_28, 2),
            "naive_forecast": np.round(naive_28, 2),
            "ets_forecast": np.round(ets_28, 2),
            "series_type": "forecast",
        }
    )

    city_frames = [hist_rows, fc_rows]
    city_backtests: dict[str, dict] = {}
    for city in sorted(daily_city["city"].unique()):
        yc = daily_city[daily_city["city"] == city].set_index("order_date_ist")["night_orders"]
        btc = _backtest(yc, test_days=14)
        n_c, e_c, lo_c, hi_c, lbl_c = _forecast_series(yc, horizon=28)
        use_ets_c = btc["winner"] == lbl_c
        sel_c = e_c if use_ets_c else n_c
        if not use_ets_c:
            sdiff = (yc - yc.shift(7)).dropna().values
            r_std = float(np.std(sdiff, ddof=1)) if len(sdiff) > 1 else 5.0
            steps = np.arange(1, 29)
            band = 1.96 * r_std * np.sqrt(1.0 + 0.05 * (steps - 1))
            lo_c = np.maximum(sel_c - band, 0.0)
            hi_c = sel_c + band
        city_backtests[city] = {
            "seasonal_naive": btc["seasonal_naive"],
            "ets": btc["ets"],
            "winner": btc["winner"],
            "forecast_28d_total": round(float(sel_c.sum()), 0),
            "forecast_daily_avg": round(float(sel_c.mean()), 2),
        }
        city_frames.append(
            pd.DataFrame(
                {
                    "date": yc.index,
                    "city": city,
                    "actual": yc.values.astype(float),
                    "forecast": np.nan,
                    "ci_low": np.nan,
                    "ci_high": np.nan,
                    "naive_forecast": np.nan,
                    "ets_forecast": np.nan,
                    "series_type": "history",
                }
            )
        )
        city_frames.append(
            pd.DataFrame(
                {
                    "date": future_dates,
                    "city": city,
                    "actual": np.nan,
                    "forecast": np.round(sel_c, 2),
                    "ci_low": np.round(lo_c, 2),
                    "ci_high": np.round(hi_c, 2),
                    "naive_forecast": np.round(n_c, 2),
                    "ets_forecast": np.round(e_c, 2),
                    "series_type": "forecast",
                }
            )
        )

    all_fc_df = pd.concat(city_frames, ignore_index=True)
    out_dir = REPORTS_DIR / "forecast"
    all_fc_df.to_csv(out_dir / "daily_night_forecast.csv", index=False)

    summary = {
        "history_days": int(len(y_all)),
        "history_start": str(y_all.index[0].date()),
        "history_end": str(y_all.index[-1].date()),
        "forecast_start": str(future_dates[0].date()),
        "forecast_end": str(future_dates[-1].date()),
        "all_cities_backtest": {k: v for k, v in bt_all.items() if k not in ("dates", "actual", "pred_naive", "pred_ets")},
        "all_cities_backtest_series": {
            "dates": bt_all["dates"],
            "actual": bt_all["actual"],
            "pred_naive": bt_all["pred_naive"],
            "pred_ets": bt_all["pred_ets"],
        },
        "all_cities_forecast_28d_total": round(float(selected_28.sum()), 0),
        "all_cities_forecast_daily_avg": round(float(selected_28.mean()), 2),
        "city_backtests": city_backtests,
    }
    (out_dir / "forecast_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    md = [
        "# Zippto Night Owl — 4-Week Daily Night Demand Forecast (Bonus)",
        "",
        f"History: **{summary['history_start']}** to **{summary['history_end']}** ({summary['history_days']} days).  ",
        f"Forecast horizon: **{summary['forecast_start']}** to **{summary['forecast_end']}** (28 days / 4 weeks).",
        "",
        "## 1. Chronological Backtest Results (Final 14 Observed Days)",
        "",
        "| Scope | Seasonal Naive MAE | Seasonal Naive RMSE | Seasonal Naive MAPE | ETS MAE | ETS RMSE | ETS MAPE | Selected Model | 28-Day Total Fcst |",
        "|---|---:|---:|---:|---:|---:|---:|---|---:|",
        f"| **All Cities** | {bt_all['seasonal_naive']['mae']:.2f} | {bt_all['seasonal_naive']['rmse']:.2f} | {bt_all['seasonal_naive']['mape_pct']:.2f}% | "
        f"{bt_all['ets']['mae']:.2f} | {bt_all['ets']['rmse']:.2f} | {bt_all['ets']['mape_pct']:.2f}% | {bt_all['winner']} | {summary['all_cities_forecast_28d_total']:,.0f} |",
    ]
    for city, cb in city_backtests.items():
        md.append(
            f"| {city} | {cb['seasonal_naive']['mae']:.2f} | {cb['seasonal_naive']['rmse']:.2f} | {cb['seasonal_naive']['mape_pct']:.2f}% | "
            f"{cb['ets']['mae']:.2f} | {cb['ets']['rmse']:.2f} | {cb['ets']['mape_pct']:.2f}% | {cb['winner']} | {cb['forecast_28d_total']:,.0f} |"
        )
    md += [
        "",
        "## 2. Limitations & Uncertainty Notes",
        "",
        "- Only **56 post-launch days** (8 weekly cycles) are available; monthly seasonality, holidays, and weather shocks are not captured.",
        "- 95% prediction intervals widen across the 28-day horizon based on residual variance scaling.",
        "- Demand forecast assumes current store footprint, pricing, and promo cadence remain unchanged.",
    ]
    (out_dir / "forecast_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    s = run_forecast()
    print("All cities backtest:", s["all_cities_backtest"])
    print("All cities 28d total:", s["all_cities_forecast_28d_total"], "daily avg:", s["all_cities_forecast_daily_avg"])
    print("City backtests:", json.dumps(s["city_backtests"], indent=2))
