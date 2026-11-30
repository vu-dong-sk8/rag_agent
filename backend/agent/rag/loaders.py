"""Read ordered text and tables from DOCX and searchable PDF documents."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from zipfile import BadZipFile, ZipFile


class DocumentReadError(ValueError):
    """The file is invalid or contains no extractable policy text."""


@dataclass(frozen=True)
class Block:
    text: str
    page: int | None = None
    is_table: bool = False


def _table_text(rows: Sequence[Sequence[str | None]]) -> str:
    return "\n".join(" | ".join(" ".join((cell or "").split()) for cell in row) for row in rows)


def _read_docx(path: Path) -> list[Block]:
    from docx import Document
    from docx.table import Table

    with ZipFile(path) as archive:
        if sum(entry.file_size for entry in archive.infolist()) > 50 * 1024 * 1024:
            raise DocumentReadError("Tài liệu DOCX vượt giới hạn giải nén.")
    blocks = []
    for element in Document(str(path)).iter_inner_content():
        if isinstance(element, Table):
            rows = [[cell.text for cell in row.cells] for row in element.rows]
            blocks.append(Block(_table_text(rows), is_table=True))
        else:
            blocks.append(Block(element.text))
    return blocks


def _read_pdf(path: Path) -> list[Block]:
    import pymupdf

    blocks = []
    with pymupdf.open(stream=path.read_bytes(), filetype="pdf") as document:
        if not document.is_pdf or document.needs_pass or len(document) > 200:
            raise DocumentReadError("Cần PDF không khóa mật khẩu, tối đa 200 trang.")
        for page_number, page in enumerate(document.pages(), start=1):
            tables = page.find_tables().tables
            elements = [
                (table.bbox[1], table.bbox[0], Block(_table_text(table.extract()), page_number, True))
                for table in tables
            ]
            for line_source in page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]:
                for line in line_source.get("lines", ()):
                    rectangle = pymupdf.Rect(line["bbox"])
                    if any((rectangle & pymupdf.Rect(table.bbox)).get_area() > rectangle.get_area() * 0.5 for table in tables):
                        continue
                    text = "".join(span["text"] for span in line["spans"])
                    elements.append((rectangle.y0, rectangle.x0, Block(text, page_number)))
            blocks.extend(element[2] for element in sorted(elements, key=lambda item: item[:2]))
    return blocks


def load_document(path: Path) -> list[Block]:
    """Extract blocks and preserve PDF page numbers and DOCX table boundaries."""
    loaders = {".docx": _read_docx, ".pdf": _read_pdf}
    loader = loaders.get(path.suffix.lower())
    if loader is None:
        raise DocumentReadError("Chỉ hỗ trợ PDF và DOCX.")
    try:
        blocks = [block for block in loader(path) if block.text.strip()]
    except (BadZipFile, RuntimeError, OSError, ValueError, KeyError, SyntaxError) as exc:
        raise DocumentReadError(f"Không thể đọc tài liệu {path.name}: {exc}") from exc
    if not blocks:
        raise DocumentReadError(f"{path.name} không có văn bản trích xuất được.")
    return blocks
