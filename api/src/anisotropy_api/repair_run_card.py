"""What a repair's plan card says of its run (`run_card`, ADR-0251).

The values are read from the record the engine builds of the repair file (`repair_from_dict`), which the hand calculation, the sweep and the three
solvers are given. Not every run reads every value: `read_by` says which does, and a value that none of a plan's runs reads stands in a row that
says so, so a strength or a load the message gives is not taken for one the answer rests on."""

from __future__ import annotations

from typing import Any, Callable, Iterable, Iterator

from anisotropy_engine.library import find_dataset
from anisotropy_engine.repair import Repair, RepairChange, repair_from_dict, repair_unstated
from anisotropy_engine.repair.changes import FILE_KINDS, QUANTITIES, change_repair, from_library, in_file_units, in_units
from anisotropy_engine.repair.ranges import ranged_name
from anisotropy_engine.units import UNIT_SYSTEMS

from . import planner_kinds, run_card
from .run_card import Said, number

Path = tuple[str, ...]
SLICES = frozenset({"solve", "bond", "plies"})  # the runs that model the slice
FOLLOWED = frozenset({"bond", "plies"})  # those that raise a pull of their own
HAND = frozenset({"hand", "sweep"})
EVERY = SLICES | HAND
NOT_USED = "{}, not used by this run"
# as `repair_model.FINE_PER_BONDLINE` and `repair_bond.FINE_PER_BONDLINE`, held to them by a test
FINE_PER_BONDLINE = {"solve": 8, "bond": 4, "plies": 4}
MATERIALS = {"parent_material": "Laminate ply", "patch_material": "Patch ply", "cover_material": "Cover ply"}
_LAMINATE, _SHAPE, _PATCH, _COVER, _GLUE, _PANEL, _LOADS = "Laminate", "Repair", "Patch", "Cover plies", "Adhesive", "Panel", "Load"
_POCKET, _PART, _RANGE = "Resin in the deepest step", "Between the patch's plies", "Carried again at a low and a high"
# the order an engineer checks them in: the load first
ORDER = (_LOADS, "Sweep", "Solve of the slice", _GLUE, _PANEL, _RANGE, _SHAPE, _LAMINATE, MATERIALS["parent_material"], _PATCH, MATERIALS["patch_material"], _COVER,
         MATERIALS["cover_material"], _POCKET, _PART)
# what no number of a run moves with: the two kinds of ply's fields a repair never sets, and a strain no repair file states
NEVER_SET = {"thermal_expansion", "strain_limits", "plastic_strain"}


def _in(kind: str, name: str) -> Callable[[Any, dict[str, Any]], str]:
    """A value in the repair file's own unit of its kind."""
    def words(value: Any, file: dict[str, Any]) -> str:
        scale, unit = UNIT_SYSTEMS[file["units"]][kind]
        return f"no {name} set" if value is None else f"{name} {number(value / scale)} {unit}".strip()
    return words


def _pure(name: str) -> Callable[[Any, dict[str, Any]], str]:
    return lambda value, file: f"no {name} set" if value is None else f"{name} {number(value)}"


def _stack(whose: str) -> Callable[[Any, dict[str, Any]], str]:
    def words(value: Any, file: dict[str, Any]) -> str:
        return f"[{'/'.join(number(a) for a in value)}], {len(value)} {'ply' if len(value) == 1 else 'plies'}, {whose}" if value else ""
    return words


def _between(law: str, mode: str) -> tuple[str, Callable[[Any, dict[str, Any]], str]]:
    kind = {"stiffness": "stress", "strength": "stress", "energy": "N"}[law]

    def words(value: Any, file: dict[str, Any]) -> str:
        if value is None:
            return f"stiffness in {mode} worked out from the plies beside it"
        system = UNIT_SYSTEMS[file["units"]]
        scale, unit = system[kind]
        if law == "stiffness":
            scale, unit = scale / system["length"][0], f"{unit}/{system['length'][1]}"
        return f"{'fracture energy' if law == 'energy' else law} in {mode} {number(value / scale)} {unit}"
    return _PART, words


