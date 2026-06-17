"""Stage 2 — data quality validation.

Run: pytest tests/ -v
Proves the fields the causal study depends on are clean: primary keys unique,
referential integrity holds, review scores in range, delivery timestamps logical.
"""
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "olist.duckdb"


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect(str(DB), read_only=True)
    yield c
    c.close()


def scalar(con, sql: str):
    return con.execute(sql).fetchone()[0]


EXPECTED_ROWS = {
    "orders": 99441, "order_items": 112650, "order_payments": 103886,
    "order_reviews": 99224, "customers": 99441, "products": 32951,
    "sellers": 3095, "geolocation": 1000163, "category_translation": 71,
}


@pytest.mark.parametrize("table,n", list(EXPECTED_ROWS.items()))
def test_row_counts(con, table, n):
    assert scalar(con, f"SELECT count(*) FROM {table}") == n


@pytest.mark.parametrize("table,col", [
    ("orders", "order_id"), ("customers", "customer_id"),
    ("products", "product_id"), ("sellers", "seller_id"),
])
def test_primary_key_unique(con, table, col):
    assert scalar(con, f"SELECT count(*) - count(DISTINCT {col}) FROM {table}") == 0


def test_review_id_duplication_small_known_caveat(con):
    """Olist data caveat: review_id is NOT a true primary key — some reviews map to
    multiple orders (plus a few exact dups). The causal frame aggregates reviews per
    order (AVG), so this does not bias stage 4. Assert the duplicate rate stays small."""
    dups = scalar(con, "SELECT count(*) - count(DISTINCT review_id) FROM order_reviews")
    total = scalar(con, "SELECT count(*) FROM order_reviews")
    assert dups / total < 0.02  # observed ~0.8%


def test_review_score_range(con):
    assert scalar(con, "SELECT count(*) FROM order_reviews WHERE review_score NOT BETWEEN 1 AND 5") == 0


def test_order_status_known_values(con):
    assert scalar(con, """SELECT count(*) FROM orders WHERE order_status NOT IN
        ('delivered','shipped','canceled','unavailable','invoiced','processing','created','approved')""") == 0


@pytest.mark.parametrize("child,col,parent,pcol", [
    ("order_items", "order_id", "orders", "order_id"),
    ("order_items", "product_id", "products", "product_id"),
    ("order_items", "seller_id", "sellers", "seller_id"),
    ("order_reviews", "order_id", "orders", "order_id"),
    ("order_payments", "order_id", "orders", "order_id"),
])
def test_referential_integrity(con, child, col, parent, pcol):
    orphans = scalar(con, f"""SELECT count(*) FROM {child} ch
        LEFT JOIN {parent} p ON ch.{col} = p.{pcol} WHERE p.{pcol} IS NULL""")
    assert orphans == 0


def test_delivered_after_purchase(con):
    assert scalar(con, """SELECT count(*) FROM orders WHERE order_status='delivered'
        AND order_delivered_customer_date IS NOT NULL
        AND order_delivered_customer_date < order_purchase_timestamp""") == 0


def test_estimated_after_purchase(con):
    assert scalar(con, """SELECT count(*) FROM orders
        WHERE order_estimated_delivery_date < CAST(order_purchase_timestamp AS DATE)""") == 0


def test_delivered_orders_mostly_have_delivery_date(con):
    """Known data caveat: a handful of 'delivered' orders lack a delivery timestamp.
    Assert it's a negligible fraction (these are dropped from the causal frame)."""
    missing = scalar(con, """SELECT count(*) FROM orders
        WHERE order_status='delivered' AND order_delivered_customer_date IS NULL""")
    total = scalar(con, "SELECT count(*) FROM orders WHERE order_status='delivered'")
    assert missing / total < 0.001
