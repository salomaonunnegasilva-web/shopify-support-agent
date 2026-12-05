"""MCP server exposing the store to Claude Code / Claude Desktop for support staff.

Registered in .mcp.json, so opening this repo in Claude Code gives the team tools like
"look up order 1041" or "which customers asked about the Black Fig backorder?".

Unlike the customer-facing agent (tools.py), these tools are for staff and are not
scoped to one sender. Run with:  python -m support_agent mcp
"""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from .config import get_settings
from .state import TicketStore
from .store import get_store

settings = get_settings()
store = get_store(settings)
server = MCPServer(
    name="juniper-pine-support",
    instructions=(
        "Internal support tools for the Juniper & Pine Shopify store: order lookup, "
        "customer history, product catalog and the AI support queue. Follow the "
        "support-reply skill for policies before promising refunds or changes."
    ),
)


@server.tool()
def get_order(order_number: str) -> dict[str, Any]:
    """Full details for one Shopify order (items, status, delivery date, tracking)."""
    return store.get_order(order_number) or {"error": f"Order {order_number} not found"}


@server.tool()
def orders_for_customer(email: str) -> list[dict[str, Any]]:
    """All recent orders for a customer email address."""
    return store.orders_for_email(email)


@server.tool()
def customer_history(email: str) -> dict[str, Any]:
    """Order count and previous support tickets for a customer."""
    return store.customer(email) or {"error": f"No customer with email {email}"}


@server.tool()
def search_products(query: str) -> list[dict[str, Any]]:
    """Search the product catalog: price, stock, restock date, care and size details."""
    return store.search_products(query)


@server.tool()
def support_queue(status: str = "all") -> list[dict[str, Any]]:
    """Tickets in the AI support queue. status: all, new, ready, escalated, sent, no_reply."""
    tickets = TicketStore(settings.state_dir).all()
    if status != "all":
        tickets = [t for t in tickets if t["status"] == status]
    return [
        {
            "id": t["id"],
            "from": t["from_email"],
            "subject": t["subject"],
            "status": t["status"],
            "category": (t.get("decision") or {}).get("category"),
            "summary": (t.get("decision") or {}).get("summary"),
            "flags": [f["code"] for f in (t.get("guardrails") or {}).get("flags", [])],
        }
        for t in tickets
    ]


def main() -> None:
    server.run()  # stdio transport


if __name__ == "__main__":
    main()
