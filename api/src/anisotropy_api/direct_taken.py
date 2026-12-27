"""What a solver takes by itself where the message states nothing (ADR-0248, VR-201). `TAKEN` is the one list of it, and the answer's text is printed from this list: a choice said
only in the fold beneath an answer is not said. A choice is found in the solver's own report by its sentence there, or, where the report has none, by the setting left out. Only what
can move a number of the answer is said, by the results the answer gives. `UNTAKEN` is every other setting of the two solvers, with why leaving it out takes nothing in silence, and
`METHOD` the sentences of a report that hold whatever is stated. The tests hold the three to the solvers' own settings and to every sentence they can write, so one added there fails
until it stands here; until then a sentence nobody has sorted is said whole."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .direct_across import taken_across
from .direct_bare import bonds_said

ALL = r""
_GOVERN = re.compile(r"(?:first|allowed|least)(?:_|$)")  # a result that is the least of several
_CARRIES = re.compile(r"_(?:load|total|per_bolt)(?:_half)?$")
_BOTH = re.compile(r"^the plate the load comes in through and the plate the load leaves through$")
_ROW = re.compile(r"^(?:row|adhesive)\d+_")


@dataclass(frozen=True)
class Taken:
    """One choice: the settings that would have settled it, how it shows, what the answer says of it, and the results it can move."""

    kind: str
    paths: tuple[str, ...]
    words: str  # with the groups of `sentence`, `diameter`, the bolts' own, and the widths of `taken_across`; not said where one of these is none
    moves: str | Callable[[dict[str, Any]], str]  # the results' ids, without the call's and the row's part, or by the settings that went in
    sentence: str | None = None  # in the report's own assumptions
    when: Callable[[dict[str, Any], str], bool] | None = None  # by the settings that went in and the message, where the report's sentence does not settle it or it has none
    always: bool = False  # the report has the sentence where the setting is stated too, and then it is no choice made here


def _sides(key: str) -> tuple[str, ...]:
    return tuple(f"members.{side}.{key}" for side in ("inner", "outer", "all"))


def _parts(key: str) -> tuple[str, ...]:
    return tuple(f"adherends.{side}.{key}" for side in ("load_in", "load_out"))


def _plied(given: dict[str, Any], _text: str) -> bool:
    return any(path.endswith("layup") for path in given)


def _counted(given: dict[str, Any]) -> bool:
    return any(path.startswith("rows.") and path.endswith(".bolts") for path in given)


def _single_unsaid(_given: dict[str, Any], text: str) -> bool:
    return bonds_said(text) != 1


def _both_said(key: str, given: dict[str, Any]) -> bool:
    inner, outer, both = (f"members.{side}.{key}" in given for side in ("inner", "outer", "all"))
    return both or inner and outer


def _gapped(given: dict[str, Any], _text: str) -> bool:
    """Rows with a spacing between them that is not stated, in a joint whose distance to the end is."""
    rows = int(given.get("rows.count", 1))
    return "rows.all.spacing" not in given and any(f"rows.{row}.spacing" not in given for row in range(1, rows)) and any(path.endswith("edge_distance") for path in given)


def _by_width(given: dict[str, Any]) -> str:
    """What the width of the joint or of each bolt moves: tension across the holes and every load for each unit of width, and the rows' shares where the stiffness decides them."""
    known = given.get("rows.count", 1) == 1 or given.get("stiffness.method") == "equal" or any(path.endswith((".share", ".bolt_load")) for path in given)
    return rf"{_NET}|(?!.*per_bolt|bolt_load).*_load(?:_half)?$|load" if known else _SHARED


_NET = r"net_section|(?:inner|outer)_(?:net|peak)$"
_HOLE = rf"{_NET}|shear_out"
_SHARED = r"shear_out|(?!.*per_bolt|least)"  # what one bolt carries turns on no share, but for shear-out, where which row comes first does
_BENT = r"bent_"
BOLTED, BONDED = "bolted_joint", "bonded_joint"

