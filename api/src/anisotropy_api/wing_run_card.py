"""What a wing's plan card says of its run (`run_card`, ADR-0251 amendment 2): the message with the words its steps took, and every value the
hand calculation or the finite element check is sent.

The values are read from the records the engine builds of the wing file (`wing_from_dict`), which are what both runs are given. `WORDS` writes
each field; a field with no entry prints under its own name. A step's change is placed in the message by `_step_places`, a value at a time."""

from __future__ import annotations

import re
from typing import Any, Callable, Iterable, Iterator

from anisotropy_engine.library import find_dataset
from anisotropy_engine.wing.changes import EDGE
from anisotropy_engine.wing.description import FlightEnvelope, Layup, Wing
from anisotropy_engine.wing.wing_file import SPEED_UNITS, STRENGTHS, WING_UNITS, wing_from_dict

from . import planner_kinds, run_card
from .example_wing import EXAMPLE
from .run_card import Message, number, row
from .wing_run_lists import CRITERIA, ELEMENT_SIZE_MM, SPEEDS

Span = tuple[int, int]
Path = tuple[str, ...]

PARTS = {"skin": "the upper and lower skins", "spar": "the front and rear spar webs", "spar_caps": "the spar caps", "rib": "the ribs"}
GROUPS = {"skin": "Skins", "spar": "Spar webs", "spar_caps": "Spar caps", "rib": "Ribs"}
RUNS = {"analyze": "the hand calculation", "check": "the finite element check, beside the hand calculation"}
BY_HAND = "by the hand calculation, without the finite element check"  # the plan's choice where the words name no way of working it

# ================================================================================================ the words a step's change was read from

_PART_WORDS = {"skin": r"skins?", "spar": r"(?:spar[\s-]+)?webs?|spars?(?![\s-]*(?:caps?|webs?))", "spar_caps": r"(?:spar[\s-]+)?caps?"}
_NO_PART = r"(?![\s-]+(?:stress\w*|strains?|margins?|buckl\w*|thickness|stiffness|mass|weight|core)\b)"  # "the skin stress" is a result of the part
_VALUE = re.compile(r"(?<![\w.,/])(?:(?P<sign>[-+±]|\b(?:plus|minus)\b)\s?)?(?P<number>\d+(?:[.,]\d+)?)(?![\d./]*\d)")
_DEGREES = re.compile(r"\s?(?:°(?!\s*[cf]\b)|-?\s?deg(?:rees?)?\b(?!\s*[cf]\b))")
_AN_ANGLE = re.compile(r"(?:\b(?:pl(?:y|ies)|layers?)\s+(?:of|at)|\bat|@)\s+(?:the\s+)?$")
_OTHER_UNIT = re.compile(r"\s*(?:%|°|percent|mm\b|cm\b|m\b|in\b|inch|ft\b|kn?\b|lbs?\b|g\b|kt\b|mph\b)")
_COUNTED = re.compile(r"(?P<near>\s+(?:pl(?:y|ies)|layers?)\b)|(?:\s+(?:more|extra|additional|fewer|less|new|of|the|other))*\s+(?:(?:[-+±]\s?)?\d+(?:\.\d+)?\s?"
                      r"(?:°|-?\s?deg(?:rees?)?\b)?|zero[\s-]*deg(?:rees?)?)\s*(?:pl(?:y|ies)|layers?)\b|\s+(?:more|extra|additional|fewer|less|new)\s+(?:pl(?:y|ies)|layers?)\b")
