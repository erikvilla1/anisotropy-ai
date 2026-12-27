"""What a run really uses, said on every plan's card before the engineer approves it (ADR-0251). Two lists, both made by code:

- `also_uses`: what the run takes that the sentence did not say, each with how it got there (`HOW`): kept from before, an example's,
  a default standing in for words the plan did not follow, a place other than the one picked, the library's, or a standard setting.
  Each page's own module lists these from the setup it sends; the last two kinds are folded under one line on the card.
- `not_used`: what the sentence says that the run does not take, in the engineer's own words. `not_used` here makes it for every page.

The lists read three things only: the sentence, the plan's kept steps and the values the run is sent. No model is asked, nothing in
the plan is changed, asked or refused on them. There is no list of engineering words:

- A *number* is used only when the run receives it. Received is what a step's line (written by code) and its change state, and what the
  run itself is sent (its sweep, its patch, its design); never a quote and never the question an answer step carries, since those
  only repeat the sentence. "Solve it with a safety factor of 1.5" is quoted whole by the solve, which receives no such factor.
  A number is compared in its own quantity: 82 °C is never matched by a length of 82 mm, and a number the sentence gives with no unit
  is matched only inside the quote of the step that received it.
- *Words with no number* count as used inside the quote of a step that changes the setup or answers a question. Inside the quote of a run they count
  only when the run's own line or the run tool's own description holds them ("natural frequencies" is in neither).
  Outside every quote they are listed, function words aside, unless a step's line holds them; in a question the run's description
  counts too, since a question asks for a result and sets nothing up.
- A number the sentence itself sets aside ("8 steps instead of 12", "from 12 steps to 8", "not 6 mm") is not listed.
- What the plan lists as not read is on the card already, so it is not said twice.

The limit of this: a word with no number inside the quote of a step that changes the setup ("pull it cyclically with 2 kN") is taken as
read by that step."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

from . import account
from .planner import decimal_points
from .proposals import _plain, unit_named

HOW = ("kept", "example", "stand-in", "place", "library", "standard")
FOLDED = ("library", "standard")  # one line on the card, opened by the engineer; every other kind always shows

_WORD = re.compile(r"[a-zµμ°][a-z0-9µμ°'’-]*|%")
# the word or unit that names a number: "2 kN", "82 deg C", "0.005 in", "16 plies", "8-ply"
_NAMED = re.compile(r"\s*-?\s*(deg(?:rees?)?\.?\s*[cf]\b|°\s*[cf]\b|%|\"|in-lbf?\b|ft-lbf?\b|inch-pounds?\b|[a-zµμ°]+(?:\s*/\s*[a-z]+)?(?:\^?\d)?)")
_LISTED = re.compile(r"\s*(?:,\s*(?:and|or)?|x|×|by|and|or|to|-)\s*-?")
_CLOSED = re.compile(r"\)\s*(mm|cm|m|in)\b")  # a point's unit after its bracket: "(8, 10, -0.4) in"
# a place written by its axis: "x = 200" is a length with no unit
_AXIS = re.compile(r"\b[xyz]\s*(?:=|at)\s*-?\s*$")
# the words that join others and say nothing of the part: articles, pronouns, conjunctions, prepositions, the auxiliary verbs, and the
# words of asking. A closed class of English, not a list of engineering words.
_JOINS = frozenset("""a an the this that these those it its it's i i'm i'd i've me my we we'd our us you your they them their he she his her here there
and or but so then than as if when while also too both either each every all any some such only just first next now after before again finally
of in on at to from by with within into onto over under for per about between along across around up down off out through via
is are was were be been being am do does did done doing has have had having can could will would shall should may might must let lets let's
theres there's whats what's try went gone gave given instead rather other else yet still near don't doesn't isn't won't can't
please thanks thank hi hello hey ok okay yes no not want need like know tell give show see get find say make take put use using work run go help
what which who how much many where why whether""".split())
# a number the sentence itself sets aside
_SET_ASIDE = re.compile(r"\b(?:instead of|rather than|not|and not)\s+(?:the\s+)?$")
_CHANGED_FROM = re.compile(r"\bfrom\s+(?:the\s+)?$")
_BREAK = re.compile(r"[.;:!?](?=\s|$)|,(?=\s)|\n|\s[-(]\s?|[()]")
_STEM = re.compile(r"(?:ies|es|s|ing|ed|ly)$")
_WOVEN_PAIR = re.compile(r"(?<![\w./])\d+/-?\d+(?![\w./])")  # a woven ply's warp and fill, "0/90": read as a layup, never as two numbers
# the word after a length that says which way it runs
_WAY = re.compile(r"\s+(?:long|wide|thick|deep|high|tall|across|apart|past|in\s+total)\b(?:\s+in\s+total\b)?")
_TABLES = account._QUANTITIES


@dataclass(frozen=True)
class Value:
    """A number with the quantity it is of: its size in the quantity's base unit and the quantity's name, or as written and the noun or
    unit after it (`of` None when nothing names it)."""

    size: Decimal
    of: str | None

    def same(self, other: "Value", near: Decimal = account._SAME) -> bool:
        return abs(self.size - other.size) <= near * max(abs(self.size), abs(other.size))


@dataclass
class _Number:
    start: int
    end: int  # with its unit
    reach: int  # with the noun it counts, or the word that says which way a length runs ("12.5 mm long")
    value: Value
    about: bool
    other: Value | None = None  # a place written by its axis whose next word may be a unit or a word ("at x = 200 in lbf")


def _stem(word: str) -> str:
    word = word.strip("'’-")
    cut = _STEM.sub("", word) if len(word) > 4 else word
    return cut.rstrip("e")[:7] if len(cut) > 3 else cut


def _stems(texts: Iterable[str]) -> set[str]:
    return {_stem(piece) for text in texts if text for word in _WORD.findall(_plain(text)) for piece in [word, *word.split("-")] if piece}


def _based(number: Decimal, unit: str | None, noun: str | None) -> Value:
    if unit is None:
        return Value(number, None if noun is None else _stem(noun))
    table = next((t for t in _TABLES if unit in t), None)
    if table is not None:
        return Value(number * table[unit], next(iter(table)))
    return Value(number, unit)


def _numbers(said: str, skip: Iterable[tuple[int, int]] = (), markers: Iterable[int] = ()) -> list[_Number]:
    """Every number a plain text writes, with its quantity; a list's or a size's numbers take the unit after its last ("1, 2 and 5 kN")."""
    markers = set(markers)
    skip = list(skip)
    found = [m for m in account._NUMBER.finditer(said) if m.start() not in markers and not any(a <= m.start() and m.end() <= b for a, b in skip)]
    out: list[_Number] = []
    later: tuple[str | None, str | None] = (None, None)
    for index in range(len(found) - 1, -1, -1):
        m = found[index]
        following = found[index + 1] if index + 1 < len(found) else None
        end = m.end()
        if following is not None and _LISTED.fullmatch(said, m.end(), following.start()):
            unit, noun = later
        else:
            unit = noun = None
            named = _NAMED.match(said, m.end())
            if named:
                word = named.group(1)
                unit = unit_named(word) or unit_named(word.split("/")[0].strip()) if "/" not in word else unit_named(word.replace(" ", ""))
                if unit is not None or word == "%":
                    unit, end = unit or "%", named.end()
                elif word not in _JOINS:
                    noun = word
            elif closed := _CLOSED.match(said, m.end()):
                unit = closed.group(1)
            if unit is None and _AXIS.search(said, 0, m.start()):
                unit = "mm"
        later = (unit, noun)
        try:
            number = abs(Decimal(m.group()))
        except InvalidOperation:
            continue
        reach = end if unit is not None or noun is None else named.end()
        if unit in account.LENGTH_MM and (after := _WAY.match(said, end)):
            reach = after.end()
        out.append(_Number(m.start(), end, reach, _based(number, unit, noun), account._ABOUT.search(said[:m.start()]) is not None,
                           Value(number, "mm") if unit in account.LENGTH_MM and _AXIS.search(said, 0, m.start()) else None))
    return out[::-1]


_KEYED = re.compile(r"_(mm|cm|m|N|kN|kPa|MPa|GPa|Pa|N_mm|kg|g)$")


def values_of(sent: Any, key: str = "") -> list[Value]:
    """Every number in what a run is sent, whatever its shape: in text as it reads, and under a key with the key's unit (`thickness_mm`)."""
    if isinstance(sent, dict):
        return [v for name, inner in sent.items() for v in values_of(inner, str(name))]
    if isinstance(sent, (list, tuple)):
        return [v for inner in sent for v in values_of(inner, key)]
    if isinstance(sent, str):
        return [n.value for n in _numbers(_plain(sent))]
    if isinstance(sent, (int, float, Decimal)) and not isinstance(sent, bool):
        keyed = _KEYED.search(key)
        try:
            return [_based(abs(Decimal(str(sent))), keyed.group(1) if keyed else None, None)]
        except InvalidOperation:
            return []
    return []


