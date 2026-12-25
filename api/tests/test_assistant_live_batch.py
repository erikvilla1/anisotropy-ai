"""The real-model check's sending of requests (`scripts/assistant_live_common.py`, ADR-0121): a request of a batch the API did not answer
is not kept, and the log says why, as the API said it; and a request's name in the store, which a mark for the prompt cache does not
change (ADR-0220). Nothing here calls a model; a client stands in for the SDK's batches."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace as NS

import anthropic
import httpx2
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from assistant_live_common import OverBudget, Spend, Store, for_sending, key_of, resolve  # noqa: E402


def test_a_batch_the_api_refused_says_why_once_per_reason_and_keeps_nothing(tmp_path):
    """On 2026-12-04 every request of a batch came back errored and the log said only that, twenty times; the API's reason (a schema
    over the structured-outputs limits) had to be found by hand. The log now gives the reason, once for each reason."""
    refused = NS(type="errored", error=NS(type="error", error=NS(type="invalid_request_error", message="Schema is too complex for compilation.")))
    results = [NS(custom_id=key, result=refused) for key in ("a", "b")] + [NS(custom_id="c", result=NS(type="expired"))]
    batches = NS(create=lambda requests: NS(id="msgbatch_test"), retrieve=lambda ident: NS(processing_status="ended"),
                 results=lambda ident: iter(results), cancel=lambda ident: None)
    client = NS(messages=NS(batches=batches))
    store, said = Store(tmp_path), []
    wanted = {key: {"model": "claude-haiku-5-5", "max_tokens": 10, "messages": [{"role": "user", "content": key}]} for key in "abc"}
    resolve(client, wanted, store, Spend(1.0), batch=True, log=said.append, poll=0)
    assert said[1:] == ["2 requests of the batch came back errored (invalid_request_error: Schema is too complex for compilation.); asked again next run.",
                        "A request of the batch came back expired; asked again next run."]
    assert all(store.get(key) is None for key in "abc")


SCHEMA = {"type": "object", "additionalProperties": False, "required": ["a"], "properties": {"a": {"type": "string"}}}


def asked(system, words="Make the hole 5 mm bigger."):
    """A reader's request as the site states it: the model, the instructions, the schema and the engineer's words."""
    return {"model": "claude-opus-5-5", "max_tokens": 2000, "system": system, "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            "betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default", "messages": [{"role": "user", "content": words}]}


def marked(text):
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


def test_a_request_keeps_its_name_in_the_store_with_or_without_a_mark_for_the_prompt_cache():
    """ADR-0220: the site marks its instructions for the provider's prompt cache. The mark changes what a request costs and nothing the
    model is shown, so the answer kept for a request before the site marked it is still that request's answer: no bank is asked again."""
    plain = asked("Read the view.")
    # the name this request had before the mark existed: sha256 of its JSON with sorted keys, as `key_of` has always named it
    assert key_of(plain) == "eeac1de015c100451c4db9e814adbe8cf374a23485042b8a344fb7083d085cbf"
    assert key_of(asked(marked("Read the view."))) == key_of(plain)
    assert key_of(asked([{"type": "text", "text": "Read the view.", "cache_control": {"type": "ephemeral", "ttl": "1h"}}])) == key_of(plain)
    assert key_of(asked([{"type": "text", "text": "Read the view."}])) == key_of(plain)
    # a mark anywhere else names the same request too: on the engineer's words, or on a tool an MCP client is given
    worded = asked("Read the view.")
    worded["messages"] = [{"role": "user", "content": [{"type": "text", "text": "Make the hole 5 mm bigger.", "cache_control": {"type": "ephemeral"}}]}]
    unmarked = asked("Read the view.")
    unmarked["messages"] = [{"role": "user", "content": [{"type": "text", "text": "Make the hole 5 mm bigger."}]}]
    assert key_of(worded) == key_of(unmarked)
    tool = {"name": "preview_change", "description": "Shows a change.", "input_schema": {"type": "object"}}
    assert key_of({**plain, "tools": [{**tool, "cache_control": {"type": "ephemeral"}}]}) == key_of({**plain, "tools": [tool]})
    # every change to what the model is shown still gives a new name
    others = [asked("Read the view!"), asked(marked("Read the view!")), asked("Read the view.", "Make the hole 6 mm bigger."),
              {**plain, "model": "claude-sonnet-5-5"}, {**plain, "max_tokens": 1000},
              {**plain, "output_config": {"effort": "low"}}, {**plain, "tools": [tool]},
              asked([{"type": "text", "text": "Read "}, {"type": "text", "text": "the view."}])]
    names = [key_of(other) for other in others]
    assert key_of(plain) not in names and len(set(names)) == len(names) - 1 and names[0] == names[1]
    before = asked(marked("Read the view."))
    key_of(before)
    assert before == asked(marked("Read the view."))  # naming a request leaves it as it was