# a ply's values, in the row of its own material
_PLY_WORDS: dict[Path, Callable[[Any, dict[str, Any]], str]] = {
    ("name",): lambda v, f: str(v),
    ("weave",): lambda v, f: {"tape": "fibres one way", "woven": "woven, fibres both ways"}.get(v, str(v)),
    ("ply_thickness_m",): _in("length", "ply thickness"),
    **{("lamina", key): _in("modulus", key) for key in ("E1", "E2", "G12")}, ("lamina", "nu12"): _pure("nu12"),
    ("lamina", "strengths"): lambda v, f: "no strengths set",
    **{("lamina", "strengths", key): _in("stress", key) for key in ("F1t", "F1c", "F2t", "F2c", "F6")},
    ("through",): lambda v, f: "no constants through the thickness set",
    **{("through", key): _in("modulus", key) for key in ("E3", "G13", "G23")}, **{("through", key): _pure(key) for key in ("nu13", "nu23")},
    ("energies",): lambda v, f: "no fracture energies set",
    **{("energies", key): (lambda v, f, words=f"fracture energy {words}": "" if v is None else _in("N", words)(v, f)) for key, words in {
        "fibre_tension": "of the fibres pulled", "fibre_compression": "of the fibres crushed", "matrix_tension": "of a crack along the fibres pulled open",
        "matrix_shear": "of a crack along the fibres slid", "weft_tension": "of the weft pulled", "weft_compression": "of the weft crushed"}.items()},
    ("shear",): lambda v, f: "its shear taken as elastic until it breaks",
    **{("shear", key): (lambda v, f, words=words, kind=kind: "" if v is None else (_in(kind, words) if kind else _pure(words))(v, f)) for key, (words, kind) in {
        "yield_pa": ("shear yields at", "stress"), "hardening_pa": ("shear hardening", "stress"), "power": ("shear hardening power", None),
        "onset_pa": ("shear softens from", "stress"), "rate": ("shear softening rate", None), "most": ("largest shear softening", None)}.items()},
}
WORDS: dict[Path, tuple[str, Callable[[Any, dict[str, Any]], str]]] = {
    ("parent_angles",): (_LAMINATE, _stack("from the bottom face up")),
    ("kind",): (_SHAPE, lambda v, f: {"flush": "a flush patch in a stepped cut", "external": "a patch bonded on top over a hole"}.get(v, str(v))),
    ("steps",): (_SHAPE, lambda v, f: f"{v} {'step' if v == 1 else 'steps'}"),
    ("plies_per_step",): (_SHAPE, lambda v, f: f"{v} {'ply' if v == 1 else 'plies'} in each step"),
    ("step_length_m",): (_SHAPE, _in("length", "step length")),
    ("step_lengths_m",): (_SHAPE, lambda v, f: f"step lengths from the widest step inward {_each(v, f)}" if v else ""),
    ("damage_diameter_m",): (_SHAPE, _in("length", "damage diameter")),
    ("patch_shape",): (_SHAPE, lambda v, f: {"round": "round", "strip": "a strip across the whole panel"}.get(v, str(v))),
    ("patch_angles",): (_PATCH, _stack("from the laminate up")),
    ("patch_overlap_m",): (_PATCH, lambda v, f: _in("length", "reaches past the edge of the hole by")(v, f) if f.get("kind") == "external" else ""),
    ("cover_angles",): (_COVER, lambda v, f: _stack("from the patch up")(v, f) or ("" if f.get("kind") == "external" else "none")),
    ("cover_overlap_m",): (_COVER, lambda v, f: _in("length", "reach past the widest cut by")(v, f) if "cover" in f else ""),
    ("adhesive", "shear_modulus_pa"): (_GLUE, _in("stress", "shear modulus")),
    ("adhesive", "thickness_m"): (_GLUE, _in("length", "bondline thickness")),
    ("adhesive", "shear_strength_pa"): (_GLUE, _in("stress", "shear strength")),
    ("adhesive", "poisson_ratio"): (_GLUE, _pure("Poisson's ratio")),
    ("adhesive", "peel_strength_pa"): (_GLUE, _in("stress", "peel strength")),
    ("adhesive", "peel_energy_j_m2"): (_GLUE, _in("N", "fracture energy in peel")),
    ("adhesive", "shear_energy_j_m2"): (_GLUE, _in("N", "fracture energy in shear")),
    ("panel_length_m",): (_PANEL, _in("length", "length along the load")),
    ("panel_width_m",): (_PANEL, _in("length", "width")),
    ("panel_held",): (_PANEL, lambda v, f: {"flat": "held flat on its back face", "ends": "gripped at its two ends, free to bend between them"}.get(v, str(v))),
    ("gauge_length_m",): (_PANEL, lambda v, f: "" if v is None else _in("length", "gauge length")(v, f)),
    ("gauge_face",): (_PANEL, lambda v, f: f"gauge on the {v} face" if "gauge" in f.get("panel", {}) else ""),
    ("pocket",): (_POCKET, lambda v, f: ""),
    ("pocket", "name"): (_POCKET, lambda v, f: str(v)), ("pocket", "modulus_pa"): (_POCKET, _in("modulus", "modulus")),
    ("pocket", "poisson_ratio"): (_POCKET, _pure("Poisson's ratio")),
    ("delamination",): (_PART, lambda v, f: "the patch's plies are taken as one solid"),
    ("delamination", "between"): (_PART, lambda v, f: {"plies": "between every two plies", "groups": "between one step's plies and the next"}.get(v, str(v))),
    **{("delamination", f"{mode}_{law}_{unit}"): _between(law, mode) for mode in ("peel", "shear")
       for law, unit in (("stiffness", "pa_m"), ("strength", "pa"), ("energy", "j_m2"))},
}
# the loads aside, what a message may state and a run take otherwise: the strengths, how the panel is held and the plies' names
_CONDITIONS = {("adhesive", "shear_strength_pa"), ("adhesive", "peel_strength_pa"), ("adhesive", "peel_energy_j_m2"), ("adhesive", "shear_energy_j_m2"),
               ("panel_held",), ("gauge_length_m",), ("gauge_face",)}
