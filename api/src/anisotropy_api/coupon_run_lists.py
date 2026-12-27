"""The two lists of what a coupon's or a plate's run really uses (`run_lists`, ADR-0251), made from the plan and the setup it changes.

The run is sent the rows `planner.run_values` gives and no other, so the first list is read from those rows as the plan's changes leave them,
less the ones a step of the plan sets. A row takes one value, so a word in the quote of a step is no proof that the step took it: it counts
only where the step's line, what the step does (`MEANS`) or the setup holds it, as on the wing's page.

A size inside a worked-out force ("90 MPa × 20 mm × 1.04 mm") sets the force and not the coupon: it counts as used only where the coupon
itself has it, so a strip said to be 20 mm wide on a coupon 25 mm wide is shown."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

from anisotropy_engine.library import library_material

from . import planner, run_lists, run_rows, setup_tools, tool_list

RUNS = ("check", "run", "qa")
HELD = ", as the setup has it"  # this page's own words for a value no change moved
# What each step does in the words engineers use for it (as `part_run_lists.MEANS`): only words the step really takes, or its purpose
MEANS: dict[str, str] = {
    "coupon": "coupon specimen strip sample test tested tensile set setup laminate composite flat straight rectangular layup",
    "plate": "plate panel set setup laminate composite flat rectangular layup",
    "unnotched tension": "tension tensile pull pulled pulling unnotched stretch stretched grip grips gripped load loaded",
    "open-hole tension": "tension tensile pull pulled pulling open hole centre center central grip grips gripped load loaded",
    "three-point bending": "bend bending bent flexure flexural three point three-point supports support rests nose pushed push mid-span load loaded",
    "layup": "layup lay laid lays stack stacked stacking sequence plies ply bottom top first up from degrees symmetric mirrored each",
    "length": "length long",
    "width": "width wide",
    "tab_length": "tab tabs grip grips end ends bonded untabbed",
    "hole_diameter": "hole diameter across centre center central",
    "ply_thickness": "ply plies thick thickness total equal each",
    "material": "material ply lamina properties constants modulus moduli stiffness longitudinal transverse poisson poisson's ratio strengths strength shear "
                "fibre fiber fibres matrix tension compression tensile compressive own xt xc yt yc e1 e2 g12 v12 nu12 s made",
    "control": "force load loaded displacement travel stroke controlled control grip grips moved moves move pull pulled push pushed apply applied top",
    "value": "force load loaded displacement travel stroke pull pulled push pushed mean average stress nominal apply applied top grip grips total",
    "element_size": "mesh element elements size",
    "criteria": "criterion criteria failure judge judged",
    "hold": "hold held fix fixed clamp clamped built-in encastre pinned support supported simply rest rests edge edges side sides end ends",
    "move": "move moved moves displacement stroke pull pulled push pushed edge end",
    "force": "force load loaded pull pulled push pushed tension compression compress total edge end",
    "pressure": "pressure load loaded uniform face press pressed presses put apply applied suction over whole",
    "free": "free release released remove hold support",
    "unload": "unload remove removed load",
    "run": "run solve solved analyse analyze analysis static calculate results result strength stress strain displacement deflection",
}
ASKS = "break breaks fail fails survive hold holds safe strong enough"
PHRASES = ("first ply failure", "first ply to fail")
SIZES = {"length": "length", "width": "width", "tab_length": "tab length", "narrow_width": "narrow width", "narrow_length": "narrow length", "radius": "fillet radius",
         "span": "support span", "overhang": "overhang", "load_span": "loading span", "hole_diameter": "hole diameter", "thickness": "thickness"}
CONSTANTS = ("own_E1", "own_E2", "own_G12", "own_nu12", "own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6")
_LABEL_UNIT = re.compile(r"\s*\(([^()]*)\)\s*$")
_NOT_LISTED = frozenset({"form_version", "input", "units", "test", "supports", "loads", "regions"})  # said beside the size, or listed by region
_PLACES = ("edge", "side", "end", "face", "hole", "tab", "corner", "area", "region", "strip", "patch")


def _form(content: dict[str, Any]) -> dict[str, str]:
    return {key: str(value).strip() for key, value in setup_tools.form_of(content).items() if str(value or "").strip()}


def _after(content: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    return setup_tools.change_setup(content, planner.changes_of(steps)).content


def _set_by(steps: Iterable[dict[str, Any]]) -> set[str]:
    """The rows a step of the plan sets or restates, which its own line on the card says."""
    out: set[str] = set()
    for step in steps:
        change = step.get("change") or {}
        if change.get("action") == "layup":
            out |= {*setup_tools._ply_keys(), "symmetric"}
        elif change.get("action") == "row":
            out.add(str(change.get("key")))
        else:  # a row restated as the setup has it may carry no change
            out |= {f["key"] for f in setup_tools._fields() if str(step.get("line")).split(": ")[0] in {f["label"], *(f.get("labels") or {}).values()}}
    if "value" in out and any("so the Loading type is" in str(s.get("line")) for s in steps):
        out.add("control")
    return out


def _unit(key: str, form: dict[str, str]) -> str:
    """The unit of a row in the setup's own units, as its label has it; the load's is the loading type's."""
    labels = setup_tools.unit_labels(form)
    if key == "value":
        return labels["length"] if form.get("control") == "displacement" else labels["force"]
    f = setup_tools._field(key) or {}
    found = _LABEL_UNIT.search((f.get("labels") or {}).get(setup_tools.units_of(form), f.get("label", "")))
    return found.group(1) if found and f.get("kind") in ("number", "whole") else ""


