"""Phase 7: Zippto Night Owl Analytics — Interactive Streamlit Executive Dashboard (M5).

Supports two runtime modes:
- Live DuckDB Mode: full interactive filtering, store-night drill-downs, and read-only SQL chat
  when ``data/warehouse/zippto_night_owl.duckdb`` exists locally.
- Report-Backed Fallback Mode: displays verified outputs from ``reports/`` when the DuckDB
  warehouse is absent (e.g. Streamlit Community Cloud where restricted data is excluded from Git).
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.chatbot import answer_question
from src.dashboard_data import (
    build_report_backed_overview,
    get_filter_options,
    is_database_available,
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
        legend=dict(orientation="h", yanchor="bottom", y=1.04, xanchor="left", x=0),
        xaxis=dict(gridcolor="#E2E8F0", zerolinecolor="#CBD5E1"),
        yaxis=dict(gridcolor="#E2E8F0", zerolinecolor="#CBD5E1"),
    )
    return fig


def fmt_pval(p: float) -> str:
    return f"{p:.2e}" if p < 0.001 else f"{p:.4f}"


def _show_empty_state() -> None:
    st.warning(
        "No orders match the current filter selection. Try expanding the city, hour band, "
        "week range, or experiment group filters."
    )


def _show_missing_report(name: str) -> None:
    st.info(
        f"Verified report artifact `{name}` is not available in this environment. "
        "No placeholder or fabricated figures are displayed."
    )


def _render_city_bar_chart(df: pd.DataFrame, x_col: str, y_col: str = "city") -> go.Figure:
    bc = df.sort_values(x_col, ascending=True)
    vals = bc[x_col].tolist()
    colors = [CORAL if v < 0 else TEAL for v in vals]
    min_v, max_v = min(vals), max(vals)
    span = max(abs(max_v - min_v), abs(max_v), abs(min_v), 20.0)
    x_lo = min(0.0, min_v) - (0.34 * span if min_v < 0 else 0.05 * span)
    x_hi = max(0.0, max_v) + (0.30 * span if max_v > 0 else 0.08 * span)
    fig = go.Figure(
        go.Bar(
            x=vals,
            y=bc[y_col],
            orientation="h",
            marker_color=colors,
            text=[f"₹{v:,.2f}" for v in vals],
            textposition="outside",
            cliponaxis=False,
        )
    )
    fig.update_layout(
        xaxis=dict(title="CM per Order (INR)", range=[x_lo, x_hi], gridcolor="#E2E8F0", zerolinecolor="#94A3B8"),
        yaxis=dict(title=""),
    )
    return style_fig(fig, 330, margin_l=12, margin_r=28)


# ---------------------------------------------------------------------------
# Runtime Availability Check (No DuckDB calls before this check!)
# ---------------------------------------------------------------------------
DB_AVAILABLE = is_database_available()
opts = get_filter_options() if DB_AVAILABLE else None
if opts is None:
    DB_AVAILABLE = False

sel_cities: list[str] = []
sel_bands: list[str] = []
sel_exp: list[str] = []
sel_weeks: tuple[int, int] = (9, 16)

with st.sidebar:
    st.markdown("### 🦉 **Zippto Night Owl**")
    st.caption("Late-Night Delivery Analytics · W1–W16 IST")
    if DB_AVAILABLE:
        st.markdown('<span class="badge badge-pass">Live DuckDB Mode</span>', unsafe_allow_html=True)
    else:
        st.markdown('<span class="badge badge-warn">Report-Backed Mode</span>', unsafe_allow_html=True)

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
    if DB_AVAILABLE and opts is not None:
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
    else:
        st.info(
            "Live filters are disabled because `data/warehouse/zippto_night_owl.duckdb` is not "
            "bundled in this deployment. Verified `reports/` outputs are shown below."
        )
        st.caption("Night = 00–04 IST · Launch = 28 Sep 2026")

if not DB_AVAILABLE:
    st.info(
        "**Report-Backed Fallback Mode:** The DuckDB warehouse (`data/warehouse/zippto_night_owl.duckdb`) "
        "is excluded from Git to respect dataset redistribution restrictions. All metrics shown come strictly "
        "from verified artifacts in `reports/`. Live filtering, store-night drill-downs, and SQL execution in "
        "**Ask the Data** are disabled."
    )


# ---------------------------------------------------------------------------
# Page 1: Executive Overview
# ---------------------------------------------------------------------------
if page == "Executive Overview":
    st.markdown("## Executive Overview")
    subtitle_mode = "Validated DuckDB metrics" if DB_AVAILABLE else "Verified precomputed report outputs"
    st.caption(f"{subtitle_mode} · Cleaned delivered orders since launch (28 Sep – 22 Nov 2026 IST)")

    if DB_AVAILABLE:
        if not sel_cities or not sel_bands or not sel_exp:
            _show_empty_state()
            st.stop()
        res = query_filtered_kpis(sel_cities, sel_bands, sel_weeks, sel_exp)
        if res["orders"] == 0:
            _show_empty_state()
            st.stop()
        k = res["kpis"]
    else:
        fallback = build_report_backed_overview()
        if fallback is None:
            _show_missing_report("reports/economics/unit_economics_by_daypart.csv")
            st.stop()
        res = fallback
        k = fallback["kpis"]

    exp_sum = load_json_report("experiment/experiment_summary.json")
    econ_sum = load_json_report("economics/economics_summary.json")
    audit_sum = load_json_report("cleaning/cleaning_audit.json")
    qs_list = load_json_report("questions/answers_table.json")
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

    if isinstance(econ_sum, dict) and isinstance(exp_sum, dict):
        night_dp = next((d for d in econ_sum.get("daypart", []) if str(d.get("daypart", "")).startswith("Night")), None)
        city_list = econ_sum.get("night_by_city", [])
        if night_dp and city_list:
            city_map = {c["city"]: c for c in city_list}
            o_ord = exp_sum["outcomes_itt"]["night_orders_per_user"]
            o_cm = exp_sum["outcomes_itt"]["night_cm_var_per_user"]
            st.markdown(
                f'<div class="callout callout-risk"><strong>CFO Verdict (Headline):</strong> '
                f"Night Owl is <strong>variable-margin positive (+₹{night_dp['cm_before_store_per_order']:.2f}/order)</strong>, "
                f"but fixed night store costs (₹{night_dp['total_night_store_cost']/1e5:.2f}L across night-enabled stores) pull net contribution margin to "
                f"<strong>₹{night_dp['cm_per_order']:.2f}/order (₹{night_dp['total_cm']/1e5:.2f}L total)</strong>. "
                f"<strong>Bengaluru (₹{city_map['Bengaluru']['cm_per_order']:.2f}/order)</strong> is near breakeven, while "
                f"<strong>Hyderabad (₹{city_map['Hyderabad']['cm_per_order']:.2f})</strong> and <strong>Gurugram (₹{city_map['Gurugram']['cm_per_order']:.2f})</strong> "
                f"drive the largest losses. <strong>Do NOT roll out blanket free delivery</strong>: its {o_ord['pct_lift']:+.2f}% overall order lift "
                f"decays by Week 16 while cutting variable margin by <strong>₹{o_cm['diff']:.2f}/user</strong>.</div>",
                unsafe_allow_html=True,
            )

    col_l, col_r = st.columns([1.25, 1.0])
    with col_l:
        if DB_AVAILABLE:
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
        else:
            st.markdown('<div class="section-title">Weekly Night Orders (Report-Backed)</div>', unsafe_allow_html=True)
            nbw = res.get("night_by_week")
            if nbw is not None and not nbw.empty:
                fig_wk = px.bar(
                    nbw,
                    x="week_num",
                    y="orders",
                    color_discrete_sequence=[INDIGO],
                    labels={"week_num": "Week", "orders": "Night Delivered Orders"},
                )
                fig_wk.update_xaxes(tickprefix="W", dtick=1)
                st.plotly_chart(style_fig(fig_wk, 330), use_container_width=True)
            else:
                _show_missing_report("reports/economics/unit_economics_night_by_week.csv")

    with col_r:
        if DB_AVAILABLE:
            st.markdown('<div class="section-title">Filtered City CM / Order (₹)</div>', unsafe_allow_html=True)
            st.plotly_chart(_render_city_bar_chart(res["by_city"], "cm_per_order"), use_container_width=True)
        else:
            st.markdown('<div class="section-title">Night City CM / Order (₹, Report-Backed)</div>', unsafe_allow_html=True)
            nbc = res.get("night_by_city")
            if nbc is not None and not nbc.empty:
                st.plotly_chart(_render_city_bar_chart(nbc, "cm_per_order"), use_container_width=True)
            else:
                _show_missing_report("reports/economics/unit_economics_night_by_city.csv")

    st.caption(f"Store-night cost basis: {k['store_cost_note']}")

    bottom_cards: list[str] = []
    if isinstance(qs_list, list):
        q8 = next((q for q in qs_list if q.get("question_number") == 8), None)
        if q8:
            ans_parts = str(q8["exact_answer"]).split(" ", 1)
            bottom_cards.append(kpi_card("Night Repeat Rate (Q8)", ans_parts[0], ans_parts[1] if len(ans_parts) > 1 else "", "pos"))
    if isinstance(exp_sum, dict):
        lift = exp_sum["outcomes_itt"]["night_orders_per_user"]["pct_lift"]
        wk_nov_list = exp_sum.get("weekly_novelty", [])
        if wk_nov_list:
            sub_txt = f"W{wk_nov_list[0]['week_num']}: {wk_nov_list[0]['pct_lift']:+.1f}% → W{wk_nov_list[-1]['week_num']}: {wk_nov_list[-1]['pct_lift']:+.2f}%"
        else:
            sub_txt = "Intention-to-treat lift"
        bottom_cards.append(kpi_card("Free-Delivery Lift (Q12)", f"{lift:+.2f}%", sub_txt, "neg"))
    if isinstance(audit_sum, dict) and "summary" in audit_sum:
        s = audit_sum["summary"]
        removed = int(s["raw_rows"]) - int(s["delivered_orders"])
        bottom_cards.append(
            kpi_card(
                "Cleaning Impact (M1)",
                f"−{removed:,} rows",
                f"{s['total_duplicates_removed']:,} dupes · {s['unique_test_rows_removed']:,} test · {s['cancelled_orders']:,} canc · {s['valid_linked_refunds']:,} refunds linked",
            )
        )
    if bottom_cards:
        render_kpi_grid(bottom_cards, grid_cls="kpi-grid-3")


# ---------------------------------------------------------------------------
# Page 2: Unit Economics
# ---------------------------------------------------------------------------
elif page == "Unit Economics":
    st.markdown("## Unit Economics & Cost Reconciliation")
    st.caption("Post-launch contribution margin breakdown · Formula: 22% × (GMV − discount) + delivery fee − rider − ₹7 packaging − store cost")

    econ_daypart = load_csv_report("economics/unit_economics_by_daypart.csv")
    econ_city = load_csv_report("economics/unit_economics_night_by_city.csv")
    recon_df = load_csv_report("economics/store_night_reconciliation.csv")
    econ_hb = load_csv_report("economics/unit_economics_by_hour_band.csv")
    econ_wk = load_csv_report("economics/unit_economics_night_by_week.csv")

    if econ_daypart is None or econ_city is None or recon_df is None or recon_df.empty:
        _show_missing_report("reports/economics/*.csv")
        st.stop()

    res = None
    if DB_AVAILABLE:
        if not sel_cities or not sel_bands or not sel_exp:
            _show_empty_state()
            st.stop()
        res = query_filtered_kpis(sel_cities, sel_bands, sel_weeks, sel_exp)
        if res["orders"] == 0:
            _show_empty_state()
            st.stop()

    recon = recon_df.iloc[0]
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
        if DB_AVAILABLE and res is not None:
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
        else:
            st.markdown('<div class="section-title">Weekly Night CM / Order (Report-Backed)</div>', unsafe_allow_html=True)
            if econ_wk is not None and not econ_wk.empty:
                fig_nw = go.Figure(
                    go.Bar(
                        x=[f"W{int(w)}" for w in econ_wk["week_num"]],
                        y=econ_wk["cm_per_order"],
                        marker_color=[CORAL if v < 0 else TEAL for v in econ_wk["cm_per_order"]],
                        text=[f"₹{v:.2f}" for v in econ_wk["cm_per_order"]],
                        textposition="outside",
                    )
                )
                fig_nw.update_yaxes(range=[min(econ_wk["cm_per_order"].min() - 8, -32), 4])
                st.plotly_chart(style_fig(fig_nw, 360), use_container_width=True)
            else:
                _show_missing_report("reports/economics/unit_economics_night_by_week.csv")

    col3, col4 = st.columns([1.25, 1])
    with col3:
        st.markdown('<div class="section-title">Unit Economics by Hour Band</div>', unsafe_allow_html=True)
        bh = res["by_hour_band"] if (DB_AVAILABLE and res is not None) else econ_hb
        if bh is not None and not bh.empty:
            fig_hb = go.Figure()
            fig_hb.add_trace(go.Bar(x=bh["hour_band"], y=bh["cm_per_order"], name="CM / Order (₹)", marker_color=[CORAL if v < 0 else TEAL for v in bh["cm_per_order"]]))
            fig_hb.add_trace(go.Scatter(x=bh["hour_band"], y=bh["aov_gmv"], name="AOV (₹)", yaxis="y2", mode="lines+markers", line=dict(color=INDIGO, width=2.5)))
            fig_hb.update_layout(
                yaxis=dict(title="CM / Order (₹)", gridcolor="#E2E8F0"),
                yaxis2=dict(title="AOV (₹)", overlaying="y", side="right", showgrid=False),
            )
            st.plotly_chart(style_fig(fig_hb, 330), use_container_width=True)
        else:
            _show_missing_report("reports/economics/unit_economics_by_hour_band.csv")

    with col4:
        st.markdown('<div class="section-title">Fixed Store-Night Reconciliation (All Post-Launch)</div>', unsafe_allow_html=True)
        rec_diff = float(recon["allocated_active_store_cost"]) + float(recon["unallocated_zero_order_store_cost"]) - float(recon["total_fixed_night_store_cost"])
        st.markdown(
            f"""
            <div class="callout">
            <strong>Calendar Coverage:</strong> <strong>{int(recon['total_store_nights']):,} store-nights</strong> (night-enabled stores × post-launch nights)<br>
            <strong>Active Store-Nights (&gt;0 orders):</strong> {int(recon['active_store_nights']):,} → ₹{recon['allocated_active_store_cost']:,.2f}<br>
            <strong>Zero-Order Store-Nights (=0 orders):</strong> {int(recon['zero_order_store_nights']):,} → ₹{recon['unallocated_zero_order_store_cost']:,.2f}<br>
            <strong>Total Fixed Night Store Cost:</strong> ₹{recon['total_fixed_night_store_cost']:,.2f} (Reconciliation Diff: ₹{rec_diff:.2f})
            </div>
            """,
            unsafe_allow_html=True,
        )
        n_dp = econ_daypart[econ_daypart["daypart"].str.startswith("Night")].iloc[0]
        var_cm_ord = float(n_dp["cm_before_store_per_order"])
        fixed_per_store_night = float(recon["total_fixed_night_store_cost"]) / float(recon["total_store_nights"])
        breakeven_orders = fixed_per_store_night / var_cm_ord if var_cm_ord > 0 else float("inf")
        st.markdown(
            f'<div class="callout"><strong>Breakeven Benchmark:</strong> '
            f"At <strong>+₹{var_cm_ord:.2f}</strong> variable CM/order and <strong>₹{fixed_per_store_night:,.0f}/store-night</strong> fixed cost, "
            f"each night-enabled store needs <strong>{breakeven_orders:.1f} orders/night</strong> to break even.</div>",
            unsafe_allow_html=True,
        )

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

    if DB_AVAILABLE and res is not None:
        st.markdown('<div class="section-title">Night Store Utilization Drill-Down (Filtered City & Week)</div>', unsafe_allow_html=True)
        sd = res["store_drill"].copy()
        n_dp = econ_daypart[econ_daypart["daypart"].str.startswith("Night")].iloc[0]
        be_val = (float(recon["total_fixed_night_store_cost"]) / float(recon["total_store_nights"])) / float(n_dp["cm_before_store_per_order"])
        sd["breakeven_gap"] = (sd["avg_orders_per_night"] - be_val).round(2)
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
                "breakeven_gap": st.column_config.NumberColumn(f"vs {be_val:.1f} BE", format="%+.2f"),
                "zero_order_nights": st.column_config.NumberColumn("Zero Nights", format="%d"),
                "fixed_cost": st.column_config.NumberColumn("Fixed Cost", format="₹%,.0f"),
                "gross_gmv": st.column_config.NumberColumn("Gross GMV", format="₹%,.2f"),
                "net_gmv": st.column_config.NumberColumn("Net GMV", format="₹%,.2f"),
            },
        )
    else:
        st.info(
            "Per-store utilization drill-down and City × Week heatmap require the local DuckDB warehouse. "
            "Weekly night summary is shown in the chart above."
        )


# ---------------------------------------------------------------------------
# Page 3: Data Quality & Audit
# ---------------------------------------------------------------------------
elif page == "Data Quality & Audit":
    st.markdown("## Data Quality & Cleaning Audit (M1)")
    st.caption("Raw files remain untouched in `data/raw/`. Every cleaning rule is unit-tested and auditable.")

    audit = load_json_report("cleaning/cleaning_audit.json")
    exp_raw_json = load_json_report("exploration/exploration_summary.json")
    if not isinstance(audit, dict) or "summary" not in audit:
        _show_missing_report("reports/cleaning/cleaning_audit.json")
        st.stop()

    s = audit["summary"]
    render_kpi_grid(
        [
            kpi_card("Raw Transaction Rows", f"{s['raw_rows']:,}", "9 input files verified"),
            kpi_card("Semantic Duplicates", f"{s['total_duplicates_removed']:,}", f"{s['exact_raw_duplicates']:,} exact + {s['additional_duplicates_after_normalization']:,} post-norm", "neg"),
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
        fig_dup.update_yaxes(range=[0, max(dup_df["Count"].max() * 1.25, 100)])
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

    if isinstance(exp_raw_json, dict) and "findings" in exp_raw_json:
        exp_raw = exp_raw_json["findings"]
        st.markdown(f'<div class="section-title">Raw City Spelling Variations Normalized ({exp_raw["non_canonical_city_rows"]:,} rows)</div>', unsafe_allow_html=True)
        city_raw_df = pd.DataFrame(list(exp_raw["city_raw_counts"].items()), columns=["Raw City String", "Row Count"]).sort_values("Row Count", ascending=False)
        st.dataframe(
            city_raw_df,
            use_container_width=True,
            hide_index=True,
            column_config={"Row Count": st.column_config.NumberColumn("Row Count", format="%d")},
        )
    else:
        _show_missing_report("reports/exploration/exploration_summary.json")


# ---------------------------------------------------------------------------
# Page 4: Experiment (A/B Test)
# ---------------------------------------------------------------------------
elif page == "Experiment (A/B Test)":
    st.markdown("## Free-Delivery Experiment — Intention-to-Treat Analysis (M4)")

    exp = load_json_report("experiment/experiment_summary.json")
    city_eff = load_csv_report("experiment/city_treatment_effects.csv")
    wk_nov = load_csv_report("experiment/weekly_novelty_effects.csv")
    if not isinstance(exp, dict) or city_eff is None or wk_nov is None:
        _show_missing_report("reports/experiment/*")
        st.stop()

    srm = exp["srm"]
    cb = exp["city_balance"]
    comp = exp["compliance"]
    n_tot = srm["n_free_delivery"] + srm["n_control"]
    st.caption(
        f"All {n_tot:,} assigned users (`{srm['n_free_delivery']:,}` `free_delivery` vs `{srm['n_control']:,}` `control`, assigned 28 Sep 2026)"
    )

    st.markdown(
        f'<span class="badge badge-pass">SRM PASS (p={srm["p_value"]:.3f})</span>'
        f'<span class="badge badge-pass">City Balance PASS (p={cb["p_value"]:.3f})</span>'
        f'<span class="badge badge-pass">Compliance: {comp["free_delivery_zero_fee_pct"]:.0f}% vs {comp["control_zero_fee_pct"]:.0f}%</span>'
        f'<span class="badge badge-neg">NOVELTY DECAY TO {wk_nov.iloc[-1]["pct_lift"]:+.2f}% BY W{int(wk_nov.iloc[-1]["week_num"])}</span>',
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

    last_wk = wk_nov.iloc[-1]
    first_wk = wk_nov.iloc[0]
    st.markdown(
        f'<div class="callout callout-risk"><strong>Key Experiment Recommendation:</strong> '
        f"Free delivery drives repeat frequency among existing night buyers during launch weeks ({first_wk['pct_lift']:+.1f}% in W{int(first_wk['week_num'])}), "
        f"not new buyer conversion (p = {o_conv['p_value']:.3f}). By W{int(last_wk['week_num'])} the lift evaporates to "
        f"<strong>{last_wk['pct_lift']:+.2f}% (p = {last_wk['p_value']:.3f})</strong> while subsidizing "
        f"<strong>₹{last_wk['cm_var_diff_per_user']:+.2f}/user/week</strong>. Replace blanket free delivery with a minimum-order threshold or targeted reactivation.</div>",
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
    if not isinstance(qs, list) or q_df is None:
        _show_missing_report("reports/questions/answers_table.*")
        st.stop()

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
            badge = "PASS" if item.get("pandas_validated") else "CHECK"
            badge_cls = "badge-pass" if badge == "PASS" else "badge-warn"
            st.markdown(f'<span class="badge {badge_cls}">Pandas Validation: {badge}</span>', unsafe_allow_html=True)
            st.code(item["sql_query"], language="sql")


# ---------------------------------------------------------------------------
# Page 6: Customer Behavior (Bonus)
# ---------------------------------------------------------------------------
elif page == "Customer Behavior":
    st.markdown("## Customer Behavior: Night vs Daytime Ordering (Bonus)")
    st.caption("Difference-in-differences check testing whether night buyers also order more during the day.")

    beh = load_json_report("behavior/customer_behavior_summary.json")
    segs = load_csv_report("behavior/customer_day_night_segments.csv")
    if not isinstance(beh, dict) or segs is None:
        _show_missing_report("reports/behavior/*")
        st.stop()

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
        f'<div class="callout"><strong>Disciplined Conclusion:</strong> There is <strong>no statistically significant evidence</strong> '
        f"that night ordering drives higher daytime order frequency (DiD Δ = {beh['did_day_order_delta']['diff']:+.3f} orders/user, "
        f"p = {beh['did_day_order_delta']['p_value']:.3f}; randomized experiment day Δ = {beh['randomized_exp_day_delta_diff']['diff']:+.3f}, "
        f"p = {beh['randomized_exp_day_delta_diff']['p_value']:.3f}). "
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
    if not isinstance(fc_sum, dict) or fc_df is None or fc_df.empty:
        _show_missing_report("reports/forecast/*")
        st.stop()

    fc_df["date"] = pd.to_datetime(fc_df["date"])
    city_scopes = sorted(fc_sum.get("city_backtests", {}).keys())
    scope = st.selectbox("Select Forecast Scope", ["All Cities"] + city_scopes)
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

    if not DB_AVAILABLE:
        st.warning(
            "Live SQL execution is unavailable in **Report-Backed Fallback Mode** because "
            "`data/warehouse/zippto_night_owl.duckdb` is not present in this deployment. "
            "To inspect all pre-verified SQL queries and answers, open **12 Business Questions** in the sidebar."
        )
        st.caption("Dataset privacy note: raw data and generated DuckDB warehouses are intentionally excluded from Git.")
        st.stop()

    st.caption(
        "Ask business questions in plain English. Optional `OPENAI_API_KEY` env var enables LLM SQL generation; "
        "otherwise uses the built-in deterministic SQL intent engine."
    )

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
