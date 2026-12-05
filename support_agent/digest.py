"""Voice-of-customer digest for the marketing team, written by Grok (xAI) or Claude.

Takes the handled tickets and produces a short brief: what customers are asking about,
product issues, wholesale demand and copy ideas. Grok is used when XAI_API_KEY and
XAI_MODEL are set; otherwise it falls back to Claude.
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any

from .config import Settings

PROMPT = """You write a weekly voice-of-customer brief for the marketing team of Juniper & Pine,
a small Shopify home-goods brand (candles, stoneware, linen bedding).

Below is this period's support ticket data as JSON (category, summary, sentiment, products).
Write a brief in Markdown with these sections, under 250 words total:
1. Top themes (3 bullets, with counts)
2. Product signals (stock, quality or sizing issues marketing should know about)
3. Wholesale demand
4. Two ideas for email or social copy that answer the most common questions

Only use facts from the data. If something isn't in the data, leave it out.

TICKETS:
{tickets}"""


def ticket_digest_input(tickets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for t in tickets:
        d = t.get("decision")
        if not d or d["category"] == "spam":
            continue
        rows.append({
            "category": d["category"],
            "summary": d["summary"],
            "sentiment": d["sentiment"],
            "order_number": d["order_number"],
            "subject": t["subject"],
        })
    return rows


def _grok(settings: Settings, prompt: str) -> str:
    req = urllib.request.Request(
        "https://api.x.ai/v1/chat/completions",
        data=json.dumps({
            "model": settings.xai_model,
            "messages": [{"role": "user", "content": prompt}],
        }).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {settings.xai_api_key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.loads(resp.read())
    return payload["choices"][0]["message"]["content"]


def _claude(settings: Settings, prompt: str) -> str:
    import anthropic

    client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=settings.model,
        max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": prompt}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Digest request was declined.")
    return "".join(b.text for b in response.content if b.type == "text")


def write_digest(settings: Settings, tickets: list[dict[str, Any]]) -> dict[str, str]:
    rows = ticket_digest_input(tickets)
    if not rows:
        return {"engine": "none", "markdown": "No handled tickets yet. Run the agent on the inbox first."}
    prompt = PROMPT.format(tickets=json.dumps(rows, indent=1))
    if settings.xai_api_key and settings.xai_model:
        return {"engine": f"grok ({settings.xai_model})", "markdown": _grok(settings, prompt)}
    if settings.engine == "offline":
        counts: dict[str, int] = {}
        for r in rows:
            counts[r["category"]] = counts.get(r["category"], 0) + 1
        lines = "\n".join(f"- {k.replace('_', ' ')}: {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
        return {"engine": "offline-rules", "markdown": f"**Ticket counts by category**\n\n{lines}"}
    return {"engine": f"claude ({settings.model})", "markdown": _claude(settings, prompt)}
