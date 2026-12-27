"""The two lists of what a coupon's or a plate's run really uses (`run_lists`, ADR-0251), made from the plan and the setup it changes.

The run is sent the rows `planner.run_values` gives and no other, so the first list is read from those rows as the plan's changes leave them,
less the ones a step of the plan sets. A row takes one value, so a word in the quote of a step is no proof that the step took it: it counts
only where the step's line, what the step does (`MEANS`) or the setup holds it, as on the wing's page.

A size inside a worked-out force ("90 MPa × 20 mm × 1.04 mm") sets the force and not the coupon: it counts as used only where the coupon
itself has it, so a strip said to be 20 mm wide on a coupon 25 mm wide is shown."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterable

from . import coupon_chosen, library_lines, planner, proposals, run_lists, run_rows, setup_tools, tool_list

RUNS = ("check", "run", "qa")
HELD = ", as the setup has it"  # this page's own words for a value no change moved
# What each step does in the words engineers use for it (as `part_run_lists.MEANS`): only words the step really takes, or its purpose
MEANS: dict[str, str] = {
    "coupon": "coupon specimen strip sample made test tested tensile set setup laminate composite flat straight rectangular layup stack thick thickness total",
    "plate": "plate panel made set setup laminate composite flat rectangular layup stack thick thickness total",
    "unnotched tension": "tension tensile pull pulled pulling unnotched stretch stretched grip grips gripped clamped load loaded",
    "open-hole tension": "tension tensile pull pulled pulling open hole centre center central grip grips gripped clamped load loaded",
    "three-point bending": "bend bending bent flexure flexural three point three-point supports support rests nose pushed push mid-span middle halfway load loaded",
    "four-point bending": "bend bending bent flexure flexural four point four-point supports support rests noses pushed push load loaded",
    "layup": "layup lay laid lays stack stacked stacking sequence plies ply bottom top first up from degrees symmetric mirrored each angle angles axis",
    "length": "length long",
    "width": "width wide",
    "tab_length": "tab tabs grip grips end ends bonded untabbed",
    "hole_diameter": "hole diameter across centre center central",
    "ply_thickness": "ply plies thick thickness total equal each",
    "material": "material ply lamina properties constants modulus moduli stiffness longitudinal transverse poisson poisson's ratio strengths strength shear "
                "fibre fiber fibres matrix tension compression tensile compressive own xt xc yt yc e1 e2 g12 v12 nu12 s made "
                "swap prepreg softer stiffer stronger weaker one",
    "control": "force load loaded displacement travel stroke controlled control grip grips moved moves move pull pulled push pushed apply applied top",
    "value": "force load loaded displacement travel stroke moved moves move pull pulled push pushed mean average stress nominal apply applied top grip grips total gives giving",
    "element_size": "mesh element elements size",
    "criteria": "criterion criteria failure judge judged",
    "hold": "hold held kept keep fix fixed cannot support supported supports rest rests slide sliding slip slipping edge edges side sides end ends own line same itself",
    "move": "move moved moves displacement stroke pull pulled push pushed edge end",
    "force": "force load loaded apply applied pull pulled push pushed tension compression compress total edge end",
    "pressure": "pressure load loaded uniform face press pressed presses put apply applied suction underside over whole",
    "free": "free release released remove hold support",
    "unload": "unload remove removed load",
    "run": "run solve solved analyse analyze analysis static calculate results result strength stress strain displacement deflection",
}
_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth one thicker thinner"
# "with 0 degrees along the applied load", "0 is along x", "angles from the x axis"
_DATUM = re.compile(r"(?<![\w./])0\s*(?:°|deg(?:rees?)?)?\s+(?:(?:is|runs?|points?|lies|being|taken|measured)\s+){0,2}(?:along|parallel to|in|on)\s+(?:the\s+)?[\w-]+(?:\s+(?:load|axis|direction))?"
                    r"|\bangles?\s+(?:(?:is|are|being)\s+)?(?:(?:counted|measured|taken|given)\s+)?(?:from|to)\s+(?:the\s+)?[\w-]+(?:\s+(?:load|axis|direction))?", re.IGNORECASE)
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


def _as_run(after: dict[str, Any], every: bool) -> tuple[dict[str, Any], list[str]]:
    """The setup as the run takes it, and what stands in where its test is one this run does not take: such a setup is sent as the tension
    strip the values leave unsaid, without the rows only its own test reads."""
    form = _form(after)
    left_out = {row.key: row for row in run_rows.not_used(form, planner.run_values(after, every))}
    if "test" not in left_out:
        return after, []
    taken = str(run_rows.UNSAID["test"])
    sizes = [f"{words} {_with_unit(key, form)}" for key, words in SIZES.items() if key in left_out]
    kept = {key: value for key, value in form.items() if key == "test" or key not in left_out}
    return {**after, "form": {**kept, "test": taken}}, [f"The setup's test is {form['test']}, and this run does not take it: it is run as an {taken} coupon"
                                                       + (f", without the {' and the '.join([', '.join(sizes[:-1]), sizes[-1]] if sizes[1:] else sizes)}" if sizes else "")]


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


_material = coupon_chosen.material_of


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
    sides = 2 if _mirrored(form) else 1
    if "ply_thickness" in form:
        plies = [n for n in map(setup_tools._decimal, re.split(r"[,;]\s*", form["ply_thickness"])) if n is not None]
        return out + [n * in_mm for n in plies] + [(sum(plies) if len(plies) > 1 else sum(plies) * len(_angles(form))) * in_mm * sides]
    material = _material(form)
    if material is None or material.ply_thickness_m is None:
        return out
    ply = Decimal(str(material.ply_thickness_m)) * 1000  # the library is in SI
    return [*out, *(t for one in (ply, Decimal(f"{ply:.3g}")) for t in (one, one * len(_angles(form)) * sides))]  # 0.18288 mm is written "0.183 mm"


def _held_as(form: dict[str, str], turned: bool) -> Callable[[str], bool]:
    """Whether a layup or a material written in the sentence is the setup's own: a layup by its plies one by one, counted from x where the
    plan turned it, and a material by its name with its marks off ("IM7/8552" is IM7 / 8552)."""
    plies = [float(a) for a in _angles(form) if setup_tools._decimal(a) is not None]
    plies += plies[::-1] if _mirrored(form) else []
    material = _material(form)
    names = [] if material is None else [run_lists._marks_off(material.name), run_lists._marks_off(form["library"])]

    def same(written: str) -> bool:
        for layup in [written, *([proposals._turn_layup(written)] if turned else [])]:
            parts = proposals._layup_parts(layup) if layup else None
            if parts is not None and parts[0] and parts[0] + (parts[0][::-1] if parts[1] else []) == plies:
                return True
        name = run_lists._marks_off(written)
        return len(name) > 2 and any(name in whole for whole in names)
    return same


# Which way a plate's edge is pulled: along this axis, in this sense; along the other in-plane axis it is sheared
_OUTWARD = {"Edge-Top": (2, 1), "Edge-Bottom": (2, -1), "Edge-Right": (1, 1), "Edge-Left": (1, -1)}


def _way_words(entry: dict[str, Any]) -> str:
    """The kind of load a plate's in-plane force or moved edge is, in a word a sentence would say it in; none where its sense is not known."""
    axis, sense = _OUTWARD.get(str(entry.get("region")), (0, 0))
    dofs = entry.get("dofs") or [entry.get("dof")]
    size = setup_tools._decimal(entry.get("total") if entry.get("total") not in (None, "") else entry.get("value"))
    if not axis or not size or len(dofs) != 1 or dofs[0] not in (1, 2, 3):
        return ""
    return "bending" if dofs[0] == 3 else "shear" if dofs[0] != axis else "pulled in tension" if (size > 0) == (sense > 0) else "pushed in compression"


