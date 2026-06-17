"""Download the Olist Brazilian E-Commerce dataset into data/raw/.

Reproducible acquisition step (stage 0). Uses the Kaggle CLI, which reads
credentials from ~/.kaggle/kaggle.json. Idempotent: skips if CSVs already present.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

DATASET = "olistbr/brazilian-ecommerce"
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"

EXPECTED = [
    "olist_customers_dataset.csv",
    "olist_geolocation_dataset.csv",
    "olist_order_items_dataset.csv",
    "olist_order_payments_dataset.csv",
    "olist_order_reviews_dataset.csv",
    "olist_orders_dataset.csv",
    "olist_products_dataset.csv",
    "olist_sellers_dataset.csv",
    "product_category_name_translation.csv",
]


def already_downloaded() -> bool:
    return all((RAW_DIR / name).exists() for name in EXPECTED)


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if already_downloaded():
        print(f"[data_download] all {len(EXPECTED)} files present in {RAW_DIR}, skipping.")
        return 0

    print(f"[data_download] pulling {DATASET} -> {RAW_DIR}")
    cmd = [
        "kaggle", "datasets", "download",
        "-d", DATASET,
        "-p", str(RAW_DIR),
        "--unzip",
    ]
    try:
        subprocess.run(cmd, check=True)
    except FileNotFoundError:
        print("[data_download] ERROR: kaggle CLI not found. `pip install kaggle` and set ~/.kaggle/kaggle.json", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as exc:
        print(f"[data_download] ERROR: kaggle download failed ({exc.returncode}).", file=sys.stderr)
        return exc.returncode

    missing = [n for n in EXPECTED if not (RAW_DIR / n).exists()]
    if missing:
        print(f"[data_download] ERROR: missing after download: {missing}", file=sys.stderr)
        return 1
    print(f"[data_download] done — {len(EXPECTED)} files in {RAW_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
