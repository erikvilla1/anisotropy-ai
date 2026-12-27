"""What a plan's card says of its run before the engineer approves it (ADR-0251 amendment 2), for every page: what the plan changes with the value
before it, the loads and conditions the run is worked at, and everything else the run is sent.

Every word of it is read from the records the solvers are given (`fields_of`), so a field nobody wrote words for is still printed, under its own
name (`plain_name`). Nothing is said of which words of the message were used: the page shows the message whole beside it, and the engineer
compares. Rules that match words to values fail on the wording nobody thought of, and a false match is worse than none."""

from __future__ import annotations

from typing import Any, Iterable, Iterator, NamedTuple

from pydantic import BaseModel


class Said(NamedTuple):
    """A value of the run in words: its field, the row it stands in, and whether it is a load or a condition the run is worked at."""

    field: tuple[str, ...]
    what: str
    words: str
    worked_at: bool = False


def fields_of(record: BaseModel, path: tuple[str, ...] = ()) -> Iterator[tuple[tuple[str, ...], Any]]:
    """Every field of a solver's input record with its value, the fields of the records inside it among them."""
    for name in type(record).model_fields:
        value = getattr(record, name)
        if isinstance(value, BaseModel):
            yield from fields_of(value, (*path, name))
        else:
            yield (*path, name), value


def number(value: Any) -> str:
    """A number as a card writes it, to six figures."""
    return f"{value:.6g}".replace("-", "−") if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value)


def plain_name(path: tuple[str, ...], value: Any) -> str:
    """A field nobody wrote words for, by its own name: said badly rather than left out."""
    return f"{' '.join(path).replace('_', ' ')}: {'none' if value is None else number(value)}"


def _begun(words: str) -> str:
    """A row's words begun with a capital unless the first is a symbol ("nu12", "f12*")."""
    return words[:1].upper() + words[1:] if words.split(" ", 1)[0].rstrip(",:").isalpha() else words


def _grouped(said: Iterable[Said]) -> list[dict[str, Any]]:
    """One row for each `what`, with its values one after another."""
    rows: dict[str, list[str]] = {}
    for value in said:
        rows.setdefault(value.what, []).append(value.words)
    return [{"what": what, "values": [_begun(values[0]), *values[1:]]} for what, values in rows.items()]


def card_of(before: list[Said], after: list[Said], software: list[Said], stops: str | None = None) -> dict[str, Any]:
    """The card of a plan whose run is sent the values `after`, from a setup that held the values `before`, and `software`, what no plan
    sets. A plan that runs nothing has none of those, and says what it changes alone. `stops`: why no run takes the setup the plan leaves."""
    was, now = ({(v.field, v.what): v.words for v in side} for side in (before, after))
    keys = [*now, *(key for key in was if key not in now)]
    changed = [key for key in keys if was.get(key) != now.get(key)] if was else []
    rest = [*(v for v in after if (v.field, v.what) not in changed), *software] if software else []
    return {"changes": [{"what": key[1], "now": now.get(key), "was": was.get(key)} for key in changed], "stops": stops,
            "worked_at": _grouped(v for v in rest if v.worked_at), "rest": _grouped(v for v in rest if not v.worked_at)}
