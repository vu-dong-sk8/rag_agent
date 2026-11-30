"""Measure retrieval, calibrate confidence and evaluate the configured live agent."""

import argparse
import csv
import json
import logging
import os
import re
import sys
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from statistics import mean
from time import monotonic, sleep
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from agent.graph import run_agent
from agent.guardrails import mask_private
from agent.llm import LLM, LLMError, LLMReply, configured_llm
from agent.rag.retriever import index_path, search_many
from agent.rag.vector_store import IndexUnavailable, write_json_atomic

logger = logging.getLogger(__name__)
RESULTS_DIR = ROOT / "eval" / "results"
QUESTIONS_PATH = ROOT / "eval" / "questions.jsonl"
KS = (1, 3, 5)


def read_questions(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def as_csv(path: Path, rows: list[dict]) -> None:
    if rows:
        with path.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def source_hit(case: dict, sources: list[dict]) -> bool:
    return any(
        source["title"] == case["expected_doc"] and source["section"] == case["expected_section"]
        for source in sources
    )


def measure_retrieval(cases: list[dict], index_dir: Path) -> list[dict]:
    probes = [case for case in cases if case["retrieval_probe"]]
    rankings = search_many([case["question"] for case in probes], index_dir, top_k=max(KS))
    return [
        {
            "id": case["id"], "split": case["split"], "question": case["question"],
            "expected_doc": case["expected_doc"], "expected_section": case["expected_section"],
            "best_score": hits[0]["score"] if hits else -1.0,
            "top_doc": hits[0]["title"] if hits else None,
            "top_section": hits[0]["section"] if hits else None,
            **{f"hit@{k}": source_hit(case, hits[:k]) for k in KS},
        }
        for case, hits in zip(probes, rankings, strict=True)
    ]


def threshold_metrics(rows: list[dict], threshold: float) -> dict:
    actual_positives = [row for row in rows if row["expected_doc"] and row["hit@5"]]
    actual_negatives = [row for row in rows if row not in actual_positives]
    true_positive = sum(row["best_score"] >= threshold for row in actual_positives)
    true_negative = sum(row["best_score"] < threshold for row in actual_negatives)
    false_positive = len(actual_negatives) - true_negative
    false_negative = len(actual_positives) - true_positive
    tpr = true_positive / len(actual_positives) if actual_positives else 0.0
    tnr = true_negative / len(actual_negatives) if actual_negatives else 0.0
    return {
        "threshold": threshold, "tp": true_positive, "tn": true_negative,
        "fp": false_positive, "fn": false_negative, "tpr": tpr, "fpr": 1 - tnr,
        "balanced_accuracy": (tpr + tnr) / 2,
    }


def calibrate(rows: list[dict], index_dir: Path, output_dir: Path) -> dict:
    calibration = [row for row in rows if row["split"] == "calibration"]
    if not any(row["hit@5"] for row in calibration) or not any(not row["expected_doc"] for row in calibration):
        raise ValueError("Cần câu có bằng chứng truy xuất và câu ngoài phạm vi trong tập hiệu chỉnh.")
    scores = sorted({row["best_score"] for row in calibration} | {-1.0, 1.0})
    candidates = [-1.0, *((left + right) / 2 for left, right in zip(scores, scores[1:])), 1.0]
    sweep = [threshold_metrics(calibration, round(threshold, 6)) for threshold in candidates]
    chosen = max(sweep, key=lambda result: (result["balanced_accuracy"], result["tn"], -result["threshold"]))
    as_csv(output_dir / "threshold_sweep.csv", sweep)
    manifest = json.loads((index_dir / "manifest.json").read_text(encoding="utf-8"))
    write_json_atomic(index_dir / "threshold.json", {
        "generation": manifest["generation"], "model": manifest["model"], "threshold": chosen["threshold"],
        "calibration_count": len(calibration), "selection": "balanced_accuracy; specificity; lower threshold",
    })
    return chosen


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = re.sub(r"(\*\*|__|\*|_)(?=\S)(.+?)(?<=\S)\1", r"\2", normalized)
    return re.sub(r"\s+", " ", normalized).strip()


def answer_matches(case: dict, answer: str) -> bool:
    content = _fold(answer.partition("\n\n(Nguồn:")[0])
    for group in case["answer_groups"]:
        if not any(re.search(r"(?<!\w)" + re.escape(_fold(keyword)) + r"(?!\w)", content) for keyword in group):
            return False
    return True


class PacedLLM:
    """Space calls out and retry provider rate limits during offline evaluation."""

    def __init__(self, llm: LLM, interval: float) -> None:
        self.llm, self.interval = llm, interval
        self.next_call = 0.0
        self.wait_seconds = 0.0

    def complete(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        for retries in range(3):
            pause = max(0, self.next_call - monotonic())
            self.wait_seconds += pause
            sleep(pause)
            self.next_call = monotonic() + self.interval
            try:
                return self.llm.complete(messages, tools)
            except LLMError as exc:
                if exc.status != 429 or retries == 2:
                    raise
                delay = exc.retry_after if exc.retry_after is not None else 15 * (retries + 1)
                if delay > 60:
                    raise
                self.next_call = monotonic() + max(self.interval, delay)
        raise RuntimeError("Đã hết lần gọi LLM.")


def measure_agent(
    cases: list[dict], index_dir: Path, interval: float, limit: int | None, as_of: date | None,
) -> list[dict]:
    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    from django.utils import timezone
    from apps.chat.views import fetch_order

    llm = PacedLLM(configured_llm(), interval)
    anchor = fetch_order("TZ-1001")
    fixture_day = anchor.delivered_date if anchor and anchor.phone_last4 == "1201" else None
    evaluation_day = as_of or (fixture_day + timedelta(days=3) if fixture_day else timezone.localdate())
    cases = [case for case in cases if case["split"] == "test"][:limit]
    if not cases:
        raise ValueError("Bộ câu hỏi chưa có tập kiểm thử agent.")
    results = []
    for case in cases:
        history = []
        low_streak = 0
        for prior in case.get("prior_messages", []):
            previous = run_agent(prior, history, llm, index_dir, fetch_order, evaluation_day, low_streak)
            history.extend((
                {"role": "user", "content": mask_private(prior)},
                {"role": "assistant", "content": previous.answer},
            ))
            low_streak = low_streak + 1 if previous.low_confidence else 0

        before_wait = llm.wait_seconds
        result = run_agent(
            case["question"], history, llm, index_dir, fetch_order, evaluation_day, low_streak,
        )
        actual_tools = [trace.name for trace in result.tool_calls]
        source_correct = source_hit(case, result.sources) if case["expected_doc"] else None
        results.append({
            "id": case["id"],
            "question": case["question"],
            "expected_answer": case["expected_answer"],
            "answer": result.answer,
            "answer_correct": answer_matches(case, result.answer),
            "expected_doc": case["expected_doc"],
            "expected_section": case["expected_section"],
            "citations_correct": source_correct,
            "expected_tools": " -> ".join(case["expected_tools"]),
            "actual_tools": " -> ".join(actual_tools),
            "tools_correct": actual_tools == case["expected_tools"],
            "tool_trace": json.dumps([
                {
                    "tool": trace.name, "arguments": trace.arguments, "success": trace.success,
                    "error": trace.result.get("error"), "best_score": trace.result.get("best_score"),
                }
                for trace in result.tool_calls
            ], ensure_ascii=False),
            "step_count": len(actual_tools),
            "should_escalate": case["should_escalate"],
            "escalated": result.escalated,
            "latency_ms": max(0, result.latency_ms - round((llm.wait_seconds - before_wait) * 1000)),
            "provider_error": result.provider_error or "",
        })
        logger.info("%s | %s | %d tool", case["id"], result.provider_error or "hoàn tất", len(actual_tools))
        if result.provider_error in {"provider_unavailable", "http_401", "http_403", "http_404"}:
            logger.error("Dừng agent eval vì cấu hình hoặc quyền truy cập nhà cung cấp.")
            break
    return results

    
def summarize_agent(rows: list[dict], requested: int) -> dict:
    eligible = [row for row in rows if not row["provider_error"]]
    denominator = len(eligible)
    expected_handoff = sum(row["should_escalate"] for row in eligible)
    extra = sum(row["escalated"] and not row["should_escalate"] for row in eligible)
    missed = sum(not row["escalated"] and row["should_escalate"] for row in eligible)
    correct_handoff = sum(row["escalated"] and row["should_escalate"] for row in eligible)
    source_scores = [row["citations_correct"] for row in eligible if row["citations_correct"] is not None]
    return {
        "requested": requested, "recorded": len(rows), "rated": denominator,
        "provider_errors": len(rows) - denominator,
        "answer_accuracy": mean(row["answer_correct"] for row in eligible) if eligible else None,
        "tool_sequence_accuracy": mean(row["tools_correct"] for row in eligible) if eligible else None,
        "citation_accuracy": mean(source_scores) if source_scores else None,
        "mean_steps": mean(row["step_count"] for row in eligible) if eligible else None,
        "mean_latency_ms": round(mean(row["latency_ms"] for row in eligible)) if eligible else None,
        "escalation_correct": correct_handoff, "escalation_extra": extra, "escalation_missed": missed,
        "escalation_recall": correct_handoff / expected_handoff if expected_handoff else None,
        "extra_rate": extra / denominator if denominator else None,
        "missed_rate": missed / denominator if denominator else None,
        "escalation_decision_accuracy": 1 - (extra + missed) / denominator if denominator else None,
    }


def main() -> None:
    load_dotenv(ROOT / ".env")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Đánh giá RAG và agent TechZone trên dữ liệu mô phỏng.")
    parser.add_argument("--questions", type=Path, default=QUESTIONS_PATH)
    parser.add_argument("--out-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument("--retrieval-only", action="store_true")
    parser.add_argument("--calibrate", action="store_true")
    parser.add_argument("--interval", type=float, default=2.1, help="Giây tối thiểu giữa các lượt gọi LLM.")
    parser.add_argument("--as-of", type=date.fromisoformat, help="Ngày tính hạn của fixture đơn mô phỏng.")
    parser.add_argument("--limit", type=int, help="Chỉ chạy số câu agent chỉ định để thử nhanh.")
    args = parser.parse_args()
    if args.interval < 0 or (args.limit is not None and args.limit < 1):
        parser.error("Giá trị --interval hoặc --limit không hợp lệ.")
    try:
        cases = read_questions(args.questions)
        index_dir = index_path()
        args.out_dir.mkdir(parents=True, exist_ok=True)
        retrieval = measure_retrieval(cases, index_dir)
        as_csv(args.out_dir / "retrieval.csv", retrieval)
        holdout = [row for row in retrieval if row["split"] == "test"]
        relevant = [row for row in holdout if row["expected_doc"]]
        summary: dict[str, Any] = {
            "retrieval_questions": len(relevant),
            "retrieval_hit_rate": {f"hit@{k}": mean(row[f"hit@{k}"] for row in relevant) if relevant else None for k in KS},
        }
        if args.calibrate:
            summary["calibration"] = calibrate(retrieval, index_dir, args.out_dir)
            summary["test_threshold_metrics"] = threshold_metrics(holdout, summary["calibration"]["threshold"])
        if not args.retrieval_only:
            results = measure_agent(cases, index_dir, args.interval, args.limit, args.as_of)
            as_csv(args.out_dir / "agent.csv", results)
            count = sum(case["split"] == "test" for case in cases)
            summary["agent"] = summarize_agent(results, min(args.limit or count, count))
        write_json_atomic(args.out_dir / "summary.json", summary)
        logger.info("%s", json.dumps(summary, ensure_ascii=False, indent=2))
        if "agent" in summary and (summary["agent"]["provider_errors"] or summary["agent"]["recorded"] < summary["agent"]["requested"]):
            parser.exit(2, "Đã lưu dữ liệu đánh giá nhưng có lỗi từ nhà cung cấp LLM.\n")
    except (OSError, ValueError, IndexUnavailable) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
