"""Phase 7: Zippto Night Owl Analytics — Interactive Streamlit Executive Dashboard (M5)."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.chatbot import answer_question
from src.dashboard_data import (
    get_filter_options,
    load_csv_report,
    load_json_report,
    query_filtered_kpis,
)

# ---------------------------------------------------------------------------
# Page Config & Executive Styling
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Zippto Night Owl Analytics",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

TEAL = "#0F766E"
INDIGO = "#4F46E5"
SLATE = "#334155"
CORAL = "#E11D48"
AMBER = "#D97706"

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.2rem; padding-bottom: 2rem; max-width: 1440px; }
    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(158px, 1fr));
        gap: 0.65rem;
        margin-bottom: 0.85rem;
    }
    .kpi-grid-3 {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
        gap: 0.75rem;
        margin-top: 0.5rem;
    }
    .kpi-grid-4 {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(215px, 1fr));
        gap: 0.75rem;
        margin-bottom: 0.85rem;
    }
    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 0.8rem 0.9rem;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        min-height: 102px;
        height: 100%;
    }
    .kpi-label {
        font-size: 0.73rem;
        font-weight: 600;
        color: #64748B;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        margin-bottom: 0.25rem;
        line-height: 1.25;
        word-break: normal;
    }
    .kpi-value {
        font-size: clamp(1.22rem, 1.45vw, 1.58rem);
        font-weight: 700;
        color: #0F172A;
        line-height: 1.15;
        white-space: nowrap;
    }
    .kpi-sub {
        font-size: 0.78rem;
        color: #475569;
        margin-top: 0.3rem;
        line-height: 1.3;
    }
    .kpi-sub.pos { color: #0F766E; font-weight: 600; }
    .kpi-sub.neg { color: #E11D48; font-weight: 600; }
    .kpi-ci {
        font-size: 0.72rem;
        color: #64748B;
        margin-top: 0.15rem;
        line-height: 1.25;
    }
    .badge {
        display: inline-block; padding: 0.22rem 0.62rem; border-radius: 999px;
        font-size: 0.74rem; font-weight: 600; margin: 0 0.35rem 0.45rem 0;
    }
    .badge-pass { background: #CCFBF1; color: #115E59; }
    .badge-warn { background: #FEF3C7; color: #92400E; }
    .badge-neg { background: #FFE4E6; color: #9F1239; }
    .callout {
        background: #FFFFFF; border-left: 4px solid #0F766E;
        border-top: 1px solid #E2E8F0; border-right: 1px solid #E2E8F0; border-bottom: 1px solid #E2E8F0;
        border-radius: 8px; padding: 0.85rem 1.1rem; margin: 0.55rem 0 0.95rem 0;
        font-size: 0.89rem; color: #1E293B; line-height: 1.45;
    }
    .callout-risk { border-left-color: #E11D48; background: #FFF1F2; border-color: #FECDD3; }
    .section-title { font-size: 1.02rem; font-weight: 700; color: #0F172A; margin: 1.0rem 0 0.45rem 0; }
    </style>
    """,
    unsafe_allow_html=True,
)


def kpi_card(label: str, value: str, sub: str = "", tone: str = "", ci: str = "") -> str:
    tone_cls = f" {tone}" if tone else ""
    ci_html = f'<div class="kpi-ci">{ci}</div>' if ci else ""
    return (
        f'<div class="kpi-card">'
        f'<div class="kpi-label">{label}</div>'
        f'<div class="kpi-value">{value}</div>'
        f'<div class="kpi-sub{tone_cls}">{sub}</div>'
        f"{ci_html}"
        f"</div>"
    )


def render_kpi_grid(cards: list[str], grid_cls: str = "kpi-grid") -> None:
    st.markdown(f'<div class="{grid_cls}">{"".join(cards)}</div>', unsafe_allow_html=True)


def style_fig(fig: go.Figure, height: int = 340, margin_l: int = 18, margin_r: int = 20) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=margin_l, r=margin_r, t=54, b=18),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color="#1E293B", size=12),
        # Left-aligned legend avoids overlap with Plotly's top-right modebar
        legend=dict(orientation="h", yanchor="bottom", y=1.04, xanchor="left", x=0),
        xaxis=dict(gridcolor="#E2E8F0", zerolinecolor="#CBD5E1"),
        yaxis=dict(gridcolor="#E2E8F0", zerolinecolor="#CBD5E1"),
    )
    return fig


def fmt_pval(p: float) -> str:
    return f"{p:.2e}" if p < 0.001 else f"{p:.4f}"


# ---------------------------------------------------------------------------
# Sidebar Navigation & Filters
# ---------------------------------------------------------------------------
opts = get_filter_options()

with st.sidebar:
    st.markdown("### 🦉 **Zippto Night Owl**")
    st.caption("Late-Night Delivery Analytics · W1–W16 IST")
    page = st.radio(
        "Navigate",
        [
            "Executive Overview",
            "Unit Economics",
            "Data Quality & Audit",
            "Experiment (A/B Test)",
            "12 Business Questions",
            "Customer Behavior",
            "Demand Forecast",
            "Ask the Data",
        ],
        label_visibility="collapsed",
    )
    st.divider()
    st.markdown("**Global Filters (Post-Launch)**")
    sel_cities = st.multiselect("City", opts["cities"], default=opts["cities"])
    sel_weeks = st.slider(
        "Week Range",
        min_value=opts["week_min"],
        max_value=opts["week_max"],
        value=(opts["week_min"], opts["week_max"]),
    )
    sel_exp = st.multiselect("Experiment Group", opts["exp_groups"], default=opts["exp_groups"])
    with st.expander("Hour Band (IST)", expanded=False):
        sel_bands = st.multiselect(
            "Select Hour Bands",
            opts["hour_bands"],
            default=opts["hour_bands"],
            label_visibility="collapsed",
        )
    st.caption(
        f"Active bands: **{len(sel_bands)}/{len(opts['hour_bands'])}** · "
        "Night = 00–04 IST · Launch = 28 Sep 2026"
    )