TAKEN: tuple[Taken, ...] = (
    Taken(BOLTED, (), "the plates held flat, though {why} bends them and lowers the real strength", r"(?!share|bolt_load)", r"^The plates are held flat: the bending from (?P<why>.+?) is left out"),
    Taken(BOLTED, ("shear",), "the bolts in single shear", ALL, r"^The bolts are taken as in single shear"),
    Taken(BOLTED, ("bolt.hole_diameter",), "holes of {diameter}, the bolts' own diameter", _HOLE, r"^The holes are taken at the bolts' own diameter"),
    Taken(BOLTED, _sides("bearing_strength"), "the bearing strength of {who} at its strength in tension, as a metal's", r"bearing_", r"^No bearing strength is stated for (?P<who>.+?), so it is taken as the metal's"),
    Taken(BOLTED, ("rows.*.share", "rows.*.bolt_load"), "the rows with no share stated sharing the rest of the load alike", _SHARED, r"and the rows with none stated share what is left equally"),
    Taken(BOLTED, (), "the bolts together carrying {part} % of the load, and the rest staying in {who} past the last row", _SHARED, r"^The bolts take (?P<part>\S+) % of the load, and the rest stays in (?P<who>.+) past"),
    Taken(BOLTED, ("stiffness.method",), "the rows' shares of the load by {how}", _SHARED, r"^Each bolt's stiffness is by (?P<how>.+?), with its constants", always=True),
    Taken(BOLTED, ("stiffness.constants",), "the bolts' stiffness as in {what}", _SHARED, r"with its constants for (?P<what>.+?), chosen here"),
    Taken(BOLTED, (), "the bolts of one row sharing its load alike", r"bolt_shear|bearing|shear_out|bolt_load|(?:inner|outer)_bearing", r"^The bolts in one row share its load equally"),
    Taken(BOLTED, ("concentration.method",), "the stress concentration at the holes by {how}", _NET, r"^The stress concentration is by (?P<how>NASA CR-144899's formula|W/d \+ d/W)(?:, from .+?)?(?:, the elastic value in full.*)?\.$", always=True),
    Taken(BOLTED, ("concentration.relief",), "that concentration counted in full, on the safe side", _NET, r", the elastic value in full"),
    Taken(BOLTED, _sides("material"), "the whole stress concentration kept in {who}, as in a metal", _NET, r"^That relief is a composite's: the whole concentration stays in (?P<who>.+)\.$"),
    Taken(BOLTED, (), "{share} of the stress concentration's excess over 1 kept in {who}, as in a composite", _NET, r"^Of the elastic stress concentration's excess over 1, (?P<share>\S+) is kept in (?P<who>.+), as you state", when=lambda given, _text: not _both_said("material", given)),
    Taken(BOLTED, ("layout.width", "layout.pitch"), "the whole force on one line of bolts along the load", ALL, r"^Neither a width nor how many bolts are across it is stated"),
    Taken(BOLTED, ("layout.width",), "a width of {width}, {each} for each bolt", _by_width, when=lambda given, _text: "layout.pitch" in given and "applied.width" not in given and _counted(given)),
    Taken(BOLTED, ("layout.width", "rows.*.bolts"), "{each} of the width for each bolt, as far as from one to the next", _by_width, when=lambda given, _text: "layout.pitch" in given),
    Taken(BOLTED, (), "an equal part of the width, {even}, for each bolt in that concentration", _NET, r"^The stress concentration is by "),
    Taken(BOLTED, (), "the rows whose spacing is not stated right behind one another in the distance to the plate's end, on the safe side", _NET, r"^The stress concentration is by NASA", when=_gapped),
    Taken(BOLTED, ("rows.*.bolts",), "one bolt in each row", ALL, r"^Each row is taken to have one bolt"),
    Taken(BONDED, ("middle", "doubler"), "one bond between the two parts, as in a single lap", ALL, when=_single_unsaid),
    Taken(BONDED, (), "the two outer parts alike, so that each bond passes half of the load", ALL, r"^The two outer parts are taken as alike"),
    Taken(BONDED, (*_parts("transverse_shear_modulus"), "steps.*.load_in_transverse_shear_modulus", "steps.*.load_out_transverse_shear_modulus"),
          "no shear of the parts themselves through their thickness", ALL, r"^The adhesive alone shears|^The adhesive and the two parts are taken as elastic", always=True),
    Taken(BONDED, ("transverse.share", "transverse.divisor"), "a third of each part's thickness shearing with the bond", ALL, when=lambda given, _text: any("transverse_shear_modulus" in path for path in given)),
    Taken(BONDED, ("adhesives.*.tensile_modulus",), "a tensile modulus of the adhesive of {value}, three times its shear modulus", _BENT, r"^The adhesive's tensile modulus is not stated, so (?P<value>.+?), three times"),
    Taken(BONDED, _parts("free_length"), "{who} running on at least {far} outside the bond", _BENT, r"^With the bending counted, (?P<who>.+) is taken to run on at least (?P<far>.+?) outside"),
    Taken(BONDED, ("check.criterion",), "the plies checked by maximum stress", r"(?:bent_)?break", when=_plied),
)