def _with_unit(key: str, form: dict[str, str]) -> str:
    unit = _unit(key, form)
    return f"{form[key]} {unit}" if unit else form[key]


def _material(form: dict[str, str]) -> Any:
    try:
        return library_material(form["library"]) if form.get("library") else None
    except (ValueError, KeyError):
        return None


def _angles(form: dict[str, str]) -> list[str]:
    return [form[key] for key in setup_tools._ply_keys() if key in form]


def _mirrored(form: dict[str, str]) -> bool:
    return form.get("symmetric", "").lower() in ("yes", "true")


def _own_lengths(form: dict[str, str]) -> list[Decimal]:
    """The coupon's or the plate's own lengths in mm: its sizes, one ply and the whole stack."""
    in_mm = run_lists._LENGTHS.get(setup_tools.unit_labels(form)["length"], Decimal(1))
    out = []
    for key in (*SIZES, "ply_thickness"):
        try:
            out.append(Decimal(form[key]) * in_mm)
        except (KeyError, InvalidOperation):
            continue
    ply = Decimal(form["ply_thickness"]) * in_mm if setup_tools._decimal(form.get("ply_thickness")) is not None else None
    material = _material(form)
    if ply is None and material is not None and getattr(material, "ply_thickness", None):
        ply = Decimal(str(material.ply_thickness)) * 1000  # the library is in SI
        out.append(ply)
    return out + ([ply * len(_angles(form)) * (2 if _mirrored(form) else 1)] if ply is not None else [])


def _as_written(step: dict[str, Any], form: dict[str, str]) -> dict[str, Any]:
    """A step with its value in the setup's unit beside its line, where the line gives a number under a row's label, and without the sizes a
    worked-out force is multiplied by, which are the coupon's only where the coupon has them."""
    change = dict(step.get("change") or {})
    line = str(step.get("line"))
    key = change.get("key")
    if change.get("action") == "layup":
        plies = _angles(form) * (2 if _mirrored(form) else 1)
        change["angles"] = [float(a) for a in plies if setup_tools._decimal(a) is not None]
        line = f"{line} {' '.join(f'{a} degrees' for a in plies)}"
    elif change.get("action") == "row" and key == "value":
        change.pop("value", None)
        line = f"{re.sub(r'×\s*[^×=≈)]*', ' ', line)} {form.get('value', '')} {_unit('value', form)}"
    elif change.get("action") == "row" and key in form:
        ply = setup_tools._ply_keys()
        line = f"{line} {_with_unit(key, form)}{' degrees' if key in ply else ''} {form[key] if key in CONSTANTS else ''}"
    return {**step, "line": line, "change": change or None}


