"""What a plan's card says of its run before the engineer approves it (ADR-0251), for every page: what the plan changes with the value
before it, the loads and conditions the run is worked at, and everything else the run is sent.

Every word of it is read from the records the solvers are given (`fields_of`), so a field nobody wrote words for is still printed, under its own
name (`plain_name`). Nothing is said of which words of the message were used: the page shows the message whole beside it, and the engineer
compares. Rules that match words to values fail on the wording nobody thought of, and a false match is worse than none."""

from __future__ import annotations

import dataclasses
from typing import Any, Iterable, Iterator, NamedTuple

from pydantic import BaseModel


class Said(NamedTuple):
    """A value of the run in words: its field, the row it stands in, and whether it is a load or a condition the run is worked at."""

    field: tuple[str, ...]
    what: str
    words: str
    worked_at: bool = False


def is_record(value: Any) -> bool:
    return isinstance(value, BaseModel) or dataclasses.is_dataclass(value)


def fields_of(record: Any, path: tuple[str, ...] = ()) -> Iterator[tuple[tuple[str, ...], Any]]:
    """Every field of a solver's input record with its value, the fields of the records inside it among them."""
    for name in type(record).model_fields if isinstance(record, BaseModel) else [field.name for field in dataclasses.fields(record)]:
        value = getattr(record, name)
        if is_record(value):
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


def _joined(said: list[Said]) -> str | None:
    if not said:
        return None
    between = "; " if len(said) > 1 and any(", " in v.words for v in said) else ", "  # a value that lists things of its own is set apart from the next
    return between.join([_begun(said[0].words), *(v.words for v in said[1:])])


def card_of(before: list[Said] | None, after: list[Said], software: list[Said], stops: str | None = None, held: bool = False) -> dict[str, Any]:
    """The card of a plan whose run is sent the values `after`, from a setup that held the values `before` (None when they are not known in
    words), and `software`, what no plan sets. A plan that runs nothing has none of those, and says what it changes alone. The values a plan
    moves in one row are said together, now and before. `stops`: why no run takes the setup the plan leaves. `held`: what the plan leaves as it
    found it is said though the plan runs nothing, as a first draft's template is."""
    was, now = ({(v.field, v.what): v for v in side or []} for side in (before, after))
    words = lambda side, key: side[key].words if key in side else None  # noqa: E731
    changed = [] if before is None else [key for key in {**now, **was} if words(now, key) != words(was, key)]
    rest = [*(v for v in after if (v.field, v.what) not in changed), *software] if software or held else []
    changes = [{"what": what, **{name: _joined([side[key] for key in changed if key[1] == what and key in side]) for name, side in (("now", now), ("was", was))}}
               for what in dict.fromkeys(key[1] for key in changed)]
    return {"changes": changes, "stops": stops, "worked_at": _grouped(v for v in rest if v.worked_at), "rest": _grouped(v for v in rest if not v.worked_at)}