_COUNT_WORDS = {word: n for word, n in planner_kinds.COUNT_WORDS.items() if n > 1}
_A_PLACE = re.compile(r"\b(?:from|to|between|and|at|until|over)\s+(?:the\s+)?$")  # before a place written with no unit ("from 20 to 60")
_WHOLE = re.compile(r"\b(?:whole|full|entire)[\s-]+(?:half[\s-]+)?(?:span|wing|length)\b|\b(?:from\s+)?(?:the\s+)?root[\s-]+to[\s-]+(?:the[\s-]+)?tip\b")
_ROOT_BEFORE = re.compile(r"\b(root)\b[\s,(]*(?:to|until|till|through|and|up\s+to|out\s+to|-)\s*(?:the\s+)?$")
_INNER_BEFORE = re.compile(r"\b((?:first|inner(?:most)?|inboard)\s+)$")
_OUTER = re.compile(r"(?:last|outer(?:most)?|outboard|final)\b")  # "the outer 30 %": from there to the tip, and no other stretch
_NO_START = re.compile(r"\b(?:to|until|till|through|inboard\s+of|inside)\s+(?:the\s+)?$")  # "to 40 %" is where a stretch ends
_NO_END = re.compile(r"\b(?:from|beyond|past|after|outboard\s+of|outside|starting\s+at)\s+(?:the\s+)?$")  # and "from 40 %" where it starts
# a count of the plies there are or are to be, not of those added or taken: "a total of 8 plies", "from 4 to 6 plies"
_NO_COUNT = re.compile(r"\b(?:total(?:\s+of)?|mak(?:e|es|ing)|to|from|has|have|having|existing|current(?:ly)?)\s+(?:the\s+)?$")
_NEIGHBOUR = re.compile(r"\b(?:next\s+to|beside|alongside|between|under|below|above|over|on\s+top\s+of|outside|inside|near|existing)\s+(?:the\s+)?(?:existing\s+|outer\s+|inner\s+)?$")
_TIP_AFTER = re.compile(r"\s*(?:of\s+(?:the\s+)?(?:half[\s-]+)?span\s*)?(?:to|until|till|through|and|up\s+to|out\s+to|-)\s*(?:the\s+)?(tip)\b")
_SWAPS = re.compile(r"\b(?:replac|swap|switch|chang)\w*")  # one step takes plies out and another puts plies in
_MIDDLE = re.compile(r"\b(?:middle|mid[\s-]?planes?|center|centre)\b(?!\s+(?:of\s+(?:the\s+)?(?:half[\s-]+)?(?:span|wing)|third|half|section|part)\b)")
_BESIDE = re.compile(r"\b(?:beside|next\s+to|alongside)\b")
# words that limit a change to less than a step can: one side of a part, a place along the span with no number, each face of the laminate
_SIDE = {"skin": r"upper|lower|top|bottom", "spar": r"front|rear|forward|aft|leading|trailing", "spar_caps": r"upper|lower|top|bottom|front|rear|forward|aft"}
_ALL_SIDES = r"both(?:\s+(?:the\s+)?|\s+of\s+the\s+)(?:{sides})?|(?:{sides})\s*(?:and|&|\+|/)\s*(?:the\s+)?(?:{sides})"
_LOOSE_PLACE = re.compile(
    r"\b(?:only\s+)?(?:near|close\s+to|around|towards?|at|by|in)\s+(?:the\s+)?(?:wing\s+)?(?:root|tip)\b(?![\s-]+(?:stress\w*|strains?|margins?|moment|bending|deflection|is)\b)"
    r"|\b(?:inboard|outboard|mid[\s-]?span|locally)\b(?!\s+of\b)"
    r"|\b(?:(?:in|over|on|along)\s+(?:the\s+)?)?(?:inner|outer|innermost|outermost|middle|first|last)\s+(?:half|third|quarter|part|section|portion|panel|bays?|end)\b"
    r"|\b(?:between|at|near|around|over|under)\s+(?:the\s+)?(?:first\s+|last\s+|second\s+|third\s+)?ribs?\b(?:\s+\d+(?:\s*(?:and|to|-)\s*\d+)?)?")
_EACH_FACE = re.compile(r"\b(?:(?:on|at|to|per)\s+)?(?:each|both|every|either)\s+(?:faces?|sides?|surfaces?)\b|\bper\s+(?:face|side)\b")
_OUTSIDE = re.compile(r"\b(?:(?:outer|inner)most|on\s+the\s+(?:(?:outer|inner)\s+)?(?:surface|outside|inside|face))\b")
_BY_ELEMENTS = re.compile(r"\bfinite[\s-]+elements?(?:\s+(?:check|model|analysis|run))?\b|\bfe[am]?\b(?:\s+(?:check|model|analysis|run))?")
# the words a run was planned from, the first that stands: the method by its name, a result it gives, then the order to work it
_RUN_WORDS = {
    "check": (_BY_ELEMENTS, re.compile(r"\b(?:re)?check(?:s|ed|ing)?\b|\bverif\w+")),
    "analyze": (re.compile(r"\bby\s+hand\b|\bhand[\s-]+calc(?:ulation)?s?\b"), re.compile(r"\bmargins?\b"),
                re.compile(r"\bflutter\w*|\bfrequenc\w+|\bdivergence\b|\breversal\b|\bdeflections?\b|\btwist\b|\bmass\b|\bgoverns?\b|\bbuckl\w+|\bstress\w*"),
                re.compile(r"\banaly[sz]\w+|\bwork\b|\bcomput\w+|\bcalculat\w+|\bsolve\b|\b(?:re)?run\b|\bcheck\b")),
}


def _worth(written: str) -> float:
    return float(written.replace(",", "."))


def _angles(said: str, angle: float) -> list[Span]:
    """Where a ply angle is written: with its degrees, else beside its plies ("2 plies of 45"). Both signs of one angle are "±45"."""
    strong, weak = [], []
    for m in _VALUE.finditer(said):
        sign = (m.group("sign") or "").strip()
        value = _worth(m.group("number")) * (-1 if sign in ("-", "minus") else 1)
        if value != angle and not (sign == "±" and value == abs(angle)):
            continue
        if _NEIGHBOUR.search(said[:m.start()]):
            continue  # "next to the 0° plies": the plies already there
        degrees = _DEGREES.match(said, m.end())
        if degrees:
            strong.append((m.start(), degrees.end()))
        elif not _OTHER_UNIT.match(said, m.end()) and (sign == "±" or _AN_ANGLE.search(said[:m.start()])):
            weak.append(m.span())
    return strong or weak


def _counts(said: str, count: int) -> list[Span]:
    """Where a count of plies is written, in figures or in words, with its plies where they stand right after it."""
    found = [m.span() for m in _VALUE.finditer(said) if not m.group("sign") and _worth(m.group("number")) == count]
    words = "|".join(re.escape(word) for word, n in _COUNT_WORDS.items() if n == count)
    if words:
        found += [m.span() for m in re.finditer(rf"\b(?:{words})\b", said)]
    return [(start, after.end("near") if after.group("near") else end) for start, end in found
            if (after := _COUNTED.match(said, end)) and not _NO_COUNT.search(said[:start]) and not _NEIGHBOUR.search(said[:start])]


def _closed_up(said: str) -> tuple[str, list[int]]:
    """The words with a decimal comma as a point and a thousand's comma gone, and where each character stood."""
    kept = []
    for i, c in enumerate(said):
        after = re.match(r"\d+", said[i + 1:]) if c == "," and said[:i][-1:].isdigit() else None
        if after and len(after.group()) == 3 and not re.search(r"(?<!\d)0$", said[:i]):
            continue
        kept.append((i, "." if after else c))
    return "".join(c for _, c in kept), [i for i, _ in kept]


