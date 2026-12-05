"""Build docs/demo.html: a clickable replay of the last agent run.

Run the agent first (python -m support_agent process), then:
    python scripts/build_demo.py

The page has the run's real results built in, so viewers need no API key or server.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "scripts" / "demo_template.html"
OUT = ROOT / "docs" / "demo.html"

KEEP = ["id", "received_at", "from_name", "from_email", "subject", "body", "status", "decision",
        "guardrails", "trace", "engine", "duration_s"]


def main() -> None:
    tickets = json.loads((ROOT / "state" / "tickets.json").read_text(encoding="utf-8"))
    if any(t.get("engine") != "claude" for t in tickets):
        sys.exit("Every ticket must be processed by the Claude engine before building the demo.")
    rows = []
    for t in tickets:
        row = {k: t.get(k) for k in KEEP}
        u = t.get("usage") or {}
        row["usage"] = {
            "model": u.get("model"),
            "api_calls": u.get("api_calls"),
            "input_tokens": (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0)
            + (u.get("cache_creation_input_tokens") or 0),
            "cached_tokens": u.get("cache_read_input_tokens") or 0,
            "output_tokens": u.get("output_tokens"),
            "cost": u.get("estimated_cost_usd"),
        }
        rows.append(row)
    # "</" can't appear inside a <script> block
    data = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8").replace("__RUN_DATA__", data)
    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} ({len(html) // 1024} KB, {len(rows)} tickets)")


if __name__ == "__main__":
    main()
