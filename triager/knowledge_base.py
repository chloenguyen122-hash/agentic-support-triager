"""Mock knowledge base.

In a real product this would be a vector index over Salesforce Knowledge /
Zendesk articles. Here it's a small in-memory dict so the project stays
runnable with zero external services -- the point is the *tool-use pattern*,
not the retrieval technology.
"""
from __future__ import annotations

ARTICLES: dict[str, dict] = {
    "KB-001": {
        "title": "How to reset your account password",
        "category": "account_access",
        "tags": ["password", "reset", "login", "locked out", "2fa", "mfa"],
        "body": (
            "Go to Settings > Security > Reset Password. A reset link is "
            "emailed within 5 minutes. If using SSO, passwords are managed "
            "by your identity provider (Okta/Azure AD), not us -- direct "
            "the customer there. If 2FA device is lost, support can issue "
            "a temporary bypass code after identity verification."
        ),
    },
    "KB-002": {
        "title": "Understanding your monthly invoice",
        "category": "billing",
        "tags": ["invoice", "charge", "billing", "payment", "credit card", "refund"],
        "body": (
            "Invoices are generated on the customer's contract anniversary "
            "date. Line items map to seats + usage-based add-ons. Duplicate "
            "or unexpected charges are usually caused by a mid-cycle plan "
            "upgrade being prorated. Refunds over $500 require Finance "
            "team approval."
        ),
    },
    "KB-003": {
        "title": "API rate limit errors (429)",
        "category": "technical_bug",
        "tags": ["429", "rate limit", "api", "throttle", "error", "timeout"],
        "body": (
            "Default API rate limit is 1000 req/min per org. 429 responses "
            "include a Retry-After header. Sustained overages should be "
            "routed to Engineering to evaluate a limit increase; one-off "
            "spikes are usually a customer-side retry storm."
        ),
    },
    "KB-004": {
        "title": "Data export is stuck in 'processing'",
        "category": "technical_bug",
        "tags": ["export", "stuck", "processing", "download", "csv", "report"],
        "body": (
            "Exports over 500k rows can take up to 2 hours. If an export "
            "has been stuck for more than 4 hours, it has likely failed "
            "silently -- Engineering should check the export worker queue "
            "for a dead job matching the org ID."
        ),
    },
    "KB-005": {
        "title": "Requesting a new feature or integration",
        "category": "feature_request",
        "tags": ["feature request", "integration", "roadmap", "suggestion"],
        "body": (
            "Feature requests are logged to the Product team's backlog for "
            "prioritization. There is no committed timeline to share with "
            "customers. Offer to add them to the beta waitlist if a "
            "similar feature is already in private beta."
        ),
    },
    "KB-006": {
        "title": "Reporting a suspected security issue",
        "category": "security",
        "tags": ["security", "breach", "vulnerability", "suspicious", "phishing", "unauthorized access"],
        "body": (
            "Any report of unauthorized account access, data exposure, or "
            "a potential vulnerability must be escalated to the Security "
            "team immediately -- do not attempt to resolve in normal "
            "support queue. Acknowledge receipt within 1 hour per policy."
        ),
    },
    "KB-007": {
        "title": "Cancelling or downgrading a subscription",
        "category": "billing",
        "tags": ["cancel", "downgrade", "subscription", "churn", "close account"],
        "body": (
            "Cancellations take effect at the end of the current billing "
            "period. Route to the Customer Success / retention team before "
            "processing if the account is above the strategic-account ARR "
            "threshold, so they have a chance to reach out first."
        ),
    },
    "KB-008": {
        "title": "Single Sign-On (SSO) configuration help",
        "category": "account_access",
        "tags": ["sso", "saml", "okta", "azure ad", "configuration", "login failed"],
        "body": (
            "SSO setup issues are almost always a SAML metadata mismatch. "
            "Ask the customer for their identity provider name and the "
            "exact error shown at the IdP redirect step. Route to the "
            "Solutions Engineering team for anything involving raw SAML "
            "assertions or certificate errors."
        ),
    },
}


def search_knowledge_base(query: str, top_k: int = 3) -> list[dict]:
    """Very small keyword-overlap search over the mock KB.

    Returns the top_k articles ranked by how many query terms match the
    article's tags/title/body. Good enough to demonstrate the tool-use loop
    without pulling in a real retrieval stack.
    """
    query_terms = {t.lower() for t in query.replace("/", " ").split() if len(t) > 2}
    if not query_terms:
        return []

    scored = []
    for article_id, article in ARTICLES.items():
        haystack = " ".join(
            [article["title"], article["category"], " ".join(article["tags"]), article["body"]]
        ).lower()
        score = sum(1 for term in query_terms if term in haystack)
        if score > 0:
            scored.append((score, article_id, article))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [
        {"article_id": article_id, "title": article["title"], "category": article["category"], "body": article["body"]}
        for _, article_id, article in scored[:top_k]
    ]
