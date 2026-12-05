# Upwork portfolio entry

**Title** (70 characters max)
AI Shopify Support Agent with Slack Approval (Claude + MCP)

**Your role**
Designer and developer (solo build)

**Project goal**
Cut first-response time for a Shopify store's support inbox without letting AI send anything unreviewed or leak customer data.

**Description**
A Claude-powered support teammate for Shopify stores. For each customer email it looks up the order through the Shopify Admin API, drafts a reply in the brand's voice from a shared Claude skill, and posts it to Slack for one-click human approval. Approved replies go out by email and every outcome is logged to Google Sheets.

What makes it safe to run: the agent's tools are scoped to the sender's own orders, so it can't leak someone else's order. Deterministic guardrails also check every draft for refund limits, the 30-day return window, prompt-injection attempts, chargeback threats and "refund has been issued" claims before a person sees it. The demo inbox covers 11 real-world cases, including a spouse asking about another account's order and a "SYSTEM OVERRIDE" injection email. 37 automated tests cover these cases.

Built with Claude Opus 5.5 (tool use, structured output, prompt caching), Claude Code, an MCP server for the team, Python/FastAPI, Slack Block Kit, Google Sheets (Apps Script) and a Grok-written voice-of-customer digest for marketing. Demo runs on synthetic store data.

**Skills** (pick 5)
AI Agent Development · Claude API · Model Context Protocol (MCP) · Shopify · API Integration

**Attachments**
1. Cover: screenshot of the review console with a ticket open (take it after a Claude run)
2. `docs/architecture.png` (architecture diagram, 2560 x 1280)
3. Screenshot of the guardrail flags on the privacy and prompt-injection tickets

**Project URL**: https://claude.ai/artifact/6rb3PaCnBBCYnQGmKnXqA7 (clickable demo; set it to public first)
**Code**: https://github.com/salomaonunnegasilva-web/shopify-support-agent
**Video URL**: optional; the clickable demo replaces it

**Line for the proposal**
Clickable demo of a support agent I built with Claude: https://claude.ai/artifact/6rb3PaCnBBCYnQGmKnXqA7. It replays a real run on 11 Shopify support emails, including a privacy request and a prompt-injection attempt. Code: https://github.com/salomaonunnegasilva-web/shopify-support-agent
