"""How many runs already solved used a layup the page read wrongly: counts only, nothing changed. Nothing here computes a result.

    # PowerShell, in the repository, with the Neon CLI signed in:
    $env:DATABASE_URL_UNPOOLED = neon connection-string production
    uv run --project api python scripts/count-misread-layups.py

Before PR 1134 the pages read "[0/90]_2s" as [0/90], "[0/90] 2 mm thick" as [0/90]2 and, on the laminate page, "[0/90] skin" as [0/90]s. This
sets the engineer's kept message beside the plies that were run, for the two pages that took a layup from a message that way:

- FEA: a version of the project's model keeps the message that made it, its plies and its run (ADR-0143, since 2026-11-26).
- Laminate: the run keeps the plies, and the project's conversation the message (ADR-0235, since 2026-12-23).

A run counts when its plies are what the old page made of the last message that could have given them, and today's reader takes that message
otherwise. `read otherwise`: today it is other plies. `asked today`: today the page does not take it and asks. `no message kept` could not
be checked: the plies were typed in rows, picked from a list, or the message was before the dates above.

It connects with the owner's address (as the migrations do) in one read-only transaction, which the database itself holds to reading, and
prints six counts a page. It prints no message, no layup, no name and no id, in an error either, and writes no file.
"""

from __future__ import annotations

import datetime as dt
import re
import sys
from collections import Counter
from collections.abc import Iterable

from sqlalchemy import Connection, create_engine, text

from anisotropy_api.settings import database_url_for_migrations
from anisotropy_engine.layup_text import LAYUP_WRITTEN, layup_angles

OUTCOMES = ("read otherwise", "asked today", "read the same", "no message kept")
SLACK = dt.timedelta(minutes=2)  # a message is stamped by the browser's clock, its run by the server's

# The two pages' own patterns before the change.
OLD_FEA = re.compile(r"\[([^\]]+)\]\s*(\d*)\s*(s?)(?![a-z0-9])", re.IGNORECASE)
OLD_LAMINATE = re.compile(r"\[[^\]]+\]\s*\d*\s*s?", re.IGNORECASE)
# As `calledSymmetric` (lib/layup-notation.ts): the page now asks when a layup that is not symmetric as listed is called so.
CALLED_SYMMETRIC = re.compile(r"\s*,?\s*\(?\s*(?:sym(?:m(?:etric(?:al(?:ly)?)?)?)?|mirrored)(?![a-z])", re.IGNORECASE)
PLUS = re.compile(r"(?:^|[/,\s\[])\+\s*\d")  # the FEA page did not read a plus sign
BRACKET = re.compile(r"\[[^\]]*\d[^\]]*\]")

Plies = tuple[float, ...]


def _plies(written: str) -> Plies | None:
    angles = layup_angles(written)
    return None if angles is None else tuple(angles)


def read_before(message: str, page: str) -> Plies | None:
    """Every ply the page took from a message before the change, or None."""
    found = (OLD_FEA if page == "fea" else OLD_LAMINATE).search(message.replace("−", "-"))
    if found is None:
        return None
    written = re.sub(r"\]\s*(\d*)\s*(s?)$", r"]\1\2", found.group(0).strip(), flags=re.IGNORECASE)
    return None if page == "fea" and PLUS.search(written) else _plies(written)


def read_now(message: str) -> Plies | None:
    """Every ply the page takes from it today; None when it asks."""
    message = message.replace("−", "-")
    bracket = BRACKET.search(message)
    found = LAYUP_WRITTEN.match(message, bracket.start()) if bracket else None
    plies = _plies(found.group(0)) if found else None
    if plies is None or (found.group(3) is None and plies != plies[::-1] and CALLED_SYMMETRIC.match(message, found.end())):
        return None
    return plies


def _from_y(plies: Plies) -> Plies:
    """A message's angles counted from x, as the FEA page keeps them (`turnedFromX`, lib/angle-axis.ts)."""
    return tuple(90.0 if (a - 90) % 180 == 90 else (a - 90 + 90) % 180 - 90 for a in plies)


def outcome(run: Plies, messages: Iterable[str], page: str) -> str:
    """What a run's plies are to the messages before it, the last one first: the first that could have given them settles it."""
    for message in messages:
        before, now = read_before(message, page), read_now(message)
        for turn in (lambda p: p, _from_y) if page == "fea" else (lambda p: p,):
            if now is not None and turn(now) == run:
                return "read the same"
            if before is not None and turn(before) == run:
                return "asked today" if now is None else "read otherwise"
    return "no message kept"