def _layup_values(change: Any) -> list[Value]:
    """A layup's total thickness and its count of plies, which its line may not state."""
    if not isinstance(change, dict) or not isinstance(change.get("angles"), list):
        return []
    out = [Value(Decimal(len(change["angles"])), _stem("plies"))]
    if isinstance(change.get("thickness_mm"), (int, float)):
        out.append(Value(Decimal(str(change["thickness_mm"])) * len(change["angles"]), "mm"))
    return out


def _spans(said: str, texts: Iterable[Any]) -> list[tuple[int, int]]:
    return account._held(said, [t for t in texts if isinstance(t, str) and t.strip()])


def _in(at: tuple[int, int], spans: Iterable[tuple[int, int]]) -> bool:
    return any(a <= at[0] and at[1] <= b for a, b in spans)


def not_used(sentence: str, steps: Iterable[dict[str, Any]], *, runs: Iterable[str], unread: Iterable[str] = (), sent: Any = None,
             lengths_mm: Iterable[Decimal] = (), run_words: Iterable[str] = (), names: Iterable[str] = ()) -> list[str]:
    """What the sentence says that the run does not take, in its own words and order (see the module). `runs` names the tools that run,
    `sent` is what the run is sent beside the setup, `lengths_mm` the part's own lengths, `run_words` the run tools' own descriptions
    and `names` words the page itself writes for the part."""
    sentence = decimal_points(sentence)
    said = _plain(sentence)
    runs = set(runs)
    steps = [s for s in steps if isinstance(s, dict)]
    lengths = [Value(v, "mm") for v in lengths_mm]
    listed = _spans(said, unread)
    receiving = [(s, _spans(said, [s.get("quote")]), values_of([s.get("line") if s.get("tool") != "answer" else None,
                                                                {k: v for k, v in s.items() if k in ("sweep", "design", "repair", "damage", "progressive")},
                                                                _setup_of(s.get("change"))]) + _layup_values(s.get("change")))
                 for s in steps]
    every = [v for _, _, values in receiving for v in values] + values_of(sent)
    skip = [m.span() for m in account._DESIGNATION.finditer(said)] + [m.span() for m in account._BRACKETS.finditer(said)]
    skip += [m.span() for m in _WOVEN_PAIR.finditer(said)]
    used: list[tuple[int, int]] = list(listed)
    dropped: list[_Number] = []
    for number in _numbers(said, skip, account.list_markers(sentence, said)):
        at = (number.start, number.end)
        if _in((number.start, number.start), listed) or _in(at, listed):
            continue
        holders = [values for _, spans, values in receiving if _in((number.start, number.start + 1), spans)]
        if _set_aside(said, number) or _received(number, holders, every, lengths) or (
                number.other is not None and _received(replace(number, value=number.other), holders, every, lengths)):
            used += [(number.start, number.reach), *_beside(said, number, set())]
        else:
            dropped.append(number)

    # words: used, or not, by where they stand
    lines = _stems([*names, *(s.get("line") or "" for s in steps if s.get("tool") != "answer")])
    known = lines | _stems(run_words)
    changing = [span for s, spans, _ in receiving if s.get("tool") not in runs for span in spans]
    running = [span for s, spans, _ in receiving if s.get("tool") in runs for span in spans]
    weak: list[tuple[int, int]] = []  # words outside every quote that a step's line holds: shown only beside one that none does
    loose: list[tuple[int, int]] = [(n.start, n.end) for n in dropped]
    for word in _WORD.finditer(said):
        at = word.span()
        if word.group() in _JOINS or _in(at, used) or _in(at, changing) or any(a <= at[0] < b for a, b in skip) or any(
                n.start <= at[0] < n.end for n in dropped) or (at[0] and said[at[0] - 1].isdigit()):
            continue
        words = known if _in(at, running) or _asked(said, at[1]) else lines
        if all(_stem(piece) in words for piece in word.group().split("-") if piece not in _JOINS):
            if not _in(at, running):
                weak.append(at)
            continue
        loose.append(at)
    loose = [*loose, *(beside for n in dropped for beside in _beside(said, n, lines))]
    return _phrases(said, loose, weak)