def test_the_check_sends_a_marked_request_and_an_unmarked_one_alike():
    """What the check sends for a reader's request is the same whether the site marked its instructions (ADR-0220) or the request
    states them as text, as the judge's and the MCP client's do: marked once, and without the fallback a batch cannot carry."""
    sent = for_sending(asked("Read the view."))
    assert sent == for_sending(asked(marked("Read the view.")))
    assert sent["system"] == marked("Read the view.") and "betas" not in sent and "fallbacks" not in sent
    assert {key: value for key, value in sent.items() if key != "system"} == {key: value for key, value in asked("x").items() if key not in ("system", "betas", "fallbacks")}


def test_a_request_sent_alone_keeps_how_long_it_took_and_a_batchs_answer_keeps_none(tmp_path):
    """The practice report's time (ADR-0212 amendment 2): an answer sent alone is kept with the seconds the API took, and the timed
    answers are read back as (output tokens, seconds) to estimate a batch's, which have no time of their own."""
    usage = NS(model_dump=lambda mode=None: {"input_tokens": 100, "output_tokens": 250})
    block = NS(model_dump=lambda mode=None, exclude_none=None: {"type": "text", "text": "{}"})
    client = NS(messages=NS(create=lambda **params: NS(model=params["model"], stop_reason="end_turn", content=[block], usage=usage)))
    store = Store(tmp_path)
    request = {"model": "claude-haiku-5-5", "max_tokens": 10, "messages": [{"role": "user", "content": "a"}]}
    resolve(client, {"a": request}, store, Spend(1.0), batch=False, log=lambda _: None)
    assert store.get("a") is not None and store.time_of("a") is not None and store.time_of("a") >= 0
    store.put("b", {"usage": {"output_tokens": 40}})  # as a batch keeps an answer: no time beside it
    assert store.time_of("b") is None
    assert store.timed_calls() == [(250, store.time_of("a"))]


def test_a_call_in_fast_mode_is_budgeted_and_counted_at_fast_mode_prices():
    """The live site asks for fast mode on its planning calls at twice the price (ADR-0225 amendment 1), and the practice run asks as
    the site does: a request that asks for it is budgeted at the fast price, and an answer whose usage says fast is counted at it."""
    asked = {"model": "claude-opus-5-5", "max_tokens": 1000, "messages": [{"role": "user", "content": "x" * 300}]}
    assert Spend.estimate({**asked, "speed": "fast"}, batch=False) == pytest.approx(2 * Spend.estimate(asked, batch=False), rel=0.01)
    standard, fast = Spend(1.0), Spend(1.0)
    standard.add("claude-opus-5-5", {"input_tokens": 1000, "output_tokens": 500}, batch=False)
    fast.add("claude-opus-5-5", {"input_tokens": 1000, "output_tokens": 500, "speed": "fast"}, batch=False)
    assert fast.dollars == pytest.approx(2 * standard.dollars)


def _answered(tokens=1000):
    """An answer of the API, with its usage."""
    usage = NS(model_dump=lambda mode: {"input_tokens": tokens, "output_tokens": tokens})
    return NS(model="claude-opus-5-5", stop_reason="end_turn", content=[], usage=usage)