# a value the repair takes when its file does not say: where the file would
DEFAULTS: dict[Path, Path] = {("kind",): ("kind",), ("plies_per_step",): ("steps", "plies"), ("patch_shape",): ("patch", "shape"), ("patch_angles",): ("patch", "layup"),
                              ("panel_held",): ("panel", "held"), ("cover_angles",): ("cover", "layup"), ("delamination",): ("delamination",)}


def _each(values: Iterable[float], file: dict[str, Any]) -> str:
    scale, unit = UNIT_SYSTEMS[file["units"]]["length"]
    return f"{', '.join(number(v / scale) for v in values)} {unit}"


def read_by(path: Path, repair: Repair) -> frozenset[str]:
    """Which runs a field of the repair's record can move the answer of: held, field by field, to what the solvers build and report
    (`tests/fixtures/repair/run-reads.json`, written by `fea/tests/test_repair_run_reads.py`)."""
    if path[0] in MATERIALS and len(path) > 1:
        if path[1] in ("energies", "shear"):
            return frozenset({"plies"})
        return frozenset({"solve", "plies"}) if path[1:3] == ("lamina", "strengths") else SLICES if path[1] == "through" else EVERY
    if path[0] == "adhesive":
        return {"poisson_ratio": SLICES, "peel_strength_pa": SLICES, "peel_energy_j_m2": FOLLOWED, "shear_energy_j_m2": FOLLOWED}.get(path[1], EVERY)
    if path[0] == "panel_width_m":  # a strip is the same all across its panel
        return frozenset({"plies"} if repair.patch_shape == "round" else ())
    if path[0] in ("panel_length_m", "panel_held", "gauge_length_m", "gauge_face"):
        return SLICES
    return frozenset({"plies"}) if path[0] in ("delamination", "range") else HAND | {"solve"} if path[0] == "load" else EVERY


def _rows(repair: Repair) -> Iterator[tuple[Path, str, Any, Callable[[Any, dict[str, Any]], str]]]:
    """Every field of the record with the row it stands in and its words. A patch or a cover of the laminate's own ply says so once."""
    for path, value in run_card.fields_of(repair):
        if path[-1] in NEVER_SET and value in (None, 0.0):
            continue
        if path[0] not in MATERIALS:
            what, words = WORDS.get(path) or (path[0].replace("_", " ").capitalize(), lambda v, f, path=path: run_card.plain_name(path[1:] or path, v))
            yield path, what, value, words
            continue
        if path[0] != "parent_material" and getattr(repair, path[0]) == repair.parent_material:
            if path[1:] == ("name",):
                yield path[:1], MATERIALS[path[0]], value, lambda v, f: "the same as the laminate's"
            continue
        yield path, MATERIALS[path[0]], value, _PLY_WORDS.get(path[1:], lambda v, f, path=path: run_card.plain_name(path[1:], v))


def _load(load: float | None, file: dict[str, Any]) -> str:
    scale, unit = UNIT_SYSTEMS[file["units"]]["N"]
    return "none set" if load is None else f"{number(abs(load) / scale)} {unit} of width, {'pushing' if load < 0 else 'pulling'}"