def _places(said: str, wing: dict[str, Any]) -> list[tuple[float, bool, Span]]:
    """Each place along the half span the words write with a number: its share from the root, whether it was counted from the tip, and where."""
    plain, at = _closed_up(said)
    out = []
    for value, kind, far, (start, end) in planner_kinds.places_at(plain):
        if kind is None and (not _A_PLACE.search(plain[:start]) or _DEGREES.match(plain, end) or _COUNTED.match(plain, end) or _OTHER_UNIT.match(plain, end)):
            continue  # a ply angle or a count, never "0 %" for the 0 of "0° plies"
        if kind in (None, "%", "share"):
            share = float(value) * (1 if kind == "share" else 0.01)
        else:
            length = planner_kinds._in_length(value, kind, wing)
            if isinstance(length, str):
                continue
            share = float(length) / wing["geometry"]["half_span"]
        while end > start and plain[end - 1].isspace():
            end -= 1
        out.append((1 - share if far else share, far, (at[start], at[end - 1] + 1)))
    return out


def _ends(said: str, change: dict[str, Any], wing: dict[str, Any]) -> tuple[list[Span], list[Span]]:
    """Where the start and the end of a change's stretch are written. The root and the tip count only as an end of a stretch ("the root to
    40 %"): "near the root" beside a change of the whole span took nothing from the root."""
    start, end = change["start"], change["end"]
    from_root, to_tip = start < EDGE, end > 1 - EDGE
    found = [(share, span, bool(_OUTER.match(said[span[0]:])), inner) for share, _, span in _places(said, wing) for inner in [_INNER_BEFORE.search(said[:span[0]])]]
    # "the outer 30 %" says both ends, and so does "the first 30 %"; any other place says one, by the word before it
    both = [span for share, span, outer, _ in found if outer and to_tip and abs(share - start) < 1e-6]
    both += [(inner.start(1), span[1]) for share, span, _, inner in found if inner and from_root and abs(share - end) < 1e-6]
    if both:
        return both[:1], both[:1]
    single = [(share, span) for share, span, outer, inner in found if not outer and not inner]
    starts = [span for share, span in single if abs(share - start) < 1e-6 and not _NO_START.search(said[:span[0]])][:1]
    ends = [span for share, span in single if abs(share - end) < 1e-6 and span not in starts and not _NO_END.search(said[:span[0]])][:1]
    if from_root and to_tip and not (starts and ends):
        whole = _WHOLE.search(said)
        return ([whole.span()], [whole.span()]) if whole else ([], [])
    if from_root and not starts and ends and (root := _ROOT_BEFORE.search(said[:ends[0][0]])):
        starts = [root.span(1)]
    if to_tip and not ends and starts and (tip := _TIP_AFTER.match(said, starts[0][1])):
        ends = [tip.span(1)]
    return starts, ends


def _step_places(message: Message, quote: Span, step: dict[str, Any], wing: dict[str, Any]) -> dict[str, list[Span]]:
    """Where the words of a step's quote write each value of its change, in the message; an empty list for a value they do not write."""
    change, (at, to) = step["change"], quote
    said = message.said[at:to]
    stands = lambda found: [(s, e) for s, e in found if run_card.affirmed(message.said, at + s)]  # noqa: E731
    first = lambda words: stands(m.span() for m in words.finditer(said))[:1]  # noqa: E731

    def apart(a: Span, c: Span) -> int:
        """How far a count stands from an angle, further where another ply group's words stand between them."""
        between = said[min(a[1], c[1]):max(a[0], c[0])]
        return len(between) + (100 if re.search(r"\band\b|[,;]", between) else 0)

    all_angles, all_counts = stands(_angles(said, change["angle"])), stands(_counts(said, change["count"]))
    pairs = [(apart(a, c), a, c) for a in all_angles for c in all_counts if a[1] <= c[0] or c[1] <= a[0]]  # one number is never both
    if pairs:
        _, angle, count = min(pairs)
        angles, counts = [angle], [count]
    else:
        angles, counts = all_angles[:1], [] if all_angles else all_counts[:1]
    starts, ends = (stands(found) for found in _ends(said, change, wing))
    adds = change["action"] == "add_plies"
    does, undoes = (planner_kinds._PUTS, planner_kinds._TAKES) if adds else (planner_kinds._TAKES, planner_kinds._PUTS)
    out = {"action": first(does) or ([] if undoes.search(said) else first(_SWAPS)), "start": starts, "end": ends, "count": counts, "angle": angles,
           "part": first(re.compile(rf"\b(?:{_PART_WORDS[change['part']]})\b{_NO_PART}")),
           "placement": first(_MIDDLE if change["placement"] == "middle" else _BESIDE)}
    placed = {key: [(at + s, at + e) for s, e in spans] for key, spans in out.items()}
    if not out["action"] and not undoes.search(said):  # "add 4 plies to the skin and 2 to the webs": the last such word before the quote
        before = max((m for words in (does, undoes) for m in words.finditer(message.said, 0, at)), key=lambda m: m.start(), default=None)
        if before is not None and before.re is does and run_card.affirmed(message.said, before.start()):
            placed["action"] = [before.span()]
    return placed


