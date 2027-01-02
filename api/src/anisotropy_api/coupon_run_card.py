"""What a coupon's or a plate's plan card says of its run (`run_card`, ADR-0251).

A run is sent the rows `planner.run_values` gives and no other, and the software completes them (`coupon_chosen`). So the card is read from those
rows, before and after the plan's changes. A row the setup holds and the run does not take (`run_rows.not_used`) stands in a row that says so."""

from __future__ import annotations

import re
from typing import Any, Iterator

from anisotropy_engine.library import find_dataset

from . import coupon_chosen, planner, run_card, run_rows, setup_tools
from .run_card import Said, number

RUNS = {"check", "run", "qa"}
_TEST, _LOAD, _HOLDS, _LOADS, _JUDGED, _PLY, _SIZE, _LAMINATE, _BOXES, _SET = (
    "Test", "Load", "Supports", "Loads", "Strength check", "Ply material", "Size", "Laminate", "Regions drawn", "Chosen by the software")
ORDER = (_TEST, _LOAD, _HOLDS, _LOADS, _JUDGED, _PLY, _SIZE, _LAMINATE, _BOXES)
STRENGTHS = ("F1t", "F1c", "F2t", "F2c", "F6")
# the rows that say a size, in the words a row of the card gives them
SIZES = {"length": "length", "width": "width", "tab_length": "tab length", "narrow_width": "narrow width", "narrow_length": "narrow length", "radius": "fillet radius",
         "outer_radius": "outer radius", "tab_thickness": "tab thickness", "hole_diameter": "hole diameter", "span": "support span", "overhang": "overhang past each support",
         "load_span": "loading span", "thickness": "thickness"}
# the rows the software sets where the setup leaves them blank, and what it then calls them
CHOSEN = {"standard": "sized by", "element_size": "element size", "G13": "G13", "G23": "G23", "strain_length": "strain measured over", **SIZES}
_LABEL_UNIT = re.compile(r"\s*\(([^()]*)\)\s*$")
_ONLY_SAYS = run_rows.SAYS_ONLY | {"form_version", "input", "units", "symmetric", "control"}


def _form(content: dict[str, Any]) -> dict[str, str]:
    return {key: str(value).strip() for key, value in setup_tools.form_of(content).items() if str(value or "").strip()}


def _unit(key: str, form: dict[str, str]) -> str:
    """The unit of a row in the setup's own units, as its label has it."""
    f = setup_tools._field(key) or {}
    found = _LABEL_UNIT.search((f.get("labels") or {}).get(setup_tools.units_of(form), f.get("label", "")))
    return f" {found.group(1)}" if found and f.get("kind") in ("number", "whole") else ""


def _amount(key: str, value: Any, form: dict[str, str]) -> str:
    return f"{number(value)}{_unit(key, form)}"


def _word(key: str) -> str:
    f = setup_tools._field(key) or {}
    label = _LABEL_UNIT.sub("", f.get("label", key)).removeprefix("Own material: ")
    return SIZES.get(key) or (label if key.startswith("own_") or key in ("G13", "G23", "f12_star") else label[:1].lower() + label[1:])


def _stroke(value: Any, control: str, form: dict[str, str]) -> str:
    labels = setup_tools.unit_labels(form)
    return f"a movement of {number(value)} {labels['length']}" if control == "displacement" else f"a force of {number(value)} {labels['force']} in total"


def _stack(values: dict[str, Any]) -> Iterator[Said]:
    angles = [values[key] for key in setup_tools._ply_keys() if key in values]
    if not angles:
        yield Said(("plies",), _LAMINATE, "no plies set yet", True)
        return
    mirrored = str(values.get("symmetric", "")).lower() in ("yes", "true")
    n = len(angles) * (2 if mirrored else 1)
    yield Said(("plies",), _LAMINATE, f"[{'/'.join(number(a) for a in angles)}]{'s' if mirrored else ''}, {n} {'ply' if n == 1 else 'plies'}, from the bottom up")


