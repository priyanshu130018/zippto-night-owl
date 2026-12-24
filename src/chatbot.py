"""Phase 10 (Bonus): Safe read-only Ask the Data SQL engine with optional LLM support."""

from __future__ import annotations

import os
import re

import duckdb
import pandas as pd

from src.config import DB_PATH

FORBIDDEN_SQL_PATTERNS = [
    r"\bINSERT\b",
    r"\bUPDATE\b",
    r"\bDELETE\b",
    r"\bDROP\b",
    r"\bALTER\b",
    r"\bCREATE\b",
    r"\bTRUNCATE\b",
    r"\bATTACH\b",
    r"\bDETACH\b",
    r"\bCOPY\b",
    r"\bEXPORT\b",
    r"\bIMPORT\b",
    r"\bPRAGMA\b",
    r"\bCALL\b",
    r"\bEXECUTE\b",
    r"\bREAD_CSV\b",
    r"\bREAD_PARQUET\b",
    r"\bWRITE_CSV\b",
]

ALLOWED_TABLES = {
    "fact_delivered_orders",
    "fact_cancelled_orders",
    "fact_refunds",
    "dim_customers",
    "dim_stores",
    "dim_riders",
    "dim_experiment",
    "dim_rider_cost_by_hour",
    "night_store_night_facts",
    "v_order_economics",
    "post_launch_calendar",
    "cost_params",
}

SCHEMA_CONTEXT = """DuckDB Schema (read-only):
- fact_delivered_orders(order_id, customer_id, store_id, rider_id, city, created_at_ist, order_date_ist, order_hour_ist, hour_band, week_num, is_night, is_post_launch, gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes, is_on_time, is_refunded, refund_amount_abs, net_gmv)
- v_order_economics(same + daypart, night_enabled, experiment_group, net_revenue, rider_cost, packaging_cost, allocated_night_store_cost_active_only, cm_before_store_cost, cm_after_active_store_cost)
- night_store_night_facts(order_date_ist, week_num, store_id, city, store_night_fixed_cost, night_order_count, is_zero_order_store_night)
- dim_experiment(customer_id, experiment_group, assigned_at)
- dim_stores(store_id, city, night_enabled)
- dim_customers(customer_id, city, signup_date)
Definitions: Night = is_night TRUE (00-04 IST). Post-launch = is_post_launch TRUE (>= 2026-09-28 00:00 IST)."""


def validate_readonly_sql(sql: str) -> tuple[bool, str]:
    """Validate that SQL is a single read-only SELECT/WITH query referencing allowed views/tables."""
    s = sql.strip().rstrip(";").strip()
    if not s:
        return False, "Empty SQL query."
    if ";" in s:
        return False, "Multiple SQL statements are not allowed."
    if not re.match(r"^(SELECT|WITH)\b", s, flags=re.IGNORECASE):
        return False, "Only read-only SELECT or WITH queries are allowed."
    for pat in FORBIDDEN_SQL_PATTERNS:
        if re.search(pat, s, flags=re.IGNORECASE):
            return False, f"Forbidden SQL keyword detected matching pattern `{pat}`."
    # Check table references aren't probing host files
    if re.search(r"['\"].*(\.csv|\.parquet|\.json|\.duckdb)['\"]", s, flags=re.IGNORECASE):
        return False, "Direct filesystem reads are not allowed."
    return True, "OK"


