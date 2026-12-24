"""Phase 4: Build DuckDB warehouse and calculate unit economics."""

from __future__ import annotations

import json

import duckdb
import pandas as pd

from src.config import CLEANED_DIR, DB_PATH, RAW_DIR, REPORTS_DIR, SQL_DIR, ensure_dirs


def build_warehouse() -> dict:
    """Create/rebuild DuckDB warehouse from cleaned Parquet + raw dimensions and run economics reports."""
    ensure_dirs()
    cost_sheet = json.loads((RAW_DIR / "cost_sheet.json").read_text(encoding="utf-8"))

    # Remove existing DB file for clean reproducible rebuild
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))
    try:
        # Load dimension tables from raw (read-only)
        con.execute(f"CREATE TABLE dim_customers AS SELECT * FROM read_csv_auto('{ (RAW_DIR / 'customers.csv').as_posix() }')")
        con.execute(f"CREATE TABLE dim_stores AS SELECT * FROM read_csv_auto('{ (RAW_DIR / 'stores.csv').as_posix() }')")
        con.execute(f"CREATE TABLE dim_riders AS SELECT * FROM read_csv_auto('{ (RAW_DIR / 'riders.csv').as_posix() }')")
        con.execute(
            f"CREATE TABLE dim_experiment AS SELECT * FROM read_csv_auto('{ (RAW_DIR / 'experiment_assignment.csv').as_posix() }')"
        )
        con.execute(
            f"CREATE TABLE dim_rider_cost_by_hour AS SELECT * FROM read_csv_auto('{ (RAW_DIR / 'cost_rider_by_hour.csv').as_posix() }')"
        )

        # Load cleaned fact tables from Parquet
        for tbl, fname in [
            ("fact_orders_all_clean", "orders_all_clean.parquet"),
            ("fact_delivered_orders", "delivered_orders.parquet"),
            ("fact_cancelled_orders", "cancelled_orders.parquet"),
            ("fact_refunds", "refunds.parquet"),
        ]:
            con.execute(f"CREATE TABLE {tbl} AS SELECT * FROM read_parquet('{ (CLEANED_DIR / fname).as_posix() }')")

        # Execute schema & views script
        schema_sql = (SQL_DIR / "01_schema_and_views.sql").read_text(encoding="utf-8")
        con.execute(schema_sql)

        # Populate cost_params from cost_sheet.json + actual post-launch date range
        date_bounds = con.execute(
            "SELECT MIN(CAST(order_date_ist AS DATE)), MAX(CAST(order_date_ist AS DATE)) "
            "FROM fact_delivered_orders WHERE is_post_launch = TRUE"
        ).fetchone()
        launch_date, end_date = date_bounds[0], date_bounds[1]
        con.execute(
            "INSERT INTO cost_params VALUES (?, ?, ?, ?, ?)",
            [
                float(cost_sheet["gross_margin_on_goods"]),
                float(cost_sheet["packaging_cost_per_order"]),
                float(cost_sheet["night_store_cost_per_store_per_night_inr"]),
                launch_date,
                end_date,
            ],
        )

        # Sanity check: ensure zero night orders occurred at non-night-enabled stores
        bad_night_orders = con.execute(
            "SELECT COUNT(*) FROM fact_delivered_orders o "
            "JOIN dim_stores s ON o.store_id = s.store_id "
            "WHERE o.is_post_launch = TRUE AND o.is_night = TRUE AND s.night_enabled = FALSE"
        ).fetchone()[0]

        # Extract unit economics tables
        recon = con.execute("""
            SELECT
                COUNT(*) AS total_store_nights,
                SUM(CASE WHEN night_order_count > 0 THEN 1 ELSE 0 END) AS active_store_nights,
                SUM(CASE WHEN night_order_count = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
                SUM(night_order_count) AS total_night_orders_in_enabled_stores,
                SUM(store_night_fixed_cost) AS total_fixed_night_store_cost,
                SUM(CASE WHEN night_order_count > 0 THEN store_night_fixed_cost ELSE 0.0 END) AS allocated_active_store_cost,
                SUM(CASE WHEN night_order_count = 0 THEN store_night_fixed_cost ELSE 0.0 END) AS unallocated_zero_order_store_cost
            FROM night_store_night_facts
        """).df()

        by_daypart = con.execute("""
            WITH order_agg AS (
                SELECT
                    daypart,
                    is_night,
                    COUNT(*) AS orders,
                    SUM(gmv) AS gross_gmv,
                    SUM(refund_amount_abs) AS refund_gmv,
                    SUM(net_gmv) AS net_gmv,
                    SUM(discount) AS total_discount,
                    SUM(delivery_fee) AS total_delivery_fee,
                    SUM(net_revenue) AS net_revenue,
                    SUM(rider_cost) AS rider_cost,
                    SUM(packaging_cost) AS packaging_cost,
                    SUM(cm_before_store_cost) AS cm_before_store_cost,
                    SUM(cm_after_active_store_cost_refund_margin_adj) AS cm_after_active_refund_adj,
                    AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0 AS on_time_pct,
                    SUM(refund_amount_abs) / NULLIF(SUM(gmv), 0) * 100.0 AS refund_rate_pct
                FROM v_order_economics
                WHERE is_post_launch = TRUE
                GROUP BY 1, 2
            ),
            fixed_cost AS (
                SELECT
                    SUM(store_night_fixed_cost) AS total_night_fixed_cost,
                    SUM(CASE WHEN night_order_count = 0 THEN store_night_fixed_cost ELSE 0.0 END) AS zero_order_cost
                FROM night_store_night_facts
            )
            SELECT
                o.daypart,
                o.orders,
                ROUND(o.gross_gmv, 2) AS gross_gmv,
                ROUND(o.refund_gmv, 2) AS refund_gmv,
                ROUND(o.net_gmv, 2) AS net_gmv,
                ROUND(o.total_discount, 2) AS total_discount,
                ROUND(o.total_delivery_fee, 2) AS total_delivery_fee,
                ROUND(o.gross_gmv / o.orders, 2) AS aov_gmv,
                ROUND(o.net_revenue / o.orders, 2) AS net_rev_per_order,
                ROUND(o.rider_cost / o.orders, 2) AS rider_cost_per_order,
                ROUND(o.packaging_cost / o.orders, 2) AS packaging_cost_per_order,
                ROUND(CASE WHEN o.is_night THEN fc.total_night_fixed_cost ELSE 0.0 END, 2) AS total_night_store_cost,
                ROUND(CASE WHEN o.is_night THEN fc.total_night_fixed_cost / o.orders ELSE 0.0 END, 2) AS night_store_cost_per_order,
                ROUND(o.cm_before_store_cost / o.orders, 2) AS cm_before_store_per_order,
                ROUND((o.cm_before_store_cost - CASE WHEN o.is_night THEN fc.total_night_fixed_cost ELSE 0.0 END), 2) AS total_cm,
                ROUND((o.cm_before_store_cost - CASE WHEN o.is_night THEN fc.total_night_fixed_cost ELSE 0.0 END) / o.orders, 2) AS cm_per_order,
                ROUND((o.cm_after_active_refund_adj - CASE WHEN o.is_night THEN fc.zero_order_cost ELSE 0.0 END) / o.orders, 2) AS cm_per_order_refund_margin_adj,
                ROUND(o.on_time_pct, 2) AS on_time_pct,
                ROUND(o.refund_rate_pct, 2) AS refund_rate_pct
            FROM order_agg o
            CROSS JOIN fixed_cost fc
            ORDER BY o.is_night DESC
        """).df()

        by_city_night = con.execute("""
            WITH city_orders AS (
                SELECT
                    city,
                    COUNT(*) AS orders,
                    SUM(gmv) AS gross_gmv,
                    SUM(refund_amount_abs) AS refund_gmv,
                    SUM(net_gmv) AS net_gmv,
                    SUM(net_revenue) AS net_revenue,
                    SUM(rider_cost) AS rider_cost,
                    SUM(packaging_cost) AS packaging_cost,
                    SUM(cm_before_store_cost) AS cm_before_store_cost,
                    SUM(cm_after_active_store_cost_refund_margin_adj) AS cm_after_active_refund_adj,
                    AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0 AS on_time_pct
                FROM v_order_economics
                WHERE is_post_launch = TRUE AND is_night = TRUE
                GROUP BY 1
            ),
            city_store_cost AS (
                SELECT
                    city,
                    COUNT(*) AS store_nights,
                    SUM(CASE WHEN night_order_count = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
                    SUM(store_night_fixed_cost) AS total_night_store_cost,
                    SUM(CASE WHEN night_order_count = 0 THEN store_night_fixed_cost ELSE 0.0 END) AS zero_order_cost
                FROM night_store_night_facts
                GROUP BY 1
            )
            SELECT
                o.city,
                o.orders,
                sc.store_nights,
                sc.zero_order_store_nights,
                ROUND(o.gross_gmv, 2) AS gross_gmv,
                ROUND(o.refund_gmv, 2) AS refund_gmv,
                ROUND(o.net_gmv, 2) AS net_gmv,
                ROUND(o.gross_gmv / o.orders, 2) AS aov_gmv,
                ROUND(o.net_revenue / o.orders, 2) AS net_rev_per_order,
                ROUND(o.rider_cost / o.orders, 2) AS rider_cost_per_order,
                ROUND(o.packaging_cost / o.orders, 2) AS packaging_cost_per_order,
                ROUND(sc.total_night_store_cost / o.orders, 2) AS night_store_cost_per_order,
                ROUND(sc.total_night_store_cost, 2) AS total_night_store_cost,
                ROUND(o.cm_before_store_cost - sc.total_night_store_cost, 2) AS total_cm,
                ROUND((o.cm_before_store_cost - sc.total_night_store_cost) / o.orders, 2) AS cm_per_order,
                ROUND((o.cm_after_active_refund_adj - sc.zero_order_cost) / o.orders, 2) AS cm_per_order_refund_margin_adj,
                ROUND(o.on_time_pct, 2) AS on_time_pct,
                ROUND(o.refund_gmv / NULLIF(o.gross_gmv, 0) * 100.0, 2) AS refund_rate_pct
            FROM city_orders o
            JOIN city_store_cost sc ON o.city = sc.city
            ORDER BY cm_per_order ASC
        """).df()

        by_hour_band = con.execute("""
            WITH band_orders AS (
                SELECT
                    hour_band,
                    MIN(order_hour_ist) AS sort_hour,
                    COUNT(*) AS orders,
                    SUM(gmv) AS gross_gmv,
                    SUM(net_gmv) AS net_gmv,
                    SUM(net_revenue) AS net_revenue,
                    SUM(rider_cost) AS rider_cost,
                    SUM(packaging_cost) AS packaging_cost,
                    SUM(cm_before_store_cost) AS cm_before_store_cost,
                    SUM(allocated_night_store_cost_active_only) AS active_store_cost,
                    AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0 AS on_time_pct
                FROM v_order_economics
                WHERE is_post_launch = TRUE
                GROUP BY 1
            ),
            zc AS (
                SELECT SUM(CASE WHEN night_order_count = 0 THEN store_night_fixed_cost ELSE 0.0 END) AS zero_order_cost
                FROM night_store_night_facts
            )
            SELECT
                b.hour_band,
                b.orders,
                ROUND(b.gross_gmv, 2) AS gross_gmv,
                ROUND(b.net_gmv, 2) AS net_gmv,
                ROUND(b.gross_gmv / b.orders, 2) AS aov_gmv,
                ROUND(b.net_revenue / b.orders, 2) AS net_rev_per_order,
                ROUND(b.rider_cost / b.orders, 2) AS rider_cost_per_order,
                ROUND(b.packaging_cost / b.orders, 2) AS packaging_cost_per_order,
                ROUND((b.active_store_cost + CASE WHEN b.hour_band = 'Night (00-04)' THEN zc.zero_order_cost ELSE 0.0 END) / b.orders, 2) AS store_cost_per_order,
                ROUND((b.cm_before_store_cost - b.active_store_cost - CASE WHEN b.hour_band = 'Night (00-04)' THEN zc.zero_order_cost ELSE 0.0 END) / b.orders, 2) AS cm_per_order,
                ROUND(b.on_time_pct, 2) AS on_time_pct
            FROM band_orders b
            CROSS JOIN zc
            ORDER BY b.sort_hour
        """).df()

        by_week_night = con.execute("""
            WITH w_orders AS (
                SELECT
                    week_num,
                    COUNT(*) AS orders,
                    SUM(gmv) AS gross_gmv,
                    SUM(net_gmv) AS net_gmv,
                    SUM(net_revenue) AS net_revenue,
                    SUM(rider_cost) AS rider_cost,
                    SUM(packaging_cost) AS packaging_cost,
                    SUM(cm_before_store_cost) AS cm_before_store_cost,
                    AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100.0 AS on_time_pct
                FROM v_order_economics
                WHERE is_post_launch = TRUE AND is_night = TRUE
                GROUP BY 1
            ),
            w_cost AS (
                SELECT
                    week_num,
                    COUNT(*) AS store_nights,
                    SUM(CASE WHEN night_order_count = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
                    SUM(store_night_fixed_cost) AS total_night_store_cost
                FROM night_store_night_facts
                GROUP BY 1
            )
            SELECT
                o.week_num,
                o.orders,
                c.store_nights,
                c.zero_order_store_nights,
                ROUND(o.gross_gmv, 2) AS gross_gmv,
                ROUND(o.net_gmv, 2) AS net_gmv,
                ROUND(o.net_revenue / o.orders, 2) AS net_rev_per_order,
                ROUND(c.total_night_store_cost / o.orders, 2) AS night_store_cost_per_order,
                ROUND((o.cm_before_store_cost - c.total_night_store_cost), 2) AS total_cm,
                ROUND((o.cm_before_store_cost - c.total_night_store_cost) / o.orders, 2) AS cm_per_order,
                ROUND(o.on_time_pct, 2) AS on_time_pct
            FROM w_orders o
            JOIN w_cost c ON o.week_num = c.week_num
            ORDER BY o.week_num
        """).df()

        # Verify total cost reconciliation in Python
        r_row = recon.iloc[0].to_dict()
        reconcile_diff = abs(
            float(r_row["allocated_active_store_cost"])
            + float(r_row["unallocated_zero_order_store_cost"])
            - float(r_row["total_fixed_night_store_cost"])
        )
        assert reconcile_diff < 1e-6, f"Store-night cost mismatch: {reconcile_diff}"
        assert bad_night_orders == 0, f"Found {bad_night_orders} night orders at non-night-enabled stores"

    finally:
        con.close()

    # Save CSVs & JSON & Markdown
    out_dir = REPORTS_DIR / "economics"
    recon.to_csv(out_dir / "store_night_reconciliation.csv", index=False)
    by_daypart.to_csv(out_dir / "unit_economics_by_daypart.csv", index=False)
    by_city_night.to_csv(out_dir / "unit_economics_night_by_city.csv", index=False)
    by_hour_band.to_csv(out_dir / "unit_economics_by_hour_band.csv", index=False)
    by_week_night.to_csv(out_dir / "unit_economics_night_by_week.csv", index=False)

    summary = {
        "launch_date": str(launch_date),
        "end_date": str(end_date),
        "db_path": str(DB_PATH),
        "night_orders_at_disabled_stores": int(bad_night_orders),
        "reconciliation": {k: float(v) if isinstance(v, (float,)) else int(v) for k, v in r_row.items()},
        "reconciliation_diff_inr": float(reconcile_diff),
        "daypart": by_daypart.to_dict(orient="records"),
        "night_by_city": by_city_night.to_dict(orient="records"),
    }
    (out_dir / "economics_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    md = [
        "# Zippto Night Owl — Database & Unit Economics Report (M2)",
        "",
        f"DuckDB Warehouse: `data/warehouse/zippto_night_owl.duckdb`  ",
        f"Post-launch window: **{launch_date}** to **{end_date}** (56 nights, 16 night-enabled stores = 896 store-nights).",
        "",
        "## 1. Cost Sheet Formula & Refund Treatment",
        "",
        "- **Net revenue (primary, per `cost_sheet.json`)**: `0.22 × (GMV − discount) + delivery_fee`",
        "- **Packaging cost**: `₹7.00` per delivered order",
        "- **Rider cost**: `₹58.00` (00–03 IST), `₹42.00` (04–05, 22–23 IST), `₹34.00` (06–21 IST)",
        "- **Night store fixed cost**: `₹2,300.00` per night-enabled store per night, regardless of order volume (zero-order store-nights included!)",
        "- **Refund treatment**: Primary contribution margin strictly matches the `cost_sheet.json` specification (`net revenue = 22% of (GMV − discount) + delivery fee`). We also report a **refund-margin-adjusted sensitivity** (`0.22 × (GMV − discount − refund_amount_abs) + delivery_fee`) below so finance stakeholders can see the incremental impact of refunds. Gross GMV minus refunds = Net GMV (reported explicitly in Q2 and Q9).",
        "",
        "## 2. Store-Night Fixed Cost Reconciliation",
        "",
        f"- Total store-nights (`16 stores × 56 nights`): **{int(r_row['total_store_nights']):,}**",
        f"- Active store-nights (>0 orders): **{int(r_row['active_store_nights']):,}** → allocated ₹{float(r_row['allocated_active_store_cost']):,.2f}",
        f"- Zero-order store-nights (=0 orders): **{int(r_row['zero_order_store_nights']):,}** → unallocated ₹{float(r_row['unallocated_zero_order_store_cost']):,.2f}",
        f"- Total fixed night store cost: **₹{float(r_row['total_fixed_night_store_cost']):,.2f}** (reconciliation diff: ₹{reconcile_diff:.6f})",
        f"- Night orders at non-night-enabled stores: **{bad_night_orders}**",
        "",
        "## 3. Unit Economics by Daypart (Post-Launch)",
        "",
        "| Daypart | Orders | AOV (GMV) | Net Rev/Ord | Rider/Ord | Pack/Ord | Store/Ord | CM/Ord | CM/Ord (Ref-Adj) | On-Time % | Refund % |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, row in by_daypart.iterrows():
        md.append(
            f"| {row['daypart']} | {int(row['orders']):,} | ₹{row['aov_gmv']:.2f} | ₹{row['net_rev_per_order']:.2f} | "
            f"₹{row['rider_cost_per_order']:.2f} | ₹{row['packaging_cost_per_order']:.2f} | ₹{row['night_store_cost_per_order']:.2f} | "
            f"₹{row['cm_per_order']:.2f} | ₹{row['cm_per_order_refund_margin_adj']:.2f} | {row['on_time_pct']:.2f}% | {row['refund_rate_pct']:.2f}% |"
        )

    md += [
        "",
        "## 4. Night Unit Economics by City (Post-Launch)",
        "",
        "| City | Orders | Store-Nights | Zero-Ord Nights | AOV (GMV) | Net Rev/Ord | Store Cost/Ord | Total CM | CM/Ord | CM/Ord (Ref-Adj) | On-Time % |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, row in by_city_night.iterrows():
        md.append(
            f"| {row['city']} | {int(row['orders']):,} | {int(row['store_nights'])} | {int(row['zero_order_store_nights'])} | "
            f"₹{row['aov_gmv']:.2f} | ₹{row['net_rev_per_order']:.2f} | ₹{row['night_store_cost_per_order']:.2f} | "
            f"₹{row['total_cm']:,.2f} | ₹{row['cm_per_order']:.2f} | ₹{row['cm_per_order_refund_margin_adj']:.2f} | {row['on_time_pct']:.2f}% |"
        )

    md += [
        "",
        "## 5. Unit Economics by Hour Band (Post-Launch)",
        "",
        "| Hour Band | Orders | AOV (GMV) | Net Rev/Ord | Rider/Ord | Pack/Ord | Store/Ord | CM/Ord | On-Time % |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, row in by_hour_band.iterrows():
        md.append(
            f"| {row['hour_band']} | {int(row['orders']):,} | ₹{row['aov_gmv']:.2f} | ₹{row['net_rev_per_order']:.2f} | "
            f"₹{row['rider_cost_per_order']:.2f} | ₹{row['packaging_cost_per_order']:.2f} | ₹{row['store_cost_per_order']:.2f} | "
            f"₹{row['cm_per_order']:.2f} | {row['on_time_pct']:.2f}% |"
        )

    md += [
        "",
        "## 6. Night Unit Economics by Week (Post-Launch)",
        "",
        "| Week | Night Orders | Store-Nights | Zero-Ord Nights | Net Rev/Ord | Store Cost/Ord | Total CM | CM/Ord | On-Time % |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, row in by_week_night.iterrows():
        md.append(
            f"| W{int(row['week_num'])} | {int(row['orders']):,} | {int(row['store_nights'])} | {int(row['zero_order_store_nights'])} | "
            f"₹{row['net_rev_per_order']:.2f} | ₹{row['night_store_cost_per_order']:.2f} | ₹{row['total_cm']:,.2f} | "
            f"₹{row['cm_per_order']:.2f} | {row['on_time_pct']:.2f}% |"
        )

    (out_dir / "unit_economics_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    s = build_warehouse()
    print(json.dumps(s, indent=2))