def _run_places(message: Message, quote: Span, tool: str) -> tuple[list[Span], bool]:
    """The words a run was planned from, and whether they name it: "what are the margins?" asks for an analysis, and the plan chose the hand
    calculation. "Check" is the page's own word for the finite element check."""
    said = message.said[quote[0]:quote[1]]
    if tool == "analyze" and _BY_ELEMENTS.search(said) and not _RUN_WORDS[tool][0].search(said):
        return [], False  # the words ask for elements, and the plan works it by hand
    for at, words in enumerate(_RUN_WORDS[tool]):
        for m in words.finditer(said):
            if run_card.affirmed(message.said, quote[0] + m.start()):
                return [(quote[0] + m.start(), quote[0] + m.end())], tool == "check" or at == 0
    return [], False


def _quoted(message: Message, quote: Any, after: int) -> Span:
    """Where a step's quote stands: the first place after the step before it that no word turns round, else the first such place."""
    places = [p for p in message.where(quote) if run_card.affirmed(message.said, p[0])] or [(0, 0)]
    return next((p for p in places if p[0] >= after), places[0])


def _change_words(change: dict[str, Any], wing: dict[str, Any]) -> dict[str, str]:
    half, unit = wing["geometry"]["half_span"], WING_UNITS[wing["units"]]["length"][1]
    each, adds = change["count"] // 2, change["action"] == "add_plies"

    def place(share: float) -> str:
        return "the root" if share < EDGE else "the tip" if share > 1 - EDGE else f"{number(100 * share)} % of the half span ({number(half * share)} {unit})"

    out = {"action": "plies added" if adds else "plies taken out", "count": f"{change['count']} plies in the whole laminate, {each} on each side of its middle",
           "angle": f"at {number(change['angle'])}°", "part": f"{'in' if adds else 'from'} {PARTS[change['part']]}", "start": f"from {place(change['start'])}", "end": f"to {place(change['end'])}"}
    if adds:
        out["placement"] = ("put at the middle of the laminate" if change["placement"] == "middle"
                            else "put beside the plies of the same angle, or at the middle where there are none")
    return out


def _step_rows(message: Message, steps: list[dict[str, Any]], wing: dict[str, Any]) -> Iterator[dict[str, str]]:
    """Each step's values under where they came from, and the words they came from marked in the message."""
    last = 0
    steps = list(steps)
    for k, step in enumerate(steps):
        tool, change, name = step.get("tool"), step.get("change"), f"Step {step.get('n')}"
        quote = _quoted(message, step.get("quote"), last)
        if tool in RUNS:
            found, named = _run_places(message, quote, tool)
            message.take(*found)
            if found and not named:
                yield row("message", name, "an analysis of the wing")
                yield row("plan", name, BY_HAND)
            else:
                yield row("message" if found else "plan", name, RUNS[tool])
        elif tool in planner_kinds.WING_CHANGES and isinstance(change, dict):
            words, places = _change_words(change, wing), _step_places(message, quote, step, wing)
            message.take(*(span for spans in places.values() for span in spans))
            last = max([last, *(e for spans in places.values() for _, e in spans)])
            following = [p[0] for later in steps[k + 1:] for p in message.where(later.get("quote")) if p[0] >= quote[1]]
            limits = _limits(message, _around(message, quote, min(following, default=len(message.said))), change, places)
            if limits:
                message.limits.update(span for spans in limits.values() for span in spans)
                yield row("differs", name, _differs(message, limits, change, words))
            for how, keys in (("plan", [key for key in places if key in words and not places[key] and not (key in limits or "stretch" in limits and key in ("start", "end"))]), ("message", [key for key in places if key in words and places[key]])):
                if keys:
                    yield row(how, name, _joined({key: words[key] for key in keys}))
            if change["action"] == "remove_plies":
                yield row("software", "Plies taken out", "those of the angle nearest the middle of the laminate, so the outer plies stay")


def _around(message: Message, quote: Span, following: int) -> Span:
    """The words a change's limits may stand in: its quote, with what comes before it in its sentence and what runs on after it."""
    before = list(re.finditer(r"[.;:!?](?=\s)|\n", message.said[:quote[0]]))
    after = re.search(r"[,;:!?\n]|\.(?!\d)|\band\b|\bthen\b", message.said[quote[1]:following])
    return before[-1].end() if before else 0, quote[1] + after.start() if after else max(quote[1], following)