def _show_empty_state() -> None:
    st.warning("No orders match the current filter selection. Try expanding the city, hour band, week range, or experiment group filters.")


# ---------------------------------------------------------------------------
# Page 1: Executive Overview
# ---------------------------------------------------------------------------
if page == "Executive Overview":
    st.markdown("## Executive Overview")
    st.caption("Validated DuckDB metrics · Cleaned delivered orders since launch (28 Sep – 22 Nov 2026 IST)")

    if not sel_cities or not sel_bands or not sel_exp:
        _show_empty_state()
        st.stop()

    res = query_filtered_kpis(sel_cities, sel_bands, sel_weeks, sel_exp)
    if res["orders"] == 0:
        _show_empty_state()
        st.stop()

    k = res["kpis"]
    exp_sum = load_json_report("experiment/experiment_summary.json")
    cm_tone = "pos" if k["cm_per_order"] >= 0 else "neg"

    render_kpi_grid(
        [
            kpi_card("Delivered Orders", f"{int(k['orders']):,}", f"Night share: {k['night_share_pct']:.1f}%"),
            kpi_card("Net GMV", f"₹{k['net_gmv']/1e7:.2f} Cr", f"Gross ₹{k['gross_gmv']/1e7:.2f} Cr · Ref {k['refund_rate_pct']:.2f}%"),
            kpi_card("CM / Order", f"₹{k['cm_per_order']:,.2f}", f"Total: ₹{k['total_cm']/1e5:,.2f} L", cm_tone),
            kpi_card("On-Time Delivery", f"{k['on_time_pct']:.1f}%", "SLA: 15m night · 10m day"),
            kpi_card("AOV (Gross GMV)", f"₹{k['aov_gmv']:,.0f}", f"Fixed night: ₹{k['store_cost_total']/1e5:,.2f} L"),
        ]
    )

    st.markdown(
        '<div class="callout callout-risk"><strong>CFO Verdict (Headline):</strong> '
        "Night Owl is <strong>variable-margin positive (+₹48.71/order)</strong>, but fixed night store costs "
        "(₹2,300/store-night across 896 store-nights = ₹20.61L) pull net contribution margin to "
        "<strong>−₹21.52/order (−₹6.32L total)</strong>. <strong>Bengaluru (−₹1.77/order)</strong> is near breakeven (~45 vs 47 orders/store-night), "
        "while <strong>Hyderabad (−₹52.14)</strong> and <strong>Gurugram (−₹50.65)</strong> drive 84% of losses. "
        "<strong>Do NOT roll out blanket free delivery</strong>: its +14.85% order lift decays to <strong>0.0% by Week 16</strong> while destroying <strong>₹12.48/user</strong> in variable margin.</div>",
        unsafe_allow_html=True,
    )

    col_l, col_r = st.columns([1.25, 1.0])
    with col_l:
        st.markdown('<div class="section-title">Weekly Order Volume by Daypart</div>', unsafe_allow_html=True)
        bw = res["by_week"]
        fig_wk = px.bar(
            bw,
            x="week_num",
            y="orders",
            color="daypart",
            barmode="stack",
            color_discrete_map={"Night (00-04)": INDIGO, "Day (04-24)": TEAL},
            labels={"week_num": "Week", "orders": "Delivered Orders", "daypart": "Daypart"},
        )
        fig_wk.update_xaxes(tickprefix="W", dtick=1)
        st.plotly_chart(style_fig(fig_wk, 330), use_container_width=True)

    with col_r:
        st.markdown('<div class="section-title">Filtered City CM / Order (₹)</div>', unsafe_allow_html=True)
        bc = res["by_city"].sort_values("cm_per_order", ascending=True)
        vals = bc["cm_per_order"].tolist()
        colors = [CORAL if v < 0 else TEAL for v in vals]
        min_v, max_v = min(vals), max(vals)
        span = max(abs(max_v - min_v), abs(max_v), abs(min_v), 20.0)
        x_lo = min(0.0, min_v) - (0.34 * span if min_v < 0 else 0.05 * span)
        x_hi = max(0.0, max_v) + (0.30 * span if max_v > 0 else 0.08 * span)

        fig_city = go.Figure(
            go.Bar(
                x=vals,
                y=bc["city"],
                orientation="h",
                marker_color=colors,
                text=[f"₹{v:,.2f}" for v in vals],
                textposition="outside",
                cliponaxis=False,
            )
        )
        fig_city.update_layout(
            xaxis=dict(title="CM per Order (INR)", range=[x_lo, x_hi], gridcolor="#E2E8F0", zerolinecolor="#94A3B8"),
            yaxis=dict(title=""),
        )
        st.plotly_chart(style_fig(fig_city, 330, margin_l=12, margin_r=28), use_container_width=True)

    st.caption(f"Store-night cost basis: {k['store_cost_note']}")

    lift = exp_sum["outcomes_itt"]["night_orders_per_user"]["pct_lift"]
    render_kpi_grid(
        [
            kpi_card("Night Repeat Rate (Q8)", "85.72%", "7,687 of 8,968 night buyers placed ≥2 orders", "pos"),
            kpi_card("Free-Delivery Lift (Q12)", f"+{lift:.2f}%", "W9: +36.6% → W16: −0.03% (novelty decay)", "neg"),
            kpi_card("Cleaning Impact (M1)", "−23,268 rows", "3,702 dupes · 900 test · 8,661 canc · 10,005 refunds linked"),
        ],
        grid_cls="kpi-grid-3",
    )


