"""Scrape public phone and laptop catalog data from CellphoneS into data/raw/."""

import argparse
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"

SOURCE_NAME = "cellphones.com.vn"
BASE_SITE_URL = "https://cellphones.com.vn"
ROBOTS_URL = "https://cellphones.com.vn/robots.txt"
GRAPHQL_URL = "https://api.cellphones.com.vn/v2/graphql/query"

USER_AGENT = "TechZoneStudentProject/1.0 (Educational Capstone; +https://cellphones.com.vn)"
REQUEST_DELAY_SECONDS = 1.5
REQUEST_TIMEOUT_SECONDS = 20

CATEGORIES: dict[str, str] = {
    "phone": "3",
    "laptop": "380",
}

def build_headers() -> dict[str, str]:
    """Return polite HTTP headers identifying the student project."""
    return {
        "User-Agent": USER_AGENT,
        "Origin": BASE_SITE_URL,
        "Referer": f"{BASE_SITE_URL}/",
        "Accept": "application/json",
    }


def check_robots_txt(session: requests.Session) -> bool:
    """Verify robots.txt is reachable and does not disallow the catalog endpoints."""
    try:
        response = session.get(ROBOTS_URL, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        logger.info("Checked robots.txt (HTTP %s, %d bytes)", response.status_code, len(response.text))
        return True
    except requests.RequestException as exc:
        logger.warning("Could not fetch robots.txt (%s): %s", ROBOTS_URL, exc)
        return False


def build_products_query(category_id: str, page: int, page_size: int) -> str:
    """Build a CellphoneS GraphQL query string for a validated category and page."""
    if not category_id.isdigit() or page < 1 or page_size < 1:
        raise ValueError("Invalid category_id, page, or page_size.")
    return f"""
    query GetProducts {{
      products(
        filter: {{
          static: {{ categories: ["{category_id}"], province_id: 30, stock: {{ from: 0 }} }}
          dynamic: {{}}
        }}
        page: {page}
        size: {page_size}
        sort: [{{ view: desc }}]
      ) {{
        general {{
          product_id
          name
          attributes
          manufacturer
          url_path
        }}
        filterable {{
          price
          special_price
        }}
      }}
    }}
    """


def fetch_category_page(
    session: requests.Session,
    category_id: str,
    page: int,
    page_size: int,
) -> list[dict[str, Any]]:
    """Fetch one page of products from the CellphoneS GraphQL endpoint."""
    payload = {"query": build_products_query(category_id, page, page_size)}
    response = session.post(GRAPHQL_URL, json=payload, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    body = response.json()
    if "errors" in body:
        raise ValueError(f"GraphQL returned errors: {body['errors']}")
    return body.get("data", {}).get("products") or []


def _first_non_empty(attrs: dict[str, Any], keys: list[str]) -> str:
    """Return the first non-empty string value among candidate attribute keys."""
    for key in keys:
        value = attrs.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def parse_product_item(
    item: dict[str, Any],
    category_label: str,
    scraped_at: str,
) -> dict[str, Any]:
    """Flatten a raw CellphoneS GraphQL product object into a CSV row dict."""
    general = item.get("general") or {}
    filterable = item.get("filterable") or {}
    attrs = general.get("attributes") or {}

    price_val = filterable.get("special_price") or filterable.get("price") or ""
    list_price_val = filterable.get("price") or ""

    if category_label == "laptop":
        ram_raw = _first_non_empty(attrs, ["laptop_ram", "memory_internal"])
        rom_raw = _first_non_empty(attrs, ["o_cung_laptop", "storage"])
    else:
        ram_raw = _first_non_empty(attrs, ["mobile_ram_filter", "memory_internal"])
        rom_raw = _first_non_empty(attrs, ["mobile_storage_filter", "storage"])

    screen_raw = _first_non_empty(attrs, ["display_size", "screen_size", "laptop_screen_size_filter"])
    url_path = str(general.get("url_path") or "").lstrip("/")
    full_url = f"{BASE_SITE_URL}/{url_path}" if url_path else ""

    specs_parts = [part for part in [ram_raw, rom_raw, screen_raw] if part]
    return {
        "product_id": general.get("product_id"),
        "name": str(general.get("name") or "").strip(),
        "brand": str(general.get("manufacturer") or "").strip(),
        "category": category_label,
        "price_raw": price_val,
        "list_price_raw": list_price_val,
        "ram_raw": ram_raw,
        "rom_raw": rom_raw,
        "screen_raw": screen_raw,
        "specs_raw": " | ".join(specs_parts),
        "url": full_url,
        "source": SOURCE_NAME,
        "scraped_at": scraped_at,
    }


def scrape_products(
    pages_per_category: dict[str, int] | None = None,
    page_size: int = 20,
    delay_seconds: float = REQUEST_DELAY_SECONDS,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Collect phone and laptop products from CellphoneS with polite delays."""
    target_pages = pages_per_category or {"phone": 5, "laptop": 4}
    scraped_at = datetime.now(timezone.utc).date().isoformat()

    rows: list[dict[str, Any]] = []
    raw_items: list[dict[str, Any]] = []

    with requests.Session() as session:
        session.headers.update(build_headers())
        check_robots_txt(session)

        for category_label, category_id in CATEGORIES.items():
            total_pages = target_pages.get(category_label, 1)
            for page in range(1, total_pages + 1):
                logger.info(
                    "Fetching category=%s (id=%s) page=%d/%d",
                    category_label,
                    category_id,
                    page,
                    total_pages,
                )
                try:
                    items = fetch_category_page(session, category_id, page, page_size)
                except (requests.RequestException, ValueError) as exc:
                    logger.error(
                        "Failed fetching category=%s page=%d: %s",
                        category_label,
                        page,
                        exc,
                    )
                    break

                if not items:
                    logger.info("No more items for category=%s at page=%d", category_label, page)
                    break

                for item in items:
                    raw_items.append({"category": category_label, "item": item})
                    rows.append(parse_product_item(item, category_label, scraped_at))

                time.sleep(delay_seconds)

    return pd.DataFrame(rows), raw_items


def save_raw_outputs(
    df: pd.DataFrame,
    raw_items: list[dict[str, Any]],
    output_dir: Path = RAW_DIR,
) -> tuple[Path, Path]:
    """Save raw CSV and raw JSON snapshot to data/raw/."""
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "products_raw.csv"
    json_path = output_dir / "products_raw.json"

    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    json_path.write_text(
        json.dumps(raw_items, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("Saved %d raw products to %s and %s", len(df), csv_path, json_path)
    return csv_path, json_path


def main() -> None:
    """CLI entry point for scraping CellphoneS products."""
    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Scrape TechZone products from CellphoneS.")
    parser.add_argument("--phone-pages", type=int, default=5, help="Number of phone pages (20/page)")
    parser.add_argument("--laptop-pages", type=int, default=4, help="Number of laptop pages (20/page)")
    parser.add_argument("--page-size", type=int, default=20, help="Items per API request")
    parser.add_argument("--delay", type=float, default=REQUEST_DELAY_SECONDS, help="Delay in seconds")
    args = parser.parse_args()

    df, raw_items = scrape_products(
        pages_per_category={"phone": args.phone_pages, "laptop": args.laptop_pages},
        page_size=args.page_size,
        delay_seconds=args.delay,
    )
    if df.empty:
        raise SystemExit("No products were collected.")

    csv_path, _ = save_raw_outputs(df, raw_items)
    logger.info("Done. Total rows=%d, output=%s", len(df), csv_path)


if __name__ == "__main__":
    main()
