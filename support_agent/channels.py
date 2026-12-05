"""Connections to the outside world: email in/out, Slack, and the ops log spreadsheet.

Each one has a demo mode (local files) and a live mode switched on by environment variables,
so the same pipeline runs on a laptop and against real accounts.
"""

from __future__ import annotations

import csv
import email
import hashlib
import imaplib
import json
import smtplib
import urllib.request
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path
from typing import Any

from .config import Settings

LOG_FIELDS = [
    "logged_at", "ticket_id", "from_email", "category", "priority", "sentiment", "order_number",
    "status", "route", "flags", "edited_by_human", "agent_seconds", "estimated_cost_usd", "summary",
]


def _post_json(url: str, payload: dict[str, Any]) -> None:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


# --- inbound email ------------------------------------------------------------

def fetch_imap(settings: Settings, limit: int = 20) -> list[dict[str, Any]]:
    """Read unseen messages from the IMAP inbox and convert them to tickets."""
    if not (settings.imap_host and settings.mail_user):
        return []
    tickets = []
    with imaplib.IMAP4_SSL(settings.imap_host) as imap:
        imap.login(settings.mail_user, settings.mail_password)
        imap.select("INBOX")
        _, data = imap.search(None, "UNSEEN")
        for num in data[0].split()[-limit:]:
            _, msg_data = imap.fetch(num, "(RFC822)")
            msg = email.message_from_bytes(msg_data[0][1])
            name, addr = parseaddr(msg.get("From", ""))
            body = ""
            parts = msg.walk() if msg.is_multipart() else [msg]
            for part in parts:
                if part.get_content_type() == "text/plain":
                    body = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                    break
            message_id = msg.get("Message-ID", f"{addr}-{msg.get('Date')}")
            tickets.append({
                "id": "M-" + hashlib.sha1(message_id.encode()).hexdigest()[:8],
                "received_at": msg.get("Date", ""),
                "from_name": name or addr.split("@")[0],
                "from_email": addr,
                "subject": msg.get("Subject", "(no subject)"),
                "body": body.strip()[:8000],
                "message_id": message_id,
            })
    return tickets


# --- outbound email -----------------------------------------------------------

def send_reply(settings: Settings, ticket: dict[str, Any], reply: str) -> str:
    """Send the approved reply. Demo mode writes to state/outbox.jsonl instead."""
    subject = ticket["subject"] if ticket["subject"].lower().startswith("re:") else f"Re: {ticket['subject']}"
    if settings.smtp_host and settings.mail_user:
        msg = EmailMessage()
        msg["From"] = settings.mail_user
        msg["To"] = ticket["from_email"]
        msg["Subject"] = subject
        if ticket.get("message_id"):
            msg["In-Reply-To"] = ticket["message_id"]
            msg["References"] = ticket["message_id"]
        msg.set_content(reply)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as smtp:
            smtp.starttls()
            smtp.login(settings.mail_user, settings.mail_password)
            smtp.send_message(msg)
        return "smtp"
    outbox = Path(settings.state_dir) / "outbox.jsonl"
    with outbox.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"to": ticket["from_email"], "subject": subject, "body": reply,
                            "sent_at": datetime.now(timezone.utc).isoformat()}) + "\n")
    return "demo-outbox"


# --- Slack --------------------------------------------------------------------

ROUTE_LABEL = {"support": "Support", "sales": "Sales", "manager": "Manager review"}


def slack_blocks(ticket: dict[str, Any], settings: Settings) -> list[dict[str, Any]]:
    """Block Kit message for the review channel. Also rendered as a preview in the console."""
    d = ticket["decision"]
    g = ticket["guardrails"]
    header = "Ready for approval" if g["status"] == "ready" else "Needs a person"
    flags = [f for f in g["flags"] if f["severity"] != "info"]
    flag_text = "\n".join(f"• {f['message']}" for f in flags) or "No guardrail flags"
    draft = d["draft_reply"] or "_No reply (spam)_"
    return [
        {"type": "header", "text": {"type": "plain_text", "text": f"{header}: {ticket['subject'][:120]}"}},
        {"type": "section", "fields": [
            {"type": "mrkdwn", "text": f"*From*\n{ticket['from_name']} <{ticket['from_email']}>"},
            {"type": "mrkdwn", "text": f"*Category*\n{d['category'].replace('_', ' ')} · {d['priority']}"},
            {"type": "mrkdwn", "text": f"*Order*\n{('#' + d['order_number']) if d['order_number'] else '-'}"},
            {"type": "mrkdwn", "text": f"*Route*\n{ROUTE_LABEL[g['route']]}"},
        ]},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*Guardrails*\n{flag_text}"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": "*Draft reply*\n>" + draft.replace("\n", "\n>")}},
        {"type": "actions", "elements": [
            {"type": "button", "style": "primary", "text": {"type": "plain_text", "text": "Review & approve"},
             "url": f"{settings.console_url}/#ticket={ticket['id']}"},
        ]},
    ]


def notify_slack(settings: Settings, ticket: dict[str, Any]) -> str:
    """Post the review card to Slack (incoming webhook). Demo mode keeps it in the console only."""
    if not settings.slack_webhook_url or ticket["guardrails"]["status"] == "no_reply":
        return "skipped"
    _post_json(settings.slack_webhook_url, {
        "text": f"New support draft: {ticket['subject']}",
        "blocks": slack_blocks(ticket, settings),
    })
    return "slack"


# --- ops log (Google Sheets / CSV) ---------------------------------------------

def log_row(ticket: dict[str, Any]) -> dict[str, Any]:
    d = ticket.get("decision") or {}
    g = ticket.get("guardrails") or {}
    usage = ticket.get("usage") or {}
    return {
        "logged_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        "ticket_id": ticket["id"],
        "from_email": ticket["from_email"],
        "category": d.get("category", ""),
        "priority": d.get("priority", ""),
        "sentiment": d.get("sentiment", ""),
        "order_number": d.get("order_number") or "",
        "status": ticket["status"],
        "route": g.get("route", ""),
        "flags": ",".join(f["code"] for f in g.get("flags", [])),
        "edited_by_human": bool(ticket.get("final_reply") and ticket["final_reply"].strip() != (d.get("draft_reply") or "").strip()),
        "agent_seconds": ticket.get("duration_s") or "",
        "estimated_cost_usd": usage.get("estimated_cost_usd") or "",
        "summary": d.get("summary", ""),
    }


def append_log(settings: Settings, ticket: dict[str, Any]) -> str:
    """Append to the ops log: a Google Sheet via Apps Script webhook, else state/ops_log.csv."""
    row = log_row(ticket)
    path = Path(settings.state_dir) / "ops_log.csv"
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(row)
    if settings.sheets_webhook_url:
        _post_json(settings.sheets_webhook_url, row)
        return "google-sheets"
    return "csv"


def read_log(settings: Settings) -> list[dict[str, Any]]:
    path = Path(settings.state_dir) / "ops_log.csv"
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
