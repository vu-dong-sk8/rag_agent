"""Validate policy uploads before storing them."""

from pathlib import Path
from tempfile import TemporaryDirectory

from rest_framework import serializers

from agent.rag.loaders import DocumentReadError, load_document

from .models import Document


class DocumentSerializer(serializers.ModelSerializer):
    file = serializers.FileField(use_url=False)

    class Meta:
        model = Document
        fields = ("id", "title", "file", "category", "version", "effective_date", "source", "is_indexed", "indexed_at")
        read_only_fields = ("is_indexed", "indexed_at")

    def validate_file(self, uploaded):
        suffix = Path(uploaded.name).suffix.lower()
        if suffix not in (".pdf", ".docx") or uploaded.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("Tải lên PDF hoặc DOCX có dung lượng tối đa 10 MB.")
        with TemporaryDirectory() as folder:
            path = Path(folder) / f"policy{suffix}"
            with path.open("wb") as stream:
                for block in uploaded.chunks():
                    stream.write(block)
            try:
                load_document(path)
            except DocumentReadError as exc:
                raise serializers.ValidationError(str(exc)) from exc
            finally:
                uploaded.seek(0)
        return uploaded

    def create(self, validated_data: dict) -> Document:
        uploaded = validated_data.pop("file")
        document = Document(**validated_data)
        document.file.save(uploaded.name, uploaded, save=False)
        try:
            document.save()
        except Exception:
            document.file.delete(save=False)
            raise
        return document