_WEAKER = "Where your joint is not like that, it can be weaker than this."
_WARM = "the temperature your strengths are for, which is room temperature for most printed values"
# what every answer of a solver takes for granted, said under each whatever the message's words are: a message that says otherwise in words nobody thought of still finds it
# there. The bolted joint's own page says the same sentence (lib/bolted.ts), and a test holds the two together.
GRANTED = {
    BOLTED: "Taken for granted: one steady pull in the plane of the plates, straight through the middle of the bolts and applied once; every bolt in place and whole; the holes of one row in line behind those of "
            "the next, not staggered; the bolts' plain shank, not their thread, where they are sheared; round holes that fit the bolts closely; each plate of one thickness and one strength throughout; plates "
            f"that touch; {_WARM}. {_WEAKER}",
    BONDED: "Taken for granted: one steady load in the plane of the parts, spread evenly over the width and applied once; the overlap bonded over its whole area; each bond of one thickness and one strength "
            f"throughout; parts that lie flat, and no load that peels them apart; {_WARM}. {_WEAKER}",
}
# the same for an answer that is simple arithmetic, with no solver behind it
GRANTED_BARE = ("Taken for granted: one steady load applied once, spread evenly over what it is divided by, and values that hold for your part as it is loaded. This is arithmetic on the numbers in your message: "
                f"no joint and no part was worked. {_WEAKER.replace('joint', 'part')}")

ASKED = "without it there is no result, and it is asked for or refused"
FEWER = "without it the results it is for are left out, or are one bolt's alone, and the answer names what is not checked or still needed"
NOTHING = "nothing stands in for it: a load, a factor or a place the message does not state is none"
SAME = "it moves no result a direct answer gives"
SAID = "what is worked without it is said on the results' own names or beside the load"
OTHER = "another setting states the same thing"
SETTLES = "with it the width or the number of bolts is worked from the message's own numbers (direct_across.py); without it what the solver takes for them is said, or asked for"
PARTLY = "without it there is no result where the stiffness shares the load; elsewhere how near the rows are taken is said"

# every setting that `TAKEN` does not name, and what leaving it out does
UNTAKEN: dict[str, dict[str, str]] = {
    BOLTED: {
        "units": OTHER, "kind": SAME, **{path: ASKED for path in _sides("thickness")}, **{path: OTHER for path in _sides("half_thickness")}, **{path: FEWER for key in ("modulus", "tension_strength", "shear_strength") for path in _sides(key)},
        **{path: OTHER for path in _sides("concentration")}, **{path: SAID for path in _sides("edge_distance")}, **{path: SAME for path in _sides("name")}, "bolt.diameter": ASKED, "bolt.modulus": FEWER, "bolt.shear_strength": FEWER,
        "bolt.stiffness": OTHER, "bolt.name": SAME, "bolt.holes": SAME, "bolt.hole_other": SAME, "layout.edge_distance": SAID, "layout.side_distance": SETTLES, "patch.hole_diameter": SAME, "rows.count": ASKED, "rows.*.spacing": PARTLY,
        "applied.load": NOTHING, "applied.force": NOTHING, "applied.width": SAID, "applied.width_is": SAID, "applied.on": SAID, "safety.factor": SAID, "stiffness.held": SAME,
    },
    BONDED: {
        "units": OTHER, **{path: ASKED for path in _parts("modulus")}, **{path: ASKED for path in _parts("shear_modulus")}, **{path: ASKED for path in _parts("thermal_expansion")},
        **{path: FEWER for key in ("tension_strength", "compression_strength") for path in _parts(key)}, **{path: SAME for path in _parts("name")},
        **{path: ASKED for key in ("layup", "plies_dropped_at", "ply_thickness", "plies_per_step", "plies", "E1", "E2", "G12", "nu12") for path in _parts(key)}, **{path: FEWER for key in ("F1t", "F1c", "F2t", "F2c", "F6") for path in _parts(key)},
        "steps.count": ASKED, "adhesives.count": ASKED, **{f"steps.*.{key}": ASKED for key in ("length", "load_in_thickness", "load_out_thickness")},
        **{f"steps.*.{side}_{key}": OTHER for side in ("load_in", "load_out") for key in ("modulus", "shear_modulus", "thermal_expansion", "layup", "plies", "half_thickness")}, "steps.*.from": OTHER, "steps.*.to": OTHER, "steps.*.half_length": OTHER,
        "adhesives.*.shear_modulus": ASKED, "adhesives.*.thickness": ASKED, "adhesives.*.shear_strength": FEWER, "adhesives.*.plastic_strain": SAID, "adhesives.*.plastic_ratio": OTHER, "adhesives.*.failure_strain": OTHER,
        "adhesives.*.design_strain": NOTHING, "adhesives.*.design_share": NOTHING, "adhesives.*.peel_strength": FEWER, "adhesives.*.name": SAME,
        "applied.load": NOTHING, "applied.shear": NOTHING, "applied.force": NOTHING, "applied.width": ASKED, "temperature.change": NOTHING, "temperature.cure": NOTHING, "temperature.service": NOTHING,
        "bondline.from": NOTHING, "bondline.to": NOTHING, "bondline.count": SAME, "check.f12_star": ASKED, "axis.from": SAME, "stations.divisions": SAME,
    },
}

