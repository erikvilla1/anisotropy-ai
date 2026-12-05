"""The setup check the studio shows before a coupon is solved (ADR-0051): one list of named items, each passed, warned, failed,
missing an input, or still pending, with the form rows it concerns.

Every judgement is the one the tools already make: the form's checks (`intake.check_form`), the coupon's name
(`intake.designation_for`), the spec's rules (`spec.parse_spec`), the mesh (`femodel.build_model`), the engine's criterion
rules (`anisotropy_engine.failure.check_criterion`), the mesh quality measures (`quality.py`), and what is installed (CalculiX,
Tectonic, Gmsh). This module only sorts what they say under the items an engineer reads, and never passes a setup those
tools refuse. A failed or missing item blocks the run; a warning does not.
"""

from __future__ import annotations

import dataclasses
import math
import re
import shutil
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from anisotropy_engine.failure import check_criterion
from anisotropy_engine.library import library_material

from . import paths
from .audit import CRITERION
from .calculix import FITTED_PLIES, ccx_version, elements_within, find_ccx, machine_memory, twin_too_large
from .case_pages import read_case
from .femodel import BoundaryDefinition, FEModel, build_model, laminate_section
from .followed_plate import LEVELS as FOLLOWED_LEVELS, why_not as why_not_followed
from .intake import (FIELDS, FOLLOWED_LABEL, PLIES, STRENGTH_KEYS, FormInput, IntakeError, Values, check_form, designation_for, form_rows_of,
                     HOLE_ELEMENT_RADII, has_hole_mesh, hole_mesh_change, hole_rows, mesh_change, size_named, size_named_down, size_that_fits, spec_from_values, stated_elements, too_many_stated)
from .mesher import MeshError, gmsh_available
from .model import PLAUSIBLE_ISOTROPIC_MODULUS_PA, PLAUSIBLE_MODULUS_PA, is_symmetric_layup
from .quality import QualityField, element_quality, quality_summary, quality_words
from .spec import (BENDING_KINDS, MOST_ELEMENTS, MOST_ELEMENTS_STATED, PLATE_KINDS, TEST_CODES, CouponSpec, SpecError, element_count_text, element_estimate, follows_shape, full_angles, is_isotropic, layup_text,
                   spec_plies)
from .standards.conformance import conformance
from .units import UNIT_LABEL, UNIT_SYSTEMS, deck_units_of, from_si, units_words

STATES = ("pass", "warn", "fail", "missing", "pending")
SEVERITY = {"pass": 0, "warn": 1, "fail": 2, "missing": 2}
SPOOLES_ELEMENTS = 3000  # a structured mesh past this many elements is where SPOOLES has failed (4000 failed, 2975 solved), whatever the plies (2026-12-02); no rule, a warning
TRANSVERSE_SHEAR_RATIO = 4.0  # G13 or G23 outside G12/4 .. 4 G12 is noted; a tape's G13 is about G12 and its G23 about G12/2 to G12 (MIL-HDBK-17-3F)
ITEMS = (  # in the order the studio lists them: id, label, in the words a customer reads (ADR-0091 amendment 2)
    ("identity", "Coupon"),
    ("units", "Units consistent"),
    ("geometry", "Geometry defined"),
    ("standard", "Test standard"),
    ("material", "Material defined"),
    ("laminate", "Laminate assigned"),
    ("constraints", "Constraints defined"),
    ("load", "Load applied"),
    ("mesh", "Mesh quality acceptable"),
    ("criterion", "Failure criterion"),
    ("probes", "Result points"),
    ("solver", "Reference solver ready"),
    ("document", "Report ready to write"),
)
ITEM_OF_KEY = {  # which item a form row belongs to
    **{key: "identity" for key in ("filled_by", "date", "notes", "test", "material_code", "layup_code", "size_from", "team_model", "test_data",
                                   "name_part", "name_instance", "name_material", "name_layup", "name_section")},
    "units": "units",
    **{key: "geometry" for key in ("length", "width", "tab_length", "hole_diameter", "span", "overhang", "load_span", "tab_thickness", "tab_bevel",
                                   "tab_material", "narrow_width", "narrow_length", "radius", "outer_radius")},
    **{key: "standard" for key in ("standard", "specimen", "strain_device", "strain_length")},
    **{key: "mesh" for key in ("hole_circumferential", "hole_radial", "hole_ring", "hole_growth", "element_size", "mesh_nx", "mesh_partitions", "mesh_seeds")},
    **{key: "laminate" for key in ("symmetric", "ply_thickness", "material_kind", "thickness", *(f"ply_{i}" for i in range(1, PLIES + 1)))},
    **{key: "material" for key in ("library", "own_name", "own_E1", "own_E2", "own_G12", "own_nu12", "own_F1t", "own_F1c", "own_F2t", "own_F2c",
                                   "own_F6", "own_source", "G13", "G23", "own_E", "own_nu")},
    **{key: "criterion" for key in ("criteria", "f12_star")},
    **{key: "load" for key in ("control", "value")},
    **{key: "constraints" for key in ("grips", "region")},
}
ITEM_OF_LABEL = {f.label_in(units): ITEM_OF_KEY[key] for units in UNIT_SYSTEMS for key, f in FIELDS.items()}  # a row's label in any stated system
ITEM_OF_LABEL.update({"Supports": "constraints", "Loads": "load", "Regions": "geometry"})  # a plate's lists, not rows of the form (ADR-0054)
ITEM_OF_LABEL["Own material strengths"] = "material"  # the five strengths, refused together
ITEM_OF_LABEL[FOLLOWED_LABEL] = "solver"  # the Analysis step's switch, no row of the form (ADR-0142)
GROUP_ROWS = {"Own material strengths": tuple(FIELDS[key].label for key in STRENGTH_KEYS)}  # a group's refusal marks each of its rows
# where the results are read, in words (intake.probes_data names the points)
PROBE_WORDS = {"centre": "the coupon centre", "near_grip": "near a grip", "extensometer_bottom": "the ends of the strain measurement",
               "extensometer_top": "the ends of the strain measurement", "quarter": "a quarter of the span", "centre_top": "above the hole",
               "hole_top": "above the hole", "hole_side": "beside the hole", "gauge": "the gauge section", "far": "away from the hole"}


