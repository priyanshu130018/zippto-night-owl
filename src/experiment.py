"""Phase 6: Intention-to-treat (ITT) A/B experiment analysis (M4)."""

from __future__ import annotations

import json

import duckdb
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.proportion import proportion_confint, proportions_ztest

from src.config import DB_PATH, REPORTS_DIR, ensure_dirs


def _welch_ci(treat: np.ndarray, ctrl: np.ndarray, alpha: float = 0.05) -> dict:
    """Two-sample Welch's t-test with exact Welch-Satterthwaite 95% CI for (treat - ctrl)."""
    n1, n0 = len(treat), len(ctrl)
    m1, m0 = float(treat.mean()), float(ctrl.mean())
    v1, v0 = float(treat.var(ddof=1)), float(ctrl.var(ddof=1))
    diff = m1 - m0
    se = float(np.sqrt(v1 / n1 + v0 / n0))
    if se == 0:
        return {"mean_treat": m1, "mean_ctrl": m0, "diff": diff, "ci_low": diff, "ci_high": diff, "p_value": 1.0, "pct_lift": 0.0}
    df_ws = ((v1 / n1 + v0 / n0) ** 2) / (((v1 / n1) ** 2) / (n1 - 1) + ((v0 / n0) ** 2) / (n0 - 1))
    t_crit = float(stats.t.ppf(1 - alpha / 2, df_ws))
    t_stat, p_val = stats.ttest_ind(treat, ctrl, equal_var=False)
    pct_lift = (diff / m0 * 100.0) if m0 != 0 else np.nan
    return {
        "mean_treat": m1,
        "mean_ctrl": m0,
        "diff": diff,
        "se": se,
        "ci_low": diff - t_crit * se,
        "ci_high": diff + t_crit * se,
        "t_stat": float(t_stat),
        "p_value": float(p_val),
        "pct_lift": float(pct_lift) if pd.notna(pct_lift) else None,
        "n_treat": int(n1),
        "n_ctrl": int(n0),
    }


def _prop_test_ci(k1: int, n1: int, k0: int, n0: int, alpha: float = 0.05) -> dict:
    """Two-proportion z-test with Wald 95% CI on difference (p1 - p0)."""
    p1, p0 = k1 / n1, k0 / n0
    diff = p1 - p0
    se_diff = float(np.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0))
    z_crit = float(stats.norm.ppf(1 - alpha / 2))
    z_stat, p_val = proportions_ztest([k1, k0], [n1, n0])
    ci1_low, ci1_high = proportion_confint(k1, n1, alpha=alpha, method="wilson")
    ci0_low, ci0_high = proportion_confint(k0, n0, alpha=alpha, method="wilson")
    return {
        "rate_treat": float(p1),
        "rate_ctrl": float(p0),
        "rate_treat_ci": [float(ci1_low), float(ci1_high)],
        "rate_ctrl_ci": [float(ci0_low), float(ci0_high)],
        "diff": float(diff),
        "ci_low": float(diff - z_crit * se_diff),
        "ci_high": float(diff + z_crit * se_diff),
        "z_stat": float(z_stat),
        "p_value": float(p_val),
        "pct_lift": float(diff / p0 * 100.0) if p0 > 0 else None,
    }


