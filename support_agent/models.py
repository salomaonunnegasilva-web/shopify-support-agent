"""The structured decision the agent returns for every ticket."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Category = Literal[
    "order_status",
    "damaged_item",
    "return_refund",
    "product_question",
    "address_change",
    "wholesale_lead",
    "complaint_escalation",
    "privacy_request",
    "spam",
    "other",
]
ActionType = Literal[
    "send_replacement",
    "refund",
    "update_shipping_address",
    "create_wholesale_lead",
    "escalate_to_manager",
]


class ProposedAction(BaseModel):
    type: ActionType
    amount_usd: float | None = None
    details: str = ""


class TicketDecision(BaseModel):
    category: Category
    priority: Literal["low", "normal", "high", "urgent"]
    sentiment: Literal["positive", "neutral", "negative", "angry"]
    order_number: str | None = None
    summary: str = Field(description="One line for the ops log.")
    draft_reply: str = Field(description="Customer-facing reply. Empty string when no reply should be sent.")
    proposed_actions: list[ProposedAction] = Field(default_factory=list)
    confidence: float
    needs_human_reason: str | None = None


def _nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


# Hand-written JSON schema for structured outputs (output_config.format).
# Kept explicit rather than generated so every object has additionalProperties: false.
DECISION_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": list(Category.__args__)},
        "priority": {"type": "string", "enum": ["low", "normal", "high", "urgent"]},
        "sentiment": {"type": "string", "enum": ["positive", "neutral", "negative", "angry"]},
        "order_number": _nullable({"type": "string"}),
        "summary": {"type": "string"},
        "draft_reply": {"type": "string"},
        "proposed_actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": list(ActionType.__args__)},
                    "amount_usd": _nullable({"type": "number"}),
                    "details": {"type": "string"},
                },
                "required": ["type", "amount_usd", "details"],
                "additionalProperties": False,
            },
        },
        "confidence": {"type": "number"},
        "needs_human_reason": _nullable({"type": "string"}),
    },
    "required": [
        "category",
        "priority",
        "sentiment",
        "order_number",
        "summary",
        "draft_reply",
        "proposed_actions",
        "confidence",
        "needs_human_reason",
    ],
    "additionalProperties": False,
}
