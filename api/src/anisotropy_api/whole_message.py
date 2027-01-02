"""A plan held to its whole message (ADR-0237 amendment 9): the words that keep something as it is, the thing a distance is measured from, and every number.
Code compares the message with the plan, so what no step read is asked about or said on the card, and is never left out without a word.

- `keeps`: what the words keep ("same ply thickness", "leave the layup alone", "don't move the hole"). `broken` finds one the plan changes all the same.
- `measured_from`, `an_edge`, `a_middle`: what a distance to the damage is told from. Only an end or an edge of the part is one the page can measure from; a rivet
  row or a stiffener is asked about, whatever edge a step names for it.
- `unused`: the numbers the message writes that the plan states nowhere."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Iterable

from . import account, size_changes
from .planner import change_words
from .proposals import _plain
from .setup_tools import LAYUP_WRITTEN

# ------------------------------------------------------------------------------------------------- what the words keep
_WALL = r"(?:total|overall|laminate|wall|panel|skin|plate|sheet|part|whole)"
_OTHER = r"(?:adhesive|bond\w*|glue\w*|film|patch\w*|repair\w*|step\w*|cover\w*)"
_NOW = r"(?:current|present|existing|original|old|today's|same)"
ATTRIBUTES: dict[str, re.Pattern[str]] = {
    "ply thickness": re.compile(r"\bply\s+thick\w*|\bthick\w*\s+of\s+(?:each|every|one|a|the)\s+pl(?:y|ies)\b|\bpl(?:y|ies)\s+(?:\w+\s+){0,3}thick\w*|\bhow\s+thick\s+(?:the|each|every|a)\s+pl(?:y|ies)\b|(?<!\w)(?<!adhesive )(?<!patch )(?<!step )(?<!film )(?<!repair )(?<!line )(?<!bond )thick(?:ness)?\b"),
    "wall thickness": re.compile(rf"\b{_WALL}(?:'s)?\s+thick\w*|\bthick\w*\s+of\s+(?:the\s+|its\s+)?{_WALL}\b|\bhow\s+thick\s+(?:the\s+)?(?:{_WALL}|it)\b"),
    "layup": re.compile(r"\blay-?\s?ups?\b|\bstack(?:ing)?\b(?:\s+sequence)?|\b(?:ply\s+)?(?:angles?|orientations?|directions?)\b|\bsequence\b"),
    "number of plies": re.compile(r"\bnumber\s+of\s+(?:plies|layers)\b|\bply\s+count\b|\bcount\s+of\s+(?:plies|layers)\b"),
    "material": re.compile(r"\bmaterials?\b|\bprepregs?\b"),
    "damage's place": re.compile(r"\b(?:place|position|location|spot|centre|center|middle)\b|\bwhere\s+it\s+(?:is|was)\b"),
    "damage's width": re.compile(r"\b(?:wide|width|diameter|size)\b(?!\s+of\s+the\s+(?:patch|repair|steps?))"),
    "damage's depth": re.compile(r"\b(?:deep|depth)\b"),
    "patch": re.compile(r"\b(?:patch|repair)\b"),
    "number of steps": re.compile(r"\bsteps?\b"),
    "adhesive": re.compile(r"\badhesives?\b|\bglues?\b"),
    "loads": re.compile(r"\bloads?\b|\bforces?\b"),
    "supports": re.compile(r"\bsupports?\b|\bclamp\w*\b|\bboundary\s+conditions?\b"),
}
_NOT = r"(?<!not )(?<!n't )(?<!never )(?<!cannot )(?<!no need to )"
_AS_IS = (r"(?:unchanged|untouched|unaltered|the\s+same|as\s+(?:before|now|is|are|was|(?:it|they)\s+(?:is|are|was|were)(?:\s+(?:now|before))?|(?:it|they|we)\s+(?:have|has|had)\s+(?:it|them))|"
          r"(?:it|they)\s+(?:is|are|was|were|has|have)(?:\s+now)?|alone|put|where\s+(?:it|they)\s+(?:is|are|was|were)|like\s+(?:it|they)\s+(?:is|are)|the\s+way\s+(?:it|they)\s+(?:is|are|was|were))")
_ACT = r"(?:change|make|switch|swap|use|set|add|move|turn|replace|cut|put|widen|shift|take|go|try|work|tell|solve|run|enlarge|deepen|open)"
_END = rf"(?=[.;!?](?!\d)|\s+but\b|\s+except\b|,?\s+(?:and|then)\s+(?:then\s+)?{_ACT}\b|,\s*(?:\w+\s+)?{_ACT}\b|\s+(?:when|while|if|after|before)\s+(?:you|we|i|the)\b|\s+as\s+(?:you|we|i)\b|$)"
_KEEP = re.compile(rf"{_NOT}\b(?:keep(?:ing)?|retain(?:ing)?|maintain(?:ing)?|preserv(?:e|ing)|stick(?:ing)?\s+(?:with|to)|(?:don't|do\s+not|without|never|not)\s+(?:chang|touch|alter|mov|affect)(?:e|ing)?|(?:no|without\s+(?:a|any))\s+changes?\s+(?:to|in|of)|"
                   rf"(?:don't|do\s+not|without)\s+(?:want\s+to\s+)?chang(?:e|ing))\s+(?P<scope>.+?){_END}")
_LEAVE = re.compile(rf"{_NOT}\b(?:leave|leaving|hold(?:ing)?|let(?:ting)?)\s+(?P<scope>(?:(?![.;!?]).){{1,80}}?)\s+(?:{_AS_IS}|at\s+(?:its|their|the)\s+{_NOW}\b)")
_STAYS = re.compile(rf"\b(?:stays?|staying|remains?|remaining|kept|to\s+(?:stay|be\s+kept)|(?:is|are|was|were)\s+(?:still\s+)?(?:kept|to\s+stay))(?:\s+{_AS_IS})?\b|\b(?:unchanged|untouched|unaltered)\b|\b(?:doesn't|don't|does\s+not|do\s+not|hasn't|has\s+not|should\s+not|shouldn't|must\s+not|mustn't)\s+(?:change|move)\w*\b|\b(?:is|are)\s+(?:still\s+)?(?:the\s+same|as\s+(?:before|now|(?:it|they)\s+(?:was|were)))\b|\bthe\s+same\b(?=\s*(?:[.,;!?]|$|as\s+(?:before|now|it|they)))")
_SAME = re.compile(r"(?<!not )(?<!not the )(?<!n't )(?<!n't the )\b(?:the\s+)?same\s+(?P<scope>(?:(?!(?:and|but|in|of|as|for|with|to|on|at|by|if|when)\b)[\w'-]+\s*){1,4})|\b(?:at|in|with|to|on)\s+(?:its|their|the)\s+(?:current|present|existing|original|old)\s+(?P<scope2>(?:(?!(?:and|but|in|of|as|for|with|to|on|at|by|if|when)\b)[\w'-]+\s*){1,3})")
_AS_THICK = re.compile(r"(?<!half )(?<!twice )(?<!times )(?<!again )(?<!third )(?<!quarter )(?<!double )(?<!not )\b(?:just\s+)?as\s+(?P<what>thick|wide|deep)\s+as\s+(?:now|before|(?:it|they|the\s+(?:old|current|present)\s+\w+)\b)|\bno\s+(?P<none>thicker|wider|deeper)\s+(?:or|nor|and\s+no)\s+(?:thinner|narrower|shallower)\b|\bneither\s+(?P<neither>thicker|wider|deeper)\b")


def _named(scope: str) -> dict[str, re.Match[str]]:
    """What the words of one scope name, "thickness" as the wall's where the words say so."""
    found = {what: m for what, pattern in ATTRIBUTES.items() if (m := pattern.search(scope)) is not None}
    if "wall thickness" in found and not re.search(r"\bpl(?:y|ies)\b", scope):
        found.pop("ply thickness", None)
    if "patch" in found and ({"number of steps", "adhesive"} & set(found) or re.search(r"\b(?:patch|repair)(?:'s)?\s+(?:width|size|diameter|steps?|adhesive)\b|\b(?:of|in)\s+(?:the|its)\s+(?:patch|repair)\b", scope)):
        found.pop("damage's width", None)
        if "number of steps" in found or "adhesive" in found:
            found.pop("patch")
    if re.search(rf"\b{_OTHER}(?:'s)?\s+thick\w*", scope):
        found.pop("ply thickness", None)
    if "layup" in found and re.search(r"\b(?:load|force|pull)\w*\s+direction|\bdirection\s+of\s+the\s+(?:load|pull|force)", scope):
        found.pop("layup")
    return found