def _material(values: dict[str, Any], form: dict[str, str]) -> Iterator[Said]:
    """The ply with its strengths and the state it was tested in; a library ply's numbers are the library's, which the run takes."""
    if "library" in values:
        held = setup_tools.form_definition()["library_values"].get(values["library"], {}).get(setup_tools.units_of(form))
        yield Said(("library",), _PLY, setup_tools.library().get(str(values["library"]), str(values["library"])), True)
        if held is None:  # a name the check refuses
            return
        yield Said(("library", "conditions"), _PLY, f"test condition: {find_dataset(str(values['library']), None)['conditions'].split('. ')[0].rstrip('.')}", True)
        modulus, stress = setup_tools.unit_labels(form)["modulus"], setup_tools.unit_labels(form)["stress"]
        yield from (Said(("library", key), _PLY, f"{key} {number(held[key])} {modulus}") for key in ("E1", "E2", "G12"))
        yield Said(("library", "nu12"), _PLY, f"nu12 {number(held['nu12'])}")
        strengths = held.get("strengths") or {}
        yield from (Said(("library", key), _PLY, f"{key} {number(strengths[key])} {stress}", True) for key in STRENGTHS if strengths.get(key) is not None)
        if not strengths:
            yield Said(("library", "strengths"), _PLY, "no strengths in the library", True)
        if "ply_thickness" not in values and held.get("ply_thickness") is not None:
            yield Said(("ply_thickness",), _PLY, f"ply thickness {_amount('ply_thickness', held['ply_thickness'], form)}")
        return
    if "own_name" in values or "own_E1" in values:
        yield Said(("library",), _PLY, str(values.get("own_name", "your own ply")), True)
        if not all(f"own_{key}" in values for key in STRENGTHS):
            yield Said(("library", "strengths"), _PLY, "no whole set of strengths set", True)
        return
    yield Said(("library",), _PLY, "none set yet", True)


def _plate(content: dict[str, Any], values: dict[str, Any], form: dict[str, str]) -> Iterator[Said]:
    """Each support, load and box of a plate as its run is sent it, every one of them, old and new: a load left on from before is the unsafe case."""
    labels, seen = setup_tools.unit_labels(form), dict[tuple[str, ...], int]()
    for name, what, line in (("supports", _HOLDS, setup_tools.support_line), ("loads", _LOADS, setup_tools.load_line)):
        entries = setup_tools.lists_of(content)[name]
        for entry in entries:
            region = str(entry.get("region"))
            key = (name, region, str(entry.get("kind", "")), str(entry.get("dofs") or entry.get("dof")))
            seen[key] = seen.get(key, 0) + 1
            yield Said((*key, str(seen[key])), what, line(entry, labels) + setup_tools.on_whole(region, form), True)
        if not entries:
            yield Said((name,), what, "none", True)
    for box in values.get("regions") or []:
        sides = (f"{axis} from {number(box.get(f'{axis}0'))} to {number(box.get(f'{axis}1'))} {labels['length']}" for axis in ("x", "y"))
        yield Said(("regions", str(box.get("name"))), _BOXES, f"{box.get('name')}: {' and '.join(sides)}")


