"""Uploaded and built-in policy documents."""

from django.db import models


class Document(models.Model):
    class Category(models.TextChoices):
        RETURNS = "doi_tra", "Đổi trả"
        WARRANTY = "bao_hanh", "Bảo hành"
        INSTALLMENTS = "tra_gop", "Trả góp"
        SHIPPING = "van_chuyen", "Vận chuyển"
        PROMOTIONS = "khuyen_mai", "Khuyến mãi"
        PAYMENTS = "thanh_toan", "Thanh toán"
        PRIVACY = "bao_mat", "Bảo mật"
        FAQ = "faq", "FAQ"

    title = models.CharField(max_length=200)
    file = models.FileField(upload_to="policies/%Y/%m/")
    category = models.CharField(max_length=16, choices=Category.choices)
    version = models.CharField(max_length=32)
    effective_date = models.DateField()
    source = models.URLField(max_length=500, blank=True)
    is_indexed = models.BooleanField(default=False)
    indexed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-effective_date", "-id")
        constraints = [
            models.UniqueConstraint(fields=("title", "version"), name="document_title_version_unique"),
        ]
