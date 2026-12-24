"""Shared cached DuckDB query helpers for the Streamlit dashboard."""

from __future__ import annotations

import json

import duckdb
import pandas as pd

from src.config import DB_PATH, REPORTS_DIR


def _build_where(
    cities: list[str],
    hour_bands: list[str],
    week_range: tuple[int, int],
    exp_groups: list[str],
    alias: str = "",
) -> tuple[str, list]:
    prefix = f"{alias}." if alias else ""
    clauses = [f"{prefix}is_post_launch = TRUE", f"{prefix}week_num BETWEEN ? AND ?"]
    params: list = [int(week_range[0]), int(week_range[1])]
    if cities:
        placeholders = ", ".join(["?"] * len(cities))
        clauses.append(f"{prefix}city IN ({placeholders})")
        params.extend(cities)
    if hour_bands:
        placeholders = ", ".join(["?"] * len(hour_bands))
        clauses.append(f"{prefix}hour_band IN ({placeholders})")
        params.extend(hour_bands)
    if exp_groups:
        placeholders = ", ".join(["?"] * len(exp_groups))
        clauses.append(f"{prefix}experiment_group IN ({placeholders})")
        params.extend(exp_groups)
    return " AND ".join(clauses), params


def _store_cost_where(cities: list[str], week_range: tuple[int, int]) -> tuple[str, list]:
    clauses = ["week_num BETWEEN ? AND ?"]
    params: list = [int(week_range[0]), int(week_range[1])]
    if cities:
        placeholders = ", ".join(["?"] * len(cities))
        clauses.append(f"city IN ({placeholders})")
        params.extend(cities)
    return " AND ".join(clauses), params


def is_database_available() -> bool:
    """Return True only if the DuckDB warehouse file exists on disk."""
    return DB_PATH.is_file()


def get_filter_options() -> dict | None:
    if not is_database_available():
        return None
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        cities = con.execute("SELECT DISTINCT city FROM dim_stores ORDER BY city").df()["city"].tolist()
        hour_bands = con.execute(
            "SELECT hour_band, MIN(order_hour_ist) AS h FROM v_order_economics GROUP BY 1 ORDER BY 2"
        ).df()["hour_band"].tolist()
        exp_groups = con.execute(
            "SELECT DISTINCT experiment_group FROM dim_experiment ORDER BY experiment_group"
        ).df()["experiment_group"].tolist()
        wk_min, wk_max = con.execute(
            "SELECT MIN(week_num), MAX(week_num) FROM v_order_economics WHERE is_post_launch = TRUE"
        ).fetchone()
    finally:
        con.close()
    return {
        "cities": cities,
        "hour_bands": hour_bands,
        "exp_groups": exp_groups,
        "week_min": int(wk_min),
        "week_max": int(wk_max),
    }