def form_plies(form: dict) -> Plies | None:
    """The stack of an FEA setup's rows, its mirror written out; None when it has no plies or a row is no number."""
    rows = sorted((int(key[4:]), str(value).strip()) for key, value in form.items() if re.fullmatch(r"ply_\d+", key) and str(value or "").strip())
    try:
        listed = tuple(float(value) for _, value in rows)
    except ValueError:
        return None
    return (listed + listed[::-1] if form.get("symmetric") == "yes" else listed) or None


def _said(entry: dict) -> str:
    """The words of a kept message: as typed where the page kept them so, else as it showed them."""
    state = entry.get("state")
    if isinstance(state, dict) and isinstance(state.get("text"), str):
        return state["text"]
    words: list[str] = []

    def walk(value) -> None:
        if isinstance(value, str):
            words.append(value)
        elif isinstance(value, dict):
            for inner in value.values():
                walk(inner)
        elif isinstance(value, list):
            for inner in value:
                walk(inner)

    walk(entry.get("said"))
    return " ".join(words)


def _messages(content) -> list[tuple[dt.datetime, str]]:
    """What the engineer said in a conversation, with when."""
    out = []
    for entry in (content or {}).get("entries") or []:
        if isinstance(entry, dict) and entry.get("role") == "user":
            try:
                at = dt.datetime.fromisoformat(str(entry.get("at")))
            except ValueError:
                continue
            out.append((at if at.tzinfo else at.replace(tzinfo=dt.UTC), _said(entry)))
    return out


def count_fea(connection: Connection) -> Counter:
    counts: Counter = Counter()
    talks = {row.id: [words for _, words in _messages(row.content)]
             for row in connection.execute(text("SELECT id, content FROM conversations WHERE kind = 'fea'"))}
    project, whys, seen = None, [], set()
    for row in connection.execute(text("SELECT project_id, why, content, job_id FROM model_versions ORDER BY project_id, n")):
        if row.project_id != project:
            project, whys = row.project_id, []
        if row.why:
            why = row.why
            if why.endswith("…"):  # cut at 400 characters: whole in the conversation, where that is kept
                why = next((words for words in talks.get(project, []) if words.startswith(why[:-1])), why)
            whys.append(why)
        if not row.job_id or row.job_id in seen:
            continue
        plies = form_plies((row.content or {}).get("form") or {})
        if plies is not None:
            seen.add(row.job_id)
            counts[outcome(plies, reversed(whys), "fea")] += 1
    return counts


def count_laminate(connection: Connection) -> Counter:
    counts: Counter = Counter()
    talks: dict[tuple, list[tuple[dt.datetime, str]]] = {}
    for row in connection.execute(text("SELECT actor, user_email, content FROM conversations WHERE kind = 'laminate'")):
        talks.setdefault((row.actor, row.user_email), []).extend(_messages(row.content))
    for said in talks.values():
        said.sort(key=lambda m: m[0], reverse=True)
    runs = text("SELECT actor, user_email, created_at, inputs->'layup' AS layup FROM runs WHERE endpoint = '/v1/laminates/solve' AND status = 'solved'")
    for row in connection.execute(runs):
        plies = tuple(float(a) for a in row.layup or ())
        said = talks.get((row.actor, row.user_email), [])  # a run names no project: the same person's laminate messages before it
        counts[outcome(plies, (words for at, words in said if at <= row.created_at + SLACK), "laminate")] += 1
    return counts


def count(address: str) -> dict[str, Counter]:
    engine = create_engine(address, hide_parameters=True)
    try:
        with engine.connect().execution_options(isolation_level="REPEATABLE READ", postgresql_readonly=True) as connection:
            return {"FEA coupons and plates": count_fea(connection), "Laminate calculator": count_laminate(connection)}
    finally:
        engine.dispose()


def main() -> int:
    try:
        counts = count(database_url_for_migrations())
    except RuntimeError as exc:  # no address is set: says which variable
        print(f"refused:\n  {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 -- an error's text may quote a row, so only its kind is printed
        print(f"stopped, nothing was changed: {type(exc).__name__}", file=sys.stderr)
        return 1
    for page, found in counts.items():
        print(f"{page}: {sum(found.values())} runs with plies")
        affected = found["read otherwise"] + found["asked today"]
        print(f"  {affected:6d}  used a misread or unclear layup")
        for name in OUTCOMES:
            print(f"  {found[name]:6d}    {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
