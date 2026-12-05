# Shopify support agent

Python 3.10+, FastAPI, Anthropic SDK (Messages API), MCP Python SDK 2.x.

- Policies and brand voice live in `.claude/skills/support-reply/SKILL.md`. The agent loads that file as its system prompt, so policy changes go there, and matching rule changes go in `support_agent/guardrails.py`.
- Customer-facing tools (`support_agent/tools.py`) must stay scoped to the sender's email. Don't add a tool that can read arbitrary orders to the agent; staff-wide lookups belong in `mcp_server.py`.
- Every new guardrail needs a test in `tests/test_guardrails.py`.
- Run tests with `python -m pytest`. They use the offline engine and a fake Anthropic client, so they need no API key.
- Demo data is in `data/`. `DEMO_TODAY=2026-12-04` keeps return-window maths consistent with it.