def _limits(message: Message, within: Span, change: dict[str, Any], places: dict[str, list[Span]]) -> dict[str, list[Span]]:
    """The words that limit a change and the run took nothing from, by the value they would have limited. A side counts only beside the part's own
    name, a place only where the plan set an end of the stretch itself, and a face only where it goes with the count."""
    a, b = within
    said, out = message.said[a:b], dict[str, list[Span]]()
    sides, part = _SIDE[change["part"]], _PART_WORDS[change["part"]]
    whole = re.compile(rf"\b({_ALL_SIDES.format(sides=sides)})\s*(?:wing\s+)?(?={part}\b)")
    every = [m for m in whole.finditer(said)]
    for m in every:  # "the upper and lower skins": what the run does
        message.take((a + m.start(1), a + m.start(1) + len(m.group(1).rstrip())))
    one = [m.span(1) for m in re.finditer(rf"\b({sides})\s+(?:wing\s+)?(?:{part})\b", said)]
    one += [m.span(1) for m in re.finditer(rf"\b(?:{part})\s*[,(]?\s*(?:on\s+|at\s+)?(?:the\s+)?((?:{sides})(?:\s+(?:side|surface|one))?)\b", said)]
    one = [s for s in one if not any(m.start() <= s[0] < m.end() for m in every)]
    if one:
        one += [m.span(1) for m in re.finditer(rf"\b(?:{part})\s+(only)\b|\bonly\b(?=\s+(?:to\s+|in\s+|on\s+|from\s+)?(?:the\s+)?(?:{sides}))", said) if m.group(1)]
        out["part"] = one
    if not (places["start"] and places["end"]):
        out["stretch"] = [m.span() for m in _LOOSE_PLACE.finditer(said)]
    if change["action"] == "add_plies" and not places["placement"]:
        out["placement"] = [m.span() for m in _OUTSIDE.finditer(said)]
    if places["count"]:
        near = places["count"][-1][1] - a
        out["count"] = [m.span() for m in _EACH_FACE.finditer(said) if m.start() >= near and not re.search(r"\d|,|\b(?:two|one|three|four)\b", _less(said, near, m.start(), a, places))]
    taken = [span for spans in places.values() for span in spans]
    found = {key: [(a + s, a + e) for s, e in spans if not any(s + a < t[1] and t[0] < e + a for t in taken)] for key, spans in out.items()}
    return {key: sorted(set(spans)) for key, spans in found.items() if spans}


def _less(said: str, start: int, end: int, at: int, places: dict[str, list[Span]]) -> str:
    """The words between two places without the ply angle's own number."""
    kept = list(said)
    for a, b in places["angle"]:
        kept[a - at:b - at] = " " * (b - a)
    return "".join(kept[start:end])


def _differs(message: Message, limits: dict[str, list[Span]], change: dict[str, Any], words: dict[str, str]) -> str:
    """What the run does where words of the message limit the change: those words, and the value the run has in their place."""
    said = [message.text[a:b] for a, b in sorted({span for spans in limits.values() for span in spans})]
    quoted = [f"“{w}”" for w in dict.fromkeys(said) if w.lower() != "only"]
    words = {**words, "stretch": f"{words['start']} {words['end']}"}
    does = " ".join([words["count"] if "count" in limits else "the plies", ", ".join(words[key] for key in ("part", "stretch", "placement") if key in limits)]).strip()
    return (f"{quoted[0] if len(quoted) == 1 else ', '.join(quoted[:-1]) + ' and ' + quoted[-1]} changed nothing: "
            f"this plan {'adds' if change['action'] == 'add_plies' else 'takes out'} {does}")


def _joined(words: dict[str, str]) -> str:
    """A step's values in the order they matter: what is done, over which stretch, then how many, at which angle, in which part and where."""
    stretch = " ".join(words.pop(k) for k in ("start", "end") if k in words)
    action = [words.pop("action")] if "action" in words else []
    return ", ".join([*action, *([stretch] if stretch else []), *words.values()])


# ================================================================================================ the values of the wing

Written = tuple[str, tuple[str, ...], Callable[[Any, dict[str, Any]], str]]  # its row, its place in the wing file, its words


def _in(kind: str, name: str = "") -> Callable[[Any, dict[str, Any]], str]:
    """A value in the wing file's own unit of its kind."""
    def words(value: Any, wing: dict[str, Any]) -> str:
        scale, unit = WING_UNITS[wing["units"]][kind]
        return f"no {name} set" if value is None else f"{name} {number(value / scale)} {unit.replace('^3', '³')}".strip()
    return words


def _speed(name: str) -> Callable[[Any, dict[str, Any]], str]:
    def words(value: Any, wing: dict[str, Any]) -> str:
        unit = wing["envelope"]["speed_unit"]
        return f"none set for {name}" if value is None else f"{name} {number(value / SPEED_UNITS[unit])} {unit}"
    return words


def _pure(name: str, scale: float = 1, unit: str = "") -> Callable[[Any, dict[str, Any]], str]:
    return lambda value, wing: f"no {name} set" if value is None else f"{name} {number(round(value * scale, 9))}{unit}"


def _each(value: Any, scale: float, unit: str) -> str:
    said = [number(round(v / scale, 9)) for v in value]
    return f"{said[0] if len(said) == 1 else ', '.join(said[:-1]) + ' and ' + said[-1]} {unit}"


def _ribs(value: Any, wing: dict[str, Any]) -> str:
    scale, unit = WING_UNITS[wing["units"]]["length"]
    if not value:
        return "no ribs"
    spacing = wing["geometry"].get("rib_spacing")
    return (f"ribs every {number(spacing)} {unit}, so " if spacing is not None else "ribs ") + f"at {_each(value, scale, unit)} from the root"


def _layup(layup: Layup) -> str:
    said = [(f"{number(100 * s)} % to {number(100 * e)} %", "[" + "/".join(number(a) for a in part.half_stack_deg) + "]s") for s, e, part in layup.stretches()]
    return said[0][1] if len(said) == 1 else "; ".join(f"{stack} from {where} of the half span" for where, stack in said)


