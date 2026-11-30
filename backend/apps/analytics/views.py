"""Expose dashboard aggregations with validated filters."""

from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from apps.chat.models import Message
from apps.orders.models import Order
from apps.products.models import Product

from . import metrics
from .serializers import AnalyticsFilters


@api_view(["GET"])
def analytics(request: Request, metric: str) -> Response:
    filters = AnalyticsFilters(data=request.query_params)
    filters.is_valid(raise_exception=True)
    options = filters.validated_data

    products = Product.objects.all()
    if "brand" in options:
        products = products.filter(brand__iexact=options["brand"])
    if "category" in options:
        products = products.filter(category=options["category"])
    orders = metrics.by_date(Order.objects.all(), "order_date", options)
    if "status" in options:
        orders = orders.filter(status=options["status"])
    messages = metrics.by_date(Message.objects.all(), "created_at__date", options)
    assistant = messages.filter(role=Message.Role.ASSISTANT)

    dispatch = {
        "overview": (metrics.overview, (products, orders, assistant)),
        "price-by-brand": (metrics.price_by_brand, (products,)),
        "price-distribution": (metrics.price_distribution, (products,)),
        "products-by-category": (metrics.products_by_category, (products,)),
        "orders-by-status": (metrics.orders_by_status, (orders,)),
        "orders-over-time": (metrics.orders_over_time, (orders,)),
        "agent-stats": (metrics.agent_stats, (assistant,)),
        "top-questions": (metrics.top_questions, (messages.filter(role=Message.Role.USER),)),
    }
    if metric not in dispatch:
        raise NotFound("Chỉ số không tồn tại.")
    calculate, parameters = dispatch[metric]
    return Response(calculate(*parameters))
