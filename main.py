"""CLI entry point.

Usage:
    python main.py --ticket examples/sample_ticket.json
    python main.py --subject "..." --body "..." --customer-id cust_42
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid

from dotenv import load_dotenv

from triager.agent import TriageAgent
from triager.models import Ticket

load_dotenv()


def build_ticket_from_args(args: argparse.Namespace) -> Ticket:
    if args.ticket:
        data = json.loads(open(args.ticket).read())
        return Ticket(
            ticket_id=data.get("ticket_id", f"T-{uuid.uuid4().hex[:8]}"),
            customer_id=data["customer_id"],
            subject=data["subject"],
            body=data["body"],
        )

    if not (args.subject and args.body and args.customer_id):
        print("Provide either --ticket <file.json> or all of --subject/--body/--customer-id.", file=sys.stderr)
        sys.exit(1)

    return Ticket(
        ticket_id=f"T-{uuid.uuid4().hex[:8]}",
        customer_id=args.customer_id,
        subject=args.subject,
        body=args.body,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Support Ticket Auto-Triager")
    parser.add_argument("--ticket", help="Path to a JSON file with ticket_id, customer_id, subject, body")
    parser.add_argument("--subject")
    parser.add_argument("--body")
    parser.add_argument("--customer-id")
    parser.add_argument("--verbose", action="store_true", help="Print tool calls as they happen")
    args = parser.parse_args()

    ticket = build_ticket_from_args(args)
    agent = TriageAgent()

    print(f"Triaging {ticket.ticket_id} from {ticket.customer_id}...\n")
    result = agent.triage(ticket, verbose=args.verbose)

    print(json.dumps(result.to_dict(), indent=2))


if __name__ == "__main__":
    main()
