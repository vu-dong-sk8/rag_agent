"""Validate the public chat request."""

from typing import NotRequired, TypedDict
from uuid import UUID

from django.core.files.uploadedfile import UploadedFile
from rest_framework import serializers

from .media import AUDIO_TYPES, DOCUMENT_TYPES, IMAGE_FORMATS, MAX_ATTACHMENTS, MAX_UPLOAD_BYTES, file_extension


class ChatInputData(TypedDict):
    session_id: UUID
    turn_id: NotRequired[UUID]
    message: str
    attachments: list[UploadedFile]
    audio: UploadedFile | None


class ChatInput(serializers.Serializer):
    session_id = serializers.UUIDField()
    turn_id = serializers.UUIDField(required=False)
    message = serializers.CharField(max_length=2000, allow_blank=True, default="")
    attachments = serializers.ListField(
        child=serializers.FileField(), max_length=MAX_ATTACHMENTS, default=list,
    )
    audio = serializers.FileField(required=False)

    def validate(self, attrs: dict) -> dict:
        attachments = attrs["attachments"]
        audio = attrs.get("audio")
        if not (attrs["message"] or attachments or audio):
            raise serializers.ValidationError("Nhập câu hỏi, đính kèm tệp hoặc gửi bản ghi âm.")

        documents_and_images = []
        for upload in attachments:
            extension = file_extension(upload)
            if extension in AUDIO_TYPES:
                if audio is not None:
                    raise serializers.ValidationError({"audio": "Mỗi lượt chỉ gửi một bản ghi âm."})
                audio = upload
            elif extension in DOCUMENT_TYPES or extension in IMAGE_FORMATS:
                documents_and_images.append(upload)
            else:
                raise serializers.ValidationError({"attachments": "Định dạng tệp đính kèm chưa được hỗ trợ."})

        if audio is not None and file_extension(audio) not in AUDIO_TYPES:
            raise serializers.ValidationError({"audio": "Định dạng bản ghi âm chưa được hỗ trợ."})
        for upload in (*documents_and_images, audio):
            if upload is not None and upload.size > MAX_UPLOAD_BYTES:
                raise serializers.ValidationError("Mỗi tệp hoặc bản ghi âm tối đa 8 MB.")

        attrs["attachments"] = documents_and_images
        attrs["audio"] = audio
        return attrs