def _asked(said: str, at: int) -> bool:
    """Whether the words here are of a question: the next stop after them is a question mark."""
    stop = re.compile(r"[.;:!?](?=\s|$)").search(said, at)
    return stop is not None and stop.group() == "?"


def _set_aside(said: str, number: _Number) -> bool:
    before = said[:number.start]
    return _SET_ASIDE.search(before) is not None or (_CHANGED_FROM.search(before) is not None and re.match(r"[^.;,]{0,20}?\bto\s+\d", said[number.end:]) is not None)


def _setup_of(change: Any) -> Any:
    """A step's change without the ids of the walls and edges it names, whose digits are no values."""
    if isinstance(change, dict):
        return {k: _setup_of(v) for k, v in change.items() if k not in ("on", "walls", "wall", "effect", "regions", "edges", "id")}
    if isinstance(change, list):
        return [_setup_of(v) for v in change]
    return change


def _received(number: _Number, holders: list[list[Value]], every: list[Value], lengths: list[Value]) -> bool:
    value = number.value
    united = value.of in {next(iter(t)) for t in _TABLES} or (value.of or "") not in ("", None) and unit_named(value.of or "") is not None
    near = [account._SAME] + ([account._ABOUT_NEAR] if number.about else [])
    for within in near:
        if united:
            if any(value.same(v, within) and v.of == value.of for v in every):
                return True
            # a number the step's change holds with no unit of its own (a stated stiffness by its symbol) is in the unit the page works in
            if any(v.of is None and (value.same(v, within) or value.of == "Pa" and value.same(Value(v.size * 10**6, "Pa"), within))
                   for values in holders for v in values):
                return True
        else:
            if any(value.same(v, within) for values in holders for v in values):
                return True
            if value.of is not None and any(value.same(v, within) and v.of == value.of for v in every):
                return True
    return value.of == "mm" and any(abs(value.size - v.size) <= account._NEAR * max(Decimal(1), v.size) for v in lengths)