# ---------------------------------------------------------------------------
# Page 2: Unit Economics
# ---------------------------------------------------------------------------
elif page == "Unit Economics":
    st.markdown("## Unit Economics & Cost Reconciliation")
    st.caption("Post-launch contribution margin breakdown · Formula: 22% × (GMV − discount) + delivery fee − rider − ₹7 packaging − store cost")

    if not sel_cities or not sel_bands or not sel_exp:
        _show_empty_state()
        st.stop()

    res = query_filtered_kpis(sel_cities, sel_bands, sel_weeks, sel_exp)
    if res["orders"] == 0:
        _show_empty_state()
        st.stop()

    econ_daypart = load_csv_report("economics/unit_economics_by_daypart.csv")
    econ_city = load_csv_report("economics/unit_economics_night_by_city.csv")
    recon = load_csv_report("economics/store_night_reconciliation.csv").iloc[0]

    show_ref_adj = st.toggle("Show refund-margin-adjusted sensitivity (subtracts 22% margin lost on refunded GMV)", value=False)

    col1, col2 = st.columns(2)
    with col1:
        st.markdown('<div class="section-title">Per-Order CM Bridge — Night (00–04 IST, All Post-Launch)</div>', unsafe_allow_html=True)
        n_row = econ_daypart[econ_daypart["daypart"].str.startswith("Night")].iloc[0]
        cm_target = n_row["cm_per_order_refund_margin_adj"] if show_ref_adj else n_row["cm_per_order"]
        ref_drag = (n_row["cm_per_order_refund_margin_adj"] - n_row["cm_per_order"]) if show_ref_adj else 0.0
        measures = ["relative", "relative", "relative", "relative"]
        x_lbl = ["Net Revenue", "Rider Cost", "Packaging", "Store Fixed"]
        y_val = [n_row["net_rev_per_order"], -n_row["rider_cost_per_order"], -n_row["packaging_cost_per_order"], -n_row["night_store_cost_per_order"]]
        if show_ref_adj:
            x_lbl.append("Refund Drag")
            y_val.append(ref_drag)
            measures.append("relative")
        x_lbl.append("Net CM / Ord")
        y_val.append(cm_target)
        measures.append("total")

        fig_wf = go.Figure(
            go.Waterfall(
                orientation="v",
                measure=measures,
                x=x_lbl,
                y=y_val,
                text=[f"₹{v:+.1f}" if m == "relative" else f"₹{v:.2f}" for v, m in zip(y_val, measures)],
                textposition="outside",
                increasing=dict(marker=dict(color=TEAL)),
                decreasing=dict(marker=dict(color=CORAL)),
                totals=dict(marker=dict(color=SLATE)),
            )
        )
        fig_wf.update_yaxes(range=[min(-45, cm_target - 25), max(145, n_row["net_rev_per_order"] + 25)])
        st.plotly_chart(style_fig(fig_wf, 360), use_container_width=True)

    with col2:
        st.markdown('<div class="section-title">Night CM / Order by City × Week (Filtered)</div>', unsafe_allow_html=True)
        cw = res["city_week_night"]
        if not cw.empty:
            piv = cw.pivot(index="city", columns="week_num", values="cm_per_night_order")
            fig_hm = px.imshow(
                piv,
                color_continuous_scale="RdYlGn",
                color_continuous_midpoint=0,
                text_auto=".0f",
                aspect="auto",
                labels=dict(x="Week", y="City", color="CM/Ord (₹)"),
            )
            fig_hm.update_xaxes(tickprefix="W")
            st.plotly_chart(style_fig(fig_hm, 360), use_container_width=True)
        else:
            st.info("Select `Night (00-04)` in the Hour Band filter to view the Night City × Week heatmap.")

    col3, col4 = st.columns([1.25, 1])
    with col3:
        st.markdown('<div class="section-title">Unit Economics by Hour Band (Filtered)</div>', unsafe_allow_html=True)
        bh = res["by_hour_band"]
        fig_hb = go.Figure()
        fig_hb.add_trace(go.Bar(x=bh["hour_band"], y=bh["cm_per_order"], name="CM / Order (₹)", marker_color=[CORAL if v < 0 else TEAL for v in bh["cm_per_order"]]))
        fig_hb.add_trace(go.Scatter(x=bh["hour_band"], y=bh["aov_gmv"], name="AOV (₹)", yaxis="y2", mode="lines+markers", line=dict(color=INDIGO, width=2.5)))
        fig_hb.update_layout(
            yaxis=dict(title="CM / Order (₹)", gridcolor="#E2E8F0"),
            yaxis2=dict(title="AOV (₹)", overlaying="y", side="right", showgrid=False),
        )
        st.plotly_chart(style_fig(fig_hb, 330), use_container_width=True)

    with col4:
        st.markdown('<div class="section-title">Fixed Store-Night Reconciliation (All Post-Launch)</div>', unsafe_allow_html=True)
        st.markdown(
            f"""
            <div class="callout">
            <strong>Calendar Coverage:</strong> 16 night-enabled stores × 56 nights = <strong>{int(recon['total_store_nights']):,} store-nights</strong><br>
            <strong>Active Store-Nights (&gt;0 orders):</strong> {int(recon['active_store_nights']):,} → ₹{recon['allocated_active_store_cost']:,.2f}<br>
            <strong>Zero-Order Store-Nights (=0 orders):</strong> {int(recon['zero_order_store_nights']):,} → ₹{recon['unallocated_zero_order_store_cost']:,.2f}<br>
            <strong>Total Fixed Night Store Cost:</strong> ₹{recon['total_fixed_night_store_cost']:,.2f} (Reconciliation Diff: ₹0.00)
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="callout"><strong>Breakeven Benchmark:</strong> '
            'At <strong>+₹48.71</strong> variable CM/order and <strong>₹2,300/store-night</strong> fixed cost, '
            'each night-enabled store needs <strong>47.2 orders/night</strong> to break even.</div>',
            unsafe_allow_html=True,
        )

    # Full-width city table (no clipping!)
    st.markdown('<div class="section-title">Night Unit Economics by City (All Post-Launch)</div>', unsafe_allow_html=True)
    city_disp = econ_city[[
        "city", "orders", "store_nights", "aov_gmv", "net_rev_per_order",
        "night_store_cost_per_order", "total_cm", "cm_per_order",
        "cm_per_order_refund_margin_adj", "on_time_pct", "refund_rate_pct",
    ]].copy()
    st.dataframe(
        city_disp,
        use_container_width=True,
        hide_index=True,
        column_config={
            "city": "City",
            "orders": st.column_config.NumberColumn("Orders", format="%d"),
            "store_nights": st.column_config.NumberColumn("Store-Nights", format="%d"),
            "aov_gmv": st.column_config.NumberColumn("AOV (₹)", format="₹%.2f"),
            "net_rev_per_order": st.column_config.NumberColumn("Net Rev/Ord", format="₹%.2f"),
            "night_store_cost_per_order": st.column_config.NumberColumn("Store Cost/Ord", format="₹%.2f"),
            "total_cm": st.column_config.NumberColumn("Total CM", format="₹%,.2f"),
            "cm_per_order": st.column_config.NumberColumn("CM/Ord", format="₹%.2f"),
            "cm_per_order_refund_margin_adj": st.column_config.NumberColumn("CM/Ord (Ref-Adj)", format="₹%.2f"),
            "on_time_pct": st.column_config.NumberColumn("On-Time %", format="%.2f%%"),
            "refund_rate_pct": st.column_config.NumberColumn("Refund %", format="%.2f%%"),
        },
    )

    st.markdown('<div class="section-title">Night Store Utilization Drill-Down (Filtered City & Week)</div>', unsafe_allow_html=True)
    sd = res["store_drill"].copy()
    sd["breakeven_gap"] = (sd["avg_orders_per_night"] - 47.2).round(2)
    sd["gross_gmv"] = sd["gross_gmv"].round(2)
    sd["net_gmv"] = sd["net_gmv"].round(2)
    st.dataframe(
        sd,
        use_container_width=True,
        hide_index=True,
        column_config={
            "store_id": "Store",
            "city": "City",
            "store_nights": st.column_config.NumberColumn("Nights", format="%d"),
            "night_orders": st.column_config.NumberColumn("Orders", format="%d"),
            "avg_orders_per_night": st.column_config.NumberColumn("Avg/Night", format="%.2f"),
            "breakeven_gap": st.column_config.NumberColumn("vs 47.2 BE", format="%+.2f"),
            "zero_order_nights": st.column_config.NumberColumn("Zero Nights", format="%d"),
            "fixed_cost": st.column_config.NumberColumn("Fixed Cost", format="₹%,.0f"),
            "gross_gmv": st.column_config.NumberColumn("Gross GMV", format="₹%,.2f"),
            "net_gmv": st.column_config.NumberColumn("Net GMV", format="₹%,.2f"),
        },
    )


# ---------------------------------------------------------------------------
# Page 3: Data Quality & Audit
# ---------------------------------------------------------------------------
elif page == "Data Quality & Audit":
    st.markdown("## Data Quality & Cleaning Audit (M1)")
    st.caption("Raw files remain untouched in `data/raw/`. Every cleaning rule is unit-tested and auditable.")

    audit = load_json_report("cleaning/cleaning_audit.json")
    s = audit["summary"]
    exp_raw = load_json_report("exploration/exploration_summary.json")["findings"]

    render_kpi_grid(
        [
            kpi_card("Raw Transaction Rows", f"{s['raw_rows']:,}", "9 input files verified"),
            kpi_card("Semantic Duplicates", f"{s['total_duplicates_removed']:,}", "1,133 exact + 2,569 post-norm", "neg"),
            kpi_card("UTC → IST Rows Fixed", f"{s['raw_utc_rows']:,}", f"{s['night_class_changed_by_tz']:,} night · {s['launch_class_changed_by_tz']} launch flips", "neg"),
            kpi_card("Valid Linked Refunds", f"{s['valid_linked_refunds']:,}", "0 direct match → 100% via -R strip", "pos"),
        ],
        grid_cls="kpi-grid-4",
    )

    col_l, col_r = st.columns([1.2, 1])
    with col_l:
        st.markdown('<div class="section-title">Row Cleaning Funnel</div>', unsafe_allow_html=True)
        funnel_df = pd.DataFrame(
            {
                "Stage": [
                    "1. Raw rows",
                    "2. After semantic dedup",
                    "3. After test removal",
                    "4. Delivered orders only",
                ],
                "Rows": [s["raw_rows"], s["rows_after_dedup"], s["rows_after_dedup_and_test_removal"], s["delivered_orders"]],
            }
        )
        fig_fun = go.Figure(
            go.Funnel(
                y=funnel_df["Stage"],
                x=funnel_df["Rows"],
                textinfo="value+percent initial",
                marker=dict(color=[SLATE, INDIGO, AMBER, TEAL]),
            )
        )
        st.plotly_chart(style_fig(fig_fun, 340), use_container_width=True)

    with col_r:
        st.markdown('<div class="section-title">Why Naive `df.drop_duplicates()` Fails</div>', unsafe_allow_html=True)
        dup_df = pd.DataFrame(
            {
                "Category": ["Exact Raw Dupes", "Revealed After Norm"],
                "Count": [s["exact_raw_duplicates"], s["additional_duplicates_after_normalization"]],
            }
        )
        fig_dup = px.bar(dup_df, x="Category", y="Count", text="Count", color="Category", color_discrete_sequence=[AMBER, CORAL])
        fig_dup.update_traces(textposition="outside")
        fig_dup.update_yaxes(range=[0, 3100])
        fig_dup.update_layout(showlegend=False)
        st.plotly_chart(style_fig(fig_dup, 340), use_container_width=True)

    st.markdown('<div class="section-title">Complete Step-by-Step Audit Log</div>', unsafe_allow_html=True)
    steps_df = pd.DataFrame(audit["steps"])
    st.dataframe(
        steps_df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "step": st.column_config.TextColumn("Step", width="medium"),
            "description": st.column_config.TextColumn("Description", width="large"),
            "rows_before": st.column_config.NumberColumn("Before", format="%d", width="small"),
            "rows_removed": st.column_config.NumberColumn("Removed", format="%d", width="small"),
            "rows_after": st.column_config.NumberColumn("After", format="%d", width="small"),
        },
    )

    st.markdown('<div class="section-title">Raw City Spelling Variations Normalized (102,359 rows)</div>', unsafe_allow_html=True)
    city_raw_df = pd.DataFrame(list(exp_raw["city_raw_counts"].items()), columns=["Raw City String", "Row Count"]).sort_values("Row Count", ascending=False)
    st.dataframe(
        city_raw_df,
        use_container_width=True,
        hide_index=True,
        column_config={"Row Count": st.column_config.NumberColumn("Row Count", format="%d")},
    )


# ---------------------------------------------------------------------------
# Page 4: Experiment (A/B Test)
# ---------------------------------------------------------------------------
elif page == "Experiment (A/B Test)":
    st.markdown("## Free-Delivery Experiment — Intention-to-Treat Analysis (M4)")
    st.caption("All 42,000 assigned users (`21,098` `free_delivery` vs `20,902` `control`, assigned 28 Sep 2026)")

    exp = load_json_report("experiment/experiment_summary.json")
    city_eff = load_csv_report("experiment/city_treatment_effects.csv")
    wk_nov = load_csv_report("experiment/weekly_novelty_effects.csv")

    srm = exp["srm"]
    cb = exp["city_balance"]
    comp = exp["compliance"]
    st.markdown(
        f'<span class="badge badge-pass">SRM PASS (p={srm["p_value"]:.3f})</span>'
        f'<span class="badge badge-pass">City Balance PASS (p={cb["p_value"]:.3f})</span>'
        f'<span class="badge badge-pass">Compliance: {comp["free_delivery_zero_fee_pct"]:.0f}% vs {comp["control_zero_fee_pct"]:.0f}%</span>'
        f'<span class="badge badge-neg">NOVELTY DECAY TO 0% BY W16</span>',
        unsafe_allow_html=True,
    )

    o_ord = exp["outcomes_itt"]["night_orders_per_user"]
    o_conv = exp["outcomes_itt"]["night_conversion_rate"]
    o_cm = exp["outcomes_itt"]["night_cm_var_per_user"]
    o_day = exp["outcomes_itt"]["day_orders_per_user"]

    render_kpi_grid(
        [
            kpi_card(
                "Night Orders / User",
                f"{o_ord['pct_lift']:+.2f}%",
                f"{o_ord['mean_treat']:.4f} vs {o_ord['mean_ctrl']:.4f} (p={fmt_pval(o_ord['p_value'])})",
                "pos",
                f"95% CI diff: [{o_ord['ci_low']:+.4f}, {o_ord['ci_high']:+.4f}]",
            ),
            kpi_card(
                "Night Conversion %",
                f"{o_conv['diff']*100:+.2f} pp",
                f"{o_conv['rate_treat']*100:.2f}% vs {o_conv['rate_ctrl']*100:.2f}% (p={fmt_pval(o_conv['p_value'])} NS)",
                "",
                f"95% CI diff: [{o_conv['ci_low']*100:+.2f}, {o_conv['ci_high']*100:+.2f}] pp",
            ),
            kpi_card(
                "Night Var CM / User",
                f"₹{o_cm['diff']:+.2f}",
                f"{o_cm['pct_lift']:+.1f}% vs control (p={fmt_pval(o_cm['p_value'])})",
                "neg",
                f"95% CI diff: [₹{o_cm['ci_low']:+.2f}, ₹{o_cm['ci_high']:+.2f}]",
            ),
            kpi_card(
                "Day Orders / User",
                f"{o_day['pct_lift']:+.2f}%",
                f"No cannibalization (p={fmt_pval(o_day['p_value'])} NS)",
                "",
                f"95% CI diff: [{o_day['ci_low']:+.4f}, {o_day['ci_high']:+.4f}]",
            ),
        ],
        grid_cls="kpi-grid-4",
    )

    col_l, col_r = st.columns([1.25, 1])
    with col_l:
        st.markdown('<div class="section-title">Weekly Novelty Decay — Lift % with 95% CI (W9–W16)</div>', unsafe_allow_html=True)
        err_hi = ((wk_nov["ci_high"] - wk_nov["diff"]) / wk_nov["ctrl_orders_per_user"] * 100.0).tolist()
        err_lo = ((wk_nov["diff"] - wk_nov["ci_low"]) / wk_nov["ctrl_orders_per_user"] * 100.0).tolist()
        fig_nov = go.Figure()
        fig_nov.add_trace(
            go.Bar(
                x=[f"W{int(w)}" for w in wk_nov["week_num"]],
                y=wk_nov["pct_lift"],
                error_y=dict(type="data", symmetric=False, array=err_hi, arrayminus=err_lo, color="#334155", thickness=1.4, width=4),
                marker_color=[TEAL if p < 0.05 and v > 0 else "#94A3B8" for p, v in zip(wk_nov["p_value"], wk_nov["pct_lift"])],
                name="Order Lift % (95% CI)",
            )
        )
        # Place percentage labels just above the upper CI whisker so they never collide with error bars
        fig_nov.add_trace(
            go.Scatter(
                x=[f"W{int(w)}" for w in wk_nov["week_num"]],
                y=[v + e + 2.2 for v, e in zip(wk_nov["pct_lift"], err_hi)],
                mode="text",
                text=[f"{v:+.1f}%" for v in wk_nov["pct_lift"]],
                textposition="top center",
                textfont=dict(size=11, color="#0F172A"),
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig_nov.add_hline(y=0, line_dash="dash", line_color=CORAL)
        fig_nov.update_layout(yaxis=dict(title="Lift vs Control (%)", range=[-14, 58]), showlegend=False)
        st.plotly_chart(style_fig(fig_nov, 360), use_container_width=True)

    with col_r:
        st.markdown('<div class="section-title">City Order Lift % & Variable CM Impact</div>', unsafe_allow_html=True)
        fig_ce = go.Figure()
        fig_ce.add_trace(go.Bar(x=city_eff["city"], y=city_eff["lift_pct"], name="Order Lift (%)", marker_color=INDIGO))
        fig_ce.add_trace(go.Bar(x=city_eff["city"], y=city_eff["cm_var_diff_per_user"], name="Var CM Diff/User (₹)", marker_color=CORAL))
        fig_ce.update_layout(barmode="group")
        st.plotly_chart(style_fig(fig_ce, 360), use_container_width=True)

    st.markdown(
        '<div class="callout callout-risk"><strong>Key Experiment Recommendation:</strong> '
        "Free delivery drives repeat frequency among existing night buyers during launch weeks (+36.6% in W9), "
        "not new buyer conversion (p = 0.377). By Week 16 the lift evaporates to <strong>−0.03% (p = 0.994)</strong> "
        "while subsidizing <strong>−₹2.17/user/week</strong>. Replace blanket free delivery with a minimum-order threshold (e.g., ₹600+) or targeted reactivation.</div>",
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-title">Weekly ITT Table (with 95% CI & Variable CM Impact)</div>', unsafe_allow_html=True)
    wk_disp = wk_nov.copy()
    wk_disp["week_num"] = wk_disp["week_num"].apply(lambda w: f"W{int(w)}")
    wk_disp["ci_95_diff"] = wk_disp.apply(lambda r: f"[{r['ci_low']:+.4f}, {r['ci_high']:+.4f}]", axis=1)
    wk_disp["p_value_fmt"] = wk_disp["p_value"].apply(fmt_pval)
    wk_disp = wk_disp[["week_num", "ctrl_orders_per_user", "treat_orders_per_user", "diff", "ci_95_diff", "pct_lift", "p_value_fmt", "cm_var_diff_per_user"]]
    st.dataframe(
        wk_disp,
        use_container_width=True,
        hide_index=True,
        column_config={
            "week_num": "Week",
            "ctrl_orders_per_user": st.column_config.NumberColumn("Control", format="%.4f"),
            "treat_orders_per_user": st.column_config.NumberColumn("Free Del.", format="%.4f"),
            "diff": st.column_config.NumberColumn("Diff", format="%+.4f"),
            "ci_95_diff": "95% CI (Diff)",
            "pct_lift": st.column_config.NumberColumn("Lift %", format="%+.2f%%"),
            "p_value_fmt": "p-value",
            "cm_var_diff_per_user": st.column_config.NumberColumn("Var CM Δ/User", format="₹%+.2f"),
        },
    )


# ---------------------------------------------------------------------------
# Page 5: 12 Business Questions
# ---------------------------------------------------------------------------
elif page == "12 Business Questions":
    st.markdown("## All 12 Business Questions (M3)")
    st.caption("Executable DuckDB SQL answers independently validated against Pandas (12/12 PASS).")

    qs = load_json_report("questions/answers_table.json")
    q_df = load_csv_report("questions/answers_table.csv")

    search = st.text_input("Filter questions by keyword", placeholder="e.g. refund, margin, city, UTC, experiment...")
    filtered_qs = [q for q in qs if not search or search.lower() in q["question"].lower() or search.lower() in q["exact_answer"].lower()]

    st.download_button(
        "Download Complete Answer Table (CSV)",
        data=q_df.to_csv(index=False).encode("utf-8"),
        file_name="zippto_12_business_questions.csv",
        mime="text/csv",
    )

    if not filtered_qs:
        st.info("No questions match your search keyword.")
    for item in filtered_qs:
        with st.expander(f"Q{item['question_number']}: {item['question']}  —  **{item['exact_answer']}**", expanded=(item["question_number"] in (6, 7, 12))):
            st.markdown(f"**Exact Answer:** {item['exact_answer']}")
            st.markdown(f"**Explanation:** {item['calculation_explanation']}")
            st.markdown('<span class="badge badge-pass">Pandas Validation: PASS</span>', unsafe_allow_html=True)
            st.code(item["sql_query"], language="sql")


# ---------------------------------------------------------------------------
# Page 6: Customer Behavior (Bonus)
# ---------------------------------------------------------------------------
elif page == "Customer Behavior":
    st.markdown("## Customer Behavior: Night vs Daytime Ordering (Bonus)")
    st.caption("Difference-in-differences check testing whether night buyers also order more during the day.")

    beh = load_json_report("behavior/customer_behavior_summary.json")
    segs = load_csv_report("behavior/customer_day_night_segments.csv")

    render_kpi_grid(
        [
            kpi_card(
                "Pre-Launch Day Orders",
                f"{beh['pre_day_orders']['night_users_mean']:.2f} vs {beh['pre_day_orders']['non_night_users_mean']:.2f}",
                f"p = {beh['pre_day_orders']['p_value']:.3f} (NS)",
            ),
            kpi_card(
                "Post-Launch Day Orders",
                f"{beh['post_day_orders']['night_users_mean']:.2f} vs {beh['post_day_orders']['non_night_users_mean']:.2f}",
                f"p = {beh['post_day_orders']['p_value']:.3f} (NS)",
            ),
            kpi_card(
                "DiD Δ Day Orders",
                f"{beh['did_day_order_delta']['diff']:+.4f}",
                f"p = {beh['did_day_order_delta']['p_value']:.3f} (no halo claim)",
                "",
                f"95% CI: [{beh['did_day_order_delta']['ci_low']:+.4f}, {beh['did_day_order_delta']['ci_high']:+.4f}]",
            ),
        ],
        grid_cls="kpi-grid-3",
    )

    fig_seg = go.Figure()
    fig_seg.add_trace(go.Bar(x=segs["night_segment"], y=segs["pre_day_orders_mean"], name="Pre-Launch (W1–W8)", marker_color=SLATE))
    fig_seg.add_trace(go.Bar(x=segs["night_segment"], y=segs["post_day_orders_mean"], name="Post-Launch (W9–W16)", marker_color=TEAL))
    fig_seg.update_layout(barmode="group", yaxis_title="Avg Day Orders / User")
    st.plotly_chart(style_fig(fig_seg, 350), use_container_width=True)

    st.markdown(
        '<div class="callout"><strong>Disciplined Conclusion:</strong> There is <strong>no statistically significant evidence</strong> '
        "that night ordering drives higher daytime order frequency (DiD Δ = −0.053 orders/user, p = 0.089; randomized experiment day Δ = +0.039, p = 0.125). "
        'Night Owl therefore cannot be justified on an unsupported "daytime halo" narrative.</div>',
        unsafe_allow_html=True,
    )
    st.dataframe(
        segs,
        use_container_width=True,
        hide_index=True,
        column_config={
            "night_segment": "Night Segment",
            "users": st.column_config.NumberColumn("Users", format="%d"),
            "pre_day_orders_mean": st.column_config.NumberColumn("Pre Day", format="%.3f"),
            "post_day_orders_mean": st.column_config.NumberColumn("Post Day", format="%.3f"),
            "day_delta_mean": st.column_config.NumberColumn("Δ Day", format="%+.3f"),
            "pre_day_gmv_mean": st.column_config.NumberColumn("Pre GMV", format="₹%,.0f"),
            "post_day_gmv_mean": st.column_config.NumberColumn("Post GMV", format="₹%,.0f"),
            "post_night_orders_mean": st.column_config.NumberColumn("Avg Night", format="%.2f"),
        },
    )


# ---------------------------------------------------------------------------
# Page 7: Demand Forecast (Bonus)
# ---------------------------------------------------------------------------
elif page == "Demand Forecast":
    st.markdown("## 4-Week Daily Night Demand Forecast (Bonus)")
    st.caption("Chronological 14-day holdout backtest comparing Seasonal Naive (7-day) vs Holt-Winters ETS (damped, seasonal=7).")

    fc_sum = load_json_report("forecast/forecast_summary.json")
    fc_df = load_csv_report("forecast/daily_night_forecast.csv")
    fc_df["date"] = pd.to_datetime(fc_df["date"])

    scope = st.selectbox("Select Forecast Scope", ["All Cities"] + opts["cities"])
    sub = fc_df[fc_df["city"] == scope]
    hist = sub[sub["series_type"] == "history"]
    fut = sub[sub["series_type"] == "forecast"]

    if scope == "All Cities":
        bt = fc_sum["all_cities_backtest"]
        tot28 = fc_sum["all_cities_forecast_28d_total"]
        avg_d = fc_sum["all_cities_forecast_daily_avg"]
    else:
        bt = fc_sum["city_backtests"][scope]
        tot28 = bt["forecast_28d_total"]
        avg_d = bt["forecast_daily_avg"]

    win_key = "ets" if "ETS" in bt["winner"] else "seasonal_naive"
    render_kpi_grid(
        [
            kpi_card("28-Day Forecast Total", f"{tot28:,.0f}", f"{fc_sum['forecast_start']} → {fc_sum['forecast_end']}"),
            kpi_card("Forecast Daily Avg", f"{avg_d:,.1f}", "Night orders / day"),
            kpi_card("Selected Model", "ETS" if "ETS" in bt["winner"] else "Seasonal Naive", bt["winner"], "pos"),
            kpi_card("Backtest MAPE", f"{bt[win_key]['mape_pct']:.2f}%", f"RMSE {bt[win_key]['rmse']:.2f} · MAE {bt[win_key]['mae']:.2f}"),
        ],
        grid_cls="kpi-grid-4",
    )

    fig_fc = go.Figure()
    fig_fc.add_trace(go.Scatter(x=hist["date"], y=hist["actual"], name="Actual History", line=dict(color=SLATE, width=2)))
    fig_fc.add_trace(go.Scatter(x=fut["date"], y=fut["ci_high"], line=dict(width=0), showlegend=False, hoverinfo="skip"))
    fig_fc.add_trace(go.Scatter(x=fut["date"], y=fut["ci_low"], fill="tonexty", fillcolor="rgba(15,118,110,0.15)", line=dict(width=0), name="95% Interval"))
    fig_fc.add_trace(go.Scatter(x=fut["date"], y=fut["forecast"], name="Selected Forecast", line=dict(color=TEAL, width=2.5)))
    fig_fc.add_trace(go.Scatter(x=fut["date"], y=fut["naive_forecast"], name="Seasonal Naive Baseline", line=dict(color=AMBER, width=1.5, dash="dot")))
    st.plotly_chart(style_fig(fig_fc, 390), use_container_width=True)

    rows = [
        {
            "Scope": "All Cities",
            "Naive RMSE": fc_sum["all_cities_backtest"]["seasonal_naive"]["rmse"],
            "Naive MAPE %": fc_sum["all_cities_backtest"]["seasonal_naive"]["mape_pct"],
            "ETS RMSE": fc_sum["all_cities_backtest"]["ets"]["rmse"],
            "ETS MAPE %": fc_sum["all_cities_backtest"]["ets"]["mape_pct"],
            "Selected Model": fc_sum["all_cities_backtest"]["winner"],
            "28d Total": fc_sum["all_cities_forecast_28d_total"],
        }
    ]
    for city, info in fc_sum["city_backtests"].items():
        rows.append(
            {
                "Scope": city,
                "Naive RMSE": info["seasonal_naive"]["rmse"],
                "Naive MAPE %": info["seasonal_naive"]["mape_pct"],
                "ETS RMSE": info["ets"]["rmse"],
                "ETS MAPE %": info["ets"]["mape_pct"],
                "Selected Model": info["winner"],
                "28d Total": info["forecast_28d_total"],
            }
        )
    st.dataframe(
        pd.DataFrame(rows),
        use_container_width=True,
        hide_index=True,
        column_config={
            "Naive RMSE": st.column_config.NumberColumn("Naive RMSE", format="%.2f"),
            "Naive MAPE %": st.column_config.NumberColumn("Naive MAPE", format="%.2f%%"),
            "ETS RMSE": st.column_config.NumberColumn("ETS RMSE", format="%.2f"),
            "ETS MAPE %": st.column_config.NumberColumn("ETS MAPE", format="%.2f%%"),
            "28d Total": st.column_config.NumberColumn("28d Total", format="%d"),
        },
    )


# ---------------------------------------------------------------------------
# Page 8: Ask the Data (Bonus Chatbot)
# ---------------------------------------------------------------------------
elif page == "Ask the Data":
    st.markdown("## Ask the Data (Validated Read-Only SQL)")
    st.caption("Ask business questions in plain English. Optional `OPENAI_API_KEY` env var enables LLM SQL generation; otherwise uses the built-in deterministic SQL intent engine.")

    suggestions = [
        "What is the net GMV by city since launch?",
        "Which city has the worst night profit margin?",
        "How did the free delivery experiment perform?",
        "What is the night repeat rate?",
        "Show weekly night orders and margin trend",
        "Which stores have the highest night utilization?",
        "What is the refund rate night vs day?",
        "What promo codes were used most?",
    ]
    # 2-column layout keeps every prompt label fully readable with no ellipsis truncation
    c_left, c_right = st.columns(2)
    clicked_q = None
    for idx, q in enumerate(suggestions):
        target_col = c_left if idx % 2 == 0 else c_right
        if target_col.button(q, key=f"sug_{idx}", use_container_width=True):
            clicked_q = q

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    user_q = st.chat_input("Ask a question about Zippto Night Owl data...")
    active_q = clicked_q or user_q

    if active_q:
        res = answer_question(active_q)
        st.session_state.chat_history.append({"question": active_q, "result": res})

    for msg in reversed(st.session_state.chat_history):
        st.markdown(f"**Question:** {msg['question']}")
        r = msg["result"]
        if r["supported"]:
            st.markdown(f'<span class="badge badge-pass">Engine: {r["engine"]}</span>', unsafe_allow_html=True)
            st.write(r["explanation"])
            df_out = r["data"].copy()
            # Friendly column config for wide/numeric columns so rightmost values never clip
            col_cfg = {}
            for col in df_out.columns:
                if pd.api.types.is_float_dtype(df_out[col]):
                    df_out[col] = df_out[col].round(4)
                    col_cfg[col] = st.column_config.NumberColumn(col.replace("_", " ").title(), width="small")
                else:
                    col_cfg[col] = st.column_config.Column(col.replace("_", " ").title(), width="small")
            st.dataframe(df_out, use_container_width=True, hide_index=True, column_config=col_cfg)
            with st.expander("View Executed Read-Only SQL"):
                st.code(r["sql"], language="sql")
        else:
            st.warning(r["explanation"])
        st.divider()