def keeps(text: str) -> set[str]:
    """What the words (plain text) keep as it is."""
    kept: set[str] = set()
    for pattern in (_KEEP, _LEAVE):
        for m in pattern.finditer(text):
            if re.search(r"\b(?:at|to|under|below|above|within|between)\s+(?:about\s+)?\.?\d", m.group(0)):
                continue  # "keep the ply thickness at 0.2 mm" gives a value, which a step reads
            kept |= set(_named(m["scope"]))
            if re.fullmatch(r"(?:it|(?:the|that)\s+(?:hole|damage|dent|crack))", m["scope"].strip()) and re.search(r"where\s+it\s+(?:is|was)$", m.group(0)):
                kept.add("damage's place")
    for m in _STAYS.finditer(text):  # of the words before it, back to the last break, the nearest things named: those joined to it by "and"
        before = re.split(rf"[;!?]|\.(?!\d)|,\s*(?!\s*(?:and\s+)?(?:the|its)\b)|\bbut\b|\bto\s+\S+|\b(?:with|while)\s+(?=(?:the|its|their|every|each)\s+(?:(?!\band\b)[\w'-]+\s+){{1,5}}$)|\b{_ACT}\b", text[:m.start()])[-1]
        kept |= set(_named(before[-70:]))
    for m in _SAME.finditer(text):
        scope = m["scope"] or m["scope2"]
        kept |= {what for what, found in _named(scope).items() if what not in ("loads", "supports", "patch", "number of steps", "adhesive")}
    for m in _AS_THICK.finditer(text):
        what = m["what"] or m["none"] or m["neither"]
        kept.add("ply thickness" if what.startswith("thick") else "damage's width" if what.startswith("wide") else "damage's depth")
    return kept


