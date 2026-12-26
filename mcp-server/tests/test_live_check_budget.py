"""The real-model check's MCP half (`scripts/assistant-live-mcp.py`, ADR-0121): a conversation the budget stops inside its MCP client's
session is reported as stopped, with the others' answers, and a real fault still fails the run (amendment 11). Of conversations sent
together one turn writes the server's tool list to the prompt cache and every other reads it, and a dry run says what they may cost
(amendment 22). Nothing here calls a model."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("assistant_live_mcp", ROOT / "scripts" / "assistant-live-mcp.py")
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)
from assistant_live_common import OverBudget, Spend, Store  # noqa: E402


def session_that(raises: BaseException | None):
    """A conversation as `talk` holds one: the real MCP client over the server, which raises inside the session for question b."""
    async def talk(question, model, store, spend, client):
        async with live.Client(live.build(live.Api("http://127.0.0.1:8000", transport=live.httpx.MockTransport(live.TheoryApi())))) as session:
            await session.list_tools()
            if question["id"] == "b" and raises is not None:
                raise raises
            return {"id": question["id"], "final": "answered"}
    return talk


def test_a_conversation_the_budget_stops_inside_its_session_is_reported_as_stopped(monkeypatch):
    monkeypatch.setattr(live, "talk", session_that(OverBudget("2 new requests would cost about $0.10")))
    results, stopped = asyncio.run(live.talk_all([{"id": "a"}, {"id": "b"}], "model", None, None, None))
    assert results == [{"id": "a", "final": "answered"}]
    assert stopped == "2 new requests would cost about $0.10"


def test_a_real_fault_inside_a_session_still_fails_the_run(monkeypatch):
    monkeypatch.setattr(live, "talk", session_that(ValueError("a fault of the check")))
    with pytest.raises(BaseException) as caught:
        asyncio.run(live.talk_all([{"id": "a"}, {"id": "b"}], "model", None, None, None))
    assert caught.group_contains(ValueError) if isinstance(caught.value, BaseExceptionGroup) else isinstance(caught.value, ValueError)


def test_a_request_that_fits_once_those_under_way_are_answered_waits_for_them_and_one_that_never_fits_is_stopped():
    import threading
    import time

    from assistant_live_common import Spend

    spend = Spend(1.0)
    spend.reserve(0.6, 1)  # under way, its estimate on the high side
    waited: list[str] = []

    def second() -> None:
        spend.reserve(0.6, 1)  # does not fit beside the first; fits once it is answered at $0.10
        waited.append("sent")

    thread = threading.Thread(target=second)
    thread.start()
    time.sleep(0.1)
    assert waited == []  # waiting, not stopped
    with spend.lock:
        spend.dollars += 0.1  # what the first cost, counted as it ends
    spend.release(0.6)
    thread.join(timeout=5)
    assert waited == ["sent"] and abs(spend.reserved - 0.6) < 1e-9
    with pytest.raises(OverBudget):
        spend.reserve(0.95, 1)  # $0.10 spent: it would not fit even with nothing under way
    spend.release(0.6)
    with pytest.raises(OverBudget):
        spend.reserve(0.95, 1)


QUESTIONS = [{"id": f"q{n}", "ask": f"What does the theory say of a scarf joint, part {n}?", "mcp": {"tool": "search_theory", "args": {}}} for n in range(6)]


class Client:
    """Stands in for the API: every conversation calls a tool, then answers. A turn reads the tool list from the prompt cache once an
    earlier turn that sent it was answered, and pays to write it otherwise."""

    def __init__(self):
        self.messages, self.kept, self.usages, self.lock = self, False, [], threading.Lock()

    def create(self, **params):
        with self.lock:
            reads = self.kept
        time.sleep(0.05)
        shared = int(len(json.dumps([params["tools"], params["system"]], ensure_ascii=False)) / 2.67)  # as the API counted run 51890695908's
        usage = {"input_tokens": int(len(json.dumps(params["messages"])) / 2.67), "output_tokens": 300,
                 "cache_read_input_tokens": shared if reads else 0, "cache_creation_input_tokens": 0 if reads else shared}
        with self.lock:
            self.kept = True
            self.usages.append(usage)
        first = len(params["messages"]) == 1
        said = {"type": "tool_use", "id": "toolu_1", "name": "search_theory", "input": {"question": "scarf joint"}} if first else {"type": "text", "text": "It says so."}
        return NS(model=params["model"], stop_reason="tool_use" if first else "end_turn", usage=NS(model_dump=lambda mode: usage),
                  content=[NS(model_dump=lambda mode, exclude_none: said)])


@pytest.fixture
def no_sdk(monkeypatch):
    """The SDK is added for a run and is not in this environment: only its refusal's name is read here."""
    monkeypatch.setitem(sys.modules, "anthropic", NS(APIStatusError=type("APIStatusError", (Exception,), {})))


def test_of_conversations_sent_together_one_turn_writes_the_tool_list_and_every_other_reads_it(tmp_path, no_sdk):
    client, spend = Client(), Spend(1.0)
    results, stopped = asyncio.run(live.talk_all(QUESTIONS, "claude-sonnet-5-5", Store(tmp_path), spend, client))
    assert stopped is None and [r["final"] for r in results] == ["It says so."] * 6
    assert len(client.usages) == 12 and sum(u["cache_creation_input_tokens"] > 0 for u in client.usages) == 1


def test_conversations_stop_before_a_turn_that_could_pass_the_budget(tmp_path, no_sdk):
    client, spend = Client(), Spend(0.60, spent=0.40)
    _, stopped = asyncio.run(live.talk_all(QUESTIONS, "claude-sonnet-5-5", Store(tmp_path), spend, client))
    assert spend.dollars <= spend.budget and client.usages
    client, short = Client(), Spend(0.50, spent=0.40)  # less than the first turn's: nothing is sent
    results, stopped = asyncio.run(live.talk_all(QUESTIONS, "claude-sonnet-5-5", Store(tmp_path / "short"), short, client))
    assert client.usages == [] and results == [] and "budget of $0.50" in stopped and short.dollars == 0.40


def test_a_dry_run_says_what_the_conversations_may_cost_and_sends_nothing(tmp_path, no_sdk, monkeypatch):
    asked, out, store = tmp_path / "q.json", tmp_path / "a.json", tmp_path / "store"
    asked.write_text(json.dumps(QUESTIONS), encoding="utf-8")

    def dry() -> dict:
        monkeypatch.setattr("sys.argv", ["assistant-live-mcp.py", "--questions", str(asked), "--store", str(store), "--out", str(out),
                                         "--model", "claude-sonnet-5-5", "--budget", "1", "--dry-run"])
        assert live.main() == 0
        return json.loads(out.read_text(encoding="utf-8"))

    before = dry()
    assert before["waiting"] == 6 and not list((store / "answers").iterdir())
    client, spend = Client(), Spend(1.0)
    asyncio.run(live.talk_all(QUESTIONS, "claude-sonnet-5-5", Store(store), spend, client))
    assert spend.dollars < before["dollars"] < 3 * spend.dollars  # on the high side, and near enough to choose a budget by
    assert dry() == {"waiting": 0, "dollars": 0.0}  # every turn is answered from the store
