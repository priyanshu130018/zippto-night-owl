"""Phase 2: Comprehensive raw dataset exploration without modifying raw data."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import (
    CITY_CANONICAL_MAP,
    EXPECTED_RAW_FILES,
    RAW_DIR,
    REPORTS_DIR,
    ensure_dirs,
)


def _df_profile(df: pd.DataFrame) -> dict:
    return {
        "rows": int(len(df)),
        "columns": int(df.shape[1]),
        "schema": {c: str(t) for c, t in df.dtypes.items()},
        "missing_values": {c: int(df[c].isna().sum()) for c in df.columns},
        "exact_duplicate_rows": int(df.duplicated().sum()),
    }


def run_exploration() -> dict:
    ensure_dirs()
    report: dict = {"files": {}, "findings": {}}

    # Verify all 9 raw files
    for fname in EXPECTED_RAW_FILES:
        fpath = RAW_DIR / fname
        if not fpath.exists():
            raise FileNotFoundError(f"Missing expected raw file: {fpath}")
        report["files"][fname] = {"size_bytes": int(fpath.stat().st_size)}

    # Load tabular datasets as raw strings/defaults to inspect untouched formats
    orders = pd.read_csv(RAW_DIR / "orders.csv", dtype={"order_id": str})
    customers = pd.read_csv(RAW_DIR / "customers.csv")
    stores = pd.read_csv(RAW_DIR / "stores.csv")
    riders = pd.read_csv(RAW_DIR / "riders.csv")
    exp = pd.read_csv(RAW_DIR / "experiment_assignment.csv")
    cost_rider = pd.read_csv(RAW_DIR / "cost_rider_by_hour.csv")
    cost_sheet = json.loads((RAW_DIR / "cost_sheet.json").read_text(encoding="utf-8"))

    report["profiles"] = {
        "orders.csv": _df_profile(orders),
        "customers.csv": _df_profile(customers),
        "stores.csv": _df_profile(stores),
        "riders.csv": _df_profile(riders),
        "experiment_assignment.csv": _df_profile(exp),
        "cost_rider_by_hour.csv": _df_profile(cost_rider),
        "cost_sheet.json": cost_sheet,
    }

    # Detailed checks on orders.csv
    f: dict = {}
    f["raw_order_rows"] = int(len(orders))
    f["exact_duplicate_order_rows"] = int(orders.duplicated().sum())
    f["duplicate_order_id_count"] = int(orders["order_id"].duplicated().sum())
    f["unique_order_ids_raw"] = int(orders["order_id"].nunique())

    # Status breakdown
    f["status_counts"] = {str(k): int(v) for k, v in orders["status"].value_counts(dropna=False).items()}

    # City spellings
    city_counts = {str(k): int(v) for k, v in orders["city"].value_counts(dropna=False).items()}
    canonical_cities = set(stores["city"].unique())
    non_canonical_rows = int(orders[~orders["city"].isin(canonical_cities)].shape[0])
    f["city_raw_counts"] = city_counts
    f["non_canonical_city_rows"] = non_canonical_rows
    unmapped_cities = sorted(
        {
            str(c)
            for c in orders["city"].dropna().unique()
            if str(c).strip().lower() not in CITY_CANONICAL_MAP
        }
    )
    f["unmapped_city_values"] = unmapped_cities

    # Source systems & timestamp formats
    if "source_system" in orders.columns:
        f["source_system_counts"] = {
            str(k): int(v) for k, v in orders["source_system"].value_counts(dropna=False).items()
        }
    else:
        f["source_system_counts"] = {}

    # Sample timestamp formats by source_system
    ts_col = "created_at"
    f["timestamp_column"] = ts_col
    ts_samples = {}
    if "source_system" in orders.columns:
        for sys_name, grp in orders.groupby("source_system", dropna=False):
            ts_samples[str(sys_name)] = grp[ts_col].dropna().astype(str).head(3).tolist()
    f["timestamp_samples_by_source"] = ts_samples
    f["timestamp_has_Z_or_offset"] = int(orders[ts_col].astype(str).str.contains(r"Z|[+-]\d{2}:?\d{2}$", regex=True).sum())
    f["utc_source_rows"] = int((orders["source_system"] == "legacy_pos").sum())

    # Check normalization & semantic duplicate impact preview (read-only)
    norm_city = orders["city"].astype(str).str.strip().str.lower().map(CITY_CANONICAL_MAP)
    is_utc = orders["source_system"] == "legacy_pos"
    # Parse UTC rows as UTC and convert to IST; parse non-UTC rows as naive IST
    dt_ist = pd.Series(pd.NaT, index=orders.index, dtype="datetime64[ns, Asia/Kolkata]")
    dt_utc_parsed = pd.to_datetime(orders.loc[is_utc, "created_at"], utc=True, errors="coerce")
    dt_ist.loc[is_utc] = dt_utc_parsed.dt.tz_convert("Asia/Kolkata")
    dt_naive_parsed = pd.to_datetime(orders.loc[~is_utc, "created_at"], errors="coerce")
    dt_ist.loc[~is_utc] = dt_naive_parsed.dt.tz_localize("Asia/Kolkata")

    dt_naive_raw = pd.to_datetime(orders["created_at"].astype(str).str.replace("Z", "", regex=False).str.replace("T", " ", regex=False), errors="coerce")
    raw_night = dt_naive_raw.dt.hour.isin([0, 1, 2, 3])
    ist_night = dt_ist.dt.hour.isin([0, 1, 2, 3])
    launch_naive = pd.Timestamp("2026-09-28 00:00:00")
    launch_ist = pd.Timestamp("2026-09-28 00:00:00", tz="Asia/Kolkata")
    f["rows_missing_parsed_ts"] = int(dt_ist.isna().sum())
    f["rows_night_class_changed_by_tz"] = int((raw_night != ist_night).sum())
    f["rows_launch_class_changed_by_tz"] = int(((dt_naive_raw >= launch_naive) != (dt_ist >= launch_ist)).sum())

    norm_df = orders.copy()
    norm_df["city"] = norm_city.fillna(orders["city"].astype(str).str.strip())
    norm_df["created_at_ist"] = dt_ist
    f["exact_duplicates_after_norm_on_all_cols"] = int(
        norm_df.drop(columns=["created_at", "source_system"]).duplicated().sum()
    )
    f["duplicate_order_id_after_norm"] = int(norm_df["order_id"].duplicated().sum())
    f["raw_test_rows"] = int(orders["is_test"].astype(bool).sum())
    f["unique_test_order_ids"] = int(orders.loc[orders["is_test"].astype(bool), "order_id"].nunique())
    f["date_min_ist"] = str(dt_ist.min())
    f["date_max_ist"] = str(dt_ist.max())

    # Check numeric/boolean columns for potential test order markers
    f["orders_columns"] = list(orders.columns)
    for col in orders.columns:
        if "test" in col.lower() or "flag" in col.lower() or "promo" in col.lower() or "channel" in col.lower():
            f[f"value_counts_{col}"] = {str(k): int(v) for k, v in orders[col].value_counts(dropna=False).head(20).items()}

    # Refund rows inspection
    refund_rows = orders[orders["status"] == "REFUNDED"]
    f["refund_rows_raw"] = int(len(refund_rows))
    f["refund_id_ends_with_R"] = int(refund_rows["order_id"].astype(str).str.endswith("-R").sum())
    f["refund_sample_ids"] = refund_rows["order_id"].astype(str).head(5).tolist()
    base_refund_ids = set(refund_rows["order_id"].astype(str).str.replace(r"-R$", "", regex=True))
    all_order_ids = set(orders["order_id"].astype(str))
    f["refund_direct_match_count"] = int(len(set(refund_rows["order_id"].astype(str)) & (all_order_ids - set(refund_rows["order_id"].astype(str)))))
    f["refund_stripped_R_match_count"] = int(len(base_refund_ids & all_order_ids))

    # Numeric ranges
    numeric_summary = {}
    for col in orders.select_dtypes(include="number").columns:
        numeric_summary[col] = {
            "min": float(orders[col].min()) if orders[col].notna().any() else None,
            "max": float(orders[col].max()) if orders[col].notna().any() else None,
            "mean": float(orders[col].mean()) if orders[col].notna().any() else None,
            "negatives": int((orders[col] < 0).sum()),
            "zeros": int((orders[col] == 0).sum()),
        }
    f["orders_numeric_summary"] = numeric_summary

    # Foreign key integrity checks (raw)
    fk = {}
    fk["customers_pk_unique"] = bool(customers["customer_id"].is_unique)
    fk["stores_pk_unique"] = bool(stores["store_id"].is_unique)
    fk["riders_pk_unique"] = bool(riders["rider_id"].is_unique)
    fk["experiment_pk_unique"] = bool(exp["customer_id"].is_unique)
    fk["orders_missing_customer_fk"] = int((~orders["customer_id"].isin(customers["customer_id"])).sum())
    fk["orders_missing_store_fk"] = int((~orders["store_id"].isin(stores["store_id"])).sum())
    fk["orders_missing_rider_fk"] = int((~orders["rider_id"].dropna().isin(riders["rider_id"])).sum())
    fk["orders_null_rider_id"] = int(orders["rider_id"].isna().sum())
    fk["customers_missing_experiment"] = int((~customers["customer_id"].isin(exp["customer_id"])).sum())
    fk["experiment_missing_customers"] = int((~exp["customer_id"].isin(customers["customer_id"])).sum())
    fk["experiment_group_counts"] = {str(k): int(v) for k, v in exp["experiment_group"].value_counts(dropna=False).items()}
    fk["experiment_columns"] = list(exp.columns)
    fk["customers_columns"] = list(customers.columns)
    fk["customers_city_counts"] = {str(k): int(v) for k, v in customers["city"].value_counts(dropna=False).items()} if "city" in customers.columns else {}
    fk["stores_night_enabled_counts"] = {str(k): int(v) for k, v in stores.groupby(["city", "night_enabled"]).size().items()}
    fk["riders_columns"] = list(riders.columns)
    f["foreign_keys_and_dims"] = fk

    report["findings"] = f

    # Save JSON
    out_dir = REPORTS_DIR / "exploration"
    (out_dir / "exploration_summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    # Save Markdown report
    lines = [
        "# Zippto Night Owl — Raw Data Exploration Report",
        "",
        "All nine input files in `data/raw/` were inspected read-only without modification.",
        "",
        "## 1. File Inventory & Profiles",
        "",
        "| File | Size (bytes) | Rows | Columns | Exact Duplicates |",
        "|---|---:|---:|---:|---:|",
    ]
    for fname in EXPECTED_RAW_FILES:
        sz = report["files"][fname]["size_bytes"]
        if fname in report["profiles"] and isinstance(report["profiles"][fname], dict) and "rows" in report["profiles"][fname]:
            p = report["profiles"][fname]
            lines.append(f"| `{fname}` | {sz:,} | {p['rows']:,} | {p['columns']} | {p['exact_duplicate_rows']:,} |")
        else:
            lines.append(f"| `{fname}` | {sz:,} | — | — | — |")

    lines += [
        "",
        "## 2. Schemas & Missing Values (`orders.csv`)",
        "",
        "| Column | Dtype | Missing |",
        "|---|---|---:|",
    ]
    for col, dtype in report["profiles"]["orders.csv"]["schema"].items():
        miss = report["profiles"]["orders.csv"]["missing_values"][col]
        lines.append(f"| `{col}` | `{dtype}` | {miss:,} |")

    lines += [
        "",
        "## 3. Data Quality Highlights",
        "",
        f"- **Raw order rows**: {f['raw_order_rows']:,}",
        f"- **Exact duplicate rows**: {f['exact_duplicate_order_rows']:,}",
        f"- **Unique raw `order_id`s**: {f['unique_order_ids_raw']:,} (duplicate IDs: {f['duplicate_order_id_count']:,})",
        f"- **Non-canonical city rows**: {f['non_canonical_city_rows']:,} (unmapped values: {f['unmapped_city_values']})",
        f"- **Timestamp column**: `{f['timestamp_column']}` | Values with `Z` or explicit offset: {f['timestamp_has_Z_or_offset']:,} | `legacy_pos` (UTC) rows: {f['utc_source_rows']:,}",
        f"- **Date range (IST)**: `{f['date_min_ist']}` to `{f['date_max_ist']}` (unparseable timestamps: {f['rows_missing_parsed_ts']:,})",
        f"- **Night classification changes after UTC→IST**: {f['rows_night_class_changed_by_tz']:,} rows",
        f"- **Launch classification changes after UTC→IST**: {f['rows_launch_class_changed_by_tz']:,} rows",
        f"- **Raw test rows (`is_test=True`)**: {f['raw_test_rows']:,} | Unique test `order_id`s: {f['unique_test_order_ids']:,}",
        f"- **Semantic duplicates (after city + timestamp normalization, ignoring raw `created_at`/`source_system`)**: {f['exact_duplicates_after_norm_on_all_cols']:,}",
        f"- **Duplicate `order_id`s**: {f['duplicate_order_id_after_norm']:,}",
        f"- **Source system counts**: `{f['source_system_counts']}`",
        f"- **Refund rows (raw)**: {f['refund_rows_raw']:,} | IDs ending with `-R`: {f['refund_id_ends_with_R']:,}",
        f"- **Refund direct join matches**: {f['refund_direct_match_count']:,} vs **stripped `-R` matches**: {f['refund_stripped_R_match_count']:,}",
        "",
        "### Order Status Breakdown (Raw)",
        "",
        "| Status | Count |",
        "|---|---:|",
    ]
    for k, v in f["status_counts"].items():
        lines.append(f"| `{k}` | {v:,} |")

    lines += [
        "",
        "### City Spellings (Raw)",
        "",
        "| Raw City | Row Count |",
        "|---|---:|",
    ]
    for k, v in f["city_raw_counts"].items():
        lines.append(f"| `{k}` | {v:,} |")

    lines += [
        "",
        "### Foreign Key & Dimension Integrity",
        "",
        f"- `customers.csv` PK unique: `{fk['customers_pk_unique']}` | missing FK from orders: {fk['orders_missing_customer_fk']:,}",
        f"- `stores.csv` PK unique: `{fk['stores_pk_unique']}` | missing FK from orders: {fk['orders_missing_store_fk']:,}",
        f"- `riders.csv` PK unique: `{fk['riders_pk_unique']}` | null `rider_id` in orders: {fk['orders_null_rider_id']:,} | non-null missing FK: {fk['orders_missing_rider_fk']:,}",
        f"- `experiment_assignment.csv` PK unique: `{fk['experiment_pk_unique']}` | groups: `{fk['experiment_group_counts']}`",
        f"- Customers missing from experiment: {fk['customers_missing_experiment']:,} | Experiment users missing from customers: {fk['experiment_missing_customers']:,}",
        "",
        "### Cost Rules (`cost_sheet.json`)",
        "",
        "```json",
        json.dumps(cost_sheet, indent=2),
        "```",
        "",
        "### Rider Cost by Hour (`cost_rider_by_hour.csv`)",
        "",
        "| Hours | Rider Cost / Order (INR) |",
        "|---|---:|",
    ]
    for cost, grp in cost_rider.groupby("rider_cost_per_order"):
        hrs = sorted(grp["hour"].tolist())
        lines.append(f"| {hrs} | ₹{cost:.2f} |")

    (out_dir / "data_exploration_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    res = run_exploration()
    f = res["findings"]
    print("Exploration complete.")
    print("Orders columns:", f["orders_columns"])
    print("Customers columns:", f["foreign_keys_and_dims"]["customers_columns"])
    print("Riders columns:", f["foreign_keys_and_dims"]["riders_columns"])
    print("Experiment columns:", f["foreign_keys_and_dims"]["experiment_columns"])
    print("Experiment groups:", f["foreign_keys_and_dims"]["experiment_group_counts"])
    print("Raw rows:", f["raw_order_rows"])
    print("Exact dupes:", f["exact_duplicate_order_rows"])
    print("Non-canonical city rows:", f["non_canonical_city_rows"], "Unmapped:", f["unmapped_city_values"])
    print("Status counts:", f["status_counts"])
    print("Source systems:", f["source_system_counts"])
    print("Timestamp col:", f["timestamp_column"], "Samples:", f["timestamp_samples_by_source"])
    print("Refund rows:", f["refund_rows_raw"], "End with -R:", f["refund_id_ends_with_R"], "Matched stripped:", f["refund_stripped_R_match_count"])
    print("Report written to:", REPORTS_DIR / "exploration" / "data_exploration_report.md")
