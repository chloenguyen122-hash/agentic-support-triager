"""Lightweight persistent memory: what has this customer contacted us about before?

Backed by a single JSON file so the project has zero infra dependencies.
Swap this for a real datastore (e.g. a Salesforce Case history query) in
production without changing the agent's interface.
"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_MEMORY_PATH = Path(__file__).resolve().parent.parent / "data" / "customer_memory.json"


class CustomerMemory:
    def __init__(self, path: Path | str = DEFAULT_MEMORY_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            self._store: dict[str, list[dict]] = json.loads(self.path.read_text())
        else:
            self._store = {}

    def get_history(self, customer_id: str, limit: int = 5) -> list[dict]:
        return self._store.get(customer_id, [])[-limit:]

    def record(self, customer_id: str, ticket_id: str, subject: str, category: str, urgency: str) -> None:
        self._store.setdefault(customer_id, []).append(
            {
                "ticket_id": ticket_id,
                "subject": subject,
                "category": category,
                "urgency": urgency,
            }
        )
        self._save()

    def _save(self) -> None:
        self.path.write_text(json.dumps(self._store, indent=2))

    def history_as_prompt_block(self, customer_id: str, limit: int = 5) -> str:
        history = self.get_history(customer_id, limit=limit)
        if not history:
            return "No prior tickets on file for this customer."
        lines = [
            f"- [{h['ticket_id']}] ({h['category']}, {h['urgency']} urgency): {h['subject']}"
            for h in history
        ]
        return "Prior tickets from this customer:\n" + "\n".join(lines)
