"""Aggregations for the staff dashboard."""

import re
from collections import Counter

import pandas as pd
from django.db.models import Avg, Count, Q, QuerySet, Sum

from apps.chat.models import Message, ToolCall

PRICE_BANDS = ["Dưới 5 triệu", "5–<10 triệu", "10–<20 triệu", "20–<40 triệu", "Từ 40 triệu"]


def overview(products: QuerySet, orders: QuerySet, messages: QuerySet) -> dict:
    catalog = products.aggregate(product_count=Count("pk"), average_price=Avg("price"))
    turns = messages.aggregate(total=Count("pk"), escalated=Count("pk", filter=Q(escalated=True)))
    return {
        "product_count": catalog["product_count"],
        "average_price": round(catalog["average_price"] or 0),
        "order_count": orders.count(),
        "escalation_rate": turns["escalated"] / turns["total"] if turns["total"] else 0.0,
    }


def price_by_brand(products: QuerySet) -> list[dict]:
    return list(products.values("brand").annotate(
        average_price=Avg("price"), count=Count("pk")
    ).order_by("-count", "brand"))


def price_distribution(products: QuerySet) -> list[dict]:
    prices = pd.Series(list(products.values_list("price", flat=True)), dtype="int64")
    bands = pd.cut(prices, bins=[0, 5e6, 10e6, 20e6, 40e6, float("inf")], labels=PRICE_BANDS, right=False)
    counts = bands.value_counts(sort=False)
    return [{"band": band, "count": int(counts[band])} for band in PRICE_BANDS]


def products_by_category(products: QuerySet) -> list[dict]:
    return list(products.values("category").annotate(count=Count("pk")).order_by("category"))


def orders_by_status(orders: QuerySet) -> list[dict]:
    return list(orders.values("status").annotate(count=Count("pk")).order_by("status"))


def orders_over_time(orders: QuerySet) -> list[dict]:
    return list(orders.values("order_date").annotate(
        count=Count("pk"), order_value=Sum("total_amount")
    ).order_by("order_date"))


def agent_stats(messages: QuerySet) -> dict:
    metrics = messages.aggregate(turns=Count("id"), escalated=Count("id", filter=Q(escalated=True)), latency=Avg("latency_ms"))
    tools = list(ToolCall.objects.filter(message__in=messages).values("tool_name").annotate(
        count=Count("pk")
    ).order_by("-count", "tool_name"))
    turns = metrics["turns"]
    return {
        "turns": turns,
        "escalated": metrics["escalated"],
        "escalation_rate": metrics["escalated"] / turns if turns else 0.0,
        "average_steps": sum(tool["count"] for tool in tools) / turns if turns else 0.0,
        "average_latency_ms": round(metrics["latency"] or 0),
        "most_used_tool": tools[0]["tool_name"] if tools else None,
        "tools": tools,
    }


def top_questions(messages: QuerySet) -> list[dict]:
    questions = messages.values_list("content", flat=True).iterator()
    counts = Counter(
        re.sub(r"\s+", " ", re.sub(r"\d+", "[số]", question.casefold())).strip().rstrip("?!.")[:180]
        for question in questions
    )
    return [{"question": question, "count": count} for question, count in counts.most_common(10) if question]


def by_date(queryset: QuerySet, field: str, options: dict) -> QuerySet:
    for suffix in ("from", "to"):
        date = options.get(f"date_{suffix}")
        if date:
            lookup = "gte" if suffix == "from" else "lte"
            queryset = queryset.filter(**{f"{field}__{lookup}": date})
    return queryset
