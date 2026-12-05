"""Ticket queue persisted to a JSON file (swap for a database in production)."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from .config import DATA_DIR

_LOCK = threading.Lock()

TICKET_DEFAULTS: dict[str, Any] = {
    "status": "new",
    "decision": None,
    "guardrails": None,
    "trace": [],
    "engine": None,
    "usage": None,
    "duration_s": None,
    "final_reply": None,
    "approved_by": None,
    "sent_at": None,
    "error": None,
}


class TicketStore:
    def __init__(self, state_dir: Path):
        self.path = Path(state_dir) / "tickets.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.reset()

    def _read(self) -> list[dict[str, Any]]:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, tickets: list[dict[str, Any]]) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(tickets, indent=2, default=str), encoding="utf-8")
        tmp.replace(self.path)

    def reset(self) -> None:
        inbox = json.loads((DATA_DIR / "inbox.json").read_text(encoding="utf-8"))
        with _LOCK:
            self._write([{**t, **TICKET_DEFAULTS} for t in inbox])

    def all(self) -> list[dict[str, Any]]:
        with _LOCK:
            return self._read()

    def get(self, ticket_id: str) -> dict[str, Any] | None:
        return next((t for t in self.all() if t["id"] == ticket_id), None)

    def update(self, ticket_id: str, **fields: Any) -> dict[str, Any]:
        with _LOCK:
            tickets = self._read()
            for t in tickets:
                if t["id"] == ticket_id:
                    t.update(fields)
                    self._write(tickets)
                    return t
        raise KeyError(ticket_id)

    def add(self, new_tickets: list[dict[str, Any]]) -> int:
        """Append tickets (e.g. from an IMAP sync), skipping ids already present."""
        with _LOCK:
            tickets = self._read()
            known = {t["id"] for t in tickets}
            added = [{**t, **TICKET_DEFAULTS} for t in new_tickets if t["id"] not in known]
            self._write(tickets + added)
            return len(added)
