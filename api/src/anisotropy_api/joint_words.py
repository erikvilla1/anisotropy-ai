"""What the words beside a number say it is, for a bonded joint (ADR-0184 amendment 48), as `bolted_words` does for a bolted one, whose reading of numbers,
clauses and values nothing used is shared here. By code, from the sentence alone:

- `misread`: the values a description states under a path the sentence's own words speak against: a length as a thickness, the adhesive's thickness as a
  plate's, a strength said to be in tension as the one in shear, a strain at failure as the one past yield, a double lap as a single one, a push as a pull.
- `not_worked`: a load that peels the joint open, or a bending moment, asked back about.
- `bare_values`: the values with no unit that nothing says the unit of, asked for.
- `another_material`: the name of the new material where a change gives an adherend another modulus, so that the old one's strengths go with it.
- `unused`: the values the sentence writes that no step uses, which the page lists.

It changes no number of a plan."""

from __future__ import annotations

import re
from typing import Any

from anisotropy_engine.joint import _keys, stated_path
from anisotropy_engine.units import UNIT_SYSTEMS

from . import bolted_words as words
from .bolted_words import NOT_USED, Written, _clause, _places, _shown, written_in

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
_PLATE = re.compile(r"\b(?:plates?|sheets?|skins?|straps?|laminates?|patch(?:es)?|adherends?|bars?|panels?|doublers?|webs?|flanges?|alumini?um|steel|titanium|carbon|glass)\b", re.I)


def _key(entry: dict[str, Any]) -> tuple[str, str] | None:
    found = stated_path(entry["path"])
    return None if found is None else (found[0], found[2])


def _said_to_be(sentence: str, place: Written) -> set[str]:
    clause = _clause(sentence, place)
    before = {name for name, pattern in _BEFORE.items() if pattern.search(clause.before)}
    after = {name for name, pattern in _AFTER.items() if pattern.search(clause.after)}
    if _LISTED.search(sentence[max(0, place.start - 60):place.start]):  # "strengths in shear and in peel of 35 and 50 MPa"
        before = set()
    return after or before


