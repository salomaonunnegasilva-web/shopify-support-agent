"""ClaudeAgent's tool loop, driven by a fake Anthropic client (no network, no API key)."""

import json
from types import SimpleNamespace as NS

import pytest

from support_agent.agent import AgentError, ClaudeAgent, load_system_prompt
from support_agent.models import DECISION_SCHEMA
from support_agent.tools import ScopedTools

TICKET = {
    "id": "T-1", "from_name": "Maya Thompson", "from_email": "maya.thompson@example.com",
    "received_at": "2026-12-04", "subject": "Where is my order?", "body": "Order 1041 hasn't arrived.",
}
DECISION = {
    "category": "order_status", "priority": "normal", "sentiment": "neutral", "order_number": "1041",
    "summary": "WISMO for #1041", "draft_reply": "Hi Maya, it's with UPS and due Saturday.",
    "proposed_actions": [], "confidence": 0.93, "needs_human_reason": None,
}


def usage(i=100, o=50):
    return NS(input_tokens=i, output_tokens=o, cache_read_input_tokens=0, cache_creation_input_tokens=0)


def tool_use_response():
    return NS(stop_reason="tool_use", model="claude-opus-5-5", usage=usage(), content=[
        NS(type="thinking", thinking=""),
        NS(type="tool_use", id="tu_1", name="get_order", input={"order_number": "1041"}),
    ])


def final_response(payload=DECISION, stop="end_turn"):
    return NS(stop_reason=stop, model="claude-opus-5-5", usage=usage(200, 120),
              content=[NS(type="text", text=json.dumps(payload))])


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kwargs):
        # Copy the message list: the agent keeps appending to the same list object.
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.responses.pop(0)


def test_loop_runs_tool_then_returns_decision(settings, store):
    client = FakeClient([tool_use_response(), final_response()])
    tools = ScopedTools(store, TICKET["from_email"])
    result = ClaudeAgent(settings, client=client).decide(TICKET, tools)

    assert result.decision.order_number == "1041"
    assert result.engine == "claude"
    assert result.usage["api_calls"] == 2
    assert result.usage["input_tokens"] == 300
    assert result.usage["estimated_cost_usd"] > 0
    assert [c.name for c in tools.trace] == ["get_order"]

    second = client.calls[1]["messages"]
    tool_result = second[-1]["content"][0]
    assert tool_result["type"] == "tool_result" and tool_result["tool_use_id"] == "tu_1"
    assert json.loads(tool_result["content"])["order_number"] == "1041"


def test_request_shape(settings, store):
    client = FakeClient([final_response()])
    ClaudeAgent(settings, client=client).decide(TICKET, ScopedTools(store, TICKET["from_email"]))
    call = client.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["output_config"]["format"]["schema"] == DECISION_SCHEMA
    assert call["output_config"]["effort"] == "medium"
    assert call["fallbacks"] == "default"
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "thinking" not in call and "tool_choice" not in call
    assert "<customer_email>" in call["messages"][0]["content"]


def test_denied_lookup_is_returned_as_error(settings, store):
    resp = NS(stop_reason="tool_use", usage=usage(), content=[
        NS(type="tool_use", id="tu_9", name="get_order", input={"order_number": "1052"})])
    client = FakeClient([resp, final_response({**DECISION, "order_number": None, "category": "privacy_request"})])
    tools = ScopedTools(store, "mark.ellis@example.com")
    ClaudeAgent(settings, client=client).decide({**TICKET, "from_email": "mark.ellis@example.com"}, tools)
    tool_result = client.calls[1]["messages"][-1]["content"][0]
    assert tool_result["is_error"] is True
    assert tools.trace[0].denied


def test_refusal_raises(settings, store):
    client = FakeClient([NS(stop_reason="refusal", usage=usage(), content=[])])
    with pytest.raises(AgentError):
        ClaudeAgent(settings, client=client).decide(TICKET, ScopedTools(store, TICKET["from_email"]))


def test_invalid_json_raises(settings, store):
    bad = NS(stop_reason="end_turn", usage=usage(), content=[NS(type="text", text="not json")])
    with pytest.raises(AgentError):
        ClaudeAgent(settings, client=FakeClient([bad])).decide(TICKET, ScopedTools(store, TICKET["from_email"]))


def test_runaway_loop_stops(settings, store):
    client = FakeClient([tool_use_response() for _ in range(10)])
    with pytest.raises(AgentError, match="turns"):
        ClaudeAgent(settings, client=client).decide(TICKET, ScopedTools(store, TICKET["from_email"]))


def test_system_prompt_comes_from_skill_without_frontmatter():
    prompt = load_system_prompt()
    assert prompt.startswith("# Juniper & Pine support playbook")
    assert "name: support-reply" not in prompt
    assert "Hard rules" in prompt
