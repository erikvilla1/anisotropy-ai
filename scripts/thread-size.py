#!/usr/bin/env python3
"""How long a session's memory of its own thread has grown, and whether it is due for a fresh start (docs/agents/loops/build-and-ship.md).

Every step of a session reads its whole thread again, so a long thread costs several times a short one and mixes old states with new. At
the limit the session finishes the step it is in, writes a handoff note and asks for a fresh thread.

    python3 scripts/thread-size.py                      the newest session of this machine
    python3 scripts/thread-size.py --transcript FILE    that one
    python3 scripts/thread-size.py --hook               as a Claude Code hook: reads the hook's JSON, speaks once at the limit and once
                                                        for every 50,000 tokens after it, and is silent otherwise

It reads the session's own transcript on this machine, the size the last request was answered at. It sends nothing and asks no model."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Tokens. A new thread of the project already holds about 95,000 before its first step (measured 2026-12-26). At 200,000 that left
# about 105,000 for the work, so threads handed over too often; 400,000 leaves about 305,000 (ADR-0047 amendment 6).
LIMIT = 400_000
STEP = 50_000  # after the limit, say it again each time the thread has grown by this much


def size(transcript: Path) -> int | None:
    """Tokens the session's last request held, or None where the file has none. A helper's own requests are not the thread's."""
    last = None
    with transcript.open(encoding="utf8", errors="replace") as lines:
        for line in lines:
            if '"usage"' not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            message = row.get("message")
            usage = message.get("usage") if isinstance(message, dict) else None
            if row.get("isSidechain") or not isinstance(usage, dict):
                continue
            held = sum(int(usage.get(key) or 0) for key in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            last = held or last
    return last


def words(held: int) -> str:
    if held < LIMIT:
        return f"This thread holds about {held:,} tokens; a fresh start is due at {LIMIT:,}."
    return (f"This thread holds about {held:,} tokens, past the {LIMIT:,} at which a fresh start is due. Finish the step you are in and start no new one: "
            "write the handoff note (state, open pull requests, decisions, lessons, what is next), then ask the coordinator for a fresh thread from it. "
            "If the work ends within this step, finish it instead.")


def marked(held: int) -> int:
    return 0 if held < LIMIT else 1 + (held - LIMIT) // STEP


def hook() -> int:
    """Never stops a session: on anything unexpected it says nothing."""
    try:
        given = json.load(sys.stdin)
        transcript = Path(given["transcript_path"])
        held = size(transcript) or 0
        mark = transcript.with_suffix(".thread-size")
        said = int(mark.read_text()) if mark.exists() else 0
        now = marked(held)
        if now != said:  # smaller again after the thread was summarised: the count starts over
            mark.write_text(str(now))
        if now > said:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": given.get("hook_event_name", "UserPromptSubmit"), "additionalContext": words(held)}}))
    except Exception:  # noqa: BLE001
        pass
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--transcript", type=Path)
    parser.add_argument("--hook", action="store_true")
    args = parser.parse_args()
    if args.hook:
        return hook()
    transcript = args.transcript or max((Path.home() / ".claude" / "projects").glob("*/*.jsonl"), key=lambda p: p.stat().st_mtime, default=None)
    held = size(transcript) if transcript else None
    if held is None:
        print("No session's transcript with a size in it was found.")
        return 1
    print(words(held))
    return 0


if __name__ == "__main__":
    sys.exit(main())
