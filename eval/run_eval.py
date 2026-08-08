"""Scores the agent against a hand-labeled set of 10 tickets.

Run from the project root:
    python -m eval.run_eval

Scores category / urgency / routing_team accuracy independently, since a
model can get routing right while being off by one urgency level -- lumping
them into a single pass/fail would hide that.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from dotenv import load_dotenv

from triager.agent import TriageAgent
from triager.memory import CustomerMemory
from triager.models import Ticket

load_dotenv()

EVAL_FILE = Path(__file__).parent / "tickets.json"


def run() -> None:
    cases = json.loads(EVAL_FILE.read_text())

    with tempfile.TemporaryDirectory() as tmp:
        memory = CustomerMemory(path=Path(tmp) / "eval_memory.json")
        agent = TriageAgent(memory=memory)

        rows = []
        for case in cases:
            for prior in case.get("seed_history", []):
                memory.record(
                    case["customer_id"],
                    prior["ticket_id"],
                    prior["subject"],
                    prior["category"],
                    prior["urgency"],
                )

            ticket = Ticket(
                ticket_id=case["ticket_id"],
                customer_id=case["customer_id"],
                subject=case["subject"],
                body=case["body"],
            )
            result = agent.triage(ticket)

            rows.append(
                {
                    "ticket_id": case["ticket_id"],
                    "category_ok": result.category == case["expected_category"],
                    "urgency_ok": result.urgency == case["expected_urgency"],
                    "routing_ok": result.routing_team == case["expected_routing_team"],
                    "got": (result.category, result.urgency, result.routing_team),
                    "expected": (case["expected_category"], case["expected_urgency"], case["expected_routing_team"]),
                }
            )

    print(f"{'TICKET':<10} {'CATEGORY':<10} {'URGENCY':<10} {'ROUTING':<10}  GOT vs EXPECTED")
    for row in rows:
        marks = "".join(
            ["C" if row["category_ok"] else "-", "U" if row["urgency_ok"] else "-", "R" if row["routing_ok"] else "-"]
        )
        status = "PASS" if row["category_ok"] and row["urgency_ok"] and row["routing_ok"] else f"FAIL[{marks}]"
        print(f"{row['ticket_id']:<10} {status:<32} got={row['got']}  expected={row['expected']}")

    n = len(rows)
    cat_acc = sum(r["category_ok"] for r in rows) / n
    urg_acc = sum(r["urgency_ok"] for r in rows) / n
    route_acc = sum(r["routing_ok"] for r in rows) / n
    all_acc = sum(r["category_ok"] and r["urgency_ok"] and r["routing_ok"] for r in rows) / n

    print("\n--- Summary ---")
    print(f"Category accuracy:      {cat_acc:.0%}")
    print(f"Urgency accuracy:       {urg_acc:.0%}")
    print(f"Routing accuracy:       {route_acc:.0%}")
    print(f"Exact match (all 3):    {all_acc:.0%}  ({sum(r['category_ok'] and r['urgency_ok'] and r['routing_ok'] for r in rows)}/{n})")


if __name__ == "__main__":
    run()