@dataclass(frozen=True)
class CheckItem:
    id: str
    label: str
    state: str
    message: str
    rows: tuple[str, ...] = ()  # the form rows concerned, by label
    requirements: tuple[dict, ...] = ()  # the Test standard item: each requirement of the standard, judged (standards.conformance, ADR-0072)


@dataclass(frozen=True)
class Checklist:
    items: tuple[CheckItem, ...]
    designation: str | None
    coupon_exists: bool
    attempts: int
    state: str  # "ready" when nothing failed or is missing, else "blocked"
    problems: tuple[str, ...]  # every refusal, as the tools word it
    built: tuple = ()  # the rows the tension screen left to us, each with its value and reason (ADR-0090); () for every other input

    def as_dict(self) -> dict[str, Any]:
        return {"items": [{**asdict(item), "rows": list(item.rows), "requirements": list(item.requirements)} for item in self.items],
                "designation": self.designation, "coupon_exists": self.coupon_exists,
                "attempts": self.attempts, "state": self.state, "problems": list(self.problems),
                "built": [b.as_dict() for b in self.built]}


DOF_WORDS = {1: "x", 2: "y", 3: "z", 4: "the tilt about x", 5: "the tilt about y", 6: "the rotation about z"}


def rigid_modes_left(model: FEModel) -> tuple[str, str]:
    """The rigid-body motions a plate's supports leave free, in words: in its plane (translate along x or y, turn about z) and out of it
    (move along z, tilt about x or y). A motion is held when the rigid modes restricted to the constrained dofs have full rank."""
    import numpy as np

    mesh = model.mesh
    sets = model.node_sets
    held: dict[int, set[int]] = {}
    for b in model.boundaries:
        indices = sets[b.target] if b.target in sets else np.array([int(b.target.rsplit(".", 1)[-1]) - 1])
        for dof in range(b.dof_first, b.dof_last + 1):
            held.setdefault(dof, set()).update(int(i) for i in indices)
    xy = mesh.xy
    rows_in = [[1.0, 0.0, -xy[i, 1]] for i in held.get(1, ())] + [[0.0, 1.0, xy[i, 0]] for i in held.get(2, ())]  # x, y, turn about z (u = -y, v = x)
    rows_out = ([[1.0, xy[i, 1], -xy[i, 0]] for i in held.get(3, ())] + [[0.0, 1.0, 0.0] for _ in held.get(4, ())]  # z, tilt about x (w = y), tilt about y (w = -x)
                + [[0.0, 0.0, 1.0] for _ in held.get(5, ())])

    def free(rows: list, names: tuple[str, ...]) -> str:
        if not rows:
            return ", ".join(names)
        matrix = np.array(rows)
        rank = int(np.linalg.matrix_rank(matrix, tol=1e-9 * max(1.0, float(np.abs(matrix).max()))))
        if rank == 3:
            return ""
        unheld = [name for k, name in enumerate(names) if not np.any(np.abs(matrix[:, k]) > 0)]
        return ", ".join(unheld) if unheld else f"move in {3 - rank} rigid way{'s' if 3 - rank > 1 else ''}"

    return free(rows_in, ("translate along x", "translate along y", "turn about z")), free(rows_out, ("move along z", "tilt about x", "tilt about y"))


def find_tectonic() -> str | None:
    """Tectonic on PATH, or where its Windows installer puts it (as docs/manual/build.py looks for it)."""
    found = shutil.which("tectonic")
    fallback = Path.home() / "AppData/Local/Programs/tectonic/tectonic.exe"
    return found or (str(fallback) if fallback.exists() else None)


def split_problems(message: str) -> list[tuple[str, str]]:
    """A refusal's message, '<file>: <row>: <problem>; <row>: <problem>', as (row label, problem) pairs; a problem naming no row is
    paired with ''. A '; ' inside parentheses belongs to its problem: "A, B: required (with A, B and C together; D only for ...)" is one."""
    body = message.split(": ", 1)[1] if ": " in message and not message.startswith(tuple(ITEM_OF_LABEL)) else message
    pairs = []
    for problem in _outside_parentheses(body):
        label = row_label_of(problem)
        if not label and ": " not in problem and pairs:  # the rest of the previous row's problem: "Test: required; one of a, b"
            pairs[-1] = (pairs[-1][0], pairs[-1][1] + "; " + problem)
            continue
        pairs.append((label, problem))
    return pairs


def _outside_parentheses(text: str) -> list[str]:
    """`text` split at each '; ' that no parenthesis encloses."""
    parts, depth, start = [], 0, 0
    for i, char in enumerate(text):
        depth += (char == "(") - (char == ")")
        if depth <= 0 and text.startswith("; ", i):
            parts.append(text[start:i])
            start = i + 2
    return [*parts, text[start:]]


def row_label_of(problem: str) -> str:
    """The form row a problem names first; '' when it names none (see `row_labels_of`)."""
    labels = row_labels_of(problem)
    return labels[0] if labels else ""


LIST_SEPARATOR = re.compile(r", | and | or ")


