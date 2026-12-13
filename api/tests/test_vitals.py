"""The API's vitals (ADR-0056 amendment 13): when the process started, its memory and its container's, and the longest hold of its
event loop with the code that held it, given by GET /version."""

from __future__ import annotations

import asyncio
import time

from fastapi.testclient import TestClient

from anisotropy_api import vitals
from anisotropy_api.main import app
from anisotropy_api.settings import RECORDING_VARIABLE


def test_memory_is_read_from_the_process_and_the_container_and_is_none_where_it_cannot_be(tmp_path):
    status = tmp_path / "status"
    status.write_text("Name:\tpython\nVmHWM:\t  524288 kB\nVmRSS:\t  262144 kB\n")
    (tmp_path / "memory.current").write_text("1073741824\n")
    (tmp_path / "memory.peak").write_text("2147483648\n")
    (tmp_path / "memory.max").write_text("max\n")
    (tmp_path / "memory.events").write_text("low 0\nhigh 0\nmax 3\noom 1\noom_kill 1\n")
    assert vitals.memory(tmp_path, status) == {"process_mb": 256.0, "process_peak_mb": 512.0, "container_mb": 1024.0,
                                               "container_peak_mb": 2048.0, "container_limit_mb": None, "oom_kills": 1}
    empty = tmp_path / "none"
    assert vitals.memory(empty, empty / "status") == dict.fromkeys(
        ("process_mb", "process_peak_mb", "container_mb", "container_peak_mb", "container_limit_mb", "oom_kills"))


def _holds_the_loop(seconds: float) -> None:
    time.sleep(seconds)  # a call that blocks: nothing else on the loop runs until it returns


def test_a_hold_of_the_event_loop_is_logged_once_with_the_code_that_holds_it_and_kept_with_its_whole_length():
    said: list[str] = []

    async def run() -> dict | None:
        watch = vitals.LoopWatch(held=0.3, tick=0.05, log=lambda line, **_: said.append(line))
        watch.start()
        await asyncio.sleep(0.2)
        assert watch.report() is None  # a loop that ticks is held by nothing
        _holds_the_loop(0.9)
        await asyncio.sleep(0.2)  # the loop runs again: the hold's whole length is known
        report = watch.report()
        watch.stop()
        return report

    report = asyncio.run(run())
    assert report is not None and 0.8 <= report["seconds"] <= 1.5, report
    assert any("_holds_the_loop" in line for line in report["where"]), report["where"]
    assert report["at"].endswith("+00:00")
    assert len(said) == 1 and said[0].startswith("the API's event loop is held") and "_holds_the_loop" in said[0]


def test_version_gives_the_process_start_its_memory_and_its_loops_longest_hold(monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    with TestClient(app) as client:
        answer = client.get("/version")
    assert answer.status_code == 200
    got = answer.json()["vitals"]
    assert got["started_at"] == vitals.STARTED.isoformat(timespec="seconds") and got["uptime_s"] >= 0
    assert set(got["memory"]) == {"process_mb", "process_peak_mb", "container_mb", "container_peak_mb", "container_limit_mb", "oom_kills"}
    assert got["loop_held_longest"] is None or got["loop_held_longest"]["seconds"] >= vitals.HELD
