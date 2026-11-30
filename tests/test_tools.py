"""Unit tests for the five agent tools."""

from datetime import date, timedelta
from pathlib import Path

import pytest

from agent.tools.calculate_refund import calculate_refund
from agent.tools.check_warranty import check_warranty
from agent.tools.create_ticket import create_ticket
from agent.tools.lookup_order import OrderRecord, lookup_order
from agent.tools.registry import ToolContext, run_tool
from agent.tools.search_policy import search_policy

TODAY = date(2026, 11, 26)


def sample_order(age: int, status: str = "da_giao") -> OrderRecord:
    day = TODAY - timedelta(days=age)
    return OrderRecord("TZ-1001", "1201", status, day - timedelta(days=2), day, 10_000_000)


def test_lookup_protects_order_existence_and_private_fields() -> None:
    records = {"TZ-1001": sample_order(3)}
    verified = {}
    unknown = lookup_order("TZ-0000", "1201", records.get, verified)
    wrong = lookup_order("TZ-1001", "0000", records.get, verified)
    assert wrong == unknown
    assert not verified
    result = lookup_order("tz-1001", "1201", records.get, verified)
    assert result["ok"] and result["status"] == "da_giao"
    assert "phone_last4" not in result
    assert "1201" not in str(result)
    assert list(verified) == ["TZ-1001"]


@pytest.mark.parametrize(("age", "returns", "warranty"), [(0, True, True), (30, True, True), (31, False, True), (365, False, True), (366, False, False)])
def test_warranty_inclusive_cutoffs(age: int, returns: bool, warranty: bool) -> None:
    result = check_warranty("TZ-1001", {"TZ-1001": sample_order(age)}, TODAY)
    assert result["return_eligible"] == returns
    assert result["warranty_eligible"] == warranty
    assert result["days_since_delivery"] == age


def test_refund_requires_verified_order_and_applies_rules() -> None:
    assert calculate_refund("TZ-1001", "doi_y", {}, TODAY)["error"] == "verification_required"
    records = {"TZ-1001": sample_order(30)}
    assert calculate_refund("TZ-1001", "unknown", records, TODAY)["error"] == "reason_required"
    assert calculate_refund("TZ-1001", "doi_y", records, TODAY)["refund_amount"] == 8_000_000
    assert calculate_refund("TZ-1001", "loi_nha_san_xuat", records, TODAY)["refund_amount"] == 10_000_000
    assert calculate_refund("TZ-1001", "loi_nguoi_dung", records, TODAY)["refund_amount"] == 0
    records["TZ-1001"] = sample_order(31)
    assert calculate_refund("TZ-1001", "loi_nha_san_xuat", records, TODAY)["refund_amount"] == 0
    records["TZ-1001"] = sample_order(5, "hoan_tra")
    assert not check_warranty("TZ-1001", records, TODAY)["warranty_eligible"]


def test_search_policy_applies_configured_threshold(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("agent.tools.search_policy.search", lambda *args, **kwargs: [
        {"title": "Đổi trả", "section": "2", "score": 0.6, "heading": "Thời hạn", "category": "doi_tra"},
        {"title": "Đổi trả", "section": "1", "score": 0.4, "heading": "Phạm vi", "category": "doi_tra"},
    ])
    assert search_policy("hỏi", tmp_path, None)["error"] == "threshold_unavailable"
    weak = search_policy("hỏi", tmp_path, 0.65)
    assert weak["error"] == "low_retrieval_score" and not weak["passages"]
    assert weak["search_hints"][0] == {"heading": "Thời hạn", "category": "doi_tra"}
    assert [hit["section"] for hit in search_policy("hỏi", tmp_path, 0.5)["passages"]] == ["2"]


def test_create_ticket_validates_and_trims_arguments() -> None:
    assert not create_ticket("x", "y", "urgent")["ok"]
    result = create_ticket("  Kiểm tra đơn  ", "Khách yêu cầu", "normal")
    assert result["ticket"]["summary"] == "Kiểm tra đơn"


def test_registry_rejects_hallucinated_credentials_and_unknown_tool(tmp_path: Path) -> None:
    fetches = []

    def fetch(code: str) -> OrderRecord:
        fetches.append(code)
        return sample_order(3)

    context = ToolContext(tmp_path, None, TODAY, fetch, {"TZ-1001"}, {"9999"})
    assert run_tool("lookup_order", {"order_code": "TZ-1001", "phone_last4": "1201"}, context)["error"] == "verification_required"
    assert run_tool("lookup_order", {"order_code": "TZ-1001", "phone_last4": "invalid"}, context)["error"] == "invalid_arguments"
    assert run_tool("check_warranty", {"order_code": "TZ-1001"}, context)["error"] == "verification_required"
    assert run_tool("unlisted", {}, context)["error"] == "unknown_tool"
    assert not fetches
