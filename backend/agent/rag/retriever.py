"""Vietnamese policy retrieval and a terminal smoke-test entry point."""

import argparse
import json
import logging
import os
from dataclasses import asdict
from pathlib import Path
from threading import Thread
from time import perf_counter

from dotenv import load_dotenv

from .embedder import embed, embed_query
from .vector_store import IndexUnavailable, open_index

logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[3]


def index_path() -> Path:
    base = PROJECT_ROOT / "backend"
    default = Path(os.getenv("DATA_DIR") or PROJECT_ROOT / "data") / "index"
    return (base / (os.getenv("FAISS_INDEX_PATH") or default)).resolve()


def start_warmup(index_dir: Path) -> None:
    """Prime retrieval without delaying server readiness or invoking an LLM."""
    def warmup() -> None:
        started = perf_counter()
        try:
            search("TechZone", index_dir, top_k=1)
        except IndexUnavailable:
            logger.debug("Bỏ qua làm nóng truy xuất khi chưa có chỉ mục.")
        except (OSError, RuntimeError, ValueError, ImportError):
            logger.warning("Chưa làm nóng được mô hình truy xuất.", exc_info=True)
        else:
            logger.info("Đã làm nóng truy xuất chính sách trong %.0f ms.", (perf_counter() - started) * 1000)

    Thread(target=warmup, name="techzone-retrieval-warmup", daemon=True).start()


def search(query: str, index_dir: Path, category: str | None = None, top_k: int = 5) -> list[dict]:
    """Return the highest-scoring matching chunks with stable source metadata."""
    if not query.strip() or top_k < 1:
        return []
    return search_many([query], index_dir, top_k, category)[0]


def search_many(queries: list[str], index_dir: Path, top_k: int = 5, category: str | None = None) -> list[list[dict]]:
    """Encode multiple evaluation queries efficiently against a single index."""
    if not queries:
        return []
    store = open_index(index_dir)
    vectors = embed_query(queries[0], store.model_name) if len(queries) == 1 else embed(queries, store.model_name)
    if vectors.shape[1] != store.index.d:
        raise IndexUnavailable("Embedding hiện tại khác với chỉ mục. Hãy xây lại index.")
    limit = len(store.chunks) if category else min(top_k, len(store.chunks))
    scores, indices = store.index.search(vectors, limit)
    results = []
    for query_scores, query_indices in zip(scores, indices):
        hits = []
        for score, index in zip(query_scores, query_indices):
            if index < 0:
                continue
            chunk = store.chunks[index]
            if category and chunk.category != category:
                continue
            hits.append({**asdict(chunk), "score": round(float(score), 6)})
            if len(hits) == top_k:
                break
        results.append(hits)
    return results


def main() -> None:
    load_dotenv(PROJECT_ROOT / ".env")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Thử truy xuất chính sách TechZone qua FAISS.")
    parser.add_argument("query")
    parser.add_argument("--category")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    try:
        hits = search(args.query, index_path(), args.category, args.top_k)
    except IndexUnavailable as exc:
        parser.exit(1, f"{exc}\n")
    logger.info("%s", json.dumps(hits, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
