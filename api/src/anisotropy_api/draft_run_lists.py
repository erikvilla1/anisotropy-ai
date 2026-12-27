"""The two lists of what a first draft really takes (`run_lists`, ADR-0251), made for a draft from its steps and the template it starts from.

A draft runs nothing: it hands FEA a part and the words of the sentence that are FEA's. So the first list is what that part holds that the
sentence did not say, the sizes of its shape in full and the rest, which is set in FEA, named with its main values. A coupon and a plate
start blank, so they hold nothing unsaid. The second list is what the sentence says that is in no size and in none of the words FEA is
given: FEA never sees it, so this card is the last place it can be seen.

A shape change takes its sizes and nothing else, so a word in its quote is no proof that the draft took it ("a tapered 5 m wing")."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Iterable

from anisotropy_engine.wing.shape_changes import change_wing_shape
from anisotropy_engine.wing.wing_file import WING_UNITS

from . import draft, repair_run_lists, repair_shape_tools, run_lists, wing_run_lists
from .proposals import _plain

# What a template is, in the words engineers use for it: only what its part really is
MEANS: dict[str, str] = {
    "coupon": "coupon specimen test sample straight flat rectangular laminate composite tension tensile unnotched astm d3039",
    "plate": "plate panel sheet laminate composite flat rectangular",
    "wing": "wing straight rectangular constant chord half span composite",
    "repair": "repair patch flush stepped step cut damage damaged area hole laminate panel composite bonded",
    "repair_on_top": "repair patch external on top over bonded step stepped damage damaged area hole laminate panel composite",
}
SHARED = "design draft draw model create build start new part template example size sized dimensions long wide length width diameter across thick set change it with"
UNTIL = "the example's until set in FEA"
# the tables of a repair that are not its shape: FEA sets them
_REPAIR_REST = ("parent", "adhesive", "applied")


def _changes(steps: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [s["change"] for s in steps if s.get("tool") not in ("template", "fea") and isinstance(s.get("change"), dict)]


def _restated(steps: Iterable[dict[str, Any]], entries: Iterable[dict[str, Any]]) -> set[str]:
    """The sizes and counts a step gives as the template already has them, which no change makes (`draft.as_it_is`), by key."""
    heads = [str(s.get("line")).split(":")[0] for s in steps if s.get("tool") not in ("template", "fea") and s.get("change") is None]
    return {e["key"] for e in entries if re.sub(r"\s*\(.*\)$", "", str(e.get("label"))) in heads}


def _wing(start: dict[str, Any], steps: list[dict[str, Any]], shape: dict[str, Any]) -> list[str]:
    changes = _changes(steps)
    wing = change_wing_shape(start, changes).wing if changes else start
    said = {c["size"] for c in changes if c.get("size")} | _restated(steps, shape["sizes"])
    geometry, units = wing["geometry"], WING_UNITS[wing["units"]]
    n, length = wing_run_lists._n, units["length"][1]
    words = wing_run_lists.shape_words(geometry, length)
    parts = [words["half_span"]] if not said & {"half_span", "span"} else []
    parts += [words[key] for key in ("chord", "airfoil") if key not in said]
    spars = [key for key in ("front_spar", "rear_spar") if key not in said]
    parts += [words["spars"]] if len(spars) == 2 else [f"{key.replace('_', ' ')} at {n(100 * geometry[key])} % of the chord" for key in spars]
    if "rib_spacing" not in said and not any("rib" in c["action"] or c.get("feature") == "ribs" for c in changes):
        parts.append(words["ribs"])
    rest = [f"{says}, {UNTIL}" for says, tables in wing_run_lists._wing_lines(wing, [], {"check"}) if tables != ("geometry",)]
    return [*([f"The wing's shape: {', '.join(parts)}, the example's"] if parts else []), *rest]


def _library(template: str, start: dict[str, Any], steps: list[dict[str, Any]]) -> list[dict[str, str]]:
    """The values of the library's materials the drafted part is of, folded on the card."""
    changes = _changes(steps)
    if template == "wing":
        folded = wing_run_lists._folded(change_wing_shape(start, changes).wing if changes else start, set())
    else:
        folded = repair_run_lists._folded(repair_shape_tools.change_repair_shape(start, changes).repair if changes else start, [])
    return [entry for entry in folded if entry["how"] == "library"]