def _exchanged(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[str]:
    """The values stated under one path while every place that writes them says they are another thing."""
    out = []
    for entry in entries:
        takes, places = _TAKES.get(_key(entry) or ("", "")), _places(entry, written)
        if takes is None or not places:
            continue
        said = [_said_to_be(sentence, place) for place in places]
        if any(not found or found & takes[0] for found in said):
            continue
        out.append(f"{_shown(entry)} is written as {' and '.join(sorted(set().union(*said)))}, not as {takes[1]} ({entry['path']})")
    return out


def _wrong_owner(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[str]:
    """A value of the adhesive stated of an adherend, or the other way round, where every clause that writes it names the one alone."""
    out = []
    for entry in entries:
        key, places = _key(entry), _places(entry, written)
        if key not in _TAKES or not places or key[1] in ("length", "half_length"):
            continue
        clauses = [_clause(sentence, place).text for place in places]
        glue, plate = [bool(_GLUE.search(text)) for text in clauses], [bool(_PLATE.search(text)) for text in clauses]
        if key[0] != "adhesives" and all(glue) and not any(plate):
            out.append(f"{_shown(entry)} is written of the adhesive, not of an adherend ({entry['path']})")
        if key[0] == "adhesives" and all(plate) and not any(glue):
            out.append(f"{_shown(entry)} is written of an adherend, not of the adhesive ({entry['path']})")
    return out


_PAST_YIELD = re.compile(r"\b(?:plastic\w*|past|beyond|after|post)\b", re.I)
_AT_FAILURE = re.compile(r"\b(?:fail\w*|break\w*|rupture\w*|ultimate|total|maximum)\b[^,.;]{0,30}\bstrains?\b(?:\s+\w+){0,3}\s*(?:=|:)?\s*$|\bstrains?\s+(?:at|to)\s+(?:failure|break|rupture)\s*(?:of|is|=|:)?\s*$", re.I)
_TO_FAILURE = re.compile(r"^\s*(?:(?:shear\s+)?strain\s+)?(?:at|to)\s+(?:failure|break|rupture)\b|^\s*(?:shear\s+)?(?:failure|ultimate|total)\s+strain\b", re.I)


def _whole_strain(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[str]:
    out = []
    for entry in entries:
        if _key(entry) != ("adhesives", "plastic_strain") or not (places := _places(entry, written)):
            continue
        clauses = [_clause(sentence, place) for place in places]
        if all((_AT_FAILURE.search(c.before) or _TO_FAILURE.search(c.after)) and not _PAST_YIELD.search(c.text) for c in clauses):
            out.append(f"{_shown(entry)} is written as the whole strain at failure, not the part past yield: state it as {entry['path'].rpartition('.')[0]}.failure_strain")
    return out


_DOUBLE = re.compile(r"\bdouble[\s-]+(?:lap|strap|shear)\b", re.I)
_NOT_DOUBLE = re.compile(r"\bsingle\b|\bhalf\b|\bhalves\b|\bsymmetr\w+|\bnot\s+a\s+double\b", re.I)


def _one_for_two(entries: list[dict[str, Any]], sentence: str, whole: bool) -> list[str]:
    paths = [str(entry["path"]) for entry in entries]
    if not whole or "middle" in paths or "doubler" in paths or any("half" in path for path in paths) or any(entry.get("worked") for entry in entries) \
            or not _DOUBLE.search(sentence) or _NOT_DOUBLE.search(sentence):
        return []
    return ["the sentence gives a double lap, whose middle adherend has a bond on each face, and the description is of a single one: state middle as load_in or load_out, whichever is in the middle"]


# --------------------------------------------------------------------------------------------------------------------------------- a push

_STRENGTH_IN = re.compile(r"\d\s*(?:[kMG]?Pa|[kM]?si)\s+(?:(?:is\s+)?(?:their|its|the)\s+strength\s+)?in\s+compression\b|\b(?:strengths?|allowables?|moduli|modulus)\b[^.;?\d]{0,40}\bcompressi(?:on|ve)\b|\bcompressi(?:on|ve)\s+(?:strengths?|allowables?|modulus|moduli)\b", re.I)


def pushed(sentence: str) -> bool:
    """Whether the sentence puts the joint under a push along its length, and nowhere under a pull."""
    rest = _STRENGTH_IN.sub(" ", sentence)
    return bool(words._PUSHED.search(rest)) and not words._PULLED.search(rest) and not re.search(r"\btension\b(?!\s+strength)", re.sub(r"\d\s*(?:[kMG]?Pa|[kM]?si)\s+in\s+tension", " ", rest), re.I)


def _push_as_pull(entries: list[dict[str, Any]], sentence: str, held: dict[str, Any]) -> list[str]:
    if not pushed(sentence):
        return []
    loads = [entry for entry in entries if entry["path"] in ("applied.load", "applied.force")]
    wrong = [entry for entry in loads if isinstance(entry["value"], (int, float)) and entry["value"] > 0]
    if wrong:
        return [f"the sentence pushes the joint, so its load is below zero: {entry['path']} is -{_shown(entry)}" for entry in wrong]
    load = (held.get("applied") or {}).get("load")
    if not loads and load is not None and load > 0:
        return [f"the sentence pushes the joint, and the joint as it stands is pulled: state applied.load as -{load:g}"]
    return []


PUSH_ASKED = "How large is the push on the joint? It can buckle before its adhesive fails, and buckling is not checked here."


def push_unstated(table: dict[str, Any], sentence: str) -> bool:
    """A push with no size: its answers would be a pulled joint's, with nothing that says it may buckle."""
    applied = table.get("applied") or {}
    return pushed(sentence) and "load" not in applied and "shear" not in applied


def misread(entries: list[dict[str, Any]], sentence: str, whole: bool, held: dict[str, Any]) -> list[str]:
    """Why the values of a description are not what the sentence says they are, each in words for the model's one more try."""
    written = written_in(sentence)
    exchanged = _exchanged(entries, sentence, written)
    return [*exchanged, *([] if exchanged else _wrong_owner(entries, sentence, written)), *_whole_strain(entries, sentence, written), *_one_for_two(entries, sentence, whole),
            *_push_as_pull(entries, sentence, held)]


# --------------------------------------------------------------------------------------------------------------------- loads not worked here

_ACROSS = r"(?:normal|perpendicular|at\s+right\s+angles|square)\s+to\s+the\s+(?:bond\w*|joint|overlap|plates?|surface|lap)"
_PEELED = re.compile(r"\b(?:is|are|being|gets?|be)\s+peeled\b|\b(?:loaded|load)\s+in\s+peel\b|\bT-?peel\b|\bcleavage\s+(?:load|force)", re.I)
_PEELS = re.compile(rf"\bpull(?:s|ed|ing)?\s+(?:it\s+|them\s+|the\s+\w+\s+)?(?:up|off|away)\b|\bpeel(?:s|ed|ing)?\s+(?:it|them|the\s+\w+|off|up|back|away|open|with|by|under|at)\b|\bpeel(?:ing)?\s+(?:load|force)\b|\b{_ACROSS}|\bout[\s-]of[\s-]plane\b|\blift(?:s|ed|ing)?\s+(?:up|off|away)\b", re.I)
_MOMENT = re.compile(r"\d\s*(?:k?N\s?[·*⋅.\s-]\s?m{1,2}|k?Nm{1,2}|(?:in|ft)[·*⋅\s.-]{1,2}(?:lbf?|kips?)|(?:lbf?|kips?)[·*⋅\s-]{1,2}(?:in|ft))\b(?!\s+(?:wide|long|of\s+width|thick))"
                     r"|\bbending\s+(?:load|force)\s+of\s+[\d.]+", re.I)
_ALONG_ONLY = re.compile(r"\b(?:only|just)\b[^.?!]{0,30}\balong\s+(?:the\s+joint|its\s+length|it)\b|\balong\s+the\s+joint\s+(?:only|alone|instead)\b|\b(?:leave|ignore|forget|without|drop)\s+(?:out\s+)?the\s+(?:\w+\s+)?(?:moment|peel\w*|bending)\b"
                         r"|[.?!]\s+(?:yes|yeah|yep|ok(?:ay)?|sure|please\s+do|go\s+ahead|do\s+(?:that|so|it))\b[^.?!]*[.!]?\s*$", re.I)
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
    return None if found is None or _ALONG_ONLY.search(sentence) else found[1:]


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
        if before and 1 / _CHANGED_BY <= abs(entry["value"] / before) <= _CHANGED_BY:
            continue
        if kind == "length" and (lengths == {own} or not whole and not lengths):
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

_ITS_WIDTH = re.compile(r"\b(?:it|this|(?:the|this)\s+(?:\w+\s+)?(?:joint|lap|coupon|specimen|bond))\s+(?:is|['’]s)\s+(?:[\d.]+\s*[A-Za-z]+\s+long\s*(?:,|and)\s*)?[\d.]+\s*-?\s*(?:mm|cm|m|in(?:ch(?:es)?)?)\s+wide\b", re.I)
_A_STRIP = re.compile(r"\b(?:each|every|per|any|strips?|bays?|slices?|segments?)\b", re.I)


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
        if said not in ("joint", "strip"):
            said = "joint" if _ITS_WIDTH.search(sentence) and not _A_STRIP.search(sentence) else "unclear"
        return [*entries, on(said)]
    if (held.get("applied") or {}).get("force_on") == "unclear" and "applied.load" not in paths:
        last = re.sub(r"^Whether\b[^:]*:\s*", "", re.split(r"(?<=[.?!])\s+", sentence.strip())[-1]).strip().rstrip(".!").strip()
        said = [name for name, pattern in _ANSWERS if pattern.fullmatch(last)]
        if len(said) == 1:
            return [*entries, on(said[0])]
    return entries


# --------------------------------------------------------------------------------------------------------------- another material

_MATERIAL = re.compile(r"\b(?:alumini?um|steel|titanium|magnesium|carbon|glass|graphite|boron|kevlar|aramid|inconel|invar|cfrp|gfrp)\b", re.I)


def another_material(entries: list[dict[str, Any]], sentence: str, whole: bool, held: dict[str, Any]) -> list[dict[str, Any]]:
    """The entries, with the name of the material the sentence gives an adherend whose modulus it changes: a named one keeps no strength or expansion of the
    one before, which the engine reads by the name. Only where the sentence names one material, and not the one the adherend has."""
    named = {found.group().lower().replace("aluminum", "aluminium") for found in _MATERIAL.finditer(sentence)}
    if whole or len(named) != 1:
        return entries
    material, = named
    paths, out = {entry["path"] for entry in entries}, list(entries)
    for side in ("load_in", "load_out"):
        before = (held.get("adherends") or {}).get(side) or {}
        if f"adherends.{side}.modulus" in paths and f"adherends.{side}.name" not in paths and material not in str(before.get("name") or "").lower().replace("aluminum", "aluminium"):
            out.append({"path": f"adherends.{side}.name", "value": _MATERIAL.search(sentence).group(), "unit": None})
    return out


# ------------------------------------------------------------------------------------------------------------------ values nothing used

_INTERVAL = re.compile(r"(?:[\d.]+\s*[A-Za-z]*\s*[<≤>≥]=?\s*)?\b[A-Za-z]\s*[<≤>≥]=?\s*[\d.]+\s*[A-Za-z]*")  # "0 < x < 70 mm" says where, not what


def _ends(steps: Any) -> list[float]:
    """Where each step ends along the bond, the last of them the whole overlap, in the joint's own unit."""
    out, at = [], 0.0
    for step in steps or []:
        at += step.get("length") or 0.0
        out.append(at)
    return out


def unused(sentence: str, stated: list[Any], questions: list[str], table: dict[str, Any], held: Any, listed: list[str]) -> list[str]:
    """The values the sentence writes that no step uses, each as the words round it. A question's own lengths and loads say where it is asked, and are
    used; a factor of safety, a strength or a temperature in it is not. A peeling load or a moment left out on the engineer's word is said too."""
    asked = [{"value": w.value, "unit": {"length": "mm", "force": "N", "line": "N/mm"}[w.quantity]} for text in questions for w in written_in(text) if w.quantity in ("length", "force", "line")]
    asked += [{"value": w.value, "unit": "d"} for w in written_in(sentence) if w.quantity == "diameters"]  # "a 3D model": a bonded joint has no bolt to be so many diameters of
    unit = UNIT_SYSTEMS.get(table.get("units") or "", UNIT_SYSTEMS["mm-MPa"])["length"][1]
    asked += [{"value": end, "unit": unit} for end in _ends(table.get("steps"))]
    listed = [*listed, *(found.group() for found in _INTERVAL.finditer(sentence))]
    opening = _opening(sentence)
    out = words.unused(sentence, [{"change": stated}, {"change": asked}], held, [*listed, *([opening[0]] if opening else [])])
    return [*([opening[0]] if opening else []), *out]


__all__ = ["NOT_USED", "PUSH_ASKED", "another_material", "bare_values", "misread", "not_worked", "push_unstated", "pushed", "units_asked", "unused", "whose_width"]
