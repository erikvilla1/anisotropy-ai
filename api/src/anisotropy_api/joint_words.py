"""What the words beside a number say it is, for a bonded joint (ADR-0184 amendment 48), as `bolted_words` does for a bolted one, whose reading of numbers,
clauses and values nothing used is shared here. By code, from the sentence alone:

- `misread`: the values a description states under a path the sentence's own words speak against: a length as a thickness, the adhesive's thickness as a
  plate's, a strength said to be in tension as the one in shear, a strain at failure as the one past yield, a double lap as a single one, a push as a pull.
- `not_worked`: a load that peels the joint open, or a bending moment, asked back about.
- `bare_values`: the values with no unit that nothing says the unit of, asked for.
- `material_unclear`: a change to another modulus beside a material's name, where the strengths held may be the old material's: asked about.
- `rare_values`: a value few materials have, such as a plate of 70 MPa: asked about, and taken once the engineer says so or names a soft material.
- `unused`: the values the sentence writes that no step uses, which the page lists; `factors_left`: what may be a factor of safety and is not counted.

A word of the sentence never changes a value, a sign or what the joint holds. Where a word and a sign of the plan disagree the engineer is asked at once. Text is
an answer only where the page asked (`answers_to`: each question kept with the text sent after it), and a strength once stated is kept, and said to be, until the
engineer has answered that it is not known any more."""

from __future__ import annotations

import contextlib
import contextvars
import re
from math import isfinite
from collections.abc import Iterable, Iterator
from typing import Any

from anisotropy_engine.joint import _keys, stated_path
from anisotropy_engine.units import UNIT_SYSTEMS, to_si, units_of

from . import bolted_words as words
from .bolted_words import NOT_USED, Written, _alike, _clause, _of, _places, _quoted, _shown, _spans, written_in
from .message_text import LIST_REACH, REACH, ends_at, found_in

# ------------------------------------------------------------------------------------------------------------- what a value is said to be

_IS = r"\s*(?:strength|stress|allowable|ultimate)?\s*(?:\(?[A-Za-z]{1,2}\)?\s*)?(?:of|is|=|:|at)?\s*$"
_BEFORE = {
    "a length": re.compile(r"\b(?:overlap|(?:lap|bond(?:ed)?|overlap|step)\s+length|length)\s*(?:of|is|=|:)?\s*$", re.I),
    "a thickness": re.compile(r"\bthickness(?:es)?\s*(?:of|is|=|:)?\s*$", re.I),
    "in shear": re.compile(rf"\bshear(?!\s+(?:strain|modul|load|flow|strengths)){_IS}", re.I),
    "in tension": re.compile(rf"\b(?:tension|tensile)(?!\s+(?:strain|modul|load|strengths)){_IS}", re.I),
    "in compression": re.compile(rf"\bcompressi(?:on|ve)(?!\s+(?:strain|modul|load|strengths)){_IS}", re.I),
    "in peel": re.compile(rf"\bpeel{_IS}", re.I),
    "a shear modulus": re.compile(r"\b(?:shear\s+modulus|G_?(?:a|c)?)\s*(?:of|is|=|:)?\s*$"),
    "a Young's modulus": re.compile(r"\b(?:(?:[Yy]oung['’]?s|[Ee]lastic|[Tt]ensile)\s+modulus|E_?(?:a|c)?)\s*(?:of|is|=|:)?\s*$"),
}
_AFTER = {
    "a length": re.compile(r"^[\s-]*(?:long\b|(?:of\s+)?(?:overlap|lap\s+length)\b)", re.I),
    "a thickness": re.compile(r"^[\s-]*thick\b", re.I),
    "in shear": re.compile(r"^\s*(?:in\s+|of\s+)?(?:ultimate\s+)?shear\b(?!\s+(?:modul|strain|load|flow))", re.I),
    "in tension": re.compile(r"^\s*(?:in\s+|of\s+)?(?:ultimate\s+)?(?:tension|tensile)\b(?!\s+(?:modul|strain|load))", re.I),
    "in compression": re.compile(r"^\s*(?:in\s+|of\s+)?compressi(?:on|ve)\b(?!\s+(?:modul|strain|load))", re.I),
    "in peel": re.compile(r"^\s*(?:in\s+|of\s+)?peel\b", re.I),
    "a shear modulus": re.compile(r"^\s*(?:of\s+)?shear\s+modulus\b", re.I),
    "a Young's modulus": re.compile(r"^\s*(?:of\s+)?(?:young['’]?s|elastic|tensile)\s+modulus\b", re.I),
}
_LISTED = re.compile(r"\b(?:tension|tensile|shear|compression|compressive|peel)\b[\s,/]*(?:and\s+)?(?:\w+\s+)?\b(?:tension|tensile|shear|compression|compressive|peel)\b", re.I)
# Which of those words a path takes, and what the path is in words; a path that is not here is held to none of them.
_LENGTHS, _THICK = ({"a length"}, "a length along the load"), ({"a thickness"}, "a thickness")
_TAKES: dict[tuple[str, str], tuple[set[str], str]] = {
    ("steps", "length"): _LENGTHS, ("steps", "half_length"): _LENGTHS, ("adhesives", "thickness"): _THICK, ("adherends", "ply_thickness"): _THICK,
    **{("steps", f"{side}_{half}thickness"): _THICK for side in ("load_in", "load_out") for half in ("", "half_")},
    ("adhesives", "shear_strength"): ({"in shear"}, "a strength in shear"), ("adhesives", "peel_strength"): ({"in peel", "in tension"}, "a strength in peel"),
    ("adhesives", "shear_modulus"): ({"a shear modulus", "in shear"}, "a shear modulus"), ("adhesives", "tensile_modulus"): ({"a Young's modulus", "in tension"}, "a Young's modulus"),
    ("adherends", "tension_strength"): ({"in tension"}, "a strength in tension"), ("adherends", "compression_strength"): ({"in compression"}, "a strength in compression"),
    ("adherends", "modulus"): ({"a Young's modulus", "in tension", "in compression"}, "a Young's modulus"), ("adherends", "shear_modulus"): ({"a shear modulus", "in shear"}, "a shear modulus")}
_GLUE = re.compile(r"\b(?:adhesives?|glues?|pastes?|bond\s*lines?|glue\s*lines?|film)\b", re.I)
_GLUE_TOO = re.compile(r"\b(?:adhesives?|glues?|pastes?|bond\s*lines?|glue\s*lines?|film|epox(?:y|ies)|resin|acrylic|polyurethane|silicone|sealant|cement|tape|solder|braze|bond(?:ed|ing)?|layer)\b", re.I)
_PLATE = re.compile(r"\b(?:plates?|sheets?|skins?|straps?|laminates?|patch(?:es)?|adherends?|bars?|panels?|doublers?|webs?|flanges?|alumini?um|steel|titanium|carbon|glass)\b", re.I)


_ASKED: contextvars.ContextVar[tuple[tuple[str, str], ...]] = contextvars.ContextVar("joint_questions_asked", default=())


@contextlib.contextmanager
def answers_to(asked: list[tuple[str, str]] | None) -> Iterator[None]:
    """While this holds, the sentence is one whose questions the page asked back, `asked`: each with the text the engineer sent after it. Nothing else in a
    sentence is read as an answer."""
    token = _ASKED.set(tuple(asked or ()))
    try:
        yield
    finally:
        _ASKED.reset(token)


def told(about: re.Pattern[str] | str) -> str:
    """The engineer's last answer to a question the page asked: that very question, or one that matches; empty where none was asked."""
    return next((answer for question, answer in reversed(_ASKED.get()) if (question == about if isinstance(about, str) else about.search(question))), "")


def told_all() -> tuple[tuple[str, str], ...]:
    """Every question the page asked of this message, with its answer, in their order."""
    return _ASKED.get()


def answer_text(answer: str) -> str:
    """An answer as its forms are written: small letters, one apostrophe and one minus, single spaces, no stop at its end."""
    return re.sub(r"\s+", " ", answer.lower().replace("’", "'").replace("−", "-").replace("–", "-")).strip(" .!,;")


def _affirmed(answer: str) -> str:
    """An answer without what it denies: "the length, not the thickness" says the length."""
    return re.sub(r"(?:\b(?:not|no|never|neither|nor|rather than|instead of)\b|n['’]t\b)[^,.;]*", " ", answer, flags=re.I)


