"""Build a DuckDB database from the raw Olist CSVs (stage 0).

Loads each CSV into a cleanly-named table. Re-runnable: drops and recreates.
Run after src/data_download.py.
"""
from __future__ import annotations

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "olist.duckdb"

# raw csv filename -> clean table name
TABLES = {
    "olist_orders_dataset.csv": "orders",
    "olist_order_items_dataset.csv": "order_items",
    "olist_order_payments_dataset.csv": "order_payments",
    "olist_order_reviews_dataset.csv": "order_reviews",
    "olist_customers_dataset.csv": "customers",
    "olist_products_dataset.csv": "products",
    "olist_sellers_dataset.csv": "sellers",
    "olist_geolocation_dataset.csv": "geolocation",
    "product_category_name_translation.csv": "category_translation",
}


def main() -> int:
    if not RAW_DIR.exists():
        raise SystemExit(f"raw dir missing: {RAW_DIR} — run src/data_download.py first")

    con = duckdb.connect(str(DB_PATH))
    for csv_name, table in TABLES.items():
        csv_path = RAW_DIR / csv_name
        if not csv_path.exists():
            raise SystemExit(f"missing CSV: {csv_path} — run src/data_download.py first")
        con.execute(f"DROP TABLE IF EXISTS {table}")
        con.execute(
            f"CREATE TABLE {table} AS "
            f"SELECT * FROM read_csv_auto('{csv_path}', sample_size=-1)"
        )
        n = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        print(f"  loaded {table:22s} {n:>8,} rows")

    print(f"\nDuckDB written to {DB_PATH}")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