def _setup_step(after: dict[str, Any], cases: int) -> dict[str, Any]:
    """The setup itself as something that receives: its test, its material, its plies one by one, how its edges are held and loaded, with the
    count of cases its message lists."""
    form, material, labels = _form(after), _material(_form(after)), setup_tools.unit_labels(_form(after))
    test = form.get("test") or str(run_rows.UNSAID["test"])
    said = [test, {planner.BENDING_TEST: "2 supports, 3 points", setup_tools.FOUR_POINT_TEST: "2 supports, 4 points"}.get(test, "")]
    if test != setup_tools.plate_test() and test not in setup_tools.BENDING_TESTS:
        said.append("2 ends gripped, pulled")
    lists = setup_tools.lists_of(after)
    supports = lists.get("supports") or []
    if edges := {str(entry.get("region")) for entry in supports if str(entry.get("region")).startswith("Edge-")}:
        said.append(f"{len(edges)} edges, {len(edges)} sides")
    for entry in supports:
        line = setup_tools.support_line(entry, labels)
        # a turn left free and a clamp are each other's opposite, so each is said only where a hold's own line says so
        said.append("clamped" if "encastre" in line or "tilt about x" in line and "tilt about y" in line else "simply supported, pinned" if "held along" in line else "")
    said += [_way_words(entry) for entry in (*supports, *(lists.get("loads") or []))]
    plies = [float(a) for a in _angles(form) * (2 if _mirrored(form) else 1) if setup_tools._decimal(a) is not None]
    return {"tool": "setup", "line": ". ".join(filter(None, [material.name if material is not None else "", *said, str(cases or "")])), "change": {"angles": plies}}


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
        line = f"{re.sub(r'×\s*[\d.]+\s*(?:mm|cm|m|in|ft|plies)\b', ' ', line)} {form.get('value', '')} {_unit('value', form)}"
    elif change.get("action") == "row" and key in form:
        ply = setup_tools._ply_keys()
        # a ply's angle as the sentence counts it, where the line turned it: "(30 counted from x is -60 counted from y ...)"
        turned = "".join(f" {n} degrees" for n in re.findall(r"\(([-+]?\d+(?:\.\d+)?) counted from x", line)) if key in ply else ""
        line = f"{line} {_with_unit(key, form)}{' degrees' if key in ply else ''} {form[key] if key in CONSTANTS else ''}{turned}"
    return {**step, "line": line, "change": change or None}


