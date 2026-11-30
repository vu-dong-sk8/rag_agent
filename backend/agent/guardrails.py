"""Deterministic checks for routing, privacy and evidence."""

import json
import os
import re
import unicodedata
from pathlib import Path

MAX_LOW_CONFIDENCE_TURNS = 3
DEFAULT_MAX_STEPS = 5

PHONE_OR_CARD = re.compile(r"(?<![\w-])\+?\d(?:[ .-]?\d){7,18}(?![\w-])")
FOUR_DIGITS = re.compile(r"(?<![\w-])[0-9]{4}(?![\w-])")
EMAIL = re.compile(r"[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}")
CREDENTIAL = re.compile(
    r"(?i)\b(?:otp|cvv|mật khẩu|password|mã pin)"
    r"(?:\s*(?:[:=]|\blà\b)\s*([\w@!#$-]{3,})|\s+([0-9]{3,8})\b)"
)
ORDER_TOPIC = re.compile(
    r"\b(?:tra(?: cứu)? đơn|kiểm tra đơn|tình trạng đơn|đơn (?:hàng )?(?:của tôi|của mình|của em)|"
    r"(?:đơn|mã)\s+[a-z0-9]+-[a-z0-9-]+|(?:tz|đh)-[0-9]+)\b", re.IGNORECASE
)
POLICY_TOPIC = re.compile(
    r"\b(?:chính sách|đổi trả|trả góp|hoàn tiền|trả lại|trả chiếc|bảo hành|sao lưu|"
    r"giao hàng|giao nội thành|đổi địa chỉ|giảm giá|voucher|thanh toán|vietqr|cod|"
    r"xóa thông tin|bốn số cuối|4 số cuối|hủy đơn|hóa đơn)\b", re.IGNORECASE,
)
HUMAN_REQUEST = re.compile(
    r"\b(?:gặp|nói chuyện với|liên hệ với|chuyển\s+(?:(?:tôi|em|mình)\s+)?(?:(?:qua|sang|cho)\s+)?|"
    r"cho (?:tôi |em |mình )?gặp|kết nối với)\s*"
    r"(?:nhân viên|người thật|bộ phận hỗ trợ|bộ phận chăm sóc khách hàng|tư vấn viên)\b",
    re.IGNORECASE,
)


def normalize_vietnamese(text: str) -> str:
    """Fold case and accents for matching common Vietnamese phrasing."""
    decomposed = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return " ".join("".join(char for char in decomposed if not unicodedata.combining(char)).split())


def mask_private(text: str, *, keep_last4: bool = False, keep_prices: bool = False) -> str:
    """Remove phone, card, email and verification details from stored messages."""
    def obscure(match: re.Match) -> str:
        after = text[match.end():]
        if keep_prices and (
            re.fullmatch(r"\d{4}-\d{2}-\d{2}", match.group())
            or re.match(r"\s*(?:VND\b|VNĐ\b|đồng\b|₫|đ\b)", after, flags=re.I)
        ):
            return match.group()
        return "[số đã ẩn]"

    cleaned = EMAIL.sub("[email đã ẩn]", PHONE_OR_CARD.sub(obscure, text))
    cleaned = CREDENTIAL.sub(
        lambda match: match.group(0)[:-len(match.group(1) or match.group(2))] + "[đã ẩn]", cleaned
    )
    if keep_last4:
        return cleaned
    if keep_prices:
        return FOUR_DIGITS.sub(
            lambda match: match.group() if re.match(r"\s*(?:VND\b|VNĐ\b|đồng\b|₫|đ\b)", cleaned[match.end():], re.I)
            else "[mã đã ẩn]", cleaned,
        )
    return FOUR_DIGITS.sub("[mã đã ẩn]", cleaned)


def supplied_credentials(current: str, history: list[dict]) -> tuple[set[str], set[str]]:
    safe_current = mask_private(current, keep_last4=True)
    known_text = " ".join([
        *(message["content"] for message in history if message["role"] == "user"),
        safe_current,
    ])
    return (
        {part.upper() for part in re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", known_text)},
        set(FOUR_DIGITS.findall(safe_current)),
    )


def wants_human(text: str) -> bool:
    match = HUMAN_REQUEST.search(text)
    if match is None:
        return False
    prefix = text[max(0, match.start() - 35):match.start()].casefold()
    return not re.search(r"\bkhông\s+(?:cần |muốn |phải )?$", prefix)


def retrieval_threshold(index_dir: Path) -> float | None:
    """Read the explicit override or a threshold measured for the current model."""
    configured = os.getenv("RETRIEVAL_THRESHOLD")
    try:
        if configured:
            threshold = float(configured)
        else:
            index = json.loads((index_dir / "manifest.json").read_text(encoding="utf-8"))
            calibration = json.loads((index_dir / "threshold.json").read_text(encoding="utf-8"))
            if calibration["model"] != index["model"]:
                return None
            threshold = float(calibration["threshold"])
    except (OSError, KeyError, ValueError, TypeError):
        return None
    return threshold if -1.0 <= threshold <= 1.0 else None


def should_escalate_low_confidence(previous_turns: int) -> bool:
    return previous_turns + 1 >= MAX_LOW_CONFIDENCE_TURNS


def with_citations(answer: str, sources: list[dict]) -> str:
    citations = "\n".join(f"(Nguồn: {source['title']}, mục {source['section']})" for source in sources)
    return f"{answer}\n\n{citations}" if citations else answer