def _plies(setup: dict[str, Any], wall: str) -> list[dict[str, Any]]:
    return next((r.get("plies") or [] for r in setup.get("regions") or [] if isinstance(r, dict) and wall in (r.get("walls") or [])), [])


def _mm(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".") + " mm"


def _value(what: str, setup: dict[str, Any], wall: str, damaged: dict[str, Any] | None) -> tuple[Any, str]:
    """What the setup and the damage hold of one thing words keep, and its words; None where they hold none."""
    plies = _plies(setup, wall)
    damage, patch = (damaged or {}).get("damage") or {}, (damaged or {}).get("patch") or {}
    if what == "ply thickness":
        sizes = sorted({round(float(p.get("thickness_mm") or 0), 6) for p in plies})
        return sizes or None, " and ".join(_mm(t) for t in sizes)
    if what == "wall thickness":
        total = round(sum(float(p.get("thickness_mm") or 0) for p in plies), 5)
        return total or None, _mm(total)
    if what == "layup":
        angles = [float(p.get("angle_degrees") or 0) for p in plies]
        return angles or None, f"[{'/'.join(f'{a:g}' for a in angles)}]"
    if what == "number of plies":
        return len(plies) or None, str(len(plies))
    if what == "material":
        names = sorted({str(p.get("material")) for p in plies})
        return names or None, " and ".join(names)
    if what == "damage's place":
        at = damage.get("at_mm")
        return (None, "") if at is None else ([round(float(v), 3) for v in at], ", ".join(f"{axis} = {float(v):.1f}" for axis, v in zip("xyz", at, strict=True)) + " mm")
    if what == "damage's width":
        size = damage.get("diameter_mm")
        return (None, "") if size is None else (round(float(size), 3), _mm(float(size)))
    if what == "damage's depth":
        depth = damage.get("depth")
        # how deep, not from which side: damage found on the other face at the same depth keeps its depth
        deep = depth if not isinstance(depth, dict) else {k: v for k, v in depth.items() if k != "from"}
        return deep, "right through" if depth == "through" else f"{(depth or {}).get('plies')} plies"
    if what == "number of steps":
        return patch.get("steps"), str(patch.get("steps"))
    if what in ("patch", "adhesive"):
        held = patch if what == "patch" else patch.get("adhesive")
        return held or None, ""
    held = setup.get("loads" if what == "loads" else "supports")
    return ([{k: v for k, v in one.items() if k != "id"} for one in held] if held else None), ""


