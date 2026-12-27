"""What a plan's card says of its run before the engineer approves it (ADR-0251 amendment 2), for every page. Two parts, both made by code:

- `message`: the engineer's own message, whole and letter for letter, cut into pieces. A piece is `used` only where the page's own module tied
  its words to a value the run is sent (`Message.take`). Every other piece is plain, and the card says once that the run took nothing from it.
  A number, a named condition or a word that limits a change ("upper", "near the root") in a plain piece is `noted`, which draws the eye to it and claims nothing more.
- `uses`: every value the run is sent, each with where it came from (`HOW`). The page's module walks the solver's own input records field by
  field (`fields_of`), so a field nobody wrote words for is still printed, under its own name (`plain_name`).

Matching can fail in one way only: a word that cannot be tied to a value stays plain, and its value is said to be set by the plan and not found
in the message. No model is asked, and nothing of the plan is changed, asked or refused here."""

from __future__ import annotations

import re
from typing import Any, Iterable, Iterator

from pydantic import BaseModel

from . import run_lists

# where the run does another thing than words of the message that limit it ask; set by the plan and not found in the message; read from the message; a held value this plan's change moves; held before the message; held
# before it and equal to the example the page opens with; the library's; the software's own setting. The card shows them in this order, the
# last two folded.
HOW = ("differs", "plan", "message", "change", "before", "example", "library", "software")

_ALIKE = str.maketrans({"−": "-", "–": "-", "“": '"', "”": '"', "’": "'", " ": " ", "º": "°"})
_FIGURES = re.compile(r"(?<![a-z\d])(?:[-+±](?=\d))?[a-z]*\d+(?:[.,/]\d+|[a-z]+\d*)*(?:\s?%|\s?°(?:\s?[cf]\b)?)?")


def alike(text: str) -> str:
    """The text as it is compared, one character for each of its own, so that a place in one is the same place in the other."""
    return "".join(low if len(low := c.lower()) == 1 else c for c in text.translate(_ALIKE))


class Message:
    """The engineer's message and the places of it the run took."""

    def __init__(self, text: str) -> None:
        self.text, self.said, self.taken, self.limits = text, alike(text), set[tuple[int, int]](), set[tuple[int, int]]()

    def where(self, quote: Any) -> list[tuple[int, int]]:
        """Every place a step's quote stands in the message. A plan's quotes come from the message with its decimal commas written as points and
        its thousands closed up (`planner.decimal_points`), so those are read alike."""
        words = alike(str(quote or "")).split()
        if not words:
            return []
        loose = lambda word: re.sub(r"(?<=\d)\\\.(?=\d)", "[.,]", re.sub(r"(?<=\d)(?=\d{3}(?!\d))", "[, ]?", re.escape(word)))  # noqa: E731
        written = r"\s+".join(loose(word) for word in words)
        whole = f"{'(?<!\\w)' if words[0][0].isalnum() else ''}{written}{'(?!\\w)' if words[-1][-1].isalnum() else ''}"
        return [m.span() for m in re.finditer(whole, self.said)]

    def take(self, *spans: tuple[int, int]) -> None:
        self.taken.update(spans)

    def left(self) -> str:
        """The words the run took nothing from."""
        kept = list(self.said)
        for start, end in self.taken:
            kept[start:end] = " " * (end - start)
        return "".join(kept)

    def pieces(self) -> list[dict[str, str]]:
        """The message cut into its pieces, which put together are the message."""
        kinds = ["plain"] * len(self.text)
        noted = [*self.limits] + [m.span() for m in _FIGURES.finditer(self.said)] + [m.span() for choice in run_lists.CHOICES for m in choice.said.finditer(self.said)]
        for kind, spans in (("noted", noted), ("used", self.taken)):
            for start, end in spans:
                kinds[start:end] = [kind] * (end - start)
        out: list[dict[str, str]] = []
        for char, kind in zip(self.text, kinds):
            if out and out[-1]["kind"] == kind:
                out[-1]["text"] += char
            else:
                out.append({"kind": kind, "text": char})
        return out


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


def row(how: str, what: str, value: str) -> dict[str, str]:
    """A row of the card, its value begun with a capital unless its first word is a symbol ("nu12", "f12*")."""
    assert how in HOW
    first = value.split(" ", 1)[0].rstrip(",:")
    return {"how": how, "what": what, "value": value[:1].upper() + value[1:] if first.isalpha() else value}


# what turns the words after it round: "do not add 4 plies", "2 instead of 4 plies", "leave the skin alone"
_TURNED = re.compile(r"(?:\b(?:not|never|no|without|cannot|instead\s+of|rather\s+than|other\s+than|apart\s+from|except(?:\s+for)?|excluding|leav(?:e|ing)|keep(?:ing)?)|n't)\s+(?:[\w°%-]+\s+){0,2}$")


def affirmed(said: str, at: int) -> bool:
    """Whether the words at a place are said as they stand, and not turned round by a word before them."""
    return _TURNED.search(said[:at]) is None


def in_order(rows: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    """The rows by where each came from, each once, otherwise as they were made."""
    kept = list({tuple(r.items()): r for r in rows}.values())
    return sorted(kept, key=lambda r: HOW.index(r["how"]))
