"""Unit tests for pandas product cleaning pipeline in backend/etl/clean_products.py."""

import pandas as pd

from backend.etl.clean_products import (
    clean_products_dataframe,
    extract_ram_gb,
    extract_rom_gb,
    extract_screen_size,
    normalize_brand,
    parse_price,
)


def test_parse_price_formats() -> None:
    """parse_price should handle Vietnamese currency strings, floats, and invalid values."""
    assert parse_price("12.990.000₫") == 12990000
    assert parse_price("12,990,000 đ") == 12990000
    assert parse_price("38690000.0") == 38690000
    assert parse_price(24990000.0) == 24990000
    assert parse_price("Liên hệ") is None
    assert parse_price(None) is None
    assert parse_price("-12.990.000₫") is None
    assert parse_price(float("inf")) is None


def test_extract_specs_and_brand() -> None:
    """Extractors should normalize RAM, ROM (including TB->GB), screen inches, and brand."""
    assert extract_ram_gb("12 GB") == 12
    assert extract_ram_gb("8GB - 12GB", "Xiaomi Redmi Note 17 8GB 256GB") == 8
    assert extract_ram_gb(None, "iPhone 17 Pro Max 256GB") is None

    assert extract_rom_gb("256 GB") == 256
    assert extract_rom_gb("2 TB") == 2048
    assert extract_rom_gb("512GB SSD M.2 2242 (tối đa 1TB)") == 512

    assert extract_screen_size("6.9 inches") == 6.9
    assert extract_screen_size("Chính: 8.0 inches - Phụ: 6.5 inches") == 8.0
    assert extract_screen_size("Trên 6 inch") is None

    assert normalize_brand("samsung") == "Samsung"
    assert normalize_brand("", "Laptop ASUS Zenbook 14") == "ASUS"


def test_clean_products_dataframe_drops_missing_duplicates_and_outliers() -> None:
    """clean_products_dataframe should drop missing price, outlier price, and duplicates."""
    raw_df = pd.DataFrame(
        [
            {
                "product_id": 1,
                "name": "iPhone 17 256GB",
                "brand": "apple",
                "category": "phone",
                "price_raw": "24.990.000₫",
                "ram_raw": None,
                "rom_raw": "256 GB",
                "screen_raw": "6.3 inches",
                "url": "https://cellphones.com.vn/iphone-17.html",
                "source": "cellphones.com.vn",
                "scraped_at": "2026-11-26",
            },
            {
                "product_id": 1,
                "name": "iPhone 17 256GB",
                "brand": "Apple",
                "category": "phone",
                "price_raw": "24.990.000₫",
                "ram_raw": None,
                "rom_raw": "256 GB",
                "screen_raw": "6.3 inches",
                "url": "https://cellphones.com.vn/iphone-17.html",
                "source": "cellphones.com.vn",
                "scraped_at": "2026-11-26",
            },
            {
                "product_id": 2,
                "name": "Old Phone",
                "brand": "Xiaomi",
                "category": "phone",
                "price_raw": None,
                "ram_raw": "6 GB",
                "rom_raw": "128 GB",
                "screen_raw": "6.5 inches",
                "url": "https://cellphones.com.vn/old.html",
                "source": "cellphones.com.vn",
                "scraped_at": "2026-11-26",
            },
            {
                "product_id": 3,
                "name": "Outlier Laptop",
                "brand": "dell",
                "category": "laptop",
                "price_raw": "10000",
                "ram_raw": "16GB",
                "rom_raw": "1TB",
                "screen_raw": "14 inches",
                "url": "https://cellphones.com.vn/outlier.html",
                "source": "cellphones.com.vn",
                "scraped_at": "2026-11-26",
            },
        ]
    )

    cleaned_df, report = clean_products_dataframe(raw_df)
    assert report["rows_before"] == 4
    assert report["rows_after"] == 1
    assert report["rows_dropped_missing_price"] == 1
    assert report["rows_dropped_outlier_price"] == 1
    assert report["rows_dropped_duplicate"] == 1
    assert cleaned_df.loc[0, "brand"] == "Apple"
    assert cleaned_df.loc[0, "price"] == 24990000
    assert cleaned_df.loc[0, "rom_gb"] == 256