def _written_or_repeated(sentence: str, old: list[float], new: list[float]) -> bool:
    """Whether the new layup is the one the words write between brackets, or the old one repeated as they say ("the same sequence repeated, [45/-45/0/90]4s")."""
    from . import part_planner
    if any(part_planner.read_layup(m.group(0)) == new for m in LAYUP_WRITTEN.finditer(_plain(sentence))):
        return True
    return new in (old * 2, old + old[::-1]) and re.search(r"\b(?:repeat\w*|twice|doubl\w*|two\s+(?:sets|stacks))\b", _plain(sentence)) is not None


def broken(sentence: str, wall: str, before: dict[str, Any], after: dict[str, Any], damaged: dict[str, Any] | None, request: dict[str, Any] | None) -> str | None:
    """What the words keep and the plan changes all the same; None where it changes none. What an answer or a change of the plan names again is the engineer's
    own newer word, and stands."""
    change = _plain(change_words())
    lost = []
    for what in sorted(keeps(_plain(sentence))):
        old, was = _value(what, before, wall, damaged)
        new, now = _value(what, after, wall, request if request is not None else damaged)
        if what == "patch" and old is not None:  # the values it had, whatever else is stated beside them
            new = {k: (new or {}).get(k) for k in old}
        if old is None or old == new or new is None:
            continue
        if what == "layup" and _written_or_repeated(sentence, old, new):
            continue
        if what in ("wall thickness", "layup") and isinstance(new, (int, float)) and abs(new - old) < 1e-3:
            continue
        if change and (ATTRIBUTES[what].search(change) and what not in keeps(change) or re.search(r"\b(?:library|new)\b", change) or now and now.split(" ")[0] in change.split()):
            continue
        lost.append(f"the {what}" + (f" from {was} to {now}" if was and now else ""))
    if not lost:
        return None
    return " and ".join(lost)


_TWO_SIZES = re.compile(r"(?<![\w.])(?P<a>\d+(?:\.\d+)?|\.\d+)\s*-?\s*(?P<u>mm|cm|in(?:ch(?:es)?)?|\")\s*[,(/=]?\s*(?:(?:or|which\s+is|that\s+is|i\.?e\.?|about|=|is)\s+)?(?P<b>\d+(?:\.\d+)?|\.\d+)\s*-?\s*(?P<v>mm|cm|in(?:ch(?:es)?)?|\")(?![a-z])")


def two_sizes(sentence: str, left: list[str]) -> tuple[str | None, set[str]]:
    """The question for one size the message writes twice, in two units, where the two are not the same size and the plan uses one: "1.25 in (38 mm)". `left`: the
    numbers no step uses, as `unused` gives them. Then those of them that only say the other again, rounded: "1.25 in (32 mm)"."""
    def unit(u: str) -> str:
        return "in" if u.startswith("in") or u == '"' else u
    again: set[str] = set()
    for m in _TWO_SIZES.finditer(size_changes.in_digits(_plain(sentence))):
        one, two = (m["a"], unit(m["u"])), (m["b"], unit(m["v"]))
        if one[1] == two[1] or not {f"{n} {u}" for n, u in (one, two)} & set(left):
            continue
        first, second = (Decimal(n) * account.LENGTH_MM[u] for n, u in (one, two))
        if abs(first - second) <= Decimal("0.02") * max(first, second):
            again |= {f"{n} {u}" for n, u in (one, two)}
            continue
        other = first if two[1] == "mm" else first / account.LENGTH_MM[two[1]]
        return (f"Your message gives {one[0]} {one[1]} and {two[0]} {two[1]} for one size, and they differ: {one[0]} {one[1]} is {float(other):.4g} {two[1]}. "
                "Which one is right?"), again
    return None, again