def said_of(repair: Repair, load: float | None, file: dict[str, Any], tools: set[str]) -> list[Said]:
    """Every field of the record the runs are given, in words, with the load beside it. `file` is the repair file it was built from, for its
    units. A value no run of `tools` reads stands in a row that says so, or is left out where it is not set; with no run, each in its own row."""
    out: list[Said] = []
    covered = bool(repair.cover_angles)
    rows = [(path, what, value, words) for path, what, value, words in _rows(repair) if covered or path[0] != "cover_material"]
    rows += [(("range", path), _RANGE, ends, lambda v, f, path=path: f"{ranged_name(path)} {number(v[0])} and {number(v[1])}{_ranged_unit(path, f)}")
             for path, ends in (file.get("range") or {}).items()]
    first = list(WORDS)
    rows = [(("load",), _LOADS, load, _load), *sorted(rows, key=lambda row: (ORDER.index(row[1]) if row[1] in ORDER else len(ORDER), first.index(row[0]) if row[0] in WORDS else 0))]
    for path, what, value, words in rows:
        said = words(value, file)
        if not said:
            continue
        if tools and not tools & read_by(path, repair):
            if value is not None:  # the load is the one such value that stands open, beside the pull the run takes in its place
                out.append(Said(path, what, f"{said}, which this run does not use", True) if path == ("load",) else Said(path, NOT_USED.format(what), said))
            continue
        strength = path[0] in MATERIALS and path[1:3] == ("lamina", "strengths")
        named = path[0] in MATERIALS and path[1:] in ((), ("name",))
        out.append(Said(path, what, said, what in (_LOADS, _RANGE) or path in _CONDITIONS or strength or named))
    return out


def _ranged_unit(path: str, file: dict[str, Any]) -> str:
    table, key = path.split(".", 1)
    kind = FILE_KINDS.get(table, {}).get(key)
    return f" {UNIT_SYSTEMS[file['units']][kind][1]}" if kind else ""


def _tested_at(file: dict[str, Any]) -> Iterator[Said]:
    """The condition the library's values were tested at, in their records' own words: a run takes no other."""
    for table, what in (("parent", "Laminate ply"), ("patch", "Patch ply"), ("cover", "Cover ply")):
        held = file.get(table)
        if isinstance(held, dict) and "library" in held:
            yield Said((table, "conditions"), what, f"test condition: {_condition(held)}", True)
    if any(item["of"] == "the adhesive" for item in from_library(file)):
        held = file["adhesive"]
        yield Said(("adhesive", "conditions"), _GLUE, f"values published for {find_dataset(held['library'], None)['name']}, which are not design values, "
                   f"test condition: {_condition(held)}", True)


def _condition(table: dict[str, Any]) -> str:
    try:
        return find_dataset(table["library"], table.get("dataset"))["conditions"].split(". ")[0].rstrip(".")
    except (ValueError, KeyError):
        return "a condition its record does not give"


def _runs(file: dict[str, Any], steps: list[dict[str, Any]], repair: Repair, tools: set[str]) -> Iterator[Said]:
    """How each run of the plan is worked: what its step says of it, and what the software sets."""
    at = file  # nothing at all where the plan states the repair itself: the units are read from what its steps leave
    target = None
    for step in steps:
        tool, change = step.get("tool"), step.get("change") or {}
        if tool in (*planner_kinds.REPAIR_CHANGES, "use_pick"):
            at = change_repair(at, RepairChange(**change))
        elif tool == "sweep":
            target = yield from _sweep(at, change, UNIT_SYSTEMS[at["units"]])
        elif tool == "solve":
            if not repair.external:
                yield Said(("solve", "cut_faces"), "Solve of the slice", "the adhesive on the cut faces bonded" if change.get("cut_faces") == "bonded" else
                           "the adhesive on the cut faces left open, so it carries nothing there", True)
            judged = any(m.lamina.strengths is not None for m in (repair.parent_material, repair.patch_material, repair.cover_material) if m is not None)
            yield Said(("solve", "criterion"), "Solve of the slice", "plies checked by maximum stress" if judged else "plies not checked, as no ply states its strengths", True)
            if target:
                yield Said(("solve", "target"), "Solve of the slice", f"the sweep's pick held to {target}", True)
    for tool, words in (("bond", "the run that follows the bond raises a pull of its own from nothing until it lets go"),
                        ("plies", "the run that follows the plies raises a pull of its own from nothing until they and the bond cannot hold it")):
        if tool in tools:
            yield Said((tool, "pull"), _LOADS, words, True)
    if tools & SLICES:
        for tool in sorted(tools & SLICES, key=("solve", "bond", "plies").index):
            scale, unit = UNIT_SYSTEMS[at["units"]]["length"]
            size = float(f"{repair.adhesive.thickness_m / FINE_PER_BONDLINE[tool] / scale:.4g}")
            yield Said((tool, "mesh"), "Finite element model", f"elements at most {number(size)} {unit} long beside the edges of the bond "
                       f"{ {'solve': 'in the solve', 'bond': 'as the bond is followed', 'plies': 'as the plies are followed'}[tool]}")
        yield Said(("software", "slice"), "Finite element model", "a slice along the load through the middle of the repair")
    yield Said(("software", "left_out"), "Left out", "temperature, moisture, repeated loading and buckling")
    yield Said(("software", "method"), "Method", "its own numerical settings are fixed and not listed here")


