"""The places an engineer clicked on a part, held to the part and to the plan (ADR-0255).

The page sends each place clicked on the model with the message: a wall, or an edge, a hole or a corner of one, by its number in the
part map and by its size and position (`PartPick`). Three things are done with them here, all by code:

- `found`: each click is matched to the map it was sent with, or to the map the page holds later, by its kind, size and position. A
  number alone is never taken: walls are numbered by their area, so a wall changes its number when a size changes. A click that no
  longer matches one place is asked again.
- `settled`: the words that point at a click ("this edge", "these holes", "here", "pull with 2 kN") are written out as the place they
  mean ("edge E3 of W1") before any model reads the sentence, so every later reader finds the place in the words. The first words that
  point take the first click, and so on; words that could mean more than one click, or none, are asked back with no model asked.
- `reasons`: a plan's step whose own words name a clicked place goes on that place and no other, and a step whose words name no place
  goes on the places clicked. A plan that does not is not kept, and the engineer is asked.

Nothing here computes a result (ADR-0001): every size and position is the part map's.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from typing import Any

SAME_MM = 0.01  # a click and a place of the map are the same place when their positions are this close, in mm
SAME_SHARE = 1e-6  # and their sizes this close, as a share of the size (never closer than SAME_MM)
ALIGNED = math.cos(math.radians(1.0))  # an edge's outward way is an axis's when it lies within a degree of it

# The end of every question asked about the places clicked: the page reads it to take the next clicks in place of the ones before
# (`CLICK_AGAIN` of `lib/part-clicks.ts`, held the same by `tests/part-clicks.test.ts`).
CLICK_AGAIN = "on the model, then send your answer."


@dataclass(frozen=True)
class Click:
    """One place clicked, as the part map has it: its words, its key in the map and the point it stands for, when it stands for one."""

    kind: str  # wall, edge, hole or corner
    wall: str
    id: str | None
    words: str  # as the sentence names it: "edge E3 of W1", "hole H2 of W1", "wall W2", "the corner of W1 at the point x = ..."
    about: str  # the same with its size and position, for the engineer and the model
    size: float
    centre: tuple[float, float, float]
    point: tuple[float, float, float] | None = None  # a corner's own, or where a face was clicked

    @property
    def key(self) -> tuple[str, str]:
        return self.wall, self.id or ""


class ClickLost(ValueError):
    """A place clicked that is not one place of the part as it is now: the question that asks for it again."""


# ------------------------------------------------------------------------------------------------ the click on the map

def _vec(value: Any) -> tuple[float, float, float] | None:
    if (not isinstance(value, (list, tuple)) or len(value) != 3
            or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value)):
        return None
    return float(value[0]), float(value[1]), float(value[2])


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _short(value: float, digits: int = 3) -> str:
    text = f"{value:.{digits}f}"
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return "0" if text in ("-0", "") else text


def _at(point: tuple[float, float, float], digits: int = 3) -> str:
    """A point as a sentence writes one, each coordinate with its unit, so the planner's own readers take it from the words."""
    return ", ".join(f"{axis} = {_short(value, digits)} mm" for axis, value in zip("xyz", point, strict=True))


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _hole_size(hole: dict[str, Any]) -> float | None:
    across = _number(hole.get("diameter_mm"))
    if across is not None:
        return across
    sizes = [v for v in map(_number, hole.get("size_mm") or []) if v is not None] if isinstance(hole.get("size_mm"), list) else []
    return max(sizes) if sizes else None


def corners_of(wall: dict[str, Any]) -> list[tuple[str, tuple[float, float, float]]]:
    """The corners of a wall's outline: the two edges that meet, as the page names them, and the point, from the outline's pieces."""
    ends: list[tuple[str, tuple[float, float, float]]] = []
    for loop in _dicts(wall.get("loops")):
        if loop.get("is") != "outline":
            continue
        for piece in _dicts(loop.get("pieces")):
            points = piece.get("points_mm") if isinstance(piece.get("points_mm"), list) else []
            for point in (piece.get("from_mm") or (points[0] if points else None), piece.get("to_mm") or (points[-1] if points else None)):
                if isinstance(piece.get("edge"), str) and _vec(point) is not None:
                    ends.append((piece["edge"], _vec(point)))
    return ends


def places(part_map: dict[str, Any]) -> list[dict[str, Any]]:
    """Every wall, edge and hole of a map as a click of it is written (`PartPick`): its kind, wall, id, size and position. A place the
    map gives no size or position is left out, and so cannot be clicked."""
    out = []
    for wall in _dicts(part_map.get("walls")):
        ident = wall.get("id")
        rows = [("wall", None, _number(wall.get("area_mm2")), wall.get("centre_mm"))]
        rows += [("edge", e.get("id"), _number(e.get("length_mm")), e.get("centre_mm")) for e in _dicts(wall.get("edges"))]
        rows += [("hole", h.get("id"), _hole_size(h), h.get("centre_mm")) for h in _dicts(wall.get("holes"))]
        out += [{"is": kind, "wall": ident, "id": own, "size": size, "centre_mm": list(_vec(centre))}
                for kind, own, size, centre in rows if size is not None and _vec(centre) is not None]
    return out


def _same(pick: dict[str, Any], place: dict[str, Any]) -> bool:
    return (abs(pick["size"] - place["size"]) <= max(SAME_MM, SAME_SHARE * abs(place["size"]))
            and math.dist(pick["centre_mm"], place["centre_mm"]) <= SAME_MM)


def _name(pick: dict[str, Any]) -> str:
    return {"wall": f"wall {pick['wall']}", "edge": f"edge {pick['id']} of {pick['wall']}", "hole": f"hole {pick['id']} of {pick['wall']}",
            "corner": f"the corner of {pick['wall']} where {str(pick['id']).replace('/', ' meets ')}"}[pick["is"]]


def _click(place: dict[str, Any], point: tuple[float, float, float] | None) -> Click:
    kind, centre = place["is"], tuple(place["centre_mm"])
    words = _name(place)
    where = f"its middle at ({', '.join(_short(v, 1) for v in centre)}) mm"
    about = {"wall": f"{words}, {_short(place['size'], 0)} mm² in area, {where}", "edge": f"{words}, {_short(place['size'], 1)} mm long, {where}",
             "hole": f"{words}, {_short(place['size'], 1)} mm across, {where}", "corner": words}[kind]
    if kind == "wall" and point is not None:
        about += f", clicked at ({', '.join(_short(v, 1) for v in point)}) mm"
    if kind == "corner":
        words = f"the corner of {place['wall']} at the point {_at(centre)}"
    return Click(kind, place["wall"], place["id"], words, about, place["size"], centre, centre if kind == "corner" else point)


def found(picks: list[dict[str, Any]], part_map: dict[str, Any]) -> list[Click]:
    """Each place clicked, on this map, in the order clicked and once each. The place of that number stands when its size and position
    are the click's. When they are not, one other wall's place of the same own number, size and position is it (walls are numbered by
    their area, so a changed size renumbers them). Anything else raises `ClickLost`: a place that moved, went, or changed its own
    number among its wall's edges or holes is never guessed at."""
    every = places(part_map)
    walls = {w.get("id"): w for w in _dicts(part_map.get("walls"))}
    out: list[Click] = []
    for pick in picks:
        at = _vec(pick.get("at_mm"))
        if pick["is"] == "corner":
            click = _corner(pick, walls)
        else:
            alike = [p for p in every if p["is"] == pick["is"] and _same(pick, p)]
            own = [p for p in alike if p["wall"] == pick["wall"] and p["id"] == pick["id"]]
            moved = own or [p for p in alike if p["id"] == pick["id"]]
            if len(moved) != 1:
                raise ClickLost(f"The part changed since you clicked {_name(pick)}, and that place cannot be told for certain. "
                                f"Click the place you mean {CLICK_AGAIN}")
            click = _click(moved[0], None if at is None or pick["is"] != "wall" else at)
        if not any((c.kind, c.key) == (click.kind, click.key) and _one_spot(c, click) for c in out):
            out.append(click)
    return out


def _one_spot(a: Click, b: Click) -> bool:
    return a.point is None or b.point is None or math.dist(a.point, b.point) <= 0.1


def _faces_once(clicks: list[Click]) -> list[Click]:
    """The clicks with each face once, where it was clicked last: for words that mean faces, and not spots on them."""
    return [c for n, c in enumerate(clicks) if c.kind != "wall" or not any(o.kind == "wall" and o.key == c.key for o in clicks[n + 1:])]


def _corner(pick: dict[str, Any], walls: dict[Any, dict[str, Any]]) -> Click:
    """A corner by the two edges that meet at its point: the map holds it where both edges end there. Its angle is the drawing's, which
    the map does not hold, so its point is what is matched."""
    edges = set(str(pick["id"]).split("/"))
    for ident, wall in sorted(walls.items(), key=lambda item: item[0] != pick["wall"]):
        there = {edge for edge, point in corners_of(wall) if math.dist(point, pick["centre_mm"]) <= SAME_MM}
        if edges <= there:
            return _click({**pick, "wall": ident}, None)
    raise ClickLost(f"The part changed since you clicked {_name(pick)}, and that place cannot be told for certain. "
                    f"Click the place you mean {CLICK_AGAIN}")


# ------------------------------------------------------------------------------------------------ the words that point at a click

