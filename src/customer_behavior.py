"""Phase 8 (Bonus): Do night customers also order more during the day? (DiD / pre-post analysis)."""

from __future__ import annotations

import json

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

from src.config import DB_PATH, REPORTS_DIR, ensure_dirs


def run_customer_behavior_analysis() -> dict:
    ensure_dirs()
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        user_df = con.execute("""
            SELECT
                c.customer_id,
                c.city,
                c.signup_date,
                e.experiment_group,
                COALESCE(SUM(CASE WHEN o.is_post_launch = FALSE AND o.is_night = FALSE THEN 1 ELSE 0 END), 0) AS pre_day_orders,
                COALESCE(SUM(CASE WHEN o.is_post_launch = FALSE AND o.is_night = FALSE THEN o.gmv ELSE 0 END), 0) AS pre_day_gmv,
                COALESCE(SUM(CASE WHEN o.is_post_launch = TRUE  AND o.is_night = FALSE THEN 1 ELSE 0 END), 0) AS post_day_orders,
                COALESCE(SUM(CASE WHEN o.is_post_launch = TRUE  AND o.is_night = FALSE THEN o.gmv ELSE 0 END), 0) AS post_day_gmv,
                COALESCE(SUM(CASE WHEN o.is_post_launch = TRUE  AND o.is_night = TRUE  THEN 1 ELSE 0 END), 0) AS post_night_orders,
                COALESCE(SUM(CASE WHEN o.is_post_launch = TRUE  AND o.is_night = TRUE  THEN o.gmv ELSE 0 END), 0) AS post_night_gmv
            FROM dim_customers c
            JOIN dim_experiment e ON c.customer_id = e.customer_id
            LEFT JOIN fact_delivered_orders o ON c.customer_id = o.customer_id
            GROUP BY c.customer_id, c.city, c.signup_date, e.experiment_group
        """).df()
    finally:
        con.close()

    user_df["is_night_user"] = user_df["post_night_orders"] >= 1
    user_df["day_order_delta"] = user_df["post_day_orders"] - user_df["pre_day_orders"]
    user_df["day_gmv_delta"] = user_df["post_day_gmv"] - user_df["pre_day_gmv"]

    # Frequency buckets of night ordering
    user_df["night_segment"] = pd.cut(
        user_df["post_night_orders"],
        bins=[-1, 0, 1, 3, 1000],
        labels=["Non-night (0)", "One-time night (1)", "Moderate night (2-3)", "Power night (4+)"],
    )

    night_u = user_df[user_df["is_night_user"]]
    non_night_u = user_df[~user_df["is_night_user"]]

    def _comp(col: str) -> dict:
        a = night_u[col].values
        b = non_night_u[col].values
        diff = float(a.mean() - b.mean())
        t_stat, p_val = stats.ttest_ind(a, b, equal_var=False)
        se = float(np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))
        return {
            "night_users_mean": float(a.mean()),
            "non_night_users_mean": float(b.mean()),
            "diff": diff,
            "ci_low": diff - 1.96 * se,
            "ci_high": diff + 1.96 * se,
            "t_stat": float(t_stat),
            "p_value": float(p_val),
        }

    # Check city-level summary
    seg_summary = (
        user_df.groupby("night_segment", observed=True)
        .agg(
            users=("customer_id", "count"),
            pre_day_orders_mean=("pre_day_orders", "mean"),
            post_day_orders_mean=("post_day_orders", "mean"),
            day_delta_mean=("day_order_delta", "mean"),
            pre_day_gmv_mean=("pre_day_gmv", "mean"),
            post_day_gmv_mean=("post_day_gmv", "mean"),
            post_night_orders_mean=("post_night_orders", "mean"),
        )
        .reset_index()
    )

    # Check pre-launch correlation between pre_day_orders and post_night_orders
    r_pre, p_pre = stats.pearsonr(user_df["pre_day_orders"], user_df["post_night_orders"])
    r_delta, p_delta = stats.pearsonr(user_df["day_order_delta"], user_df["post_night_orders"])

    # Also check randomized experiment check (does free_delivery shift day orders?)
    fd = user_df[user_df["experiment_group"] == "free_delivery"]
    ct = user_df[user_df["experiment_group"] == "control"]
    did_exp_t, did_exp_p = stats.ttest_ind(fd["day_order_delta"].values, ct["day_order_delta"].values, equal_var=False)

    summary = {
        "n_users": int(len(user_df)),
        "n_night_users": int(len(night_u)),
        "n_non_night_users": int(len(non_night_u)),
        "pre_day_orders": _comp("pre_day_orders"),
        "post_day_orders": _comp("post_day_orders"),
        "did_day_order_delta": _comp("day_order_delta"),
        "pre_day_gmv": _comp("pre_day_gmv"),
        "post_day_gmv": _comp("post_day_gmv"),
        "did_day_gmv_delta": _comp("day_gmv_delta"),
        "corr_pre_day_vs_post_night": {"r": float(r_pre), "p_value": float(p_pre)},
        "corr_day_delta_vs_post_night": {"r": float(r_delta), "p_value": float(p_delta)},
        "randomized_exp_day_delta_diff": {
            "treat_mean": float(fd["day_order_delta"].mean()),
            "ctrl_mean": float(ct["day_order_delta"].mean()),
            "diff": float(fd["day_order_delta"].mean() - ct["day_order_delta"].mean()),
            "p_value": float(did_exp_p),
        },
        "segments": seg_summary.to_dict(orient="records"),
    }

    out_dir = REPORTS_DIR / "behavior"
    seg_summary.to_csv(out_dir / "customer_day_night_segments.csv", index=False)
    (out_dir / "customer_behavior_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    md = [
        "# Zippto Night Owl — Customer Day vs Night Behavior Analysis (Bonus)",
        "",
        "**Question**: Do customers who order at night also order more during the day — and is that a causal lift or pre-existing selection?",
        "",
        "## 1. Pre-Launch vs Post-Launch Daytime Orders (Unadjusted & DiD)",
        "",
        "| Metric (per user) | Night Users (n=" + f"{len(night_u):,}" + ") | Non-Night Users (n=" + f"{len(non_night_u):,}" + ") | Diff | 95% CI | p-value |",
        "|---|---:|---:|---:|---|---:|",
        f"| Pre-launch day orders (W1–W8) | {summary['pre_day_orders']['night_users_mean']:.4f} | {summary['pre_day_orders']['non_night_users_mean']:.4f} | {summary['pre_day_orders']['diff']:+.4f} | [{summary['pre_day_orders']['ci_low']:+.4f}, {summary['pre_day_orders']['ci_high']:+.4f}] | {summary['pre_day_orders']['p_value']:.3e} |",
        f"| Post-launch day orders (W9–W16) | {summary['post_day_orders']['night_users_mean']:.4f} | {summary['post_day_orders']['non_night_users_mean']:.4f} | {summary['post_day_orders']['diff']:+.4f} | [{summary['post_day_orders']['ci_low']:+.4f}, {summary['post_day_orders']['ci_high']:+.4f}] | {summary['post_day_orders']['p_value']:.3e} |",
        f"| **DiD change (Post − Pre day orders)** | **{summary['did_day_order_delta']['night_users_mean']:+.4f}** | **{summary['did_day_order_delta']['non_night_users_mean']:+.4f}** | **{summary['did_day_order_delta']['diff']:+.4f}** | **[{summary['did_day_order_delta']['ci_low']:+.4f}, {summary['did_day_order_delta']['ci_high']:+.4f}]** | **{summary['did_day_order_delta']['p_value']:.3e}** |",
        f"| Pre-launch day GMV (₹) | ₹{summary['pre_day_gmv']['night_users_mean']:,.2f} | ₹{summary['pre_day_gmv']['non_night_users_mean']:,.2f} | ₹{summary['pre_day_gmv']['diff']:+,.2f} | [₹{summary['pre_day_gmv']['ci_low']:+,.2f}, ₹{summary['pre_day_gmv']['ci_high']:+,.2f}] | {summary['pre_day_gmv']['p_value']:.3e} |",
        f"| Post-launch day GMV (₹) | ₹{summary['post_day_gmv']['night_users_mean']:,.2f} | ₹{summary['post_day_gmv']['non_night_users_mean']:,.2f} | ₹{summary['post_day_gmv']['diff']:+,.2f} | [₹{summary['post_day_gmv']['ci_low']:+,.2f}, ₹{summary['post_day_gmv']['ci_high']:+,.2f}] | {summary['post_day_gmv']['p_value']:.3e} |",
        "",
        "## 2. Segment Breakdown by Post-Launch Night Ordering Frequency",
        "",
        "| Segment | Users | Pre Day Ord/User | Post Day Ord/User | Δ Day Orders | Avg Night Orders |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for _, r in seg_summary.iterrows():
        md.append(
            f"| {r['night_segment']} | {int(r['users']):,} | {r['pre_day_orders_mean']:.3f} | {r['post_day_orders_mean']:.3f} | {r['day_delta_mean']:+.3f} | {r['post_night_orders_mean']:.2f} |"
        )

    md += [
        "",
        "## 3. Causal Caution & Interpretation",
        "",
        f"- **Correlation (Pre-day vs Post-night)**: r = `{r_pre:.4f}` (p = `{p_pre:.3e}`).",
        f"- **Correlation (Day Δ vs Post-night)**: r = `{r_delta:.4f}` (p = `{p_delta:.3e}`).",
        f"- **Randomized experiment check (Day Δ: free_delivery − control)**: `{summary['randomized_exp_day_delta_diff']['diff']:+.4f}` orders/user (p = `{did_exp_p:.4f}`).",
        "- **Takeaway**: Comparing night users vs non-night users *observational-only* conflates **selection bias** (heavy users may adopt new features earlier) with any true cross-daypart halo. Rely on the **difference-in-differences change** and the **randomized experiment check** rather than raw post-launch day comparisons before claiming causality.",
    ]
    (out_dir / "customer_behavior_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    s = run_customer_behavior_analysis()
    print("Pre day orders:", s["pre_day_orders"])
    print("Post day orders:", s["post_day_orders"])
    print("DiD day order delta:", s["did_day_order_delta"])
    print("Randomized exp day delta:", s["randomized_exp_day_delta_diff"])
