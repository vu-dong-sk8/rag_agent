"""Policy uploads and publication of a new retrieval snapshot."""

import logging
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from filelock import Timeout
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from agent.rag.chunking import DocumentSpec
from agent.rag.vector_store import build_index

from .models import Document
from .serializers import DocumentSerializer

logger = logging.getLogger(__name__)


def reindex_documents() -> dict:
    """Index the most recent effective version of each policy."""
    current = {}
    for document in Document.objects.filter(effective_date__lte=timezone.localdate()).order_by(
        "-effective_date", "-id"
    ):
        current.setdefault((document.category, document.title), document)
    documents = [
        DocumentSpec(
            doc_id=str(document.pk), title=document.title, category=document.category,
            version=document.version, effective_date=document.effective_date.isoformat(),
            source=document.source, path=Path(document.file.storage.path(document.file.name)),
        )
        for document in current.values()
    ]

    def mark_indexed(manifest: dict) -> None:
        with transaction.atomic():
            included = Document.objects.filter(pk__in=manifest["documents"])
            Document.objects.exclude(pk__in=manifest["documents"]).update(is_indexed=False, indexed_at=None)
            included.update(is_indexed=True, indexed_at=timezone.now())

    return build_index(documents, settings.FAISS_INDEX_PATH, on_publish=mark_indexed)


class DocumentViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer
    parser_classes = (MultiPartParser, FormParser)

    @action(detail=False, methods=["post"])
    def reindex(self, request: Request) -> Response:
        try:
            manifest = reindex_documents()
        except Timeout:
            return Response({"detail": "Đang có một lần xây chỉ mục."}, status=status.HTTP_409_CONFLICT)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except (OSError, RuntimeError, ImportError):
            logger.exception("Không thể xây chỉ mục FAISS.")
            return Response(
                {"detail": "Không thể xây chỉ mục. Hãy kiểm tra mô hình embedding và nhật ký backend."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(manifest)
