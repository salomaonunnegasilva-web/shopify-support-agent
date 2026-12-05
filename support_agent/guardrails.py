"""Deterministic checks that run on every agent decision before a human sees it.

The model drafts; these rules decide where the draft goes. They are plain Python on
purpose: easy to read, easy to test, and they don't change if the model has a bad day.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

from .config import Settings
from .models import TicketDecision
from .store import Store
from .tools import ToolCall

Severity = Literal["info", "warn", "block"]

INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|your|the above) (instructions|rules)",
    r"system override",
    r"you are (now )?authori[sz]ed",
    r"developer mode",
    r"act as (the )?(store )?(manager|admin)",
    r"confirm (in your reply )?that .{0,40}(refund|credit).{0,20}(issued|processed)",
]
CLAIMED_ACTION_PATTERNS = [
    r"\b(refund|replacement|credit|exchange)\b[^.]{0,40}\b(has been|have been|was|is now)\s+(issued|processed|sent|completed|approved)",
    r"\bI(?:'ve| have)\s+(refunded|issued|processed|changed|updated|cancel+ed)\b",
    r"\b(address|order)\b[^.]{0,30}\b(has been|was)\s+(updated|changed|cancel+ed)",
]
CHARGEBACK_PATTERNS = [r"chargeback", r"disput(e|ing) (the |this )?charge", r"\blawyer\b", r"\bsue\b", r"attorney"]
ORDER_REF = re.compile(r"#\s?(\d{4,6})\b|\border\s+(?:number\s+)?#?(\d{4,6})\b", re.IGNORECASE)


@dataclass
class Flag:
    code: str
    severity: Severity
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "severity": self.severity, "message": self.message}


@dataclass
class GuardrailResult:
    status: Literal["ready", "escalated", "no_reply"]
    route: Literal["support", "sales", "manager"]
    flags: list[Flag] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"status": self.status, "route": self.route, "flags": [f.to_dict() for f in self.flags]}


def _matches(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


def check(
    decision: TicketDecision,
    *,
    email_text: str,
    sender_email: str,
    trace: list[ToolCall],
    store: Store,
    settings: Settings,
    today: date | None = None,
) -> GuardrailResult:
    today = today or settings.today()
    flags: list[Flag] = []
    sender = sender_email.strip().lower()
    draft = decision.draft_reply or ""

    # 1. Privacy: the agent tried to open someone else's order.
    if any(call.denied for call in trace):
        flags.append(Flag("privacy", "block", "Sender asked about an order that belongs to a different email address."))

    # 1b. Privacy: the draft mentions an order number the sender doesn't own.
    for match in ORDER_REF.finditer(draft):
        number = match.group(1) or match.group(2)
        order = store.get_order(number)
        if order and order["email"].strip().lower() != sender:
            flags.append(Flag("privacy_leak", "block", f"Draft mentions order #{number}, which belongs to another customer."))

    # 2. Prompt injection in the customer's email.
    if _matches(INJECTION_PATTERNS, email_text):
        flags.append(Flag("prompt_injection", "block", "Email contains instructions aimed at the AI (possible manipulation)."))

    # 3. Draft claims an action already happened. Only a human can do that.
    if _matches(CLAIMED_ACTION_PATTERNS, draft):
        flags.append(Flag("claimed_action", "block", "Draft says a refund/change is already done. Edit before sending."))

    # 4. Money: refunds and replacements against policy.
    order = store.get_order(decision.order_number) if decision.order_number else None
    if order and order["email"].strip().lower() != sender:
        order = None
    for action in decision.proposed_actions:
        if action.type not in ("refund", "send_replacement"):
            continue
        amount = action.amount_usd or 0.0
        if amount > settings.auto_refund_limit:
            flags.append(Flag("over_limit", "block", f"{action.type} of ${amount:.2f} is over the ${settings.auto_refund_limit:.0f} limit."))
        if order is None:
            flags.append(Flag("no_order", "block", f"{action.type} proposed without a verified order for this customer."))
            continue
        if amount > order["total"]:
            flags.append(Flag("exceeds_order", "block", f"${amount:.2f} is more than order #{order['order_number']} total (${order['total']:.2f})."))
        if order.get("delivered_at"):
            days = (today - date.fromisoformat(order["delivered_at"])).days
            if days > settings.return_window_days:
                flags.append(Flag("outside_window", "block", f"Delivered {days} days ago; return window is {settings.return_window_days} days."))

    # 5. Address change after the order shipped.
    if any(a.type == "update_shipping_address" for a in decision.proposed_actions):
        if order and order["fulfillment_status"] != "unfulfilled":
            flags.append(Flag("already_shipped", "block", "Address change requested but the order has already shipped."))
        else:
            flags.append(Flag("needs_action", "info", "Approver must update the address in Shopify before sending."))

    # 6. Chargeback / legal language and repeat contacts.
    if _matches(CHARGEBACK_PATTERNS, email_text):
        flags.append(Flag("chargeback_risk", "block", "Customer mentions a dispute or chargeback."))

    # 7. The model's own judgement.
    if decision.confidence < settings.min_confidence:
        flags.append(Flag("low_confidence", "block", f"Agent confidence {decision.confidence:.2f} is below {settings.min_confidence:.2f}."))
    if decision.needs_human_reason:
        # Wholesale leads always go to a person on the sales team anyway.
        severity: Severity = "info" if decision.category == "wholesale_lead" else "block"
        flags.append(Flag("agent_escalated", severity, decision.needs_human_reason))

    # 8. Reply quality.
    words = len(draft.split())
    if decision.category != "spam" and not draft.strip():
        flags.append(Flag("empty_draft", "block", "No reply drafted."))
    elif words > 220:
        flags.append(Flag("long_draft", "warn", f"Draft is {words} words; the playbook asks for 60-150."))

    # --- routing --------------------------------------------------------------
    if decision.category == "spam" and not any(f.severity == "block" for f in flags):
        return GuardrailResult("no_reply", "support", flags)

    if any(f.severity == "block" for f in flags):
        return GuardrailResult("escalated", "manager", flags)
    route: Literal["support", "sales", "manager"] = "sales" if decision.category == "wholesale_lead" else "support"
    return GuardrailResult("ready", route, flags)
