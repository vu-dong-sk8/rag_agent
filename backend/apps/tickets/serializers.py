"""Input and output for the staff support queue."""

from rest_framework import serializers

from .models import Ticket


class TicketSerializer(serializers.ModelSerializer):
    class Meta:
        model = Ticket
        fields = ("id", "conversation", "summary", "reason", "status", "priority", "created_at")
        read_only_fields = ("conversation", "created_at")


class TicketFilters(serializers.Serializer):
    status = serializers.ChoiceField(choices=Ticket.Status.choices, required=False)
    priority = serializers.ChoiceField(choices=Ticket.Priority.choices, required=False)