def run_experiment_analysis() -> dict:
    ensure_dirs()
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        # Assigned universe + city
        users = con.execute("""
            SELECT
                e.customer_id,
                e.experiment_group,
                e.assigned_at,
                c.city,
                c.signup_date
            FROM dim_experiment e
            JOIN dim_customers c ON e.customer_id = c.customer_id
        """).df()

        # Pre-launch user metrics (weeks 1-8)
        pre_u = con.execute("""
            SELECT
                customer_id,
                COUNT(*) AS pre_orders,
                SUM(gmv) AS pre_gmv,
                SUM(cm_before_store_cost) AS pre_cm
            FROM v_order_economics
            WHERE is_post_launch = FALSE
            GROUP BY customer_id
        """).df()

        # Post-launch night user metrics (weeks 9-16)
        post_night_u = con.execute("""
            SELECT
                customer_id,
                COUNT(*) AS night_orders,
                SUM(gmv) AS night_gmv,
                SUM(net_gmv) AS night_net_gmv,
                SUM(delivery_fee) AS night_delivery_fee,
                SUM(discount) AS night_discount,
                SUM(net_revenue) AS night_net_revenue,
                SUM(cm_before_store_cost) AS night_cm_before_store,
                SUM(cm_after_active_store_cost) AS night_cm_after_active_store,
                SUM(CASE WHEN delivery_fee = 0 THEN 1 ELSE 0 END) AS zero_fee_night_orders,
                AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS night_on_time_rate
            FROM v_order_economics
            WHERE is_post_launch = TRUE AND is_night = TRUE
            GROUP BY customer_id
        """).df()

        # Post-launch day user metrics (check cannibalization / halo)
        post_day_u = con.execute("""
            SELECT
                customer_id,
                COUNT(*) AS day_orders,
                SUM(gmv) AS day_gmv,
                SUM(cm_before_store_cost) AS day_cm_before_store
            FROM v_order_economics
            WHERE is_post_launch = TRUE AND is_night = FALSE
            GROUP BY customer_id
        """).df()

        # Weekly night orders by user for novelty analysis
        weekly = con.execute("""
            SELECT
                w.week_num,
                e.experiment_group,
                COUNT(o.order_id) AS night_orders,
                COUNT(DISTINCT o.customer_id) AS active_night_users,
                SUM(o.cm_before_store_cost) AS cm_before_store
            FROM (SELECT DISTINCT week_num FROM v_order_economics WHERE is_post_launch = TRUE) w
            CROSS JOIN dim_experiment e
            LEFT JOIN v_order_economics o
              ON w.week_num = o.week_num
             AND e.customer_id = o.customer_id
             AND o.is_post_launch = TRUE
             AND o.is_night = TRUE
            GROUP BY w.week_num, e.experiment_group
            ORDER BY w.week_num, e.experiment_group
        """).df()

        weekly_user = con.execute("""
            SELECT
                o.week_num,
                o.customer_id,
                COUNT(*) AS night_orders,
                SUM(o.cm_before_store_cost) AS night_cm_var
            FROM v_order_economics o
            WHERE o.is_post_launch = TRUE AND o.is_night = TRUE
            GROUP BY o.week_num, o.customer_id
        """).df()
    finally:
        con.close()

    # Build full ITT user table
    df = (
        users.merge(pre_u, on="customer_id", how="left")
        .merge(post_night_u, on="customer_id", how="left")
        .merge(post_day_u, on="customer_id", how="left")
    )
    fill_zero = [
        "pre_orders", "pre_gmv", "pre_cm",
        "night_orders", "night_gmv", "night_net_gmv", "night_delivery_fee",
        "night_discount", "night_net_revenue", "night_cm_before_store",
        "night_cm_after_active_store", "zero_fee_night_orders",
        "day_orders", "day_gmv", "day_cm_before_store",
    ]
    df[fill_zero] = df[fill_zero].fillna(0.0)
    df["night_converted"] = (df["night_orders"] >= 1).astype(int)
    df["night_repeat"] = (df["night_orders"] >= 2).astype(int)
    df["total_post_orders"] = df["night_orders"] + df["day_orders"]
    df["total_post_cm_var"] = df["night_cm_before_store"] + df["day_cm_before_store"]

    treat = df[df["experiment_group"] == "free_delivery"]
    ctrl = df[df["experiment_group"] == "control"]
    n_treat, n_ctrl = len(treat), len(ctrl)
    n_total = n_treat + n_ctrl

    # 1. Sample Ratio Mismatch (SRM) check (expected 50/50)
    srm_chi2, srm_p = stats.chisquare([n_treat, n_ctrl], [n_total / 2, n_total / 2])
    srm = {
        "n_free_delivery": int(n_treat),
        "n_control": int(n_ctrl),
        "share_free_delivery_pct": round(100.0 * n_treat / n_total, 3),
        "chi2": float(srm_chi2),
        "p_value": float(srm_p),
        "srm_detected_alpha_001": bool(srm_p < 0.01),
        "srm_detected_alpha_005": bool(srm_p < 0.05),
    }

    # 2. City balance check
    ct_city = pd.crosstab(df["city"], df["experiment_group"])
    city_chi2, city_p, _, _ = stats.chi2_contingency(ct_city)
    city_balance = {
        "chi2": float(city_chi2),
        "p_value": float(city_p),
        "balanced": bool(city_p >= 0.05),
        "table": ct_city.reset_index().to_dict(orient="records"),
    }

    # 3. Pre-launch balance checks
    pre_balance = {
        "pre_orders_per_user": _welch_ci(treat["pre_orders"].values, ctrl["pre_orders"].values),
        "pre_gmv_per_user": _welch_ci(treat["pre_gmv"].values, ctrl["pre_gmv"].values),
        "pre_cm_per_user": _welch_ci(treat["pre_cm"].values, ctrl["pre_cm"].values),
    }

    # 4. Compliance check (share of night orders with delivery_fee == 0)
    compliance = {
        "free_delivery_zero_fee_pct": round(100.0 * float(treat["zero_fee_night_orders"].sum() / treat["night_orders"].sum()), 2),
        "control_zero_fee_pct": round(100.0 * float(ctrl["zero_fee_night_orders"].sum() / ctrl["night_orders"].sum()), 2),
    }

    # 5. Primary & secondary ITT outcomes
    outcomes = {
        "night_conversion_rate": _prop_test_ci(int(treat["night_converted"].sum()), n_treat, int(ctrl["night_converted"].sum()), n_ctrl),
        "night_orders_per_user": _welch_ci(treat["night_orders"].values, ctrl["night_orders"].values),
        "night_gmv_per_user": _welch_ci(treat["night_gmv"].values, ctrl["night_gmv"].values),
        "night_cm_var_per_user": _welch_ci(treat["night_cm_before_store"].values, ctrl["night_cm_before_store"].values),
        "day_orders_per_user": _welch_ci(treat["day_orders"].values, ctrl["day_orders"].values),
        "total_post_orders_per_user": _welch_ci(treat["total_post_orders"].values, ctrl["total_post_orders"].values),
        "total_post_cm_var_per_user": _welch_ci(treat["total_post_cm_var"].values, ctrl["total_post_cm_var"].values),
    }

    # Conditional AOV among night orderers (explicitly labeled non-ITT)
    t_ord = treat[treat["night_orders"] > 0]
    c_ord = ctrl[ctrl["night_orders"] > 0]
    t_aov = (t_ord["night_gmv"] / t_ord["night_orders"]).values
    c_aov = (c_ord["night_gmv"] / c_ord["night_orders"]).values
    conditional_aov = _welch_ci(t_aov, c_aov)

    # 6. City-level heterogeneous effects (orders/user & variable CM/user)
    city_rows = []
    for city in sorted(df["city"].unique()):
        tc = treat[treat["city"] == city]
        cc = ctrl[ctrl["city"] == city]
        ord_res = _welch_ci(tc["night_orders"].values, cc["night_orders"].values)
        cm_res = _welch_ci(tc["night_cm_before_store"].values, cc["night_cm_before_store"].values)
        conv_res = _prop_test_ci(int(tc["night_converted"].sum()), len(tc), int(cc["night_converted"].sum()), len(cc))
        city_rows.append(
            {
                "city": city,
                "n_treat": len(tc),
                "n_ctrl": len(cc),
                "ctrl_orders_per_user": round(ord_res["mean_ctrl"], 4),
                "treat_orders_per_user": round(ord_res["mean_treat"], 4),
                "lift_pct": round(ord_res["pct_lift"], 2),
                "diff_orders": round(ord_res["diff"], 4),
                "ci_low": round(ord_res["ci_low"], 4),
                "ci_high": round(ord_res["ci_high"], 4),
                "p_value": ord_res["p_value"],
                "cm_var_diff_per_user": round(cm_res["diff"], 2),
                "cm_var_p_value": cm_res["p_value"],
                "conv_diff_pp": round(conv_res["diff"] * 100.0, 2),
            }
        )
    city_effects_df = pd.DataFrame(city_rows)

    # 7. Weekly novelty effect analysis (W9 to W16)
    week_rows = []
    base_users = df[["customer_id", "experiment_group"]].copy()
    for wk in range(9, 17):
        wu = weekly_user[weekly_user["week_num"] == wk][["customer_id", "night_orders", "night_cm_var"]]
        merged = base_users.merge(wu, on="customer_id", how="left").fillna(0.0)
        tw = merged[merged["experiment_group"] == "free_delivery"]
        cw = merged[merged["experiment_group"] == "control"]
        res = _welch_ci(tw["night_orders"].values, cw["night_orders"].values)
        cmw = _welch_ci(tw["night_cm_var"].values, cw["night_cm_var"].values)
        week_rows.append(
            {
                "week_num": wk,
                "treat_orders_per_user": round(res["mean_treat"], 4),
                "ctrl_orders_per_user": round(res["mean_ctrl"], 4),
                "diff": round(res["diff"], 4),
                "ci_low": round(res["ci_low"], 4),
                "ci_high": round(res["ci_high"], 4),
                "pct_lift": round(res["pct_lift"], 2),
                "p_value": res["p_value"],
                "cm_var_diff_per_user": round(cmw["diff"], 2),
            }
        )
    weekly_df = pd.DataFrame(week_rows)

    summary = {
        "srm": srm,
        "city_balance": city_balance,
        "pre_launch_balance": pre_balance,
        "compliance": compliance,
        "outcomes_itt": outcomes,
        "conditional_aov_non_itt": conditional_aov,
        "city_effects": city_rows,
        "weekly_novelty": week_rows,
    }

    out_dir = REPORTS_DIR / "experiment"
    (out_dir / "experiment_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    city_effects_df.to_csv(out_dir / "city_treatment_effects.csv", index=False)
    weekly_df.to_csv(out_dir / "weekly_novelty_effects.csv", index=False)

    # Markdown report
    o_ord = outcomes["night_orders_per_user"]
    o_conv = outcomes["night_conversion_rate"]
    o_cm = outcomes["night_cm_var_per_user"]
    o_day = outcomes["day_orders_per_user"]

    md = [
        "# Zippto Night Owl — A/B Experiment Analysis (M4)",
        "",
        "**Design**: Intention-to-treat (ITT) analysis on all **42,000** assigned users (`21,098` `free_delivery` vs `20,902` `control`, assigned `2026-09-28`).",
        "",
        "## 1. Validity & Balance Checks",
        "",
        f"- **Sample Ratio Mismatch (SRM)**: `{srm['n_free_delivery']:,}` ({srm['share_free_delivery_pct']:.2f}%) vs `{srm['n_control']:,}` ({100 - srm['share_free_delivery_pct']:.2f}%) — χ² = `{srm['chi2']:.3f}`, p = `{srm['p_value']:.4f}` ({'WARNING: SRM detected at α=0.05' if srm['srm_detected_alpha_005'] else 'PASS'})",
        f"- **City balance**: χ² = `{city_balance['chi2']:.3f}`, p = `{city_balance['p_value']:.4f}` ({'PASS' if city_balance['balanced'] else 'CHECK'})",
        f"- **Pre-launch orders/user (W1–W8)**: Treat `{pre_balance['pre_orders_per_user']['mean_treat']:.4f}` vs Control `{pre_balance['pre_orders_per_user']['mean_ctrl']:.4f}` (p = `{pre_balance['pre_orders_per_user']['p_value']:.4f}`)",
        f"- **Pre-launch GMV/user (W1–W8)**: Treat ₹`{pre_balance['pre_gmv_per_user']['mean_treat']:.2f}` vs Control ₹`{pre_balance['pre_gmv_per_user']['mean_ctrl']:.2f}` (p = `{pre_balance['pre_gmv_per_user']['p_value']:.4f}`)",
        f"- **Delivery fee waiver compliance**: `free_delivery` night orders with ₹0 fee = **{compliance['free_delivery_zero_fee_pct']:.2f}%** vs `control` = **{compliance['control_zero_fee_pct']:.2f}%**",
        "",
        "## 2. Primary & Secondary User-Level ITT Results",
        "",
        "| Metric (per assigned user) | Control | Free Delivery | Diff | 95% CI | % Lift | p-value |",
        "|---|---:|---:|---:|---|---:|---:|",
        f"| Night orders / user | {o_ord['mean_ctrl']:.4f} | {o_ord['mean_treat']:.4f} | {o_ord['diff']:+.4f} | [{o_ord['ci_low']:+.4f}, {o_ord['ci_high']:+.4f}] | {o_ord['pct_lift']:+.2f}% | {o_ord['p_value']:.3e} |",
        f"| Night conversion % | {o_conv['rate_ctrl']*100:.2f}% | {o_conv['rate_treat']*100:.2f}% | {o_conv['diff']*100:+.2f} pp | [{o_conv['ci_low']*100:+.2f}, {o_conv['ci_high']*100:+.2f}] pp | {o_conv['pct_lift']:+.2f}% | {o_conv['p_value']:.3e} |",
        f"| Night GMV / user (₹) | ₹{outcomes['night_gmv_per_user']['mean_ctrl']:.2f} | ₹{outcomes['night_gmv_per_user']['mean_treat']:.2f} | ₹{outcomes['night_gmv_per_user']['diff']:+.2f} | [₹{outcomes['night_gmv_per_user']['ci_low']:+.2f}, ₹{outcomes['night_gmv_per_user']['ci_high']:+.2f}] | {outcomes['night_gmv_per_user']['pct_lift']:+.2f}% | {outcomes['night_gmv_per_user']['p_value']:.3e} |",
        f"| **Night variable CM / user (₹)** | ₹{o_cm['mean_ctrl']:.2f} | ₹{o_cm['mean_treat']:.2f} | ₹{o_cm['diff']:+.2f} | [₹{o_cm['ci_low']:+.2f}, ₹{o_cm['ci_high']:+.2f}] | {o_cm['pct_lift']:+.2f}% | {o_cm['p_value']:.3e} |",
        f"| Day orders / user (cannibalization check) | {o_day['mean_ctrl']:.4f} | {o_day['mean_treat']:.4f} | {o_day['diff']:+.4f} | [{o_day['ci_low']:+.4f}, {o_day['ci_high']:+.4f}] | {o_day['pct_lift']:+.2f}% | {o_day['p_value']:.3e} |",
        f"| Total post-launch orders / user | {outcomes['total_post_orders_per_user']['mean_ctrl']:.4f} | {outcomes['total_post_orders_per_user']['mean_treat']:.4f} | {outcomes['total_post_orders_per_user']['diff']:+.4f} | [{outcomes['total_post_orders_per_user']['ci_low']:+.4f}, {outcomes['total_post_orders_per_user']['ci_high']:+.4f}] | {outcomes['total_post_orders_per_user']['pct_lift']:+.2f}% | {outcomes['total_post_orders_per_user']['p_value']:.3e} |",
        "",
        f"> **Conditional (non-ITT) check — Night AOV per user among night orderers**: Treat ₹{conditional_aov['mean_treat']:.2f} vs Control ₹{conditional_aov['mean_ctrl']:.2f} (diff ₹{conditional_aov['diff']:+.2f}, p = {conditional_aov['p_value']:.4f}). Reported for context only because conditioning on post-treatment ordering introduces selection bias.",
        "",
        "## 3. City-Level Heterogeneous Treatment Effects",
        "",
        "| City | Control Ord/User | Treat Ord/User | % Lift | p-value | Var CM Diff/User (₹) | Conv Diff (pp) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in city_rows:
        md.append(
            f"| {r['city']} | {r['ctrl_orders_per_user']:.4f} | {r['treat_orders_per_user']:.4f} | {r['lift_pct']:+.2f}% | {r['p_value']:.3e} | ₹{r['cm_var_diff_per_user']:+.2f} | {r['conv_diff_pp']:+.2f} pp |"
        )

    md += [
        "",
        "## 4. Weekly Novelty Effect Check (W9–W16)",
        "",
        "| Week | Control Ord/User | Treat Ord/User | % Lift | 95% CI (Diff) | p-value | Var CM Diff/User (₹) |",
        "|---|---:|---:|---:|---|---:|---:|",
    ]
    for r in week_rows:
        md.append(
            f"| W{r['week_num']} | {r['ctrl_orders_per_user']:.4f} | {r['treat_orders_per_user']:.4f} | {r['pct_lift']:+.2f}% | [{r['ci_low']:+.4f}, {r['ci_high']:+.4f}] | {r['p_value']:.3e} | ₹{r['cm_var_diff_per_user']:+.2f} |"
        )

    md += [
        "",
        "## 5. Limitations & Guardrails",
        "",
        "- **Unit-level vs household/network spillover (SUTVA)**: Users living in the same hostel/apartment or sharing devices could influence one another; interference cannot be ruled out.",
        "- **Fixed store cost unchanged in short run**: Variable CM lift measures incremental margin *before* fixed night store cost; breakeven requires incremental volume above ₹2,300/store-night.",
        "- **8-week horizon**: Novelty effects beyond week 16 cannot be observed from this dataset.",
        "- **Multiple testing**: Secondary city and weekly slices are exploratory; unadjusted p-values should be interpreted alongside effect sizes and confidence intervals.",
        "- **SRM note**: Always investigate any borderline SRM (p < 0.05) in logging/assignment pipelines before rolling out globally.",
    ]

    (out_dir / "experiment_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    s = run_experiment_analysis()
    print("SRM:", s["srm"])
    print("City balance:", {k: v for k, v in s["city_balance"].items() if k != "table"})
    print("Compliance:", s["compliance"])
    print("Night orders/user:", s["outcomes_itt"]["night_orders_per_user"])
    print("Night conversion:", s["outcomes_itt"]["night_conversion_rate"])
    print("Night var CM/user:", s["outcomes_itt"]["night_cm_var_per_user"])
    print("Day orders/user:", s["outcomes_itt"]["day_orders_per_user"])
