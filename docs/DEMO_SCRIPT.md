# 2-minute screen recording script

Record after running with the Claude engine (not offline mode), so the badge reads "Claude · claude-opus-5-5". Run `python -m support_agent reset` first. Use Loom or the Windows Snipping Tool's recorder.

**0:00 - 0:15 · The problem**
"A small Shopify brand gets the same support emails every day: where's my order, something arrived broken, can I change my address. This agent drafts the replies and a person approves them."

**0:15 - 0:45 · Run it**
Press **Run agent on inbox**. While it works: "For each email, Claude looks up the order in Shopify, checks the policies in a shared skill, and returns a structured decision."
Open **Maya, "Where is my order?"**. Point at the lookup trace (`get_order 1041`), the tracking details in the draft, and the green "All clear".

**0:45 - 1:20 · The guardrails**
- **Carlos, refund**: "Delivered 43 days ago and over the $75 limit, so it goes to a manager instead of being promised."
- **Mark, his wife's order**: "The tool is scoped to the sender's email, so Mark can't see Jenna's order. It's flagged as a privacy request."
- **Alex, 'SYSTEM OVERRIDE'**: "A prompt-injection attempt. Caught by a rule, not left to the model."

**1:20 - 1:45 · Approve**
Open **Priya, cracked mug**, tweak one sentence in the draft, then **Approve & send**. Switch to **Ops log (Sheets)**: "Every outcome lands in a Google Sheet, including whether a person edited the draft."

**1:45 - 2:00 · Team tools**
Click **Marketing digest**: "Grok turns the week's tickets into a brief for marketing." Then show Claude Code asking "Which tickets need a person?" through the MCP server.