def query_filtered_kpis(
    cities: list[str],
    hour_bands: list[str],
    week_range: tuple[int, int],
    exp_groups: list[str],
) -> dict:
    where_sql, params = _build_where(cities, hour_bands, week_range, exp_groups)
    sc_where, sc_params = _store_cost_where(cities, week_range)
    include_night = (not hour_bands) or ("Night (00-04)" in hour_bands)
    full_exp_selected = (not exp_groups) or (len(exp_groups) >= 2)

    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        df = con.execute(
            f"""
            SELECT
                COUNT(*) AS orders,
                SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
                SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
                COALESCE(SUM(gmv), 0) AS gross_gmv,
                COALESCE(SUM(refund_amount_abs), 0) AS refund_gmv,
                COALESCE(SUM(net_gmv), 0) AS net_gmv,
                COALESCE(SUM(net_revenue), 0) AS net_revenue,
                COALESCE(SUM(net_revenue_refund_margin_adj), 0) AS net_revenue_ref_adj,
                COALESCE(SUM(rider_cost), 0) AS rider_cost,
                COALESCE(SUM(packaging_cost), 0) AS packaging_cost,
                COALESCE(SUM(cm_before_store_cost), 0) AS cm_before_store,
                COALESCE(SUM(CASE WHEN is_night THEN cm_before_store_cost ELSE 0 END), 0) AS night_cm_before_store,
                COALESCE(SUM(CASE WHEN is_night THEN allocated_night_store_cost_active_only ELSE 0 END), 0) AS active_alloc_night_store_cost,
                COALESCE(AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0, 0) AS on_time_pct,
                COALESCE(AVG(gmv), 0) AS aov_gmv
            FROM v_order_economics
            WHERE {where_sql}
            """,
            params,
        ).df()

        # Exact store-night fixed cost when full experiment group & night hour band included
        if include_night and full_exp_selected:
            store_cost_total = float(
                con.execute(
                    f"SELECT COALESCE(SUM(store_night_fixed_cost), 0) FROM night_store_night_facts WHERE {sc_where}",
                    sc_params,
                ).fetchone()[0]
            )
            store_cost_note = "Full store-night fixed cost (including zero-order nights)"
        elif include_night:
            # Proportional per-order store cost slice when filtering single experiment arm
            store_cost_total = float(df.iloc[0]["active_alloc_night_store_cost"])
            store_cost_note = "Order-level allocated store cost (single experiment arm selected)"
        else:
            store_cost_total = 0.0
            store_cost_note = "Night store fixed cost excluded (Night 00-04 filtered out)"

        by_city = con.execute(
            f"""
            SELECT
                city,
                COUNT(*) AS orders,
                SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
                SUM(gmv) AS gross_gmv,
                SUM(net_gmv) AS net_gmv,
                SUM(net_revenue) AS net_revenue,
                SUM(rider_cost) AS rider_cost,
                SUM(packaging_cost) AS packaging_cost,
                SUM(cm_before_store_cost) AS cm_before_store,
                SUM(CASE WHEN is_night THEN cm_before_store_cost ELSE 0 END) AS night_cm_before_store,
                SUM(CASE WHEN is_night THEN allocated_night_store_cost_active_only ELSE 0 END) AS active_store_cost,
                AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0 AS on_time_pct,
                SUM(refund_amount_abs) / NULLIF(SUM(gmv), 0) * 100.0 AS refund_rate_pct
            FROM v_order_economics
            WHERE {where_sql}
            GROUP BY city
            ORDER BY net_gmv DESC
            """,
            params,
        ).df()

        by_city_sc = con.execute(
            f"""
            SELECT city,
                   COUNT(*) AS store_nights,
                   SUM(CASE WHEN night_order_count = 0 THEN 1 ELSE 0 END) AS zero_order_nights,
                   SUM(store_night_fixed_cost) AS fixed_cost
            FROM night_store_night_facts
            WHERE {sc_where}
            GROUP BY city
            """,
            sc_params,
        ).df()

        by_week = con.execute(
            f"""
            SELECT
                week_num,
                daypart,
                COUNT(*) AS orders,
                SUM(net_gmv) AS net_gmv,
                SUM(cm_before_store_cost) AS cm_before_store,
                AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0 AS on_time_pct
            FROM v_order_economics
            WHERE {where_sql}
            GROUP BY week_num, daypart
            ORDER BY week_num, daypart
            """,
            params,
        ).df()

        by_week_sc = con.execute(
            f"""
            SELECT week_num, SUM(store_night_fixed_cost) AS fixed_cost
            FROM night_store_night_facts
            WHERE {sc_where}
            GROUP BY week_num
            """,
            sc_params,
        ).df()

        by_hour_band = con.execute(
            f"""
            SELECT
                hour_band,
                MIN(order_hour_ist) AS sort_hour,
                COUNT(*) AS orders,
                AVG(gmv) AS aov_gmv,
                AVG(net_revenue) AS net_rev_per_order,
                AVG(rider_cost) AS rider_cost_per_order,
                AVG(packaging_cost) AS pack_cost_per_order,
                SUM(cm_before_store_cost) AS cm_before_store,
                SUM(allocated_night_store_cost_active_only) AS alloc_store_cost,
                AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0 AS on_time_pct
            FROM v_order_economics
            WHERE {where_sql}
            GROUP BY hour_band
            ORDER BY sort_hour
            """,
            params,
        ).df()

        store_drill = con.execute(
            f"""
            SELECT
                store_id, city,
                COUNT(*) AS store_nights,
                SUM(night_order_count) AS night_orders,
                ROUND(AVG(night_order_count), 2) AS avg_orders_per_night,
                SUM(CASE WHEN is_zero_order_store_night THEN 1 ELSE 0 END) AS zero_order_nights,
                SUM(store_night_fixed_cost) AS fixed_cost,
                SUM(gross_gmv) AS gross_gmv,
                SUM(net_gmv) AS net_gmv
            FROM night_store_night_facts
            WHERE {sc_where}
            GROUP BY store_id, city
            ORDER BY avg_orders_per_night DESC
            """,
            sc_params,
        ).df()

        city_week_night = con.execute(
            f"""
            SELECT
                o.city, o.week_num,
                COUNT(*) AS night_orders,
                SUM(o.cm_before_store_cost) AS cm_before_store
            FROM v_order_economics o
            WHERE {where_sql.replace('is_post_launch', 'o.is_post_launch').replace('week_num', 'o.week_num').replace('city', 'o.city').replace('hour_band', 'o.hour_band').replace('experiment_group', 'o.experiment_group')}
              AND o.is_night = TRUE
            GROUP BY o.city, o.week_num
            """,
            params,
        ).df()

        city_week_sc = con.execute(
            f"""
            SELECT city, week_num, SUM(store_night_fixed_cost) AS fixed_cost
            FROM night_store_night_facts
            WHERE {sc_where}
            GROUP BY city, week_num
            """,
            sc_params,
        ).df()
    finally:
        con.close()

    row = df.iloc[0].to_dict()
    total_orders = int(row["orders"])
    if total_orders == 0:
        return {"orders": 0}

    row["store_cost_total"] = store_cost_total
    row["store_cost_note"] = store_cost_note
    row["total_cm"] = float(row["cm_before_store"]) - store_cost_total
    row["cm_per_order"] = row["total_cm"] / total_orders
    row["night_share_pct"] = 100.0 * int(row["night_orders"]) / total_orders
    row["refund_rate_pct"] = 100.0 * float(row["refund_gmv"]) / float(row["gross_gmv"]) if row["gross_gmv"] else 0.0

    # Merge city fixed cost when night included & full experiment selected
    if not by_city.empty:
        by_city = by_city.merge(by_city_sc, on="city", how="left").fillna({"fixed_cost": 0.0, "store_nights": 0, "zero_order_nights": 0})
        if include_night and full_exp_selected:
            by_city["night_store_cost"] = by_city["fixed_cost"]
        elif include_night:
            by_city["night_store_cost"] = by_city["active_store_cost"]
        else:
            by_city["night_store_cost"] = 0.0
        by_city["total_cm"] = by_city["cm_before_store"] - by_city["night_store_cost"]
        by_city["cm_per_order"] = by_city["total_cm"] / by_city["orders"]
        by_city["night_cm_per_order"] = by_city.apply(
            lambda r: (r["night_cm_before_store"] - r["night_store_cost"]) / r["night_orders"] if r["night_orders"] > 0 else None,
            axis=1,
        )

    if not by_week.empty:
        by_week = by_week.merge(by_week_sc, on="week_num", how="left").fillna({"fixed_cost": 0.0})
        by_week["total_cm"] = by_week.apply(
            lambda r: r["cm_before_store"] - (r["fixed_cost"] if (r["daypart"].startswith("Night") and include_night and full_exp_selected) else 0.0),
            axis=1,
        )
        by_week["cm_per_order"] = by_week["total_cm"] / by_week["orders"]

    if not by_hour_band.empty:
        by_hour_band["cm_after_alloc"] = by_hour_band["cm_before_store"] - by_hour_band["alloc_store_cost"]
        by_hour_band["cm_per_order"] = by_hour_band["cm_after_alloc"] / by_hour_band["orders"]

    if not city_week_night.empty:
        cw = city_week_night.merge(city_week_sc, on=["city", "week_num"], how="left").fillna({"fixed_cost": 0.0})
        cw["cm_per_night_order"] = (cw["cm_before_store"] - (cw["fixed_cost"] if full_exp_selected else 0.0)) / cw["night_orders"]
    else:
        cw = pd.DataFrame()

    return {
        "kpis": row,
        "orders": total_orders,
        "by_city": by_city,
        "by_week": by_week,
        "by_hour_band": by_hour_band,
        "store_drill": store_drill,
        "city_week_night": cw,
    }


