"""Build and publish a matching FAISS index and chunk file."""

import json
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from filelock import FileLock

from .chunking import Chunk, DocumentSpec, chunk_document
from .embedder import embed, embedding_model_name


class IndexUnavailable(RuntimeError):
    """A valid search index has not been published."""


@dataclass(frozen=True)
class VectorStore:
    index: Any
    chunks: tuple[Chunk, ...]
    model_name: str


def write_json_atomic(path: Path, payload: dict) -> None:
    staging = path.with_name(f".{path.name}-{uuid4().hex}.tmp")
    try:
        staging.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        staging.replace(path)
    finally:
        staging.unlink(missing_ok=True)


def build_index(
    documents: list[DocumentSpec], index_dir: Path,
    on_publish: Callable[[dict], None] | None = None,
) -> dict:
    """Build a new snapshot and switch readers to it after both files are written."""
    import faiss

    if not documents:
        raise ValueError("Cần ít nhất một tài liệu đã có hiệu lực.")
    index_dir.mkdir(parents=True, exist_ok=True)
    with FileLock(str(index_dir / ".index.lock"), timeout=1):
        chunks = [chunk for document in documents for chunk in chunk_document(document)]
        model_name = embedding_model_name()
        vectors = embed([chunk.embedding_text for chunk in chunks], model_name)
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        generation = uuid4().hex
        snapshot = index_dir / generation
        snapshot.mkdir()
        try:
            faiss.write_index(index, str(snapshot / "policies.faiss"))
            manifest = {
                "generation": generation, "model": model_name, "chunks": len(chunks),
                "documents": sorted({chunk.doc_id for chunk in chunks}),
            }
            write_json_atomic(snapshot / "chunks.json", {"chunks": [asdict(chunk) for chunk in chunks]})
            write_json_atomic(index_dir / "manifest.json", manifest)
        except Exception:
            for path in snapshot.iterdir():
                path.unlink()
            snapshot.rmdir()
            raise
        if on_publish is not None:
            on_publish(manifest)
        return manifest


@lru_cache(maxsize=3)
def _read_snapshot(index_dir: Path, generation: str, model_name: str) -> VectorStore:
    import faiss

    if len(generation) != 32 or any(char not in "0123456789abcdef" for char in generation):
        raise ValueError("Mã bản dựng FAISS không hợp lệ.")
    snapshot = index_dir / generation
    raw = json.loads((snapshot / "chunks.json").read_text(encoding="utf-8"))
    chunks = tuple(Chunk(**chunk) for chunk in raw["chunks"])
    index = faiss.read_index(str(snapshot / "policies.faiss"))
    if not chunks or index.ntotal != len(chunks):
        raise ValueError("FAISS và metadata không cùng bản dựng.")
    return VectorStore(index, chunks, model_name)


def open_index(index_dir: Path) -> VectorStore:
    """Load the current snapshot, reusing it until another manifest is published."""
    try:
        manifest = json.loads((index_dir / "manifest.json").read_text(encoding="utf-8"))
        return _read_snapshot(index_dir, manifest["generation"], manifest["model"])
    except (OSError, KeyError, ValueError, TypeError, RuntimeError) as exc:
        raise IndexUnavailable("Chưa có chỉ mục chính sách hợp lệ. Hãy xây lại index.") from exc