ANY = frozenset({"wall", "edge", "hole", "corner"})
_NOUNS: tuple[tuple[str, frozenset[str]], ...] = (
    (r"edge|border|line|curve", frozenset({"edge"})), (r"end|side", frozenset({"edge", "wall"})), (r"rim", frozenset({"edge", "hole"})),
    (r"hole|bore|cut-?out|opening|slot", frozenset({"hole"})), (r"corner", frozenset({"corner"})),
    (r"face|wall|surface|web|flange|skin|cap|leg|rib|spar|sheet|panel|plate|stiffener|stringer|area|region", frozenset({"wall"})),
    (r"point|spot|place|location|position", ANY), (r"one", ANY))
_WHOLE = re.compile(r"web|flange|skin|cap|leg|rib|spar|sheet|panel|plate|stiffener|stringer|area|region|line|curve|point|spot|place|location|"
                    r"position|one|end|side|surface")  # words that may name something else than a place clicked: read so only beside a click of theirs
_NOUN = "|".join(words for words, _ in _NOUNS)
_COUNTS = {"both": 2, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6}
_COUNT = r"(?P<count>two|three|four|five|six|[2-6](?!\s*(?:mm|cm|m|in|\.)\b))"
_LONG = r"(?P<long>\d+(?:\.\d+)?)\s*-?\s*(?P<unit>mm|cm|m|in|inch(?:es)?)(?:\s+(?:long|wide|diameter))?"
_MOD = (r"(?:short|long|left|right|top|bottom|upper|lower|outer|inner|free|straight|curved|round|circular|small|large|big|front|back|rear|whole|entire|"
        r"selected|clicked|picked|highlighted|marked|tagged|chosen|flat|vertical|horizontal|bolt|loaded)")
_CHOSEN = r"(?:selected|clicked|picked|highlighted|marked|tagged|chosen)"
_VERB = r"(?:hold|clamp|fix|pull|push|load|pin|press|support|restrain|grip|stretch|compress)"
# "the edge" alone means the click; "the edge at x = 0", "the hole in the web", "the edge E2" say which one they mean
_SAYS_WHICH = (r"(?!\s+(?:at|of|on|nearest|closest|opposite|where|that|which|near|facing|between|from|meeting|next|holding|[ehw]\d|"
               r"with(?!\s+[\d.])|in(?!\s+(?:[-+]?[xyz]\b|tension|compression|place))|along\s+(?:the|[xyz]\s*=)))(?!\s+[a-z]+s?\s+(?:edge|end|side|hole)s?\b)")
_ORDER = r"(?P<ord>first|second|third|fourth|fifth|last|1st|2nd|3rd|4th|5th|former|latter)"
_I_CLICKED = r"(?:(?:(?:that|which)\s+)?(?:I(?:\s+have|['’]ve)?\s+)(?:just\s+)?(?:clicked|picked|selected|tagged|marked|chose)(?:\s+on)?|clicked|picked|selected|tagged)"
# "the first" alone is a click only where its words end there: "hold the first and pull the second", never "the first ply" or "the first mode"
_ENDS = r"\s*(?:$|[.,;:!?)]|(?:and|or|with|by|along|while|is|gets|takes|has|then|fixed|clamped|pinned|held|down|up|outward|inward|using|still|too|only|alone|was|were|should|must|as|I)\b)"
_OF_CLICKS = (rf"(?:\s+of\s+(?:them|these|those|(?:the|my|these|those)\s+(?:{_COUNT.replace('count', 'c9')}\s+)?(?:(?:clicks|tags|picks|ones)\b|(?:{_NOUN})s\b(?=\s+{_I_CLICKED})|"
              rf"{_I_CLICKED.replace('(?:', '(?:', 1)}))(?:\s+{_I_CLICKED})?)")
_POINTS = re.compile(
    rf"(?<![\w-])(?:"
    rf"(?P<same>(?:the|this|that)\s+same\s+(?P<n0>{_NOUN})(?P<p0>e?s)?)\b|"
    rf"(?P<other>the\s+other\s+(?:{_COUNT.replace('count', 'c1')}\s+)?(?P<n1>{_NOUN})(?P<p1>e?s)?|the\s+other(?={_ENDS}))\b|"
    rf"(?P<nth>(?:the|my)\s+(?:{_ORDER}\s+(?:{_CHOSEN}\s+)?(?P<n2>{_NOUN}|click|tag|pick|selection)|{_ORDER.replace('ord', 'o2')}(?={_ENDS}|{_OF_CLICKS.replace('c9', 'c9a')}))"
    rf"(?:{_OF_CLICKS}|(?!\s+(?:from|of|in|ply|plies)\b))|(?:(?:click|tag|pick)\s+(?:no\.?\s*|number\s+|#\s*)?|#\s?)(?P<o3>[1-9]|one|two|three|four|five)|"
    rf"the\s+(?P<o5>first|last)\s+(?P<c8>two|three|four|five|[2-5])(?:\s+(?:{_CHOSEN}\s+)?(?P<n10>edge|hole|face|wall|corner|place|end|side|one|click|tag)s|(?={_ENDS}))|"
    rf"(?:the|my)\s+(?P<n8>{_NOUN})\s+{_I_CLICKED}\s+(?P<o4>first|second|third|fourth|fifth|last))\b(?:\s+{_I_CLICKED}(?!\s+(?:first|second|third|fourth|fifth|last)\b))?|"
    rf"(?P<picked>(?:the|both|all|my)\s+(?:{_COUNT.replace('count', 'c5')}\s+)?(?P<n9>{_NOUN})(?P<p9>e?s)?\s+{_I_CLICKED})\b|"
    rf"(?P<det>(?:(?:all|both|each)\s+(?:of\s+)?)?(?P<d3>this|that|these|those)\s+(?:{_COUNT}\s+)?(?:{_LONG}\s+)?(?:{_MOD}\s+)*(?P<n3>{_NOUN})(?P<p3>e?s)?)\b|"
    rf"(?P<chosen>(?:the|both|all|my)\s+(?:{_COUNT.replace('count', 'c4')}\s+)?{_CHOSEN}\s+(?:{_MOD}\s+)*(?P<n4>{_NOUN})(?P<p4>e?s)?)\b|"
    rf"(?P<both>both\s+(?:the\s+)?(?P<n5>edge|hole|face|wall|corner|end|side)s)\b{_SAYS_WHICH}|"
    rf"(?P<bare>the\s+(?:{_COUNT.replace('count', 'c6')}\s+)?(?P<n6>edge|hole|face|wall|corner|surface)(?P<p6>e?s)?)\b{_SAYS_WHICH}|"
    rf"(?P<alone>(?:both\s+(?:of\s+)?)?(?:these|those)(?:\s+{_COUNT.replace('count', 'c7')})?|this)(?=\s*(?:$|[.,;:!?)]|(?:with|by|along|in|at|to|and|fixed|clamped|"
    rf"pinned|down|up|still|while|from|outward|inward|only|using|then|so|again|too)\b))|"
    rf"(?P<that>(?<=\bpull\s)that|(?<=\bpush\s)that|(?<=\bhold\s)that|(?<=\bclamp\s)that|(?<=\bfix\s)that|(?<=\bload\s)that|(?<=\bon\s)that)"
    rf"(?=\s*(?:$|[.,;:!?)]|(?:with|by|along|in|at|and|down|up|fixed|while)\b))|"
    rf"(?P<here>here)\b(?!\s*(?:is|are|on\s+(?:out|in))\b)(?!['’]s)|"
    rf"(?P<it>(?<=\bpull\s)(?:it|them)|(?<=\bpush\s)(?:it|them)|(?<=\bhold\s)(?:it|them)|(?<=\bclamp\s)(?:it|them)|(?<=\bfix\s)(?:it|them)|(?<=\bload\s)(?:it|them))\b|"
    rf"(?P<none>\b{_VERB})(?=\s*(?:with\s+[\d.]|by\s+[\d.]|along\s+[-+]?[xyz]\b|in\s+[-+]?[xyz]\b|outward|inward|$|[.;,]|and\s+(?:{_VERB}|solve|run)\b)))",
    re.IGNORECASE)
_NOT_A_PLACE = re.compile(r"\b(?:like|after|before|for|than|does|is|do|doing|did|would|of\s+all|besides)\s+$", re.IGNORECASE)
_AT = re.compile(r"\b(?:at|on|in|over|to|into|onto)\s+$", re.IGNORECASE)
_ORDINALS = {"first": 1, "1st": 1, "former": 1, "one": 1, "second": 2, "2nd": 2, "latter": 2, "two": 2, "third": 3, "3rd": 3, "three": 3, "fourth": 4, "4th": 4, "four": 4,
             "fifth": 5, "5th": 5, "five": 5, **{str(n): n for n in range(1, 10)}, "last": 0}  # 0: the last of them
_PLACE = re.compile(r"\b(?:ends?|edges?|sides?|root|tip|holes?|bores?|walls?|faces?|corners?|surfaces?|skins?|webs?|flanges?|ribs?|spars?|caps?|stringers?|stiffeners?|"
                    r"left|right|top|bottom|upper|lower|front|back|rear|inner|outer|cent(?:re|er)|middle|midspan|everywhere|around|perimeter|"
                    r"all\s+(?:over|round)|[xyz]\s*=|[ewh]\d+)\b", re.IGNORECASE)
_WHOLE_PART = re.compile(r"\b(?:part|panel|plate|laminate|wing|bracket|beam|tube|channel|everything|whole|entire|all|each|every|it)\b", re.IGNORECASE)
_LENGTHS = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "inch": 25.4, "inches": 25.4}


