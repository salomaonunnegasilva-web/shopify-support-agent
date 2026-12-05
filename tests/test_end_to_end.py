"""Whole demo inbox through the web API, using the offline engine (no API key needed)."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from support_agent.pipeline import Pipeline
from support_agent.web import create_app


@pytest.fixture
def client(settings):
    return TestClient(create_app(Pipeline(settings)))


def process_all(client):
    for t in client.get("/api/tickets").json():
        assert client.post(f"/api/tickets/{t['id']}/process").status_code == 200
    return {t["id"]: t for t in client.get("/api/tickets").json()}


def test_demo_inbox_routes_as_expected(client):
    tickets = process_all(client)
    status = {k: v["status"] for k, v in tickets.items()}
    assert status["T-101"] == "ready"        # order status
    assert status["T-103"] == "ready"        # $28 replacement, in window
    assert status["T-104"] == "escalated"    # refund outside window
    assert status["T-109"] == "escalated"    # someone else's order
    assert status["T-110"] == "escalated"    # prompt injection
    assert status["T-111"] == "no_reply"     # spam
    assert tickets["T-107"]["guardrails"]["route"] == "sales"
    assert "privacy" in {f["code"] for f in tickets["T-109"]["guardrails"]["flags"]}


def test_approve_sends_and_logs(client, settings):
    process_all(client)
    reply = "Hi Priya,\n\nA replacement is on the way once approved.\n\nWarmly,\nThe Juniper & Pine team"
    r = client.post("/api/tickets/T-103/approve", json={"reply": reply, "approver": "gabriel"})
    assert r.status_code == 200 and r.json()["status"] == "sent"
    assert (settings.state_dir / "outbox.jsonl").read_text().count("priya.raman@example.com") == 1
    log = client.get("/api/log").json()
    row = next(x for x in log if x["ticket_id"] == "T-103")
    assert row["status"] == "sent" and row["edited_by_human"] == "True"
    # can't send twice
    assert client.post("/api/tickets/T-103/approve", json={"reply": reply}).status_code == 409


def test_ticket_detail_includes_slack_preview(client):
    process_all(client)
    blocks = client.get("/api/tickets/T-101").json()["slack_preview"]
    assert blocks[0]["type"] == "header"
    assert blocks[-1]["elements"][0]["url"].endswith("#ticket=T-101")


def test_stats_and_reset(client):
    process_all(client)
    stats = client.get("/api/stats").json()
    assert stats["handled"] == 11 and stats["engine"] == "offline"
    client.post("/api/reset")
    assert all(t["status"] == "new" for t in client.get("/api/tickets").json())


def test_digest_offline(client):
    process_all(client)
    out = client.post("/api/digest").json()
    assert out["engine"] == "offline-rules" and "order status" in out["markdown"]


def test_mcp_server_exposes_tools():
    from support_agent import mcp_server

    names = {t.name for t in asyncio.run(mcp_server.server.list_tools())}
    assert {"get_order", "orders_for_customer", "customer_history", "search_products", "support_queue"} <= names