def _label_at(problem: str, at: int) -> tuple[str, int]:
    """The row named at `at` and where its name ends: the longest label written there, else a label written without its unit
    ("Element size" for Element size (mm)); a name must end the text or be followed by ':', ' ' or ','. ('', at) when none is."""
    def ends(end: int) -> bool:
        return end == len(problem) or problem[end] in ":, "
    written = max((label for label in ITEM_OF_LABEL if problem.startswith(label, at) and ends(at + len(label))), key=len, default="")
    if written:
        return written, at + len(written)
    for label in ITEM_OF_LABEL:
        stem = label.split(" (", 1)[0]
        if stem != label and problem.startswith(stem, at) and ends(at + len(stem)):
            return label, at + len(stem)
    return "", at


def row_labels_of(problem: str) -> list[str]:
    """Every form row a problem is about: the rows its opening names, one after another, joined by ', ', ' and ' or ' or ' ("Narrow width
    (mm), Fillet radius (mm): required", "Strain measurement and Strain measurement length (mm): give both", "Element size and Your Abaqus
    mesh: ..."); failing that, a group of rows' common head ("Your Abaqus mesh: give all three rows"). Rows named only in the explanation
    that follows are not the problem's. Empty when it names none."""
    labels: list[str] = []
    at = 0
    while True:
        label, end = _label_at(problem, at)
        if not label:
            break
        if label not in labels:
            labels.append(label)
        separator = LIST_SEPARATOR.match(problem, end)
        if separator is None:
            break
        at = separator.end()
    if labels or ": " not in problem:
        return labels
    head = problem.split(": ", 1)[0]
    group = next((label for label in ITEM_OF_LABEL if label.startswith(head + ":")), "")
    return [group] if group else []


def coupon_attempts(root: Path, designation: str | None) -> tuple[bool, int]:
    """Whether the coupon already has its specs under root, and how many rows its case page's attempt log holds."""
    if designation is None or not (root / designation / paths.OURS / f"{designation}.toml").is_file():
        return False, 0
    try:
        return True, read_case(root / designation).attempts
    except Exception:  # a page that does not read: the coupon exists; the run tool names the page's problem
        return True, 0


class _Notes:
    """The items' states, messages and rows as the checks fill them in."""

    def __init__(self) -> None:
        self.state = {item_id: "pending" for item_id, _ in ITEMS}
        self.messages: dict[str, list[str]] = {item_id: [] for item_id, _ in ITEMS}
        self.rows: dict[str, list[str]] = {item_id: [] for item_id, _ in ITEMS}
        self.requirements: dict[str, tuple[dict, ...]] = {}

    def note(self, item_id: str, state: str, message: str, rows: tuple[str, ...] = ()) -> None:
        if self.state[item_id] == "pending" or SEVERITY[state] > SEVERITY[self.state[item_id]]:
            self.state[item_id] = state
        if message:
            self.messages[item_id].append(message)
        for label in rows:
            if label and label not in self.rows[item_id]:
                self.rows[item_id].append(label)

    def refused(self, message: str, fallback: str = "identity", rows: tuple[str, ...] = ()) -> None:
        for label, problem in split_problems(message):
            item_id = ITEM_OF_LABEL.get(label, fallback)
            self.note(item_id, "missing" if ": required" in problem else "fail", problem,
                      (label, *GROUP_ROWS.get(label, ()), *row_labels_of(problem), *rows))

    def items(self) -> tuple[CheckItem, ...]:
        labels = dict(ITEMS)
        return tuple(CheckItem(item_id, labels[item_id], self.state[item_id], "; ".join(self.messages[item_id]), tuple(self.rows[item_id]),
                               self.requirements.get(item_id, ())) for item_id, _ in ITEMS)


def listed(words: list[str]) -> str:
    """Words as a sentence lists them: "a", "a and b", "a, b and c"."""
    if len(words) < 2:
        return "".join(words)
    return ", ".join(words[:-1]) + " and " + words[-1]


def material_words(spec, material) -> str:
    """The material as the engineer named it: the library's name for it, or their own material's name."""
    if spec.material.library is not None:
        return library_material(spec.material.library, spec.material.dataset).name
    return material.name


def material_source(spec) -> str:
    """Where the material's numbers come from, in the engineer's words: the library record's citation, or the source they gave."""
    if spec.material.library is not None:
        return library_material(spec.material.library, spec.material.dataset).citation
    return f"your own constants, from {spec.material.source}" if spec.material.source else "constants given in the setup"


def too_many_elements(spec, units: str, limit: int = MOST_ELEMENTS) -> str | None:
    """Why the spec's mesh is not built, when it would have more elements than our kernel takes in one model (ADR-0086 amendment 1): the
    count, the limit, and an element size that fits, in the coupon's units. None when it fits. Judged from the counts, before meshing:
    a mesh of a million elements took 12 GB on 2026-11-25 before it was stopped."""
    estimate = element_estimate(spec)
    if estimate <= limit:
        return None
    g = spec.geometry
    fits = from_si(math.sqrt(g.length * g.width / limit), "length", units)  # square elements over the whole coupon, at the limit
    return past_the_solver(estimate, size_named(fits), units, limit)


def past_the_solver(estimate: int | None, size: float, units: str, limit: int, change: str | None = None) -> str:
    """The words for a mesh of `estimate` elements that our kernel does not build, with an element size that fits, or with `change`
    where the element size is not what to change (a plate with a hole whose nodes around the hole or rings pass the limit)."""
    change = f"use an element size of {size:g} {UNIT_LABEL[units]['length']} or more" if change is None else change
    return f"the mesh would have {element_count_text(estimate)} elements; our solver takes at most {limit:,} in one model: {change}"


