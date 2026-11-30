"""CRUD and search for the support queue."""

from django.db.models import QuerySet
from rest_framework import filters, viewsets

from .models import Ticket
from .serializers import TicketFilters, TicketSerializer


class TicketViewSet(viewsets.ModelViewSet):
    serializer_class = TicketSerializer
    filter_backends = (filters.SearchFilter, filters.OrderingFilter)
    search_fields = ("summary", "reason")
    ordering_fields = ("id", "created_at", "status", "priority")
    ordering = ("-id",)

    def get_queryset(self) -> QuerySet[Ticket]:
        filters_input = TicketFilters(data=self.request.query_params)
        filters_input.is_valid(raise_exception=True)
        return Ticket.objects.filter(**filters_input.validated_data)