@dataclass
class _Mention:
    start: int
    end: int
    text: str
    kinds: frozenset[str]
    count: int | None  # how many places it means; None for as many as are left
    form: str
    nth: int | None = None
    long: float | None = None
    hard: bool = False  # it can only mean a place: with nothing clicked it is asked
    clicks: list[Click] = field(default_factory=list)
    spots: bool = False  # its clicks are spots on one face, told apart by where they are


def _kinds(noun: str) -> frozenset[str]:
    return next((kinds for words, kinds in _NOUNS if re.fullmatch(words, noun, re.IGNORECASE)), ANY)


def _mentions(sentence: str) -> list[_Mention]:
    out: list[_Mention] = []
    for m in _POINTS.finditer(sentence):
        form = next(name for name in ("same", "other", "nth", "picked", "det", "chosen", "both", "bare", "alone", "that", "here", "it", "none") if m.group(name))
        if (form in ("alone", "here") or form == "det" and m.group("n3").lower() == "one") and _NOT_A_PLACE.search(sentence[:m.start()]):
            continue
        n = {"same": "0", "other": "1", "nth": "2", "det": "3", "chosen": "4", "both": "5", "bare": "6", "picked": "9"}.get(form)
        noun = ((m.group("n" + n) or "") if n else "").lower() or (m.group("n8") or m.group("n10") or "").lower()
        nth = next((_ORDINALS[m.group(g).lower()] for g in ("ord", "o2", "o3", "o4", "o5") if m.group(g)), None)
        many = bool(n and n not in "25" and m.group("p" + n)) or form == "both"
        counted = next((g for g in ("c1", "count", "c4", "c5", "c6", "c7", "c8") if m.group(g)), None)
        count = _COUNTS[m.group(counted).lower()] if counted else 2 if form == "both" or m.group().lower().startswith("both") else None
        if form == "det" and count == 2 and counted is None and m.group("d3").lower() in ("this", "that") and re.match(r"\s*(?:,|and\b|as\s+well)", sentence[m.end():]):
            count = None  # "both this edge and the left end": the click is one of the two, and the words name the other
        plural = many or count is not None or (form == "det" and m.group("d3").lower() in ("these", "those")) or m.group().lower() in ("these", "those", "them") \
            or (form == "alone" and m.group().lower() != "this")
        long = float(m.group("long")) * _LENGTHS[m.group("unit").lower()] if form == "det" and m.group("long") else None
        out.append(_Mention(m.start(), m.end(), m.group(), _kinds(noun) if noun else ANY, count if plural else (None if form == "none" else 1), form,
                            nth, long, form in ("det", "chosen", "picked") and not _WHOLE.fullmatch(noun)))
    return out


# words that leave a clicked place out: "only the first of my clicks", "ignore the second one", "leave the other edge alone"
_ONLY = re.compile(r"\b(?:only|just|solely|nothing\s+else|no\s+other|not\s+(?:the\s+)?(?:others?|rest|both|all)|(?:ignore|forget|disregard|skip|leave)\s+(?:about\s+)?(?:the\s+)?(?:others?|rest))\b", re.IGNORECASE)
_IGNORED = re.compile(r"\b(?:ignor(?:e|ing)|forget(?:ting)?(?:\s+about)?|disregard(?:ing)?|skip(?:ping)?|(?:do\s+not|don['’]t)\s+(?:use|touch|change|hold|load)|nothing\s+(?:on|at)|,\s*(?:and\s+|but\s+)?not)\s+(?:on\s+|at\s+)?$", re.IGNORECASE)
_LEFT_ALONE = re.compile(r"^\s+(?:alone|as\s+it\s+is|out\b|(?:was|is)\s+a\s+(?:mistake|slip|misclick))", re.IGNORECASE)


def _ignored(text: str, start: int, end: int) -> bool:
    """Whether the words round a place say that nothing goes on it."""
    after = _LEFT_ALONE.match(text[end:])
    return bool(_IGNORED.search(text[:start]) or after and ("alone" not in after.group() and "as" not in after.group().split() and "out" not in after.group()
                                                            or re.search(r"\bleav(?:e|ing)\s+$", text[:start], re.IGNORECASE)))