def _names(steps: list[dict[str, Any]], form: dict[str, str]) -> list[str]:
    """The words engineers use for what this plan's steps do: what a number with no unit is of, and never what the run holds."""
    out = [MEANS["plate" if form.get("test") == setup_tools.plate_test() else "coupon"], MEANS.get(form.get("test", ""), "")]
    for step in steps:
        key = str((step.get("change") or {}).get("key") or "")
        out.append(MEANS.get(str(step.get("tool")), ""))
        if key:
            out.append(MEANS["material"] if key.startswith("own_") or key in ("library", "G13", "G23") else MEANS["layup"] if key.startswith("ply_") and key != "ply_thickness"
                       else MEANS.get(key, ""))
        if key.startswith("ply_"):
            out.append(_ORDINALS)
    return out


def _axis_words(sentence: str, steps: Iterable[dict[str, Any]], form: dict[str, str]) -> list[str]:
    """The words that say where 0 degrees points ("with 0 along the length"), where the plan read them: its layup's step says so when it did
    not. A layup kept from the setup is counted from y, so only words that say y are its own."""
    laid = [s for s in steps if (s.get("change") or {}).get("action") == "layup" or str((s.get("change") or {}).get("key")).startswith("ply_")]
    way = proposals.angle_reference(sentence, form.get("test") == setup_tools.plate_test())
    if way not in ("x", "y") or way == "x" and not any("counted from x" in str(s.get("line")) for s in laid):
        return []
    return [m.group() for m in _DATUM.finditer(sentence)]


def not_used(sentence: str, steps: list[dict[str, Any]], unread: Iterable[str], after: dict[str, Any], every: bool, holds: Iterable[str],
             cases: int = 0) -> list[str]:
    """What the sentence says that the run of the setup `after` does not take. `holds` is what the run takes beside the plan's steps, as the
    card's other list says it."""
    form = _form(after)
    words = tool_list.step_words("planner", planner.OFFERED, "plate")
    material = _material(form)
    turned = any("counted from x" in str(s.get("line")) for s in steps)
    sizes = [Decimal(str(v)) * run_lists._LENGTHS.get(setup_tools.unit_labels(form)["length"], Decimal(1))
             for key, v in ({} if every else coupon_chosen.chosen(form)).items() if key in (*coupon_chosen.SIZE_ROWS, "overhang")]
    return run_lists.not_used(sentence, [*(_as_written(s, form) for s in steps), _setup_step(after, cases)],
                              runs=(*RUNS, "setup", *(t for t in planner.OFFERED if t != "answer")), unread=[*unread, *_axis_words(sentence, steps, form)],
                              lengths_mm=[*_own_lengths(form), *sizes], holds=holds, run_words=[words["run"][0]] if any(s.get("tool") == "run" for s in steps) else [],
                              names=[*_names(steps, form), *([material.name, form["library"]] if material is not None else [])], same=_held_as(form, turned))


