"""Create section-aware chunks with citation metadata."""

import re
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

from .loaders import load_document

SECTION = re.compile(r"^(\d+(?:\.\d+)*)(?:[.)])?\s+(\S.*)$")


@dataclass(frozen=True)
class DocumentSpec:
    doc_id: str
    title: str
    category: str
    version: str
    effective_date: str
    source: str
    path: Path


@dataclass(frozen=True)
class Chunk:
    doc_id: str
    title: str
    category: str
    version: str
    effective_date: str
    source: str
    section: str
    heading: str
    page: int | None
    text: str
    is_table: bool = False

    @property
    def embedding_text(self) -> str:
        return f"{self.title}\n{self.heading}\n{self.text}"


def _text_windows(text: str, max_chars: int) -> list[str]:
    windows = []
    while len(text) > max_chars:
        split = text.rfind(" ", max_chars // 2, max_chars + 1)
        split = split if split >= 0 else max_chars
        windows.append(text[:split].strip())
        text = text[split:].lstrip()
    if text:
        windows.append(text)
    return windows


def chunk_document(document: DocumentSpec, max_chars: int = 1200) -> list[Chunk]:
    """Keep tables whole and split text only within a numbered section and page."""
    metadata = {
        "doc_id": document.doc_id, "title": document.title, "category": document.category,
        "version": document.version, "effective_date": document.effective_date, "source": document.source,
    }
    section, heading = "Mở đầu", document.title
    parts = []
    for block in load_document(document.path):
        match = None if block.is_table else SECTION.fullmatch(block.text.strip())
        if match:
            section, heading = match.groups()
        else:
            parts.append(((section, heading, block.page), block))
    chunks = []
    for (section, heading, page), grouped in groupby(parts, key=lambda part: part[0]):
        for is_table, subgroup in groupby(grouped, key=lambda part: part[1].is_table):
            blocks = [block.text.strip() for _, block in subgroup]
            texts = blocks if is_table else _text_windows("\n".join(blocks), max_chars)
            chunks.extend(
                Chunk(**metadata, section=section, heading=heading, page=page, text=text, is_table=is_table)
                for text in texts
            )
    if not chunks:
        raise ValueError(f"{document.title} không có nội dung sau tiêu đề các mục.")
    return chunks