def _repair(start: dict[str, Any], steps: list[dict[str, Any]], shape: dict[str, Any]) -> list[str]:
    changes = _changes(steps)
    after = repair_shape_tools.change_repair_shape(start, changes).repair if changes else start
    said = {"kind", "panel.held"}  # the template's own line says which repair it is, and how the panel is held is a support, set in FEA
    where = {key: ".".join(spec["at"]) for key, spec in (*repair_shape_tools.SIZES.items(), *repair_shape_tools.COUNTS.items())}
    said |= {where[key] for key in _restated(steps, [*shape["sizes"], *shape["counts"]])}
    for change in changes:
        if change.get("size"):
            said.add(where[change["size"]])
        elif change["action"] == "feature":
            said |= {"patch.shape"} if change["feature"] == "strip" else {"cover.overlap", "cover.layup", "cover"}
        else:
            said |= {"steps.plies"} if change["action"] == "regroup" else {"steps.count"} | ({"steps.plies"} if change["action"] == "regroup_steps" else set())
        if change.get("angles"):
            said.add("cover.layup" if change.get("feature") == "cover" else "patch.layup")
    out = []
    for says, paths in repair_run_lists._lines(after, said, {"solve"}):
        if paths[0].split(".")[0] in _REPAIR_REST or paths == ("patch",):
            continue
        out.append(f"{says}, the example's" if all(_at(after, p) == _at(start, p) for p in paths if "." in p) else f"{says}, as your message does not say")
    rest = [f"{says[0].lower()}{says[1:].replace(': ', ' (', 1)})" for says, paths in repair_run_lists._lines(after, said, set())
            if paths[0].split(".")[0] in _REPAIR_REST]
    return [*out, f"{rest[0][0].upper()}{rest[0][1:]}{''.join(f', {r}' for r in rest[1:-1])} and {rest[-1]}, {UNTIL}"]


def _at(repair: dict[str, Any], path: str) -> Any:
    table, _, key = path.partition(".")
    held = repair.get(table)
    return held.get(key) if key and isinstance(held, dict) else held


def _as_asked(step: dict[str, Any]) -> dict[str, Any]:
    """A step that scales or adds to a size, with its line saying the change the ways a sentence asks for it: "20 % longer", "twice"."""
    change = step.get("change") or {}
    if change.get("action") == "add":
        return {**step, "line": f"{step['line']} longer shorter wider narrower larger smaller bigger thicker thinner more less by"}
    if change.get("action") != "scale":
        return step
    factor = Decimal(str(change["factor"]))
    ways = [word for word, times in draft.TIMES_WORDS.items() if times == factor]
    return {**step, "line": f"{step['line']} {abs(factor - 1) * 100:g} %, {factor * 100:g} %, {factor:g} times {' '.join(ways)} "
                            f"{'longer wider larger bigger thicker more increase' if factor > 1 else 'shorter narrower smaller thinner less reduce'} by"}


def also_uses(template: str, start: dict[str, Any], steps: list[dict[str, Any]], shape: dict[str, Any]) -> list[dict[str, str]]:
    """What the drafted part holds that the sentence did not say. `start` is the template's own part and `shape` its shape map."""
    if draft.PAGES[template] == "coupon":
        return []
    lines = _wing(start, steps, shape) if template == "wing" else _repair(start, steps, shape)
    return [*({"how": "example" if "the example's" in says else "stand-in", "says": says} for says in lines), *_library(template, start, steps)]


def not_used(template: str, sentence: str, steps: list[dict[str, Any]], unread: Iterable[str], shape: dict[str, Any],
             holds: Iterable[str] = ()) -> list[str]:
    """What the sentence says that is in no size of the draft and in none of the words FEA is given. `holds` is what the card says
    the part has of its template."""
    words = next((str(s["change"]["words"]) for s in steps if s.get("tool") == "fea"), "")
    # the words as the sentence writes them, or the spans joined as a list where one could not be found in it (`draft.fea_message`)
    given = [words] if _plain(words) in _plain(sentence) else words.split(", ")
    own = [_as_asked(s) for s in steps if s.get("tool") != "fea"]
    entries = [*shape["sizes"], *(shape.get("counts") or [])]
    taken = {c.get("size") for c in _changes(own)} | _restated(own, entries) | {draft._COUNTS[c["action"]][0] for c in _changes(own) if c["action"] in draft._COUNTS}
    named = [" ".join([str(e.get("label")), *(e.get("names") or [])]) for e in entries if e["key"] in taken]
    return run_lists.not_used(sentence, own, runs=("template", *draft.TOOLS), unread=[*unread, *(g for g in given if g.strip())],
                              names=[SHARED, MEANS[template], draft.TITLES[template], *named], holds=holds)
