"""Customer orders and their historical purchase prices."""

from django.db import models

from apps.products.models import Product


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "cho_xac_nhan", "Chờ xác nhận"
        SHIPPING = "dang_giao", "Đang giao"
        DELIVERED = "da_giao", "Đã giao"
        CANCELLED = "da_huy", "Đã hủy"
        RETURNED = "hoan_tra", "Hoàn trả"

    order_code = models.CharField(max_length=32, unique=True)
    customer_name = models.CharField(max_length=120)
    customer_phone = models.CharField(max_length=20)
    status = models.CharField(max_length=16, choices=Status.choices, db_index=True)
    order_date = models.DateField(db_index=True)
    delivered_date = models.DateField(null=True, blank=True)
    total_amount = models.PositiveBigIntegerField(default=0)

    class Meta:
        ordering = ("-order_date", "-id")

    def __str__(self) -> str:
        return self.order_code


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.PositiveBigIntegerField()

    class Meta:
        ordering = ("id",)
        constraints = [
            models.UniqueConstraint(fields=("order", "product"), name="order_item_product_unique"),
        ]
