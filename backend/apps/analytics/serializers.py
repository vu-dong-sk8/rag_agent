"""Optional filters shared by analytics endpoints."""

from rest_framework import serializers

from apps.orders.models import Order
from apps.products.models import Product


class AnalyticsFilters(serializers.Serializer):
    brand = serializers.CharField(required=False, max_length=80)
    category = serializers.ChoiceField(choices=Product.Category.choices, required=False)
    status = serializers.ChoiceField(choices=Order.Status.choices, required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs: dict) -> dict:
        if "date_from" in attrs and "date_to" in attrs and attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError({"date_to": "Ngày kết thúc phải từ ngày bắt đầu trở đi."})
        return attrs