def _means(steps: Iterable[dict[str, Any]], form: dict[str, str]) -> list[str]:
    plate = form.get("test") == setup_tools.plate_test()
    out = [MEANS["plate" if plate else "coupon"], MEANS.get(form.get("test", ""), "")]
    for step in steps:
        change = step.get("change") or {}
        key = str(change.get("key") or "")
        out.append(MEANS.get(str(step.get("tool")), ""))
        if key:
            out.append(MEANS["material"] if key.startswith("own_") or key in ("library", "G13", "G23") else MEANS["layup"] if key.startswith("ply_") and key != "ply_thickness"
                       else MEANS.get(key, ""))
    return out


def not_used(sentence: str, steps: list[dict[str, Any]], unread: Iterable[str], after: dict[str, Any], every: bool, held: Iterable[str]) -> list[str]:
    """What the sentence says that the run of the setup `after` does not take. `held` is what the run takes of the setup, as the card says it."""
    form, held = _form(after), list(held)
    tools = list(dict.fromkeys(str(s.get("tool")) for s in steps))
    words = tool_list.step_words("planner", planner.OFFERED, "plate")
    material = _material(form)
    listed = run_lists.not_used(sentence, [_as_written(s, form) for s in steps], runs=(*RUNS, *(t for t in planner.OFFERED if t != "answer")), unread=unread, sent=held,
                                lengths_mm=_own_lengths(form), run_words=[words[t][0] for t in tools if t in words and t in ("run", "hold", "move", "force", "pressure")],
                                names=[*_means(steps, form), *held, *([material.name, form["library"]] if material is not None else [])], asks=ASKS, phrases=PHRASES)
    names = [] if material is None else [run_lists._marks_off(material.name)]
    # the material written closed up ("IM7/8552"), and a layup in the way the sentence writes it, where the stack is the setup's
    listed = [words for words in listed if not any(name and name in run_lists._marks_off(words) and len(words.split()) <= 3 for name in names)]
    return [run_lists.with_its_name(words, sentence) for words in listed]


def held_by(content: dict[str, Any], after: dict[str, Any], steps: list[dict[str, Any]], every: bool) -> list[str]:
    """What the run takes of the setup that no step of the plan says, one line for each kind of thing: only rows the run is sent."""
    form, values = _form(after), planner.run_values(after, every)
    said = _set_by(steps)
    left_out = {row.key for row in run_rows.not_used(form, values)}
    taken = {key for key in form if key not in said and key not in left_out and key not in run_rows.SAYS_ONLY and key not in _NOT_LISTED and not key.startswith("name_")}
    plate = form.get("test") == setup_tools.plate_test()
    out: list[str] = []
    sizes = [f"{words} {_with_unit(key, form)}" for key, words in SIZES.items() if key in taken]
    kind = "The plate" if plate else f"The {form['test']} coupon" if form.get("test") and "test" not in said else "The coupon"
    if sizes or (not plate and "test" in form and "test" not in said):
        out.append(f"{kind}{': ' if sizes else ''}{', '.join(sizes)}")
    plies = set(setup_tools._ply_keys()) | {"symmetric"}
    if _angles(form) and not plies <= said and plies & taken:
        out.append(f"Layup, bottom ply first: {setup_tools.layup_words(_angles(form), _mirrored(form))}")
    if "ply_thickness" in taken:
        out.append(f"Ply thickness {_with_unit('ply_thickness', form)}")
    material = _material(form)
    if material is not None and "library" in taken:
        out.append(f"Ply material {material.name}")
    own = [key for key in ("own_E", "own_nu", *CONSTANTS) if key in taken]
    if own:
        out.append(f"Your own ply material: {', '.join(f'{key[4:]} {_with_unit(key, form)}' for key in own)}")
    if not plate and form.get("value") and "value" in taken:
        out.append(f"Load: the top grip moved {_with_unit('value', form)}" if form.get("control") == "displacement" and form.get("test") != planner.BENDING_TEST
                   else f"Load: {_with_unit('value', form)}{', a displacement' if form.get('control') == 'displacement' else ', a force' if form.get('control') else ''}")
    elif "control" in taken:
        out.append(f"Loading type {form['control']}")
    lists, before, labels = setup_tools.lists_of(after), setup_tools.lists_of(content), setup_tools.unit_labels(form)
    lines = [str(s.get("line")) for s in steps]
    for name, words in (("supports", setup_tools.support_line), ("loads", setup_tools.load_line)):
        out += [line for entry in lists.get(name) or [] if entry in (before.get(name) or []) and not any(told.startswith(line := words(entry, labels)) for told in lines)
                for line in [words(entry, labels)]]
    done = {*SIZES, *plies, "ply_thickness", "library", "own_E", "own_nu", *CONSTANTS, "control", "value"}
    for key in form:  # any other row the run is sent, by its own label, so that none is silent
        if key in taken and key not in done and not _is_default(key, form):
            f = setup_tools._field(key) or {}
            label = _LABEL_UNIT.sub("", (f.get("labels") or {}).get(setup_tools.units_of(form), f.get("label", key)))
            out.append(f"{label}: {_with_unit(key, form)}")
    return out


