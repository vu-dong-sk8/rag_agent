"""Verify deterministic guardrails and multi-step reasoning with a scripted LLM."""

import json
from pathlib import Path

import pytest

from agent.graph import run_agent
from agent.guardrails import mask_private, retrieval_threshold, wants_human
from agent.llm import FunctionCall, LLMError, LLMReply
from agent.rag.chunking import Chunk
from agent.rag.vector_store import VectorStore
from agent.tools.check_warranty import return_window_answer
from tests.test_tools import TODAY, sample_order


class ScriptedLLM:
    def __init__(self, *replies: LLMReply) -> None:
        self.replies = iter(replies)
        self.messages = []

    def complete(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        self.messages = list(messages)
        assert len(tools) in {0, 5}
        return next(self.replies)


def tool_reply(name: str, **arguments) -> LLMReply:
    return LLMReply("", (FunctionCall(name, name, json.dumps(arguments)),))


def test_handoff_and_private_masking() -> None:
    assert wants_human("Cho mình gặp nhân viên nhé")
    assert wants_human("Chuyển tôi qua nhân viên hỗ trợ")
    assert not wants_human("Không cần gặp nhân viên")
    text = mask_private("Mã đơn TZ-1001, cuối 1201, số +84 908 123 456, OTP: 984312, email a@b.com")
    assert "TZ-1001" in text and "1201" not in text and "984312" not in text and "a@b.com" not in text
    assert "8.000.000 ₫" in mask_private("Dự kiến 8.000.000 ₫", keep_prices=True)


def test_read_measured_threshold(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("RETRIEVAL_THRESHOLD", raising=False)
    assert retrieval_threshold(tmp_path) is None
    (tmp_path / "manifest.json").write_text('{"model":"BAAI/bge-m3"}', encoding="utf-8")
    (tmp_path / "threshold.json").write_text('{"model":"BAAI/bge-m3","threshold":0.51}', encoding="utf-8")
    assert retrieval_threshold(tmp_path) == 0.51
    monkeypatch.setenv("RETRIEVAL_THRESHOLD", "0.63")
    assert retrieval_threshold(tmp_path) == 0.63


def test_verify_then_calculate_refund(tmp_path: Path) -> None:
    llm = ScriptedLLM(
        tool_reply("lookup_order", order_code="TZ-1001", phone_last4="1201"),
        tool_reply("calculate_refund", order_code="TZ-1001", reason="doi_y"),
        LLMReply("TRALOI: Dự kiến 8.000.000 đồng, bằng 80% giá trị đơn."),
    )
    result = run_agent(
        "Đơn TZ-1001, cuối 1201. Tôi đổi ý và muốn tính hoàn tiền.", [],
        llm, tmp_path, {"TZ-1001": sample_order(3)}.get, TODAY,
    )
    assert [trace.name for trace in result.tool_calls] == ["lookup_order", "calculate_refund"]
    assert result.tool_calls[0].arguments["phone_last4"] == "[đã ẩn]"
    assert "8.000.000 đồng" in result.answer
    assert "(Nguồn: Chính sách đổi trả TechZone, mục 2.1)" in result.answer
    assert llm.messages[-1]["role"] == "tool"


def test_no_private_order_answer_without_verification(tmp_path: Path) -> None:
    llm = ScriptedLLM(LLMReply("TRALOI: Đơn đã giao, tổng tiền 12.000.000 đồng."))
    result = run_agent("Đơn TZ-1001 đâu rồi?", [], llm, tmp_path, lambda _: None, TODAY)
    assert "4 số cuối" in result.answer
    assert "đã giao" not in result.answer


@pytest.mark.parametrize("question", [
    "Đơn TZ-1001 mua được 60 ngày có đổi trả không?",
    "iPhone 15 có đổi trả được không?",
    "Mua máy 20 ngày có đổi trả và được hoàn bao nhiêu tiền?",
    "Mua máy sau 25 đến 35 ngày có đổi trả được không?",
])
def test_return_window_rule_leaves_other_questions_to_agent(question) -> None:
    assert return_window_answer(question) is None


def test_policy_can_recover_from_unnecessary_clarification(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("agent.tools.registry.search_policy", lambda **kwargs: {
        "ok": True, "passages": [{"title": "Bảo hành", "section": "2.1", "text": "Sao lưu máy"}],
    })
    llm = ScriptedLLM(
        LLMReply("HOILAI: Vui lòng cho biết mã đơn."),
        tool_reply("search_policy", query="Có cần sao lưu trước khi bảo hành không?"),
        LLMReply("TRALOI: Bạn cần sao lưu trước khi mang máy đi bảo hành."),
    )
    result = run_agent("Có cần sao lưu trước khi bảo hành không?", [], llm, tmp_path, lambda _: None, TODAY)
    assert [trace.name for trace in result.tool_calls] == ["search_policy"]
    assert "(Nguồn: Bảo hành, mục 2.1)" in result.answer


def test_policy_answer_requires_evidence_even_when_worded_indirectly(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("agent.tools.registry.search_policy", lambda **kwargs: {
        "ok": True, "passages": [{"title": "Giao nhận", "section": "2", "text": "Được từ chối nhận kiện móp."}],
    })
    llm = ScriptedLLM(
        LLMReply("TRALOI: Bạn phải nhận hàng."),
        tool_reply("search_policy", query="bao bì bất thường khi nhận kiện hàng"),
        LLMReply("TRALOI: Bạn có thể từ chối nhận kiện bị móp."),
    )

    result = run_agent("Kiện tới nơi bị móp thì sao nhỉ?", [], llm, tmp_path, lambda _: None, TODAY)

    assert [trace.name for trace in result.tool_calls] == ["search_policy"]
    assert "từ chối nhận" in result.answer and result.sources


def test_uncertain_agent_can_use_semantic_policy_context(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("agent.tools.registry.search_policy", lambda **kwargs: {
        "ok": True, "passages": [{"title": "Bảo mật", "section": "3", "text": "Nhân viên xác minh riêng."}],
    })
    llm = ScriptedLLM(
        LLMReply("KHONGCHAC: Mình chưa rõ cách xử lý."),
        LLMReply("TRALOI: Nhân viên có thể xác minh riêng cho bạn."),
    )
    question = "Số đặt mua cũ đã mất rồi, bên bạn có cách nào xác minh giúp mình không?"

    result = run_agent(question, [], llm, tmp_path, lambda _: None, TODAY)

    assert result.tool_calls[0].arguments == {"query": question}
    assert llm.messages[-1]["role"] == "tool"
    assert "xác minh riêng" in result.answer and result.sources


@pytest.fixture
def privacy_index(monkeypatch) -> None:
    chunks = (
        Chunk(
            "8", "Chính sách bảo mật TechZone", "bao_mat", "1.0", "2026-11-26", "", "1",
            "Dữ liệu dùng khi hỗ trợ", None, "Mục đích | Thông tin\nXác minh đơn | Mã đơn và bốn số cuối",
            is_table=True,
        ),
        Chunk(
            "8", "Chính sách bảo mật TechZone", "bao_mat", "1.0", "2026-11-26", "", "2",
            "Dữ liệu nhạy cảm", None, "Không gửi mật khẩu hoặc OTP trong chat.",
        ),
        Chunk(
            "9", "Chính sách thanh toán TechZone", "thanh_toan", "1.0", "2026-11-26", "", "1",
            "Phương thức thanh toán", None, "Hình thức | Điều kiện\nCOD | Đơn đủ điều kiện",
            is_table=True,
        ),
    )
    monkeypatch.setattr("agent.tools.search_policy.open_index", lambda path: VectorStore(None, chunks, "test"))


def test_policy_topic_gets_an_overview_when_direct_retrieval_is_weak(tmp_path: Path, monkeypatch, privacy_index) -> None:
    monkeypatch.setattr("agent.tools.registry.search_policy", lambda **kwargs: {
        "ok": False, "error": "low_retrieval_score", "best_score": 0.32, "passages": [],
    })
    question = "bảo mật pass word dduocj bao lâu"
    llm = ScriptedLLM(tool_reply("search_policy", query=question), LLMReply("PHAMVI: Thiếu thông tin cụ thể."))
    result = run_agent(question, [], llm, tmp_path, lambda _: None, TODAY, previous_low_confidence=2)

    assert not result.escalated and not result.low_confidence
    assert "chưa xác nhận được" in result.answer
    assert "Xác minh đơn" in result.answer
    assert "Không gửi mật khẩu hoặc OTP trong chat" in result.answer
    assert {source["category"] for source in result.sources} == {"bao_mat"}
    assert "(Nguồn: Chính sách bảo mật TechZone, mục 2)" in result.answer
    assert result.tool_calls[-1].name == "policy_overview"


@pytest.mark.parametrize("reply", [
    "HOILAI: Mình chưa tìm thấy. Bạn muốn hỏi về điều gì?",
    "PHAMVI: Chính sách bảo mật không có chi tiết này.",
    "TRALOI: Mình chưa tìm thấy chính sách có tên như bạn hỏi.",
])
def test_policy_overview_replaces_generic_replies_in_known_topic(tmp_path: Path, monkeypatch, privacy_index, reply) -> None:
    monkeypatch.setattr("agent.tools.registry.search_policy", lambda **kwargs: {
        "ok": True, "passages": [{"title": "Bảo mật", "section": "1"}],
    })
    question = "bảo mat tay la sao?"
    llm = ScriptedLLM(tool_reply("search_policy", query=question), LLMReply(reply))
    result = run_agent(question, [], llm, tmp_path, lambda _: None, TODAY)

    assert "Dữ liệu nhạy cảm" in result.answer
    assert "(Nguồn: Chính sách bảo mật TechZone, mục 1)" in result.answer
    assert not result.escalated


def test_provider_limit_still_returns_indexed_policy_guidance(tmp_path: Path, privacy_index) -> None:
    class RateLimitedLLM:
        def complete(self, messages: list[dict], tools: list[dict]) -> LLMReply:
            raise LLMError("Rate limited", 429)

    result = run_agent("Mật khẩu có thời hạn bao lâu?", [], RateLimitedLLM(), tmp_path, lambda _: None, TODAY)

    assert result.provider_error == "http_429"
    assert "chưa xác nhận được" in result.answer
    assert "Dữ liệu nhạy cảm" in result.answer
    assert result.sources and not result.escalated


def test_agent_rephrases_after_weak_search_and_keeps_partial_answer(tmp_path: Path, monkeypatch) -> None:
    responses = iter((
        {"ok": False, "error": "low_retrieval_score", "passages": []},
        {"ok": True, "passages": [{"title": "Chính sách vận chuyển TechZone", "section": "2",
                                    "text": "Nội thành dự kiến 1–2 ngày làm việc."}]},
    ))
    monkeypatch.setattr("agent.tools.registry.search_policy", lambda **kwargs: next(responses))
    llm = ScriptedLLM(
        tool_reply("search_policy", query="đơn bao giờ đến và thu thêm phí gì"),
        tool_reply("search_policy", query="thời gian giao nội thành"),
        LLMReply("TRALOI: Nội thành dự kiến 1–2 ngày làm việc. Tài liệu chưa nêu rõ phí phát sinh."),
    )
    result = run_agent("Mình đợi hàng trong thành phố, bao lâu và phụ thu thế nào?", [], llm, tmp_path, lambda _: None, TODAY)
    assert "1–2 ngày làm việc" in result.answer and "chưa nêu rõ phí phát sinh" in result.answer
    assert [trace.success for trace in result.tool_calls] == [False, True]
    assert result.sources and not result.escalated


def test_repeating_policy_query_does_not_repeat_retrieval(tmp_path: Path, monkeypatch) -> None:
    calls = []

    def search_once(**arguments):
        calls.append(arguments["query"])
        return {"ok": True, "passages": [{"title": "Giao nhận", "section": "1", "text": "Nhân viên xác nhận địa chỉ."}]}

    monkeypatch.setattr("agent.tools.registry.search_policy", search_once)
    llm = ScriptedLLM(
        tool_reply("search_policy", query="đổi nơi nhận"),
        tool_reply("search_policy", query="Đổi  nơi nhận"),
        tool_reply("search_policy", query="Đổi nơi nhận"),
        LLMReply("TRALOI: Nhân viên xác nhận địa chỉ giúp bạn."),
    )
    result = run_agent("Đổi nơi nhận thế nào?", [], llm, tmp_path, lambda _: None, TODAY)

    assert calls == ["đổi nơi nhận"]
    assert "Đã hết lượt tra cứu" in llm.messages[0]["content"]
    assert "Nhân viên xác nhận" in result.answer and result.sources


@pytest.mark.parametrize("corrected_reply", [
    "TRALOI: Chính sách công bố mức 80% khi đủ điều kiện. Các trường hợp khác cần nhân viên xác nhận.",
    "TRALOI: Có thể bị trừ 12–20%.",
])
def test_policy_does_not_publish_unsupported_percentage_ranges(tmp_path: Path, monkeypatch, corrected_reply) -> None:
    passage = "Mức dự kiến 80% khi đủ điều kiện. Ngoại lệ cần nhân viên xác nhận."
    monkeypatch.setattr("agent.tools.registry.search_policy", lambda **kwargs: {
        "ok": True, "passages": [{"title": "Chính sách", "section": "2", "text": passage}],
    })
    llm = ScriptedLLM(
        tool_reply("search_policy", query="điều kiện và các mức dự kiến"),
        LLMReply("TRALOI: Trường hợp này có thể bị trừ 15–20%."),
        LLMReply(corrected_reply),
    )
    result = run_agent("Nếu trường hợp của mình thuộc ngoại lệ thì sao?", [], llm, tmp_path, lambda _: None, TODAY)

    assert "15" not in result.answer and "12" not in result.answer
    assert "80%" in result.answer and "nhân viên xác nhận" in result.answer
    assert result.sources and not result.escalated


def test_unverified_order_does_not_hide_grounded_public_answer(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("agent.tools.registry.search_policy", lambda **kwargs: {
        "ok": True, "passages": [{
            "title": "Chính sách bảo mật TechZone", "section": "3",
            "text": "Nhân viên hỗ trợ qua quy trình xác minh riêng.",
        }],
    })
    llm = ScriptedLLM(
        tool_reply("lookup_order", order_code="TZ-1001", phone_last4="9999"),
        tool_reply("search_policy", query="quên số xác minh đơn hàng"),
        LLMReply("TRALOI: Đơn của bạn đang giao. Nhân viên có thể hỗ trợ xác minh riêng."),
    )
    question = "Kiểm tra TZ-1001, số cuối 9999. Một đơn khác thì mình không nhớ số cuối, làm sao?"
    result = run_agent(question, [], llm, tmp_path, lambda _: None, TODAY)
    assert "chưa khớp" in result.answer and "quy trình xác minh riêng" in result.answer
    assert "đang giao" not in result.answer
    assert result.sources and not result.escalated


def test_tool_markup_is_not_displayed_when_agent_reaches_step_limit(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("agent.tools.registry.search_policy", lambda **kwargs: {
        "ok": True, "passages": [{"title": "Giao nhận", "section": "1", "text": "Nhân viên xác nhận địa chỉ."}],
    })
    llm = ScriptedLLM(
        tool_reply("search_policy", query="thay đổi nơi nhận"),
        LLMReply("<tool_call>\n<function=search_policy>\n</tool_call>"),
    )
    result = run_agent("Đổi nơi nhận thế nào?", [], llm, tmp_path, lambda _: None, TODAY, max_steps=1)

    assert "Nhân viên xác nhận địa chỉ" in result.answer and result.sources
    assert "<tool_call>" not in result.answer and not result.escalated


def test_verified_order_does_not_ground_separate_policy_claims(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("agent.tools.registry.search_policy", lambda **kwargs: {
        "ok": False, "error": "low_retrieval_score", "passages": [],
    })
    llm = ScriptedLLM(
        tool_reply("lookup_order", order_code="TZ-1001", phone_last4="1201"),
        tool_reply("search_policy", query="hướng xử lý kiện giao bị móp"),
        LLMReply("TRALOI: Đơn đã giao. Cửa hàng sẽ hoàn lại tiền trong 3 ngày."),
    )
    question = "Đơn TZ-1001, đuôi 1201. Xem đơn giúp mình, kiện hàng bị móp thì xử lý sao?"
    result = run_agent(question, [], llm, tmp_path, lambda _: sample_order(3), TODAY)

    assert "đã giao" in result.answer and "chưa xác nhận được phần chính sách" in result.answer
    assert "3 ngày" not in result.answer and not result.escalated


def test_third_uncertain_turn_hands_off(tmp_path: Path) -> None:
    llm = ScriptedLLM(LLMReply("KHONGCHAC: Ngoài phạm vi."))
    result = run_agent("Giải phương trình này", [], llm, tmp_path, lambda _: None, TODAY, previous_low_confidence=2)
    assert result.escalated and result.low_confidence
    assert result.tool_calls[-1].name == "create_ticket"


def test_low_retrieval_and_step_limit_handoff(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("agent.tools.registry.search_policy", lambda **kwargs: {"ok": False, "error": "low_retrieval_score"})
    llm = ScriptedLLM(tool_reply("search_policy", query="hỏi xa chủ đề"), LLMReply("KHONGCHAC: Ngoài phạm vi."))
    result = run_agent("Hỏi ngoài phạm vi", [], llm, tmp_path, lambda _: None, TODAY)
    assert result.escalated and result.tool_calls[0].name == "search_policy"
    assert not result.sources

    llm = ScriptedLLM(tool_reply("check_warranty", order_code="TZ-1001"), tool_reply("check_warranty", order_code="TZ-1001"))
    limited = run_agent("Kiểm tra đơn TZ-1001", [], llm, tmp_path, lambda _: None, TODAY, max_steps=1)
    assert [trace.name for trace in limited.tool_calls] == ["check_warranty", "create_ticket"]