def _sweep(at: dict[str, Any], change: dict[str, Any], system: dict[str, Any]) -> Iterator[Said]:
    """What a sweep varies and the load it picks at, which is not the load on the panel; returns that load in words."""
    quantity, factor = change["quantity"], change.get("factor")
    if quantity == "steps":
        varied = "every way the same plies group into equal steps"
    else:
        table, key, kind, _ = QUANTITIES[quantity]
        own = lambda value: in_file_units(at, value, change.get("unit"), kind)  # noqa: E731
        now, unit = at[table].get(key), system[kind][1]
        if change.get("values"):
            varied = f"{_quantity(quantity)} at {', '.join(number(own(v)) for v in change['values'])} {unit}"
        elif change.get("start") is not None:
            varied = f"{_quantity(quantity)} from {number(own(change['start']))} to {number(own(change['end']))} {unit}"
        else:
            varied = f"{_quantity(quantity)} at round values from {number(now / 5)} to {number(2 * now)} {unit}, a fifth to twice what it is, as the software sets"
    yield Said(("sweep", "varied"), "Sweep", varied, True)
    if change.get("load") is None:
        return None
    unit = system["N"][1]
    stated = in_file_units(at, change["load"], change.get("load_unit"), "N")
    words = f"{number(stated * (factor or 1))} {unit}" + (f", which is {number(stated)} {unit} times the factor of safety {number(factor)}" if factor else "")
    yield Said(("sweep", "load"), "Sweep", f"picks at {words}", True)
    return words


def _quantity(quantity: str) -> str:
    return QUANTITIES[quantity][3]


def changed_repair(repair: dict[str, Any], steps: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """The description a plan's changes leave, the sweep's pick among them, as its approval sends it to the runs."""
    for step in steps:
        if step.get("tool") in (*planner_kinds.REPAIR_CHANGES, "use_pick"):
            repair = change_repair(repair, RepairChange(**step["change"]))
    return repair


def of(repair: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    """The card of a repair's plan, from the description it starts from and its checked steps."""
    after = changed_repair(repair, steps)
    tools = {str(s.get("tool")) for s in steps} & set(planner_kinds.REPAIR_RUNS)
    tools = tools or ({"hand"} if any(s.get("tool") == "answer" for s in steps) else set())
    try:
        stated, load = repair_from_dict(after)
    except planner_kinds.REFUSALS as exc:  # a repair no run takes: the run stops at its step with the same reason
        return run_card.card_of(None, [], [], f"This repair cannot be run as it is: {exc}")
    now = said_of(stated, load, after, tools)
    if repair_unstated(repair):  # begun by this plan: each value it states is a change, and what it leaves to the repair's own defaults is not
        before = [v for v in now if v.field in DEFAULTS and not _stated(after, DEFAULTS[v.field]) or v.field == ("load",) and load is None]
    else:
        try:
            held = repair if repair.get("units") == after.get("units") else in_units(repair, after["units"])  # a plan that changes the units alone moves no value
            before = said_of(*repair_from_dict(held), held, tools)
        except planner_kinds.REFUSALS:  # the plan mends a repair no run took: its values before are not known in words
            before = None
    return run_card.card_of(before, now, [*_tested_at(after), *_runs(repair, steps, stated, tools)] if tools else [])


def _stated(file: dict[str, Any], at: Path) -> bool:
    held: Any = file
    for key in at:
        held = held.get(key) if isinstance(held, dict) else None
    return held is not None