def _told_of(entry: dict[str, Any], ask: str) -> str:
    """The answer to a question about a value: `ask`, or another that writes it."""
    return told(ask) or told(re.compile(rf"(?<![\d.]){re.escape(_shown(entry))}(?![\w])"))


def _key(entry: dict[str, Any]) -> tuple[str, str] | None:
    found = stated_path(entry["path"])
    return None if found is None else (found[0], found[2])


_SENSE_WORD = r"(?:tension|tensile|shear|compression|compressive|peel)"
_IN_SEVERAL = re.compile(rf"\s*(?:both\s+)?(?:in\s+|of\s+)?(?:both\s+)?{_SENSE_WORD}(?:\s*(?:,\s*(?:and\s+|or\s+)?|/|\band\b|\bor\b)\s*(?:in\s+)?{_SENSE_WORD})+\b(?!\s+(?:modul|strain|load))", re.I)
_SIZES = {"a length", "a thickness"}


def _said_to_be(sentence: str, place: Written) -> set[str]:
    if several := _IN_SEVERAL.match(sentence, place.stop):  # "250 MPa in tension and compression"
        return {next(name for name in ("in tension", "in shear", "in compression", "in peel") if name[3:8] == word[:5].lower()) for word in re.findall(_SENSE_WORD, several.group(), re.I)}
    clause = _clause(sentence, place)
    before = {name for name, pattern in _BEFORE.items() if pattern.search(clause.before)}
    after = {name for name, pattern in _AFTER.items() if pattern.search(clause.after)}
    if _LISTED.search(sentence[max(0, place.start - 60):place.start]):  # "strengths in shear and in peel of 35 and 50 MPa"
        before = set()
    if place.quantity:  # "plates of 70 GPa overlap by 25 mm": no modulus is a length
        before, after = ({name for name in names if (name in _SIZES) == (place.quantity == "length")} for names in (before, after))
    return after or before


_NAMED_AGAIN = {"a length": r"length|long|overlap", "a thickness": r"thick", "in shear": r"shear", "in tension": r"tensi", "in compression": r"compress", "in peel": r"peel",
                "a shear modulus": r"shear", "a Young's modulus": r"young|elastic|tensile"}


