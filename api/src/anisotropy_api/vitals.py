"""What the API's own process can tell about itself when it stops answering (ADR-0056 amendment 13): when it started, how much memory
it holds and its container allows, and the longest time its event loop was held by one piece of code, with where that code was.

A page that waits on the API sees only that its requests ended with no answer. On the live site on 2026-12-12 two requests that were
open together both ended at the same millisecond, about 28 s after the API last answered, and the next answer was slow: either the
process was held (a call that blocks the event loop answers nothing else until it returns) or it was started again (out of memory, or
stopped by its host). These say which, from the API itself, with no access to the host's logs:

- `started_at` changes when the process is started again;
- `memory`: the process's resident memory and its peak, and where the container's limits are readable (cgroup v2), its use, peak,
  limit and how many times it ran out of memory;
- `LoopWatch`: a small task ticks on the event loop every `TICK` s while a thread watches the ticks. When none comes for `HELD` s,
  the thread writes one log line with the loop's frames at that moment, the code that holds it; the longest hold since the start is
  kept, with its length once the loop runs again, its time and those frames.

`GET /version` (behind Access, read by the check after a deploy) gives all of it. Nothing here touches the database, a tool or a
model, and nothing is computed for a result."""

from __future__ import annotations

import asyncio
import sys
import threading
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

STARTED = datetime.now(UTC)  # this module is imported once, when the process starts
TICK = 0.5  # how often the loop's task ticks, in seconds
HELD = 2.0  # a loop with no tick for this long is held: one log line with its frames
FRAMES = 12  # the innermost frames kept of the code that holds the loop
CGROUP = Path("/sys/fs/cgroup")


def _status_mb(field: str, status: Path = Path("/proc/self/status")) -> float | None:
    """A memory line of the process's status (VmRSS, VmHWM), in MB, or None where there is none (not Linux)."""
    try:
        for line in status.read_text().splitlines():
            if line.startswith(f"{field}:"):
                return round(int(line.split()[1]) / 1024, 1)
    except (OSError, ValueError, IndexError):
        return None
    return None


def _cgroup_mb(name: str, root: Path = CGROUP) -> float | None:
    try:
        text = (root / name).read_text().strip()
    except OSError:
        return None
    return None if text == "max" or not text.isdigit() else round(int(text) / 2**20, 1)


def _oom_kills(root: Path = CGROUP) -> int | None:
    try:
        lines = (root / "memory.events").read_text().splitlines()
    except OSError:
        return None
    counts = dict(line.split() for line in lines if len(line.split()) == 2)
    return int(counts["oom_kill"]) if counts.get("oom_kill", "").isdigit() else None


def memory(root: Path = CGROUP, status: Path = Path("/proc/self/status")) -> dict[str, Any]:
    """The process's resident memory and its peak, and the container's use, peak, limit and out-of-memory kills where cgroup v2 shows
    them; each None where it cannot be read."""
    return {"process_mb": _status_mb("VmRSS", status), "process_peak_mb": _status_mb("VmHWM", status),
            "container_mb": _cgroup_mb("memory.current", root), "container_peak_mb": _cgroup_mb("memory.peak", root),
            "container_limit_mb": _cgroup_mb("memory.max", root), "oom_kills": _oom_kills(root)}


class LoopWatch:
    """Watches one event loop from a thread of its own: how long the loop was last held by one piece of code, and where."""

    def __init__(self, held: float = HELD, tick: float = TICK, log=print) -> None:
        self.held, self.tick, self.log = held, tick, log
        self.longest: dict[str, Any] | None = None  # seconds, at, where
        self._last = time.monotonic()
        self._thread_id: int | None = None
        self._task: asyncio.Task | None = None
        self._stop = threading.Event()
        self._open: dict[str, Any] | None = None  # the hold seen now, before the loop runs again

    async def _ticks(self) -> None:
        while True:
            now = time.monotonic()
            if self._open is not None:  # the loop runs again: the hold's whole length is known now
                self._open["seconds"] = round(now - self._open.pop("_since"), 1)
                if self.longest is None or self._open["seconds"] > self.longest["seconds"]:
                    self.longest = self._open
                self._open = None
            self._last = now
            await asyncio.sleep(self.tick)

    def _watch(self) -> None:
        while not self._stop.wait(self.tick / 2):
            lag = time.monotonic() - self._last
            if lag < self.held or self._open is not None:
                continue
            frame = sys._current_frames().get(self._thread_id) if self._thread_id is not None else None
            where = [line.rstrip() for line in traceback.format_stack(frame)[-FRAMES:]] if frame is not None else []
            self._open = {"seconds": round(lag, 1), "at": datetime.now(UTC).isoformat(timespec="seconds"), "where": where,
                          "_since": self._last}
            self.log(f"the API's event loop is held {lag:.1f} s at {self._open['at']} by: "
                     + " | ".join(" ".join(line.split()) for line in where[-4:]), flush=True)

    def start(self) -> None:
        """Start ticking on the running loop and watching from a thread."""
        self._thread_id = threading.get_ident()
        self._last = time.monotonic()
        self._task = asyncio.get_running_loop().create_task(self._ticks())
        threading.Thread(target=self._watch, name="loop-watch", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            self._task.cancel()

    def report(self) -> dict[str, Any] | None:
        """The longest hold since the start, or the one going on now if it is longer: its seconds, time and frames."""
        live = None
        if self._open is not None:
            live = {k: v for k, v in self._open.items() if k != "_since"} | {"seconds": round(time.monotonic() - self._open["_since"], 1)}
        if live is not None and (self.longest is None or live["seconds"] > self.longest["seconds"]):
            return live
        return self.longest


def vitals(watch: LoopWatch | None) -> dict[str, Any]:
    """The process's start, its age, its memory and its event loop's longest hold, as `GET /version` gives them."""
    return {"started_at": STARTED.isoformat(timespec="seconds"), "uptime_s": round((datetime.now(UTC) - STARTED).total_seconds()),
            "memory": memory(), "loop_held_longest": watch.report() if watch is not None else None}
