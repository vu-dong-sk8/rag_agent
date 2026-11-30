"""Stage a support handoff for persistence by the caller."""

from dataclasses import asdict, dataclass

PRIORITIES = ("low", "normal", "high")


@dataclass(frozen=True)
class TicketDraft:
    summary: str
    reason: str
    priority: str


def create_ticket(summary: str, reason: str, priority: str) -> dict:
    """Return a validated request to queue a ticket alongside the conversation."""
    summary, reason = summary.strip()[:255], reason.strip()[:255]
    if not summary or not reason or priority not in PRIORITIES:
        return {"ok": False, "error": "invalid_ticket"}
    return {"ok": True, "queued": True, "ticket": asdict(TicketDraft(summary, reason, priority))}
