"""Catalog CRUD, search, price filters and sorting."""

from django.db.models import ProtectedError, QuerySet
from rest_framework import filters, status, viewsets
from rest_framework.response import Response

from .models import Product
from .serializers import ProductFilters, ProductSerializer


class ProductViewSet(viewsets.ModelViewSet):
    serializer_class = ProductSerializer
    filter_backends = (filters.SearchFilter, filters.OrderingFilter)
    search_fields = ("name", "brand", "external_id")
    ordering_fields = ("id", "name", "brand", "price", "stock", "scraped_at")
    ordering = ("id",)

    def get_queryset(self) -> QuerySet[Product]:
        filters_input = ProductFilters(data=self.request.query_params)
        filters_input.is_valid(raise_exception=True)
        lookups = {"brand": "brand__iexact", "category": "category", "min_price": "price__gte", "max_price": "price__lte"}
        return Product.objects.filter(**{
            lookups[field]: value for field, value in filters_input.validated_data.items()
        })

    def destroy(self, request, *args, **kwargs) -> Response:
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {"detail": "Sản phẩm đã được sử dụng trong đơn hàng."}, status=status.HTTP_409_CONFLICT
            )