def note_twin_memory(notes: _Notes, spec: CouponSpec, elements: int, units: str, size_row: str) -> None:
    """The second solver's memory, said before the run (ADR-0064 amendment 5): where its estimate is past what its machine leaves it
    beside our engine (`calculix.twin_too_large`), the run gives our engine's result without that check, and the element size that keeps
    it is named. A warning, never a refusal: the result stands without the check."""
    plies = len(full_angles(spec))
    over = twin_too_large(elements, plies)
    if over is None:
        return
    need, room = over
    if math.isinf(need):
        notes.note("solver", "warn", f"the second solver's memory has not been measured on more than {FITTED_PLIES} plies, so the run will give "
                   "our engine's result without that check")
        return
    length, width = (from_si(v, "length", units) for v in (spec.geometry.length, spec.geometry.width))
    size = math.sqrt(length * width / max(elements_within(machine_memory(), plies), 1))  # square elements over the plan: a hole's rings make it "about"
    notes.note("solver", "warn", f"the second solver's check needs about {need:.1f} GB of memory on this mesh ({elements:,} elements, "
               f"{plies} plies), more than the {room:.1f} GB its machine has left for it, so the run will give our engine's result without "
               f"that check; an element size of about {size_named(size):g} {UNIT_LABEL[units]['length']} or more keeps it", (size_row,))


def setup_checklist(form: FormInput, root: Path | str | None = None, *, ccx: Callable[[], Path | None] = find_ccx,
                    tectonic: Callable[[], str | None] = find_tectonic, gmsh: Callable[[], str | None] = gmsh_available,
                    element_limit: int | None = MOST_ELEMENTS) -> tuple[Checklist, FEModel | None, QualityField | None]:
    """Every item judged as far as the inputs allow. Returns the checklist, and the model and its mesh quality when the inputs build one.
    A mesh past `element_limit` elements is not built (ADR-0086 amendment 1); None, for the file written for Abaqus or Ansys, builds
    any that a setup may state (`MOST_ELEMENTS_STATED`, amendment 2)."""
    checklist, model, quality, _ = _judged(form, root, ccx, tectonic, gmsh, element_limit, cut_mesh=True)
    return checklist, model, quality


def shape_checklist(form: FormInput, root: Path | str | None = None, *, ccx: Callable[[], Path | None] = find_ccx,
                    tectonic: Callable[[], str | None] = find_tectonic) -> tuple[Checklist, CouponSpec | None]:
    """The setup check as far as a model's shape goes (ADR-0146), and the spec the shape is drawn from when the rows give one. The rows,
    the names, the spec's own rules (the most elements a setup may state among them), the material and the plies are judged as
    `setup_checklist` judges them, by the same lines. No model is built, so every item the check words from the built model stays
    pending, ten of them: identity, units, geometry, material, laminate, constraints, load, mesh, criterion and probes. Of what can
    stop the other files, a shape is not stopped by what only the built model can fail: the supports and grips on the mesh's nodes, a
    criterion the material cannot report, and a mesh that cannot be cut."""
    checklist, _, _, spec = _judged(form, root, ccx, tectonic, gmsh_available, None, cut_mesh=False)
    return checklist, spec


