"""The turns behind a direct answer (ADR-0248), with a stand-in client: no model is asked and nothing is spent."""


import json
from decimal import Decimal
from types import SimpleNamespace as Made

import pytest

from anisotropy_api import direct_loop
from anisotropy_api.assistant import ClaudeAssistant
from anisotropy_api.direct_loop import MAX_CALLS, MAX_TURNS, answer_directly, system, tools
from test_direct import BOND, BONDED, PEAK, PEAK_ASK, stated


def call(name: str, /, **given):
    return Made(type="tool_use", id=f"t{id(given)}", name=name, input=given)


def solve(text: str = BONDED):
    return call("solve", kind="bonded_joint", stated=[{**one, "unit": one["unit"] or ""} for one in stated(text)])


def reply(*parts):
    return call("reply", parts=[{"quote": "", "rows": [], "needs": "", "cannot": False, **part} for part in parts])


class Client:
    """Answers with the turns it is given, and keeps each request as it was sent."""

    def __init__(self, *turns, stop: str | None = None, usage: dict | None = None):
        self.turns, self.sent, self.stop = list(turns), [], stop
        self.usage = usage or {"input_tokens": 400, "output_tokens": 300, "cache_read_input_tokens": 8000, "cache_creation_input_tokens": 500}
        self.beta = Made(messages=self)

    def create(self, **request):
        self.sent.append({**request, "messages": list(request["messages"])})
        blocks = self.turns.pop(0) if len(self.turns) > 1 else self.turns[0]
        stop = self.stop or ("tool_use" if any(b.type == "tool_use" for b in blocks) else "end_turn")
        return Made(content=blocks, stop_reason=stop, model="claude-opus-5-6", usage=Made(**self.usage))


def asked(client, message: str = BOND.format(ask=""), **more):
    return answer_directly(ClaudeAssistant("claude-opus-5-5", client=client), message, **more)


def test_a_question_is_answered_in_two_turns_and_its_text_is_codes():
    client = Client([Made(type="text", text="The peak is 99 MPa."), solve()], [reply(PEAK_ASK)])
    found = asked(client)
    assert found.reason is None and f"{PEAK:.4g} MPa" in found.answer.text and "99" not in found.answer.text
    assert [one["name"] for one in found.tools] == ["solve", "reply"] and len(found.calls) == 2
    assert all(one.feature == "direct_answer" and one.effort == "medium" for one in found.calls) and found.cost_usd == sum(c.cost_usd for c in found.calls) > 0


def test_a_request_is_this_routes_own_and_the_next_only_adds_to_it():
    client = Client([solve()], [reply(PEAK_ASK)])
    asked(client)
    first, second = client.sent
    assert first["model"] == "claude-opus-5-6" and first["output_config"] == {"effort": "medium"} and "speed" not in first and "tool_choice" not in first
    assert second["messages"][:1] == first["messages"] and second["system"] == first["system"] and second["tools"] == first["tools"]
    assert second["messages"][1] == {"role": "assistant", "content": client_content(second)}
    given = second["messages"][2]["content"][0]
    assert given["tool_use_id"] == second["messages"][1]["content"][0].id and "s1.peak_shear | " in given["content"] and "is_error" not in given


def client_content(request):
    return request["messages"][1]["content"]


def test_a_refused_reply_is_told_why_and_put_right():
    message = BOND.format(ask="Give the margin of safety with a factor of 1.5.")
    ask = "Give the margin of safety with a factor of 1.5"
    step = call("step", name="margin", given=[{"input": "reserve_factor", "value": "s1.limit_reserve_factor"}, {"input": "factor", "value": "1.5"}, {"input": "stress", "value": ""}])
    client = Client([solve()], [reply(PEAK_ASK, {"quote": ask, "rows": ["s1.limit_margin"]})], [step], [reply(PEAK_ASK, {"quote": ask, "rows": ["s2.margin"]})])
    found = asked(client, message)
    refused = client.sent[2]["messages"][-1]["content"][0]
    assert refused["is_error"] and "1.5" in refused["content"]
    assert f"{40 / PEAK / 1.5 - 1:.4g}" in found.answer.text