def held_by(content: dict[str, Any], after: dict[str, Any], steps: list[dict[str, Any]], every: bool) -> tuple[list[str], list[str]]:
    """What the run takes of the setup that no step of the plan says, one line for each kind of thing, only rows the run is sent: first what
    the setup was given, then the rows that hold what the blank form starts with, which nobody chose."""
    form, values = _form(after), planner.run_values(after, every)
    said = _set_by(steps)
    left_out = {row.key for row in run_rows.not_used(form, values)}
    taken = {key for key in form if key not in said and key not in left_out and key not in run_rows.SAYS_ONLY and key not in _NOT_LISTED and not key.startswith("name_")}
    plate = form.get("test") == setup_tools.plate_test()
    if not every:
        taken -= {key for key in taken if coupon_chosen.left_to_the_run(key, form[key], plate, setup_tools.units_of(form))}
    own_test = "test" in form and "test" not in said and form["test"] == _form(content).get("test")  # not one the run puts in its place
    out: list[str] = []
    sizes = [f"{words} {_with_unit(key, form)}" for key, words in SIZES.items() if key in taken and not (key == "overhang" and _is_default(key, form))]
    kind = "The plate" if plate else f"The {form['test']} coupon" if own_test else "The coupon"
    if sizes:
        out.append(f"{kind}: {', '.join(sizes)}")
    elif not plate and own_test:
        out.append(f"Test: {form['test']}")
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
        kept = [words(entry, labels) for entry in lists.get(name) or [] if entry in (before.get(name) or [])]
        out += [line for line in kept if not any(told.startswith(line) for told in lines)]
    starting: list[str] = []
    done = {*SIZES, *plies, "ply_thickness", "library", "own_E", "own_nu", *CONSTANTS, "control", "value"}
    for key in form:  # any other row the run is sent, by its own label, so that none is silent
        if key in taken and key not in done or key == "overhang" and key in taken and _is_default(key, form):
            f = setup_tools._field(key) or {}
            label = _LABEL_UNIT.sub("", (f.get("labels") or {}).get(setup_tools.units_of(form), f.get("label", key)))
            (starting if _is_default(key, form) else out).append(f"{label}: {_with_unit(key, form)}")
    return out, starting


def _is_default(key: str, form: dict[str, str]) -> bool:
    """Whether a row holds what the blank form holds, a standard setting."""
    f = setup_tools._field(key) or {}
    default = (f.get("defaults") or {}).get(setup_tools.units_of(form), f.get("default"))
    return default is not None and run_rows._same(form[key], default)


