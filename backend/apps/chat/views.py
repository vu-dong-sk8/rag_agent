"""Bind the pure Python agent to Django persistence."""

from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import cast
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone
from filelock import FileLock, Timeout
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes, throttle_classes
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from agent.cancellation import TurnCancelled, check_cancelled, watch_cancellation
from agent.graph import ORDER_TOOLS, AgentResult, run_agent
from agent.guardrails import mask_private
from agent.llm import LLMError, configured_llm
from agent.tools.lookup_order import OrderRecord
from apps.orders.models import Order
from apps.tickets.models import Ticket

from .media import ChatMedia, ChatMediaError, prepare_media
from .models import ChatTurn, Conversation, Message, ToolCall
from .serializers import ChatInput, ChatInputData


class ChatThrottle(SimpleRateThrottle):
    scope = "chat"
    rate = "90/min"

    def get_cache_key(self, request, view) -> str:
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


def fetch_order(order_code: str) -> OrderRecord | None:
    """Project only fields that the assistant needs for order operations."""
    row = Order.objects.filter(order_code=order_code).values(
        "order_code", "customer_phone", "status", "order_date", "delivered_date", "total_amount"
    ).first()
    if row is None:
        return None
    last4 = row.pop("customer_phone")[-4:]
    return OrderRecord(phone_last4=last4, **row)


def recent_history(conversation: Conversation) -> tuple[list[dict[str, str]], int]:
    """Build context without carrying verified order data into another turn."""
    messages = list(conversation.messages.annotate(
        used_order_tool=Exists(ToolCall.objects.filter(message=OuterRef("pk"), tool_name__in=ORDER_TOOLS, success=True))
    ).order_by("-id").values("role", "content", "low_confidence", "used_order_tool")[:12])
    previous_low = 0
    for message in messages:
        if message["role"] == Message.Role.ASSISTANT:
            if not message["low_confidence"]:
                break
            previous_low += 1
    history = [
        {"role": message["role"], "content": message["content"]}
        for message in reversed(messages) if not message["used_order_tool"]
    ]
    return history, previous_low


@transaction.atomic()
def persist_turn(conversation: Conversation, text: str, result: AgentResult, turn: ChatTurn | None = None) -> int | None:
    """Persist the user turn, reply, trace, and optional ticket together."""
    if turn is not None and not turn.finish():
        raise TurnCancelled
    Message.objects.create(conversation=conversation, role=Message.Role.USER, content=mask_private(text))
    reply = Message.objects.create(
        conversation=conversation, role=Message.Role.ASSISTANT, content=result.answer,
        sources=result.sources, escalated=result.escalated, low_confidence=result.low_confidence,
        latency_ms=result.latency_ms,
    )
    ticket = Ticket.objects.create(conversation=conversation, **asdict(result.ticket)) if result.ticket else None
    ToolCall.objects.bulk_create([
        ToolCall(
            message=reply, tool_name=trace.name, arguments=trace.arguments,
            result={**trace.result, "ticket_id": ticket.pk} if ticket and trace.name == "create_ticket" and trace.success else trace.result,
            success=trace.success, latency_ms=trace.latency_ms,
        )
        for trace in result.tool_calls
    ])
    return ticket.pk if ticket else None


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([ChatThrottle])
def stop_chat(request: Request, session_id: UUID, turn_id: UUID) -> Response:
    turn, _ = ChatTurn.objects.get_or_create(
        session_id=session_id, turn_id=turn_id, defaults={"state": ChatTurn.State.CANCELLED},
    )
    ChatTurn.objects.filter(pk=turn.pk, state=ChatTurn.State.RUNNING).update(state=ChatTurn.State.CANCELLED)
    return Response({"cancelled": turn.is_cancelled()})


@api_view(["POST"])
@parser_classes([JSONParser, MultiPartParser])
@permission_classes([AllowAny])
@throttle_classes([ChatThrottle])
def chat(request: Request) -> Response:
    started = perf_counter()
    serializer = ChatInput(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = cast(ChatInputData, serializer.validated_data)
    session_id = data["session_id"]
    text = data["message"]
    attachments = data["attachments"]
    audio = data["audio"]
    lock_bucket = int(session_id) % 64
    lock_path = Path(settings.MEDIA_ROOT) / ".chat-locks" / f"{lock_bucket}.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    turn = None
    if (turn_id := data.get("turn_id")) is not None:
        turn, created = ChatTurn.objects.get_or_create(session_id=session_id, turn_id=turn_id)
        if not created:
            if turn.state == ChatTurn.State.CANCELLED:
                return Response({"cancelled": True})
            return Response({"detail": "Lượt chat này đã được gửi."}, status=status.HTTP_409_CONFLICT)
    committed = False
    try:
        with watch_cancellation(turn.is_cancelled if turn else None), FileLock(str(lock_path), timeout=2):
            check_cancelled()
            llm = configured_llm()
            media = prepare_media(attachments, audio, text, llm) if attachments or audio else ChatMedia()
            check_cancelled()
            user_request = "\n".join(part for part in (text, media.transcript) if part)
            conversation, _ = Conversation.objects.get_or_create(session_id=session_id)
            history, low_count = recent_history(conversation)
            result = run_agent(
                user_request or "Mô tả giúp mình nội dung đính kèm.", history, llm,
                settings.FAISS_INDEX_PATH, fetch_order, timezone.localdate(), previous_low_confidence=low_count,
                attachments=media.excerpts,
            )
            result.latency_ms = round((perf_counter() - started) * 1000)
            ticket_id = persist_turn(conversation, user_request or "[Tệp đính kèm]", result, turn)
            committed = True
    except TurnCancelled:
        return Response({"cancelled": True})
    except Timeout:
        return Response({"detail": "Một lượt chat đang được xử lý. Vui lòng thử lại."}, status=status.HTTP_409_CONFLICT)
    except ChatMediaError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except LLMError as exc:
        if exc.status == 429:
            return Response(
                {"detail": "Dịch vụ AI đang đạt giới hạn lượt xử lý. Hãy thử gửi lại sau."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        detail = "Chưa xử lý được ảnh hoặc bản ghi âm. Hãy thử lại." if attachments or audio else "Cấu hình trợ lý chưa hợp lệ."
        return Response({"detail": detail}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    finally:
        if turn is not None and not committed:
            turn.finish()

    return Response({
        "answer": result.answer,
        "sources": result.sources,
        "tool_calls": [
            {"name": trace.name, "success": trace.success, "latency_ms": trace.latency_ms}
            for trace in result.tool_calls
        ],
        "escalated": result.escalated,
        "ticket_id": ticket_id,
        "latency_ms": result.latency_ms,
        "agent_error": result.provider_error,
        "transcript": mask_private(media.transcript),
    })
