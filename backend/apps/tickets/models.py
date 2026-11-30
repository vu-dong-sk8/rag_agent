"""Support requests handled by staff."""

from django.db import models


class Ticket(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Mở"
        IN_PROGRESS = "in_progress", "Đang xử lý"
        CLOSED = "closed", "Đã đóng"

    class Priority(models.TextChoices):
        LOW = "low", "Thấp"
        NORMAL = "normal", "Bình thường"
        HIGH = "high", "Cao"

    conversation = models.ForeignKey(
        "chat.Conversation", on_delete=models.SET_NULL, null=True, blank=True, related_name="tickets"
    )
    summary = models.CharField(max_length=255)
    reason = models.CharField(max_length=255)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN, db_index=True)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-id",)