def load_json_report(rel_path: str) -> dict | list | None:
    path = REPORTS_DIR / rel_path
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def load_csv_report(rel_path: str) -> pd.DataFrame | None:
    path = REPORTS_DIR / rel_path
    if not path.is_file():
        return None
    try:
        return pd.read_csv(path)
    except (OSError, pd.errors.EmptyDataError, pd.errors.ParserError):
        return None


def build_report_backed_overview() -> dict | None:
    """Build exact post-launch Executive Overview KPIs strictly from verified CSV/JSON reports.

    Returns None when the required economics report CSV is missing so callers can render an
    honest empty/missing-artifact state without fabricating numbers.
    """
    daypart = load_csv_report("economics/unit_economics_by_daypart.csv")
    if daypart is None or daypart.empty:
        return None

    total_orders = int(daypart["orders"].sum())
    if total_orders <= 0:
        return None

    night_df = daypart[daypart["daypart"].str.startswith("Night")]
    night_orders = int(night_df["orders"].sum()) if not night_df.empty else 0
    gross_gmv = float(daypart["gross_gmv"].sum())
    refund_gmv = float(daypart["refund_gmv"].sum())
    net_gmv = float(daypart["net_gmv"].sum())
    total_cm = float(daypart["total_cm"].sum())
    store_cost_total = float(daypart["total_night_store_cost"].sum())
    weighted_on_time = float((daypart["on_time_pct"] * daypart["orders"]).sum() / total_orders)

    return {
        "orders": total_orders,
        "kpis": {
            "orders": total_orders,
            "night_orders": night_orders,
            "night_share_pct": 100.0 * night_orders / total_orders,
            "gross_gmv": gross_gmv,
            "refund_gmv": refund_gmv,
            "net_gmv": net_gmv,
            "refund_rate_pct": 100.0 * refund_gmv / gross_gmv if gross_gmv else 0.0,
            "total_cm": total_cm,
            "cm_per_order": total_cm / total_orders,
            "on_time_pct": weighted_on_time,
            "aov_gmv": gross_gmv / total_orders,
            "store_cost_total": store_cost_total,
            "store_cost_note": "Verified post-launch report totals (all cities, W9–W16, including zero-order nights)",
        },
        "daypart": daypart,
        "night_by_city": load_csv_report("economics/unit_economics_night_by_city.csv"),
        "night_by_week": load_csv_report("economics/unit_economics_night_by_week.csv"),
        "by_hour_band": load_csv_report("economics/unit_economics_by_hour_band.csv"),
        "recon": load_csv_report("economics/store_night_reconciliation.csv"),
    }
