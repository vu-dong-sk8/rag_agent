"""Django integration tests through the regular REST routes."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from io import BytesIO
from threading import Event
from uuid import uuid4
from wave import open as open_wave

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from docx import Document
from PIL import Image
from rest_framework.test import APIClient

from agent.llm import ChatCompletionsLLM, LLMError, LLMReply
from apps.chat.models import Message, ToolCall
from apps.chat.views import recent_history
from apps.orders.models import OrderItem
from apps.tickets.models import Ticket
from tests.test_guardrails import ScriptedLLM, tool_reply

pytestmark = pytest.mark.django_db


@pytest.fixture
def api(settings, tmp_path) -> APIClient:
    settings.DEBUG = True
    settings.ADMIN_API_TOKEN = ""
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.FAISS_INDEX_PATH = tmp_path / "index"
    return APIClient()


@pytest.fixture
def product(api) -> dict:
    response = api.post("/api/products/", {
        "name": "Laptop minh họa", "brand": "DemoBrand", "category": "laptop", "price": 10_000_000,
    }, format="json")
    assert response.status_code == 201, response.data
    return response.data


def test_product_crud_search_filters_and_pagination(api, product) -> None:
    response = api.get("/api/products/", {
        "search": "Laptop", "category": "laptop", "brand": "demobrand", "min_price": 5_000_000, "ordering": "-price",
    })
    assert response.status_code == 200 and response.data["count"] == 1
    assert api.get("/api/products/", {"min_price": 300, "max_price": 200}).status_code == 400
    url = f"/api/products/{product['id']}/"
    assert api.patch(url, {"stock": 12}, format="json").data["stock"] == 12
    assert api.delete(url).status_code == 204
    assert api.get(url).status_code == 404


def test_nested_order_crud_and_atomic_totals(api, product) -> None:
    payload = {
        "order_code": "tz-1001", "customer_name": "Khách mô phỏng", "customer_phone": "0000001201",
        "status": "cho_xac_nhan", "order_date": date.today().isoformat(),
        "items": [{"product": product["id"], "quantity": 2, "unit_price": 10_000_000}],
    }
    response = api.post("/api/orders/", payload, format="json")
    assert response.status_code == 201, response.data
    assert response.data["order_code"] == "TZ-1001" and response.data["total_amount"] == 20_000_000
    url = f"/api/orders/{response.data['id']}/"
    assert api.patch(url, {"status": "da_giao"}, format="json").status_code == 400
    assert api.patch(url, {"items": [{"quantity": 3}]}, format="json").status_code == 400
    assert OrderItem.objects.get().quantity == 2
    assert api.patch(url, {"items": [{"product": product["id"], "quantity": 3, "unit_price": 9_000_000}]}, format="json").data["total_amount"] == 27_000_000
    assert api.get("/api/orders/", {"search": "TZ-1001", "status": "cho_xac_nhan"}).data["count"] == 1
    assert api.delete(f"/api/products/{product['id']}/").status_code == 409
    assert api.delete(url).status_code == 204


def test_staff_routes_require_configured_token(api, settings) -> None:
    settings.ADMIN_API_TOKEN = "local-test-token"
    assert api.get("/api/products/").status_code in (401, 403)
    assert api.get("/api/products/", HTTP_AUTHORIZATION="Bearer local-test-token").status_code == 200
    assert api.get("/api/health/").status_code == 200


def test_document_upload_search_validation_and_analytics(api, product, monkeypatch) -> None:
    buffer = BytesIO()
    doc = Document()
    doc.add_heading("1. Test", 1)
    doc.add_paragraph("Dữ liệu tài liệu thử.")
    doc.save(buffer)
    data = {"title": "Tài liệu mới", "category": "faq", "version": "1.0", "effective_date": "2026-01-01"}
    bad_upload = SimpleUploadedFile("invalid.pdf", b"not a pdf")
    assert api.post("/api/documents/", {**data, "file": bad_upload}).status_code == 400
    upload = SimpleUploadedFile("policy.docx", buffer.getvalue())
    created = api.post("/api/documents/", {**data, "file": upload})
    assert created.status_code == 201, created.data

    def reindex(documents, index_dir, on_publish):
        manifest = {"chunks": 1, "documents": [documents[0].doc_id]}
        on_publish(manifest)
        return manifest

    monkeypatch.setattr("apps.knowledge.views.build_index", reindex)
    assert api.post("/api/documents/reindex/").status_code == 200
    assert api.get("/api/documents/").data["results"][0]["is_indexed"]
    assert api.get("/api/analytics/overview/", {"category": "laptop"}).data["product_count"] == 1
    assert api.get("/api/analytics/price-distribution/").data[2]["count"] == 1
    assert api.get("/api/analytics/overview/", {"date_from": "2026-11-26", "date_to": "2026-10-26"}).status_code == 400


def test_chat_handoff_logs_and_ticket_crud(api, monkeypatch, settings) -> None:
    settings.MEDIA_ROOT = str(settings.MEDIA_ROOT)
    monkeypatch.setattr("apps.chat.views.configured_llm", ScriptedLLM)
    bad = api.post("/api/chat/", {"session_id": "bad", "message": "Xin chào"}, format="json")
    assert bad.status_code == 400
    response = api.post("/api/chat/", {
        "session_id": str(uuid4()), "message": "Cho tôi gặp nhân viên, số liên hệ 0000001201",
    }, format="json")
    assert response.status_code == 200 and response.data["escalated"]
    assert Message.objects.count() == 2
    assert "0000001201" not in Message.objects.get(role="user").content
    assert ToolCall.objects.get(tool_name="create_ticket").result["ticket_id"] == response.data["ticket_id"]
    ticket = Ticket.objects.get(pk=response.data["ticket_id"])
    assert "0000001201" not in ticket.summary
    assert api.get("/api/tickets/", {"status": "open", "search": "nhân viên"}).data["count"] == 1
    url = f"/api/tickets/{ticket.id}/"
    assert api.patch(url, {"status": "closed"}, format="json").data["status"] == "closed"
    assert api.get("/api/analytics/agent-stats/").data["escalation_rate"] == 1
    assert api.delete(url).status_code == 204


def test_chat_order_verification_and_trace_redaction(api, product, monkeypatch) -> None:
    payload = {
        "order_code": "TZ-1001", "customer_name": "Khách mô phỏng", "customer_phone": "0000001201",
        "status": "cho_xac_nhan", "order_date": date.today().isoformat(),
        "items": [{"product": product["id"], "quantity": 1, "unit_price": 10_000_000}],
    }
    assert api.post("/api/orders/", payload, format="json").status_code == 201
    llm = ScriptedLLM(
        tool_reply("lookup_order", order_code="TZ-1001", phone_last4="1201"),
        LLMReply("TRALOI: Đơn đang chờ xác nhận."),
    )
    monkeypatch.setattr("apps.chat.views.configured_llm", lambda: llm)
    user = {"session_id": str(uuid4()), "message": "Xem đơn TZ-1001, bốn số cuối 1201"}
    response = api.post("/api/chat/", user, format="json")
    assert "chờ xác nhận" in response.data["answer"]
    assert "1201" not in str(response.data)
    assert ToolCall.objects.get(tool_name="lookup_order").arguments["phone_last4"] == "[đã ẩn]"
    saved_message = Message.objects.get(role="user")
    assert "1201" not in saved_message.content
    assert recent_history(saved_message.conversation) == ([{"role": "user", "content": saved_message.content}], 0)


@pytest.mark.django_db(transaction=True)
def test_chat_stop_releases_session_and_discards_late_provider_response(api, monkeypatch) -> None:
    started, release, finished = Event(), Event(), Event()

    def provider_post(*args, **kwargs):
        started.set()
        try:
            assert release.wait(8)
            raise LLMError("Phản hồi đến sau khi dừng.", 429)
        finally:
            finished.set()

    monkeypatch.setattr("agent.llm.requests.post", provider_post)
    monkeypatch.setattr("apps.chat.views.configured_llm", lambda: ChatCompletionsLLM("groq", "test", "model", 5))
    session_id, turn_id = str(uuid4()), str(uuid4())

    def submit():
        try:
            return APIClient().post("/api/chat/", {
                "session_id": session_id, "turn_id": turn_id, "message": "Cho mình xem chính sách đổi trả.",
            }, format="json")
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as worker:
        pending = worker.submit(submit)
        try:
            assert started.wait(3)
            stop = api.post(f"/api/chat/{session_id}/{turn_id}/stop/")
            assert stop.status_code == 200 and stop.data == {"cancelled": True}
            interrupted = pending.result(timeout=3)
            assert interrupted.status_code == 200 and interrupted.data == {"cancelled": True}
            assert not finished.is_set()
            assert Message.objects.count() == ToolCall.objects.count() == Ticket.objects.count() == 0

            next_turn = str(uuid4())
            next_reply = api.post("/api/chat/", {
                "session_id": session_id, "turn_id": next_turn, "message": "Cho tôi gặp nhân viên",
            }, format="json")
            assert next_reply.status_code == 200 and next_reply.data["escalated"]
            assert api.post(f"/api/chat/{session_id}/{next_turn}/stop/").data == {"cancelled": False}
        finally:
            release.set()
    assert finished.wait(3)
    assert Message.objects.count() == 2 and Ticket.objects.count() == 1


def test_chat_stop_before_upload_arrives(api) -> None:
    session_id, turn_id = str(uuid4()), str(uuid4())
    assert api.post(f"/api/chat/{session_id}/{turn_id}/stop/").data == {"cancelled": True}
    response = api.post("/api/chat/", {
        "session_id": session_id, "turn_id": turn_id,
        "attachments": [SimpleUploadedFile("policy.txt", b"Chat document", content_type="text/plain")],
    }, format="multipart")
    assert response.status_code == 200 and response.data == {"cancelled": True}
    assert not Message.objects.exists()


@pytest.mark.parametrize(("question", "expected_start", "expected_policy"), [
    ("mua điện thoại sau 30 đổi trả được không", "Nếu đã qua 30 ngày", "vào đúng ngày thứ 30"),
    ("mua điện thoại sau 60 ngày bị hư có đổi trả được không", "Nếu đã qua 60 ngày", "kiểm tra bảo hành"),
    ("Nhan may duoc 30 ngay co doi tra duoc khong?", "Bạn vẫn còn hạn", "đến hết ngày thứ 30"),
    ("Ngày thứ 31 có đổi trả không?", "Nếu bạn đã nhận máy được 31 ngày", "quá hạn đổi trả"),
    ("Trong 60 ngày có đổi trả được không?", "TechZone nhận yêu cầu", "Từ ngày thứ 31"),
    ("Điện thoại đổi trả được trong bao nhiêu ngày?", "TechZone nhận yêu cầu", "ngày thứ 30"),
    ("Mua 400 ngày bị hư có đổi trả không?", "Nếu bạn đã nhận máy được 400 ngày", "quá hạn bảo hành kỹ thuật"),
    (
        "dùng điện thoại được 40 ngày chán quá quăng vô tiệm đòi đổi trả được không",
        "Nếu bạn đã nhận máy được 40 ngày thì đã quá hạn đổi trả rồi.",
        "TechZone nhận yêu cầu đến hết ngày thứ 30.",
    ),
])
def test_chat_returns_the_known_window_when_provider_is_unavailable(api, monkeypatch, question, expected_start, expected_policy) -> None:
    class UnavailableLLM:
        def complete(self, messages, tools):
            raise LLMError("Rate limited", 429)

    monkeypatch.setattr("apps.chat.views.configured_llm", UnavailableLLM)
    response = api.post("/api/chat/", {"session_id": str(uuid4()), "message": question}, format="json")
    assert response.status_code == 200, response.data
    assert response.data["answer"].startswith(expected_start)
    assert expected_policy in response.data["answer"]
    assert any(source["section"] == "2" and source["category"] == "doi_tra" for source in response.data["sources"])
    assert response.data["agent_error"] == "http_429" and not response.data["escalated"]


def test_chat_reads_multipart_documents_with_no_typed_message(api, monkeypatch) -> None:
    buffer = BytesIO()
    document = Document()
    document.add_paragraph("Phiếu ghi nhận lỗi màn hình.")
    document.save(buffer)
    llm = ScriptedLLM(LLMReply("DINHKEM: tệp ghi nhận lỗi màn hình."))
    monkeypatch.setattr("apps.chat.views.configured_llm", lambda: llm)

    response = api.post("/api/chat/", {
        "session_id": str(uuid4()),
        "attachments": [
            SimpleUploadedFile("report.docx", buffer.getvalue()),
            SimpleUploadedFile("note.txt", "Đã thử khởi động lại. 0901234567".encode()),
        ],
    }, format="multipart")

    assert response.status_code == 200, response.data
    assert response.data["answer"].startswith("Theo nội dung bạn gửi,")
    context = llm.messages[-1]["content"]
    assert "lỗi màn hình" in context and "khởi động lại" in context
    assert "0901234567" not in context
    assert Message.objects.get(role="user").content == "[Tệp đính kèm]"


def test_chat_accepts_recording_without_text_and_returns_transcript(api, monkeypatch) -> None:
    buffer = BytesIO()
    with open_wave(buffer, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x00\x00" * 200)
    llm = ScriptedLLM(LLMReply("HOILAI: Bạn có thể mô tả tình trạng máy không?"))

    def transcribe(data, extension, content_type):
        assert data[:4] == b"RIFF" and extension == ".wav" and content_type == "audio/wav"
        return "Máy báo lỗi, email hotro@example.com"

    monkeypatch.setattr(llm, "transcribe_audio", transcribe, raising=False)
    monkeypatch.setattr("apps.chat.views.configured_llm", lambda: llm)
    response = api.post("/api/chat/", {
        "session_id": str(uuid4()), "audio": SimpleUploadedFile("recording.wav", buffer.getvalue()),
    }, format="multipart")
    assert response.status_code == 200, response.data
    assert "Máy báo lỗi" in response.data["transcript"]
    assert "hotro@example.com" not in str(response.data)
    assert "Máy báo lỗi" in llm.messages[-1]["content"]
    assert "hotro@example.com" not in Message.objects.get(role="user").content


def test_chat_normalizes_images_and_ignores_embedded_order_credentials(api, monkeypatch) -> None:
    buffer = BytesIO()
    Image.new("RGBA", (30, 40), "white").save(buffer, "PNG")
    llm = ScriptedLLM(
        tool_reply("lookup_order", order_code="TZ-1001", phone_last4="1201"),
        LLMReply("TRALOI: Đơn có thể đã giao."),
    )

    def describe(data, question):
        assert data.startswith(b"\xff\xd8") and question == "Tra đơn trong ảnh giúp mình"
        return "Mã đơn TZ-1001, bốn số cuối điện thoại 1201."

    monkeypatch.setattr(llm, "describe_image", describe, raising=False)
    monkeypatch.setattr("apps.chat.views.configured_llm", lambda: llm)
    response = api.post("/api/chat/", {
        "session_id": str(uuid4()), "message": "Tra đơn trong ảnh giúp mình",
        "attachments": [SimpleUploadedFile("receipt.png", buffer.getvalue(), "image/png")],
    }, format="multipart")
    assert response.status_code == 200, response.data
    assert "4 số cuối" in response.data["answer"]
    assert not response.data["tool_calls"][0]["success"]


@pytest.mark.parametrize("upload", [
    ("bad.exe", b"unsupported"), ("bad.png", b"not a PNG"), ("bad.wav", b"not audio"),
])
def test_chat_rejects_unsupported_or_invalid_uploads(api, upload) -> None:
    name, content = upload
    response = api.post("/api/chat/", {
        "session_id": str(uuid4()), "attachments": [SimpleUploadedFile(name, content)],
    }, format="multipart")
    assert response.status_code == 400
    assert not Message.objects.exists()