def said_of(content: dict[str, Any], every: bool) -> list[Said]:
    """Every row a run of this setup is sent, in words, with the rows it holds that the run does not take."""
    form, values = _form(content), planner.run_values(content, every)
    plate = planner.is_plate(content)
    test = str(values.get("test") or run_rows.UNSAID["test"])
    out = [Said(("test",), _TEST, test, True)]
    out += _plate(content, values, form) if plate else []
    for key, value in values.items():
        if key in _ONLY_SAYS or key in ("test", "library", "supports", "loads", "regions") or key.startswith(("ply_", "own_name", "name_")) and key != "ply_thickness":
            continue
        if key == "value":
            out.append(Said((key,), _LOAD, _stroke(value, str(values.get("control", "displacement")), form), True))
        elif key in SIZES:
            out.append(Said((key,), _SIZE, f"{SIZES[key]} {_amount(key, value, form)}"))
        elif key == "criteria":
            continue  # said whole below, with the criteria the run judges by
        elif key.startswith("own_") or key in ("ply_thickness", "G13", "G23"):
            out.append(Said((key,), _PLY, f"{_word(key)} {_amount(key, value, form)}", key.removeprefix("own_") in STRENGTHS))
        else:
            out.append(Said((key,), _TEST, f"{_word(key)}: {_amount(key, value, form)}"))
    out += _stack(values)
    out += _material(values, form)
    sent = {key: str(value) for key, value in values.items() if key not in ("supports", "loads", "regions")}
    judged = coupon_chosen.criteria_of(sent, plate or every)
    ply = any(key in values for key in ("library", "own_name", "own_E1"))
    asked = str(values.get("criteria", "all"))
    short = f", though {asked} is asked for: the ply has no whole set of strengths" if asked not in ("all", "none") else ""
    out.append(Said(("criteria",), _JUDGED, f"judged by {' and '.join(judged)}" if judged else f"not judged against any strength{short}" if ply else "no ply to judge yet", True))
    for row in run_rows.not_used(form, values):
        if run_rows.same(row.held, _default(row.key, form)):  # the blank form's own value, which nobody set
            continue
        out.append(Said(("held", row.key), f"{_row_of(row.key)}, not used by this run", f"{_word(row.key)} {_amount(row.key, row.held, form)}", row.key in ("test", "criteria", "value", "control")))
    return sorted(out, key=lambda said: next((i for i, what in enumerate(ORDER) if said.what.startswith(what)), len(ORDER)))


def _default(key: str, form: dict[str, str]) -> Any:
    f = setup_tools._field(key) or {}
    return (f.get("defaults") or {}).get(setup_tools.units_of(form), f.get("default"))


def _row_of(key: str) -> str:
    return _SIZE if key in SIZES else _LOAD if key in ("value", "control") else _JUDGED if key in ("criteria", "f12_star") else _PLY if key.startswith("own_") or key in (
        "ply_thickness", "G13", "G23", "library", "material_kind") else _LAMINATE if key.startswith("ply_") or key == "symmetric" else _TEST


def _software(content: dict[str, Any], every: bool) -> Iterator[Said]:
    """What the software sets where the setup leaves it blank, each with the number the run will take."""
    form, values = _form(content), planner.run_values(content, every)
    if not every:
        for key, value in coupon_chosen.chosen(form).items():
            if key == "value":
                yield Said(("software", key), _LOAD, f"{_stroke(value, 'displacement', form)}, chosen by the software", True)
            else:
                yield Said(("software", key), _SET, f"{CHOSEN[key]} {_amount(key, value, form)}{', worked out from the ply' if key in ('G13', 'G23') else ''}")
        if "hole_diameter" in values and "hole_circumferential" not in values:
            yield Said(("software", "hole"), _SET, f"{coupon_chosen.ROUND_THE_HOLE} nodes around the hole and {coupon_chosen.RINGS} rings of elements")
    yield Said(("software", "left_out"), "Left out", "temperature, moisture, repeated loading and buckling")
    yield Said(("software", "method"), "Method", "its own numerical settings are fixed and not listed here")


def of(content: dict[str, Any], steps: list[dict[str, Any]], every: bool) -> dict[str, Any]:
    """The card of a coupon's or a plate's plan, from the setup it starts from and its checked steps. `every`: whether every test is offered to
    this request, which decides the rows its run is sent."""
    changes = planner.changes_of(steps)
    changed = setup_tools.change_setup(content, changes) if changes else setup_tools.Changed(content=content)
    if changed.refused:  # a checked plan's changes are all taken: one that is not is never shown as a plan that changes nothing
        return run_card.card_of(None, [], [], f"The setup does not take this plan's changes: {'; '.join(str(r['reason']) for r in changed.refused)}")
    after = changed.content
    runs = {str(s.get("tool")) for s in steps} & RUNS
    stops = planner.not_run_here(after) if runs and not every and not planner.is_plate(after) else None
    return run_card.card_of(said_of(content, every), said_of(after, every), list(_software(after, every)) if runs and stops is None else [], stops)
