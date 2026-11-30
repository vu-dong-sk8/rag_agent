"""Query the policy corpus and select supporting passages."""

import re
from pathlib import Path

from ..guardrails import normalize_vietnamese
from ..rag.chunking import Chunk
from ..rag.retriever import search
from ..rag.vector_store import IndexUnavailable, open_index

CATEGORIES = ("doi_tra", "bao_hanh", "tra_gop", "van_chuyen", "khuyen_mai", "thanh_toan", "bao_mat", "faq")
TOPIC_TERMS = {
    "doi_tra": ("doi tra", "tra hang", "hoan tien", "hoan hang", "hoan tra"),
    "bao_hanh": ("bao hanh",),
    "tra_gop": ("tra gop",),
    "van_chuyen": ("van chuyen", "giao hang", "doi dia chi nhan"),
    "khuyen_mai": ("khuyen mai", "ma giam gia", "voucher"),
    "thanh_toan": ("thanh toan", "cod", "vietqr", "paypal"),
    "bao_mat": (
        "bao mat", "mat khau", "password", "pass word", "du lieu ca nhan",
        "thong tin ca nhan", "quyen rieng tu",
    ),
    "faq": ("faq", "hoi dap", "cau hoi thuong gap"),
}


def policy_category(question: str) -> str | None:
    """Identify an explicit policy topic in accented or unaccented Vietnamese."""
    words = f" {' '.join(re.findall(r'[a-z0-9]+', normalize_vietnamese(question)))} "
    matches = [category for category, terms in TOPIC_TERMS.items() if any(f" {term} " in words for term in terms)]
    return matches[0] if len(matches) == 1 else None


def policy_sections(index_dir: Path, category: str) -> list[Chunk]:
    """List distinct sections from the active index without applying a similarity cutoff."""
    try:
        corpus = open_index(index_dir).chunks
    except IndexUnavailable:
        return []
    sections: dict[tuple[str, str], Chunk] = {}
    for chunk in corpus:
        if chunk.category == category and chunk.section != "Mở đầu":
            sections.setdefault((chunk.doc_id, chunk.section), chunk)
    return list(sections.values())[:3]


def section_summary(chunk: Chunk) -> str:
    """Use the first sentence or the actual option names from a table."""
    if chunk.is_table:
        rows = chunk.text.splitlines()[1:]
        choices = (row.split("|", 1)[0].strip() for row in rows)
        return ", ".join(choice for choice in choices if choice)
    return re.split(r"(?<=[.!?])\s+|\n", chunk.text.strip(), maxsplit=1)[0]


def search_policy(query: str, index_dir: Path, threshold: float | None, category: str | None = None) -> dict:
    """Return calibrated evidence or a structured handoff reason."""
    try:
        hits = search(query, index_dir, category=category)
    except IndexUnavailable:
        return {"ok": False, "error": "index_unavailable", "best_score": None, "passages": []}
    best_score = hits[0]["score"] if hits else None
    if threshold is None:
        return {"ok": False, "error": "threshold_unavailable", "best_score": best_score, "passages": []}
    evidence = [hit for hit in hits if hit["score"] >= threshold]
    if not evidence:
        return {
            "ok": False, "error": "low_retrieval_score", "best_score": best_score, "passages": [],
            "search_hints": [{"heading": hit["heading"], "category": hit["category"]} for hit in hits[:2]],
        }
    return {
        "ok": True, "error": None, "best_score": best_score, "passages": evidence[:3],
    }
