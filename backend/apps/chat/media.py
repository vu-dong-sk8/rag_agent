"""Validate and read chat attachments for the current turn."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import UploadedFile
from PIL import Image, ImageOps, UnidentifiedImageError

from agent.cancellation import check_cancelled
from agent.guardrails import mask_private
from agent.llm import ChatCompletionsLLM
from agent.rag.loaders import DocumentReadError, load_document

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_ATTACHMENTS = 3
MAX_EXCERPT_CHARS = 4_000
DOCUMENT_TYPES = {".pdf", ".docx", ".txt", ".csv", ".md"}
IMAGE_FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}
AUDIO_TYPES = {
    ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
    ".ogg": "audio/ogg", ".webm": "audio/webm", ".flac": "audio/flac",
}


class ChatMediaError(ValueError):
    """Media could not be read as its declared format."""


@dataclass(frozen=True)
class ChatMedia:
    transcript: str = ""
    excerpts: tuple[str, ...] = ()


def file_extension(upload: UploadedFile) -> str:
    return Path(upload.name or "").suffix.lower()


def _read_text(upload: UploadedFile, extension: str) -> str:
    try:
        if extension in {".pdf", ".docx"}:
            with TemporaryDirectory() as directory:
                path = Path(directory) / f"attachment{extension}"
                with path.open("wb") as target:
                    for chunk in upload.chunks():
                        target.write(chunk)
                blocks = load_document(path)
                return "\n".join(block.text for block in blocks)[:MAX_EXCERPT_CHARS]
        return upload.read().decode("utf-8-sig").strip()[:MAX_EXCERPT_CHARS]
    except UnicodeError as exc:
        raise ChatMediaError("Hãy lưu tệp văn bản ở mã hóa UTF-8.") from exc
    except DocumentReadError as exc:
        raise ChatMediaError("Không đọc được văn bản trong tệp. Với bản scan, hãy gửi trang cần hỏi dưới dạng ảnh.") from exc


def _image_as_jpeg(upload: UploadedFile, extension: str) -> bytes:
    try:
        with Image.open(BytesIO(upload.read()), formats=[IMAGE_FORMATS[extension]]) as original:
            if original.width * original.height > 24_000_000:
                raise ChatMediaError("Ảnh vượt 24 megapixel. Hãy gửi ảnh nhỏ hơn.")
            image = ImageOps.exif_transpose(original)
            image.thumbnail((2048, 2048))
            rgba = image.convert("RGBA")
            flattened = Image.new("RGB", rgba.size, "white")
            flattened.paste(rgba, mask=rgba.getchannel("A"))
            output = BytesIO()
            flattened.save(output, format="JPEG", quality=90)
            return output.getvalue()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as exc:
        raise ChatMediaError("Ảnh không hợp lệ hoặc không đúng với định dạng của tệp.") from exc


def _audio_content(upload: UploadedFile, extension: str) -> bytes:
    data = upload.read()
    signatures = {
        ".wav": data.startswith(b"RIFF") and data[8:12] == b"WAVE",
        ".mp3": data.startswith(b"ID3") or len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0,
        ".m4a": data[4:8] == b"ftyp",
        ".ogg": data.startswith(b"OggS"),
        ".webm": data.startswith(b"\x1a\x45\xdf\xa3"),
        ".flac": data.startswith(b"fLaC"),
    }
    if not signatures[extension]:
        raise ChatMediaError("Bản ghi âm không đúng với định dạng của tệp.")
    return data


def prepare_media(
    attachments: list[UploadedFile], audio: UploadedFile | None, question: str, provider: ChatCompletionsLLM,
) -> ChatMedia:
    """Transcribe speech and extract bounded context without saving uploads to the conversation."""
    transcript = ""
    if audio is not None:
        extension = file_extension(audio)
        recording = _audio_content(audio, extension)
        transcript = provider.transcribe_audio(recording, extension, AUDIO_TYPES[extension])[:2000]
        if not transcript:
            raise ChatMediaError("Chưa nhận ra lời nói. Hãy ghi âm lại hoặc nhập câu hỏi.")

    excerpts = []
    for number, upload in enumerate(attachments, start=1):
        check_cancelled()
        extension = file_extension(upload)
        if extension in IMAGE_FORMATS:
            jpeg = _image_as_jpeg(upload, extension)
            content = provider.describe_image(jpeg, mask_private(question or transcript))[:MAX_EXCERPT_CHARS]
            label = f"Ảnh {number}"
        else:
            content = _read_text(upload, extension)
            label = f"Tệp {number} ({extension[1:].upper()})"
        if not content.strip():
            raise ChatMediaError("Tệp đính kèm không có nội dung đọc được.")
        excerpts.append(f"{label}\n{mask_private(content, keep_prices=True)}")
    return ChatMedia(transcript, tuple(excerpts))