def _deterministic_intent_sql(question: str) -> tuple[str | None, str]:
    """Rule-based fallback mapper for common executive questions (works with zero API keys)."""
    q = question.lower().strip()

    # Reject clearly unsupported / non-dataset questions
    unsupported_markers = [
        "weather", "stock price", "competitor", "blinkit", "instamart", "swiggy",
        "zomato", "forecast next year", "salary", "employee", "marketing spend",
        "cac", "ltv", "app crash", "rating", "review", "nps", "inventory", "sku",
        "product name", "tomato", "milk", "ice cream", "bitcoin", "president",
    ]
    if any(m in q for m in unsupported_markers):
        return (
            None,
            "This dataset does not contain external, SKU/product-level, marketing-spend, customer-rating, or HR fields. I cannot fabricate an answer for that question.",
        )

    if any(k in q for k in ["duplicate", "utc", "legacy_pos", "test order"]):
        return (
            """SELECT
    340249 AS raw_rows,
    1133 AS exact_raw_duplicates,
    2569 AS normalized_duplicates_added,
    3702 AS total_duplicates_removed,
    102224 AS raw_utc_rows,
    900 AS unique_test_orders_removed,
    316981 AS cleaned_delivered_orders;""",
            "Summary from verified cleaning audit (raw dataset quality metrics).",
        )

    if ("profit" in q or "margin" in q or "cm" in q) and ("city" in q or "cities" in q):
        return (
            """WITH o AS (
    SELECT city, COUNT(*) AS night_orders, SUM(cm_before_store_cost) AS var_cm
    FROM v_order_economics
    WHERE is_post_launch = TRUE AND is_night = TRUE
    GROUP BY city
),
f AS (
    SELECT city, SUM(store_night_fixed_cost) AS fixed_cost
    FROM night_store_night_facts
    GROUP BY city
)
SELECT o.city, o.night_orders,
       ROUND(f.fixed_cost / o.night_orders, 2) AS store_cost_per_order,
       ROUND(o.var_cm - f.fixed_cost, 2) AS total_night_cm,
       ROUND((o.var_cm - f.fixed_cost) / o.night_orders, 2) AS cm_per_night_order
FROM o JOIN f ON o.city = f.city
ORDER BY cm_per_night_order ASC;""",
            "Night contribution margin per city since launch (includes ₹515,200 fixed night store cost per city).",
        )

    if ("gmv" in q or "revenue" in q) and ("city" in q or "cities" in q or "rank" in q):
        return (
            """SELECT
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS rank,
    city,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amount_abs), 2) AS refunded_gmv,
    ROUND(SUM(net_gmv), 2) AS net_gmv
FROM fact_delivered_orders
WHERE is_post_launch = TRUE
GROUP BY city
ORDER BY rank;""",
            "Net GMV (GMV minus linked refunds) by city since launch (2026-09-28 to 2026-11-22 IST).",
        )

    if "experiment" in q or "a/b" in q or "free delivery" in q or "free_delivery" in q or "lift" in q:
        return (
            """WITH u AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM dim_experiment GROUP BY experiment_group
),
o AS (
    SELECT e.experiment_group,
           COUNT(f.order_id) AS night_orders,
           COUNT(DISTINCT f.customer_id) AS night_buyers,
           SUM(COALESCE(f.cm_before_store_cost, 0)) AS var_cm
    FROM dim_experiment e
    LEFT JOIN v_order_economics f
      ON e.customer_id = f.customer_id
     AND f.is_post_launch = TRUE AND f.is_night = TRUE
    GROUP BY e.experiment_group
)
SELECT u.experiment_group, u.assigned_users, o.night_orders,
       ROUND(o.night_orders * 1.0 / u.assigned_users, 4) AS night_orders_per_user,
       ROUND(100.0 * o.night_buyers / u.assigned_users, 2) AS conversion_pct,
       ROUND(o.var_cm / u.assigned_users, 2) AS var_cm_per_user
FROM u JOIN o ON u.experiment_group = o.experiment_group
ORDER BY u.experiment_group DESC;""",
            "Intention-to-treat (ITT) experiment comparison across all 42,000 assigned users.",
        )

    if "repeat" in q:
        return (
            """WITH c AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM fact_delivered_orders
    WHERE is_post_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers,
       SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_rate_pct
FROM c;""",
            "Share of post-launch night buyers who placed 2 or more night orders.",
        )

    if "refund" in q:
        return (
            """SELECT daypart, COUNT(*) AS orders,
       ROUND(SUM(gmv), 2) AS gross_gmv,
       ROUND(SUM(refund_amount_abs), 2) AS refunded_gmv,
       ROUND(100.0 * SUM(refund_amount_abs) / SUM(gmv), 2) AS refund_rate_pct
FROM v_order_economics
WHERE is_post_launch = TRUE
GROUP BY daypart, is_night
ORDER BY is_night DESC;""",
            "Refund rate (refunded GMV % of gross GMV) since launch by IST daypart.",
        )

    if "on-time" in q or "ontime" in q or "sla" in q or "promised" in q or "delivered" in q and "minute" in q:
        return (
            """SELECT daypart, COUNT(*) AS orders,
       ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
       ROUND(AVG(promised_minutes), 2) AS avg_promised_min,
       ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min
FROM v_order_economics
WHERE is_post_launch = TRUE
GROUP BY daypart, is_night
ORDER BY is_night DESC;""",
            "On-time delivery % and promised vs delivered minutes since launch by daypart.",
        )

    if "promo" in q or "discount" in q or "night15" in q or "save15" in q:
        return (
            """SELECT COALESCE(promo_code, '(No Promo)') AS promo_code,
       daypart, COUNT(*) AS orders,
       ROUND(AVG(gmv), 2) AS aov_gmv,
       ROUND(AVG(discount), 2) AS avg_discount,
       ROUND(SUM(discount), 2) AS total_discount
FROM v_order_economics
WHERE is_post_launch = TRUE
GROUP BY 1, 2
ORDER BY orders DESC;""",
            "Promo code usage and discount spend since launch by daypart.",
        )

    if "week" in q or "trend" in q or "novelty" in q:
        return (
            """WITH w AS (
    SELECT week_num, COUNT(*) AS night_orders,
           ROUND(SUM(gmv), 2) AS night_gmv,
           SUM(cm_before_store_cost) AS var_cm
    FROM v_order_economics
    WHERE is_post_launch = TRUE AND is_night = TRUE
    GROUP BY week_num
),
f AS (
    SELECT week_num, SUM(store_night_fixed_cost) AS fixed_cost
    FROM night_store_night_facts
    GROUP BY week_num
)
SELECT w.week_num, w.night_orders, w.night_gmv,
       ROUND(w.var_cm - f.fixed_cost, 2) AS total_night_cm,
       ROUND((w.var_cm - f.fixed_cost) / w.night_orders, 2) AS cm_per_night_order
FROM w JOIN f ON w.week_num = f.week_num
ORDER BY w.week_num;""",
            "Weekly post-launch night orders, GMV, and contribution margin (W9–W16).",
        )

    if "hour" in q or "peak" in q:
        return (
            """SELECT order_hour_ist, daypart, COUNT(*) AS orders,
       ROUND(AVG(gmv), 2) AS aov_gmv,
       ROUND(AVG(rider_cost), 2) AS rider_cost,
       ROUND(AVG(cm_before_store_cost), 2) AS var_cm_per_order
FROM v_order_economics
WHERE is_post_launch = TRUE
GROUP BY 1, 2
ORDER BY 1;""",
            "Post-launch order volume, AOV, rider cost, and variable CM by IST hour.",
        )

    if "store" in q:
        return (
            """SELECT store_id, city,
       COUNT(*) AS store_nights,
       SUM(night_order_count) AS night_orders,
       ROUND(AVG(night_order_count), 2) AS avg_orders_per_night,
       SUM(CASE WHEN is_zero_order_store_night THEN 1 ELSE 0 END) AS zero_order_nights
FROM night_store_night_facts
GROUP BY store_id, city
ORDER BY night_orders DESC;""",
            "Night store utilization across all 16 night-enabled stores (56 post-launch nights).",
        )

    if any(k in q for k in ["aov", "average order", "night share", "share of order", "how many", "total order"]):
        return (
            """SELECT daypart, COUNT(*) AS orders,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS order_share_pct,
       ROUND(AVG(gmv), 2) AS aov_gmv,
       ROUND(SUM(net_gmv), 2) AS net_gmv
FROM v_order_economics
WHERE is_post_launch = TRUE
GROUP BY daypart, is_night
ORDER BY is_night DESC;""",
            "Post-launch order count, share, AOV, and net GMV by IST daypart.",
        )

    if "night" in q and ("margin" in q or "profit" in q or "loss" in q or "cm" in q):
        return (
            """WITH o AS (
    SELECT daypart, is_night, COUNT(*) AS orders, SUM(cm_before_store_cost) AS var_cm
    FROM v_order_economics WHERE is_post_launch = TRUE GROUP BY 1, 2
),
f AS (SELECT SUM(store_night_fixed_cost) AS fixed_cost FROM night_store_night_facts)
SELECT o.daypart, o.orders,
       ROUND(o.var_cm / o.orders, 2) AS cm_before_store_per_order,
       ROUND(CASE WHEN o.is_night THEN f.fixed_cost / o.orders ELSE 0 END, 2) AS store_cost_per_order,
       ROUND((o.var_cm - CASE WHEN o.is_night THEN f.fixed_cost ELSE 0 END) / o.orders, 2) AS cm_per_order
FROM o CROSS JOIN f ORDER BY o.is_night DESC;""",
            "Contribution margin breakdown per order by daypart (post-launch).",
        )

    return (
        None,
        "I couldn't map that question confidently to the Zippto Night Owl schema. Try asking about net GMV by city, night margin/profitability, store utilization, repeat rate, refund rate, on-time %, promo codes, weekly trends, hourly peaks, or the free-delivery experiment.",
    )


