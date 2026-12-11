"""The design library's find (ADR-0214): the closest designs to an engineer's words, a part map our reader made, or both, each with why.

Nothing here calls a model, draws a part or computes a result; the designs found are a starting point the CAD agent proposes, dashed, and
the engineer confirms (ADR-0215). Three things are compared, each as code:

- What the words call the part. A design lists the names an engineer gives such a part (`called`: "rib", "wing rib", "c-channel",
  "box spar" ...). A name is found in the words as whole words, a plural too, and hyphens read as spaces. The part a sentence asks for is
  named first ("a flat rib ... with a hole for a spar tube" asks for a rib), so the design named earliest in the words leads.
- What the words mean, by our meaning model (ADR-0178): the closeness of the words to a design's name and description. It orders the
  designs the words name; alone it finds a design only when it is very close (`MEANING_ALONE`), since a closeness of words is no name.
- What the part is, from its map: the kind our reader gives it and the count of its walls (a design of another kind or another count of
  walls is never offered for a part map: its recipe could not draw the part), then its holes counted, then each wall's two sizes compared
  as numbers with the design's drawing (`reads_as`), largest wall to largest.

Every design found has a `score` from 0 to 1 and the reasons in plain words. The score of the words is `NAMED_FIRST` when the design is
named earliest (or `NAMED_LATER`), plus half the meaning's closeness; the score of a map is `SAME_WALLS` (the walls count the same),
`SAME_HOLES` when the holes do, plus `SIZES` times how close the sizes are; with both, their mean. None found is an answer: the CAD agent
then builds the part from moves alone.
"""

from __future__ import annotations

import math
import re
from typing import Any

from sqlalchemy import Engine

from . import design_library, meaning

MEANING_ALONE = 0.6  # a design the words do not name is found by meaning alone only this close (cosine), as "make me a wing rib" is
NAMED_FIRST = 0.5
NAMED_LATER = 0.3
SAME_WALLS = 0.3
SAME_HOLES = 0.2
SIZES = 0.5
MOST_FOUND = 8
MOST_WORDS = 4000
DECIMALS = 3


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _same_word(said: str, name: str) -> bool:
    return said == name or said in (name + "s", name + "es")


def named_at(words: str, called: list[str]) -> tuple[int, str] | None:
    """Where in the words a design is first named, as (word number, the name), or None: each name of `called` is looked for as whole
    words in order, the last of them may be plural ("ribs", "boxes"), and a hyphen is a space ("C-channel" is "c channel")."""
    said = _tokens(words)
    first: tuple[int, str] | None = None
    for name in called:
        parts = _tokens(name)
        for at in range(len(said) - len(parts) + 1):
            window = said[at:at + len(parts)]
            if window[:-1] == parts[:-1] and _same_word(window[-1], parts[-1]):
                if first is None or at < first[0] or (at == first[0] and len(parts) > len(_tokens(first[1]))):
                    first = (at, name)
                break
    return first


def _closeness(words: str, designs: list[dict[str, Any]]) -> dict[str, float] | None:
    """Each design's closeness in meaning to the words (cosine, rounded), by id; None when the meaning model is off."""
    model = meaning.model()
    if model is None:
        return None
    asked = model.vector(words)
    return {d["id"]: round(float(model.vector(f"{d['name']}. {d['words']}") @ asked), meaning.DECIMALS) for d in designs}


def _ordered(walls: list[tuple[list[float], float | None]]) -> list[tuple[list[float], float | None]]:
    """Walls as (two sizes largest first, outline fill), the walls largest first."""
    sized = [(sorted((float(a), float(b)), reverse=True), fill) for (a, b), fill in walls]
    return sorted(sized, key=lambda wall: (-wall[0][0] * wall[0][1], -wall[0][0], -wall[0][1]))


def _walls(part_map: dict[str, Any]) -> list[tuple[list[float], float | None]]:
    """A map's walls, each its two sizes and how much of its bounding rectangle its outline fills (`design_library.wall_fill`)."""
    return _ordered([(wall["size_mm"], design_library.wall_fill(wall)) for wall in part_map.get("walls", [])])


def _other_outline(theirs: list[tuple[list[float], float | None]], ours: list[tuple[list[float], float | None]]) -> bool:
    """Whether a wall's outline is another shape than the design's wall it is paired with (an L and a rectangle): no named size of the
    design's recipe changes how much of its bounding rectangle an outline fills, so such a part is not this design at other sizes."""
    return any(a is not None and b is not None and abs(a - b) > design_library.FILL_WITHIN
               for (_, a), (_, b) in zip(theirs, ours))


def _holes(part_map: dict[str, Any]) -> int:
    return sum(len(wall.get("holes") or []) for wall in part_map.get("walls", []))


def _kind(part_map: dict[str, Any]) -> str | None:
    kind = part_map.get("kind")
    return kind.get("is") if isinstance(kind, dict) else kind if isinstance(kind, str) else None


def _sizes_close(theirs: list[list[float]], ours: list[list[float]]) -> float:
    """How close two parts' walls are in size, 1 the same: one less the mean share by which each size differs, at most 1 each."""
    shares = [min(abs(a - b) / max(a, b), 1.0) if max(a, b) > 0 else 0.0
              for their, our in zip(theirs, ours) for a, b in zip(their, our)]
    return 1.0 - sum(shares) / len(shares) if shares else 0.0