def test_a_missing_value_is_asked_for_and_never_filled():
    message = BOND.format(ask="").replace(" and strength 40 MPa", "").replace("whose shear modulus is 900 MPa", "")
    left = "; ".join(one for one in BONDED.split("; ") if "shear_modulus" not in one and "shear_strength" not in one)
    found = asked(Client([solve(left)], [reply({"quote": PEAK_ASK["quote"], "needs": "s1"})]), message)
    assert found.answer.asks and "Still needed" in found.answer.text and "MPa" not in found.answer.text


@pytest.mark.parametrize("stop", ["max_tokens", "refusal", "schema_enforcement_failed", "pause_turn", "something_new"])
def test_a_turn_that_ended_early_runs_none_of_its_calls(stop):
    found = asked(Client([solve()], stop=stop))
    assert found.answer is None and stop in found.reason and found.tools == () and len(found.calls) == 1


def test_a_question_stops_at_its_turns_and_at_its_tool_calls():
    talk = Client([Made(type="text", text="Let me think.")])
    found = asked(talk, max_usd=Decimal(5))
    assert found.answer is None and "turns" in found.reason and len(talk.sent) == MAX_TURNS and "Call reply" in talk.sent[1]["messages"][-1]["content"]
    many = asked(Client([solve()] * (MAX_CALLS + 4)), max_usd=Decimal(5))
    assert many.answer is None and "tool calls" in many.reason and len(many.tools) == MAX_CALLS


def test_a_question_never_costs_more_than_its_limit():
    """Every turn writes all the room it has and reads what was sent: the sum stays under the limit, whatever the model does."""
    for limit in ("0.05", "0.09", "0.11", "0.30"):
        client, kept, wrote = Client([solve()]), 0, 0

        def create(client=client, **request):
            nonlocal kept, wrote
            last = request["messages"][-1]["content"]
            fresh = wrote + (len(json.dumps(last)) // 3 if kept else (len(system()) + len(json.dumps(tools())) + len(last)) // 3)
            client.usage = {"input_tokens": 0, "output_tokens": request["max_tokens"], "cache_read_input_tokens": kept, "cache_creation_input_tokens": fresh}
            kept, wrote = kept + fresh, request["max_tokens"]
            return Client.create(client, **request)

        client.beta = Made(messages=Made(create=create))
        found = asked(client, max_usd=Decimal(limit))
        assert found.answer is None and found.cost_usd <= Decimal(limit), (limit, found.cost_usd)
        assert (limit == "0.05") == (not found.calls)  # too little for one turn: none is asked


def test_a_turn_with_no_known_cost_is_the_last():
    client = Client([solve()])
    client.create = lambda **request: Made(content=[solve()], stop_reason="tool_use", model="claude-opus-5-6", usage=None)
    found = asked(client)
    assert found.answer is None and "cost" in found.reason and found.tools == ()


def test_the_time_limit_stops_the_next_turn(monkeypatch):
    now = iter([0.0, 1.0, 1.0, 2.0, 200.0])
    monkeypatch.setattr(direct_loop.time, "monotonic", lambda: next(now))
    found = asked(Client([solve()]))
    assert found.answer is None and "time" in found.reason and len(found.calls) == 1


def test_the_tools_and_words_are_the_same_each_time_and_fit_strict_schemas():
    assert tools() == tools() and system() == system() and "symbol." not in system() and "solid." not in system() and ".library" not in system()

    def strict(schema):
        if schema.get("type") == "object":
            assert schema["additionalProperties"] is False and schema["required"] == list(schema["properties"])
            for one in schema["properties"].values():
                strict(one)
        elif schema.get("type") == "array":
            strict(schema["items"])

    for tool in tools():
        assert tool["strict"]
        strict(tool["input_schema"])