# ------------------------------------------------------------------------------------------------- what a distance is told from
_EDGE = re.compile(r"\b(?:ends?|edges?|sides?|borders?|bound\w+|rims?|root|tip|left|right|top|bottom|clamp\w*|fixed|held|built[\s-]?in|grips?|gripped|support\w*|load\w*|pulled|free|corners?)\b|\b[xyz]\s*=")
_NOT_EDGE = re.compile(r"\b(?:rivet\w*|fasten\w*|bolts?|bolted|screws?|stringers?|stiffen\w*|ribs?|frames?|spars?|doublers?|welds?|seams?|joints?|lugs?|holes?|patch|repair|cracks?|notch\w*|cut[\s-]?outs?|windows?|"
                       r"doors?|hatch\w*|brackets?|sensors?|ga(?:u)?ges?|labels?|marks?|lines?|rows?|corners?|middle|cent(?:re|er)|inserts?|ply|drops?|hinges?|flanges?|joggles?|splices?|where)\b")
_DISTANCE = re.compile(r"(?<![\w.])(?P<n>\d+(?:\.\d+)?|\.\d+)\s*-?(?P<u>mm|cm|m|inch(?:es)?|in|millimet(?:re|er)s?)\.?(?![a-z])\s*(?:in\s+)?(?:(?:away|up|down|along|across|inboard|over|closer|nearer|further|farther|back|out)\s+)*(?:from|off|to|towards?)(?:\s+|$)")
_PHRASE_END = re.compile(r"[,;:?!]|\.(?!\d)|\band\b(?=\s+(?:is|has|it|the\s+(?:patch|hole|damage)|(?:an?\s+|about\s+)?\d))|(?<![\w.=])(?<!= )\d|\b(?:is|was|goes|with|what|how|so|then|but|now|still)\b")


def measured_from(text: str) -> list[tuple[Decimal, str, str]]:
    """Every distance the text writes, with the words for what it is measured from."""
    found = []
    for m in _DISTANCE.finditer(text):
        rest = text[m.end():]
        stop = _PHRASE_END.search(rest)
        found.append((Decimal(m["n"]), m["u"], rest[: stop.start() if stop else len(rest)].strip()))
    return found


def without_distances(text: str) -> str:
    """The text without its distances and what each is measured from: "30 mm from the lower side" says a place, not the side the damage is on."""
    while (m := _DISTANCE.search(text)) is not None:
        rest = text[m.end():]
        stop = _PHRASE_END.search(rest)
        text = f"{text[:m.start()]} ; {rest[stop.start():] if stop else ''}"
    return text


def an_edge(words: str) -> bool:
    """Whether the words name an end or an edge of the part, and nothing on it: "the clamped end", not "the edge of the doubler"."""
    return _EDGE.search(words) is not None and _NOT_EDGE.search(words) is None


_MIDDLE = re.compile(r"\b(?:middle|cent(?:re|er)(?:d|red|ed)?|mid[\s-]*(?:span|point|panel|dle))\b")
_OFF_MIDDLE = re.compile(r"\b(?:off[\s-]*|not\s+(?:quite\s+)?(?:at\s+|in\s+)?(?:the\s+)?|(?:above|below|beside|left\s+of|right\s+of|outboard\s+of|inboard\s+of|past|beyond|short\s+of|away\s+from|from)\s+(?:the\s+)?)(?:middle|cent(?:re|er))|\bbetween\b|\bhalf\s*way\b|\bmidway\b")
_OF = re.compile(r"(?:middle|cent(?:re|er)|mid[\s-]*(?:span|point|dle))\s+of\s+(?P<of>[^,;:?!]*)")
_ITS_PART = re.compile(r"\b(?:ends?|edges?|sides?|half|halves|quarter|corners?|bays?|third|gap|section|region|zone)\b")