_SHAPE, _LOADS, _AIR, _JUDGED, _PLY = "Shape", "Flight loads", "Airfoil data", "Strength check", "Ply material"
_AILERON = "Aileron"
_STIFF = {"E1": "modulus", "E2": "modulus", "G12": "modulus"}
WORDS: dict[Path, Written] = {
    ("geometry", "half_span_m"): (_SHAPE, ("geometry", "half_span"), _in("length", "half span")),
    ("geometry", "chord_m"): (_SHAPE, ("geometry", "chord"), _in("length", "chord")),
    ("geometry", "airfoil", "name"): (_SHAPE, ("geometry", "airfoil"), lambda v, w: f"airfoil {v}"),
    ("geometry", "airfoil", "naca"): (_SHAPE, ("geometry", "airfoil"), lambda v, w: "its outline given by points" if v is None
                                      else "" if str(w["geometry"]["airfoil"]).lower().endswith(v) else f"its outline worked from the digits {v}"),
    ("geometry", "airfoil", "upper"): (_SHAPE, ("geometry", "airfoil"), lambda v, w: f"upper surface through {len(v)} points" if v else ""),
    ("geometry", "airfoil", "lower"): (_SHAPE, ("geometry", "airfoil"), lambda v, w: f"lower surface through {len(v)} points" if v else ""),
    ("geometry", "front_spar"): (_SHAPE, ("geometry", "front_spar"), _pure("front spar at", 100, " % of the chord")),
    ("geometry", "rear_spar"): (_SHAPE, ("geometry", "rear_spar"), _pure("rear spar at", 100, " % of the chord")),
    ("geometry", "rib_stations_m"): (_SHAPE, ("geometry",), _ribs),
    ("aerodynamics", "aerodynamic_center"): (_AIR, ("aerodynamics", "aerodynamic_center"), _pure("aerodynamic center at", 100, " % of the chord")),
    ("aerodynamics", "pitching_moment_coefficient"): (_AIR, ("aerodynamics", "pitching_moment_coefficient"), _pure("pitching moment coefficient")),
    ("aerodynamics", "lift_curve_slope_per_rad"): (_AIR, ("aerodynamics", "lift_curve_slope"), _pure("lift curve slope", 1, " per radian")),
    ("design_rules", "min_share"): ("Design rules", ("design_rules", "min_percent"), lambda v, w: f"at least {number(round(100 * v, 9))} % of each angle"),
    ("design_rules", "max_in_a_row"): ("Design rules", ("design_rules", "max_in_a_row"), lambda v, w: f"at most {v} plies of one angle in a row"),
    ("design_rules", "drop_ratio"): ("Design rules", ("design_rules", "drop_ratio"), lambda v, w: f"a run-out of {number(v)} to 1 at a ply drop"),
    ("design_rules", "max_dropped"): ("Design rules", ("design_rules", "max_dropped"), lambda v, w: f"at most {v} plies ending at one place"),
    ("spar_caps", "front_width_m"): (GROUPS["spar_caps"], ("spar_caps", "front_width"), _in("length", "front width")),
    ("spar_caps", "rear_width_m"): (GROUPS["spar_caps"], ("spar_caps", "rear_width"), _in("length", "rear width")),
    ("material", "name"): (_PLY, ("material", "library"), lambda v, w: str(v)),
    ("material", "strength_basis"): (_PLY, ("material", "strengths"), lambda v, w: {
        "typed": "strengths as typed", "mean": "mean test strengths, which are not design values"}.get(v, f"{v} strengths")),
    ("material", "ply_thickness_m"): (_PLY, ("material", "ply_thickness"), _in("thickness", "ply thickness")),
    ("material", "density_kg_m3"): (_PLY, ("material", "density"), _in("density", "density")),
    ("material", "strength_dataset"): (_PLY, ("material", "strengths"), lambda v, w: f"strengths from {v}" if v else ""),
    ("material", "lamina", "nu12"): (_PLY, ("material", "nu12"), _pure("nu12")),
    **{("material", "lamina", key): (_PLY, ("material", key), _in(kind, key)) for key, kind in _STIFF.items()},
    **{("material", "lamina", "strengths", key): (_PLY, ("material", key), _in("stress", key)) for key in STRENGTHS},
    ("material", "lamina", "thermal_expansion"): (_PLY, (), lambda v, w: "no thermal expansion, so no load from temperature"),
    ("material", "lamina", "strain_limits"): (_JUDGED, ("envelope", "strain_limits"), lambda v, w: "no strain limits set"),
    **{("material", "lamina", "strain_limits", key): (_JUDGED, ("envelope", "strain_limits"), _pure(f"strain limit from the strengths {key}")) for key in
       ("eps1t", "eps1c", "eps2t", "eps2c", "gamma12")},
    ("envelope", "gross_weight_N"): (_LOADS, ("envelope", "gross_weight"), _in("force", "gross weight")),
    ("envelope", "positive_load_factor"): (_LOADS, ("envelope", "positive_load_factor"), _pure("load factor up")),
    ("envelope", "negative_load_factor"): (_LOADS, ("envelope", "negative_load_factor"), _pure("load factor down")),
    ("envelope", "airspeed"): (_LOADS, ("envelope", "airspeed"), lambda v, w: f"{v} airspeeds"),
    ("envelope", "altitudes_m"): (_LOADS, ("envelope", "altitudes"), lambda v, w: "altitudes " + _each(v, *WING_UNITS[w["units"]]["altitude"])),
    **{("envelope", "speeds", key): ("Speeds", ("envelope", "speeds", key), _speed(words)) for key, words in SPEEDS.items()},
    ("envelope", "ultimate_factor"): (_JUDGED, ("envelope", "ultimate_factor"), _pure("ultimate factor")),
    ("envelope", "proof_factor"): (_JUDGED, ("envelope", "proof_factor"), _pure("proof factor")),
    ("envelope", "criterion"): (_JUDGED, ("envelope", "criterion"), lambda v, w: f"{CRITERIA.get(v, v)} criterion"),
    ("envelope", "f12_star"): (_JUDGED, ("envelope", "f12_star"), lambda v, w: "" if v is None and w["envelope"]["criterion"] != "tsai_wu" else _pure("f12*")(v, w)),
    ("envelope", "gust"): ("Gusts", ("envelope", "gust"), lambda v, w: "none set"),
    **{("envelope", "gust", f"{key}_gust_speed_m_s"): ("Gusts", ("envelope", "gust", f"{key}_gust_speed"), _speed(f"gust at {key}")) for key in ("cruise", "dive")},
    ("envelope", "gust", "lift_curve_slope_per_rad"): ("Gusts", ("envelope", "gust", "lift_curve_slope_per_rad"), _pure("lift curve slope", 1, " per radian")),
    ("envelope", "gust", "wing_area_m2"): ("Gusts", ("envelope", "gust", "wing_area"),
                                           lambda v, w: f"wing area {number(v / WING_UNITS[w['units']]['length'][0] ** 2)} {WING_UNITS[w['units']]['length'][1]}²"),
    **{("envelope", "gust", f"{at}_{way}"): ("Gusts", ("envelope", "gust", f"{at}_{way}"), _pure(f"{way} gust load factor at {at}"))
       for at in ("cruise", "dive") for way in ("positive", "negative")},
    ("envelope", "aileron"): (_AILERON, ("envelope", "aileron"), lambda v, w: "none set"),
    ("envelope", "aileron", "span_start_m"): (_AILERON, ("envelope", "aileron", "span_start"), _in("length", "starts at")),
    ("envelope", "aileron", "span_end_m"): (_AILERON, ("envelope", "aileron", "span_end"), _in("length", "ends at")),
    **{("envelope", "aileron", f"{way}_delta_{key}"): (_AILERON, ("envelope", "aileron", f"{way}_delta_{key}"), _pure(f"{words} change {way}"))
       for way in ("down", "up") for key, words in (("cl", "lift"), ("cm", "moment"))},
    ("envelope", "aileron", "roll_pull_up_fraction"): (_AILERON, ("envelope", "aileron", "roll_pull_up_fraction"),
                                                       lambda v, w: f"rolling pull-up at {number(v)} of the load factor up"),
}
# What names a value and is none: the wing's title and where a library strength was printed. No number of a run moves with them.
NAMES_ONLY = {("name",), ("material", "strength_citation"), ("material", "strength_sources")}
_LIBRARY_ONLY = {"lamina", "ply_thickness_m", "density_kg_m3", "strength_dataset"}  # what a ply named from the library brings