def _exchanged(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[tuple[str, str]]:
    """The values stated under one path while every place that writes them says they are another thing."""
    out = []
    for entry in entries:
        takes, places = _TAKES.get(_key(entry) or ("", "")), _places(entry, written)
        if takes is None or not places:
            continue
        said = [_said_to_be(sentence, place) for place in places]
        if any(not found or found & takes[0] for found in said):
            continue
        names = " and ".join(sorted(set().union(*said)))
        ask = f"Is {_shown(entry)} {takes[1]}, or {'a value ' if names.startswith('in ') else ''}{names}?"
        if re.search("|".join((r"\bboth\b", *(_NAMED_AGAIN[name] for name in takes[0]))), _affirmed(_told_of(entry, ask)), re.I):
            continue
        out.append((f"{_shown(entry)} is written as {names}, not as {takes[1]} ({entry['path']})", ask))
    return out


def _wrong_owner(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[tuple[str, str]]:
    """A value written of the adhesive alone and stated of an adherend; and, beside such a one, a value of an adherend stated of the adhesive. An adherend's
    alone is no fault: a sentence has more names for what is between the plates than are listed here."""
    glued, plated = [], []
    for entry in entries:
        key, places = _key(entry), _places(entry, written)
        if key not in _TAKES or not places or key[1] in ("length", "half_length"):
            continue
        clauses = [_clause(sentence, place).text for place in places]
        ask = f"Is {_shown(entry)} the adhesive's value or a plate's?"
        if re.search(r"\b(?:adhesive|glue|paste|epoxy|bond\s*line|plates?|adherends?)\b", _affirmed(_told_of(entry, ask)), re.I):
            continue
        if key[0] != "adhesives" and all(_GLUE.search(text) and not _PLATE.search(text) for text in clauses):
            glued.append((f"{_shown(entry)} is written of the adhesive, not of an adherend ({entry['path']})", ask))
        if key[0] == "adhesives" and all(_PLATE.search(text) and not _GLUE_TOO.search(text) for text in clauses):
            plated.append((f"{_shown(entry)} is written of an adherend, not of the adhesive ({entry['path']})", ask))
    return [*glued, *plated] if glued else []


_PAST_YIELD = re.compile(r"\b(?:plastic\w*|past|beyond|after|post)\b", re.I)
_AT_FAILURE = re.compile(r"\b(?:fail\w*|break\w*|rupture\w*|ultimate|total|maximum)\b[^,.;]{0,30}\bstrains?\b(?:\s+\w+){0,3}\s*(?:=|:)?\s*$|\bstrains?\s+(?:at|to)\s+(?:failure|break|rupture)\s*(?:of|is|=|:)?\s*$", re.I)
_TO_FAILURE = re.compile(r"^\s*(?:(?:shear\s+)?strain\s+)?(?:at|to)\s+(?:failure|break|rupture)\b|^\s*(?:shear\s+)?(?:failure|ultimate|total)\s+strain\b", re.I)


def _whole_strain(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[tuple[str, str]]:
    out = []
    for entry in entries:
        if _key(entry) != ("adhesives", "plastic_strain") or not (places := _places(entry, written)):
            continue
        ask = f"Is {_shown(entry)} the adhesive's whole shear strain at failure, or only the part past yield?"
        clauses = [_clause(sentence, place) for place in places]
        if not _PAST_YIELD.search(_affirmed(_told_of(entry, ask))) and all((_AT_FAILURE.search(c.before) or _TO_FAILURE.search(c.after)) and not _PAST_YIELD.search(c.text) for c in clauses):
            out.append((f"{_shown(entry)} is written as the whole strain at failure, not the part past yield: state it as {entry['path'].rpartition('.')[0]}.failure_strain", ask))
    return out


_DOUBLE = re.compile(r"\bdouble[\s-]+(?:lap|strap|shear)\b", re.I)
_NOT_DOUBLE = re.compile(r"\bsingle\b|\bhalf\b|\bhalves\b|\bsymmetr\w+|\bnot\s+a\s+double\b", re.I)


def _one_for_two(entries: list[dict[str, Any]], sentence: str, whole: bool) -> list[tuple[str, str]]:
    paths = [str(entry["path"]) for entry in entries]
    if not whole or "middle" in paths or "doubler" in paths or any("half" in path for path in paths) or any(entry.get("worked") for entry in entries) \
            or not _DOUBLE.search(sentence) or _NOT_DOUBLE.search(sentence):
        return []
    return [("the sentence gives a double lap, whose middle adherend has a bond on each face, and the description is of a single one: state middle as load_in or load_out, whichever is in the middle",
             "Is it a double lap, with one plate between two others, or a single lap of two plates?")]


# --------------------------------------------------------------------------------------------------------------------------------- a push

_SENSES = r"(?:compressi(?:on|ve)|tensi(?:on|le))"
_STRENGTH_IN = re.compile(rf"\d\s*(?:[kMG]?Pa|[kM]?si)\s+(?:(?:is\s+)?(?:their|its|the)\s+strength\s+)?in\s+(?:\w+\s+)?{_SENSES}\b(?:\s*(?:,|/|and|or)\s*(?:in\s+)?{_SENSES}\b)*|\b(?:strengths?|allowables?|moduli|modulus)\b[^.;?\d]{{0,40}}\b{_SENSES}\b|\b{_SENSES}\s+(?:\w+\s+)?(?:strengths?|allowables?|modulus|moduli)\b", re.I)
_PUSH = re.compile(r"\bcompress\w*|\bpush\w*", re.I)
_PULL = re.compile(r"\bpull\w*|\btensi(?:on|le)\b", re.I)
# what a push may be of that is not the load: the glue, or the plates while it cures; the bonded joint itself is neither
_OF_THE_BOND = re.compile(r"\b(?:(?:adhesive|glue|paste|epoxy|resin|film|layer|bond\s*line|glue\s*line)s?(?!\s+(?:\w+\s+)?(?:joint|lap|plate)s?\b)|cur(?:e|ed|ing)|clamp\w*|autoclave|vacuum|press(?:ed|ing)?|tooling|assembl\w+)\b", re.I)
SENSE = "applied.sense"  # the plan's own word for which way the load goes, where the sentence speaks of a push; the engine never sees it
SENSE_ASKED = 'Is the joint pushed or pulled by its load? Answer "pushed" or "pulled".'


_WAY = r"(?:(?:pushe[ds]|a push|push|(?:in )?compression)|(?:pull(?:ed|s)?|a pull|(?:in )?tension))"
# the whole of an answer, and nothing beside it: "Pulled.", "It is pushed, not pulled.", "In compression.", "-300 N/mm" (amendment 48)
_SENSE_ANSWER = re.compile(rf"(?:yes\W+|no[,.;] ?)?(?:(?:it|that|the joint|the load)(?:'s| is)? )?(?P<not>not )?(?:being )?(?P<way>{_WAY})(?P<other>,? (?:(?:and|but) )?(?:not |rather than |instead of )(?P<denied>{_WAY}))?(?P<then>,? (?:but |it is |it's )?(?P<instead>{_WAY}))?"
                           r"(?: by (?:its|the) load)?(?: (?:with|by|at) \d[\d.,]* ?(?:k?n(?:/m{1,2})?|lbf?(?:/in)?|kips?(?:/in)?))?")
_SIGNED_LOAD = re.compile(r"(?:(?:it is|it's|the load is) )?(?P<sign>[-+]) ?\d[\d.,]* ?(?:k?n(?:/m{1,2})?|lbf?(?:/in)?|kips?(?:/in)?)?")


def sense_told() -> str | None:
    """What the engineer, asked if the load pushes or pulls, has answered: "push", "pull" ("Not pushed." is a pull), or "unread" where the text is no answer to
    that question, so it is asked again; None where it was not asked."""
    if not (answer := answer_text(told(SENSE_ASKED))):
        return None
    if signed := _SIGNED_LOAD.fullmatch(answer):
        return "push" if signed["sign"] == "-" else "pull"
    if not (found := _SENSE_ANSWER.fullmatch(answer)):
        return "unread"
    ways = {("push" in word or "compress" in word) != denied for word, denied in ((found["way"], bool(found["not"])), (found["denied"], True), (found["instead"], False)) if word}
    return "unread" if len(ways) != 1 else "push" if ways.pop() else "pull"


def pushed(sentence: str) -> bool:
    """Whether the sentence speaks of a push or of something compressed, and of no pull. It may be the load, or the paste in its cure: that is asked."""
    if (said := sense_told()) in ("push", "pull"):
        return said == "push"
    rest = _STRENGTH_IN.sub(" ", sentence)
    return bool(_PUSH.search(rest)) and not _PULL.search(rest)


def _of_the_load(entry: dict[str, Any], sentence: str, written: list[Written]) -> list[str]:
    """The sentences that write a load's own number, without the strengths in them."""
    ends = [0, *(m.end() for m in re.finditer(r"[;?!]|\.(?!\d)", sentence)), len(sentence)]
    return [_STRENGTH_IN.sub(" ", next(sentence[a:b] for a, b in zip(ends, ends[1:]) if a <= place.start < b)) for place in _places({**entry, "value": abs(entry["value"])}, written)]


def _push_of_the_load(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> tuple[bool, bool]:
    """Whether the sentence that gives the load's own number speaks of a push, and whether that push may be of the glue or the cure instead."""
    loads = [entry for entry in entries if entry["path"] in ("applied.load", "applied.force") and isinstance(entry["value"], (int, float))]
    texts = [text for entry in loads for text in _of_the_load(entry, sentence, written)]
    own = [text for text in texts if _PUSH.search(text) and not _PULL.search(text)]
    return bool(own), any(_OF_THE_BOND.search(text) for text in own)


def _push_as_pull(entries: list[dict[str, Any]], sentence: str, written: list[Written], held: dict[str, Any], sense: str | None) -> list[tuple[str, str]]:
    """A load that pulls while the sentence speaks of a push, or that pushes where the push may be of something else: the plan says which it is, and where
    the words round the load leave that open the engineer does."""
    loads = [entry for entry in entries if entry["path"] in ("applied.load", "applied.force") and isinstance(entry["value"], (int, float))]
    load = (held.get("applied") or {}).get("load")
    said = sense_told()
    if said == "unread":
        return [(f"the engineer's words after the question are no answer to it, so ask again: {SENSE_ASKED}", SENSE_ASKED)] if any(entry["value"] for entry in loads) or not loads and load else []
    if said:
        signed = [entry for entry in loads if entry["value"] and (entry["value"] < 0) != (said == "push")]
        turned = not loads and said == "push" and load is not None and load > 0
        return [(f"asked, the engineer says that the load is a {said}: {signed[0]['path'] if signed else 'applied.load'} is {'below' if said == 'push' else 'above'} zero", SENSE_ASKED)] if signed or turned else []
    own, unsure = _push_of_the_load(entries, sentence, written)
    if not own and sense and any(entry["value"] and (entry["value"] < 0) != (sense == "push") for entry in loads):
        return [(f"the plan states {SENSE} as {sense} and the load {'above' if sense == 'push' else 'below'} zero: a push is below zero and a pull above it", SENSE_ASKED)]
    if not own and not pushed(sentence):
        if any(entry["value"] < 0 and all(_PULL.search(text) and not _PUSH.search(text) for text in _of_the_load(entry, sentence, written) or [""]) for entry in loads):
            return [("the sentence speaks of a pull, and the load stated is below zero, which is a push", SENSE_ASKED)]
        return []
    if any(entry["value"] < 0 for entry in loads):
        elsewhere = [part for part in re.split(r"[;?!]|\.(?!\d)", _STRENGTH_IN.sub(" ", sentence)) if _PUSH.search(part)]
        if own and not unsure or not own and sense == "push" and not all(_OF_THE_BOND.search(part) for part in elsewhere):
            return []
        return [(f"the sentence speaks of a push that may not be the load's: state {SENSE} as push where the load is one, or the load above zero", SENSE_ASKED)]
    if not loads and (load is None or load <= 0) or loads and not any(entry["value"] > 0 for entry in loads):
        return []
    if sense == "pull" and not own:
        return []
    said = f"{loads[0]['path']} is -{_shown(loads[0])}" if loads else f"applied.load is -{load:g}"
    return [(f"the sentence speaks of a push. Where the load pushes the joint it is below zero: {said}. Where it pulls, and the push is of something else, state {SENSE} as pull", SENSE_ASKED)]


PUSH_ASKED = "How large is the push on the joint? It can buckle before its adhesive fails, and buckling is not checked here."


def push_unstated(table: dict[str, Any], sentence: str, sense: str | None = None) -> bool:
    """A push with no size: its answers would be a pulled joint's, with nothing that says it may buckle."""
    applied = table.get("applied") or {}
    return sense != "pull" and pushed(sentence) and "load" not in applied and "shear" not in applied


def misread(entries: list[dict[str, Any]], sentence: str, whole: bool, held: dict[str, Any], sense: str | None = None) -> list[tuple[str, str]]:
    """Why the values of a description are not what the sentence says they are, each in words for the model's one more try, with what is asked of the engineer
    where that try says the same."""
    written = written_in(sentence)
    exchanged = _exchanged(entries, sentence, written)
    return [*exchanged, *([] if exchanged else _wrong_owner(entries, sentence, written)), *_whole_strain(entries, sentence, written), *_one_for_two(entries, sentence, whole),
            *_push_as_pull(entries, sentence, written, held, sense), *_spread_wider(entries, sentence)]


_FORCE = r"\d[\d.,]*\s*(?:k?N|kips?|lbf?|pounds?|tonnes?)\b(?!\s*/)"
_EACH = r"\b(?:each|every|per|any)\s+(?:(?:strip|bay|slice|segment|length|part)\s+(?:of\s+)?)?(?P<size>\d[\d.]*)\s*(?P<unit>mm|millimet(?:re|er)s?|cm|m|in(?:ch(?:es)?)?|ft)\b"
_FORCE_ON_EACH = (re.compile(rf"{_FORCE}[^.;,?!]{{0,40}}?{_EACH}", re.I), re.compile(rf"{_EACH}[^.;,?!]{{0,40}}?{_FORCE}", re.I))


def _on_each(sentence: str) -> tuple[float, str] | None:
    """The width in metres that the sentence puts a force on each of ("30 kN on each strip of 100 mm"), and as it writes it."""
    found = next((found for pattern in _FORCE_ON_EACH if (found := pattern.search(sentence))), None)
    if found is None:
        return None
    metres = {**dict.fromkeys(("mm", "millimetre", "millimetres", "millimeter", "millimeters"), 1e-3), "cm": 1e-2, "m": 1.0, "ft": 0.3048}
    try:
        return float(found["size"].rstrip(".")) * metres.get(found["unit"].lower(), 0.0254), f"{found['size']} {found['unit']}"
    except ValueError:
        return None


def _width_stated(entries: list[dict[str, Any]]) -> float | None:
    """A description's width in metres; None with no unit, or one no length has, which is refused where units are read."""
    width = next((entry for entry in entries if entry["path"] == "applied.width"), {})
    try:
        return to_si(float(width["value"]), width["unit"], "length")
    except (KeyError, TypeError, ValueError):
        return None


def _spread_wider(entries: list[dict[str, Any]], sentence: str) -> list[tuple[str, str]]:
    """A force the sentence puts on each 100 mm of a joint 500 mm wide, stated with the 500: five times too low per unit width."""
    stated = {entry["path"]: entry for entry in entries}
    if not {"applied.force", "applied.width"} <= stated.keys() or (found := _on_each(sentence)) is None or (taken := _width_stated(entries)) is None:
        return []
    (each, size), width = found, stated["applied.width"]
    if abs(each - taken) <= 1e-6 * each:
        return []
    said = f"{float(width['value']):g} {width['unit']}"
    ask = f"Is the force on each {size} of the joint's width, or on all {said} of it?"
    if _ALL_OF_IT.search(_affirmed(told(ask) or told(re.compile(r"\bforce is on\b|\bon each\b", re.I)))):
        return []
    return [(f"the sentence puts the force on each {size} of the joint's width, so applied.width, the width that force acts on, is {size} and not {said}", ask)]


# --------------------------------------------------------------------------------------------------------------------- loads not worked here

_ACROSS = r"(?:normal|perpendicular|at\s+right\s+angles|square)\s+to\s+the\s+(?:bond\w*|joint|overlap|plates?|surface|lap)"
_PEELED = re.compile(r"\b(?:is|are|being|gets?|be)\s+peeled\b|\b(?:loaded|load)\s+in\s+peel\b|\bT-?peel\b|\bcleavage\s+(?:load|force)", re.I)
_PEELS = re.compile(rf"\bpull(?:s|ed|ing)?\s+(?:it\s+|them\s+|the\s+\w+\s+)?(?:up|off|away)\b|\bpeel(?:s|ed|ing)?\s+(?:it|them|the\s+\w+|off|up|back|away|open|with|by|under|at)\b|\bpeel(?:ing)?\s+(?:load|force)\b|\b{_ACROSS}|\bout[\s-]of[\s-]plane\b|\blift(?:s|ed|ing)?\s+(?:up|off|away)\b", re.I)
_MOMENT = re.compile(r"\d\s*(?:k?N\s?[·*⋅.\s-]\s?m{1,2}|k?Nm{1,2}|(?:in|ft)[·*⋅\s.-]{1,2}(?:lbf?|kips?)|(?:lbf?|kips?)[·*⋅\s-]{1,2}(?:in|ft))\b(?!\s+(?:wide|long|of\s+width|thick))"
                     r"|\bbending\s+(?:load|force)\s+of\s+[\d.]+", re.I)
_ALONG_ONLY = re.compile(r"\b(?:only|just)\b[^.?!]{0,30}\balong\s+(?:the\s+joint|its\s+length|it)\b|\balong\s+the\s+joint\s+(?:only|alone|instead)\b|\b(?:leave|ignore|forget|without|drop)\s+(?:out\s+)?the\s+(?:\w+\s+)?(?:moment|peel\w*|bending)\b", re.I)
_AGREED = re.compile(r"^\s*(?:yes|yeah|yep|ok(?:ay)?|sure|please\s+do|go\s+ahead|do\s+(?:that|so|it))\b", re.I)
_ALONG_ASKED = re.compile(r"\bloads? along\b", re.I)
PEEL_ASKED = "A load that pulls the joint open is not worked here, only loads along it. Should I work it under its loads along the joint alone?"
MOMENT_ASKED = "A bending moment put on the joint is not worked here, only loads along it. Should I work it under its loads along the joint alone?"


def _clause_at(sentence: str, start: int, stop: int) -> str:
    return _clause(sentence, Written(start, stop, "", 0.0, 0.0)).text.strip()


def _opening(sentence: str) -> tuple[str, str, str] | None:
    """A peeling load or a moment the sentence puts on the joint: its clause, why the plan does not stand and what is asked back."""
    if found := _MOMENT.search(sentence):
        return _clause_at(sentence, found.start(), found.end()), "the sentence puts a bending moment on the joint, which is not worked here, so ask", MOMENT_ASKED
    for found in (*_PEELED.finditer(sentence), *_PEELS.finditer(sentence)):
        clause = _clause_at(sentence, found.start(), found.end())
        if found.re is _PEELED or any(w.quantity in ("force", "line") for w in written_in(clause)):
            return clause, "the sentence puts a load on the joint that peels it open, which is not worked here, so ask", PEEL_ASKED
    return None


def not_worked(sentence: str) -> tuple[str, str] | None:
    """Why a plan of a joint that is peeled or bent by its load does not stand, and what is asked back; None where it gives no such load, or where the
    one asked has said that the loads along the joint are meant alone."""
    found = _opening(sentence)
    return None if found is None or _ALONG_ONLY.search(sentence) or _AGREED.search(told(_ALONG_ASKED)) else found[1:]


# --------------------------------------------------------------------------------------------------------------------- values with no unit

_NAMED_UNITS = re.compile(r"\bunits?\b[^.;?]{0,40}\b(?:mm|in(?:ch(?:es)?)?|N|k?N/mm|[MG]Pa|psi|ksi|lbf?|SI|US)\b|\b(?:SI|US|metric|imperial|English|consistent)\s+units\b"
                          r"|\b(?:mm|in)\s*(?:,|/|and|-)\s*(?:k?N|lbf?)\s*(?:,|/|and|-)\s*(?:and\s+)?(?:[MG]Pa|psi|ksi)\b|\b(?:mm\s*(?:-|,|and)\s*(?:MPa|N)|in\s*(?:-|,|and)\s*(?:psi|ksi|lbf?))\b"
                          r"|\b(?:all|every|lengths?|dimensions?|stresses|strengths?|moduli|values)\b[^.;?\d]{0,30}\b(?:is|are|being|given)?\s*in\s+(?:mm|in(?:ch(?:es)?)?|[MG]Pa|psi|ksi|Msi)\b", re.I)
_RUN_ON = re.compile(r"\s*(?:,\s*(?:and|or)?|and|or|to|by|[-–x×/])\s*(?=[\d.])", re.I)
_CHANGED_BY = 10.0  # a bare value beside the one it takes the place of: further from it than this, it is not taken in the same unit


def _runs_to_a_unit(place: Written, written: list[Written], sentence: str) -> bool:
    """Whether a number is one of a list or a range whose last writes the unit: "plates of 3 and 4 mm"."""
    if place.quantity:
        return True
    after = next((w for w in written if w.start >= place.stop), None)
    return after is not None and bool(_RUN_ON.fullmatch(sentence[place.stop:after.start])) and _runs_to_a_unit(after, written, sentence)


def _held_at(held: dict[str, Any], path: str) -> float | None:
    table, index, key = stated_path(path)
    row: Any = held.get(table)
    if isinstance(row, list):
        row = row[0] if index == "all" and row else row[index - 1] if isinstance(index, int) and index <= len(row) else None
    elif index is not None and isinstance(row, dict):
        row = row.get(index)
    value = row.get(key) if isinstance(row, dict) else None
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def bare_values(entries: list[dict[str, Any]], sentence: str, whole: bool, held: dict[str, Any]) -> list[dict[str, Any]]:
    """The lengths, stresses and loads stated with no unit that nothing in the sentence tells the unit of. A length is in the one unit the sentence's other
    lengths are in where that is the joint's own; a value that takes the place of one of its size is in that one's."""
    if _NAMED_UNITS.search(sentence):
        return []
    written, out = written_in(sentence), []
    units = next((entry["value"] for entry in entries if entry["path"] == "units"), "mm-MPa" if whole else held.get("units", "mm-MPa"))
    own = UNIT_SYSTEMS[units]["length"][1] if units in UNIT_SYSTEMS else None
    lengths = {entry["unit"] for entry in entries if entry["unit"] and (key := _key(entry)) and _kind(key) == "length"}
    for entry in entries:
        key = _key(entry)
        if key is None or entry["unit"] is not None or entry.get("worked") or isinstance(entry["value"], (bool, str)) or not entry["value"]:
            continue
        kind = _kind(key)
        if kind not in ("length", "modulus", "stress", "N"):
            continue
        places = [w for w in written if words._alike(w.bare, abs(float(entry["value"])))]
        if not places or any(_runs_to_a_unit(place, written, sentence) for place in places):
            continue
        before = None if whole else _held_at(held, entry["path"])
        if kind == "N" and "force_on" in (held.get("applied") or {}) and not whole:  # the load before was a total force, so what a bare number is of is not known
            before = None
        elif before and 1 / _CHANGED_BY <= abs(entry["value"] / before) <= _CHANGED_BY:
            continue
        if kind == "length" and not before and (lengths == {own} or not whole and not lengths):
            continue
        out.append(entry)
    return out


def _kind(key: tuple[str, str]) -> str | None:
    table, name = key
    kind = {"applied": {"load": "N", "shear": "N", "width": "length"}, "bondline": {"from": "length", "to": "length"}}.get(table, {}).get(name)
    if table in ("adherends", "steps", "adhesives"):
        kind = _keys(table).get(name)
    return "length" if kind == "position" else kind


_ITS = {"adhesives": "the adhesive's", "adherends": "an adherend's", "steps": "the overlap's", "applied": "the load's", "bondline": "the bondline's"}


def units_asked(bare: list[dict[str, Any]]) -> str:
    named = list(dict.fromkeys(("the load" if (key := _key(entry)) == ("applied", "load") else f"{_ITS.get(key[0], 'the')} {key[1].replace('_', ' ')}") + f" ({entry['value']:g})" for entry in bare))
    if len(named) > 3:
        return "Which units are these values in?"
    return f"Which unit is {named[0]} in?" if len(named) == 1 else f"Which units are {', '.join(named[:-1])} and {named[-1]} in?"


# ------------------------------------------------------------------------------------------------------------ whose width a force is on

_ITS_WIDTH = re.compile(r"\b(?:it|this|(?:the|this)\s+(?:\w+\s+)?(?:joint|lap|bond))\s+(?:is|['’]s)\s+(?:[\d.]+\s*[A-Za-z]+\s+long\s*(?:,|and)\s*)?[\d.]+\s*-?\s*(?:mm|cm|m|in(?:ch(?:es)?)?)\s+wide\b", re.I)
_MAYBE_A_PART = re.compile(r"\b(?:specimens?|coupons?|test\s+pieces?|samples?|between|real|actual|full[\s-]size|typical|bays?)\b", re.I)
_ALL_OF_IT = re.compile(r"\b(?:whole|entire|full)\s+(?:joint|lap|width)\b|\bin\s+(?:all|total)\b|\baltogether\b|\btotal\s+(?:load|force)\b", re.I)
_A_STRIP = re.compile(r"\b(?:each|every|per|any|strips?|bays?|slices?|segments?)\b", re.I)


_THE_WHOLE_JOINTS = re.compile(r"(?:(?:it|that)(?:['’]s|\s+is)\s+)?(?:(?:for|of|on)\s+)?(?:the\s+)?(?:whole|entire|full)\s+joint(?:['’]s)?", re.I)


def whose_width(entries: list[dict[str, Any]], sentence: str, held: dict[str, Any]) -> list[dict[str, Any]]:
    """The entries with whose width a total force is on, as a bolted joint's is read (`bolted_planner._width_is`): "30 kN on a joint 100 mm wide" is all of
    it, "30 kN on every 100 mm" a load per unit width, and any other wording is asked about once the joint has another width; the answer to that
    question, which the page sends after the message it was asked of, settles it."""
    from .bolted_planner import _ANSWERS, _width_is  # that module reads names and units by this one's planner, so it is loaded first

    entries = [entry for entry in entries if entry["path"] != "applied.force_on"]
    paths = {entry["path"] for entry in entries}
    on = lambda value: {"path": "applied.force_on", "value": value, "unit": None}  # noqa: E731
    if {"applied.force", "applied.width"} <= paths:
        said = next((entry["value"] for entry in _width_is(entries, sentence, {}) if entry["path"] == "applied.width_is"), "joint")
        if said == "joint" and _MAYBE_A_PART.search(sentence):
            said = "unclear"
        elif said not in ("joint", "strip"):
            each, taken = _on_each(sentence), _width_stated(entries)
            said = "strip" if each and taken and abs(each[0] - taken) <= 1e-6 * taken else "joint" if _ITS_WIDTH.search(sentence) and not _A_STRIP.search(sentence) else "unclear"
        return [*entries, on(said)]
    had = held.get("applied") or {}
    if "applied.load" in paths or had.get("force_on") not in ("unclear", "strip"):
        return entries
    last = re.sub(r"^Whether\b[^:]*:\s*", "", re.split(r"(?<=[.?!])\s+", sentence.strip())[-1]).strip().rstrip(".!").strip()
    said = [(name, found) for name, pattern in _ANSWERS if (found := pattern.fullmatch(last))]
    strip = had.get("strip", had.get("width"))
    if len(said) == 1:
        number = said[0][1].groupdict().get("strip")
        return entries if number and strip and abs(float(number) - strip) > 1e-6 * strip else [*entries, on(said[0][0])]  # "on each 50 mm", where each 100 mm was asked about
    if _THE_WHOLE_JOINTS.fullmatch(last):
        return [*entries, on("joint")]
    if "applied.force" in paths and _ALL_OF_IT.search(sentence) and not _A_STRIP.search(sentence):
        return [*entries, on("joint")]
    return entries


# ------------------------------------------------------------------------------------------------------------------ values few materials have

_SOFT = re.compile(r"\b(?:foams?|balsa|cork|rubber\w*|elastomer\w*|honeycomb|cores?|polyurethane|polyethylene|LDPE|HDPE|PTFE|wood|gel)\b", re.I)
_JOINED_HOT = re.compile(r"\b(?:braz\w+|solder\w*|weld\w*)\b", re.I)
_CONFIRMED = re.compile(r"\b(?:yes|yeah|yep|right|correct|really|indeed|it\s+is|they\s+are)\b", re.I)


def rare_values(entries: list[dict[str, Any]], sentence: str, whole: bool, held: dict[str, Any]) -> tuple[str, str] | None:
    """A plate softer than 100 MPa or an adhesive stronger than 150 MPa in shear, which are more often a unit mistaken than a foam or a braze: asked about, unless
    the sentence names such a material or the engineer has said that it is right. It is no check of a unit: 20 ksi written for 20 MPa passes it."""
    units = next((entry["value"] for entry in entries if entry["path"] == "units"), "mm-MPa" if whole else held.get("units", "mm-MPa"))
    for entry in entries:
        key = _key(entry)
        if key not in (("adherends", "modulus"), ("adhesives", "shear_strength")) or not isinstance(entry["value"], (int, float)) or units not in UNIT_SYSTEMS:
            continue
        soft = key[0] == "adherends"
        size = to_si(entry["value"], entry["unit"], _kind(key)) if entry["unit"] in units_of(_kind(key)) else entry["value"] * UNIT_SYSTEMS[units][_kind(key)][0]
        if (size < 1e8 and not _SOFT.search(sentence)) if soft else (size > 150e6 and not _JOINED_HOT.search(sentence)):
            what, than = ("a plate's modulus", "below a metal's or a composite's") if soft else ("the adhesive's shear strength", "above a glue's")
            ask = f"Is {what} really {_shown(entry)}, which is far {than}?"
            answer = _told_of(entry, ask)
            others = [number for number in re.findall(r"\d+(?:\.\d+)?", answer) if float(number) != abs(entry["value"])]  # "It is 35 MPa." of 35 GPa: see the unit
            if _CONFIRMED.search(answer) and not others and (_shown(entry) in answer or not re.search(r"\d", answer)) and not re.search(r"\b(?:no|not|wrong)\b|n['’]t\b", answer, re.I):
                continue
            return f"{_shown(entry)} is far {than}: ask whether it is right", ask
    return None


# ------------------------------------------------------------------------------------------------------------------ values nothing used

_INTERVAL = re.compile(r"(?:(?<![\d.])[\d.]++\s*[A-Za-z]*\s*[<≤>≥]=?\s*)?\b[A-Za-z]\s*[<≤>≥]=?\s*[\d.]+\s*[A-Za-z]*")  # "0 < x < 70 mm" says where, not what


def _ends(steps: Any) -> list[float]:
    """Where each step ends along the bond, the last of them the whole overlap, in the joint's own unit."""
    out, at = [], 0.0
    for step in steps or []:
        at += step.get("length") or 0.0
        out.append(at)
    return out


# ---- what may be a factor of safety (amendment 50): `bolted_words.left_over`, told what a bonded joint counts

_COUNTS = r"(?:steps?|pl(?:y|ies)|layers?|adhesives?|glues?|adherends?|plates?|sheets?|skins?|straps?|laminates?|doublers?|patch(?:es)?|panels?|bars?|metals?|members?|faces?|surfaces?|sides?|halves|laps?|overlaps?|joints?" \
          r"|bonds?|bondlines?|specimens?|coupons?|materials?|places?|points?|positions?|stations?|ends?|tips?|parts?|pieces|cases?|options?|choices|designs?|thicknesses|lengths|questions?|decimals?|significant|digits|figures|dimensions?|times\s+(?:the|as)\s+(?:stiff|thick|long|wide))"
_FORCES = r"(?:loads|stresses|strengths|limits|forces|allowables|values)"  # so many of them are a multiple ("2 design loads"), but where they are told apart ("at 3 loads")
_COUNTED = re.compile(rf"^[\s-]+(?:(?!(?:on|for|in|to|at|of|with|the|and|times|x|over|against|by|per|as|its|their|our|my|your|that|this|{_FORCES}|safety|factors?|margin)\b)(?:[\d.]+[\s-]?(?:mm|cm|m|in(?:ch)?)(?:\s+(?:thick|wide|long|deep))?,?|[\w./%-]*[\w%])\s+){{0,4}}{_COUNTS}\b(?!\s+(?:loads?|stress|strength|limit|force|allowable|value|{_FORCES})\b)", re.I)
_LABELLED = re.compile(r"\b(?:steps?|pl(?:y|ies)|adhesives?|glues?|adherends?|plates?|cases?|options?|joints?|points?|stations?|parts?|figures?|tables?|questions?|problems?|equations?|types?|modes?)\s*(?:no\.?\s*|#\s*)?(?:\d+\s*(?:,|and|or|of|to|-|–)\s*)*$", re.I)
_TOLD_APART = re.compile(rf"^[\s-]+(?:(?:different|separate|given|stated|other|more|new|such|load|strength|material|known|measured)\s+)?{_FORCES}\b", re.I)
_THE_SEVERAL = re.compile(r"\b(?:the|these|those|both|all)\s+$", re.I)  # "the ratio of the two failure loads"
_SEVERAL = re.compile(rf"^[\s-]+(?:[a-z-]+\s+){{0,2}}?{_FORCES}\b", re.I)
_HELD = re.compile(r"\b(?:hold|carry|carries|take|withstand|stand|reach|survive|resist|bear|support|sustain|see|least|times|at\s+least|up\s+to|for|to)s?\s+$", re.I)
_PART_SIZES = re.compile(r"^[\s-]+(?:[\w-]+\s+){0,2}?(?:thicknesses|lengths|widths|times\s+(?:the|as)\s+(?:stiff|thick|long|wide))\b", re.I)  # what may be counted in halves
_NUMBERED = re.compile(r"\b(?:figures?|tables?|questions?|problems?|equations?)\s*(?:no\.?\s*|#\s*)?$", re.I)
_ON_THE_LOAD = re.compile(r"^\s*(?:times|x|×|on|against|over)\s+(?:(?:the|its|that|this|our|yield|ultimate|design|limit)\s+){0,2}(?:loads?|strengths?|yield|ultimate|limit|failure|it|that|top)\b", re.I)
_SYMBOL = re.compile(r"\b(?:E|G|nu|v|F|t|L|l|h|eta|tau|sigma|alpha|gamma|lambda|T|D)_?\d{1,2}[tcuyk]?\b|[νητσαγλ]_?\d{1,2}\b|\b10\s?(?:\^|\*\*)\s?[({]?\s?[-+−]?\s?\d+|\b10[⁻⁺]?[⁰¹²³⁴-⁹]+|(?<=[\d.])\s?[eE][-+]?\d+\b|(?<=[a-z])\s?\^\s?[-−]?\d")
_RATIO = re.compile(r"(?:\bpoisson|\bnu\w{0,3}\b|ν|\bv\d\d\b|\bstrains?\b)(?:[^\d.;?!]|\.(?!\d)|0?\.\d+(?!\s?(?:%|[kMG]?Pa|[mk]?si|mm|in\b|k?N)))*$", re.I)
_IN_A_LIST = re.compile(rf"\d\s+{_COUNTS}\s*(?:,\s*)?(?:(?:and|or|then|to|and\s+then)\s+)?$", re.I)
_MARGIN_SAID = re.compile(r"\b(?:margins?|reserves?|safety|factors?)\b", re.I)
_OF_A_SIZE = re.compile(r"^[\s-]*(?:of\s+)?(?:(?:the|its|their|each|every|that)\s+)?(?:\w+\s+)?(?:lengths?|thickness(?:es)?|overlaps?|laps?|widths?|(?:joint|bond)\s+(?:lengths?|area\s+of)|bond(?:lines?|lengths?)|steps?|way|strains?|plastic|pl(?:y|ies)|as\s+(?:thick|long|wide|stiff))\b(?!['’]|\s+(?:loads?|strengths?|limits?|force|capacity|carries|takes|has|must)|\s+(?:[\w'’-]+\s+){1,2}(?:loads?|strengths?|limits?|force|capacity)\b)", re.I)
_OF_THE_LOAD = re.compile(r"^\s*(?:times|x|×)?\s*(?:(?:the|that|this|its|my|our|as\s+much)\s+)?(?:(?:stated|applied|given|design|elastic|limit|same)\s+){0,2}(?:loads?|limits?|force|pull|much)\b", re.I)
_COUNT_KEYS = ("count", "divisions", "plies", "plies_per_step", "load_in_plies", "load_out_plies")


def _counts_parts(p: Written, sentence: str) -> bool:
    """Whether the words beside a bare number make it a count of parts, a label or one of a list. Only a whole number counts parts: one and a half is no number of loads,
    strengths or steps. So many design loads are a multiple of the load, and no count of it (amendment 50)."""
    tail = sentence[p.stop:]
    if not isfinite(p.bare) or abs(p.bare - round(p.bare)) > 1e-9:  # hundreds of digits in a row are no count
        return bool(_PART_SIZES.match(tail) or ends_at(_NUMBERED, sentence, p.start))
    return bool(_COUNTED.match(tail) or _TOLD_APART.match(tail) and not ends_at(_HELD, sentence, p.start) or ends_at(_THE_SEVERAL, sentence, p.start) and _SEVERAL.match(tail) or not sentence[max(0, p.start - REACH):p.start].rstrip()[-1:].isdigit() and ends_at(_LABELLED, sentence, p.start, LIST_REACH) or ends_at(_IN_A_LIST, sentence, p.start) and not _ON_THE_LOAD.match(tail)
                or re.match(r"(?:st|nd|rd|th|[a-wyz])\b", tail))


_THE_FACTOR = re.compile(r"\b(?:the|that|this|our|its|same)\s+(?:same\s+)?factor\s*(?:(?:of|is|=|:)\s*)?$", re.I)


def _of_bonds(sentence: str, questions: Iterable[str], factor: float | None) -> words.Counting:
    """What a bonded joint counts and names with a number: steps, plies, adhesives and plates, a place along the bond, a Poisson's ratio, a symbol's index. A question's own
    multiple of the load is no factor left out, where no safety is spoken of beside it: the page works the question at it and says so. A number beside the name of a
    factor of safety is that and nothing else, and one the joint is already held to is counted."""
    named = {w.start for w in words.named_factors(sentence)}
    symbols = [(m.start(), m.end()) for m in _SYMBOL.finditer(sentence)]
    beside_the_factor = factor is not None and any(_alike(f, factor) for w in words._numbers_said(sentence) if w.start in named for f in words._as_factors(w, sentence))
    asked = [(at, at + len(text)) for text in questions if text and (at := sentence.find(text)) >= 0]

    def counted(p: Written) -> bool:
        if p.quantity not in ("", "share"):
            return False
        if p.start in named:
            return factor is not None and factor > 1 and any(_alike(f, factor) for f in words._as_factors(p, sentence))
        head, tail = sentence[:p.start], sentence[p.stop:]
        if any(a <= p.start < b for a, b in symbols) or p.quantity == "" and (
                _counts_parts(p, sentence) or p.bare == 1 and re.search(r"=\s*$", head) and not _MARGIN_SAID.search(_clause(sentence, p).text)):
            return True
        clause = _clause(sentence, p)
        return any(a <= p.start < b for a, b in asked) and bool(_OF_THE_LOAD.match(tail)) and not words._MENTION.search(clause.text)

    def takes(path: str, p: Written) -> bool:
        if p.start in named:
            return path == "safety.factor"
        if path == "safety.factor" and beside_the_factor and not ends_at(_THE_FACTOR, sentence, p.start):
            return False  # "Shock multiplies the load by 1.5" beside a factor of safety of 1.5 is a second one, and not that one said again
        return path.rpartition(".")[2] not in _COUNT_KEYS or not p.quantity and bool(_COUNTED.match(tail := sentence[p.stop:]) or re.match(r"\s*(?:x|×)\s*\d", tail) or re.search(rf"\b{_COUNTS}\s*(?:is|are|=|:|of|into)?\s*$", sentence[:p.start], re.I))

    return words.Counting(counted, takes)


_SIZE_CHANGED = re.compile(r"\b(?:thickness(?:es)?|overlaps?|lengths?|widths?|modul(?:us|i)|stiffness|bondlines?|taper)\s+(?:(?:is|are|was|were|be|gets?|has|have|been|only)\s+){0,2}$", re.I)  # "if the bond thickness is doubled"


# A half is of a size only where one is named beside it; in doubt it is of the strength or the load, and asks (amendment 50)
_A_LENGTH = r"(?:lengths?|thickness(?:es)?|overlaps?|laps?|widths?|bond\s*-?lines?|bondlengths?|steps?|way|strains?|spans?|gaps?|depths?|heights?|wavelengths?)"
_BY_STRENGTH = r"(?!['’]|\s+(?:[\w'’-]+\s+){0,3}?(?:loads?|strengths?|limits?|force|capacity|carr(?:y|ies)|takes?|has|must|holds?|works?|counts?)\b)"
_HALF_A_SIZE = re.compile(rf"^[\s-]*(?:of\s+)?(?:(?:the|its|their|each|every|that|an?|one)\s+)?(?:[\w'’-]+\s+){{0,2}}?{_A_LENGTH}\b{_BY_STRENGTH}|^\s+as\s+(?:thick|long|wide|deep|stiff)\b"
                          r"|^\s+(?:of\s+)?(?:(?:the|its|them|their)\s+)?(?:pl(?:y|ies)\b|(?:pl(?:y|ies)\s+)?(?:(?:are|is|at|in)\s+)*[±+−-]*\s?\d+\s*(?:°|º|deg))", re.I)  # and "half at 45°" is of the plies
_SIZE_HALVED = re.compile(rf"\b(?:{_A_LENGTH}|modul(?:us|i)|stiffness|taper)\s+(?:(?:is|are|was|were|be|gets?|cut|reduced|only|by|to|in|about)\s+){{0,3}}(?:an?\s+)?$", re.I)
_OTHER_UNIT = re.compile(r"\s*-?\s*(?:[°º]|deg(?:rees?)?\b|(?:C|K|F)\b(?=\s*(?:[,.;?!)]|$))|(?:µm|μm|um|microns?|hours?|hrs?|days?|minutes?|years?|cycles?|Hz|kg|grit)\b)", re.I)  # an angle, a temperature, a time: no strength and no load
_A_LETTER = re.compile(r"(?<![\w.])[a-eg-moruvx-z]\s*=\s*$")  # "with k = 36.4": a letter of a formula, and none that a load or a strength goes by
_BY_SYMMETRY = re.compile(r"\bsymmetr\w+", re.I)  # "analyze half of the joint by symmetry"
_A_SIDE = re.compile(r"\b(?:left|right|upper|lower|top|bottom|first|second|middle|other|one|each)[\s-]+(?:hand[\s-]+)?$", re.I)  # "the left half of the bond"


def _is_a_size(sentence: str, p: Written) -> bool:
    """Whether the words beside a number nothing used say it is a Poisson's ratio, a strain or a part of a length, which raises no load. Asked last: such a number may be
    a value the plan states, and one put aside first would leave that value free to stand for another number. The size stands on the number's own line: a new line may open
    a new sentence."""
    head, tail = sentence[:p.start].rpartition("\n")[2], sentence[p.stop:].partition("\n")[0]
    if p.quantity == "" and p.bare < 1 and (near := ends_at(_RATIO, head, len(head))) and not _MARGIN_SAID.search(near[0] + " | " + tail[:30]):
        return True
    if p.quantity == "" and ends_at(_SIZE_CHANGED, head, len(head)):
        return True
    if p.quantity == "" and p.bare == 0.5 and re.match(r"half|1\s*/\s*2|½", sentence[p.start:p.stop], re.I):
        return bool(_HALF_A_SIZE.match(tail) or _BY_SYMMETRY.search(_clause(sentence, p).text) or ends_at(_SIZE_HALVED, head, len(head)) or ends_at(_A_SIDE, head, len(head)) and not re.match(rf"[^.;?!]*{words._OF_STRENGTH.pattern}|[^.;?!]*\b(?:loads?|limits?|capacity|force)\b", tail, re.I))
    if (p.bare <= 1 or p.quantity == "share" and p.bare < 100) and _OF_A_SIZE.match(tail) or p.bare == 2 and re.fullmatch(r"twice|double|two\s+times", sentence[p.start:p.stop], re.I) and _OF_A_SIZE.match(tail):
        return True
    return False


_HALVES = re.compile(r"\bhalv(?:e|es|ing)\b(?!\s+(?:(?:the|its|their|each|both)\s+)?(?:[\w'’-]+\s+){0,2}?(?:overlaps?|laps?|lengths?|widths?|thickness(?:es)?|bondlines?|steps?)\b)", re.I)
_OF_THE_LOAD_SAID = re.compile(r"\b(?:margins?|reserves?|overload|utili[sz]ations?|headroom)\b", re.I)


def _lowers_a_strength(sentence: str, p: Written) -> bool:
    """Whether a number nothing used may be put on a strength or another value of the joint, and not on the load: "the strength is reduced by 20 %", "it keeps 80 % when wet".
    A factor of safety stated later does not settle that, since the value would stay as high as it was. In doubt it is taken as put on the value, which asks for more."""
    part = words.part_of(sentence, p.start)
    if found_in(words._OF_STRENGTH, part):
        return p.bare > 0 or not found_in(words._NAMED, part)
    tail = sentence[p.stop:]
    below = 0 < p.bare < (100 if p.quantity == "share" else 1)
    return below and not (words._ADDED.match(tail) or ends_at(words._ADDED_BEFORE, sentence, p.start) or words._SPARE.match(tail) or found_in(_OF_THE_LOAD_SAID, part))


_PUTS_ON = re.compile(r"\b(?:factor\w*|safety|loads?|loaded|strengths?|strong\w*|weak\w*|margins?|reserves?|times|twice|double\w*|triple\w*|halv\w*|half|rais\w*|lower\w*|increas\w*|decreas\w*|reduc\w*|multipl\w*|"
                      r"keeps?|kept|los(?:es|t|ing)|drops?|falls?|knock\w*|gust\w*|impact\w*|shock\w*|wet|hot|percent)\b|[%×*]", re.I)
_LISTED_BY = re.compile(r"\b(?:lab|labs|table|figure|fig\.|eq\.|equation|section|problem|question|chapter|ref\.|homework|appendix)\s*\Z", re.I)


def _part_of_a_name(sentence: str, p: Written) -> bool:
    """Whether a whole number nothing used is only a digit of a name: a symbol's that the sentence gives a value ("to1 = 0.12 in"; the value is a number of its own), a
    lab's or a table's, or an item's own of a list. In doubt it is none: a part that speaks of a load, a strength or a factor, or that raises or lowers anything, names it."""
    if p.quantity != "" or not re.fullmatch(r"\d{1,2}", digits := sentence[p.start:p.stop].strip()):
        return False
    at = sentence.find(digits, p.start)
    after = sentence[at + len(digits):]
    if (head := re.search(r"(?<![\w.])[A-Za-zνητσαγλ]{1,3}_?\Z", sentence[max(0, at - 5):at])) and (rest := re.match(r"[A-Za-z]{0,3}(?!\w)", after)):
        name = head[0] + digits + rest[0]
        return not re.fullmatch(r"(?:x|sf|fs|fos|lf|kf|kt|kdf)", head[0].strip("_"), re.I) and bool(re.search(rf"(?<!\w){re.escape(name)}\s*=", sentence))
    line = sentence[:at].rpartition("\n")[2]
    if not line.strip() and re.match(r"[.)]\s+[A-Z]", after):  # an item's number stands with the one before it or after it, each at the start of a line
        return any(re.search(rf"(?:^|\n)\s*{int(digits) + step}[.)]\s", sentence) for step in (-1, 1))
    part = words.part_of(sentence, p.start)
    return bool(ends_at(_LISTED_BY, sentence, at)) and re.match(r"(?!\.\d|\s*[x×*%])", after) is not None and not found_in(_PUTS_ON, part)


def factors_left(sentence: str, raw: list[dict[str, Any]], kept: list[dict[str, Any]], questions: Iterable[str], held: Any, factor: float | None, tried: str | None, listed: Iterable[float] = (), counted: Iterable[str] = ()) -> list[tuple[Written, str]]:
    """What of the message may be a factor of safety and is not counted, by the bolted joint's own rule (`left_over`), or lowers a strength the plan uses whole. A value
    with its unit is `unused`'s; every other number is named here, whatever its size. `listed`: the numbers the plan's steps hold, its options' and its comparison's too."""
    said, sentence, questions = sentence, _as_read(sentence), [_as_read(text) for text in questions if text]
    raw = [{**entry, **{key: _as_read(entry[key]).rstrip(" .") if key == "unit" else _as_read(entry[key]) for key in ("value", "unit") if isinstance(entry.get(key), str)}} for entry in raw]
    named = {w.start for w in words.named_factors(sentence)}
    left = []
    for place, reason in words.left_over(sentence, raw, kept, held, factor, tried, _of_bonds(sentence, questions, factor), frozenset(counted)):
        if place.quantity not in ("", "share"):
            continue
        if place.bare and place.start not in named and (_is_a_size(sentence, place) or reason != words.NO_FACTOR and (_in_a_list(sentence, place, listed) or _OTHER_UNIT.match(sentence[place.stop:]) or ends_at(_A_LETTER, sentence, place.start))):
            continue
        if place.start not in named and _part_of_a_name(sentence, place):
            continue
        # a bare number above 20 is no factor on a load: a strength that "falls to 22", or a load that "reaches 190", in no unit
        left.append((place, NOT_USED if reason != words.NO_FACTOR or place.start not in named and _lowers_a_strength(sentence, place) else reason))
    if not any(entry.get("worked") for entry in kept):
        left += [(Written(m.start(), m.end(), "", 0.5, 0.5), NOT_USED) for m in _HALVES.finditer(said)]
    return left


_SAME_LENGTH = ((re.compile(r"\b(?:per\s?cent|pct)\b", re.I), lambda m: "%".ljust(len(m[0]))), (re.compile(r"\b(tripl|trebl|quadrupl)es\b", re.I), lambda m: f"{m[1]}ed"),
                (re.compile(r"\bquintupl(?:es|ed)\b", re.I), lambda m: "quintuple "))


def _as_read(text: str) -> str:
    """A text with "percent" as its sign and a verb that multiplies as the word the numbers are read by, each place where it was: "60 percent", "triples". A full stop
    after it stays, so that a sentence ends where it did: "it keeps 60 percent. The overlap is clean" is no share of the overlap."""
    for pattern, by in _SAME_LENGTH:
        text = pattern.sub(by, text)
    return text


def _in_a_list(sentence: str, place: Written, listed: Iterable[float]) -> bool:
    """Whether a bare number is one of a list whose last one has the unit ("at 20, 30 and 40 mm") and the plan states it."""
    return any(_alike(place.bare, value) for value in listed) and bool((row := words._LIST_ON.match(sentence[place.stop:])) and words._UNIT.match(sentence, place.stop + row.end()))


def _values_unused(sentence: str, steps: list[dict[str, Any]], held: Any, listed: Iterable[str]) -> list[str]:
    """The values the sentence writes that no step uses, each as the words round it, in order and once: a number with a unit. A
    value the joint already holds (`held`, as the model is shown it) is used; one in `listed`, the words already said to be unread, is said."""
    used: list[Written] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if "value" in value and (given := _of(value)):
                used.append(Written(0, 0, given[0], given[1], float(value["value"])))
            for inner in value.values():
                if isinstance(inner, (dict, list, str)):
                    walk(inner)
        elif isinstance(value, list):
            for inner in value:
                walk(inner)
        elif isinstance(value, str):
            used.extend(written_in(value))

    for step in steps:
        walk(step.get("change"))
    walk(held)
    spans, out, seen = _spans(sentence, listed), [], []

    def is_used(place: Written) -> bool:
        # a share is held as a part of one; a bare number takes whatever unit the step gave it
        return any(u.quantity == place.quantity and _alike(u.value, place.value) or not u.quantity and _alike(u.bare, place.bare)
                   or place.quantity == "share" and _alike(u.bare, place.bare / 100) for u in used)

    found = [w for w in written_in(sentence) if w.quantity]
    for place in found:
        if any(a <= place.start < b for a, b in spans) or any(q == place.quantity and _alike(v, place.value) for q, v in seen):
            continue
        if is_used(place):
            continue
        seen.append((place.quantity, place.value))
        quote = _quoted(sentence, place.start, place.stop)
        if quote not in out:
            out.append(quote)
    return out


def unused(sentence: str, stated: list[Any], questions: list[str], table: dict[str, Any], held: Any, listed: list[str]) -> list[str]:
    """The values the sentence writes that no step uses, each as the words round it. A question's own lengths and loads say where it is asked, and are
    used; a strength or a temperature in it is not. A factor of safety is `factors_left`'s. A peeling load or a moment left out on the engineer's word is said too."""
    asked = [{"value": w.value, "unit": {"length": "mm", "force": "N", "line": "N/mm"}[w.quantity]} for text in questions for w in written_in(text) if w.quantity in ("length", "force", "line")]
    asked += [{"value": w.value, "unit": "d"} for w in written_in(sentence) if w.quantity == "diameters"]  # "a 3D model": a bonded joint has no bolt to be so many diameters of
    unit = UNIT_SYSTEMS.get(table.get("units") or "", UNIT_SYSTEMS["mm-MPa"])["length"][1]
    asked += [{"value": end, "unit": unit} for end in _ends(table.get("steps"))]
    listed = [*listed, *(found.group() for found in _INTERVAL.finditer(sentence))]
    opening = _opening(sentence)
    out = _values_unused(sentence, [{"change": stated}, {"change": asked}], held, [*listed, *([opening[0]] if opening else [])])
    return [*([opening[0]] if opening else []), *out]


__all__ = ["NOT_USED", "PUSH_ASKED", "SENSE", "SENSE_ASKED", "answers_to", "bare_values", "factors_left", "misread", "not_worked", "push_unstated", "pushed", "rare_values", "sense_told", "told", "told_all", "units_asked", "unused", "whose_width"]