def _refusal(message):
    return anthropic.BadRequestError(message, response=httpx2.Response(400, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")), body=None)


LIMIT = "You have reached your specified workspace API usage limits. You will regain access on 2027-01-01 at 00:00 UTC."


def _refusing(message, sent):
    """A client whose batches are all refused, and which counts what is asked one by one."""
    def refuse(requests):
        raise _refusal(message)

    def create(**params):
        sent.append(params)
        return _answered()
    return NS(messages=NS(batches=NS(create=refuse), create=create))


def test_a_refused_batch_is_sent_at_full_price_only_when_the_full_price_fits_the_budget(tmp_path):
    """Half the price was held for a batch; refused, its requests were sent at the whole price with nothing more held, and one run passed
    its budget (ADR-0121 amendment 21)."""
    wanted = {key: asked("Read the view.", key) for key in "abcd"}
    half = sum(Spend.estimate(params, True) for params in wanted.values())
    sent, said = [], []
    tight = Spend(half * 1.5)
    with pytest.raises(OverBudget, match="4 new requests would cost about"):
        resolve(_refusing("The batch is not valid.", sent), wanted, Store(tmp_path / "tight"), tight, batch=True, log=said.append, poll=0)
    assert sent == [] and tight.dollars == 0 and tight.reserved == 0  # nothing asked, and nothing left held for the next requests
    assert said == ["The batch was refused (The batch is not valid.); sending the requests at full price instead, if the budget holds it."]
    wide, store = Spend(half * 2 + 1.0), Store(tmp_path / "wide")
    resolve(_refusing("The batch is not valid.", sent), wanted, store, wide, batch=True, log=said.append, poll=0)
    assert len(sent) == 4 and all(store.get(key) for key in wanted) and wide.dollars > 0 and wide.reserved == pytest.approx(0)


def test_once_the_key_s_spending_limit_is_reached_the_run_stops_and_asks_nothing_more(tmp_path):
    wanted = {key: asked("Read the view.", key) for key in "abcd"}
    sent = []
    with pytest.raises(OverBudget, match="the key's spending limit is reached"):
        resolve(_refusing(LIMIT, sent), wanted, Store(tmp_path / "batch"), Spend(5.0), batch=True, log=lambda _: None, poll=0)
    assert sent == []  # not asked again one by one, which each would be refused

    def create(**params):
        sent.append(params)
        raise _refusal(LIMIT)
    many = {str(n): asked("Read the view.", str(n)) for n in range(60)}
    spend = Spend(50.0)
    with pytest.raises(OverBudget, match="the key's spending limit is reached"):
        resolve(NS(messages=NS(create=create)), many, Store(tmp_path / "each"), spend, batch=False, log=lambda _: None)
    assert len(sent) < 60 and spend.dollars == 0 and spend.reserved == pytest.approx(0)


def test_a_batch_cancelled_for_taking_too_long_keeps_and_counts_what_it_had_answered(tmp_path):
    """What a cancelled batch had answered is billed: it was neither counted nor kept, so the next run paid for it again."""
    state = {"status": "in_progress", "cancelled": 0}

    def cancel(ident):
        state.update(status="ended", cancelled=state["cancelled"] + 1)
    results = [NS(custom_id="a", result=NS(type="succeeded", message=_answered())), NS(custom_id="b", result=NS(type="canceled"))]
    batches = NS(create=lambda requests: NS(id="msgbatch_slow"), retrieve=lambda ident: NS(processing_status=state["status"]),
                 results=lambda ident: iter(results), cancel=cancel)
    store, spend, said = Store(tmp_path), Spend(5.0), []
    wanted = {key: asked("Read the view.", key) for key in "ab"}
    with pytest.raises(RuntimeError, match="1 of 2 answers kept and counted"):
        resolve(NS(messages=NS(batches=batches)), wanted, store, spend, batch=True, log=said.append, poll=0, wait=0)
    assert state["cancelled"] == 1 and store.get("a") and store.get("b") is None
    assert spend.dollars == pytest.approx((1000 * 4 + 1000 * 20) / 1e6 / 2) and len(spend.calls) == 1 and spend.reserved == pytest.approx(0)