def _listed(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _which(mention: _Mention, clicks: list[Click]) -> str:
    return (f"You clicked {_listed([c.about for c in clicks])}. Which do you mean by “{mention.text}”? Click only the "
            f"place{'s' if mention.count != 1 else ''} you mean {CLICK_AGAIN}")


_AXIS_AT = re.compile(r"(?<![\w.])([xyz])\s*=\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+))\s*(mm|cm|m|in|inch(?:es)?)?(?![\w.])", re.IGNORECASE)
_ID = re.compile(r"(?<![\w-])([EHW]\d+)(?![\w-])", re.IGNORECASE)
_SIDE = r"(?P<side>left|right|top|bottom|upper|lower)(?:[\s-]?(?:most|hand))?"
_SIDE_OF = re.compile(rf"(?<!\w)(?:(?:the|at|this|that|both|all|each|short|long)\s+)?{_SIDE}\s+(?:(?:short|long|outer|free|straight|curved)\s+)*(?:edge|end|side|hole|bore|corner|face|one|surface)s?\b|"
                      rf"(?<!\w)on\s+the\s+{_SIDE.replace('side', 'side2')}\b", re.IGNORECASE)
_PART_NOUNS = re.compile(r"\b(web|flange|skin|cap|leg|rib|spar|stringer|stiffener)s?\b", re.IGNORECASE)
# what stands right after a pointing word and says again which place it is: "this edge at x = 0", "this edge (E2)", "this edge, the left one"
_AGAIN = re.compile(rf"\s*(?:\(\s*|,\s*(?=(?:at\s+)?[xyz]\s*=\s*[-+\d.]+\s*(?:mm|cm|m|in)?\s*(?:$|[.,;)]|(?:and|with|by|along)\b))|,\s*(?=the\s+(?:left|right|top|bottom|upper|lower)\s+(?:edge|end|side|hole|corner|one)\s*(?:$|[.,;)]|(?:and|with|by|along)\b)))?"
                    rf"(?:which\s+is\s+|that\s+is\s+|i\.e\.,?\s+)?(?:at\s+|on\s+|of\s+|in\s+|along\s+)?(?:the\s+)?"
                    rf"(?:(?:edge|end|side|line)\s+(?:at\s+)?)?(?:{_AXIS_AT.pattern}|{_ID.pattern}|{_SIDE}\b(?:\s+(?:edge|end|side|hole|corner|one)\b)?|{_PART_NOUNS.pattern})", re.IGNORECASE)

# and right before one: "the left end, this edge", "clamp the end at x = 0 here", "at x = 0 clamp this edge"
_SAID = rf"(?:(?:the\s+)?(?:(?:edge|end|side|hole|line)\s+)?(?:at\s+)?{_AXIS_AT.pattern}|{_SIDE_OF.pattern}|{_ID.pattern})"
_JUST_BEFORE = re.compile(rf"(?P<said>{_SAID})\s*[,(]\s*$|(?<!\w)(?:at|on)\s+(?P<lead>{re.sub(r'[(][?]P<(side|side2)>', '(?:', _SAID)})\s*,?\s+{_VERB}\s+(?:on\s+)?$", re.IGNORECASE)
_RIGHT_BEFORE_HERE = re.compile(rf"(?P<said>{_SAID})\s+$", re.IGNORECASE)


def _middle(part_map: dict[str, Any], wall: str, own: str) -> tuple[tuple[float, float, float], float] | None:
    """The middle of an edge or a hole and how far from it a coordinate still says that place: a hole's half width, and for an edge
    nothing: an edge is where its middle is, as the planner's own ends are ("the end at x = 0"), so an edge that only starts at x = 0 is not at it."""
    entry = next((w for w in _dicts(part_map.get("walls")) if w.get("id") == wall), {})
    here = next((e for e in _dicts(entry.get("edges")) + _dicts(entry.get("holes")) if e.get("id") == own), None)
    centre = _vec(here.get("centre_mm")) if here else None
    return None if centre is None else (centre, (_hole_size(here) or 0.0) / 2 if own.startswith("H") else 0.0)


def _wall_words(part_map: dict[str, Any], wall: str) -> str:
    """The names the file gives a wall, its own and its bodies', for telling "the web" from "the flange"."""
    own = next((str(w.get("name") or "") for w in _dicts(part_map.get("walls")) if w.get("id") == wall), "")
    return " ".join([own, *(str(b.get("name") or "") for b in _dicts(part_map.get("bodies")) if isinstance(b.get("walls"), list) and wall in b["walls"])]).lower()


def _not_there(words: str, on: list[tuple[str, str]], part_map: dict[str, Any], side: bool = True) -> str | None:
    """The words of a phrase that name another place than all of `on` (each a wall and its edge or hole, "" for the wall itself), by what the
    map settles: a coordinate none of them is at, an id none of them has, a side of the part they are all on the other half of, a name
    of the file another wall has. None when they agree, and where the map cannot say."""
    at = [s for wall, own in on if own and (s := _middle(part_map, wall, own)) is not None]
    for m in _AXIS_AT.finditer(words):
        k, value = "xyz".index(m.group(1).lower()), float(m.group(2)) * _LENGTHS[(m.group(3) or "mm").lower()]
        # as near as the number is written: "x = 200" is an edge at 199.6, "x = 199.60" is not one at 199.4
        near = 0.5 * 10.0 ** -len(m.group(2).partition(".")[2]) * _LENGTHS[(m.group(3) or "mm").lower()] + SAME_MM
        if at and not any(abs(centre[k] - value) <= reach + near for centre, reach in at):
            return m.group().strip()
    held = {i.upper() for wall, own in on for i in (wall, own) if i}
    middles = [_vec(p["centre_mm"]) for p in places(part_map) if (p["wall"], p["id"] or "") in on]
    for p in places(part_map):  # the same seam under its other wall's number is the same place
        if p["id"] and any(own and math.dist(p["centre_mm"], c) <= SAME_MM for (_, own), c in zip(on, middles, strict=False)):
            held |= {p["wall"].upper(), p["id"].upper()}
    for m in _ID.finditer(words):
        if (own := m.group(1).upper()) not in held and (own.startswith("W") or any(i for _, i in on)):
            return m.group().strip()
    every = [p for p in places(part_map)]
    low, high = ([f(p["centre_mm"][k] for p in every) for k in range(3)] if every else [0.0] * 3 for f in (min, max))
    for m in _SIDE_OF.finditer(words) if side else ():
        said = (m.group("side") or m.group("side2")).lower()
        axes = [k for k in ((0,) if said in ("left", "right") else (1, 2)) if high[k] - low[k] > 1.0]
        up = said in ("right", "top", "upper")
        half = [[(c[k] - (low[k] + high[k]) / 2) / (high[k] - low[k]) for k in axes] for c in middles]
        if axes and half and all(all((v < -0.05) if up else (v > 0.05) for v in row) for row in half):
            return m.group().strip()
    for m in _PART_NOUNS.finditer(words):
        noun = m.group(1).lower()
        walls = {wall for wall, _ in on} | {p["wall"] for p in places(part_map) if p["id"] and p["wall"].upper() in held}
        names = [_wall_words(part_map, wall) for wall in walls]
        if all(names) and not any(noun in name for name in names) and any(noun in _wall_words(part_map, w.get("id")) for w in _dicts(part_map.get("walls"))):
            return m.group().strip()
    return None


def _shape_against(m: "_Mention", part_map: dict[str, Any]) -> bool:
    """Whether "this short edge" or "this small hole" was clicked on the longest edge of its wall, or the largest hole of the part, and the
    like: the words can only be of another place."""
    for click in m.clicks:
        if click.kind not in ("edge", "hole"):
            continue
        alike = [p["size"] for p in places(part_map) if p["is"] == click.kind and (click.kind == "hole" or p["wall"] == click.wall)]
        if not alike or max(alike) - min(alike) <= 0.05 * max(alike):
            continue
        small, big = (r"\b(?:short|small)\b", r"\b(?:long|large|big)\b")
        text = re.sub(r"[\d.]+\s*-?\s*\w+\s+long", "", m.text)
        if re.search(small, text, re.IGNORECASE) and click.size >= 0.99 * max(alike) or re.search(big, text, re.IGNORECASE) and click.size <= 1.01 * min(alike):
            return True
    return False


def _against(sentence: str, m: "_Mention", part_map: dict[str, Any]) -> str | None:
    """The question asked when the words beside a pointing word say another place than the click it means: "this edge at x = 0" with the
    edge at x = 200 clicked. Written out as the place, those words would be lost, and the plan would follow one of the two in silence."""
    after = _AGAIN.match(sentence, m.end)
    words = sentence[m.start:after.end() if after else m.end]
    if after and not any(after.groups()):
        words = m.text
    lead = sentence[:m.start]
    before = _JUST_BEFORE.search(lead) or (_RIGHT_BEFORE_HERE.search(lead) if m.form == "here" else None)
    if before:
        words = sentence[before.start():m.start] + words
    on = [(c.wall, c.id or "") for c in m.clicks if c.kind != "corner"]
    spots = [c for c in m.clicks if c.kind == "wall" and c.point is not None and (m.form == "here" or re.search(r"(?:point|spot|place|location|position)$", m.text, re.I))]
    off = any(abs(c.point["xyz".index(a.group(1).lower())] - float(a.group(2)) * _LENGTHS[(a.group(3) or "mm").lower()]) > max(1.0, 0.05 * math.sqrt(c.size))
              for c in spots for a in _AXIS_AT.finditer(words))  # a spot written by its numbers, as near as a hand clicks one
    if not on or not (off or _not_there(words, on, part_map) or _shape_against(m, part_map)):
        return None
    return (f"You wrote “{words.strip().replace('(', '').rstrip(',')}”, and you clicked {_listed([c.about for c in m.clicks])}. These are not the same place. "
            f"Click the place you mean {CLICK_AGAIN}")


def _bound(sentence: str, clicks: list[Click], named: list[Click]) -> tuple[list[_Mention], str | None]:
    """The words that point, each with the clicks it means, or the question that asks which. In order: the first words take the first
    click of their kind that no words before them took."""
    kept: list[_Mention] = []
    mentions = _mentions(sentence)
    if (once := _faces_once(clicks)) != clicks and not any(m.form in ("here", "nth") or re.search(r"(?:point|spot|place|location|position)s?$", m.text, re.IGNORECASE) for m in mentions):
        clicks, named = once, [c for c in named if c in once]  # "press on this face": the face, wherever it was clicked before
    took: list[Click] = list(named)
    firm = [m for m in mentions if m.form not in ("bare", "both", "it", "none", "other", "nth")]
    for at, m in enumerate(mentions):
        if m.count != 1 and re.search(r"\b(?:of|from|among)\s+$", sentence[:m.start], re.IGNORECASE) and any(x.form == "nth" for x in mentions):
            continue  # "of the two edges I clicked, hold the first": the clicks to choose from, and not a place of its own
        if m.form == "it" and kept:
            m.clicks = list(kept[-1].clicks)  # "the last click: clamp it"
            kept.append(m)
            continue
        of_kind = [c for c in clicks if c.kind in m.kinds]
        free = [c for c in of_kind if c not in took]
        if m.form in ("bare", "both", "it", "none") and (not of_kind or any(f.kinds & m.kinds & {c.kind for c in clicks} for f in firm)):
            continue  # beside words that point for certain, "the edge" and "it" are read as they always were
        if m.form in ("it", "none") and (_PLACE.search(sentence[:m.start]) or _WHOLE_PART.search(sentence[:m.start])) and not took:
            continue  # "clamp the left end and pull it": "it" is what was named before
        if m.form == "other" and not (free and took):
            continue  # "the other end" of the part, named by its words
        if m.form == "nth":
            pool = clicks if m.kinds == ANY else of_kind
            if m.nth > len(pool) and m.nth <= len(clicks) and clicks[m.nth - 1].kind in m.kinds:
                pool = clicks  # "the first hole and the second edge" of a hole and an edge: counted over both
            if len(clicks) < 2 or m.nth > len(pool) or not pool:
                continue
            if m.count is not None and m.count > 1:  # "the first two", "the last two edges"
                if m.count > len(pool):
                    continue
                m.clicks = pool[:m.count] if m.nth else pool[-m.count:]
            else:
                m.clicks = [pool[m.nth - 1]]
            took += [c for c in m.clicks if c not in took]
            kept.append(m)
            continue
        if not clicks:
            if m.hard and not re.search(rf"(?<!this )(?<!that )\b(?:{_NOUN})s?\b", sentence[:m.start], re.IGNORECASE):
                noun = re.sub(r"^(?:all|both|each)?\s*(?:of\s+)?(?:this|that|these|those|the|my)\s+", "", m.text, flags=re.IGNORECASE)
                return [], f"Which {noun} do you mean by “{m.text}”? Click it {CLICK_AGAIN}"
            continue
        if m.kinds != ANY and not of_kind:
            if m.hard and not re.search(r"\b(?:edge|hole|face|wall|corner)s?\b", sentence[:m.start], re.IGNORECASE):
                return [], f"You wrote “{m.text}”, and you clicked {_listed([c.about for c in clicks])}. Click the place you mean {CLICK_AGAIN}"
            continue
        if m.form == "same" or (not free and of_kind):
            before = [c for c in took if c in of_kind]
            if m.form == "same" and before:
                m.clicks = [before[-1]]
            elif m.count == 1 and len(before) > 1:
                return [], _which(m, before)
            elif re.search(r"\bone$", m.text, re.IGNORECASE) and kept and before and _same_sentence(sentence, kept[-1], m):
                return [], (f"Your message means two places, and you clicked one, {before[0].about}. Click both, in the order you write them, {CLICK_AGAIN}")
            else:
                m.clicks = before
            kept.append(m)
            continue
        later = sum(1 for x in mentions[at + 1:] if x.count == 1 and x.kinds & {c.kind for c in free} and x.form in ("det", "alone", "that", "chosen", "here"))
        if m.count == 1:
            alone = later == 0 and not any(x.count != 1 or x.form in ("other", "nth") for x in mentions[at + 1:])
            if len(free) > 1 and (alone or later + 1 < len(free) and not any(x.count != 1 or x.form == "other" for x in mentions[at + 1:])):
                same_kind = [c for c in free if c.kind == free[0].kind]
                if m.kinds == ANY or len(same_kind) > 1:
                    return [], _which(m, free)
            m.clicks = free[:1]
        else:
            wanted = m.count if m.count is not None else max(1, len(free) - later)
            if (m.count is not None and len(of_kind) < m.count) or (m.count is None and m.form != "none" and len(of_kind) < 2):
                return [], (f"You wrote “{m.text}”, and you clicked {_listed([c.about for c in of_kind])}. Hold Shift and click every place you mean {CLICK_AGAIN}")
            m.clicks = free[:wanted]
        if m.long is not None and any(c.kind in ("edge", "hole") and abs(c.size - m.long) > 0.01 * m.long for c in m.clicks):
            return [], f"You wrote “{m.text}”, and you clicked {_listed([c.about for c in m.clicks])}. Click the place you mean {CLICK_AGAIN}"
        took += m.clicks
        kept.append(m)
    for m in kept:
        m.spots = any(sum(c.kind == "wall" and c.key == x.key for c in clicks) > 1 for x in m.clicks if x.kind == "wall")
    left = [c for c in clicks if c not in took]
    if kept and left and (_ONLY.search(sentence) or any(m.form == "nth" for m in kept)):
        left = []  # "clamp only this edge", "clamp the second one I clicked": the words choose among the clicks (`_wanted`), and the card says what is left
    if len(clicks) > 1 and sum(m.form == "none" for m in kept) > 1:
        return [], (f"You clicked {_listed([c.about for c in clicks])}. Say what goes on each, such as “hold this edge and pull this one with 2 kN”. "
                    f"Click them in that order {CLICK_AGAIN}")
    if kept and left and len(clicks) > 1:
        return [], (f"You also clicked {_listed([c.about for c in left])}, and your message does not say what goes there. Write it, and click the places in the "
                    f"order you write them {CLICK_AGAIN}")
    return kept, None


def _same_sentence(sentence: str, before: _Mention, after: _Mention) -> bool:
    return re.search(r"[.!?]\s", sentence[before.end:after.start]) is None


def _written(sentence: str, m: _Mention) -> tuple[int, str]:
    """The words a mention is written out as, and where they start: a face pointed at as a spot ("here", "at this point") by the point
    clicked, with the "at" its place takes."""
    noun = re.search(r"[a-z]+$", m.text.lower())
    spot = m.form == "here" or bool(noun and re.fullmatch(r"(?:point|spot|place|location|position)s?", noun.group())) or m.spots \
        or m.form == "nth" and not re.search(r"\b(?:face|wall|surface|side|panel|skin|web|flange)s?\b", m.text, re.IGNORECASE) and re.search(r"\bat\s+$", sentence[:m.start], re.IGNORECASE) is not None
    names = [f"the point {_at(c.point, 1)} on {c.wall}" if spot and c.kind == "wall" and c.point is not None else c.words for c in m.clicks]
    words, start = _listed(names), m.start
    if m.form == "none":
        return start, f"{m.text} {words}"
    if m.form == "here":
        before = _AT.search(sentence[:m.start])
        start = before.start() if before else start
        words = f"{'on' if m.clicks[0].kind in ('edge', 'wall') and m.clicks[0].point is None else 'at'} {words}"
    return start, words


def settled(sentence: str, clicks: list[Click], named: list[Click] | None = None, part_map: dict[str, Any] | None = None) -> tuple[str, str | None]:
    """The sentence with every word that points at a click written out as the place it means, or the question asked back. A sentence that
    points at nothing is as it was: a step whose words name no place is then held to the clicks (`reasons`). `named`: the clicks the words
    before this sentence took. With the map, words beside a pointing word that name another place than its click are asked about too."""
    mentions, question = _bound(sentence, clicks, named or [])
    if question is None and part_map is not None:
        question = next((q for m in mentions if m.form not in ("other", "none", "it") and (q := _against(sentence, m, part_map)) is not None), None)
    if question is not None:
        return sentence, question
    out, end = "", 0
    for m in mentions:
        start, words = _written(sentence, m)
        out += sentence[end:max(start, end)] + words
        end = m.end
    return out + sentence[end:], None


@dataclass
class Read:
    """A message with its clicks read: the sentence every later reader is given, the places clicked, and why it stops here with no model
    asked, a `question` to answer or, where the words before already named the place, a `refused` that asks for a new message."""

    sentence: str
    clicks: list[Click] = field(default_factory=list)
    question: str | None = None
    refused: str | None = None
    said: str = ""  # this message's own words, after an earlier one's (`since`), as they are written out


def read(picks: list[dict[str, Any]] | None, part_map: dict[str, Any] | None, sentence: str, since: int = 0) -> Read:
    """A message read with the places clicked for it. `picks` None is a page that sends none, and changes nothing. `since`: where the
    words of this message begin after an earlier one's, whose places are written out already (an answer to a question back)."""
    if picks is None or part_map is None:
        return Read(sentence, said=sentence[since:])
    since = min(max(since, 0), len(sentence))
    before, said = sentence[:since], sentence[since:]
    try:
        before, clicks = _retold(before, picks, part_map)
    except ClickLost as lost:
        return Read(sentence, refused=lost.args[0]) if _names_one(before, picks) else Read(sentence, question=lost.args[0])
    # the places the earlier words named, but not the ones clicked again for these: those are what these words point at first
    named, seen, again = {c.key for c, _ in _in(before, clicks)}, set(), set()
    for pick in picks:
        key = found([pick], part_map)[0].key
        again |= {key} & seen
        seen.add(key)
    settled_words, question = settled(said, clicks, [c for c in clicks if c.key in named - again], part_map)
    if question is not None and not clicks and sum(len(_dicts(w.get("holes"))) for w in _dicts(part_map.get("walls"))) == 1 and "hole" in question:
        question = None  # the part has one hole: "this hole" is it
    return Read(sentence, clicks, question=question) if question is not None else Read(before + settled_words, _wanted(before + settled_words, clicks, any(m.form == "nth" for m in _mentions(said))), said=settled_words)


def _wanted(sentence: str, clicks: list[Click], chosen: bool = False) -> list[Click]:
    """The clicks a message written out still means: where its words say only some of them count, or choose by their order (`chosen`), the ones it names, and never one it says to
    leave alone. A face clicked at two spots stands once where the words mean the face."""
    at = [(c, m) for name, c in _names(clicks) for m in re.finditer(_named_at(name), sentence, re.IGNORECASE)]
    used = [c for c, m in at if not _ignored(sentence, m.start(), m.end())]
    dropped = {c.key for c, m in at} - {c.key for c in used} if used else set()
    clicks = [c for c in clicks if c.key not in dropped]
    if used and (chosen or _ONLY.search(sentence)):
        clicks = [c for c in clicks if any(c.key == u.key and (u.point is None or u.point == c.point or u.kind == "wall") for u in used)]
    return clicks if any(c.kind == "corner" and c.id is None for c, _ in _in(sentence, clicks)) else _faces_once(clicks)


def _old_words(pick: dict[str, Any]) -> str:
    return f"the corner of {pick['wall']} at the point {_at(tuple(pick['centre_mm']))}" if pick["is"] == "corner" else _name(pick)


def _names_one(text: str, picks: list[dict[str, Any]]) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(_old_words(p))}(?!\d)", text, re.IGNORECASE) for p in picks)


