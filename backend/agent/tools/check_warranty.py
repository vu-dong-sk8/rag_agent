"""Check return and warranty windows against the delivery date."""

import re
from datetime import date

from ..guardrails import ORDER_TOPIC, normalize_vietnamese
from .lookup_order import OrderRecord, verification_required

RETURN_DAYS = 30
WARRANTY_DAYS = 365

WARRANTY_SOURCE = {
    "title": "Chính sách bảo hành TechZone", "section": "1", "category": "bao_hanh", "version": "1.0",
    "source": "https://cellphones.com.vn/quy-che-hoat-dong-ung-dung-cellphones/chinh-sach-bao-hanh",
}
RETURN_WINDOW_SOURCE = {
    "title": "Chính sách đổi trả TechZone", "section": "2", "category": "doi_tra", "version": "1.0",
    "source": "https://cellphones.com.vn/huong-dan-huy-giao-dich-doi-tra",
}
WARRANTY_CONDITIONS_SOURCE = {**WARRANTY_SOURCE, "section": "2"}

RETURN_TERMS = r"(?:doi tra|doi hang|tra hang|hoan tra|doi may|doi dien thoai|tra lai (?:may|hang|dien thoai))"
RETURN_ELIGIBILITY = re.compile(
    rf"\b(?:(?:co|con|co the|co duoc|con duoc)\s+{RETURN_TERMS}|"
    rf"{RETURN_TERMS}\s+(?:duoc khong|duoc nua khong|khong)|(?:con|het|qua) han\s+{RETURN_TERMS})\b"
)
RETURN_DURATION = re.compile(
    rf"\b{RETURN_TERMS}(?:\s+(?:duoc trong|trong|la))?\s+(?:bao lau|bao nhieu ngay|may ngay)\b"
)
OTHER_POLICY_DETAILS = re.compile(
    r"\b(?:bao hanh|thu tuc|muc hoan|phi doi tra|hoan bao nhieu|bao nhieu tien|bao nhieu phan tram)\b|[0-9]\s*%"
)
TIME_REFERENCE = re.compile(
    r"(?<![\w.,/-])(?:(?P<qualifier>sau|qua|hon|tren|trong)\s+)?"
    r"(?:ngay thu\s+(?P<ordinal>[0-9]{1,4})|(?P<days>[0-9]{1,4})\s+ngay)\b"
)
INFORMAL_TIME_REFERENCE = re.compile(
    rf"\b(?P<qualifier>sau|qua|hon|tren)\s+(?P<days>[0-9]{{1,4}})"
    rf"(?=\s*[,!?]?\s*(?:(?:thi|co|con)\s+)*{RETURN_TERMS}\b|\s*[?!.]*$)"
)
AMBIGUOUS_TIME = re.compile(
    r"\b(?:tu|duoi|truoc|khoang|tam|toi da|it nhat|khong qua)\s+[0-9]|"
    r"[0-9]\s*(?:[/.,–-]|den|toi|hoac)\s*[0-9]"
)
DAMAGE = re.compile(r"\b(?:hu|hong|loi ky thuat|loi nha san xuat|roi vo|rot vo|vao nuoc)\b")
AFTER_TERMS = {"sau", "qua", "hon", "tren"}


def return_window_answer(question: str) -> tuple[str, list[dict]] | None:
    """Resolve public return questions with one unambiguous duration."""
    if ORDER_TOPIC.search(question):
        return None
    normalized = normalize_vietnamese(question)
    if OTHER_POLICY_DETAILS.search(normalized):
        return None
    references = list(TIME_REFERENCE.finditer(normalized))
    if not references:
        references = list(INFORMAL_TIME_REFERENCE.finditer(normalized))
    if len(references) > 1 or AMBIGUOUS_TIME.search(normalized):
        return None

    deadline = f"TechZone nhận yêu cầu đổi trả đến hết ngày thứ {RETURN_DAYS} kể từ lúc bạn nhận máy."
    if not references and RETURN_DURATION.search(normalized):
        return deadline, [RETURN_WINDOW_SOURCE]
    if not references or not RETURN_ELIGIBILITY.search(normalized):
        return None

    reference = references[0].groupdict()
    count = int(reference.get("ordinal") or reference["days"])
    qualifier = reference["qualifier"]
    elapsed = count + 1 if qualifier in AFTER_TERMS else count
    if qualifier == "trong" and count > RETURN_DAYS:
        return f"{deadline} Từ ngày thứ {RETURN_DAYS + 1} trở đi là quá hạn rồi.", [RETURN_WINDOW_SOURCE]
    if elapsed <= RETURN_DAYS:
        opening = (
            "Bạn vẫn có thể gửi yêu cầu nếu chưa qua hạn."
            if qualifier in AFTER_TERMS else "Bạn vẫn còn hạn gửi yêu cầu đổi trả."
        )
        return (
            f"{opening} {deadline} Việc đổi trả còn tùy lý do và tình trạng máy.",
            [RETURN_WINDOW_SOURCE],
        )

    when = (
        f"đã qua {count} ngày kể từ lúc bạn nhận máy"
        if qualifier in AFTER_TERMS else f"bạn đã nhận máy được {count} ngày"
    )
    answer = f"Nếu {when} thì đã quá hạn đổi trả rồi."
    if count == RETURN_DAYS:
        answer += f" Bạn vẫn có thể gửi yêu cầu vào đúng ngày thứ {RETURN_DAYS}."
    else:
        answer += f" TechZone nhận yêu cầu đến hết ngày thứ {RETURN_DAYS}."
    if not DAMAGE.search(normalized):
        return answer, [RETURN_WINDOW_SOURCE]
    if elapsed > WARRANTY_DAYS:
        return (
            f"{answer} Máy cũng đã quá hạn bảo hành kỹ thuật tiêu chuẩn {WARRANTY_DAYS} ngày.",
            [RETURN_WINDOW_SOURCE, WARRANTY_SOURCE],
        )
    return (
        f"{answer} Nếu máy hư do lỗi kỹ thuật tự phát và bạn nhận máy chưa quá {WARRANTY_DAYS} ngày, "
        "bạn có thể mang máy đến kiểm tra bảo hành. Rơi vỡ hoặc vào nước nằm ngoài bảo hành tiêu chuẩn.",
        [RETURN_WINDOW_SOURCE, WARRANTY_SOURCE, WARRANTY_CONDITIONS_SOURCE],
    )


def days_since_delivery(order: OrderRecord, today: date) -> int | None:
    if order.status != "da_giao" or not order.delivered_date or order.delivered_date > today:
        return None
    return (today - order.delivered_date).days


def check_warranty(order_code: str, verified_orders: dict[str, OrderRecord], today: date) -> dict:
    """Calculate inclusive windows for a verified, successfully delivered order."""
    order = verified_orders.get(order_code.strip().upper())
    if order is None:
        return verification_required()
    elapsed = days_since_delivery(order, today)
    return {
        "ok": True, "order_code": order.order_code, "status": order.status, "days_since_delivery": elapsed,
        "return_days": RETURN_DAYS, "warranty_days": WARRANTY_DAYS,
        "return_eligible": elapsed is not None and elapsed <= RETURN_DAYS,
        "warranty_eligible": elapsed is not None and elapsed <= WARRANTY_DAYS,
        "message": (
            "Đơn chưa có ngày giao hợp lệ hoặc đã hoàn/hủy." if elapsed is None
            else "Kết quả dựa trên thời hạn tiêu chuẩn. Nhân viên kiểm tra điều kiện kỹ thuật."
        ),
        "sources": [WARRANTY_SOURCE, RETURN_WINDOW_SOURCE],
    }
