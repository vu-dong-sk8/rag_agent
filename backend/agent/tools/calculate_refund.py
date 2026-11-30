"""Estimate a refund from the verified purchase value and policy rules."""

from datetime import date

from .check_warranty import RETURN_DAYS, RETURN_WINDOW_SOURCE, days_since_delivery
from .lookup_order import OrderRecord, verification_required

REASON_RATES = {"loi_nha_san_xuat": 100, "doi_y": 80, "loi_nguoi_dung": 0}
REFUND_SOURCES = [
    {**RETURN_WINDOW_SOURCE, "section": section}
    for section in ("2", "2.1", "2.2")
]


def calculate_refund(order_code: str, reason: str, verified_orders: dict[str, OrderRecord], today: date) -> dict:
    """Return a VND estimate, distinguishing unknown reasons from ineligible orders."""
    order = verified_orders.get(order_code.strip().upper())
    if order is None:
        return verification_required()
    if reason not in REASON_RATES:
        return {
            "ok": False, "error": "reason_required",
            "message": "Vui lòng nêu lý do đổi trả hoặc yêu cầu nhân viên kiểm tra.",
        }
    elapsed = days_since_delivery(order, today)
    within_window = elapsed is not None and elapsed <= RETURN_DAYS
    rate = REASON_RATES[reason] if within_window else 0
    return {
        "ok": True, "order_code": order.order_code, "reason": reason, "days_since_delivery": elapsed,
        "within_return_window": within_window, "refund_rate_pct": rate,
        "refund_amount": (order.total_amount * rate + 50) // 100, "currency": "VND",
        "estimate_only": True, "sources": REFUND_SOURCES,
    }