def _retold(text: str, picks: list[dict[str, Any]], part_map: dict[str, Any]) -> tuple[str, list[Click]]:
    """Words whose places are written out already, with each place by the number it has in this map, and the clicks. A click the words do
    not name and the part no longer has raises `ClickLost`, as one they name does."""
    new = {}
    for pick in picks:
        [click] = found([pick], part_map)
        new[_old_words(pick).lower()] = click.words
        if pick["is"] == "wall" and _vec(pick.get("at_mm")) is not None:
            point = f"the point {_at(_vec(pick['at_mm']), 1)} on "
            new[(point + pick["wall"]).lower()] = point + click.wall
    if new:
        every = "|".join(re.escape(words) for words in sorted(new, key=len, reverse=True))
        text = re.sub(rf"(?<!\w)(?:{every})(?!\d)", lambda m: new[m.group().lower()], text, flags=re.IGNORECASE)
    return text, found(picks, part_map)


def carried(picks: list[dict[str, Any]] | None, part_map: dict[str, Any] | None, sentence: str, whole: str) -> Read:
    """A stage's sentence, cut from a message whose places are written out (`whole`), on the part as it is when the stage is planned: its
    places by the numbers they have now, and the clicks it is held to, those it names and those the whole message never named. A place
    it names that the part no longer has once stops the stage (`refused`)."""
    if not picks or part_map is None:
        return Read(sentence)
    mine = [p for p in picks if _names_one(sentence, [p]) or not _names_one(whole, [p])]
    try:
        text, clicks = _retold(sentence, mine, part_map)
    except ClickLost as lost:
        return Read(sentence, refused=lost.args[0])
    all_clicks = found(picks, part_map) if len(mine) < len(picks) and _ONLY.search(whole) else None
    if all_clicks is not None and any(_names_one(whole, [p]) for p in picks):
        clicks = [c for c in clicks if any(c.key == o.key for o in all_clicks) and _in(text, [c])]  # "only the first": the rest is no stage's
    return Read(text, _wanted(text, clicks))


# ------------------------------------------------------------------------------------------------ what the planner is shown

RULE = ("The places the engineer clicked on the model, in the order clicked. The sentence names each one by its id. A step whose words name "
        "one goes on that place and no other: an edge or a hole by the edge group given beside it, a wall by its id. A step whose words name no "
        "place goes on the places clicked. `now` is what the setup already has there: a value changed with no direction written keeps the way `now` "
        "points, and is not asked about. Where the words name another place than a click, a question names both.")


