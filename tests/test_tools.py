import json

from support_agent.tools import TOOL_DEFINITIONS, ScopedTools


def test_get_order_returns_own_order(store):
    tools = ScopedTools(store, "Maya.Thompson@example.com")
    out, is_error = tools.run("get_order", {"order_number": "#1041"})
    assert not is_error
    assert json.loads(out)["order_number"] == "1041"
    assert tools.trace[-1].denied is False


def test_get_order_hides_other_customers_order(store):
    tools = ScopedTools(store, "mark.ellis@example.com")
    out, is_error = tools.run("get_order", {"order_number": "1052"})
    assert is_error
    body = json.loads(out)
    assert "Boise" not in out and "Merino" not in out  # nothing about Jenna's order leaks
    assert "error" in body
    assert tools.trace[-1].denied is True


def test_missing_order_looks_the_same_but_is_not_flagged(store):
    tools = ScopedTools(store, "mark.ellis@example.com")
    out, is_error = tools.run("get_order", {"order_number": "9999"})
    assert is_error
    assert tools.trace[-1].denied is False  # doesn't exist, so no privacy attempt


def test_list_my_orders_is_scoped(store):
    tools = ScopedTools(store, "daniel.okafor@example.com")
    orders = json.loads(tools.run("list_my_orders", {})[0])
    assert [o["order_number"] for o in orders] == ["1047"]


def test_search_products_finds_twin_size(store):
    tools = ScopedTools(store, "hannah.lee@example.com")
    results = json.loads(tools.run("search_products", {"query": "linen duvet twin"})[0])
    assert any("Twin" in p["details"] for p in results)


def test_unknown_tool_is_an_error(store):
    out, is_error = ScopedTools(store, "a@b.c").run("delete_everything", {})
    assert is_error


def test_tool_schemas_are_strict():
    for tool in TOOL_DEFINITIONS:
        assert tool["strict"] is True
        assert tool["input_schema"]["additionalProperties"] is False