def _judged(form: FormInput, root: Path | str | None, ccx: Callable[[], Path | None], tectonic: Callable[[], str | None],
            gmsh: Callable[[], str | None], element_limit: int | None, *, cut_mesh: bool,
            ) -> tuple[Checklist, FEModel | None, QualityField | None, CouponSpec | None]:
    """The checklist, the model and its mesh quality when one is built, and the spec when the rows, the material and the plies stand.
    With `cut_mesh` off the model is not built: the section is, as the model would build it."""
    root = Path(root) if root is not None else paths.LOCAL
    notes = _Notes()
    problems: list[str] = []
    units = form.units  # the stated system: every row the checklist names carries its unit in it (ADR-0061)
    row = lambda key: FIELDS[key].label_in(units)  # noqa: E731
    values: Values | None = None
    named = None
    spec = None
    model: FEModel | None = None
    quality: QualityField | None = None
    described: CouponSpec | None = None  # the spec, once its material and its plies stand
    try:
        values = check_form(form)
    except IntakeError as exc:
        problems.append(str(exc))
        notes.refused(str(exc))
    if values is not None:
        try:
            named = designation_for(values, root)
        except IntakeError as exc:
            problems.append(str(exc))
            notes.refused(str(exc), rows=("Material code", "Layup code"))
    # The element count the rows state, by arithmetic. Past the most a setup holds, no spec is made of them: its rows alone would take
    # the solver's memory, whatever was asked for, a file for another program and a shape included (ADR-0086 amendment 2).
    count = stated_elements(values) if named is not None else 0
    past = count is None or count > MOST_ELEMENTS_STATED
    if named is not None and not past:
        try:
            spec = spec_from_values(values, named, form.path.name)
        except IntakeError as exc:
            problems.append(str(exc))
            concerned = tuple(form_rows_of(str(exc), units))
            item_id = ITEM_OF_LABEL.get(concerned[0], "geometry") if concerned else "geometry"
            notes.note(item_id, "fail", str(exc).split(": the spec refuses the inputs: ", 1)[-1], concerned)
    plies = None
    too_many = too_many_elements(spec, units, element_limit) if spec is not None and element_limit is not None else None
    mesh_rows = (row("element_size"),)
    holed = values is not None and has_hole_mesh(values)  # the nodes around a hole and its rings count too: the words name the cause
    if holed and element_limit is not None and (past or too_many is not None):
        change, rows_named = hole_mesh_change(values, element_limit)
        too_many = past_the_solver(count, 0.0, units, element_limit, change)
        mesh_rows = tuple(row(key) for key in rows_named)
    elif past and element_limit is not None:  # a run: the solver's own limit is the one that concerns it, in the words it always had
        too_many = past_the_solver(count, size_that_fits(values.length, values.width, element_limit), units, element_limit)
    elif past:
        too_many = too_many_stated(values, count)
        mesh_rows = tuple(row(key) for key in mesh_change(values, MOST_ELEMENTS_STATED)[1])
    if too_many is not None:  # refused before meshing: the mesh alone would take the solver's memory
        problems.append(too_many)
        notes.note("mesh", "fail", too_many, mesh_rows)
    elif spec is not None:
        try:
            if cut_mesh:
                model = build_model(spec)
            else:
                laminate_section(spec)  # the material and the section as the model builds them, with no mesh (ADR-0146)
            plies = spec_plies(spec)  # the engine's plies: it refuses a lamina whose compliance is not positive
            described = spec
        except (SpecError, MeshError) as exc:
            problems.append(str(exc))
            notes.note("mesh", "fail", str(exc), (row("element_size"),))
        except ValueError as exc:
            model = None
            reason = str(exc).split("Value error, ", 1)[-1].split(" [type=", 1)[0]
            problems.append(reason)
            iso = values is not None and values.isotropic is not None
            notes.note("material", "fail", f"these constants are not physically valid: {reason}",
                       (row("own_E"), row("own_nu")) if iso else (row("own_E1"), row("own_E2"), row("own_G12"), row("own_nu12")))
    if spec is not None:  # the test standard: judged on the spec, whatever the mesh says; a deviation warns and never blocks (ADR-0072)
        judged = conformance(spec)
        if judged is None:
            notes.note("standard", "pass", "no standard picked: the size comes from " + (spec.coupon.size_from if spec.coupon else "the spec"))
        else:
            notes.note("standard", "warn" if judged.deviations else "pass", judged.words(), tuple(row(key) for key in judged.deviation_rows()))
            notes.requirements["standard"] = tuple(j.as_dict() for j in judged.judged)
    designation = named.name if named is not None else None
    exists, attempts = coupon_attempts(root, designation)

    if model is not None:
        assert spec.units == units, "the spec is written in the units the form states"
        lab = UNIT_LABEL[units]
        g, material, mesh, loading = spec.geometry, model.material, model.mesh, spec.loading  # loading is None for a plate (ADR-0054)
        length = lambda v: from_si(v, "length", units)  # noqa: E731
        notes.note("identity", "pass", f"{material_words(spec, material)}, {TEST_CODES[spec.kind][1]}")  # the customer's words, no record (ADR-0091)
        # units: every row is in the stated system; a modulus outside the engine's plausible range after conversion means the wrong unit
        isotropic = is_isotropic(spec)  # one material with no plies (ADR-0075): E is its only modulus on the form
        moduli = ((("E", material.E1),) if isotropic else
                  (("E1", material.E1), ("E2", material.E2), ("G12", material.G12), ("G13", material.G13), ("G23", material.G23)))
        low, high = PLAUSIBLE_ISOTROPIC_MODULUS_PA if isotropic else PLAUSIBLE_MODULUS_PA  # a plastic may be as soft as 1 MPa (D883)
        suspicious = [name for name, value in moduli if not low <= value <= high]
        deck_units = deck_units_of(units)
        if suspicious:
            shown = ", ".join(f"{name} = {from_si(dict(moduli)[name], 'stress', units):g} {lab['stress']}" for name in suspicious)
            notes.note("units", "warn", f"{shown}: outside the plausible range for a modulus in {lab['stress']} ({lab['modulus']} typed as {lab['stress']}, "
                       "or the reverse?)", tuple(row(f"own_{name}") if name in ("E", "E1", "E2", "G12") else row(name) for name in suspicious))
        else:
            notes.note("units", "pass", f"every value in {units_words(units)}; results come back in the same units"
                       + (f"; the solver input is written in {units_words(deck_units)}" if deck_units != units else ""))
        # transverse shear: our membrane never uses G13 and G23, CalculiX's brick does, so a value far from G12 parts the two solvers
        low, high = material.G12 / TRANSVERSE_SHEAR_RATIO, material.G12 * TRANSVERSE_SHEAR_RATIO
        odd = [] if isotropic else [name for name, value in (("G13", material.G13), ("G23", material.G23)) if not low <= value <= high]
        if odd:
            shown = ", ".join(f"{name} = {from_si(dict(moduli)[name], 'stress', units):g} {lab['stress']}" for name in odd)
            notes.note("material", "warn", f"{shown} against G12 = {from_si(material.G12, 'stress', units):g} {lab['stress']}: far from G12, so the "
                       "reference solver check may differ more than usual", tuple(row(name) for name in odd))
        # geometry
        size = f"{length(g.length):g} by {length(g.width):g} {lab['length']}"
        if g.tab_length:
            size += f", {length(g.tab_length):g} {lab['length']} tabs with a node row on each tab line"
        if g.hole_diameter:
            size += f", central hole of {length(g.hole_diameter):g} {lab['length']}"
        if g.dogbone is not None:
            d = g.dogbone
            size += (f", a dog-bone {length(d.narrow_width):g} {lab['length']} wide over its {length(d.narrow_length):g} {lab['length']} narrow section "
                     f"with a {length(d.radius):g} {lab['length']} fillet" + (f" and a {length(d.outer_radius):g} {lab['length']} outer radius"
                                                                            if d.outer_radius is not None else "")
                     + ", the mesh rows squeezed to its outline")
        if spec.kind in BENDING_KINDS:
            size += (f", {length(g.span):g} {lab['length']} span with {length(g.overhang):g} {lab['length']} overhangs"
                     + (f", {length(g.load_span):g} {lab['length']} loading span" if g.load_span else "") + ", a node row on each support and nose line")
        notes.note("geometry", "pass", size)
        # material
        has_strengths = material.strengths is not None
        if not odd:
            notes.note("material", "pass", f"{material_words(spec, material)}: {material_source(spec)}; "
                       + (f"isotropic, E = {from_si(material.E1, 'stress', units):g} {lab['stress']} and nu = {material.nu12:g}; its yield and failure "
                          "are not modelled yet" if isotropic else
                          "strengths given" if has_strengths else "no strengths, so no failure criterion can be reported"))
        # laminate
        angles = full_angles(spec)
        thickness = length(sum(p.thickness_m for p in plies))
        symmetric = is_symmetric_layup(plies)
        coupling = "symmetric, so stretching and bending do not couple" if symmetric else "not symmetric, so stretching and bending couple"
        if model.plate:
            kernel_words = coupling + ("" if model.bending else "; nothing acts out of the plane")
        elif model.bending:
            kernel_words = "a shell model carries the bending" + ("" if symmetric else "; the layup is not symmetric, so stretching and bending couple")
        else:
            kernel_words = coupling
        if isotropic:
            notes.note("laminate", "pass", f"no plies: one isotropic material, {thickness:g} {lab['length']} thick, in a homogeneous shell section; "
                       "the membrane model applies")
        else:
            each = [length(p.thickness_m) for p in plies]
            differ = "" if len(set(each)) == 1 else f" ({'/'.join(f'{t:g}' for t in each)} {lab['length']}, bottom first)"  # ADR-0046 amendment 10
            notes.note("laminate", "pass", f"{len(angles)} plies {layup_text(spec)}, {thickness:g} {lab['length']} thick{differ}; {kernel_words}")
        sets = model.node_sets
        held = [b for b in model.boundaries if b.value == 0.0]
        if model.plate:
            # constraints: the supports must leave no rigid-body motion, judged by the rank of the rigid modes on the held dofs (ADR-0054)
            in_plane, out_of_plane = rigid_modes_left(model)
            clash = support_clash(model)
            if clash is not None:  # two supports that give one direction of the same nodes two values: no model can hold both
                first, second, dof, shared = clash
                amount = lambda v: (f"{from_si(v, 'length', units):g} {lab['length']}" if dof <= 3 else f"{v:g} rad")  # noqa: E731
                notes.note("constraints", "fail", f"{first.target} and {second.target} share {shared} node{'s' if shared != 1 else ''} and give {DOF_WORDS[dof]} two values "
                           f"there, {amount(first.value)} and {amount(second.value)}; free {DOF_WORDS[dof]} on one of them", ("Supports",))
            elif in_plane:
                notes.note("constraints", "fail", f"the supports leave the plate free to {in_plane} in its plane; hold x and y at points that are "
                           "not all on one line through the same point", ("Supports",))
            elif model.bending and out_of_plane:
                notes.note("constraints", "fail", f"the supports leave the plate free to {out_of_plane} out of its plane; hold z at three points that are "
                           "not on one line, or a line and a tilt", ("Supports",))
            else:
                words = []
                for s in spec.supports:
                    count = sets[s.region].size if s.region in sets else 0
                    value_words = (f" at {from_si(s.value, 'length', units):g} {lab['length']}" if s.value and max(s.dofs) <= 3
                                   else f" at {s.value:g} rad" if s.value else "")
                    words.append(f"{s.region} ({count} nodes) holds " + ", ".join(DOF_WORDS[d] for d in s.dofs) + value_words)
                notes.note("constraints", "pass", "; ".join(words) + "; no rigid-body motion is left")
            loads = []
            for ld in spec.loads:
                if ld.pressure is not None:
                    loads.append(f"a pressure of {from_si(ld.pressure, 'stress', units):g} {lab['stress']} on {ld.region}"
                                 + (" at its middle, falling as a double half-sine to nothing on its sides" if ld.distribution == "sine" else "")
                                 + (" against the normal (pushing toward -z)" if ld.pressure > 0 else " along the normal (pushing toward +z)"))
                else:
                    loads.append(f"{from_si(ld.total, 'force', units):g} {lab['force']} along {DOF_WORDS[ld.dof]} spread over {ld.region}")
            moved = [f"{s.region} moved {from_si(s.value, 'length', units):g} {lab['length']} along {DOF_WORDS[s.dofs[0]]}" for s in spec.supports
                     if s.value and s.dofs[0] <= 3]
            notes.note("load", "pass", "; ".join(loads + moved))
        elif model.bending:
            # constraints: w held along both support lines, the in-plane motion pinned at the centre node of each
            supports = [sets.get(name) for name in ("Support-Left", "Support-Right")]
            if any(s is None or s.size == 0 for s in supports):
                notes.note("constraints", "fail", "a support line holds no node; the support lines must fall on node rows", (row("span"), row("overhang")))
            elif not ({"Pin-Left", "Pin-Right"} <= set(sets)):
                notes.note("constraints", "fail", "the in-plane pins are missing; the coupon could slide as a rigid body", (row("span"),))
            else:
                notes.note("constraints", "pass", f"both support lines held along z ({supports[0].size} and {supports[1].size} nodes); the centre node of each "
                           "pins the in-plane motion without restraining the coupon's stretch or contraction; no rigid-body motion is left")
            noses = ", ".join(model.nose_sets)
            nose = f"the loading nose{'s' if len(model.nose_sets) > 1 else ''} ({noses})"
            if loading.control == "displacement":
                amount = from_si(loading.value, "length", units)
                notes.note("load", "pass", f"{nose} moved {abs(amount):g} {lab['length']} {'down onto' if amount < 0 else 'up from'} the coupon along z; "
                           "the supports carry the reaction")
            else:  # a force on the nose line(s), spread evenly across the width (ADR-0089 amendment 10)
                amount = from_si(loading.value, "force", units)
                notes.note("load", "pass", f"{nose} pushed {'down onto' if amount < 0 else 'up from'} the coupon by {abs(amount):g} {lab['force']} in all, "
                           "spread evenly across the width; the supports carry the reaction")
        else:
            # constraints: both grips present, the held one removing every in-plane rigid-body motion
            bottom, top = sets.get("Grip-Bottom"), sets.get("Grip-Top")
            if bottom is None or top is None or bottom.size == 0 or top.size == 0:
                notes.note("constraints", "fail", "a grip set is empty: no node lies within the tab length of an end", (row("tab_length"), "Grip region"))
            elif not any(b.dof_first <= 1 and b.dof_last >= 2 for b in held):
                notes.note("constraints", "fail", "no grip holds both in-plane directions; the coupon could move as a rigid body", ("Grip kind",))
            else:
                how = ("through a reference point at each end" if len(model.couplings) == 2 else
                       "the bottom node by node, the top through a reference point that carries the force" if model.couplings else "node by node")
                notes.note("constraints", "pass", f"bottom grip held in every direction ({bottom.size} nodes), top grip held across the width "
                           f"({top.size} nodes), {how}; no rigid-body motion is left")
            # load
            amount = from_si(loading.value, "length" if loading.control == "displacement" else "force", units)
            unit = lab["length" if loading.control == "displacement" else "force"]
            notes.note("load", "pass", f"{loading.control} of {abs(amount):g} {unit} on the top grip along the coupon, {'a push' if amount < 0 else 'a pull'}")
        # mesh
        quality = element_quality(mesh.xy, mesh.corners)
        summary = quality_summary(quality)
        counts = f"{mesh.element_count} elements, {mesh.node_count} nodes ({mesh.mesher} mesh, order {mesh.order})"
        notes.note("mesh", "pass" if summary["acceptable"] else "warn", f"{counts}; {quality_words(summary)}"
                   + ("" if summary["acceptable"] else "; a mesh past a threshold still solves, but read the results near those elements with care"))
        if spec.mesh.mesher == "structured" and mesh.element_count > SPOOLES_ELEMENTS:
            # SPOOLES, the image's only direct solver, stopped on one structured mesh of 4000 elements (55,733 equations) and ordered 2975 of the same
            # coupon. CalculiX solves a composite shell as one brick through all its plies, so the equations, and the stop, do not change with the
            # plies: that mesh stopped alike with 2, 6 and 16, and 2975 elements of 16 plies solved (2026-12-02). The D3039 check's coupon at 4000
            # elements solved, so the stop follows the mesh: where it has failed, not a rule (ADR-0030 amendments 5 and 9)
            notes.note("mesh", "warn", f"the mesh has {mesh.element_count} elements; the reference solver's equation solver (SPOOLES) has stopped on a "
                       f"structured mesh of 4000 and run at 2975, whatever the plies, so this run may stop while verifying; if it does, "
                       "a coarser mesh solves", (row("element_size"), row("mesh_nx")))
        if not follows_shape(spec):  # a followed plate's answer is CalculiX's own: its own limits judge it (ADR-0142)
            note_twin_memory(notes, spec, mesh.element_count, units, row("element_size"))
        if spec.mesh.mesher == "gmsh":
            version = gmsh()
            hole = spec.mesh.hole  # as the model is built (ADR-0030 amendments 8 and 10): the rows a plate does not show
            notes.note("mesh", "pass" if version else "fail", f"Gmsh {version} meshes the hole, {hole.circumferential} nodes around it and "
                       f"{hole.radial_layers} element rings" if version else
                       "Gmsh is not installed: the open-hole mesh cannot be made (from fea/: uv sync --extra mesh)", (row("hole_diameter"),))
            # where the mesh cannot resolve the peak beside the hole, the setup says so (ADR-0030 amendment 10): rows kept fewer than called
            # for within the element limit, or elements large against the hole
            element, diameter = from_si(spec.mesh.element_size, "length", units), from_si(spec.geometry.hole_diameter, "length", units)
            called = hole_rows(hole.model_dump(), element, units, diameter)
            largest = HOLE_ELEMENT_RADII * diameter / 2
            why = ([f"{called['circumferential']} nodes around the hole and {called['radial_layers']} rings resolve it at this element size, and "
                    "they would pass the element limit, so fewer are used"]
                   if (called["circumferential"], called["radial_layers"]) != (hole.circumferential, hole.radial_layers) else [])
            if element > largest * (1 + 1e-9):
                why.append(f"the elements are large against the hole: an element size of {size_named_down(largest):g} {lab['length']} or less "
                           "resolves it")
            if version and why:
                notes.note("mesh", "warn", "the peak stress beside the hole reads low on this mesh: " + "; ".join(why),
                           (row("element_size"), row("hole_diameter")))
        # criterion
        criteria = list(spec.output.fpf_criteria)
        if not criteria:
            notes.note("criterion", "warn", ("no failure criterion: an isotropic material's yield and failure are not modelled yet, so the run reports "
                                             "stiffness, stress and strain only" if isotropic else
                                             "no failure criterion: first-ply failure will not be reported"
                                             + ("" if has_strengths else " (the material has no strengths: it needs F1t, F1c, F2t, F2c and F6, along and "
                                                "across the fibres in tension and compression, and in shear)")), ("Failure criterion",))
        else:
            bad = []
            for criterion in criteria:
                try:
                    check_criterion(plies, criterion, material.f12_star)
                except ValueError as exc:
                    bad.append(f"{CRITERION.get(criterion, criterion)}: {exc}")
            if bad:
                notes.note("criterion", "fail", "; ".join(bad), ("Failure criterion", "Tsai-Wu interaction f12*"))
            else:
                notes.note("criterion", "pass", "first-ply failure by " + listed([CRITERION.get(c, c) for c in criteria])
                           + (f", with f12* = {material.f12_star:g}" if "tsai_wu" in criteria else ""))
        # probes
        places = [PROBE_WORDS.get(name, name.replace("_", " ")) for name in (*model.probe_nodes, *model.probe_elements)]
        notes.note("probes", "pass", "results are read at " + listed(list(dict.fromkeys(places))))
    # what is installed
    found = ccx()
    version = ccx_version(found) if found is not None else None
    if version:
        notes.note("solver", "pass", f"version {version}")  # the program and its path stay out of the page (ADR-0091)
        if spec is not None and follows_shape(spec):  # the Analysis step's switch (ADR-0142): what the solver that follows the shape takes
            # the limits are our solver's: a file for another program (no element limit) is written for any mesh and laminate
            refused = why_not_followed(spec) if element_limit is not None else None
            if refused is not None:
                problems.append(f"{FOLLOWED_LABEL}: {refused}")
                # the message opens with the switch's label, as a row's problem does, so the page puts it under the switch
                notes.note("solver", "fail", f"{FOLLOWED_LABEL}: {refused}", (FOLLOWED_LABEL, row("element_size")))
            else:
                notes.note("solver", "pass", f"nonlinear geometry: the plate's shape is followed as the load rises, in {len(FOLLOWED_LEVELS)} levels")
    else:
        notes.note("solver", "fail", "CalculiX not found: set ANISOTROPY_CCX or put ccx on PATH (docs/installation-fea-tools.md); the run tool refuses "
                   "to start without it")
    tectonic_path = tectonic()
    if spec is not None and follows_shape(spec):  # no report is written of a run with nonlinear geometry (ADR-0142): said, and no warning
        notes.note("document", "pass", "no report is written of a run with nonlinear geometry; its results are on the page")
    elif tectonic_path:
        notes.note("document", "pass", "the report is written as a PDF")
    else:
        notes.note("document", "warn", "the report PDF cannot be written here; the results are still kept")

    items = notes.items()
    blocked = any(item.state in ("fail", "missing") for item in items)
    return Checklist(items, designation, exists, attempts, "blocked" if blocked else "ready", tuple(problems), form.built), model, quality, described