def _at(data: Any, path: Path) -> Any:
    for key in path:
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data


def _kept(wing: dict[str, Any], places: Iterable[Path]) -> str:
    """How a value this plan leaves alone is held: as the example wing has it, or the wing's own. A part the example has not is the wing's own."""
    same = wing["units"] == EXAMPLE["units"] and all((place[0] in wing) == (place[0] in EXAMPLE) and _at(wing, place) == _at(EXAMPLE, place) for place in places)
    return "example" if same else "before"


def _part_rows(part: str, layup: Layup, wing: dict[str, Any], before: dict[str, Any]) -> Iterator[dict[str, str]]:
    """A part's layup whole, and its core. Its material is the wing's one ply, which has its own rows."""
    name, table, was = GROUPS[part], wing[part], before.get(part) or {}
    same = all(table.get(key) == was.get(key) for key in ("half_stack", "zones"))
    yield row(_kept(wing, [(part, "half_stack"), (part, "zones")]) if same else "change", name, _layup(layup))
    core = layup.core
    held = _kept(wing, [(part, key) for key in ("core", "core_thickness", "core_density", "core_modulus", "core_shear_modulus", "core_shear_strength")])
    if layup.core_thickness_m == 0:
        yield row(held, name, "no core")
        return
    thick, dense = _in("thickness", "core")(layup.core_thickness_m, wing), _in("density", "density")(layup.core_density_kg_m3, wing)
    yield row(held, name, f"{thick} thick" + (f", {core.name}" if "core" in table else f", {dense}"))
    stiff = ["no core stiffness set"] if core is None else [
        _in("stress", f"core {words}")(value, wing) for words, value in
        (("modulus", core.modulus_Pa), ("shear modulus", core.shear_modulus_Pa), ("shear strength", core.shear_strength_Pa))]
    yield row("library" if "core" in table else held, name, ", ".join([*stiff, *([dense] if "core" in table else [])]))


