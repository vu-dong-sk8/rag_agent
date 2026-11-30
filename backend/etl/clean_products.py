"""Clean and normalize scraped CellphoneS product data using pandas."""

import argparse
import json
import logging
import math
import re
from pathlib import Path
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_RAW_PATH = PROJECT_ROOT / "data" / "raw" / "products_raw.csv"
DEFAULT_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

MIN_VALID_PRICE_VND = 500_000
MAX_VALID_PRICE_VND = 250_000_000
MIN_VALID_SCREEN_INCHES = 3.0
MAX_VALID_SCREEN_INCHES = 30.0

BRAND_CANONICAL_MAP: dict[str, str] = {
    "apple": "Apple",
    "macbook": "Apple",
    "iphone": "Apple",
    "samsung": "Samsung",
    "xiaomi": "Xiaomi",
    "redmi": "Xiaomi",
    "poco": "Xiaomi",
    "oppo": "OPPO",
    "asus": "ASUS",
    "lenovo": "Lenovo",
    "dell": "Dell",
    "hp": "HP",
    "acer": "Acer",
    "msi": "MSI",
    "gigabyte": "Gigabyte",
    "honor": "HONOR",
    "nubia": "Nubia",
    "nothing": "Nothing",
    "sony": "Sony",
    "thunderobot": "Thunderobot",
    "realme": "Realme",
    "vivo": "Vivo",
    "lg": "LG",
    "huawei": "Huawei",
}


