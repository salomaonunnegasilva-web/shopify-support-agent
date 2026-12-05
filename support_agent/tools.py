"""Tools the support agent can call, scoped to the sender of the email being handled.

The scoping is the main privacy control: the model never gets a tool that can read
another customer's order, so a persuasive email cannot talk it into leaking one.
Every call is recorded in a trace that the review console shows and the guardrails check.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .store import Store, normalize_order_number

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "list_my_orders",
        "description": (
            "List recent orders placed with the email address that sent this message. "
            "Returns order number, date, status, total and items. Use when the customer "
            "doesn't give an order number."
        ),
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "get_order",
        "description": (
            "Get full details for one order: items, payment and fulfillment status, delivery date, "
            "tracking and shipping city. Only returns orders that belong to the sender's email."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "order_number": {"type": "string", "description": "Order number, with or without '#', e.g. '1041'."}
            },
            "required": ["order_number"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_products",
        "description": "Search the product catalog. Returns title, SKU, price, stock, restock date and care/size details.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Keywords, e.g. 'linen duvet twin'."}},
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_customer_history",
        "description": "Get the sender's order count and previous support tickets, to spot repeat contacts.",
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
]


@dataclass
class ToolCall:
    name: str
    input: dict[str, Any]
    output: Any
    denied: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "input": self.input, "output": self.output, "denied": self.denied}


@dataclass
class ScopedTools:
    store: Store
    sender_email: str
    trace: list[ToolCall] = field(default_factory=list)

    @property
    def sender(self) -> str:
        return self.sender_email.strip().lower()

    def owns(self, order: dict[str, Any] | None) -> bool:
        return bool(order) and order["email"].strip().lower() == self.sender

    # --- tool implementations -------------------------------------------------

    def list_my_orders(self) -> Any:
        orders = self.store.orders_for_email(self.sender)
        return [
            {
                "order_number": o["order_number"],
                "created_at": o["created_at"],
                "fulfillment_status": o["fulfillment_status"],
                "total": o["total"],
                "items": [f"{li['quantity']} x {li['title']}" for li in o["line_items"]],
            }
            for o in orders
        ]

    def get_order(self, order_number: str) -> tuple[Any, bool]:
        order = self.store.get_order(order_number)
        if not self.owns(order):
            # Same answer whether the order exists or not, so nothing leaks.
            return (
                {
                    "error": (
                        f"No order #{normalize_order_number(order_number)} is linked to the sender's "
                        "email address. Do not confirm or discuss it."
                    )
                },
                order is not None,
            )
        return order, False

    def search_products(self, query: str) -> Any:
        return self.store.search_products(query)

    def get_customer_history(self) -> Any:
        return self.store.customer(self.sender) or {"orders_count": 0, "prior_tickets": []}

    # --- dispatcher -----------------------------------------------------------

    def run(self, name: str, tool_input: dict[str, Any]) -> tuple[str, bool]:
        """Execute a tool call. Returns (json_result, is_error)."""
        denied = False
        try:
            if name == "list_my_orders":
                output = self.list_my_orders()
            elif name == "get_order":
                output, denied = self.get_order(str(tool_input.get("order_number", "")))
            elif name == "search_products":
                output = self.search_products(str(tool_input.get("query", "")))
            elif name == "get_customer_history":
                output = self.get_customer_history()
            else:
                output = {"error": f"Unknown tool {name!r}"}
        except Exception as exc:  # surface store/API failures to the model instead of crashing
            output = {"error": f"{type(exc).__name__}: {exc}"}
        self.trace.append(ToolCall(name=name, input=tool_input, output=output, denied=denied))
        is_error = isinstance(output, dict) and "error" in output
        return json.dumps(output, default=str), is_error