def view(clicks: list[Click], groups: dict[tuple[str, str], str], now: dict[tuple[str, str], list[str]] | None = None) -> dict[str, Any]:
    """The places clicked as the planner of a part is shown them, each with what a step names for it: `groups`, the edge group of each
    edge and hole, or its wall; `now`, what acts there already."""
    return {"rule": RULE, "places": [{"is": c.about, **({"edge_group": groups[c.key]} if c.key in groups else {"wall": c.wall}),
                                       **({"now": now[c.key]} if now and now.get(c.key) else {})} for c in clicks]}


def outward(part_map: dict[str, Any], click: Click) -> tuple[int, str] | None:
    """The axis and side a straight edge of a flat wall faces, square to it in the wall's plane and away from the wall: the way a pull on
    it goes. None for a curved edge, one that faces no axis, or a wall that is not flat."""
    wall = next((w for w in _dicts(part_map.get("walls")) if w.get("id") == click.wall), None)
    normal, middle = (_vec(wall.get("normal")), _vec(wall.get("centre_mm"))) if wall else (None, None)
    if click.kind != "edge" or normal is None or middle is None:
        return None
    lines = [p for loop in _dicts(wall.get("loops")) for p in _dicts(loop.get("pieces")) if p.get("edge") == click.id]
    if len(lines) != 1 or lines[0].get("is") != "line" or _vec(lines[0].get("from_mm")) is None or _vec(lines[0].get("to_mm")) is None:
        return None
    a, b = _vec(lines[0]["from_mm"]), _vec(lines[0]["to_mm"])
    along = [b[k] - a[k] for k in range(3)]
    out = [along[1] * normal[2] - along[2] * normal[1], along[2] * normal[0] - along[0] * normal[2], along[0] * normal[1] - along[1] * normal[0]]
    length = math.hypot(*out)
    if length == 0:
        return None
    away = sum(out[k] * ((a[k] + b[k]) / 2 - middle[k]) for k in range(3))
    if abs(away) <= 1e-9 * length:
        return None
    out = [v / length * (1 if away > 0 else -1) for v in out]
    return next(((k, "high" if out[k] > 0 else "low") for k in range(3) if abs(out[k]) >= ALIGNED), None)


# ------------------------------------------------------------------------------------------------ the plan held to the clicks

EDGE_TOOLS = ("hold", "move", "force", "moment", "free")
WALL_TOOLS = ("pressure", "layup", "add_plies", "change_material")
POINT_TOOLS = ("point_force", "probe", "damage", "repair")
_TOOL_WORDS = {
    "hold": r"hold|held|clamp|fix|pin|support|restrain|grip|bolted|built[\s-]in|encastr", "move": r"mov|displac|pull|push|stretch",
    "force": r"pull|push|force|load|tension|compress|shear|\bk?n\b|\blbf?\b|\bkips?\b", "moment": r"moment|bend|torque|twist|couple",
    "pressure": r"press|suction|\bk?pa\b|\bmpa\b|\bpsi\b", "layup": r"lay|\[|ply|plies|laminate|stack", "point_force": r"force|load|push|pull|\bk?n\b|hang|\bkg\b|\blbf?\b",
    "probe": r"stress|strain|move|deflect|displac|read|how|what", "damage": r"damag|impact|dent|crack|repair|patch|hole", "repair": r"repair|patch|scarf",
    "free": r"free|releas|remov|unclamp", "unload": r"remov|unload|take|no\s+load|clear", "add_plies": r"add|ply|plies", "change_material": r"chang|swap|material|make|use"}
_CLAUSE = re.compile(r"(?:[,;]\s+(?:and\s+|then\s+)?|\.\s+|\s+and\s+(?:then\s+)?|\s+then\s+|\s+while\s+|\s+but\s+)(?=[a-z\[])", re.IGNORECASE)
_DOES = re.compile("|".join([*(_TOOL_WORDS[t] for t in ("hold", "move", "force", "moment", "pressure", "layup", "free", "unload")),
                             r"solv|\brun\b|tell|find|report|read|show|how\b|what|which|check|make|chang|repair|damag|\bput\b|leav|ignor|forget|use\b"]), re.IGNORECASE)
_EXCEPT = re.compile(r"\b(?:except|excluding|but\s+not|other\s+than|apart\s+from|not)\s+(?:for\s+|on\s+|at\s+)?$", re.IGNORECASE)
_OPPOSITE = re.compile(r"\b(?:opposite|across\s+from|facing)\s+(?:to\s+|of\s+)?$", re.IGNORECASE)
_AWAY = re.compile(r"\b(?:from|near|beside|next\s+to|close\s+to|away\s+from|between|parallel\s+to)\s+$", re.IGNORECASE)
_OTHER = re.compile(r"\b(?:other|opposite|far)\b", re.IGNORECASE)


def _names(clicks: list[Click]) -> list[tuple[str, Click]]:
    """Every way a sentence written out names each click, the longest first; a face's point is its own place, read as a corner is."""
    named = [(c.words, c) for c in clicks]
    named += [(f"the point {_at(c.point, 1)} on {c.wall}", replace(c, kind="corner")) for c in clicks if c.kind == "wall" and c.point is not None]
    return sorted(named, key=lambda item: -len(item[0]))


def _named_at(name: str) -> str:
    return rf"(?<!\w){re.escape(name)}(?!\d)"


def _clause(quote: str, tool: str, clicks: list[Click]) -> str:
    """The part of a step's quote that is its own: where the quote runs over several clauses, those with a word of its tool. A list of
    clicked places ("edge E1 of W1 and edge E3 of W1") is never cut."""
    held, names = quote, _names(clicks)
    for n, (name, _) in enumerate(names):
        held = re.sub(_named_at(name), f"§{n}§", held, flags=re.IGNORECASE)
    held = re.sub(r"§,\s+(?=§)", "§⟨,⟩", re.sub(r"§\s+and\s+(?=§)", "§⟨&⟩", held))
    pieces: list[str] = []
    for piece in _CLAUSE.split(held):  # "clamp edge E4 and the left end": a piece that does nothing of its own is the one before's other place
        if pieces and not _DOES.search(piece):
            pieces[-1] += f" and {piece}"
        else:
            pieces.append(piece)
    own = [p for p in pieces if re.search(_TOOL_WORDS.get(tool, r"."), p, re.IGNORECASE)] if len(pieces) > 1 else pieces
    text = ", ".join(own or pieces).replace("⟨&⟩", " and ").replace("⟨,⟩", ", ")
    for n, (name, _) in enumerate(names):
        text = text.replace(f"§{n}§", name)
    return text


def _in(text: str, clicks: list[Click]) -> list[tuple[Click, str]]:
    """The clicked places a text names, each with how it does: `on` it, all `but` it, `opposite` it or `from` it."""
    out = []
    for name, click in _names(clicks):
        for m in re.finditer(_named_at(name), text, re.IGNORECASE):
            before = text[:m.start()]
            how = "but" if _EXCEPT.search(before) else "opposite" if _OPPOSITE.search(before) else "from" if _AWAY.search(before) else "on"
            out.append((click, how))
    return out


def _without(text: str, clicks: list[Click]) -> str:
    for name, _ in _names(clicks):
        text = re.sub(_named_at(name), " ", text, flags=re.IGNORECASE)
    return text


@dataclass
class Placed:
    """Where a step of a plan goes, as the checks read it: its number, its tool, its words, and its edges and holes (one per seam), its
    walls and its point."""

    n: int
    tool: str
    quote: str
    edges: frozenset[tuple[str, str]] = frozenset()
    walls: frozenset[str] = frozenset()
    point: tuple[float, float, float] | None = None
    zero: tuple[tuple[float, float, float], ...] = ()  # a layup's 0 degree directions
    measured: frozenset[tuple[str, str]] = frozenset()  # the edges a damage's distances are measured from
    does: str = ""  # what it does, apart from where: two steps alike here are one instruction on two places


def _uses(step: Placed, click: Click, seam) -> bool:
    """Whether a step of a plan goes on a clicked place, or at a point of it."""
    if click.kind in ("edge", "hole") and seam(click) in step.edges | step.measured:
        return True
    if click.kind == "wall":
        if step.point is not None and click.point is not None and step.tool in POINT_TOOLS:  # a face says where on it too, as far as a hand clicks
            return click.wall in step.walls and math.dist(step.point, click.point) <= 0.25 * math.sqrt(max(click.size, 0.0))
        return click.wall in step.walls or any(wall == click.wall for wall, _ in step.edges)
    reach = click.size / 2 if click.kind in ("edge", "hole") else 0.0
    return step.point is not None and math.dist(step.point, click.centre) <= reach + 0.1


def _takes(step: Placed, click: Click) -> bool:
    """Whether a step of this kind could have been meant for the place clicked: a layup is of faces, so an edge clicked is not its."""
    return click.kind == "wall" or step.tool not in ("layup", "add_plies", "change_material")