def _and(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _open(form: dict[str, str], chosen: dict[str, Any], every: bool, steps: Iterable[dict[str, Any]]) -> list[str]:
    """What the software puts in for a row left blank that can change what the answer says, so it always shows."""
    out = []
    test, plate = form.get("test"), form.get("test") == setup_tools.plate_test()
    if "value" in chosen:
        out.append(f"No load is given: the {'loading nose' if test == planner.BENDING_TEST else 'top grip'} is moved "
                   f"{library_lines.figure(chosen['value'])} {setup_tools.unit_labels(form)['length']}, which the software sets")
    needed = ("length", "width", *(("span",) if test == planner.BENDING_TEST else () if plate else ("tab_length",)))
    if not every and (blank := [SIZES[key] for key in needed if key not in form and key not in chosen]):
        out.append(f"The {_and(blank)} {'is' if len(blank) == 1 else 'are'} not given, and the software sets none: the check asks for {'it' if len(blank) == 1 else 'them'}")
    material = _material(form)
    if material is not None and material.lamina.strengths is None:
        out.append(f"The library gives no strengths for {material.name}, so no failure is judged")
    elif material is None and any(key in form for key in CONSTANTS) and not all(key in form for key in coupon_chosen.STRENGTHS) \
            and not any("no failure load is given" in str(s.get("line")) for s in steps):  # a step that blanks them says so
        out.append("Not all five strengths of your own ply are given, so no failure is judged")
    return out


def _library(form: dict[str, str]) -> list[str]:
    material = _material(form)
    if material is None:
        return []
    ply = "" if "ply_thickness" in form or material.ply_thickness_m is None else f"; ply thickness {library_lines.figure(material.ply_thickness_m * 1000)} mm"
    return [f"{library_lines.library_line(material.name, material.material_id)}{ply}"]


def _standard(form: dict[str, str], chosen: dict[str, Any], every: bool) -> list[str]:
    """The settings the software makes, each with its number and unit as the run takes it."""
    out, unit = [], setup_tools.unit_labels(form)["length"]
    size = lambda key: f"{SIZES.get(key, key)} {library_lines.figure(chosen[key])} {unit}"  # noqa: E731
    named = coupon_chosen.d3039_class(form)
    ours = "tab_length" in chosen and named == "balanced"  # the table gives this class no grip length
    if from_table := [size(key) for key in coupon_chosen.SIZE_ROWS if key in chosen and not (key == "tab_length" and ours)]:
        said = _and(from_table)
        out.append(f"{said[0].upper()}{said[1:]}, from {coupon_chosen.D3039} Table 2 ({coupon_chosen.CLASSES[named or ''][0]})")
    elif "standard" in chosen:
        out.append(f"The test standard {coupon_chosen.D3039}, as none is named")
    if ours:
        out.append(f"A tab length of {library_lines.figure(chosen['tab_length'])} {unit} in each grip, the software's choice, as {coupon_chosen.D3039} Table 2 gives none")
    if "strain_length" in chosen:
        out.append(f"Strain read over a gauge length of {library_lines.figure(chosen['strain_length'])} {unit}, centred on the "
                   f"{'hole' if form.get('test') == setup_tools.OPEN_HOLE_TEST else 'coupon'}")
    if "overhang" in chosen:
        out.append(f"An overhang of {library_lines.figure(chosen['overhang'])} {unit} past each support: half the length less the span")
    if "element_size" in chosen:
        more = {setup_tools.OPEN_HOLE_TEST: f", finer round the hole: {coupon_chosen.ROUND_THE_HOLE} elements round it in {coupon_chosen.RINGS} rings", setup_tools.plate_test(): " (larger where nonlinear geometry is switched on)"}.get(form.get("test", ""), "")
        out.append(f"An element size of {library_lines.figure(chosen['element_size'])} {unit}, which the software sets{more}")
    if shear := [key for key in ("G13", "G23") if key in chosen]:
        modulus, material = setup_tools.unit_labels(form)["stress"], _material(form)
        if material is None:
            out.append(f"{' and '.join(shear)} taken as your G12, {library_lines.figure(chosen[shear[0]])} {modulus}")
        else:
            tape = (material.architecture or "").lower().startswith("unidirectional")
            rule = {"G13": "G12", "G23": "E2 / 3" if tape else "G12"}
            out.append(f"{' and '.join(f'{key} = {rule[key]} = {library_lines.figure(chosen[key])} {modulus}' for key in shear)}, estimated, as the library gives none")
    return out


def _judged(form: dict[str, str], every: bool) -> list[str]:
    names = coupon_chosen.criteria_of(form, every or form.get("test") == setup_tools.plate_test())
    return [f"The {_and(names)} {'criterion' if len(names) == 1 else 'criteria'}, all that the ply's strengths allow"] if names and form.get("criteria", "all") == "all" else []


# a standard setting is what the message states only where the message speaks of it: the number alone is as often of something else
_SPEAKS_OF = (("element size", re.compile(r"\b(?:mesh|elements?)\b", re.IGNORECASE)), ("gauge length", re.compile(r"\b(?:gau?ge|extensometer|strain read)\b", re.IGNORECASE)))


def lists(sentence: str, steps: list[dict[str, Any]], unread: Iterable[str], content: dict[str, Any], every: bool,
          cases: int = 0) -> tuple[list[dict[str, str]], list[str]]:
    """Both lists of a plan on a coupon or a plate: what its run also uses, and what its sentence says that the run does not use."""
    after, instead = _as_run(_after(content, steps), every)
    left_out = {row.key for row in run_rows.not_used(_form(after), planner.run_values(after, every))}
    form = {key: text for key, text in _form(after).items() if key not in left_out}
    chosen = {} if every else coupon_chosen.chosen(form)
    held, starting = held_by(content, after, steps, every)
    library, opened, standard, judged = _library(form), _open(form, chosen, every, steps), _standard(form, chosen, every), _judged(form, every)
    spoken = [line.split(" (larger")[0] for line in standard for words, said in _SPEAKS_OF if words in line and said.search(sentence)]
    unused = not_used(sentence, steps, unread, {**after, "form": form}, every, [*held, *starting, *opened, *library, *judged, *spoken], cases)
    if not any(s.get("tool") == "run" for s in steps):  # a plan that runs nothing sends nothing
        return [], unused
    also = [{"how": "stand-in", "says": says} for says in [*instead, *opened]]
    for step in steps:
        region = (step.get("change") or {}).get("region")
        also += [{"how": "place", "says": says} for says in run_lists.pointed_at(sentence, step.get("quote"), _PLACES, str(region or ""))]
    return [*also, *({"how": "kept", "says": f"{says}{HELD}"} for says in held), *({"how": "library", "says": says} for says in library),
            *({"how": "standard", "says": says} for says in [*standard, *judged, *(f"{says}, the form's starting value" for says in starting)])], unused
