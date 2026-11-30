"""Unit tests for CellphoneS product parser in backend/etl/scrape_products.py."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from etl.scrape_products import parse_product_item


def test_parse_phone_product_item() -> None:
    """Phone payload should map RAM, ROM, screen size, price, and URL."""
    sample = {
        "general": {
            "product_id": 1001,
            "name": "Samsung Galaxy S25 Ultra 12GB 256GB",
            "manufacturer": "Samsung",
            "url_path": "samsung-galaxy-s25-ultra.html",
            "attributes": {
                "mobile_ram_filter": "12 GB",
                "mobile_storage_filter": "256 GB",
                "display_size": "6.9 inches",
            },
        },
        "filterable": {
            "price": 33990000.0,
            "special_price": 29990000.0,
        },
    }
    row = parse_product_item(sample, "phone", "2026-11-26")
    assert row["product_id"] == 1001
    assert row["brand"] == "Samsung"
    assert row["category"] == "phone"
    assert row["price_raw"] == 29990000.0
    assert row["ram_raw"] == "12 GB"
    assert row["rom_raw"] == "256 GB"
    assert row["screen_raw"] == "6.9 inches"
    assert row["url"] == "https://cellphones.com.vn/samsung-galaxy-s25-ultra.html"
    assert row["source"] == "cellphones.com.vn"
    assert row["scraped_at"] == "2026-11-26"


def test_parse_laptop_product_item_fallback_price() -> None:
    """Laptop payload should use list price when special_price is missing/zero."""
    sample = {
        "general": {
            "product_id": 2002,
            "name": "Laptop ASUS Zenbook 14",
            "manufacturer": "ASUS",
            "url_path": "/laptop-asus-zenbook-14.html",
            "attributes": {
                "laptop_ram": "16GB",
                "o_cung_laptop": "512GB M.2 NVMe PCIe 4.0 SSD",
                "display_size": "14 inches",
            },
        },
        "filterable": {
            "price": 27990000.0,
            "special_price": 0,
        },
    }
    row = parse_product_item(sample, "laptop", "2026-11-26")
    assert row["category"] == "laptop"
    assert row["price_raw"] == 27990000.0
    assert row["ram_raw"] == "16GB"
    assert "512GB" in row["rom_raw"]
    assert row["url"] == "https://cellphones.com.vn/laptop-asus-zenbook-14.html"