def a_middle(words: str) -> bool:
    """Whether the words for the damage's place are the middle of the wall itself: not beside it, between two things, nor the middle of something on the wall."""
    of = _OF.search(words)
    return (_MIDDLE.search(words) is not None and _OFF_MIDDLE.search(words) is None
            and not (of is not None and (_NOT_EDGE.search(of["of"]) or _ITS_PART.search(of["of"]))))


# ------------------------------------------------------------------------------------------------- every number
_LENGTHS = ("mm", "cm", "m", "in")
_DROPPED = re.compile(r"\b(?:ignore|nothing|drop|forget|leave\s+(?:it|them|that)\s+out|skip|does(?:n't| not)\s+matter|not\s+(?:needed|relevant)|disregard|mistake|typo)\b")


def _held_values(value: Any) -> Iterable[Decimal]:
    if isinstance(value, dict):
        for inner in value.values():
            yield from _held_values(inner)
    elif isinstance(value, (list, tuple)):
        for inner in value:
            yield from _held_values(inner)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        yield abs(Decimal(repr(value)))


def unused(sentence: str, quote: str, unread: list[str], steps: list[dict[str, Any]], held: Any, used: Iterable[Decimal], lengths: list[Decimal],
           sizes: Iterable[Decimal] = ()) -> tuple[list[str], list[str]]:
    """The numbers of the message no step states, as written: those to ask about (a length, a count of plies or steps, or a bare number among the damage's own words), and those
    only to be said on the card, such as a load a question names. `held`: what the page held of the damage, whose values the words may name; `sizes`: the thicknesses its walls and plies have; `used`: the numbers a
    change of a size was worked out with. A layup in brackets is a layup step's own to answer for, and a 0 or a 1 with no unit counts nothing."""
    change = _plain(change_words())
    if change and _DROPPED.search(change):
        return [], []
    text = size_changes.in_digits(_plain(sentence))
    text = re.sub(r"(?<![\w.])(\d+(?:\.\d+)?)(?=\s*(?:by|x)\s*\d+(?:\.\d+)?\s*(mm|cm|m|in|inch(?:es)?)\b)", r"\1 \2", text)  # "200 by 80 mm": both in mm
    spans = [*unread, *re.findall(r"\[[^\[\]]*\]\s*_?\w*", text)]
    values = [*account.step_values(steps), *_held_values(held), *used]
    own = size_changes.in_digits(_plain(quote))
    ask, say = [], []
    for shown in account.not_placed(text, spans, lengths, values):
        number, _, unit = shown.partition(" ")
        if shown.startswith("[") or not unit and not number.endswith("%") and Decimal(number) in (0, 1):
            continue
        if unit in _LENGTHS and any(round(size / account.LENGTH_MM[unit], max(1, -Decimal(number).as_tuple().exponent)) == Decimal(number) for size in sizes):
            continue  # a thickness the part has, as the engineer rounds it
        if re.search(rf"\b(?:factor|margin|safety)\b[^.;,]{{0,25}}(?<![\w.]){re.escape(number)}(?![\w.]*\d)", text):
            say.append(shown)
            continue
        in_own = re.search(rf"(?<![\w.]){re.escape(number)}(?![\w.]*\d)", own) is not None
        length = unit in _LENGTHS and re.search(rf"\b(?:drop\w*|fell|fall\w*|height|heights)\b[^.;,]{{0,25}}(?<![\w.]){re.escape(number)}(?![\w.]*\d)", text) is None  # how it was hit is no size
        counted = re.search(rf"(?<![\w.]){re.escape(number)}\s+(?:\w+\s+)?(?:plies|ply|layers?|steps?)\b", text) is not None
        old = change and re.search(rf"(?<![\w.]){re.escape(number)}(?![\w.]*\d)", size_changes.in_digits(change)) is None  # of the words a change or an answer came after
        (ask if not old and (length or in_own and (not unit or counted)) else say).append(shown)
    return ask, say
