"""Lazy, process-cached dense embeddings for similarity search."""

import os
from functools import lru_cache
from threading import Lock

import numpy as np

DEFAULT_EMBEDDING_MODEL = "BAAI/bge-m3"
_model_lock = Lock()


def embedding_model_name() -> str:
    return os.getenv("EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL


@lru_cache(maxsize=2)
def _load_model(name: str, device: str):
    from sentence_transformers import SentenceTransformer

    try:
        return SentenceTransformer(name, device=device, trust_remote_code=False, local_files_only=True)
    except OSError:
        return SentenceTransformer(name, device=device, trust_remote_code=False)


def _encode(texts: list[str], model_name: str, device: str) -> np.ndarray:
    with _model_lock:
        model = _load_model(model_name, device)
    vectors = model.encode(
        texts, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False,
        batch_size=int(os.getenv("EMBEDDING_BATCH_SIZE", "8")),
    )
    return np.ascontiguousarray(vectors, dtype=np.float32)


def embed(texts: list[str], model_name: str | None = None) -> np.ndarray:
    """Encode text as contiguous, L2-normalized float32 vectors."""
    if not texts:
        raise ValueError("Cần ít nhất một văn bản để tính embedding.")
    return _encode(texts, model_name or embedding_model_name(), os.getenv("EMBEDDING_DEVICE", "cpu"))


@lru_cache(maxsize=256)
def _query_vector(query: str, model_name: str, device: str) -> np.ndarray:
    return _encode([query], model_name, device)


def embed_query(query: str, model_name: str) -> np.ndarray:
    """Reuse a query embedding while search continues to read the active index."""
    return _query_vector(query, model_name, os.getenv("EMBEDDING_DEVICE", "cpu"))