def _is_default(key: str, form: dict[str, str]) -> bool:
    """Whether a row holds what the blank form holds, a standard setting."""
    f = setup_tools._field(key) or {}
    default = (f.get("defaults") or {}).get(setup_tools.units_of(form), f.get("default"))
    return default is not None and run_rows.same(form[key], default)


def _open(after: dict[str, Any], every: bool) -> list[str]:
    """What the software puts in for a row left blank that can change what the answer says, so it always shows."""
    form = _form(after)
    out = []
    if form.get("test") != setup_tools.plate_test() and not every and form.get("test") != planner.BENDING_TEST and "value" not in form:
        out.append("No load is given: the top grip is moved the small amount the software chooses")
    if not form.get("library") and any(key in form for key in CONSTANTS) and not all(key in form for key in CONSTANTS[4:]):
        out.append("Not all five strengths of your own ply are given, so no failure is judged")
    return out


def _folded(after: dict[str, Any], every: bool) -> list[dict[str, str]]:
    form = _form(after)
    out = []
    if material := _material(form):
        what = "stiffness and strengths" if "ply_thickness" in form else "stiffness, ply thickness and strengths"
        out.append({"how": "library", "says": f"The {what} of {material.name}, the library's"})
    if every:
        return out
    plate = form.get("test") == setup_tools.plate_test()
    blank = [words for key, words in list(SIZES.items())[:3] if key not in form]
    if not plate and form.get("test") in (None, planner.setup_tools.DOGBONE_TEST, "unnotched tension") and blank:
        out.append({"how": "standard", "says": f"The {' and the '.join(blank)}, from ASTM D3039 where its table has the layup"})
    if "element_size" not in form or _is_default("element_size", form):
        out.append({"how": "standard", "says": "The element size the software sets"})
    if not ("G13" in form and "G23" in form) and "library" in form:
        out.append({"how": "standard", "says": "G13 and G23 estimated by the software, as the library gives none"})
    if form.get("criteria", "all") == "all":
        out.append({"how": "standard", "says": "Every failure criterion the material's strengths allow"})
    return out


def lists(sentence: str, steps: list[dict[str, Any]], unread: Iterable[str], content: dict[str, Any], every: bool) -> tuple[list[dict[str, str]], list[str]]:
    """Both lists of a plan on a coupon or a plate: what its run also uses, and what its sentence says that the run does not use."""
    after = _after(content, steps)
    held = held_by(content, after, steps, every)
    unused = not_used(sentence, steps, unread, after, every, held)
    if not any(s.get("tool") == "run" for s in steps):  # a plan that runs nothing sends nothing
        return [], unused
    also = [{"how": "stand-in", "says": says} for says in _open(after, every)]
    for step in steps:
        region = (step.get("change") or {}).get("region")
        also += [{"how": "place", "says": says} for says in run_lists.pointed_at(sentence, step.get("quote"), _PLACES, str(region or ""))]
    return [*also, *({"how": "kept", "says": f"{says}{HELD}"} for says in held), *_folded(after, every)], unused