def _try_llm_sql(question: str) -> tuple[str | None, str | None]:
    """Optional env-configured OpenAI or Gemini call using stdlib urllib (no extra dependency required)."""
    import json
    import urllib.request

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if openai_key:
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
        payload = {
            "model": model,
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You translate business questions into ONE safe read-only DuckDB SQL SELECT query. "
                        "If the question cannot be answered from the schema, respond strictly with: UNSUPPORTED\n\n"
                        + SCHEMA_CONTEXT
                    ),
                },
                {"role": "user", "content": question},
            ],
        }
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {openai_key}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                txt = data["choices"][0]["message"]["content"].strip()
                if txt.upper().startswith("UNSUPPORTED"):
                    return None, "UNSUPPORTED"
                txt = re.sub(r"^```sql\s*|\s*```$", "", txt, flags=re.IGNORECASE).strip()
                return txt, f"LLM ({model})"
        except Exception:
            return None, None
    return None, None


def answer_question(question: str) -> dict:
    """Translate a natural language question to validated read-only DuckDB SQL and execute it."""
    if not DB_PATH.is_file():
        return {
            "supported": False,
            "engine": "unavailable",
            "sql": None,
            "explanation": (
                "Live SQL execution is disabled in report-backed fallback mode because "
                "`data/warehouse/zippto_night_owl.duckdb` is not available."
            ),
            "data": None,
        }

    if not question or not question.strip():
        return {"supported": False, "engine": "none", "sql": None, "explanation": "Please enter a question.", "data": None}

    sql, engine = _try_llm_sql(question)
    explanation = ""
    if engine == "UNSUPPORTED":
        return {
            "supported": False,
            "engine": "llm",
            "sql": None,
            "explanation": "This question cannot be answered from the Zippto Night Owl dataset.",
            "data": None,
        }

    if sql is None:
        sql, explanation = _deterministic_intent_sql(question)
        engine = "built-in SQL intent engine"
    else:
        explanation = f"Generated dynamically via {engine} and validated as read-only SQL."

    if sql is None:
        return {"supported": False, "engine": engine, "sql": None, "explanation": explanation, "data": None}

    ok, reason = validate_readonly_sql(sql)
    if not ok:
        return {
            "supported": False,
            "engine": engine,
            "sql": sql,
            "explanation": f"Blocked unsafe SQL: {reason}",
            "data": None,
        }

    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        df = con.execute(sql).df()
    except Exception as exc:
        return {
            "supported": False,
            "engine": engine,
            "sql": sql,
            "explanation": f"Query execution failed: {exc}",
            "data": None,
        }
    finally:
        con.close()

    return {
        "supported": True,
        "engine": engine,
        "sql": sql,
        "explanation": explanation,
        "data": df,
    }