def rows_of(stated: Wing, envelope: FlightEnvelope, wing: dict[str, Any], before: dict[str, Any], by_model: bool = True) -> list[dict[str, str]]:
    """Every field of the two records the runs are given, in words, with where each came from. `wing` is the file they were built from and
    `before` the file as it was before the plan."""
    out: list[dict[str, str]] = []
    material = stated.skin.material
    for part in ("skin", "spar", "spar_caps", "rib"):
        held = getattr(stated, part)
        if held is None:
            out.append(row(_kept(wing, [(part,)]), GROUPS[part], "none"))
            continue
        layup = held if isinstance(held, Layup) else held.layup
        out += _part_rows(part, layup, wing, before)
        assert layup.material == material  # one ply material for the whole wing, as the wing file has one
    fields = [(("envelope", *path), value) for path, value in run_card.fields_of(envelope)]
    fields += [(("material", *path), value) for path, value in run_card.fields_of(material)]
    for path, value in [*run_card.fields_of(stated), *fields]:
        if path in NAMES_ONLY or path[0] in ("skin", "spar", "rib") or path[:2] == ("spar_caps", "layup") or path == ("spar_caps",):
            continue  # said above, part by part
        what, place, words = WORDS.get(path) or (path[0].replace("_", " ").capitalize(), (), lambda v, w, path=path: run_card.plain_name(path[1:] or path, v))
        said = words(value, wing)
        if not said:
            continue
        here = _at(wing, place) if place else None
        library = "library" in wing["material"] and path[0] == "material" and path[1] in _LIBRARY_ONLY and "strain_limits" not in path and here is None
        places = [("geometry", "rib_spacing"), ("geometry", "ribs")] if path == ("geometry", "rib_stations_m") else [place] if place else []
        how = ("library" if library or path[1:] == ("strength_dataset",) else "software" if path[0] == "design_rules" and here is None
               else "change" if any(_at(wing, at) != _at(before, at) for at in places) else _kept(wing, places) if places else "before")
        out.append(row(how, what, said))
    if stated.rib is not None and not by_model:
        out.append(row("software", GROUPS["rib"], "judged by the design rules only, as the hand calculation puts no load on them"))
    if "library" in wing["material"]:
        out.append(row(_kept(wing, [("material",)]), _PLY, f"tested at {_tested_at(wing['material'])}"))
    return out


def _tested_at(table: dict[str, Any]) -> str:
    """The condition a library ply was tested at, in its record's own words: a run takes no other."""
    try:
        return re.split(r"\.\s", find_dataset(table["library"], table.get("dataset"))["conditions"])[0]
    except (ValueError, KeyError):
        return "a condition its record does not give"


def _software(tools: set[str]) -> Iterator[dict[str, str]]:
    if "check" in tools:
        yield row("software", "Finite element model", f"an element size of {ELEMENT_SIZE_MM:g} mm")
    yield row("software", "Support", "the wing is clamped at its root")
    yield row("software", "Air", "the standard atmosphere at each altitude")
    yield row("software", "Left out", "the wing's own weight, and any effect of temperature or moisture on the laminate")
    yield row("software", "Method", "its own numerical settings, such as how many steps it takes, are fixed and not listed here")


def _grouped(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """One row for each group and source, its values one after another."""
    out: dict[tuple[str, str], list[str]] = {}
    for r in rows:
        out.setdefault((r["how"], r["what"]), []).append(r["value"])
    return [row(how, what, ", ".join([values[0], *(_lower(v) for v in values[1:])])) for (how, what), values in out.items()]


def _lower(words: str) -> str:
    """A value after a comma: its first word small again unless it is a name or a symbol."""
    first = words.split(" ", 1)[0]
    return words[:1].lower() + words[1:] if first.isalpha() and first[1:].islower() or first == "A" else words


# the words of a held row an engineer may name it by; those of a part or of the span are in most messages and open nothing
_SUBJECTS = {"Shape": r"chord|airfoil|naca|half[\s-]+span\s+(?:of|is|=)|m\s+(?:half[\s-]+)?span|ribs?|rib\s+spacing|(?:front|rear)\s+spar\s+at", "Airfoil data": r"aerodynamic\s+cent\w+|pitching|lift\s+(?:curve\s+)?slope",
             "Flight loads": r"load\s+factors?|weight|altitudes?|(?<=\d)\s*g|ft|equivalent|airspeeds?", "Speeds": r"speeds?|stall|cruise|dive|flutter\s+(?:speed|below|above|at)|m/s|knots|kt|kts|mph|km/h",
             "Strength check": r"(?:ultimate|proof|safety)\b|factor\s+of\s+safety|criteri\w+|tsai\S*|hashin|max(?:imum)?\s+(?:stress|strain)", "Gusts": r"gusts?", "Aileron": r"ailerons?|roll\w*",
             "Ply material": r"hot|wet|dry|cold|humid\w*|moisture|temperature|°\s*[cf]|(?<=\d)\s*°\s*[cf]|material|carbon|glass|alumin\w+|[bt]-basis|allowables?|strengths?|im\d\S*|t\d{3}\S*|as4\S*|ply\s+thickness|density",
             "Ribs": r"ribs?", "Skins": r"core|foam|honeycomb"}


def _opened(message: Message, rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """The rows held as on the example wing, which the card folds, but those the message names in words the run took nothing from: what the run has
    in their place is to be seen beside them. A row left folded says nothing of the message."""
    left = message.left()
    named = {what for what, words in _SUBJECTS.items() if re.search(rf"(?<![a-z])(?:{words})(?![a-z])", left)}
    return [{**r, "how": "before"} if r["how"] == "example" and r["what"] in named else r for r in rows]


def of(sentence: str, wing: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    """The card of a wing's plan: the message in pieces and the values. A plan that runs nothing lists its own steps and what they change."""
    message = Message(sentence)
    rows = list(_step_rows(message, steps, wing))
    after = planner_kinds.changed_wing(wing, steps) or wing
    tools = {str(s.get("tool")) for s in steps} & set(planner_kinds.WING_RUNS)
    try:
        stated, envelope = wing_from_dict(after)
    except planner_kinds.REFUSALS as exc:  # a wing no run takes: the run stops at its step with the same reason
        rows.append(row("before", "This wing", f"cannot be run as it is: {exc}"))
    else:
        held = _opened(message, _grouped(rows_of(stated, envelope, after, wing, "check" in tools)))
        rows += held if tools else [r for r in held if r["how"] == "change"]
        rows += _software(tools) if tools else []
    return {"message": message.pieces(), "uses": run_card.in_order(rows)}