def disagrees(steps: list[Placed], sentence: str, clicks: list[Click], part_map: dict[str, Any], canonical: dict[tuple[str, str], tuple[str, str]]) -> str | None:
    """The question asked when the words and the clicks of a message name different places. A click the words point at is written out in the
    sentence and is held by `reasons`; one they do not point at was still made for the message, so a step has to go on it, and no step whose
    own words name another place may. Neither the words nor the click is taken for the other: the engineer says which."""
    def seam(click: Click) -> tuple[str, str]:
        return canonical.get(click.key, click.key)
    told = {c.key for c, _ in _in(sentence, clicks)}
    loose = [c for c in clicks if c.key not in told]
    if not loose or not steps:
        return None
    walls = {w.get("id") for w in _dicts(part_map.get("walls"))}
    for click in loose:
        could = [s for s in steps if _takes(s, click)]
        # a layup of every wall of the part says nothing of the one clicked while another step could be for it
        own = [s for s in could if not (len(walls) > 1 and s.walls >= walls)] or could
        if own and not any(_uses(s, click, seam) for s in own):
            return _disagree([click], own)
    for step in steps:
        own = _clause(step.quote, step.tool, clicks)
        mine = [c for c in loose if _uses(step, c, seam)]
        if not mine or _in(own, clicks) or step.tool not in EDGE_TOOLS + ("unload", "pressure"):
            continue
        on = sorted(step.edges) or [(wall, "") for wall in sorted(step.walls)]
        if _not_there(own if step.tool != "moment" else _AXIS_AT.sub(" ", own), on, part_map) is not None:
            return _disagree(mine, [step])
    return None


def _disagree(clicks: list[Click], steps: list[Placed]) -> str:
    said = _listed(list(dict.fromkeys(f"“{' '.join(s.quote.split())}”" for s in steps))[:3])
    return (f"You clicked {_listed([c.about for c in clicks])}, and your words, {said}, name another place, so nothing was changed. "
            f"Do you mean the place you clicked, or the one in your words? Click it {CLICK_AGAIN}")


def with_the_click(question: str, sentence: str, clicks: list[Click]) -> str:
    """A planner's own question about which place is meant, with the places clicked in it: where the words name a place and the question says
    nothing of a click no word points at, the engineer could not tell that the click was seen."""
    told = {c.key for c, _ in _in(sentence, clicks)}
    loose = [c for c in clicks if c.key not in told]
    said = {i.upper() for i in _ID.findall(question)}
    if (not loose or any((c.id or c.wall).upper() in said or _not_there(question, [c.key], {}) is None and c.words.lower() in question.lower() for c in loose)
            or re.search(r"\b(?:direction|which\s+way|axis|how\s+(?:much|many|large|big))\b", question, re.IGNORECASE)
            or not (_PLACE.search(_without(sentence, clicks)) and _PLACE.search(question) and re.search(r"\b(?:which|where|what|do\s+you\s+mean|or)\b", question, re.IGNORECASE))):
        return question
    return (f"{question.rstrip()} You clicked {_listed([c.about for c in loose])}. If that is the place you mean, click it again, and if not, click the right one "
            f"{CLICK_AGAIN}")


# a message that ends on the place alone, the answer to "click the place you mean": what stands before the place
_ANSWERED = re.compile(r"[.!?]\s+(?:(?:yes|no|sorry|ok|i\s+mean|i\s+meant|it\s+is|it['’]s|use|on|at)\b[,:]?\s*)*§$", re.IGNORECASE)


def reasons(steps: list[Placed], sentence: str, clicks: list[Click], part_map: dict[str, Any], canonical: dict[tuple[str, str], tuple[str, str]],
            others: list[str] = (), since: int = 0, tools: tuple[str, ...] | None = None) -> list[tuple[int | None, str]]:
    """Why a plan is not on the places clicked, each with its step; none when it is. `others` are the quotes of the steps that go nowhere
    (a solve, an answer), and `since` where a change's own words begin: the words before it may have been changed."""
    out: list[tuple[int | None, str]] = []
    def seam(click: Click) -> tuple[str, str]:
        return canonical.get(click.key, click.key)
    named: list[tuple[Click, str]] = []
    unplaced: list[tuple[Placed, frozenset]] = []
    steps = [_together(s, steps) for s in steps]
    for step in steps:
        own = _clause(step.quote, step.tool, clicks)
        says = _in(own, clicks)
        named += says
        rest = _without(own, clicks)
        elsewhere = bool(_PLACE.search(rest) or _AND_ANOTHER.search(rest))
        if not says:
            if elsewhere or (step.tool in WALL_TOOLS + ("damage", "repair") and _WHOLE_PART.search(rest)):
                on = [c for c in clicks if seam(c) in step.edges]
                if on and _OTHER.search(rest) and any(_in(s.quote, on) for s in steps if s is not step):
                    out.append((step.n, f"its words name another place than {_listed([c.words for c in on])}, and it goes there"))
                continue
            if step.tool in ("layup", "add_plies", "change_material") and any(c.kind == "wall" for c, _ in _in(sentence, clicks)):
                continue  # "lay up [0/90]s and press on this face": the layup's words name no wall, and the click is the pressure's
            mine = [c for c in clicks if (step.tool in EDGE_TOOLS + ("unload",) and c.kind in ("edge", "hole")) or (step.tool in WALL_TOOLS and c.kind == "wall")
                    or (step.tool in ("point_force", "probe") and (c.kind == "edge" or c.point is not None)) or (step.tool in ("damage", "repair") and c.kind in ("wall", "hole", "corner"))]
            if step.tool in EDGE_TOOLS and not mine and any(c.kind == "wall" for c in clicks):
                mine = [c for c in clicks if c.kind == "wall"]
            if not mine:
                continue
            says = [(c, "on") for c in mine]
            if step.tool in EDGE_TOOLS and step.edges and step.edges < {seam(c) for c in mine}:
                unplaced.append((step, step.edges))  # some of the places clicked, and no words say which
                named += says
                continue
            unplaced.append((step, step.edges))
            named += says
        out += [(step.n, why) for why in _off(step, says, rest, elsewhere, part_map, seam)]
    loads = {s.tool: s for s in steps if s.tool in ("force", "moment", "move")}
    for held in (s for s in steps if s.tool == "hold"):
        for load in loads.values():
            if held.edges and held.edges == load.edges and any(seam(c) in held.edges for c in clicks):
                out.append((load.n, f"it goes on the edge step {held.n} holds, and a load on a held edge does nothing"))
    for click in {c: None for c, h in named if h == "on" and c.kind == "corner" and c.point is not None}:
        there = [s for s in steps if s.tool == "point_force" and any(c.kind == "corner" and c.point == click.point for c, _ in _in(_clause(s.quote, s.tool, clicks), clicks))]
        if there and not any(s.point is not None and math.dist(s.point, click.point) <= 0.1 for s in there):
            out.append((None, f"no force is at the point {_at(click.point, 1)} on {click.wall}, which the words name"))
    split = [on for _, on in unplaced if on]
    if len(clicks) > 1 and len(set(split)) > 1:
        out.append((None, "the words do not say which of the places clicked each step goes on"))
    for click, _ in _in(sentence[since:], clicks):
        if any(c.key == click.key and c.kind == click.kind and c.point == click.point for c, _ in named):
            continue
        if tools is not None and not set(tools) & set(WALL_TOOLS if click.kind == "wall" else EDGE_TOOLS if click.kind in ("edge", "hole") else POINT_TOOLS):
            continue  # a stage whose agents have no tool for such a place: another stage's words
        if _ANSWERED.search(sentence[:max(sentence.lower().rfind(click.words.lower()), 0)] + "§") and any(_uses(s, click, seam) for s in steps):
            continue  # "clamp the left end. edge E1 of W1": the click answered which place the words before it mean
        read = [q for q in others if _in(q, [click])]
        if read and click.kind == "wall":
            continue  # a result asked of one wall is answered by its number
        out.append((None, f"a result asked at {click.words} is read by a probe step there" if read
                    else f"no step goes on {click.words}, which the sentence names: the step for it quotes those words"))
    return list(dict.fromkeys(out))


_AND_ANOTHER = re.compile(r"\b(?:opposite|others?|another|rest)\b", re.IGNORECASE)


def _together(step: Placed, steps: list[Placed]) -> Placed:
    """A step with the places of every step that does the same on the same words: "clamp this edge and the left end" planned as two holds, each
    quoting the whole, is one instruction on two places."""
    alike = [s for s in steps if (s.tool, s.does, s.quote) == (step.tool, step.does, step.quote)] if step.does else [step]
    return replace(step, edges=frozenset().union(*(s.edges for s in alike)), walls=frozenset().union(*(s.walls for s in alike))) if len(alike) > 1 and step.point is None else step


