"""The real-model check's MCP half (`scripts/assistant-live-mcp.py`, ADR-0121): a conversation the budget stops inside its MCP client's
session is reported as stopped, with the others' answers, and a real fault still fails the run (amendment 11)."""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("assistant_live_mcp", ROOT / "scripts" / "assistant-live-mcp.py")
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)
from assistant_live_common import OverBudget  # noqa: E402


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
