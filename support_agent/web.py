"""Review console: FastAPI backend + a single-page UI in static/."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import channels, digest
from .config import get_settings
from .pipeline import Pipeline

STATIC = Path(__file__).parent / "static"


class ApproveBody(BaseModel):
    reply: str
    approver: str = "reviewer"


def create_app(pipeline: Pipeline | None = None) -> FastAPI:
    settings = get_settings()
    pipe = pipeline or Pipeline(settings)
    app = FastAPI(title="Juniper & Pine support agent")
    app.state.pipeline = pipe

    def _ticket(ticket_id: str) -> dict:
        ticket = pipe.tickets.get(ticket_id)
        if ticket is None:
            raise HTTPException(404, f"No ticket {ticket_id}")
        return ticket

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/api/tickets")
    def list_tickets() -> list[dict]:
        return pipe.tickets.all()

    @app.get("/api/tickets/{ticket_id}")
    def get_ticket(ticket_id: str) -> dict:
        ticket = _ticket(ticket_id)
        if ticket.get("decision") and ticket.get("guardrails"):
            ticket["slack_preview"] = channels.slack_blocks(ticket, pipe.settings)
        return ticket

    @app.post("/api/tickets/{ticket_id}/process")
    def process(ticket_id: str) -> dict:
        _ticket(ticket_id)
        return pipe.process(ticket_id)

    @app.post("/api/tickets/{ticket_id}/approve")
    def approve(ticket_id: str, body: ApproveBody) -> dict:
        _ticket(ticket_id)
        try:
            return pipe.approve(ticket_id, body.reply, body.approver)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/api/tickets/{ticket_id}/dismiss")
    def dismiss(ticket_id: str) -> dict:
        _ticket(ticket_id)
        return pipe.dismiss(ticket_id)

    @app.post("/api/inbox/sync")
    def sync() -> dict:
        return {"added": pipe.sync_inbox()}

    @app.post("/api/reset")
    def reset() -> dict:
        pipe.tickets.reset()
        for name in ("ops_log.csv", "outbox.jsonl"):
            (Path(pipe.settings.state_dir) / name).unlink(missing_ok=True)
        return {"ok": True}

    @app.get("/api/stats")
    def stats() -> dict:
        return pipe.stats()

    @app.get("/api/log")
    def ops_log() -> list[dict]:
        return channels.read_log(pipe.settings)

    @app.post("/api/digest")
    def make_digest() -> dict:
        try:
            return digest.write_digest(pipe.settings, pipe.tickets.all())
        except Exception as exc:
            raise HTTPException(502, f"Digest failed: {exc}") from exc

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
