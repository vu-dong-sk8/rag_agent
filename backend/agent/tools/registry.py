"""Schemas and explicit dispatch for the assistant's five tools."""

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable

from jsonschema import Draft7Validator

from .calculate_refund import REASON_RATES, calculate_refund
from .check_warranty import check_warranty
from .create_ticket import PRIORITIES, create_ticket
from .lookup_order import OrderRecord, lookup_order, verification_required
from .search_policy import CATEGORIES, search_policy


def _text(max_length: int, **constraints) -> dict:
    return {"type": "string", "minLength": 1, "maxLength": max_length, **constraints}


def _schema(name: str, description: str, fields: dict, required: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name, "description": description,
            "parameters": {"type": "object", "properties": fields, "required": required, "additionalProperties": False},
        },
    }


ORDER_CODE = _text(32, pattern=r"^[A-Za-z0-9-]+$")
TOOL_SCHEMAS = [
    _schema("search_policy", "Tìm bằng chứng về chính sách nội bộ TechZone.", {
        "query": _text(1000, description="Một ý cần tra, diễn đạt ngắn gọn theo nghĩa của câu hỏi và giữ chi tiết quyết định."),
        "category": _text(20, enum=list(CATEGORIES)),
    }, ["query"]),
    _schema("lookup_order", "Xác minh để đọc đơn bằng mã đơn và bốn số cuối do khách cung cấp.", {
        "order_code": ORDER_CODE, "phone_last4": _text(4, pattern=r"^[0-9]{4}$"),
    }, ["order_code", "phone_last4"]),
    _schema("check_warranty", "Tính hạn đổi trả và bảo hành của đơn vừa xác minh qua lookup_order.", {
        "order_code": ORDER_CODE,
    }, ["order_code"]),
    _schema("calculate_refund", "Ước tính hoàn tiền của đơn vừa xác minh. Chỉ dùng lý do khách nêu rõ.", {
        "order_code": ORDER_CODE, "reason": _text(40, enum=list(REASON_RATES)),
    }, ["order_code", "reason"]),
    _schema("create_ticket", "Chuyển yêu cầu cần nhân viên. Không ghi dữ liệu cá nhân vào ticket.", {
        "summary": _text(255), "reason": _text(255), "priority": _text(10, enum=list(PRIORITIES)),
    }, ["summary", "reason", "priority"]),
]
_VALIDATORS = {
    schema["function"]["name"]: Draft7Validator(schema["function"]["parameters"])
    for schema in TOOL_SCHEMAS
}


@dataclass
class ToolContext:
    index_dir: Path
    threshold: float | None
    today: date
    fetch_order: Callable[[str], OrderRecord | None]
    user_tokens: set[str]
    supplied_last4: set[str]
    verified_orders: dict[str, OrderRecord] = field(default_factory=dict)
    verification_attempted: bool = False


def run_tool(name: str, arguments: object, context: ToolContext) -> dict:
    """Validate JSON input and enforce verification before invoking order tools."""
    validator = _VALIDATORS.get(name)
    if validator is None:
        return {"ok": False, "error": "unknown_tool"}
    if not validator.is_valid(arguments):
        return {"ok": False, "error": "invalid_arguments"}
    if name == "search_policy":
        return search_policy(index_dir=context.index_dir, threshold=context.threshold, **arguments)
    if name == "lookup_order":
        code = arguments["order_code"].upper()
        if code not in context.user_tokens or arguments["phone_last4"] not in context.supplied_last4:
            return verification_required()
        if code in context.verified_orders:
            return lookup_order(**arguments, fetch_order=context.verified_orders.get, verified_orders=context.verified_orders)
        if context.verification_attempted:
            return {"ok": False, "error": "verification_failed", "message": "Vui lòng kiểm tra lại thông tin ở lượt sau."}
        context.verification_attempted = True
        return lookup_order(**arguments, fetch_order=context.fetch_order, verified_orders=context.verified_orders)
    if name == "check_warranty":
        return check_warranty(**arguments, verified_orders=context.verified_orders, today=context.today)
    if name == "calculate_refund":
        return calculate_refund(**arguments, verified_orders=context.verified_orders, today=context.today)
    return create_ticket(**arguments)
