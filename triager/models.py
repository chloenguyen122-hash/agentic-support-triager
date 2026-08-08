"""Shared data structures for the triager."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Ticket:
    ticket_id: str
    customer_id: str
    subject: str
    body: str

    def as_prompt_block(self) -> str:
        return (
            f"Ticket ID: {self.ticket_id}\n"
            f"Customer ID: {self.customer_id}\n"
            f"Subject: {self.subject}\n"
            f"Body: {self.body}"
        )


@dataclass
class TriageResult:
    ticket_id: str
    category: str
    urgency: str
    routing_team: str
    draft_reply: str
    confidence: float
    kb_articles_used: list[str] = field(default_factory=list)
    reasoning: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticket_id": self.ticket_id,
            "category": self.category,
            "urgency": self.urgency,
            "routing_team": self.routing_team,
            "draft_reply": self.draft_reply,
            "confidence": self.confidence,
            "kb_articles_used": self.kb_articles_used,
            "reasoning": self.reasoning,
        }