def parse_price(value: Any) -> int | None:
    """Normalize Vietnamese price strings (e.g. '12.990.000₫') or numbers into integer VND."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        if not math.isfinite(float(value)):
            return None
        price = int(round(float(value)))
        return price if price > 0 else None

    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "liên hệ", "lien he"}:
        return None

    cleaned = re.sub(r"(?:vnđ|vnd|đ|₫|\s)+", "", text, flags=re.IGNORECASE)
    if not cleaned:
        return None

    # Handle standard float strings such as "38690000.0" without multiplying by 10.
    if re.fullmatch(r"\d+\.\d{1,2}", cleaned):
        price = int(round(float(cleaned)))
        return price if price > 0 else None

    if re.fullmatch(r"\d+", cleaned):
        return int(cleaned) or None
    if not re.fullmatch(r"\d{1,3}([.,])\d{3}(?:\1\d{3})*", cleaned):
        return None

    price = int(cleaned.replace(".", "").replace(",", ""))
    return price if price > 0 else None


def normalize_brand(brand: Any, product_name: str = "") -> str:
    """Normalize brand casing/aliases and infer from product name if missing."""
    raw = "" if brand is None or (isinstance(brand, float) and pd.isna(brand)) else str(brand).strip()
    if raw:
        key = raw.lower()
        if key in BRAND_CANONICAL_MAP:
            return BRAND_CANONICAL_MAP[key]
        return raw

    name_lower = (product_name or "").lower()
    for keyword, canonical in BRAND_CANONICAL_MAP.items():
        if re.search(rf"\b{re.escape(keyword)}\b", name_lower):
            return canonical
    return "Unknown"


def extract_ram_gb(ram_raw: Any, product_name: str = "") -> int | None:
    """Extract integer RAM capacity in GB from raw specs or product name."""
    raw_text = "" if ram_raw is None or (isinstance(ram_raw, float) and pd.isna(ram_raw)) else str(ram_raw).strip()

    # If raw RAM is vague (e.g., "8GB - 12GB" or missing), try exact match from product name first.
    is_vague = not raw_text or "-" in raw_text or "trở lên" in raw_text.lower()
    if is_vague and product_name:
        name_matches = re.findall(r"\b(\d{1,3})\s*GB\b", product_name, flags=re.IGNORECASE)
        for match in name_matches:
            gb = int(match)
            if gb in {2, 3, 4, 6, 8, 12, 16, 18, 24, 32, 36, 48, 64, 96, 128}:
                return gb

    if not raw_text:
        return None

    match = re.search(r"(\d{1,3})\s*(?:GB|G)\b", raw_text, flags=re.IGNORECASE)
    if not match:
        return None
    gb = int(match.group(1))
    return gb if 1 <= gb <= 256 else None


def extract_rom_gb(rom_raw: Any, product_name: str = "") -> int | None:
    """Extract primary storage capacity in GB (converting TB -> GB) from raw specs."""
    raw_text = "" if rom_raw is None or (isinstance(rom_raw, float) and pd.isna(rom_raw)) else str(rom_raw).strip()
    candidate = raw_text or product_name
    if not candidate:
        return None

    match = re.search(r"(\d+(?:\.\d+)?)\s*(TB|GB)\b", candidate, flags=re.IGNORECASE)
    if not match:
        return None

    amount = float(match.group(1))
    unit = match.group(2).upper()
    gb = int(round(amount * 1024)) if unit == "TB" else int(round(amount))
    return gb if gb >= 16 else None


def extract_screen_size(screen_raw: Any) -> float | None:
    """Extract primary screen diagonal in inches, ignoring vague range labels."""
    if screen_raw is None or (isinstance(screen_raw, float) and pd.isna(screen_raw)):
        return None

    text = str(screen_raw).strip()
    if not text:
        return None

    lowered = text.lower()
    if any(vague in lowered for vague in ("trên ", "dưới ", "khoảng ")):
        return None

    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:inch(?:es)?|\"|$)", text, flags=re.IGNORECASE)
    if not match:
        return None

    inches = round(float(match.group(1)), 2)
    if MIN_VALID_SCREEN_INCHES <= inches <= MAX_VALID_SCREEN_INCHES:
        return inches
    return None


def _missing_rates(df: pd.DataFrame) -> dict[str, float]:
    """Compute percentage of missing values for each column in a DataFrame."""
    if df.empty:
        return {col: 0.0 for col in df.columns}
    rates = (df.isna().mean() * 100).round(2)
    return {str(col): float(val) for col, val in rates.items()}


def clean_products_dataframe(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Clean raw products DataFrame and return (cleaned_df, quality_report)."""
    rows_before = len(raw_df)
    missing_before = _missing_rates(raw_df)

    df = raw_df.copy()
    df["name"] = df["name"].fillna("").astype(str).str.strip()
    rows_dropped_missing_name = int(df["name"].eq("").sum())
    df = df[df["name"] != ""].copy()

    df["category"] = df["category"].fillna("").astype(str).str.strip().str.lower()
    df["brand"] = [
        normalize_brand(brand, name)
        for brand, name in zip(df["brand"], df["name"])
    ]

    df["price"] = df["price_raw"].apply(parse_price)
    missing_price_mask = df["price"].isna()
    rows_dropped_missing_price = int(missing_price_mask.sum())
    df = df[~missing_price_mask].copy()

    outlier_mask = (df["price"] < MIN_VALID_PRICE_VND) | (df["price"] > MAX_VALID_PRICE_VND)
    rows_dropped_outlier = int(outlier_mask.sum())
    df = df[~outlier_mask].copy()
    df["price"] = df["price"].astype(int)

    df["ram_gb"] = [
        extract_ram_gb(ram_raw, name)
        for ram_raw, name in zip(df["ram_raw"], df["name"])
    ]
    df["rom_gb"] = [
        extract_rom_gb(rom_raw, name)
        for rom_raw, name in zip(df["rom_raw"], df["name"])
    ]
    df["screen_size"] = df["screen_raw"].apply(extract_screen_size)

    # Deduplicate by product_id (if present) then normalized name + category.
    before_dedup = len(df)
    if "product_id" in df.columns:
        df = df.drop_duplicates(subset=["product_id"], keep="first")
    df["_name_key"] = df["name"].str.lower().str.replace(r"\s+", " ", regex=True)
    df = df.drop_duplicates(subset=["_name_key", "category"], keep="first")
    rows_dropped_duplicate = before_dedup - len(df)

    cleaned_columns = [
        "product_id",
        "name",
        "brand",
        "category",
        "price",
        "ram_gb",
        "rom_gb",
        "screen_size",
        "url",
        "source",
        "scraped_at",
    ]
    cleaned_df = df[cleaned_columns].rename(columns={"product_id": "external_id"}).reset_index(drop=True)
    cleaned_df["ram_gb"] = cleaned_df["ram_gb"].astype("Int64")
    cleaned_df["rom_gb"] = cleaned_df["rom_gb"].astype("Int64")

    report: dict[str, Any] = {
        "rows_before": rows_before,
        "rows_after": len(cleaned_df),
        "rows_dropped_total": rows_before - len(cleaned_df),
        "rows_dropped_missing_name": rows_dropped_missing_name,
        "rows_dropped_missing_price": rows_dropped_missing_price,
        "rows_dropped_outlier_price": rows_dropped_outlier,
        "rows_dropped_duplicate": rows_dropped_duplicate,
        "missing_rate_pct_before": missing_before,
        "missing_rate_pct_after": _missing_rates(cleaned_df),
        "category_counts": {str(k): int(v) for k, v in cleaned_df["category"].value_counts().items()},
        "brand_counts": {str(k): int(v) for k, v in cleaned_df["brand"].value_counts().items()},
        "price_stats_vnd": {
            "min": int(cleaned_df["price"].min()) if not cleaned_df.empty else 0,
            "median": int(cleaned_df["price"].median()) if not cleaned_df.empty else 0,
            "mean": int(round(float(cleaned_df["price"].mean()))) if not cleaned_df.empty else 0,
            "max": int(cleaned_df["price"].max()) if not cleaned_df.empty else 0,
        },
    }
    return cleaned_df, report


