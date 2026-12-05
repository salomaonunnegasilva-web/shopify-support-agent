"""Ticket lifecycle: new -> (agent + guardrails) -> ready / escalated / no_reply -> sent / dismissed."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from . import channels, guardrails
from .agent import Agent, AgentError, get_agent
from .config import Settings
from .state import TicketStore
from .store import Store, get_store
from .tools import ScopedTools

log = logging.getLogger(__name__)


class Pipeline:
    def __init__(self, settings: Settings, store: Store | None = None, agent: Agent | None = None,
                 tickets: TicketStore | None = None):
        self.settings = settings
        self.store = store or get_store(settings)
        self._agent = agent
        self.tickets = tickets or TicketStore(settings.state_dir)

    @property
    def agent(self) -> Agent:
        if self._agent is None:  # created lazily so the console starts without an API key
            self._agent = get_agent(self.settings)
        return self._agent

    def process(self, ticket_id: str) -> dict[str, Any]:
        ticket = self.tickets.get(ticket_id)
        if ticket is None:
            raise KeyError(ticket_id)
        if ticket["status"] not in ("new", "error"):
            return ticket
        self.tickets.update(ticket_id, status="processing", error=None)

        tools = ScopedTools(self.store, ticket["from_email"])
        try:
            result = self.agent.decide(ticket, tools)
        except (AgentError, Exception) as exc:  # keep the queue moving; a person picks it up
            log.exception("Agent failed on %s", ticket_id)
            return self.tickets.update(ticket_id, status="error", error=f"{type(exc).__name__}: {exc}",
                                       trace=[c.to_dict() for c in tools.trace])

        checks = guardrails.check(
            result.decision,
            email_text=f"{ticket['subject']}\n{ticket['body']}",
            sender_email=ticket["from_email"],
            trace=tools.trace,
            store=self.store,
            settings=self.settings,
        )
        ticket = self.tickets.update(
            ticket_id,
            status=checks.status,
            decision=result.decision.model_dump(),
            guardrails=checks.to_dict(),
            trace=[c.to_dict() for c in tools.trace],
            engine=result.engine,
            usage=result.usage,
            duration_s=result.duration_s,
        )
        try:
            channels.notify_slack(self.settings, ticket)
        except Exception:
            log.exception("Slack notification failed for %s", ticket_id)
        if checks.status == "no_reply":
            channels.append_log(self.settings, ticket)
        return ticket

    def approve(self, ticket_id: str, reply: str, approver: str = "reviewer") -> dict[str, Any]:
        ticket = self.tickets.get(ticket_id)
        if ticket is None:
            raise KeyError(ticket_id)
        if ticket["status"] not in ("ready", "escalated"):
            raise ValueError(f"Ticket {ticket_id} is {ticket['status']}, not awaiting approval.")
        if not reply.strip():
            raise ValueError("Reply is empty.")
        channel = channels.send_reply(self.settings, ticket, reply)
        ticket = self.tickets.update(
            ticket_id, status="sent", final_reply=reply, approved_by=approver,
            sent_at=datetime.now(timezone.utc).isoformat(), sent_via=channel,
        )
        channels.append_log(self.settings, ticket)
        return ticket

    def dismiss(self, ticket_id: str, approver: str = "reviewer") -> dict[str, Any]:
        ticket = self.tickets.update(ticket_id, status="dismissed", approved_by=approver)
        channels.append_log(self.settings, ticket)
        return ticket

    def sync_inbox(self) -> int:
        return self.tickets.add(channels.fetch_imap(self.settings))

    def stats(self) -> dict[str, Any]:
        tickets = self.tickets.all()
        handled = [t for t in tickets if t.get("decision")]
        by_status: dict[str, int] = {}
        for t in tickets:
            by_status[t["status"]] = by_status.get(t["status"], 0) + 1
        costs = [t["usage"].get("estimated_cost_usd") for t in handled if t.get("usage") and t["usage"].get("estimated_cost_usd")]
        durations = [t["duration_s"] for t in handled if t.get("duration_s")]
        sent = [t for t in tickets if t["status"] == "sent"]
        edited = [t for t in sent if (t.get("final_reply") or "").strip() != (t["decision"]["draft_reply"] or "").strip()]
        return {
            "total": len(tickets),
            "by_status": by_status,
            "handled": len(handled),
            "ready_rate": round(by_status.get("ready", 0) / len(handled), 2) if handled else None,
            "avg_agent_seconds": round(sum(durations) / len(durations), 1) if durations else None,
            "total_cost_usd": round(sum(costs), 4) if costs else None,
            "sent": len(sent),
            "sent_unedited": len(sent) - len(edited),
            "store": getattr(self.store, "name", "custom"),
            "engine": self.settings.engine,
            "model": self.settings.model,
        }
