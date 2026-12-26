"""The real-model check's sending of requests (`scripts/assistant_live_common.py`, ADR-0121): a request of a batch the API did not answer
is not kept, and the log says why, as the API said it; and a request's name in the store, which a mark for the prompt cache does not
change (ADR-0220). Nothing here calls a model; a client stands in for the SDK's batches."""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as NS

import anthropic
import httpx2
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import assistant_live_common  # noqa: E402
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


# The MCP client's request as run 51890695908 sent it: 24,368 characters of instructions and 112,099 of tools, which its answers' usage
# counted as 51,290 tokens written to the prompt cache.
WRITTEN = 51_290


def of_the_client(ask):
    return {"model": "claude-sonnet-5-5", "max_tokens": 4000, "system": "i" * 24_368, "tools": [{"name": "t", "description": "d" * 112_050}],
            "messages": [{"role": "user", "content": ask}], "output_config": {"effort": "low"}}


class Caching:
    """Stands in for the API and its prompt cache: a request reads what an earlier one's answer wrote, and writes it again when none is
    answered yet, however many are asked at once."""

    def __init__(self, keeps=True, fails=0, takes=0.05):
        self.messages, self.keeps, self.fails, self.takes = self, keeps, fails, takes
        self.kept, self.usages, self.lock = set(), [], threading.Lock()

    def create(self, **params):
        name = json.dumps([params["model"], params.get("tools"), params["system"]])
        with self.lock:
            reads, fails = name in self.kept, self.fails > 0
            self.fails -= fails
        time.sleep(self.takes)
        if fails:
            raise _refusal("overloaded")
        with self.lock:
            if self.keeps:
                self.kept.add(name)
            usage = {"input_tokens": 100 if self.keeps else 100 + WRITTEN, "output_tokens": 60, "cache_read_input_tokens": WRITTEN if reads else 0,
                     "cache_creation_input_tokens": 0 if reads or not self.keeps else WRITTEN}
            self.usages.append(usage)
        return NS(model=params["model"], stop_reason="end_turn", content=[], usage=NS(model_dump=lambda mode: usage))

    def wrote(self):
        return sum(usage["cache_creation_input_tokens"] > 0 for usage in self.usages)


def together(client, store, spend, asks):
    """Each ask in a thread and a call of its own, as the MCP client's conversations send their turns; the stops of those the budget held."""
    stops = []

    def one(ask):
        try:
            resolve(client, {ask: of_the_client(ask)}, store, spend, batch=False, log=lambda _: None)
        except OverBudget as exc:
            stops.append(str(exc))
    threads = [threading.Thread(target=one, args=(ask,)) for ask in asks]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert not any(thread.is_alive() for thread in threads)
    return stops


def test_a_request_is_estimated_at_no_less_than_the_api_counted_for_it():
    """Run 51890695908 held each client's turn at the plain price of too few tokens, and six of them passed its budget (amendment 22)."""
    asked_once = of_the_client("Which patch wrinkled?")
    paid = Spend(1.0)
    paid.add("claude-sonnet-5-5", {"input_tokens": 114, "output_tokens": 92, "cache_creation_input_tokens": WRITTEN}, batch=False)
    assert paid.dollars < Spend.estimate(asked_once, False, cached=False) < 1.3 * paid.dollars
    read = Spend(1.0)
    read.add("claude-sonnet-5-5", {"input_tokens": 114, "output_tokens": 92, "cache_read_input_tokens": WRITTEN}, batch=False)
    assert read.dollars < Spend.estimate(asked_once, False, cached=True) < 0.1 * Spend.estimate(asked_once, False, cached=False)
    assert Spend.estimate(asked_once, False, cached=True) < Spend.estimate(asked_once, False) < Spend.estimate(asked_once, False, cached=False)


def test_of_requests_sent_together_one_writes_the_part_they_share_and_the_others_read_it(tmp_path):
    client, spend = Caching(), Spend(1.0)
    assert together(client, Store(tmp_path), spend, "abcdef") == []
    assert len(client.usages) == 6 and client.wrote() == 1
    assert spend.dollars < 0.2 and spend.reserved == pytest.approx(0)  # six writes would cost several times that
    # so does a set sent at once at full price
    client = Caching()
    resolve(client, {ask: of_the_client(ask) for ask in "abcdef"}, Store(tmp_path / "set"), Spend(2.0), batch=False, log=lambda _: None)
    assert len(client.usages) == 6 and client.wrote() == 1


def test_requests_sent_together_never_pass_the_budget_even_when_the_api_keeps_nothing(tmp_path):
    for client in (Caching(), Caching(keeps=False)):
        spend = Spend(0.45, spent=0.1)
        stops = together(client, Store(tmp_path / str(client.keeps)), spend, "abcdefgh")
        assert spend.dollars <= spend.budget and spend.reserved == pytest.approx(0)
        assert len(client.usages) + len(stops) == 8 and bool(stops) is not client.keeps  # read from the cache, all eight fit


def test_a_first_request_that_fails_leaves_its_place_and_an_old_part_is_written_by_one_again(tmp_path, monkeypatch):
    client, spend, store = Caching(fails=1), Spend(1.0), Store(tmp_path)
    assert together(client, store, spend, "abcd") == []
    assert len(client.usages) == 3 and client.wrote() == 1  # the one refused is asked again by the next run
    client.kept.clear()  # five minutes with no request: the API has let it go
    monkeypatch.setattr(assistant_live_common, "CACHE_LIFE", 0.0)
    assert not spend.holds(assistant_live_common.name_of(assistant_live_common.shared_part(of_the_client("e"))))
    resolve(client, {"e": of_the_client("e")}, store, spend, batch=False, log=lambda _: None)
    assert client.wrote() == 2


def test_a_part_too_short_for_the_cache_holds_nobody_up(tmp_path):
    client, spend = Caching(keeps=False, takes=0.2), Spend(5.0)
    started = time.monotonic()
    resolve(client, {str(n): asked("Read the view.", str(n)) for n in range(8)}, Store(tmp_path), spend, batch=False, log=lambda _: None)
    assert len(client.usages) == 8 and time.monotonic() - started < 0.8  # one after another would take 1.6 s
