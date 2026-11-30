"""Generate repeatable synthetic orders using real catalog prices."""

import argparse
import json
import logging
import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from .clean_products import DEFAULT_PROCESSED_DIR

logger = logging.getLogger(__name__)

STATUS_CHOICES = ("cho_xac_nhan", "dang_giao", "da_giao", "da_huy", "hoan_tra")
EVALUATION_CASES = (
    ("da_giao", 3),
    ("da_giao", 14),
    ("da_giao", 420),
    ("cho_xac_nhan", 1),
    ("hoan_tra", 5),
    ("da_huy", 2),
    ("da_giao", 31),
)


def generate_orders(products_path: Path, output_path: Path, count: int, as_of: date, seed: int = 2026) -> Path:
    """Generate order lines and fixed fixture codes for policy edge cases."""
    if not 30 <= count <= 100:
        raise ValueError("Số đơn hàng phải từ 30 đến 100.")
    products = pd.read_csv(products_path, dtype={"external_id": str, "source": str})
    catalog = list(products[["source", "external_id", "price"]].dropna().itertuples(index=False))
    if not catalog:
        raise ValueError("Danh mục đã làm sạch không có mã sản phẩm.")
    rng = random.Random(seed)
    orders = []
    for offset in range(count):
        status, age = (
            EVALUATION_CASES[offset] if offset < len(EVALUATION_CASES)
            else (rng.choice(STATUS_CHOICES), rng.randint(3, 460))
        )
        day = as_of - timedelta(days=age)
        delivered = day if status in {"da_giao", "hoan_tra"} else None
        ordered = day - timedelta(days=2) if delivered else day
        sample = rng.sample(catalog, k=rng.randint(1, min(3, len(catalog))))
        orders.append({
            "order_code": f"TZ-{1001 + offset}",
            "customer_name": f"Khách mô phỏng {offset + 1:03d}",
            "customer_phone": f"000000{1201 + offset:04d}",
            "status": status,
            "order_date": ordered.isoformat(),
            "delivered_date": delivered.isoformat() if delivered else None,
            "items": [
                {
                    "source": product.source,
                    "external_id": product.external_id,
                    "quantity": rng.randint(1, 3),
                    "unit_price": int(product.price),
                }
                for product in sample
            ],
        })
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(orders, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    logger.info("Đã sinh %d đơn hàng giả lập tại %s", len(orders), output_path)
    return output_path


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Sinh đơn hàng mô phỏng từ danh mục TechZone.")
    parser.add_argument("--products", type=Path, default=DEFAULT_PROCESSED_DIR / "products.csv")
    parser.add_argument("--output", type=Path, default=DEFAULT_PROCESSED_DIR / "orders.json")
    parser.add_argument("--count", type=int, default=60)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()
    try:
        generate_orders(args.products, args.output, args.count, args.as_of, args.seed)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