def _off(step: Placed, says: list[tuple[Click, str]], rest: str, elsewhere: bool, part_map: dict[str, Any], seam) -> list[str]:
    """Why one step is not where its words say, for each way a clicked place is named."""
    out = []
    on = [c for c, how in says if how == "on"]
    for click, how in says:
        if how == "but":
            free = {seam(replace(click, id=e["id"])) for w in _dicts(part_map.get("walls")) if w.get("id") == click.wall for e in _dicts(w.get("edges"))}
            if step.tool in EDGE_TOOLS and (seam(click) in step.edges or not free - {seam(click)} <= step.edges):
                out.append(f"its words leave out {click.words} alone, and it goes on {_keys(step.edges)}")
        elif how == "opposite":
            there, here = outward(part_map, click), None
            facing = {k: "high" if s == "low" else "low" for k, s in [there]} if there else {}
            for wall, edge in step.edges:
                here = outward(part_map, replace(click, wall=wall, id=edge))
                if not (len(step.edges) == 1 and here and facing.get(here[0]) == here[1]):
                    here = None
            if step.tool in EDGE_TOOLS and here is None:
                out.append(f"it is not certain that {_keys(step.edges)} is the edge opposite {click.words}")
        elif how == "from":
            if step.tool == "damage" and seam(click) not in step.measured:
                out.append(f"its distance is not measured from {click.words}: name its edge group in the step's edges")
            elif step.tool in EDGE_TOOLS:
                out.append(f"it is not certain which edge is meant from {click.words}")
    if not on:
        return out
    edges, walls = {seam(c) for c in on if c.kind in ("edge", "hole")}, {c.wall for c in on if c.kind == "wall"}
    points = [c.point for c in on if c.kind == "corner" and c.point is not None]
    words = _listed([c.words for c in on])
    if step.tool in EDGE_TOOLS or (step.tool == "unload" and edges):
        if edges and not (edges <= step.edges if elsewhere else edges == step.edges):
            out.append(f"its words name {words}, and it goes on {_keys(step.edges)}")
        elif edges and elsewhere and step.tool != "moment" and (missed := "another edge too" if edges == step.edges and _AND_ANOTHER.search(rest)
                                                                and not re.search(r"\bfree\b", rest, re.IGNORECASE) else _not_there(rest, sorted(step.edges), part_map)):
            out.append(f"its words name {missed} beside {words}, and it goes on {_keys(step.edges)}")
        elif not edges and points:
            out.append(f"its words name {words}, and it goes on {_keys(step.edges)}: an edge is clicked for it, or the force is put on the point")
        elif not edges and not (elsewhere and {w for w, _ in step.edges} <= walls):
            out.append(f"its words name {words}, a face, and it goes on {_keys(step.edges)}, which the words do not name")
    elif step.tool in WALL_TOOLS or step.tool == "unload":
        if walls and not (walls <= step.walls if elsewhere else walls == step.walls):
            out.append(f"its words name {words}, and it goes on {_listed(sorted(step.walls)) if step.walls else 'no wall'}")
        elif not walls and (edges or points) and step.tool == "layup":
            if not all(_along(part_map, c, z) for c in on if c.kind == "edge" for z in step.zero) or points or not all(c.kind == "edge" for c in on):
                out.append(f"its words name {words}, and its 0 degrees do not run along it")
        elif not walls and (edges or points):
            out.append(f"its words name {words}, and a {step.tool.replace('_', ' ')} goes on a face, which the words do not name")
    elif step.tool in POINT_TOOLS:
        if walls and not step.walls <= walls:
            out.append(f"its words name {words}, and it is on {_listed(sorted(step.walls)) if step.walls else 'no wall'}")
        wanted = points + [c.centre for c in on if c.kind in ("edge", "hole")]
        if step.tool == "probe" and any(c.kind == "hole" for c in on):
            out.append(f"a probe reads a point on a wall, and {words} is no point of one: give the point beside it")
        elif step.tool != "repair" and wanted and (step.point is None or not any(math.dist(step.point, p) <= 0.1 for p in wanted)):
            out.append(f"its words name {words}, and its point is not there")
        elif step.tool != "repair" and wanted and not step.walls <= frozenset().union(*(_walls_at(c, part_map, seam) for c in on)):
            out.append(f"its words name {words}, and it is on {_listed(sorted(step.walls))}")  # two walls in one plane take the same point
    return out


def _walls_at(click: Click, part_map: dict[str, Any], seam) -> frozenset[str]:
    """The walls a point there is on: the clicked place's own, and for an edge or a corner those joined to it along that edge."""
    mine = {seam(replace(click, id=own)) for own in (click.id or "").split("/")} if click.kind in ("edge", "hole", "corner") and click.id else set()
    return frozenset({click.wall} | {w["id"] for w in _dicts(part_map.get("walls")) if any(seam(replace(click, wall=w["id"], id=e["id"])) in mine for e in _dicts(w.get("edges")))})


def _keys(edges: frozenset[tuple[str, str]]) -> str:
    return _listed([f"{'hole' if e.startswith('H') else 'edge'} {e} of {w}" for w, e in sorted(edges)]) if edges else "no edge"


def _along(part_map: dict[str, Any], click: Click, zero: tuple[float, float, float]) -> bool:
    wall = next((w for w in _dicts(part_map.get("walls")) if w.get("id") == click.wall), {})
    line = next((p for loop in _dicts(wall.get("loops")) for p in _dicts(loop.get("pieces")) if p.get("edge") == click.id and p.get("is") == "line"), None)
    if line is None or _vec(line.get("from_mm")) is None or _vec(line.get("to_mm")) is None:
        return False
    along = [b - a for a, b in zip(_vec(line["from_mm"]), _vec(line["to_mm"]), strict=True)]
    size = math.hypot(*along) * math.hypot(*zero)
    return size > 0 and abs(sum(a * b for a, b in zip(along, zero, strict=True))) / size >= ALIGNED


def asked_again(clicks: list[Click]) -> str:
    """What the engineer is asked when no plan keeps to the places clicked: nothing was changed, and what to say."""
    places = _listed([c.about for c in clicks])
    return (f"I could not plan this on {'the place' if len(clicks) == 1 else 'the places'} you clicked with certainty, so nothing was changed. You clicked "
            f"{places}. What goes {'there' if len(clicks) == 1 else 'on each'}, and which way (x, y or z) if it is a force?")


# ------------------------------------------------------------------------------------------------ a clicked place in a size change

_ALL = re.compile(r"\b(?:all\s+(?:of\s+them|the\s+holes|holes|\d+|two|three|four|five|six)|(?:every|each)\s+(?:hole|one)|both)\b|(?:^|[.;,]\s+)(?:yes|all)\b",
                  re.IGNORECASE)


@dataclass
class Sizes:
    """What a change of named sizes is held to: the places clicked, the description the part is drawn from, and what each of its moves
    became in the map (`features`, the drawing's own word)."""

    clicks: list[Click]
    description: dict[str, Any]
    features: dict[str, Any] | None = None

    def view(self) -> list[dict[str, Any]]:
        """The places clicked, for the planner of sizes: each in words, and the named sizes a hole is drawn with."""
        return [{"is": c.about, **({"drawn_by": sorted(self.of_hole(c)[0])} if c.kind == "hole" else {})} for c in self.clicks]

    def of_hole(self, click: Click) -> tuple[set[str], dict[str, list[str]]]:
        """The named sizes a hole's move is drawn with, and the other holes each one draws too."""
        moves = {m.get("id"): m for m in _dicts(self.description.get("moves"))}

        def move_of(feature: str) -> dict[str, Any]:
            return moves.get(feature) or moves.get(re.sub(r"\.\d+$", "", feature)) or {}

        def sizes_in(value: Any) -> set[str]:
            if isinstance(value, dict):
                own = {value["size"]} if isinstance(value.get("size"), str) else set()
                return own.union(*(sizes_in(v) for v in value.values()))
            return set().union(*(sizes_in(v) for v in value)) if isinstance(value, list) else set()

        holes = {name: f for name, f in (self.features or {}).items() if isinstance(f, dict) and f.get("is") == "hole"}
        mine = next((name for name, f in holes.items() if _vec(f.get("centre_mm")) is not None
                     and math.dist(f["centre_mm"], click.centre) <= SAME_MM), None)
        if mine is None:
            return set(), {}
        own = sizes_in({k: v for k, v in move_of(mine).items() if k not in ("id", "in")})
        return own, {size: [f"hole {f.get('hole')} of {f.get('wall')}" for name, f in holes.items() if name != mine and size in sizes_in(move_of(name))]
                     for size in own}

    def judge(self, changed: dict[str, str], sentence: str) -> tuple[list[str], str | None]:
        """Why a change of named sizes, each with its quote, is not of the place its words name, or the question it leaves. A clicked hole is
        changed by a size its own move is drawn with; where that size draws other holes too, the engineer is asked unless the words say
        all of them. A clicked edge is changed by the one size as long as it is."""
        reasons: list[str] = []
        for name, quote in changed.items():
            for click, how in _in(_around(quote, sentence, self.clicks), self.clicks):
                if how != "on":
                    continue
                if click.kind == "hole":
                    sizes, also = self.of_hole(click)
                    if name not in sizes:
                        reasons.append(f"the size {name} does not draw {click.words}, which its words name; "
                                       + (f"it is drawn by {_listed(sorted(sizes))}" if sizes else "no named size is known to draw it: ask which size changes"))
                    elif also[name] and not _ALL.search(sentence):
                        return [], (f"The size that draws {click.words} also draws {_listed(also[name])}. Should all of them change?")
                elif click.kind == "edge":
                    sizes = self.description.get("sizes") or {}
                    long = [n for n, value in sizes.items() if _number(value) is not None and abs(value - click.size) <= max(SAME_MM, 1e-4 * click.size)]
                    if long != [name]:
                        return [], f"No one named size of the part is known to be the length of {click.about}. Which size should change, and to what?"
                else:
                    return [], f"No named size of the part is known to draw {click.about}. Which size should change, and to what?"
        return list(dict.fromkeys(reasons)), None


def _around(quote: str, sentence: str, clicks: list[Click]) -> str:
    """The clauses of the sentence a quote stands in, whole: "12 mm" of "make hole H2 of W1 12 mm in diameter"."""
    at = sentence.lower().find(quote.lower())
    if at < 0:
        return quote
    held, names = sentence, _names(clicks)
    for name, _ in names:  # each name as long as it was, with nothing in it that ends a clause
        held = re.sub(_named_at(name), lambda m: "§" * len(m.group()), held, flags=re.IGNORECASE)
    cuts = [0, *(m.end() for m in _CLAUSE.finditer(held)), len(held)]
    return sentence[max(c for c in cuts if c <= at):min([c for c in cuts if c >= at + len(quote)] or [len(sentence)])]