# the sentences of a report that say how it is worked whatever is stated, that repeat what the message states, or that stand on the results' own names: they stay in the fold
METHOD: dict[str, tuple[str, ...]] = {
    BOLTED: (
        r"^The strip through the middle of the hole is worked", r"^This part has not been checked against a published test",  # a patch over a hole, said as one
        r"^Every bolt is taken to carry the same load, as you say", r"^Each row's part of the load is as you state it\.$", r"as you ask\.$",
        r"^The first bolt or hole to fail is taken as the end of the joint", r"^The net section at each row carries all the load in the plate there",  # both on the safe side
        r"so every load is a total force and the net section is not worked\.$", r"^No distance to the plate's end is stated",  # on the results' own names
        r"with its constants for [^,]+\.$",  # constants stated, beside a method that may not be
    ),
    BONDED: (r"^The adhesive shears, and a part of each", r"^The adhesive is elastic up to its shear strength", r"^The adhesive is taken as elastic, and as failing where it first reaches"),
}


def _stated(path: str, given: dict[str, Any]) -> bool:
    if "*" not in path:
        return path in given
    head, _, tail = path.partition("*")
    return any(one.startswith(head) and one.endswith(tail) for one in given)


def _moved(moves: str | Callable[[dict[str, Any]], str], given: dict[str, Any], rows: list[str], every: list[str]) -> bool:
    """Whether a choice can move one of the results: its own, or the least of several where one of them is its own."""
    if not isinstance(moves, str):
        if all("per_bolt" in one for one in every):  # one bolt's loads alone, of a joint that cannot be worked: they have no width in them
            return False
        moves = moves(given)
    bare = [_ROW.sub("", one) for one in rows]
    if any(re.match(moves, one) for one in bare):
        return True
    return any(_GOVERN.match(one) for one in bare) and any(re.match(moves, one) and _CARRIES.search(one) for one in (_ROW.sub("", one) for one in every))


def taken(kind: str, kept: list[dict[str, Any]], assumed: list[str], rows: list[str], every: list[str], text: str) -> list[str]:
    """What the solver took by itself that can move one of `rows`, the answer's results of this call (`every` is all of the call's), a few words each."""
    given = {str(entry["path"]): entry["value"] for entry in kept}
    size = next((f"{entry['value']:g} {entry['unit']}" if entry.get("unit") else f"{entry['value']:g}" for entry in kept if entry["path"] == "bolt.diameter"), "one size")
    fills = {"diameter": size, **(taken_across(kept) if kind == BOLTED else {})}
    out: list[str] = []
    for one in TAKEN:
        if one.kind != kind or (one.always or one.when) and any(_stated(path, given) for path in one.paths) or not _moved(one.moves, given, rows, every):
            continue
        if one.when is not None and not one.when(given, text):
            continue
        if any(key not in fills for key in re.findall(r"\{(width|each|even)\}", one.words)):
            continue
        if one.sentence is None:
            out.append(one.words.format(**fills))
            continue
        out += [one.words.format(**fills | {name: _BOTH.sub("both plates", words) for name, words in found.groupdict().items()}) for said in assumed if (found := re.search(one.sentence, said))]
    out += [said.rstrip(".") for said in assumed if not sorted_out(kind, said)]
    return _joined(list(dict.fromkeys(out)))


def _joined(out: list[str]) -> list[str]:
    """What is said of one stress concentration in one part, and the two parts of a bond that run on the same length once."""
    at = next((one for one in out if one.startswith("the stress concentration at the holes by ")), None)
    if at is not None:  # what is said of one concentration is said in one part
        more = [one for one in out if "that concentration" in one]
        whole = ", ".join([at, *(one.replace("that concentration counted", "counted").replace(" for each bolt in that concentration", " for each bolt") for one in more)])
        out = [whole if one == at else one for one in out if one not in more]
    runs = [one for one in out if " running on at least" in one]
    if len(runs) == 2 and len({one.partition(" running on ")[2] for one in runs}) == 1:
        return [f"each part running on {one.partition(' running on ')[2]}" if one == runs[0] else one for one in out if one != runs[1]]
    return out


def sorted_out(kind: str, said: str) -> bool:
    """Whether a sentence of a report is one this file knows."""
    return any(one.kind == kind and one.sentence and re.search(one.sentence, said) for one in TAKEN) or any(re.search(one, said) for one in METHOD.get(kind, ()))


__all__ = ["GRANTED", "GRANTED_BARE", "METHOD", "TAKEN", "UNTAKEN", "sorted_out", "taken"]
