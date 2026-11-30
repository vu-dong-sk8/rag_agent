"""Verify the caller before exposing the limited support view of an order."""

from dataclasses import dataclass, field
from datetime import date
from hmac import compare_digest
from typing import Callable

STATUS_LABELS = {
    "cho_xac_nhan": "Chờ xác nhận", "dang_giao": "Đang giao", "da_giao": "Đã giao",
    "da_huy": "Đã hủy", "hoan_tra": "Hoàn trả",
}


@dataclass(frozen=True)
class OrderRecord:
    order_code: str
    phone_last4: str = field(repr=False)
    status: str
    order_date: date
    delivered_date: date | None
    total_amount: int


def lookup_order(
    order_code: str, phone_last4: str, fetch_order: Callable[[str], OrderRecord | None],
    verified_orders: dict[str, OrderRecord],
) -> dict:
    """Use an identical failure for an unknown order and a failed phone check."""
    code = order_code.strip().upper()
    record = fetch_order(code)
    if record is None or not compare_digest(record.phone_last4, phone_last4):
        return {"ok": False, "error": "verification_failed", "message": "Mã đơn hoặc bốn số cuối chưa khớp."}
    verified_orders[code] = record
    return {
        "ok": True, "order_code": code, "status": record.status, "status_label": STATUS_LABELS[record.status],
        "order_date": record.order_date.isoformat(),
        "delivered_date": record.delivered_date.isoformat() if record.delivered_date else None,
        "total_amount": record.total_amount,
    }


def verification_required() -> dict:
    return {
        "ok": False, "error": "verification_required",
        "message": "Vui lòng cung cấp mã đơn và 4 số cuối điện thoại đặt hàng.",
    }
