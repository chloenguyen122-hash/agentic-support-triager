# Support Ticket Auto-Triager

A small agentic system that takes a raw customer support ticket and produces
a **category, urgency level, routing recommendation, and a draft reply** —
the same "classify and route" problem that sits underneath products like
Salesforce Agentforce, just built from scratch in an afternoon to understand
the mechanics: **tool use, memory, and evaluation** for an LLM agent.

## The problem

Support teams burn a lot of human time on the first 30 seconds of every
ticket: reading it, deciding what it's about, deciding how urgent it is,
deciding who should own it, and writing a first-pass reply. That triage step
is repetitive, error-prone under volume, and a natural place for an agent —
not a static classifier — because the right answer sometimes depends on
*context the model has to go look up* (a knowledge base article, the
customer's ticket history) rather than the ticket text alone.

## How it works

```
Ticket  --->  Claude (with tools)  --->  TriageResult
                 |        ^
                 |        |
        search_knowledge_base   submit_triage_decision
           (optional,               (mandatory,
            model decides)           terminal action)
```

1. **The model gets the ticket, plus the customer's prior ticket history**
   (if any), and two tools — it is *not* told to call them in a fixed order.
2. **`search_knowledge_base(query)`** — the model decides for itself whether
   the ticket is ambiguous enough to warrant a lookup (e.g. "429 errors" ->
   worth checking the KB for the known rate-limit article) or whether it
   already has enough to answer (e.g. "please cancel my plan" needs no KB
   lookup). This is the "tool use" piece: the agent chooses *when* to act,
   not just *how*.
3. **`submit_triage_decision(...)`** — the only way the agent can finish.
   Instead of asking the model to "please respond in JSON" (which is flaky),
   the final structured answer *is* a tool call with a strict JSON schema.
   Claude can call `search_knowledge_base` zero or more times first, but the
   loop doesn't end until `submit_triage_decision` is called.
4. **Memory** — every completed ticket is appended to a small JSON store
   keyed by `customer_id`. The next ticket from that customer includes a
   summary of their history in the prompt, so e.g. a third repeat bug report
   gets escalated instead of triaged fresh each time. See
   [`triager/memory.py`](triager/memory.py).
5. **Knowledge base** — a mock KB of 8 articles
   ([`triager/knowledge_base.py`](triager/knowledge_base.py)) searched with
   simple keyword overlap. Swappable for a real vector index without
   touching the agent loop — the tool's *interface* (a query string in, a
   list of articles out) is what the model depends on, not the
   implementation.

## Project layout

```
main.py                    CLI entry point — triage one ticket
triager/
  agent.py                 The tool-use loop (the core of the project)
  knowledge_base.py        Mock KB + search tool
  memory.py                Per-customer ticket history (JSON-backed)
  models.py                Ticket / TriageResult dataclasses
eval/
  tickets.json             10 hand-labeled test tickets
  run_eval.py              Scores category/urgency/routing accuracy
tests/
  test_agent_offline.py    Tool-use loop tested against a fake Claude client
                            (no API key needed, this is what CI would run)
examples/
  sample_ticket.json       A ticket to try via `python main.py --ticket ...`
```

## Setup

```bash
git clone <this repo>
cd support-ticket-triager
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then paste your key into .env
```

