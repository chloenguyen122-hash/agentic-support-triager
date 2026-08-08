"""Exercises the tool-use loop with a fake Claude client -- no API key or
network access required. This is what CI would run; eval/run_eval.py is the
separate, API-key-required accuracy benchmark against real model output.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from triager.agent import TriageAgent
from triager.memory import CustomerMemory
from triager.models import Ticket


def block(type_, **kwargs):
    return SimpleNamespace(type=type_, **kwargs)


def response(stop_reason, content):
    return SimpleNamespace(stop_reason=stop_reason, content=content)


class FakeMessages:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self._responses.pop(0)


class FakeClient:
    def __init__(self, responses):
        self.messages = FakeMessages(responses)


class TriageAgentOfflineTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.memory = CustomerMemory(path=Path(self.tmpdir.name) / "memory.json")

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_agent_uses_kb_tool_then_submits(self):
        responses = [
            response(
                "tool_use",
                [block("tool_use", id="tool_1", name="search_knowledge_base", input={"query": "429 rate limit"})],
            ),
            response(
                "tool_use",
                [
                    block(
                        "tool_use",
                        id="tool_2",
                        name="submit_triage_decision",
                        input={
                            "category": "technical_bug",
                            "urgency": "high",
                            "routing_team": "Engineering",
                            "draft_reply": "Thanks for flagging this -- we're looking into the 429s now.",
                            "confidence": 0.9,
                            "kb_articles_used": ["KB-003"],
                            "reasoning": "Matches known rate-limit pattern.",
                        },
                    )
                ],
            ),
        ]
        client = FakeClient(responses)

        def fake_kb_search(query):
            self.assertIn("429", query)
            return [{"article_id": "KB-003", "title": "API rate limit errors (429)"}]

        agent = TriageAgent(client=client, memory=self.memory, kb_search=fake_kb_search)
        ticket = Ticket(ticket_id="T-1", customer_id="cust_1", subject="429s everywhere", body="Getting 429 errors.")

        result = agent.triage(ticket)

        self.assertEqual(result.category, "technical_bug")
        self.assertEqual(result.urgency, "high")
        self.assertEqual(result.routing_team, "Engineering")
        self.assertEqual(len(result.tool_calls), 2)
        self.assertEqual(result.tool_calls[0]["name"], "search_knowledge_base")
        self.assertEqual(result.tool_calls[1]["name"], "submit_triage_decision")

        # Memory should now have this ticket on file for next time.
        history = self.memory.get_history("cust_1")
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["ticket_id"], "T-1")

    def test_agent_can_skip_kb_lookup(self):
        responses = [
            response(
                "tool_use",
                [
                    block(
                        "tool_use",
                        id="tool_1",
                        name="submit_triage_decision",
                        input={
                            "category": "feature_request",
                            "urgency": "low",
                            "routing_team": "Product",
                            "draft_reply": "Thanks for the suggestion, logging it for the team!",
                            "confidence": 0.95,
                            "kb_articles_used": [],
                            "reasoning": "Simple, unambiguous feature request.",
                        },
                    )
                ],
            )
        ]
        client = FakeClient(responses)

        def fail_kb_search(query):
            raise AssertionError("KB search should not have been called for this ticket")

        agent = TriageAgent(client=client, memory=self.memory, kb_search=fail_kb_search)
        ticket = Ticket(ticket_id="T-2", customer_id="cust_2", subject="Dark mode?", body="Please add dark mode.")

        result = agent.triage(ticket)

        self.assertEqual(result.category, "feature_request")
        self.assertEqual(len(result.tool_calls), 1)


if __name__ == "__main__":
    unittest.main()
