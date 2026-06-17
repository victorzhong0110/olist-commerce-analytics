"""Dashboard data layer (stages 3 + 6) — pure query functions, no streamlit import.

Kept separate from the Streamlit view so the queries are unit-testable headlessly.
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "olist.duckdb"


def _con():
    return duckdb.connect(str(DB), read_only=True)


def kpis() -> dict:
    con = _con()
    o = con.execute("""
        WITH d AS (SELECT order_id FROM orders WHERE order_status='delivered'),
        ov AS (SELECT oi.order_id, SUM(oi.price) g FROM order_items oi JOIN d USING(order_id) GROUP BY 1)
        SELECT count(*), SUM(g), AVG(g) FROM ov
    """).fetchone()
    late = con.execute("""SELECT
        100.0*SUM(CASE WHEN order_delivered_customer_date>order_estimated_delivery_date THEN 1 ELSE 0 END)/count(*),
        AVG(date_diff('day',order_purchase_timestamp,order_delivered_customer_date))
        FROM orders WHERE order_status='delivered' AND order_delivered_customer_date IS NOT NULL
          AND order_estimated_delivery_date IS NOT NULL""").fetchone()
    repeat = con.execute("""WITH co AS (SELECT c.customer_unique_id u, count(DISTINCT o.order_id) n
        FROM orders o JOIN customers c USING(customer_id) WHERE o.order_status='delivered' GROUP BY 1)
        SELECT 100.0*SUM(CASE WHEN n>1 THEN 1 ELSE 0 END)/count(*) FROM co""").fetchone()[0]
    con.close()
    return {"orders": o[0], "gmv": o[1], "aov": o[2],
            "late_pct": late[0], "avg_delivery_days": late[1], "repeat_pct": repeat}


def monthly_gmv() -> pd.DataFrame:
    con = _con()
    df = con.execute("""SELECT strftime(o.order_purchase_timestamp,'%Y-%m') AS month,
        count(DISTINCT oi.order_id) AS n_orders, SUM(oi.price) AS gmv
        FROM order_items oi JOIN orders o USING(order_id)
        WHERE o.order_status='delivered' GROUP BY 1 ORDER BY 1""").fetchdf()
    con.close()
    return df


def category_gmv(top: int = 15) -> pd.DataFrame:
    con = _con()
    df = con.execute(f"""SELECT
        COALESCE(t.product_category_name_english, p.product_category_name, 'unknown') AS category,
        SUM(oi.price) AS gmv
        FROM order_items oi JOIN orders o USING(order_id)
        JOIN products p USING(product_id)
        LEFT JOIN category_translation t ON t.product_category_name = p.product_category_name
        WHERE o.order_status='delivered' GROUP BY 1 ORDER BY gmv DESC LIMIT {top}""").fetchdf()
    con.close()
    return df


def delivery_by_state() -> pd.DataFrame:
    con = _con()
    df = con.execute("""SELECT c.customer_state AS state, count(*) AS n_orders,
        ROUND(100.0*SUM(CASE WHEN o.order_delivered_customer_date>o.order_estimated_delivery_date THEN 1 ELSE 0 END)/count(*),1) AS late_pct,
        ROUND(AVG(date_diff('day',o.order_purchase_timestamp,o.order_delivered_customer_date)),1) AS avg_days
        FROM orders o JOIN customers c USING(customer_id)
        WHERE o.order_status='delivered' AND o.order_delivered_customer_date IS NOT NULL
          AND o.order_estimated_delivery_date IS NOT NULL
        GROUP BY 1 ORDER BY n_orders DESC""").fetchdf()
    con.close()
    return df


def cohort_retention(max_k: int = 11) -> pd.DataFrame:
    """Stage 3 — monthly acquisition cohorts, % active k months later (delivered orders)."""
    con = _con()
    df = con.execute(f"""
      WITH cust_orders AS (
        SELECT c.customer_unique_id cust, date_trunc('month',o.order_purchase_timestamp) m
        FROM orders o JOIN customers c USING(customer_id) WHERE o.order_status='delivered'),
      firsts AS (SELECT cust, min(m) cohort_month FROM cust_orders GROUP BY cust),
      activity AS (SELECT f.cohort_month, date_diff('month',f.cohort_month,co.m) k, co.cust
        FROM cust_orders co JOIN firsts f USING(cust)),
      sz AS (SELECT cohort_month, count(DISTINCT cust) size FROM firsts GROUP BY cohort_month)
      SELECT strftime(a.cohort_month,'%Y-%m') AS cohort, a.k AS k,
             ROUND(100.0*count(DISTINCT a.cust)/sz.size,2) AS retention_pct
      FROM activity a JOIN sz USING(cohort_month)
      WHERE a.k BETWEEN 0 AND {max_k}
      GROUP BY a.cohort_month, a.k, sz.size ORDER BY cohort, a.k""").fetchdf()
    con.close()
    return df


def causal_summary() -> dict:
    """Stage 4 results, read from the artifact written by src/causal_psm.py."""
    p = ROOT / "reports" / "causal_results.json"
    return json.loads(p.read_text()) if p.exists() else {}
