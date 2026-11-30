"""Product catalog persisted by Django."""

from django.db import models


class Product(models.Model):
    class Category(models.TextChoices):
        PHONE = "phone", "Điện thoại"
        LAPTOP = "laptop", "Laptop"

    external_id = models.CharField(max_length=80, blank=True)
    name = models.CharField(max_length=255)
    brand = models.CharField(max_length=80, db_index=True)
    category = models.CharField(max_length=10, choices=Category.choices, db_index=True)
    price = models.PositiveBigIntegerField()
    ram_gb = models.PositiveIntegerField(null=True, blank=True)
    rom_gb = models.PositiveIntegerField(null=True, blank=True)
    screen_size = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    url = models.URLField(max_length=500, blank=True)
    source = models.CharField(max_length=120, blank=True)
    scraped_at = models.DateField(null=True, blank=True)
    stock = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("id",)
        constraints = [
            models.UniqueConstraint(
                fields=("source", "external_id"),
                condition=~models.Q(external_id=""),
                name="product_source_external_id_unique",
            ),
        ]

    def __str__(self) -> str:
        return self.name
