"""The agentic core.

Claude is given two tools:
  1. search_knowledge_base -- optional, the model decides whether/when to call it
  2. submit_triage_decision -- the terminal action; calling it IS the model's
     final structured answer, which sidesteps flaky "please output JSON" prompting

This is the tool-use loop: send messages -> if the model asks for a tool,
run it locally and hand back the result -> repeat until the model calls
submit_triage_decision (or we hit a turn cap).
"""
from __future__ import annotations

import json
from typing import Any, Callable

from anthropic import Anthropic

from triager.knowledge_base import search_knowledge_base
from triager.memory import CustomerMemory
from triager.models import Ticket, TriageResult

MODEL = "claude-sonnet-4-5"
MAX_TOOL_TURNS = 6

CATEGORIES = [
    "billing",
    "technical_bug",
    "account_access",
    "feature_request",
    "security",
    "general_inquiry",
]
URGENCIES = ["low", "medium", "high", "critical"]
ROUTING_TEAMS = [
    "Tier1_Support",
    "Billing_Finance",
    "Engineering",
    "Security_Trust",
    "Customer_Success",
    "Product",
    "Solutions_Engineering",
]

SYSTEM_PROMPT = f"""You are a support ticket triage agent for a B2B SaaS company.

For every ticket you must:
1. Decide whether looking up the internal knowledge base would help you route
   the ticket correctly or write a more accurate reply. If so, call
   search_knowledge_base. You may call it more than once with different
   queries, or not at all if the ticket is unambiguous (e.g. simple billing
   question you already know how to route).
2. Consider the customer's prior ticket history if provided -- e.g. a
   customer who has filed the same bug three times should probably be
   escalated with higher urgency than a first-time report.
3. Once you have enough information, call submit_triage_decision exactly
   once with your final structured answer. This is the only way to finish
   the task -- plain text responses are not accepted as a final answer.

Valid categories: {", ".join(CATEGORIES)}
Valid urgency levels: {", ".join(URGENCIES)}
Valid routing teams: {", ".join(ROUTING_TEAMS)}

Guidance on urgency: "critical" is reserved for security incidents, data
loss, or full outages. "high" is for a single customer fully blocked from
core functionality. "medium" is a partial impairment or unclear billing
dispute. "low" is a question, request, or cosmetic issue.

Guidance on routing: security reports always go to Security_Trust regardless
of how the customer phrased them. Cancellations for high-value or repeat
customers should go to Customer_Success, not straight to Billing_Finance.

The draft_reply should be a short, warm, specific reply a human agent could
send with light editing -- reference concrete next steps, not vague reassurance.
"""

KB_TOOL = {
    "name": "search_knowledge_base",
    "description": (
        "Search the internal support knowledge base for articles relevant to a "
        "customer's issue. Use natural-language or keyword queries. Returns up "
        "to 3 matching articles with their id, title, and body."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Keywords or a short question describing the customer's issue.",
            }
        },
        "required": ["query"],
    },
}

SUBMIT_TOOL = {
    "name": "submit_triage_decision",
    "description": "Submit the final triage decision for this ticket. Call this exactly once, as the last step.",
    "input_schema": {
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": CATEGORIES},
            "urgency": {"type": "string", "enum": URGENCIES},
            "routing_team": {"type": "string", "enum": ROUTING_TEAMS},
            "draft_reply": {
                "type": "string",
                "description": "A ready-to-edit reply to send to the customer.",
            },
            "confidence": {
                "type": "number",
                "description": "Your confidence in this classification, 0.0-1.0.",
            },
            "kb_articles_used": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Article IDs (e.g. KB-003) that informed this decision. Empty list if none were used.",
            },
            "reasoning": {
                "type": "string",
                "description": "1-2 sentence internal explanation of the routing/urgency call, not shown to the customer.",
            },
        },
        "required": ["category", "urgency", "routing_team", "draft_reply", "confidence", "kb_articles_used", "reasoning"],
    },
}


class TriageAgent:
    def __init__(
        self,
        client: Anthropic | None = None,
        memory: CustomerMemory | None = None,
        kb_search: Callable[[str], list[dict]] = search_knowledge_base,
        model: str = MODEL,
    ):
        self.client = client or Anthropic()
        self.memory = memory or CustomerMemory()
        self.kb_search = kb_search
        self.model = model

    def triage(self, ticket: Ticket, verbose: bool = False) -> TriageResult:
        history_block = self.memory.history_as_prompt_block(ticket.customer_id)
        user_content = f"{ticket.as_prompt_block()}\n\n{history_block}"

        messages: list[dict[str, Any]] = [{"role": "user", "content": user_content}]
        tool_call_log: list[dict[str, Any]] = []

        for _ in range(MAX_TOOL_TURNS):
            response = self.client.messages.create(
                model=self.model,
                max_tokens=1500,
                system=SYSTEM_PROMPT,
                tools=[KB_TOOL, SUBMIT_TOOL],
                messages=messages,
            )

            if response.stop_reason != "tool_use":
                # Model finished without submitting -- nudge it once more.
                messages.append({"role": "assistant", "content": response.content})
                messages.append(
                    {
                        "role": "user",
                        "content": "You must call submit_triage_decision to finish. Please do so now.",
                    }
                )
                continue

            messages.append({"role": "assistant", "content": response.content})
            tool_results = []

            for block in response.content:
                if block.type != "tool_use":
                    continue

                if verbose:
                    print(f"[tool call] {block.name}({json.dumps(block.input)})")
                tool_call_log.append({"name": block.name, "input": block.input})

                if block.name == "search_knowledge_base":
                    results = self.kb_search(block.input["query"])
                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps(results),
                        }
                    )
                elif block.name == "submit_triage_decision":
                    payload = block.input
                    result = TriageResult(
                        ticket_id=ticket.ticket_id,
                        category=payload["category"],
                        urgency=payload["urgency"],
                        routing_team=payload["routing_team"],
                        draft_reply=payload["draft_reply"],
                        confidence=payload["confidence"],
                        kb_articles_used=payload.get("kb_articles_used", []),
                        reasoning=payload.get("reasoning", ""),
                        tool_calls=tool_call_log,
                    )
                    self.memory.record(
                        ticket.customer_id,
                        ticket.ticket_id,
                        ticket.subject,
                        result.category,
                        result.urgency,
                    )
                    return result

            messages.append({"role": "user", "content": tool_results})

        raise RuntimeError(f"Agent did not submit a triage decision within {MAX_TOOL_TURNS} tool turns.")