def support_clash(model: FEModel) -> tuple[BoundaryDefinition, BoundaryDefinition, int, int] | None:
    """The first two of a plate's supports that prescribe one direction of shared nodes differently (an edge held where its tab is moved),
    with the direction and how many nodes they share; None when no two do. Regions overlap by design, an edge lies in its tab and in the
    face, so two supports may name the same nodes: only two values for one direction cannot both stand."""
    entries = [(b, dof) for b in model.boundaries for dof in range(b.dof_first, b.dof_last + 1) if b.target in model.node_sets]
    for i, (first, dof) in enumerate(entries):
        for second, other in entries[i + 1:]:
            if other == dof and first.value != second.value:
                shared = np.intersect1d(model.node_sets[first.target], model.node_sets[second.target]).size
                if shared:
                    return first, second, dof, int(shared)
    return None


# --------------------------------------------------------------------------------------------- a plate's shape before it is held or loaded

# What stands in for a list a plate does not state yet, only so that its mesh can be built and shown (ADR-0101 amendment 1). The mesh
# follows the plate's size, hole, tabs, drawn regions and element size, and no support or load (`tests/test_plate_shape.py` pins it).
# Neither entry is drawn, kept, solved or written to a deck: the setup stays blocked on the list that is missing.
SHAPE_SUPPORT = {"region": "Edge-Bottom", "dofs": [1, 2, 3]}
SHAPE_LOAD = {"region": "Face", "pressure": 1.0}
SHAPE_LISTS = {"supports": SHAPE_SUPPORT, "loads": SHAPE_LOAD}


def plate_shape(form: FormInput, root: Path | str | None = None) -> tuple[FEModel, tuple[str, ...]] | None:
    """The model of a plate whose supports or loads are not stated yet, built to show its shape, with the names of the lists that were
    stood in. None for any other form, for a plate that states both, and when anything else about the plate is refused: then the
    checklist's own reasons stand alone, as before."""
    missing = tuple(name for name in SHAPE_LISTS if not form.lists.get(name))
    if not missing:
        return None
    stood = dataclasses.replace(form, lists={**form.lists, **{name: [dict(SHAPE_LISTS[name])] for name in missing}})
    try:
        values = check_form(stood)
        if values.kind not in PLATE_KINDS:
            return None
        count = stated_elements(values)
        if count is None or count > MOST_ELEMENTS:  # judged from the rows, before a spec is made of them (ADR-0086 amendment 2)
            return None
        spec = spec_from_values(values, designation_for(values, Path(root) if root is not None else paths.LOCAL), form.path.name)
        if element_estimate(spec) > MOST_ELEMENTS:  # the checklist says why; the shape is not drawn (ADR-0086 amendment 1)
            return None
        return build_model(spec), missing
    except (IntakeError, SpecError, MeshError, ValueError):
        return None