def _mm(value: float) -> str:
    return f"{value:.4g}"


def _listed(walls: list[list[float]]) -> str:
    return ", ".join(f"{_mm(a)} x {_mm(b)}" for a, b in walls) + " mm"


def _by_words(words: str, designs: list[dict[str, Any]]) -> dict[str, tuple[float, list[str]]]:
    named = {d["id"]: named_at(words, d["called"]) for d in designs}
    closeness = _closeness(words, designs)
    earliest = min((found[0] for found in named.values() if found is not None), default=None)
    scored: dict[str, tuple[float, list[str]]] = {}
    for design in designs:
        found, close = named[design["id"]], None if closeness is None else closeness[design["id"]]
        if found is None and (close is None or close < MEANING_ALONE):
            continue
        why = []
        score = 0.0
        if found is not None:
            score += NAMED_FIRST if found[0] == earliest else NAMED_LATER
            why.append(f'The words name it: "{found[1]}"{"" if found[0] == earliest else ", after the part named first"}.')
        if close is not None:
            score += 0.5 * max(close, 0.0)
            if found is None:
                why.append("The words are close in meaning to what this design is, though they do not name it.")
        scored[design["id"]] = (min(score, 1.0), why)
    return scored


def _by_map(part_map: dict[str, Any], designs: list[dict[str, Any]]) -> dict[str, tuple[float, list[str]]]:
    kind, read, holes = _kind(part_map), _walls(part_map), _holes(part_map)
    walls = [sizes for sizes, _ in read]
    scored: dict[str, tuple[float, list[str]]] = {}
    for design in designs:
        reads = design.get("reads_as")
        if kind is None or reads is None or design["kind"] != kind:
            continue
        design_walls = _ordered(list(zip(reads["walls"], reads.get("fills") or [None] * len(reads["walls"]))))
        theirs = [sizes for sizes, _ in design_walls]
        if len(theirs) != len(walls) or _other_outline(read, design_walls):
            continue  # walls of another count or outlines of another shape are another part: its recipe could not draw this one
        why = [f"Our reader reads the part as a {kind}, as this design."]
        close = _sizes_close(walls, theirs)
        score = SAME_WALLS + SIZES * close
        why.append(f"{len(walls)} wall{'s' if len(walls) != 1 else ''}, as this design: the part's {_listed(walls)}, this design's "
                   f"{_listed(theirs)}{'' if close == 1 else '; its named sizes change them'}.")
        if reads["holes"] == holes:
            score += SAME_HOLES
            why.append(f"{holes} hole{'s' if holes != 1 else ''}, as this design." if holes else "No hole, as this design.")
        else:
            why.append(f"The part has {holes} hole{'s' if holes != 1 else ''}, this design {reads['holes']}.")
        scored[design["id"]] = (min(score, 1.0), why)
    return scored


def find_designs(words: str | None = None, part_map: dict[str, Any] | None = None, *, engine: Engine | None = None, actor: str = "",
                 user_email: str | None = None, limit: int = 3) -> list[dict[str, Any]]:
    """The designs closest to the words, the part map, or both, best first: each {design, name, kind, words (what it is), why, score, yours,
    named (the name the words call it by, as `named_at` found it, or None when found by meaning or by the map alone), sizes}. Ours
    to everyone; with `engine`, the requester's own designs too (never another owner's). An empty list when none is close: the part is then built from
    moves alone. Refused (ValueError) with neither words nor a map, or a limit outside 1 to `MOST_FOUND`."""
    if not words and part_map is None:
        raise ValueError("find needs the engineer's words, a part map, or both")
    if words is not None and (not isinstance(words, str) or len(words) > MOST_WORDS):
        raise ValueError(f"the words are not text of at most {MOST_WORDS} characters")
    if part_map is not None and (not isinstance(part_map, dict) or not isinstance(part_map.get("walls"), list)):
        raise ValueError("the part map is not one our reader made: it has no walls")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MOST_FOUND:
        raise ValueError(f"a find answers 1 to {MOST_FOUND} designs")
    designs = design_library.designs(engine=engine, actor=actor, user_email=user_email)
    by_words = _by_words(words, designs) if words else None
    by_map = _by_map(part_map, designs) if part_map is not None else None
    named = {d["id"]: named_at(words, d["called"]) for d in designs} if words else {}
    found = []
    for design in designs:
        parts = [scored[design["id"]] for scored in (by_words, by_map) if scored is not None and design["id"] in scored]
        if by_map is not None and design["id"] not in by_map:
            continue  # a part map's kind decides: a design of another kind is never offered for it
        if not parts:
            continue
        score = round(sum(score for score, _ in parts) / len([s for s in (by_words, by_map) if s is not None]), DECIMALS)
        found.append({"design": design["id"], "name": design["name"], "kind": design["kind"], "words": design["words"],
                      "why": [line for _, why in parts for line in why], "score": score, "yours": design["yours"],
                      "named": named[design["id"]][1] if named.get(design["id"]) else None,
                      "sizes": [{key: size[key] for key in ("name", "role", "value", "unit")} for size in design["sizes"]]})
    found.sort(key=lambda item: (-item["score"], item["design"]))
    assert all(math.isfinite(item["score"]) and 0 <= item["score"] <= 1 for item in found)
    return found[:limit]
