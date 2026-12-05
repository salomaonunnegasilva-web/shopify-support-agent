"""Store data access: a JSON-backed demo store and a live Shopify Admin GraphQL client.

Both return the same normalized dict shapes, so the agent, the MCP server and the
guardrails never care which one is behind them.
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any, Protocol

from .config import DATA_DIR, Settings


class Store(Protocol):
    def orders_for_email(self, email: str) -> list[dict[str, Any]]: ...
    def get_order(self, order_number: str) -> dict[str, Any] | None: ...
    def search_products(self, query: str) -> list[dict[str, Any]]: ...
    def customer(self, email: str) -> dict[str, Any] | None: ...


def normalize_order_number(value: str) -> str:
    return str(value).strip().lstrip("#").strip()


class DemoStore:
    """Synthetic Juniper & Pine data from data/*.json."""

    name = "demo"

    def __init__(self, data_dir: Path = DATA_DIR):
        self._orders = json.loads((data_dir / "orders.json").read_text(encoding="utf-8"))
        self._products = json.loads((data_dir / "products.json").read_text(encoding="utf-8"))
        self._customers = json.loads((data_dir / "customers.json").read_text(encoding="utf-8"))

    def orders_for_email(self, email: str) -> list[dict[str, Any]]:
        email = email.lower()
        return [o for o in self._orders if o["email"].lower() == email]

    def get_order(self, order_number: str) -> dict[str, Any] | None:
        number = normalize_order_number(order_number)
        return next((o for o in self._orders if o["order_number"] == number), None)

    def search_products(self, query: str) -> list[dict[str, Any]]:
        words = [w for w in query.lower().replace(",", " ").split() if len(w) > 2]
        scored = []
        for p in self._products:
            haystack = f"{p['title']} {p['details']} {p['sku']}".lower()
            score = sum(1 for w in words if w in haystack)
            if score:
                scored.append((score, p))
        scored.sort(key=lambda pair: -pair[0])
        return [p for _, p in scored[:5]]

    def customer(self, email: str) -> dict[str, Any] | None:
        email = email.lower()
        return next((c for c in self._customers if c["email"].lower() == email), None)


class ShopifyStore:
    """Live Shopify store via the Admin GraphQL API (custom app access token).

    Needs read_orders, read_customers and read_products scopes.
    """

    name = "shopify"

    _ORDER_FIELDS = """
      name email createdAt displayFinancialStatus displayFulfillmentStatus
      customer { firstName lastName }
      totalPriceSet { shopMoney { amount } }
      shippingAddress { city provinceCode zip }
      lineItems(first: 25) { nodes { title quantity sku originalUnitPriceSet { shopMoney { amount } } } }
      fulfillments(first: 5) { displayStatus deliveredAt trackingInfo(first: 3) { company number url } }
    """

    def __init__(self, settings: Settings):
        self._url = (
            f"https://{settings.shopify_domain}/admin/api/{settings.shopify_api_version}/graphql.json"
        )
        self._token = settings.shopify_token

    def _query(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        req = urllib.request.Request(
            self._url,
            data=json.dumps({"query": query, "variables": variables}).encode(),
            headers={"Content-Type": "application/json", "X-Shopify-Access-Token": self._token},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read())
        if payload.get("errors"):
            raise RuntimeError(f"Shopify GraphQL error: {payload['errors']}")
        return payload["data"]

    def _normalize(self, node: dict[str, Any]) -> dict[str, Any]:
        fulfillments = node.get("fulfillments") or []
        tracking = None
        delivered_at = None
        for f in fulfillments:
            if f.get("deliveredAt"):
                delivered_at = f["deliveredAt"][:10]
            for t in f.get("trackingInfo") or []:
                tracking = {
                    "company": t.get("company"),
                    "number": t.get("number"),
                    "url": t.get("url"),
                    "status": (f.get("displayStatus") or "").lower(),
                }
        customer = node.get("customer") or {}
        address = node.get("shippingAddress") or {}
        return {
            "order_number": normalize_order_number(node["name"]),
            "email": node.get("email") or "",
            "customer_name": f"{customer.get('firstName', '')} {customer.get('lastName', '')}".strip(),
            "created_at": node["createdAt"][:10],
            "financial_status": (node.get("displayFinancialStatus") or "").lower(),
            "fulfillment_status": (node.get("displayFulfillmentStatus") or "").lower(),
            "delivered_at": delivered_at,
            "total": float(node["totalPriceSet"]["shopMoney"]["amount"]),
            "line_items": [
                {
                    "sku": li.get("sku"),
                    "title": li["title"],
                    "quantity": li["quantity"],
                    "price": float(li["originalUnitPriceSet"]["shopMoney"]["amount"]),
                }
                for li in node["lineItems"]["nodes"]
            ],
            "tracking": tracking,
            "shipping_address": {
                "city": address.get("city"),
                "province": address.get("provinceCode"),
                "zip": address.get("zip"),
            },
        }

    def orders_for_email(self, email: str) -> list[dict[str, Any]]:
        q = f"query($q: String!) {{ orders(first: 10, query: $q, sortKey: CREATED_AT, reverse: true) {{ nodes {{ {self._ORDER_FIELDS} }} }} }}"
        data = self._query(q, {"q": f'email:"{email}"'})
        return [self._normalize(n) for n in data["orders"]["nodes"]]

    def get_order(self, order_number: str) -> dict[str, Any] | None:
        q = f"query($q: String!) {{ orders(first: 1, query: $q) {{ nodes {{ {self._ORDER_FIELDS} }} }} }}"
        data = self._query(q, {"q": f"name:#{normalize_order_number(order_number)}"})
        nodes = data["orders"]["nodes"]
        return self._normalize(nodes[0]) if nodes else None

    def search_products(self, query: str) -> list[dict[str, Any]]:
        q = """query($q: String!) { products(first: 5, query: $q) { nodes {
              title description
              variants(first: 10) { nodes { sku price inventoryQuantity } } } } }"""
        data = self._query(q, {"q": query})
        results = []
        for p in data["products"]["nodes"]:
            for v in p["variants"]["nodes"]:
                results.append(
                    {
                        "sku": v.get("sku"),
                        "title": p["title"],
                        "price": float(v["price"]),
                        "inventory": v.get("inventoryQuantity"),
                        "details": p.get("description", "")[:600],
                    }
                )
        return results[:5]

    def customer(self, email: str) -> dict[str, Any] | None:
        q = """query($q: String!) { customers(first: 1, query: $q) { nodes {
              displayName email numberOfOrders } } }"""
        nodes = self._query(q, {"q": f'email:"{email}"'})["customers"]["nodes"]
        if not nodes:
            return None
        c = nodes[0]
        # Prior tickets would come from the helpdesk (Gorgias, Zendesk...), not Shopify.
        return {
            "email": c["email"],
            "name": c["displayName"],
            "orders_count": int(c["numberOfOrders"]),
            "prior_tickets": [],
        }


def get_store(settings: Settings) -> Store:
    return ShopifyStore(settings) if settings.shopify_live else DemoStore()
