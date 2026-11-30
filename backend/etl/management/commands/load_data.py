"""Load the checked-in catalog, synthetic orders and policy documents."""

import csv
import json
import logging
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from apps.knowledge.models import Document
from apps.orders.models import Order
from apps.orders.serializers import OrderSerializer
from apps.products.models import Product

logger = logging.getLogger(__name__)


def load_products(path: Path) -> int:
    """Import rows by retailer and external identifier, preserving staff stock adjustments."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        key = {"source": row["source"], "external_id": row["external_id"]}
        if not all(key.values()):
            raise ValueError("Mỗi sản phẩm nhập cần nguồn và mã ngoài.")
        product = Product.objects.filter(**key).first() or Product(**key)
        fields = ("name", "brand", "category", "price", "ram_gb", "rom_gb", "screen_size", "url", "scraped_at")
        for field in fields:
            value = row[field]
            if field in {"ram_gb", "rom_gb", "screen_size", "scraped_at"}:
                value = value or None
            setattr(product, field, value)
        product.full_clean()
        product.save()
    return len(rows)


def load_orders(path: Path) -> int:
    """Add missing synthetic orders, leaving edited orders intact."""
    records = json.loads(path.read_text(encoding="utf-8"))
    products = {
        (product.source, product.external_id): product.pk
        for product in Product.objects.exclude(external_id="")
    }
    existing = set(Order.objects.values_list("order_code", flat=True))
    created = 0
    for order in records:
        if order["order_code"] in existing:
            continue
        order["items"] = [
            {
                "product": products[(item["source"], item["external_id"])],
                "quantity": item["quantity"],
                "unit_price": item["unit_price"],
            }
            for item in order["items"]
        ]
        serializer = OrderSerializer(data=order)
        if not serializer.is_valid():
            raise ValueError(f"{order['order_code']}: {serializer.errors}")
        serializer.save()
        existing.add(order["order_code"])
        created += 1
    return created


def load_documents(path: Path) -> int:
    """Register the demo policies once and copy their files to document storage."""
    entries = json.loads(path.read_text(encoding="utf-8"))
    created = 0
    for entry in entries:
        document = Document(
            title=entry["title"], version=entry["version"], category=entry["category"],
            effective_date=entry["effective_date"], source=entry["source"], file=entry["file"],
        )
        if Document.objects.filter(title=document.title, version=document.version).exists():
            continue
        source_path = (path.parent / entry["file"]).resolve()
        if not source_path.is_relative_to(path.parent.resolve()):
            raise ValueError("Đường dẫn tài liệu phải nằm trong thư mục dữ liệu.")
        document.full_clean()
        with source_path.open("rb") as stream:
            document.file.save(source_path.name, File(stream), save=False)
        try:
            document.save()
        except Exception:
            document.file.delete(save=False)
            raise
        created += 1
    return created


class Command(BaseCommand):
    help = "Nạp sản phẩm, đơn hàng giả lập và tài liệu TechZone."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--data-dir", type=Path, default=settings.DATA_DIR)
        parser.add_argument("--only", choices=("products", "orders", "documents"))
        parser.add_argument("--reindex", action="store_true", help="Xây lại FAISS sau khi nạp.")

    def handle(self, *args, **options) -> None:
        data = options["data_dir"]
        tasks = {
            "products": (load_products, data / "processed" / "products.csv"),
            "orders": (load_orders, data / "processed" / "orders.json"),
            "documents": (load_documents, data / "metadata.json"),
        }
        selected = [options["only"]] if options["only"] else list(tasks)
        for name in selected:
            loader, path = tasks[name]
            if not path.exists():
                if options["only"] or name == "products":
                    raise CommandError(f"Thiếu dữ liệu: {path}")
                logger.info("Bỏ qua nguồn chưa được tạo: %s", path)
                continue
            try:
                if name == "documents":
                    count = loader(path)
                else:
                    with transaction.atomic():
                        count = loader(path)
            except (OSError, KeyError, ValueError, ValidationError, IntegrityError) as exc:
                raise CommandError(f"Không thể nạp {path}: {exc}") from exc
            self.stdout.write(self.style.SUCCESS(f"{name}: {count}"))
        if options["reindex"]:
            from apps.knowledge.views import reindex_documents

            try:
                manifest = reindex_documents()
            except (OSError, ValueError, RuntimeError, ImportError) as exc:
                raise CommandError(f"Không thể xây FAISS: {exc}") from exc
            self.stdout.write(self.style.SUCCESS(f"FAISS: {manifest['chunks']} đoạn"))
