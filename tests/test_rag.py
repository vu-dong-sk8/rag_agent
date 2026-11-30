"""Verify table preservation, metadata, and FAISS snapshot search."""

from pathlib import Path

import numpy as np
from docx import Document

from agent.rag.chunking import DocumentSpec, chunk_document
from agent.rag.loaders import load_document
from agent.rag.retriever import search
from agent.rag.vector_store import build_index, open_index


def test_section_table_and_atomic_faiss_snapshot(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "policy.docx"
    document = Document()
    document.add_heading("1. Quy định", 1)
    document.add_paragraph("Thời hạn.")
    document.add_heading("2.1 Chi tiết", 2)
    table = document.add_table(rows=2, cols=2)
    for cell, value in zip([cell for row in table.rows for cell in row.cells], ["A", "B", "C", "D"]):
        cell.text = value
    document.save(path)
    spec = DocumentSpec("1", "Chính sách", "doi_tra", "1.0", "2026-11-26", "", path)
    chunks = chunk_document(spec, max_chars=10)
    table_chunks = [chunk for chunk in chunks if chunk.is_table]
    assert len(table_chunks) == 1 and table_chunks[0].section == "2.1"
    assert table_chunks[0].text == "A | B\nC | D"
    monkeypatch.setattr("agent.rag.vector_store.embed", lambda strings, model: np.eye(len(strings), dtype=np.float32))
    calls = []

    def encode_query(strings, model, device):
        calls.append(strings)
        return np.array([[0.0, 1.0]], dtype=np.float32)

    monkeypatch.setattr("agent.rag.embedder._encode", encode_query)
    monkeypatch.setenv("EMBEDDING_MODEL", "test-atomic-faiss")
    index = tmp_path / "index"
    report = build_index([spec], index)
    assert report["chunks"] == 2
    assert open_index(index).index.ntotal == 2
    assert (index / report["generation"] / "chunks.json").exists()
    assert search("Chi tiết", index, top_k=1)[0]["section"] == "2.1"
    assert not search("Chi tiết", index, category="different")
    updated = DocumentSpec("1", "Chính sách mới", "doi_tra", "2.0", "2026-11-26", "", path)
    build_index([updated], index)
    assert search("Chi tiết", index, top_k=1)[0]["version"] == "2.0"
    assert calls == [["Chi tiết"]]


def test_pdf_retains_page_number(tmp_path: Path) -> None:
    import pymupdf

    path = tmp_path / "policy.pdf"
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((40, 40), "1. Warranty term")
        page.insert_text((40, 70), "365 days after delivery.")
        document.save(path)
    blocks = load_document(path)
    assert [block.page for block in blocks] == [1, 1]
    assert blocks[1].text == "365 days after delivery."
