"""
tools.py — Ember tool schemas (JSON-schema compatible, OpenAI function-calling shape).
Defined once; imported by the Ember client and the fixture validator.
"""

from typing import Any

# ── tool definitions (sent to Ember as `tools`) ───────────────────────────────

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "record_document_summary",
            "description": (
                "Record a concise summary of the document and its key metadata. "
                "Call this exactly once per document, before any record_obligation calls."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {
                        "type": "string",
                        "description": "2–4 sentence plain-language summary of the document.",
                    },
                    "doc_type": {
                        "type": "string",
                        "description": (
                            "Document category, e.g. lease, utility_notice, court_hearing, "
                            "insurance_renewal, benefits_letter, invoice, contract, other."
                        ),
                    },
                    "sender": {
                        "type": "string",
                        "description": "Name or organisation of the document sender, if stated.",
                    },
                    "doc_date": {
                        "type": "string",
                        "description": (
                            "Date the document was issued or dated, exactly as written "
                            "in the document, e.g. 'January 15, 2027'. "
                            "Omit if not explicitly stated."
                        ),
                    },
                },
                "required": ["summary", "doc_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_obligation",
            "description": (
                "Record a single deadline, due date, required action, or financial obligation "
                "found in the document. Call once per obligation. "
                "source_quote must be a verbatim substring of the document text."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "Short label for the obligation, e.g. 'Rent due', 'Shutoff date'.",
                    },
                    "counterparty": {
                        "type": "string",
                        "description": "Who the obligation is owed to or enforced by, if stated.",
                    },
                    "due_date_text": {
                        "type": "string",
                        "description": (
                            "The date or time phrase exactly as written in the document. "
                            "Do NOT compute or reformat dates."
                        ),
                    },
                    "amount": {
                        "type": "string",
                        "description": "Dollar amount or other quantity, as written, if applicable.",
                    },
                    "action_required": {
                        "type": "string",
                        "description": "What must be done by the due date, in a sentence or two.",
                    },
                    "source_quote": {
                        "type": "string",
                        "description": (
                            "Verbatim substring from the document that establishes this obligation. "
                            "Must appear character-for-character in the source text."
                        ),
                    },
                },
                "required": ["title", "due_date_text", "source_quote", "action_required"],
            },
        },
    },
]

# Convenience name-lookup for dispatch.
TOOL_NAMES = {t["function"]["name"] for t in TOOLS}