def _beside(said: str, number: _Number, known: set[str]) -> list[tuple[int, int]]:
    """The words that say what an unused number is: those just before it, back to a word that joins another thought ("a safety factor
    of 1.5"), and the noun after it ("0.5 mm elements")."""
    out: list[tuple[int, int]] = []
    before = [m for m in _WORD.finditer(said, 0, number.start)]
    edge = number.start
    for word in reversed(before[-5:]):
        if _BREAK.search(said, word.end(), edge) or re.search(r"\d", said[word.end():edge]):
            break
        if word.group() in ("of", "is", "to", "at", "by", "than", "about"):
            edge = word.start()
            continue
        if word.group() in _JOINS or _stem(word.group()) in known:
            break
        out.append(word.span())
        edge = word.start()
    end = number.reach
    after = _WORD.match(said, end + 1) if end < len(said) and said[end] in " -" else None
    if after and after.group() not in _JOINS and _stem(after.group()) not in known:
        out.append(after.span())
    return out


def _phrases(said: str, loose: list[tuple[int, int]], weak: list[tuple[int, int]]) -> list[str]:
    """The unused words and numbers as phrases of the sentence: neighbours joined over the words that join them, never over a comma, a
    stop or a word the run uses. A `weak` word is taken only with a neighbour that is not."""
    out: list[str] = []
    joined: list[list[int]] = []
    strong = set(loose)
    for start, end in sorted(strong | set(weak)):
        if joined:
            gap = said[joined[-1][1]:start]
            if start <= joined[-1][1]:
                joined[-1][1] = max(joined[-1][1], end)
                continue
            if not _BREAK.search(gap) and all(w in _JOINS for w in _WORD.findall(gap)) and not re.search(r"\d", gap):
                joined[-1][1] = end
                continue
        joined.append([start, end])
    for start, end in joined:
        if not any(start <= a and b <= end for a, b in strong):
            continue
        text = said[start:end].strip(" ,.;:-")
        if text and text not in out:
            out.append(text)
    return out
