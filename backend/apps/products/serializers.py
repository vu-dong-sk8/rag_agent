"""Input and output validation for the catalog."""

from rest_framework import serializers

from .models import Product


class ProductSerializer(serializers.ModelSerializer):
    price = serializers.IntegerField(min_value=1, max_value=10**12)
    screen_size = serializers.DecimalField(
        max_digits=4, decimal_places=2, min_value=3, max_value=30, required=False, allow_null=True
    )

    class Meta:
        model = Product
        fields = "__all__"


class ProductFilters(serializers.Serializer):
    brand = serializers.CharField(required=False, max_length=80)
    category = serializers.ChoiceField(choices=Product.Category.choices, required=False)
    min_price = serializers.IntegerField(min_value=0, max_value=10**12, required=False)
    max_price = serializers.IntegerField(min_value=0, max_value=10**12, required=False)

    def validate(self, attrs: dict) -> dict:
        if attrs.get("min_price", 0) > attrs.get("max_price", 10**12):
            raise serializers.ValidationError({"max_price": "Giá tối đa phải từ giá tối thiểu trở lên."})
        return attrs
