"""Order administration API."""

from django.db.models import Prefetch, QuerySet
from rest_framework import filters, viewsets

from .models import Order, OrderItem
from .serializers import OrderFilters, OrderSerializer


class OrderViewSet(viewsets.ModelViewSet):
    serializer_class = OrderSerializer
    filter_backends = (filters.SearchFilter, filters.OrderingFilter)
    search_fields = ("order_code", "customer_name", "customer_phone")
    ordering_fields = ("id", "order_code", "order_date", "delivered_date", "total_amount", "status")
    ordering = ("-order_date", "-id")

    def get_queryset(self) -> QuerySet[Order]:
        filters_input = OrderFilters(data=self.request.query_params)
        filters_input.is_valid(raise_exception=True)
        return Order.objects.filter(**filters_input.validated_data).prefetch_related(
            Prefetch("items", queryset=OrderItem.objects.select_related("product"))
        )