Get a key from [console.anthropic.com](https://console.anthropic.com) ->
Settings -> API Keys, and put it in `.env`:

```
ANTHROPIC_API_KEY=sk-ant-...
```

## Usage

```bash
# Triage the bundled example ticket, printing tool calls as they happen
python main.py --ticket examples/sample_ticket.json --verbose

# Or triage an ad-hoc ticket
python main.py --customer-id cust_042 \
  --subject "Can't log in" \
  --body "Password reset link isn't working for me."
```

Output is the final structured decision:

```json
{
  "ticket_id": "T-1001",
  "category": "technical_bug",
  "urgency": "high",
  "routing_team": "Engineering",
  "draft_reply": "...",
  "confidence": 0.9,
  "kb_articles_used": ["KB-003"],
  "reasoning": "..."
}
```

## Example transcript (illustrative)

> **Note:** this repo was built without an Anthropic API key on hand, so
> this transcript is a realistic, hand-constructed illustration of the tool
> use flow — not a captured live response. The exact same flow is exercised
> against a fake Claude client in
> [`tests/test_agent_offline.py`](tests/test_agent_offline.py), which
> passes. Run `python main.py --ticket examples/sample_ticket.json
> --verbose` yourself with a real key to see the live version.

**Input** ([`examples/sample_ticket.json`](examples/sample_ticket.json)):

```json
{
  "ticket_id": "T-1001",
  "customer_id": "cust_042",
  "subject": "Getting 429 errors on every API call since this morning",
  "body": "We upgraded our integration last night to poll more frequently and now every single request to /v1/records is failing with a 429. This is blocking our nightly sync job for our biggest client. Please help ASAP."
}
```

**Turn 1** — model decides the ticket is worth a KB lookup and calls the tool:

```
[tool call] search_knowledge_base({"query": "429 rate limit api errors"})
-> [{"article_id": "KB-003", "title": "API rate limit errors (429)", ...}]
```

**Turn 2** — with the KB article in hand, the model finalizes:

```
[tool call] submit_triage_decision({
  "category": "technical_bug",
  "urgency": "high",
  "routing_team": "Engineering",
  "draft_reply": "Thanks for flagging this, and sorry for the disruption to your sync job. It looks like the increased polling frequency from last night's change is hitting our default rate limit of 1000 requests/min (that's what the 429s mean). I'm escalating this to Engineering now to see if we should raise your org's limit given the new polling schedule -- I'll follow up within the hour with next steps.",
  "confidence": 0.9,
  "kb_articles_used": ["KB-003"],
  "reasoning": "Matches the known rate-limit pattern in KB-003; single customer blocked on a business-critical sync job, not a full outage, so high rather than critical."
})
```

**Result:** ticket is routed to Engineering, tagged `high` urgency, and this
ticket is now recorded under `cust_042`'s history — so if they file another
429 report next week, the agent will see it and can escalate further instead
of treating it as a fresh issue.

## Evaluation

[`eval/tickets.json`](eval/tickets.json) has 10 hand-labeled tickets spanning
every category, all four urgency levels, and one case
(`EVAL-09`) that seeds prior ticket history to test whether the agent
escalates a repeat complaint. Run it with:

```bash
python -m eval.run_eval
```

It scores **category**, **urgency**, and **routing team** accuracy
separately (rather than a single pass/fail), because a model getting routing
right while being one urgency level off is a meaningfully different failure
mode from getting the category wrong outright — collapsing them into one
number would hide that. Sample output format:

```
TICKET     CATEGORY   URGENCY    ROUTING     GOT vs EXPECTED
EVAL-01    PASS                              got=(...)  expected=(...)
...
--- Summary ---
Category accuracy:      100%
Urgency accuracy:       90%
Routing accuracy:       90%
Exact match (all 3):    80%  (8/10)
```

(Requires a live API key — this is the one part of the repo that costs real
tokens to run, roughly 10 tickets x 1-3 model calls each.)

## Design notes / what I'd do differently at scale

- **Structured output via a terminal tool call** instead of prompting for
  JSON directly was the single biggest reliability win — it uses Claude's
  native tool schema validation instead of hoping the model's prose parses.
- **The KB is a dict, not a vector store**, on purpose — the interesting
  part of this project is the agent's *decision* to call a tool, not the
  retrieval quality. A real deployment would swap in embeddings + a proper
  index behind the same `search_knowledge_base(query) -> list[dict]`
  signature.
- **Memory is per-customer and flat** (last N tickets). A production version
  would want memory that generalizes across the whole customer base (e.g.
  "this looks like the same bug 12 other customers reported this week") --
  that's a multi-ticket correlation problem, not a per-customer one, and a
  natural next step toward the kind of agent telemetry / trust boundaries
  described in Salesforce's Agentforce work.
- **No human-in-the-loop gate** — right now the agent's output is a draft,
  assumed to go to a human queue. A real triager needs an explicit
  confidence threshold below which it stops short of auto-routing and
  escalates to a person instead.
