"""Execute a .sql file statement-by-statement and print each result as a table.

Usage:  python src/run_sql.py sql/10_metrics_core.sql
Keeps analytical SQL runnable without the duckdb CLI binary.
"""
from __future__ import annotations

import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "olist.duckdb"


def split_statements(sql: str) -> list[str]:
    """Naive ';' split — safe for our analytical scripts (no procedural blocks)."""
    out = []
    for chunk in sql.split(";"):
        s = chunk.strip()
        if not s:
            continue
        if all(line.strip().startswith("--") or not line.strip() for line in s.splitlines()):
            continue  # comment-only chunk
        out.append(s)
    return out


def main(sql_file: str) -> int:
    if not DB_PATH.exists():
        raise SystemExit(f"db missing: {DB_PATH} — run src/build_db.py first")
    con = duckdb.connect(str(DB_PATH), read_only=True)
    sql = Path(sql_file).read_text()
    for stmt in split_statements(sql):
        df = con.execute(stmt).fetchdf()
        print("\n" + "=" * 72)
        print(df.to_string(index=False))
    con.close()
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python src/run_sql.py <file.sql>")
    raise SystemExit(main(sys.argv[1]))
