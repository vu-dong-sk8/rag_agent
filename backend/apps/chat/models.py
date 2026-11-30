"""Conversation history and structured agent traces."""

import uuid
from typing import TYPE_CHECKING

from django.db import models


class Conversation(models.Model):
    session_id = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    if TYPE_CHECKING:
        messages: models.Manager["Message"]


class ChatTurn(models.Model):
    class State(models.TextChoices):
        RUNNING = "running"
        CANCELLED = "cancelled"
        FINISHED = "finished"

    session_id = models.UUIDField()
    turn_id = models.UUIDField()
    state = models.CharField(max_length=9, choices=State.choices, default=State.RUNNING)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("session_id", "turn_id"), name="chat_unique_turn")]

    def is_cancelled(self) -> bool:
        return ChatTurn.objects.filter(pk=self.pk, state=self.State.CANCELLED).exists()

    def finish(self) -> bool:
        return bool(ChatTurn.objects.filter(pk=self.pk, state=self.State.RUNNING).update(state=self.State.FINISHED))


class Message(models.Model):
    class Role(models.TextChoices):
        USER = "user", "Khách hàng"
        ASSISTANT = "assistant", "Trợ lý"

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=12, choices=Role.choices)
    content = models.TextField()
    sources = models.JSONField(default=list, blank=True)
    escalated = models.BooleanField(default=False)
    low_confidence = models.BooleanField(default=False)
    latency_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)


class ToolCall(models.Model):
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="tool_calls")
    tool_name = models.CharField(max_length=64)
    arguments = models.JSONField(default=dict)
    result = models.JSONField(default=dict)
    success = models.BooleanField(default=False)
    latency_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("id",)