def _format_markdown_report(report: dict[str, Any]) -> str:
    """Format the data quality summary dictionary as a concise Markdown report."""
    lines = [
        "# Báo cáo Chất lượng Dữ liệu Sản phẩm (Data Quality Report)",
        "",
        "## Tổng quan làm sạch",
        f"- Số dòng trước làm sạch: **{report['rows_before']}**",
        f"- Số dòng sau làm sạch: **{report['rows_after']}**",
        f"- Loại do thiếu tên: **{report['rows_dropped_missing_name']}**",
        f"- Loại do thiếu giá (`price_raw`): **{report['rows_dropped_missing_price']}**",
        f"- Loại do giá ngoại lai (`<{MIN_VALID_PRICE_VND:,}` hoặc `>{MAX_VALID_PRICE_VND:,}` VND): **{report['rows_dropped_outlier_price']}**",
        f"- Loại do trùng lặp: **{report['rows_dropped_duplicate']}**",
        "",
        "## Tỷ lệ thiếu dữ liệu sau làm sạch (%)",
    ]
    for col, pct in report["missing_rate_pct_after"].items():
        lines.append(f"- `{col}`: {pct}%")

    price_stats = report["price_stats_vnd"]
    lines.extend(
        [
            "",
            "## Thống kê giá (VND)",
            f"- Thấp nhất: {price_stats['min']:,} đ",
            f"- Trung vị: {price_stats['median']:,} đ",
            f"- Trung bình: {price_stats['mean']:,} đ",
            f"- Cao nhất: {price_stats['max']:,} đ",
        ]
    )
    return "\n".join(lines) + "\n"


def run_cleaning(
    raw_path: Path = DEFAULT_RAW_PATH,
    output_dir: Path = DEFAULT_PROCESSED_DIR,
) -> tuple[Path, Path, Path]:
    """Read raw CSV, clean with pandas, and write processed CSV + quality reports."""
    if not raw_path.exists():
        raise FileNotFoundError(f"Raw products file not found: {raw_path}")

    raw_df = pd.read_csv(raw_path)
    cleaned_df, report = clean_products_dataframe(raw_df)

    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "products.csv"
    report_json_path = output_dir / "data_quality_report.json"
    report_md_path = output_dir / "data_quality_report.md"

    cleaned_df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    report_json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report_md_path.write_text(_format_markdown_report(report), encoding="utf-8")

    logger.info(
        "Cleaned %d -> %d products. Saved to %s and %s",
        report["rows_before"],
        report["rows_after"],
        csv_path,
        report_json_path,
    )
    return csv_path, report_json_path, report_md_path


def main() -> None:
    """CLI entry point for cleaning scraped product data."""
    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Clean raw scraped products with pandas.")
    parser.add_argument("--input", type=Path, default=DEFAULT_RAW_PATH, help="Path to products_raw.csv")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_PROCESSED_DIR, help="Output directory")
    args = parser.parse_args()

    run_cleaning(raw_path=args.input, output_dir=args.output_dir)


if __name__ == "__main__":
    main()
