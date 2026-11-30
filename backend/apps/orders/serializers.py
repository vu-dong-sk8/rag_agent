"""Validate order status, dates and line items as a single update."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers

from apps.products.models import Product

from .models import Order, OrderItem


class OrderItemSerializer(serializers.ModelSerializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    product_name = serializers.CharField(source="product.name", read_only=True)
    quantity = serializers.IntegerField(min_value=1, max_value=10_000)
    unit_price = serializers.IntegerField(min_value=1, max_value=10**12)

    class Meta:
        model = OrderItem
        fields = ("product", "product_name", "quantity", "unit_price")


class OrderSerializer(serializers.ModelSerializer):
    order_code = serializers.RegexField(r"^[A-Za-z0-9-]+$", max_length=32)
    customer_phone = serializers.RegexField(r"^\+?[0-9]{8,15}$")
    items = OrderItemSerializer(many=True, allow_empty=False, max_length=100)

    class Meta:
        model = Order
        fields = (
            "id", "order_code", "customer_name", "customer_phone", "status", "order_date",
            "delivered_date", "total_amount", "items",
        )
        read_only_fields = ("total_amount",)

    def validate_order_code(self, value: str) -> str:
        code = value.upper()
        matches = Order.objects.filter(order_code=code)
        if self.instance:
            matches = matches.exclude(pk=self.instance.pk)
        if matches.exists():
            raise serializers.ValidationError("Mã đơn hàng đã tồn tại.")
        return code

    def validate_items(self, items: list[dict]) -> list[dict]:
        required = {"product", "quantity", "unit_price"}
        if any(not required.issubset(item) for item in items):
            raise serializers.ValidationError("Mỗi dòng cần sản phẩm, số lượng và đơn giá.")
        if len({item["product"].pk for item in items}) != len(items):
            raise serializers.ValidationError("Mỗi sản phẩm chỉ được xuất hiện một lần trong đơn.")
        return items

    def validate(self, attrs: dict) -> dict:
        status = attrs.get("status", getattr(self.instance, "status", None))
        order_date = attrs.get("order_date", getattr(self.instance, "order_date", None))
        delivered = attrs.get("delivered_date", getattr(self.instance, "delivered_date", None))
        if order_date and order_date > timezone.localdate():
            raise serializers.ValidationError({"order_date": "Ngày đặt không thể ở tương lai."})
        if status in (Order.Status.DELIVERED, Order.Status.RETURNED) and not delivered:
            raise serializers.ValidationError({"delivered_date": "Vui lòng nhập ngày giao."})
        if delivered and status not in (Order.Status.DELIVERED, Order.Status.RETURNED):
            raise serializers.ValidationError({"delivered_date": "Trạng thái này chưa có ngày giao."})
        if delivered and (delivered < order_date or delivered > timezone.localdate()):
            raise serializers.ValidationError({"delivered_date": "Ngày giao phải nằm giữa ngày đặt và hôm nay."})
        return attrs

    @staticmethod
    def _replace_items(order: Order, items: list[dict]) -> None:
        order.items.all().delete()
        OrderItem.objects.bulk_create([OrderItem(order=order, **item) for item in items])
        order.total_amount = sum(item["unit_price"] * item["quantity"] for item in items)
        order.save(update_fields=["total_amount"])

    @transaction.atomic
    def create(self, validated_data: dict) -> Order:
        items = validated_data.pop("items")
        order = Order.objects.create(**validated_data)
        self._replace_items(order, items)
        return order

    @transaction.atomic
    def update(self, instance: Order, validated_data: dict) -> Order:
        order = get_object_or_404(Order.objects.select_for_update(), pk=instance.pk)
        self.instance = order
        items = validated_data.pop("items", None)
        self.validate(validated_data)
        order = super().update(order, validated_data)
        if items is not None:
            self._replace_items(order, items)
        return order


class OrderFilters(serializers.Serializer):
    status = serializers.ChoiceField(choices=Order.Status.choices, required=False)
