"""One document per coupon: what was solved, the physics our engine uses, how the part is built in our engine and in
Abaqus/CAE, our results, and how they compare with other solvers (ADR-0041).

From the repository root:

    uv run --project fea python docs/models/coupon.py <coupon>             # one coupon
    uv run --project fea python docs/models/coupon.py --all                 # every coupon model under .local/fea/
    uv run --project fea python docs/models/coupon.py --all --check         # before merging an engine change (ADR-0043)
    options: --root <folder> (the folder holding one folder per coupon; default .local/fea), --no-pdf, --no-theory

The LaTeX is written to <root>/<coupon>/ours/latex/: <coupon>.tex beside the figures/ it uses. What goes to the team is the
package, one folder per delivery, <root>/<coupon>/documents/<today>_<coupon>/ (ADR-0043): the PDF, compiled straight into it,
the audit form, the Abaqus deck to import, the script that builds it in Abaqus/CAE, the CalculiX deck and the material record. No line
of our code and no file of ours (spec, record, conventions) goes to the reader, in the PDF, its LaTeX or the package (ADR-0112). When
<root>/<coupon>/ours/verification/team-comparison.toml exists, the team's Abaqus model is compared item by item and side by
side (docs/models/team.py): those sections join the document, their files join the package, and the comparison's figures
are written to ours/verification/<coupon>-team-summary.toml for the case page. Chapters:

    1 The problem              the coupon card, the material from our library with its pages, supports and loading
    2 The physics              the hand calculation: laminate theory and the failure criteria worked step by step with the
                               coupon's own numbers (anisotropy_fea.hand_calculation), beside the finite element model, whose
                               physics follows in equations
    3 Building it, our engine  the model's inputs as a table, where the CalculiX twin differs, the generated model
    4 Building it, Abaqus/CAE  what the team built (when they did) and the step-by-step guide (docs/models/rebuild.py)
    5 Results, our engine      the solution, the reaction, strains and ply stresses, first-ply failure
    6 Verification             CalculiX against our engine, and the team's Abaqus side by side
    7 What this shows          the readings, and what is not shown yet
    8 The audit                the rubric's rows, scored where our tools judge (docs/models/audit.py)
    Appendices                 the comparison rule, what the record holds, the files in the package

Every number is computed while the document is built, from the coupon's spec, decks and record (local, ADR-0042); nothing is typed in.
A run whose second solver did not finish builds it without a record (`sources(..., not_run=why)`): Chapter 6 then says the CalculiX
check is open and why, keeps the mesh study and the CalculiX deck to run, and the appendices of the record are left out (ADR-0064
amendment 4).
"""

from __future__ import annotations

import argparse
import dataclasses
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


documents = load_module("anisotropy_models_build", HERE / "build.py")
team = load_module("anisotropy_models_team", HERE / "team.py")
audit = load_module("anisotropy_models_audit", HERE / "audit.py")
manual, rebuild = documents.manual, documents.rebuild
escape, code, inline, number, heading = documents.escape, documents.code, documents.inline, documents.number, documents.heading

from anisotropy_engine.library import library_material  # noqa: E402
from anisotropy_fea import __version__ as fea_version  # noqa: E402
from anisotropy_fea import paths  # noqa: E402
from anisotropy_fea.abaqus_reader import parse_deck, read_deck  # noqa: E402
from anisotropy_fea.audit import CRITERION, form_tables, gauge_text, load_rubric, our_results, read_form, regressions, score, write_form  # noqa: E402
from anisotropy_fea.case_pages import calculix_record, reaction_row, read_case  # noqa: E402
from anisotropy_fea.convergence import convergence_study  # noqa: E402
from anisotropy_fea.every_output import write_ours as write_every_output  # noqa: E402
from anisotropy_fea.compare import load_record, sha256_of  # noqa: E402
from anisotropy_fea.explain import held_sentence  # noqa: E402
from anisotropy_fea.femodel import build_model  # noqa: E402
from anisotropy_fea.fields import answer_edges, elements_at_held_corners, elements_touching_held, field_data, gauge_failures, gauge_reading  # noqa: E402
from anisotropy_fea.hand_calculation import hand_calculation  # noqa: E402
from anisotropy_fea.results import ShellSolution  # noqa: E402
from anisotropy_fea.kernel import solve_deck  # noqa: E402
from anisotropy_fea.mesh import KernelError  # noqa: E402
from anisotropy_fea.model import to_si  # noqa: E402
from anisotropy_fea.recovery import at_edges, deck_f12_star, strength_ratios  # noqa: E402
from anisotropy_fea.report import (comparison_rows, element_centroids, fpf_place, laminate_check,  # noqa: E402
                                   model_facts, plate_without_grips, solve_record, summarize)
from anisotropy_fea.spec import (BENDING_KINDS, PLATE_KINDS, TEST_CODES, coupon_card, full_angles, load_spec, spec_material,  # noqa: E402
                                 spec_ply_thicknesses, uniform_ply_thickness)
from anisotropy_fea.units import deck_units_of, from_si, units_words  # noqa: E402
from anisotropy_fea.calculix_summary import calculix_test_method, extensometer_of  # noqa: E402
from anisotropy_fea.standards.conformance import LEVEL_WORDS, conformance  # noqa: E402
from anisotropy_fea.test_quantities import method_inputs  # noqa: E402
from anisotropy_fea.write_abaqus import write_abaqus  # noqa: E402
from anisotropy_fea.write_cae_script import CaeScriptError, write_cae_script  # noqa: E402
from anisotropy_fea.working import GIVEN_DIGITS, given, tex as hand_tex  # noqa: E402
from anisotropy_fea.intake import FIELDS  # noqa: E402
from anisotropy_fea.tension_input import INPUT as TENSION_INPUT, complete_tension  # noqa: E402
from anisotropy_fea.write_calculix import STIFF_NORMAL_MARK  # noqa: E402

CHAPTER_STYLE = "\n".join([
    r"\titleformat{\chapter}[display]{\sffamily\huge\bfseries\color{ink}}{\color{accent}\large\MakeUppercase{\chaptertitlename}\ \thechapter}{0.6ex}{}",
    r"\titlespacing*{\chapter}{0pt}{0pt}{2.5ex}",
])


@dataclass(frozen=True)
class Sources:
    """The files one coupon document is built from."""

    coupon: str
    spec: Path  # the team's build, <coupon>.toml
    twin: Path  # the CalculiX twin, the spec the record names
    record: Path | None  # the CalculiX record of the twin; None when CalculiX did not finish on this attempt (`not_run` says why)
    manifest: Path | None  # the team comparison's manifest, when the team built the coupon
    documents: Path  # where the package folders go, one per delivery
    team_files: Path  # what the team sent: decks, reports, returned audit forms, decks rebuilt from our guide
    latex: Path  # where the LaTeX and its figures go
    not_run: str | None = None  # why the second solver's check was not run on this attempt, in the customer's words (ADR-0064 amendment 4)


def sources(coupon: str, root: Path, not_run: str | None = None) -> Sources:
    """The files of one coupon's document. With `not_run`, why CalculiX did not finish on the attempt the package delivers: the document
    is built without a record, from the twin `tools/run_coupon.py` names (<coupon>-nodal.toml), with that check open (ADR-0064 amendment 4)."""
    folder = paths.MODELS / coupon / paths.OURS
    spec, record = folder / f"{coupon}.toml", paths.records_dir(folder) / f"{coupon}-calculix.toml"
    twin = folder / f"{coupon}-nodal.toml"
    for path in (spec, twin if not_run is not None else record):
        if not path.is_file():
            raise SystemExit(f"{coupon}: no {path.relative_to(ROOT).as_posix()}")
    if not_run is None:
        twin = (record.parent / load_record(record)["spec"]).resolve()
    manifest = root / coupon / paths.OURS / paths.VERIFICATION / paths.MANIFEST
    return Sources(coupon, spec, twin.resolve(), None if not_run is not None else record, manifest if manifest.is_file() else None,
                   root / coupon / paths.DOCUMENTS, root / coupon / paths.TEAM_FILES, root / coupon / paths.OURS / paths.LATEX, not_run)


# --------------------------------------------------------------------------------------------- chapter 1, the problem

def tension_choices(team_files: Path) -> tuple:
    """The rows the workspace's tension screen left to the software (ADR-0090), with their values and reasons, read again from the latest values
    file filed under team/<date>/: the same function on the same rows, on the day the folder names. () when the latest delivery came another
    way (the full panels, an Excel form) or there is none."""
    import json

    for path in sorted(team_files.glob("*/*.json"), key=lambda p: (p.parent.name, p.name), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or "form_version" not in data:
            continue
        if data.get("input") != TENSION_INPUT:
            return ()
        rows = {key: value for key, value in data.items() if key not in ("input", "form_version")}
        try:
            day = date.fromisoformat(path.parent.name)
        except ValueError:
            day = None
        return complete_tension(rows, day)[1]
    return ()


def built_section(built: tuple, units: str) -> str:
    """How we built it: each row the software chose, its value and why (ADR-0090)."""
    if not built:
        return ""
    lines = [(escape(FIELDS[b.row].label_in(units) if b.row in FIELDS else b.row), escape(f"{b.value}: {b.reason}")) for b in built]
    return "\n\n".join([r"\section{How we built it}\label{sec:built}",
                          escape("The coupon was set up on the workspace's tension screen from its material and its layup. Every other row was "
                                 "chosen by the software, as follows; a row the engineer gave is not listed."),
                          documents.kv_table(lines)])


def statement(spec, card: dict[str, str]) -> str:
    units = spec.units
    labels = documents.UNIT_LABEL[units]
    unit = labels["length"]
    g, loading = spec.geometry, spec.loading
    tab = f"{from_si(g.tab_length, 'length', units):g} {unit}" if g.tab_length else None
    held = f"each end's {tab} tab" if tab and spec.grips and spec.grips.region == "tabs" else "each end's row of nodes"
    team_model = ("as the team's Abaqus model does" if card.get("Team's model", "not built yet") != "not built yet"
                  else "as the team does in its Abaqus model of the tension coupon")
    grips = ((f"{held} is tied to a reference point by a kinematic coupling, {team_model}" if spec.grips.kind == "coupling"
              else f"{held} is held directly") if spec.grips else "it rests on its supports")
    if loading is None:  # a plate: its supports and loads are lists over named regions (ADR-0054)
        dof_words = {1: "x", 2: "y", 3: "z", 4: "the tilt about x", 5: "the tilt about y", 6: "the rotation about z"}
        held_words = "; ".join(f"{s.region} holds " + ", ".join(dof_words[d] for d in s.dofs)
                               + (f" at {from_si(s.value, 'length', units):g} {unit}" if s.value and max(s.dofs) <= 3 else f" at {s.value:g} rad" if s.value else "")
                               for s in spec.supports)
        load_words = "; ".join((f"a pressure of {from_si(ld.pressure, 'stress', units):g} {labels['stress']} on {ld.region}" if ld.pressure is not None
                                else f"{from_si(ld.total, 'force', units):g} {labels['force']} along {dof_words[ld.dof]} over {ld.region}") for ld in spec.loads)
        return escape(f"The plate {card['Coupon']}: {card['Size']}; layup {card['Layup']}; material {card['Material'].split(' (')[0]}. "
                      f"In the model, {held_words}" + (f", and it carries {load_words}" if load_words else "") + ". The questions our engine answers: what the "
                      "supports carry, the strain and the stress in every ply, and at what share of the loading the first ply fails.")
    if loading.control == "displacement":
        value = from_si(abs(loading.value), "length", units)
        load = f"the top end is {'pulled' if loading.value > 0 else 'pushed'} {value:g} {unit} along the coupon while the bottom end is held"
    else:
        load = f"a force of {from_si(abs(loading.value), 'force', units):g} {labels['force']} is applied along the coupon at the top end while the bottom end is held"
    return escape(f"The {card['Test']} coupon {card['Coupon']}: {card['Size']}; layup {card['Layup']}; material {card['Material'].split(' (')[0]}. "
                  f"In the model, {grips}, and {load}. The questions our engine answers: what force the coupon carries, the strain and the stress in "
                  f"every ply, and at what share of the loading the first ply fails.")


CONVENTIONS = ("Conventions used throughout: x runs across the width and y along the coupon, which is the load axis; plies are listed from "
               "the bottom face up; a ply's angle is counted from the coupon's length axis y, positive counterclockwise, to its material axis 1 "
               "(the fibres of a tape; for a woven fabric, the yarn direction its material record calls 1), so a 0-degree ply has its fibres along "
               "the load and a 90-degree ply across the width (ADR-0065); the deck carries this as a layup orientation whose local direction 1 "
               "is global y, and our engine, which counts from x, sees each ply at its stated angle plus 90 degrees; shear strain is the "
               "engineering shear strain; lengths are in {length}, stresses in {stress}, forces in {force}.")


DECK_UNITS_NOTE = ("The coupon is stated in {stated}, and this document reads it so: the problem, the results and the cover. An Abaqus or CalculiX "
                   "deck carries no units, and every deck we write, solve and compare is in {deck}, so the decks, the deck chapters (3, 4 and 6), "
                   "the audit and the files of the package are in {deck}.")


OWN_CONSTANTS = ("Rights class {rights}: these values are the team's. They are used in this package only and never enter our material "
                 "library, which holds published records only.")


def material_heading(spec) -> str:
    """The material section's heading: where the constants come from."""
    if spec.material.library is not None:
        return "The material, from our library"
    return "The material, as given by the team" if spec.material.source is not None else "The material"


def material_file(spec) -> tuple[str, str] | None:
    """The package's material file and what it holds: the library record, the team's own constants, or none (explicit constants of a check)."""
    if spec.material.library is not None:
        return f"3-material/{spec.material.library}.csv", "the material from our library: every value, its unit, basis and source page, and the source"
    if spec.material.source is not None:
        return (f"3-material/{spec_material(spec).name}.csv", "the team's own constants as given on the coupon input form: every value with its unit, "
                "and the source as the team states it")
    return None


def own_material_rows(material, units: str) -> list[tuple[str, float, str]]:
    """The team's own constants, in the stated units, as (property, value, unit) rows: E1, E2, G12, nu12, the strengths when given, G13, G23;
    for an isotropic material (ADR-0075), E and nu, the two it is stated by."""
    stress_unit = documents.UNIT_LABEL[units]["stress"]
    stress = lambda v: from_si(v, "stress", units)  # noqa: E731
    if material.isotropic:
        return [("E", stress(material.E1), stress_unit), ("nu", material.nu12, "")]
    rows = [("E1", stress(material.E1), stress_unit), ("E2", stress(material.E2), stress_unit), ("G12", stress(material.G12), stress_unit),
            ("nu12", material.nu12, "")]
    if material.strengths is not None:
        rows += [(role, stress(getattr(material.strengths, role)), stress_unit) for role in ("F1t", "F1c", "F2t", "F2c", "F6")]
    return rows + [("G13", stress(material.G13), stress_unit), ("G23", stress(material.G23), stress_unit)]


ISOTROPIC_SYMBOLS = ("The material is isotropic, alike in every direction, with no plies (ADR-0075): E is its Young's modulus, nu its Poisson's ratio "
                     "and G its shear modulus. Our decks write it as Abaqus's isotropic *Elastic and a homogeneous shell section.")


def material_section(spec, units: str, spec_path: Path) -> str:
    """The material from our library with the page of every value, or the team's own constants with their source; the team
    comparison's version adds the team's column."""
    mat = spec.material
    if mat.library is None and mat.source is None:
        return "The material is given by explicit constants among the model's inputs (Section~\\ref{sec:model}); it is not a library record."
    if mat.library is None:
        material = spec_material(spec)
        rows = [[escape(name), f"{number(value, 6)} {escape(unit)}", "as given by the team"] for name, value, unit in own_material_rows(material, units)]
        if material.isotropic:  # one isotropic material: its shear modulus follows from E and nu
            stress_unit = documents.UNIT_LABEL[units]["stress"]
            rows.append(["G", f"{number(from_si(material.G12, 'stress', units), 6)} {escape(stress_unit)}", "derived: E / (2 (1 + nu))"])
        return "\n\n".join([
            rf"The team gave this material's constants on the coupon input form, under the name {code(material.name)}; it is not a record of "
            r"our material library. The source, as the team states it:",
            rf"\begin{{quote}}{escape(mat.source)}.\end{{quote}}",
            escape(OWN_CONSTANTS.format(rights=material.rights)),
            team.table(["Property", "Value", "Origin"], rows, r">{\raggedright\arraybackslash}p{2.4cm}>{\raggedright\arraybackslash}p{3.6cm}Y"),
            escape(ISOTROPIC_SYMBOLS if material.isotropic else team.SYMBOLS),
            "The material is isotropic: its yield and failure are not modelled yet, so the engine predicts no failure." if material.isotropic else
            "No strengths were given, so the engine predicts no first-ply failure." if material.strengths is None else
            "With the strengths given, the engine predicts first-ply failure (Chapter~\\ref{ch:results}).",
        ])
    lib = library_material(mat.library, mat.dataset)
    stress_unit = documents.UNIT_LABEL[units]["stress"]
    rows = []
    for v in lib.values:
        if v.role == "tply":
            continue
        shown = from_si(v.value, "stress", units) if v.unit == "Pa" else v.value
        page = f"{v.page}" + (f" (printed {v.printed_page})" if v.printed_page else "")
        rows.append([escape(v.role), f"{number(shown, 6)} {stress_unit if v.unit == 'Pa' else ''}", escape(page)])
    material = spec_material(spec)
    for name, value in (("G13", material.G13), ("G23", material.G23)):
        rows.append([name, f"{number(from_si(value, 'stress', units), 6)} {stress_unit}", escape(team.stated_in_spec(spec_path, name))])
    return "\n\n".join([
        rf"Our model does not type its material in. Its inputs (Section~\ref{{sec:model}}) name a "
        rf"record of our material library, {code(lib.material_id)} "
        rf"(dataset {code(lib.dataset_id)}), and the generator writes its values, with their source and page, into the deck header. The source:",
        rf"\begin{{quote}}{escape(team.source_text(lib))}.\end{{quote}}",
        rf"Rights class {code(lib.rights)}: the values are cited by page and the source itself is not reproduced.",
        team.table(["Property", "Value", "Source page"], rows, r">{\raggedright\arraybackslash}p{2.4cm}>{\raggedright\arraybackslash}p{3.6cm}Y"),
        escape("G13 and G23 are not in the library record: the model's inputs state them, with the note the table quotes (where the value "
               "was given or how it was chosen), and the source gives no page for them."),
        escape(team.SYMBOLS),
        rf"What the record does not give: {escape('; '.join(lib.not_provided) or 'nothing listed')}. "
        + escape(f"{ply_thickness_words(spec, units)}, {'is' if uniform_ply_thickness(spec) is not None else 'are'} "
                 + ("the library record's." if spec.layup.ply_thickness == "library" else team.stated_in_spec(spec_path, "ply_thickness") + ".")),
    ])


def problem_chapter(spec, card: dict[str, str], c, units: str, figures: Path, spec_path: Path, built: tuple = ()) -> str:
    documents.plot_model_module.plot_model(build_model(spec), figures / "model.png", units)
    grips = spec.grips
    labels = documents.UNIT_LABEL[units]
    return "\n\n".join([
        statement(spec, card),
        escape(CONVENTIONS.format(length=labels["length"], stress=labels["stress"], force=labels["force"])
               + (" " + DECK_UNITS_NOTE.format(stated=units_words(units), deck=units_words(deck_units_of(units))) if deck_units_of(units) != units else "")),
        r"\section{The coupon}\label{sec:coupon}",
        documents.kv_table([(escape(label), escape(value)) for label, value in card.items()]),
        built_section(built, units),
        rf"\section{{{material_heading(spec)}}}\label{{sec:material}}",
        team.material_section(c) if c is not None else material_section(spec, units, spec_path),
        r"\section{Supports and loading}",
        (escape(f"Grips: {grips.kind} on the {'whole tab regions' if grips.region == 'tabs' else 'end node rows'}. "
                f"Loading: {spec.loading.control}, {from_si(spec.loading.value, 'length' if spec.loading.control == 'displacement' else 'force', units):g} "
                f"{labels['length' if spec.loading.control == 'displacement' else 'force']} at the top grip"
                + (f" ({'a pull' if spec.loading.value > 0 else 'a shortening'})" if spec.loading.control == "displacement" else "") + ". "
                f"The analysis is linear and static, in the plane of the {'coupon' if spec.layup is None else 'laminate'} (a membrane: no bending, no buckling).")
         + r" Figure~\ref{fig:model} shows the model.") if grips else
        (escape("Supports and loads as the spec lists them over the plate's regions: " + "; ".join(
            f"{s.region} holds dofs {', '.join(str(d) for d in s.dofs)}" + (f" at {s.value:g}" if s.value else "") for s in spec.supports)
            + ("; " + "; ".join((f"{ld.region} under a pressure of {from_si(ld.pressure, 'stress', units):g} {labels['stress']}" if ld.pressure is not None
                                  else f"{ld.region} loaded by {from_si(ld.total, 'force', units):g} {labels['force']} along dof {ld.dof}") for ld in spec.loads)
               if spec.loads else "") + ". The analysis is linear and static.") + r" Figure~\ref{fig:model} shows the model.") if spec.loading is None else "",
        documents.figure("figures/model.png", ("The generated model: its element sets and node sets, named in the legend, and the probes (where "
                                                "values are read; Chapter 6 says which of them the CalculiX record compares). The supports and loads "
                                                "are those listed above." if spec.kind in PLATE_KINDS else
                                                "The generated model: element sets, the gripped node sets (every node of each tab, named in "
                                                "the legend), " + ("the reference points, " if grips is not None and grips.kind == "coupling" else "") + "the probes "
                                                "(where values are read; Chapter 6 says which of them the CalculiX record compares), and the loading at the top grip, "
                                                "with its sign."), "fig:model", r"\linewidth",
                         r"0.75\textheight"),
    ])


# --------------------------------------------------------------------------------------------- chapter 2, the physics

PHYSICS_INTRO = (r"Our engine solves the coupon in two layers. Laminate theory turns each ply's elastic constants and angle into the laminate's "
                 r"stiffness and, once the laminate's strain is known, gives every ply's stress in its own axes. The finite element model solves "
                 r"the coupon as a whole: it divides it into elements, each carrying the laminate's stiffness, holds the grips, applies the "
                 r"loading and finds the strain everywhere. The failure criteria then compare every ply's stress with the material's strengths. "
                 r"This chapter works the coupon by hand first, with laminate theory and this coupon's own numbers, sets the hand result beside "
                 r"the finite element model's, and then states the physics of that model. The equations follow I. M. Daniel and O. Ishai, "
                 r"\emph{Engineering Mechanics of Composite Materials}, 2nd edition (Oxford University Press, 2006), whose equation numbers are "
                 r"cited; the finite element model follows K.-J. Bathe, \emph{Finite Element Procedures}, 2nd edition (2014).")
# the hand calculation's steps that stand where the engine theory's numbered sections stood: a pointer to "engine theory, Section 3" in a
# shared text (docs/models/build.py) becomes a reference to the step labelled sec:engine-3
STEP_LABELS = {"ply_stiffness": "sec:engine-1", "rotation": "sec:engine-2", "laminate": "sec:engine-3", "loading": "sec:engine-4",
               "ply_strain": "sec:hand-ply-strain", "constants": "sec:hand-constants", "first_ply_failure": "sec:hand-fpf"}


def hand_math(equations: list[dict]) -> str:
    """Lines of working as display math, one block per ply group or step: each quantity's formula, the formula with the values in place,
    and the result with its unit, on one line when they fit and one under the other when not. A page may break between two quantities,
    never inside one."""
    rows = []
    for e in equations:
        unit = "" if e["unit"] in ("-", "") else rf"\ {unit_tex(e['unit'])}"
        note = rf"\quad\text{{{escape(e['note'])}}}" if e.get("note") else ""
        parts = [part for part in (e["formula"], e["substituted"]) if part and part != e["shown"]]  # "= 0 = 0" says nothing twice
        result = e["shown"] + unit + note
        if sum(len(part) for part in parts) <= SHORT_WORKING:
            rows.append(rf"{e['lhs']} &= " + " = ".join([*parts, result]))
        else:
            rows.append(rf"{e['lhs']} &= {parts[0]}" + "".join(rf" \\ &= {part}" for part in parts[1:]) + rf" \\ &= {result}")
    return r"\begin{align*}" + "\n" + (r" \displaybreak[1] \\[1.2ex]" + "\n").join(rows) + "\n" + r"\end{align*}"


SHORT_WORKING = 72  # characters of LaTeX: a formula and its values this short share the result's line


def unit_tex(unit: str) -> str:
    """A unit inside math: its text upright, a square as an exponent ("(N/mm)²" is (N/mm)^2, "1/MPa²" is 1/MPa^2)."""
    return rf"\text{{{escape(unit.replace('²', ''))}}}" + ("^2" if unit.endswith("²") else "")


def hand_step(step: dict, label: str | None) -> str:
    """One step of the hand calculation (`anisotropy_fea.hand_calculation`): its heading, its words, what it is given, its working by
    ply angle where it has one, and where its equations come from."""
    out = [rf"\subsection{{{escape(step['title'])}}}" + (rf"\label{{{label}}}" if label else ""), inline(step["text"])]
    if step.get("given"):
        out.append(r"Given: " + ", ".join(rf"${symbol} = {working_tex(value)}$" + ("" if unit in ("-", "") else rf"~{escape(unit)}")
                                          for symbol, value, unit in step["given"]) + ".")
    if step.get("angles"):
        rows = [rf"{escape(', '.join(map(str, a['plies'])))} & {a['stated']:g} & {a['theta']:g} & " + " & ".join(
                    f"${working_tex(a[key])}$" for key in ("m", "n", "m4", "m2n2", "n4", "m3n", "mn3")) + r" \\" for a in step["angles"]]
        out.append(documents.long_table(["Plies", "Stated (deg)", r"$\theta$ (deg)", "$m$", "$n$", "$m^4$", "$m^2n^2$", "$n^4$", "$m^3n$", "$mn^3$"],
                                        rows, r"Yrrrrrrrrr", r"\footnotesize\setlength{\tabcolsep}{3pt}"))
    if step.get("coefficients"):
        out.append(r"The coefficients, from the strengths:")
        out.append(hand_math(step["coefficients"]))
    for g in step.get("groups", []):
        plies = g["plies"]
        out.append(r"\needspace{6\baselineskip}" + rf"\textbf{{Plies {escape(', '.join(map(str, plies)))}}} at {g['stated']:g}°"
                   + (rf" ($\theta = {g['theta']:g}^\circ$)" if "theta" in g else "")
                   + (rf": $R = {working_tex(g['ratio'])}$, {escape(g['mode'])}" if "ratio" in g else "") + ".")
        out.append(hand_math(g["equations"]))
    if step.get("equations"):
        out.append(hand_math(step["equations"]))
    out.append(rf"{{\small\color{{muted}}{escape(step['source'])}.}}")
    return "\n\n".join(out)


def hand_brief(hc: dict, units: str) -> str:
    """The hand calculation's answer first, in a short table: the laminate's moduli, the force at the loading, and the first ply to fail by
    each criterion with the loading then."""
    lab = documents.UNIT_LABEL[units]
    k = hc["constants"]
    rows = [(r"Laminate modulus along the pull, $E_y$", f"{number(k['Ey'], 6)} {escape(lab['stress'])}"),
            (r"Laminate Poisson's ratio, $\nu_{yx}$", number(k["nu_yx"], 6))]
    state = hc.get("state")
    if state:
        rows.append(("Force the coupon carries" if state["control"] == "displacement" else "Force per unit width, $N_y$",
                     f"{number(abs(state['reaction']), 6)} {escape(lab['force'])}" if state["control"] == "displacement"
                     else f"{number(state['Ny'], 6)} {escape(lab['force_per_length'])}"))
    at = hc.get("failure_at")
    for criterion, f in (hc.get("failure") or {}).items():
        load = (f"{number(abs(f['ratio'] * at['reaction']), 4)} {escape(lab['force'])}" if state and state["control"] == "displacement"
                else f"{number(abs(f['ratio'] * at['applied']), 4)} {escape(at['unit'])}")
        rows.append((rf"First ply to fail, {escape(CRITERION.get(criterion, criterion))}",
                     escape(f"plies {', '.join(map(str, f['plies']))} ({', '.join(f'{a:g}°' for a in f['angles'])}), ")
                     + rf"$R = {working_tex(f['ratio'])}$, at " + load))
    return documents.kv_table(rows, r">{\raggedright\arraybackslash}p{5.6cm}Y")


def hand_section(spec, deck, solution, units: str) -> tuple[str, dict | None, set[str]]:
    """The hand calculation of the coupon (ADR-0112): laminate theory step by step with the coupon's numbers, every result the engine's.
    Returns the LaTeX, the calculation (None when there is none) and the labels it set."""
    out = [r"\section{The hand calculation}\label{sec:hand}"]
    sections = solution.mesh.sections
    if len(sections) != 1:
        out.append(escape(f"The model has {len(sections)} sections, so no single laminate describes it; the hand calculation is written for "
                          "a coupon of one laminate."))
        return "\n\n".join(out), None, set()
    try:
        check = laminate_check(deck, solution)
    except KernelError:
        check = None  # not a coupon pulled or pushed in its plane: the stiffness steps alone
    section = sections[0]
    hc = hand_calculation(section.plies, section.angles_deg, units, tuple(spec.output.fpf_criteria), deck_f12_star(deck), check)
    out.append(r"Every step gives its formula, the formula with this coupon's values put in, and the result, so each can be repeated with a "
               r"calculator. Values are written to six significant figures, and a step's results are the next step's values as written, so "
               r"a repeated step meets its result to about the sixth figure. Every result is the value our engine computes, and each formula, "
               r"evaluated again from the values put in, gives it. Units: " + escape(units_words(units)) + ".")
    out.append(hand_brief(hc, units))
    if check is None and plate_without_grips(deck):  # a plate held by its supports, in its plane or not: no closed form (fourth review, S4)
        out.append(r"This plate is held by its supports, not by grips at its ends"
                   + (r", and is not loaded in its plane alone" if isinstance(solution, ShellSolution) else "")
                   + r", so its strain is not the same everywhere and laminate theory alone gives no closed form for it; the hand calculation "
                   r"stops at the laminate's stiffness, and the finite element model of Section~\ref{sec:theory} carries the rest.")
    elif check is None:
        out.append(r"This coupon is not loaded in its plane alone, so the hand calculation stops at the laminate's stiffness; the finite "
                   r"element model of Section~\ref{sec:theory} carries the rest.")
    labelled = set()
    first_failure = True
    for step in hc["steps"]:
        label = STEP_LABELS.get(step["id"])
        if step["id"].startswith("failure_") and first_failure:
            label, first_failure = "sec:engine-5", False
        if label:
            labelled.add(label)
        out.append(hand_step(step, label))
    return "\n\n".join(out), hc, labelled


def hand_against_model(hc: dict | None, summary: dict) -> str:
    """The first ply to fail by hand beside our finite element model's, criterion by criterion."""
    if not hc or not hc.get("failure") or "fpf" not in summary:
        return ""
    model = {c: (f, ply, angle) for c, f, ply, angle in (summary["fpf"], *summary.get("fpf_others", ()))}
    rows = []
    for criterion, f in hc["failure"].items():
        if criterion not in model:
            continue
        factor, ply, angle = model[criterion]
        name = CRITERION.get(criterion, criterion)
        rows.append(rf"{escape(name[:1].upper() + name[1:])} & {number(f['ratio'], 4)} & {escape(', '.join(f'{a:g}' for a in f['angles']))} & "
                    rf"{number(factor, 4)} & {ply} ({angle:g}) & {100 * (factor - f['ratio']) / f['ratio']:+.2f}\% \\")
    if not rows:
        return ""
    return "\n\n".join([
        rf"\textbf{{First-ply failure}}, by hand and by our finite element model over {escape(summary.get('fpf_basis', 'the whole model'))} "
        r"(Chapter~\ref{ch:results}). The factor is the share of the applied loading at which the first ply fails; the difference is the "
        r"model's factor less the hand one, over the hand one:",
        documents.long_table(["Criterion", "By hand", "Angle (deg)", "Model", "Ply (angle)", "Difference"], rows, r"Yrlrlr", r"\footnotesize")])


def physics_chapter(theory: bool, spec, deck, solution, rec_deck, rec_solution, record: dict, rows, units: str, test_code: str,
                    summary: dict) -> tuple[str, set[str]]:
    """Chapter 2: the hand calculation, the hand result beside the model's, and the model's physics. No line of our code: the steps are
    formulas with this coupon's values (ADR-0112). Returns the LaTeX and the section labels set, for the pointers of `for_the_team`."""
    hand, hc, labelled = hand_section(spec, deck, solution, units)
    out = [PHYSICS_INTRO, hand,
           r"\section{The hand calculation beside the finite element model}\label{sec:clt}",
           documents.clt_section(rec_deck, rec_solution, record, rows, units, test_code, r" (Chapter~\ref{ch:audit})"),
           hand_against_model(hc, summary),
           r"\section{How the finite element model solves the whole coupon}\label{sec:theory}",
           finite_element_physics(spec, deck, solution, units) if theory else
           r"The physics of the finite element model is left out of this build; Chapter~\ref{ch:results} gives its results."]
    return "\n\n".join(part for part in out if part), labelled


def grip_words(spec, units: str) -> str:
    """How the model's grips and loading act on its nodes, in words."""
    labels = documents.UNIT_LABEL[units]
    if spec.grips is None:
        return r"the supports and loads of Chapter~\ref{ch:problem} hold and move the nodes they name"
    where = "every node of each gripped tab" if spec.grips.region == "tabs" else "the end row of nodes at each end"
    how = ("follows a reference point by a kinematic coupling, the bottom point held and the top one" if spec.grips.kind == "coupling"
           else "is held directly at the bottom, and at the top")
    loading = spec.loading
    if loading.control == "displacement":
        move = f"moved {from_si(abs(loading.value), 'length', units):g} {labels['length']} along the length"
    else:
        move = f"pulled by a force of {from_si(abs(loading.value), 'force', units):g} {labels['force']} along the length"
    return escape(f"{where} {how} {move}")


def finite_element_physics(spec, deck, solution, units: str) -> str:
    """The physics of our finite element model in equations and words, membrane or shell: what an element is, how its stiffness follows
    from the laminate's, the equilibrium the model solves, how every ply is read from it, and where it differs from the hand calculation.
    Equations only: the method is textbook (Bathe, Chapter 5; Whitney for the plate), and no line of our implementation is printed."""
    mesh = solution.mesh
    shell = isinstance(solution, ShellSolution)
    plate = plate_without_grips(deck)  # held by its supports, with no grips at its ends: a plate whose tabs are gripped keeps a coupon's words (ADR-0108 amendments 5 and 6)
    counts = escape(f"{mesh.element_count} four-node elements and {mesh.node_count} nodes")
    element = "\n\n".join([
        (rf"The hand calculation takes the strain to be the same everywhere. The finite element model does not: it divides the plate into "
         rf"{counts}, and finds the displacement of every node so that every element is in equilibrium with its neighbours, the supports and "
         r"the loads." if plate else
         rf"The hand calculation takes the strain to be the same everywhere between the grips. The finite element model does not: it divides "
         rf"the coupon into {counts}, and finds the displacement of every node so that every element is in equilibrium with its neighbours, "
         r"the grips and the loading."),
        r"\textbf{The element.} Each element maps onto a square of natural coordinates $-1 \le \xi, \eta \le 1$, and its displacement is "
        r"interpolated from its four corner nodes:"
        r"\begin{equation*}\mathbf{u}(\xi,\eta) = \sum_{i=1}^{4} N_i(\xi,\eta)\,\mathbf{u}_i,\qquad N_i = \tfrac14\,(1+\xi_i\xi)(1+\eta_i\eta),\end{equation*}"
        r"with $(\xi_i, \eta_i)$ the corners. The same functions describe the element's shape, so its Jacobian $\mathbf{J}$, the derivatives of "
        r"$(x, y)$ along $(\xi, \eta)$, turns derivatives along $\xi$ and $\eta$ into derivatives along $x$ and $y$.",
    ])
    if not shell:
        body = [
            r"The strain of the mid-plane follows by differentiating the interpolation:"
            r"\begin{equation*}\boldsymbol{\varepsilon} = \begin{bmatrix}\varepsilon_x\\ \varepsilon_y\\ \gamma_{xy}\end{bmatrix} = \sum_{i=1}^{4}"
            r"\begin{bmatrix}\partial N_i/\partial x & 0\\ 0 & \partial N_i/\partial y\\ \partial N_i/\partial y & \partial N_i/\partial x\end{bmatrix}"
            r"\begin{bmatrix}u_i\\ v_i\end{bmatrix} = \mathbf{B}\,\mathbf{u}_e.\end{equation*}",
            r"\textbf{Its stiffness.} The element carries the laminate's membrane stiffness $\mathbf{A}$ of Section~\ref{sec:engine-3}, so the "
            r"work of its internal forces gives its stiffness, integrated with $2\times2$ Gauss points (exact for a rectangle):"
            r"\begin{equation*}\mathbf{k}_e = \int_{-1}^{1}\!\!\int_{-1}^{1} \mathbf{B}^{\mathsf{T}}\mathbf{A}\,\mathbf{B}\,\det\mathbf{J}\;d\xi\,d\eta.\end{equation*}",
        ]
    else:
        body = [
            r"Each node has five degrees of freedom: the displacements $u$, $v$, $w$ and the rotations $\theta_x$, $\theta_y$. The element is a "
            r"flat shell: besides the strain of its mid-plane, $\boldsymbol{\varepsilon}^0 = \mathbf{B}_m\mathbf{u}_e$, it bends, with the "
            r"curvature $\boldsymbol{\kappa} = \mathbf{B}_b\mathbf{u}_e$, and shears through its thickness, $\boldsymbol{\gamma} = \mathbf{B}_s\mathbf{u}_e$. "
            r"Its transverse shear strain is interpolated from the midpoints of its edges (the MITC4 element), so a thin plate does not lock.",
            r"\textbf{Its stiffness.} The laminate law joins stretching, bending and transverse shear:"
            r"\begin{equation*}\begin{bmatrix}\mathbf{N}\\ \mathbf{M}\end{bmatrix} = \begin{bmatrix}\mathbf{A} & \mathbf{B}\\ \mathbf{B} & \mathbf{D}\end{bmatrix}"
            r"\begin{bmatrix}\boldsymbol{\varepsilon}^0\\ \boldsymbol{\kappa}\end{bmatrix},\qquad \mathbf{Q} = \mathbf{H}\,\boldsymbol{\gamma},"
            r"\qquad \mathbf{D} = \tfrac13\sum_{k=1}^{N}\bar{\mathbf{Q}}_k\,(z_k^3 - z_{k-1}^3),\end{equation*}"
            r"with $\mathbf{H}$ the transverse shear stiffness from the plies' equilibrium, $\mathbf{H}^{-1} = \int \mathbf{T}^{\mathsf{T}}\mathbf{C}^{-1}\mathbf{T}\,dz$, where $\mathbf{T}(z)$ is the shear stress through the thickness per unit shear force when the laminate bends and $\mathbf{C}$ each ply's $G_{13}$ and $G_{23}$ turned to the coupon's axes; one material gets $\tfrac56 Gh$. The element's stiffness is the "
            r"work of these forces over its area, integrated with $2\times2$ Gauss points:"
            r"\begin{equation*}\mathbf{k}_e = \int_{-1}^{1}\!\!\int_{-1}^{1}\Bigl(\begin{bmatrix}\mathbf{B}_m\\ \mathbf{B}_b\end{bmatrix}^{\mathsf{T}}"
            r"\begin{bmatrix}\mathbf{A} & \mathbf{B}\\ \mathbf{B} & \mathbf{D}\end{bmatrix}\begin{bmatrix}\mathbf{B}_m\\ \mathbf{B}_b\end{bmatrix}"
            r" + \mathbf{B}_s^{\mathsf{T}}\mathbf{H}\,\mathbf{B}_s\Bigr)\det\mathbf{J}\;d\xi\,d\eta.\end{equation*}",
        ]
    body += [
        r"\textbf{Equilibrium.} The element stiffnesses are added at the nodes they share into the coupon's stiffness $\mathbf{K}$, and the "
        r"nodal displacements solve"
        r"\begin{equation*}\mathbf{K}\,\mathbf{u} = \mathbf{f},\end{equation*}"
        + (r"with what the supports and loads prescribe: " + grip_words(spec, units) + r". The forces the supports need to hold the plate are "
           r"its reactions." if plate else
           r"with what the grips prescribe: " + grip_words(spec, units) + r". The force the moving grip needs to hold its displacement is the "
           r"reaction, the force the coupon carries."),
        r"\textbf{From the strain to every ply.} Each element's state at its centre goes through the steps of the hand calculation: the "
        r"strain into each ply's fibre axes (Section~\ref{sec:hand-ply-strain}), the stress from the ply's stiffness, and each criterion's "
        r"strength ratio, in every ply of every element" + (r", on the bottom and the top face of each ply, since bending makes the strain "
                                                           r"vary through the thickness, $\boldsymbol{\varepsilon}(z) = \boldsymbol{\varepsilon}^0 + z\,\boldsymbol{\kappa}$"
                                                           if shell else "")
        + (r". The smallest ratio over the whole plate is the first ply to fail. Where its element touches a node the supports hold, the "
           r"value changes as the mesh is refined, and where a held edge meets a free one it has no single value and depends on the mesh; "
           r"Chapter~\ref{ch:results} says which." if plate else
           r". The smallest ratio is the first ply to fail; on a coupon with a gauge section it is read there, at least a quarter of the "
           r"width from each tab line, since a test coupon is accepted when it breaks there, and a smaller one at the clamped edge of a grip, "
           r"where the stress grows as the mesh is refined, is reported beside the answer, never as it."),
    ]
    if not shell and plate:
        body.append(r"\textbf{Why the model and the hand calculation differ.} The hand calculation's edges are free everywhere and its strain "
                    r"is the same everywhere. The plate's supports hold it where they act, so its strain changes over the plate, and the "
                    r"finite element model alone gives it. The model is a membrane: no bending, no buckling, no stress through the thickness. "
                    r"First-ply failure is the onset of damage in one ply, not the plate's strength.")
    elif not shell:
        body.append(r"\textbf{Why the model and the hand calculation differ.} The hand calculation's edges are free everywhere. In the model "
                    r"the grips hold the coupon's width at the tab lines, where it would otherwise narrow by its Poisson's ratio, so near "
                    r"the grips the strain is not uniform, and the stress peaks where a tab line meets a free edge. Away from the grips the "
                    r"model's strain settles to the hand calculation's; Section~\ref{sec:clt} shows how close they are at the gauge element. "
                    r"The model is a membrane: no bending, no buckling, no stress through the thickness. First-ply failure is the onset of "
                    r"damage in one ply, not the coupon's strength.")
    else:
        body.append(r"\textbf{What the model leaves out.} No buckling, no stress through the thickness beyond the transverse shear, and no "
                    r"damage after the first ply fails: first-ply failure is the onset of damage in one ply, not the coupon's strength.")
    return "\n\n".join([element, *body])


def working_tex(value: float) -> str:
    """A value as the hand calculation writes it, inside math: six significant figures, a power of ten outside 1e-4 to 1e7."""
    return hand_tex(given(value), GIVEN_DIGITS)


# --------------------------------------------------------------------------------------------- chapter 3, our engine

def engine_chapter(src: Sources, spec, deck, units: str, committed: Path) -> str:
    """Chapter 3: what the model is generated from, as a table of values, how the CalculiX twin differs, and what the deck holds read back.
    No file of ours is printed (ADR-0112): the inputs are the coupon's values in words."""
    differ = twin_differences(spec, load_spec(src.twin))
    return "\n\n".join([
        r"The model is not drawn by hand. Our generator builds it from the coupon's values below, which state the coupon whole: its card, "
        r"dimensions, mesh, layup, material, grips, loading and the points where values are read. Every value is required, and an invalid "
        r"combination is refused by name. From them the generator writes the complete deck for each solver; the decks are in the package, in "
        r"\texttt{2-our-model/}.",
        r"\section{The model's inputs}\label{sec:model}", documents.kv_table(model_inputs(spec)),
        r"\section{The CalculiX twin}\label{sec:twin}",
        *([r"CalculiX reports no reaction at a coupled reference point (its node printout of our coupled decks holds none there), so the model "
           r"it runs is a twin: the same coupon with the grips as direct constraints on the tab nodes. Where the twin's inputs differ:",
           team.table(["Input", "This coupon", "The CalculiX twin"], [[escape(k), escape(a), escape(b)] for k, a, b in differ],
                      r">{\raggedright\arraybackslash}p{3cm}YY", r"\small")] if differ else
          [r"The plate's supports hold its nodes directly, so CalculiX runs the same model, with the same inputs." if plate_without_grips(deck) else
           r"The coupon's grips already hold the tab nodes directly, so CalculiX runs the same model, with the same inputs."]),
        r"\section{The generated model}",
        rf"The deck {code('2-our-model/abaqus/' + committed.name)} (SHA-256 {code(sha256_of(committed)[:16])}\ldots) states the inputs above "
        rf"in its header, with the library's citations, and its own lines are in {escape(units)}. Read back from the deck, it holds:",
        documents.kv_table(documents.deck_facts(deck, units)),
    ])


def ply_thickness_words(spec, units: str) -> str:
    """The ply thickness in words, in the coupon's units: "The ply thickness, 0.183 mm", or each ply's, bottom first, where they differ
    (ADR-0046 amendment 10): "The ply thicknesses, bottom first, 0.1, 0.4, 0.1 mm"."""
    unit = documents.UNIT_LABEL[units]["length"]
    one = uniform_ply_thickness(spec)
    if one is not None:
        return f"The ply thickness, {from_si(one, 'length', units):g} {unit}"
    each = ", ".join(f"{from_si(t, 'length', units):g}" for t in spec_ply_thicknesses(spec))
    return f"The ply thicknesses, bottom first, {each} {unit}"


def model_inputs(spec) -> list[tuple[str, str]]:
    """The coupon's inputs as a reader reads them, in its stated units: the rows of the model's table in Chapter 3, plain text."""
    units = spec.units
    lab = documents.UNIT_LABEL[units]
    L = lambda v: f"{from_si(v, 'length', units):g} {lab['length']}"  # noqa: E731
    g, m = spec.geometry, spec.mesh
    rows = [("Test", TEST_CODES[spec.kind][1]), ("Units", units_words(units))]
    size = [f"length {L(g.length)}", f"width {L(g.width)}"]
    if g.tab_length:
        size.append(f"gripped tab length {L(g.tab_length)} at each end")
    if g.hole_diameter:
        size.append(f"a central hole of {L(g.hole_diameter)} diameter")
    if g.dogbone is not None:
        d = g.dogbone
        size.append(f"a dog-bone outline: narrow width {L(d.narrow_width)} over {L(d.narrow_length)}, radius {L(d.radius)}")
    if g.span:
        size.append(f"span {L(g.span)}" + (f", loading span {L(g.load_span)}" if g.load_span else ""))
    if g.thickness and spec.layup is None:
        size.append(f"thickness {L(g.thickness)}")
    rows.append(("Size", "; ".join(size)))
    controls = (f"element size {L(m.element_size)}" if m.element_size else
                f"{m.nx} elements across, {m.ny} along" if m.ny else
                f"{m.nx} elements across; along the length, partitions at {', '.join(L(y) for y in m.y_partitions)} with "
                f"{', '.join(map(str, m.y_seeds))} elements in the segments")
    rows.append(("Mesh", f"{'structured' if m.mesher == 'structured' else 'free (Gmsh)'}, elements of order {m.element_order}; {controls}"
                 + (f"; around the hole {m.hole.circumferential} nodes and {m.hole.radial_layers} rings" if m.hole is not None else "")))
    if spec.layup is not None:
        angles = full_angles(spec)
        one = uniform_ply_thickness(spec)  # the plies may each have their own (ADR-0046 amendment 10)
        each = ", ".join(f"{from_si(t, 'length', units):g}" for t in spec_ply_thicknesses(spec))
        thickness = f"ply thickness {L(one)}" if one is not None else f"ply thicknesses, bottom first, {each} {lab['length']}"
        rows.append(("Layup", f"[{'/'.join(f'{a:g}' for a in spec.layup.angles)}]{'s' if spec.layup.symmetric else ''}: "
                              f"{len(angles)} plies, bottom first {', '.join(f'{a:g}' for a in angles)} degrees from the length; {thickness}"))
    material = spec_material(spec)
    if spec.material.library is not None:
        rows.append(("Material", f"{material.name}, library record {spec.material.library}"
                                 + (f" (dataset {spec.material.dataset})" if spec.material.dataset else "")))
    elif spec.material.source is not None:
        rows.append(("Material", f"{material.name}, the team's own constants (Section 1.3)"))
    else:
        rows.append(("Material", f"{material.name}: " + ", ".join(f"{name} {value:g} {unit}".strip()
                                                                for name, value, unit in own_material_rows(material, units))))
    if spec.material.transverse is not None:
        rows.append(("Out of plane", documents.transverse_text(spec.material.transverse, units)))
    if spec.grips is not None:
        rows.append(("Grips", ("each gripped region tied to a reference point by a kinematic coupling" if spec.grips.kind == "coupling"
                               else "the gripped nodes held directly") + (", over the whole tab" if spec.grips.region == "tabs" else ", the end row of nodes")))
    if spec.loading is not None:
        rows.append(("Loading", f"{spec.loading.control} at the top grip, "
                                + (L(spec.loading.value) if spec.loading.control == "displacement"
                                   else f"{from_si(spec.loading.value, 'force', units):g} {lab['force']}")))
    for support in spec.supports:
        rows.append(("Support", f"{support.region}: degrees of freedom {', '.join(map(str, support.dofs))}" + (f" at {support.value:g}" if support.value else "")))
    for load in spec.loads:
        rows.append(("Load", f"{load.region}: " + (f"pressure {from_si(load.pressure, 'stress', units):g} {lab['stress']}" if load.pressure is not None
                                                   else f"{from_si(load.total, 'force', units):g} {lab['force']} along degree of freedom {load.dof}")))
    probes = [f"node {name} at ({L(x)}, {L(y)})" for name, (x, y) in spec.probes.nodes.items()]
    probes += [f"element {name} at ({L(x)}, {L(y)})" for name, (x, y) in spec.probes.elements.items()]
    if probes:
        rows.append(("Where values are read", "; ".join(probes)))
    if spec.output.fpf_criteria:
        rows.append(("Failure criteria", ", ".join(CRITERION.get(c, c) for c in spec.output.fpf_criteria)))
    return [(escape(label), escape(value)) for label, value in rows]


def twin_differences(spec, twin) -> list[tuple[str, str, str]]:
    """Where the CalculiX twin's inputs differ from the coupon's, row by row of the model's table (escaped)."""
    mine, theirs = dict(model_inputs(spec)), dict(model_inputs(twin))
    return [(label, mine.get(label, "--"), theirs.get(label, "--")) for label in dict.fromkeys([*mine, *theirs])
            if mine.get(label) != theirs.get(label)]


# --------------------------------------------------------------------------------------------- chapter 4, Abaqus/CAE

def abaqus_chapter(src: Sources, spec, deck, solution, units: str, committed: Path, c, figures: Path) -> str:
    material = spec_material(spec)
    ccx = paths.deck_path(src.twin, "ccx")
    stiff = ccx.is_file() and STIFF_NORMAL_MARK in ccx.read_text(encoding="utf-8")  # the deck says whether it writes a stiff normal (ADR-0030 amendment 11)
    transverse = documents.transverse_text(spec.material.transverse, units, stiff)
    compared = paths.deck_path(src.twin, "abaqus")
    g = spec.geometry
    hole = (g.width / 2, g.length / 2, g.hole_diameter) if g.hole_diameter else None  # the spec's hole is central
    helpers = rebuild.Helpers(escape=escape, code=code, inline=inline, number=number, heading=heading, kv_table=documents.kv_table,
                              long_table=documents.long_table, listing_text=documents.listing_text, tools=("Abaqus/CAE",))
    context = rebuild.Context(facts=model_facts(deck, solution), deck=deck, units=units, kernel_deck=committed, reference_deck=ccx,
                              kernel_sha256=sha256_of(committed), reference_sha256=sha256_of(ccx), solver_name="calculix", spec_path=src.spec,
                              spec_material_lines=material.citation_lines, spec_material_source=f"{material.source}; rights class {material.rights}",
                              spec_transverse=transverse, record_title=spec.title, report_date=manual.build_date(), hole=hole,
                              compared_deck=compared if compared.is_file() else None,
                              compared_sha256=sha256_of(compared) if compared.is_file() else None,
                              verify=verify_commands(src.coupon) if every_layer(spec) else None)
    out = []
    if c is not None:
        out += [rf"The team built this coupon in Abaqus/CAE ({code(c.team_deck_path.name)}). The first section shows that our deck is the same "
                r"model, item by item; the second rebuilds it step by step.",
                r"\section{What the team built}\label{sec:models}", team.models_section(c, figures)]
    else:
        out.append(rf"The team has not built this coupon yet. The steps below build the model of our deck {code('2-our-model/abaqus/' + committed.name)}, "
                   r"which also runs as it is, as a job: " + code(job_command(src.coupon))
                   + (r" (the package's README.txt, step 1)." if every_layer(spec) else "."))  # the README has its steps only then
    out += [r"\section{Step by step in Abaqus/CAE}\label{sec:rebuild}", rebuild.render(context, helpers)]
    return "\n\n".join(out)


# --------------------------------------------------------------------------------------------- chapter 5, our results

def fpf_trend(study: dict | None, criterion: str, gauge: bool) -> float | None:
    """The first-ply-failure factor's change at the last mesh refinement (Section 6.4), over the gauge section or over the whole mesh, as a
    fraction; None when the study did not run or does not hold the criterion."""
    if not study or not study.get("studied"):
        return None
    steps = study["changes"]["fpf_gauge" if gauge else "fpf"].get(criterion)
    return steps[-1] if steps else None


CONVERGENCE = "SECTION-OF-THE-STUDY"  # a plain marker in text that is escaped, made a reference to the study's section afterwards


def cited(text: str) -> str:
    """Escaped text with the marker turned into a reference to the mesh convergence study's section."""
    return escape(text).replace(CONVERGENCE, r"Section~\ref{sec:convergence}")


def moved_by(change: float) -> str:
    return f"{'+' if change >= 0 else '−'}{abs(100 * change):.3g} %"


def trend_words(change: float | None, study: dict | None) -> str:
    """How a first-ply-failure factor behaved as the mesh was refined, in words that cite the study's number (`cited` makes the marker a
    reference); empty without a study."""
    if change is None:
        return ""
    if abs(change) < study["settled_below"]:
        return f"it moved by {moved_by(change)} at the last mesh refinement ({CONVERGENCE}), so it has settled"
    return f"it still moved by {moved_by(change)} at the last mesh refinement ({CONVERGENCE}), so read it as a trend, not a converged number"


GRIP_PLACE = "at the edge of a gripped tab"  # report.fpf_place's words for the clamped edge


def results_chapter(spec, deck, solution, units: str, figures: Path, calculix: dict | None = None, study: dict | None = None) -> tuple[str, dict]:
    labels = documents.UNIT_LABEL[units]
    documents.plot_deck_module.plot_solution(deck, solution, units, figures / "solution.png", title=f"Our engine's solution, units {units}")
    bending = spec.kind in BENDING_KINDS
    coupled = spec.grips is not None and spec.grips.kind == "coupling"
    plate = plate_without_grips(deck)  # no grips and no gauge section: held by its supports, answered over the whole model (ADR-0108 amendment 6)
    out = [(r"Our engine solved the model of Section~\ref{sec:model} while this document was built. Figure~\ref{fig:solution} shows the mesh "
            r"with its reactions, the deflection, the bending moment and the curvature along the coupon, the transverse shear force and the "
            r"maximum-stress failure index of every element." if bending else
            r"Our engine solved the model of Section~\ref{sec:model} while this document was built. Figure~\ref{fig:solution} shows the deformed "
            r"mesh, the three membrane strains, the axial section force and the maximum-stress failure index of every element."),
           documents.figure("figures/solution.png", (r"Our engine's solution: the mesh with the reactions at the supports and the nose, the "
                                                     r"deflection $w$, the bending moment $M_y$ and the curvature $\kappa_y$ along the coupon, the "
                                                     r"transverse shear force $Q_y$, and the maximum-stress failure index $1/R$ with the first ply to fail "
                                                     r"by maximum stress marked x. A signed field is drawn red above zero and blue below; a field of one "
                                                     r"sign runs from white at zero." if bending else
                                                     r"Our engine's solution: the mesh with the reactions at the node sets named in its title, "
                                                     + (r"the deflection $w$, the bending moment $M_y$, the curvature $\kappa_y$ and the transverse shear force $Q_y$"
                                                        if isinstance(solution, ShellSolution) else
                                                        r"its deformed outline, the strains along the plate ($\varepsilon_y$), across it ($\varepsilon_x$) and in shear "
                                                        r"($\gamma_{xy}$) and the section force $N_y$")
                                                     + r", and the maximum-stress failure index $1/R$ with the first ply to fail by maximum stress marked x. The field "
                                                     r"panels show where the plate is strained. A signed field is drawn red above zero and blue below; a field of one sign "
                                                     r"runs from white at zero." if plate else
                                                     r"Our engine's solution: the mesh with its deformed outline and the reactions at the "
                                                     + (r"reference points" if coupled else r"grips") + r", the strains along the coupon ($\varepsilon_y$), across it ($\varepsilon_x$) and in shear "
                                                     r"($\gamma_{xy}$), the axial section force $N_y$, and the maximum-stress failure index $1/R$ with the first ply to fail "
                                                     r"by maximum stress marked x. The field panels show the free length, where the strain is: the gripped tabs move rigidly and carry none. A "
                                                     r"signed field is drawn red above zero and blue below; a field of one sign runs from white at zero."), "fig:solution",
                            r"\linewidth", r"0.8\textheight")]
    summary: dict = {"plate_without_grips": plate}
    try:
        check = laminate_check(deck, solution)
    except KernelError as exc:
        out.append("This plate is held by its supports, so no one element stands for the whole of it: its first failure is read over the "
                   "whole model, below." if plate else
                   "No summary at a gauge element for this model: " + escape(str(exc)) + ".")
        check = None
    if check is not None:
        summary["reaction"] = from_si(check.kernel_reaction_N, "force", units)
        summary["reaction_N"] = check.kernel_reaction_N  # in SI, for the chapters in the deck's units
        sense = "tension" if summary["reaction"] > 0 else "compression"
        out += [r"\section{The reaction}",
                rf"The top grip carries {number(abs(summary['reaction']), 6)} {escape(labels['force'])} in {sense} ($R_y = {documents.mnumber(summary['reaction'], 6)}$ "
                rf"{escape(labels['force'])}); the bottom grip carries the same force the other way. It is the coupon's force at the applied loading."]
        gauge = check.gauge
        state = [rf"{documents.MATH[name]} & -- & {number(float(check.kernel_strain[i]), 5)} \\" for i, name in enumerate(("eps_x", "eps_y", "gamma_xy"))]
        state += [rf"{documents.MATH[name]} & {escape(labels['force_per_length'])} & "
                  rf"{number(from_si(float(check.kernel_section_force[i]), 'force_per_length', units), 6)} \\" for i, name in enumerate(("N_x", "N_y", "N_xy"))]
        out += [rf"\section{{The state at our element {escape(gauge.name.rsplit('.', 1)[-1])}}}",
                escape(f"Our element {gauge.name} is {gauge_text(gauge, units)}. Its membrane strains and section forces:"),
                documents.long_table(["Quantity", "Unit", "Our engine"], state, r"Ylr")]
        angles = full_angles(spec)
        ply_rows = [rf"{k + 1} & {angles[k]:g} & " + " & ".join(number(from_si(float(check.kernel_ply_stress_12[k, i]), 'stress', units), 5) for i in range(3)) + r" \\"
                    for k in range(len(angles))]
        out += [rf"\section{{Every ply at our element {escape(gauge.name.rsplit('.', 1)[-1])}}}",
                rf"Stress in each ply's own axes, {escape(labels['stress'])}, bottom ply first:",
                documents.long_table(["Ply", "Angle (deg)", rf"$\sigma_1$ ({escape(labels['stress'])})", rf"$\sigma_2$ ({escape(labels['stress'])})",
                                      rf"$\tau_{{12}}$ ({escape(labels['stress'])})"], ply_rows, r"rrrrr")]
    criteria = spec.output.fpf_criteria
    if criteria and any(m.fail_stress for m in deck.materials.values()):
        if spec.loading is not None:
            applied = from_si(spec.loading.value, "length" if spec.loading.control == "displacement" else "force", units)  # signed: a shortening is negative
            unit = labels["length" if spec.loading.control == "displacement" else "force"]
        else:  # a plate: the factor scales every load and prescribed value together
            applied, unit = 1.0, "of the loading"
        angles = full_angles(spec)
        # The answer is read over the gauge section, the elements of its Gauge set at least a quarter of the width from each tab line
        # (ADR-0108, `fields.gauge_reading`), since a test coupon is accepted when it breaks there; a failure that comes earlier at the
        # clamped edge of a grip is reported beside it, never as the answer (fea/docs/theory.md, Section 7). A coupon without a gauge
        # section is answered over the whole model, and a plate too: its first failure at a held edge or region is said so in the words the
        # page uses (ADR-0108 amendment 6, `explain.held_sentence`), and read where the page reads it: at its edges too, a held edge at the
        # edge itself (ADR-0108 amendment 7, `fields.answer_edges`), where every centroid reads the peak half an element in.
        edges = answer_edges(deck, solution) if plate else None
        wholes = {criterion: at_edges(strength_ratios(solution, criterion, deck_f12_star(deck)), solution, edges, deck_f12_star(deck))
                  for criterion in criteria}
        reading = gauge_reading(deck, solution)
        gauges = gauge_failures(deck, solution, wholes, isinstance(solution, ShellSolution), reading)
        basis = "the gauge section" if gauges else "the whole model"
        stand_off_words = (f"{from_si(reading['stand_off'], 'length', units):.4g} {escape(labels['length'])} (a quarter of the {reading['of']})"
                           if reading else "")
        rows, clamped_rows, found, places, notes, clamped, trends, read = [], [], [], {}, [], {}, {}, {}

        def table_row(name: str, field) -> tuple[str, str, list[int]]:
            index = solution.mesh.element_keys.index(field.element)
            at = field.edges.xy[field.point] if field.point is not None else solution.mesh.xy[solution.mesh.connectivity[index, :4]].mean(axis=0)
            x, y = (from_si(float(v), "length", units) for v in at)
            place, _, tied = fpf_place(deck, solution, field, units)
            ply_cell = f"{field.ply} ({angles[field.ply - 1]:g}°)" + (f"; {', '.join(map(str, tied))} tie" if len(tied) > 1 else "")
            return (rf"{escape(name[:1].upper() + name[1:])} & {number(field.factor, 4)} & {number(field.factor * applied, 4)} {escape(unit)} & "
                    rf"{ply_cell} & {escape(str(field.element[1]))} ({x:.4g}, {y:.4g}), {escape(place)} & {escape(field.governing_mode)} \\"), place, tied

        for criterion in criteria:
            whole = wholes[criterion]
            field = read[criterion] = gauges.get(criterion, whole) if gauges else whole
            name = CRITERION.get(criterion, criterion)
            row, place, tied = table_row(name, field)
            rows.append(row)
            found.append((criterion, field.factor, field.ply, angles[field.ply - 1]))
            places[criterion] = (place, tied)
            trends[criterion] = fpf_trend(study, criterion, gauge=bool(gauges))
            notes.append(f"By {name}, over {basis}: ply {field.ply} ({angles[field.ply - 1]:g} deg) at {field.factor:.3g} of the applied loading, "
                         f"element {field.element[1]}, {place}"
                         + (f"; plies {', '.join(map(str, tied))} tie there, and the bottom-most is named" if len(tied) > 1 else ""))
            if field is not whole and whole.factor < field.factor:
                row, wplace, _ = table_row(name, whole)
                clamped_rows.append(row)
                clamped[criterion] = (whole.factor, whole.ply, angles[whole.ply - 1], wplace, fpf_trend(study, criterion, gauge=False))
                notes.append(f"By {name}, earlier at the clamped edge, not the answer: ply {whole.ply} ({angles[whole.ply - 1]:g} deg) at "
                             f"{whole.factor:.3g} of the applied loading, element {whole.element[1]}, {wplace}")
        found.sort(key=lambda f: f[1])  # the earliest first: the cover and row C7 lead with it
        summary["fpf"], summary["fpf_others"], summary["fpf_places"], summary["fpf_notes"] = found[0], tuple(found[1:]), places, tuple(notes)
        summary["fpf_basis"], summary["fpf_clamped"], summary["fpf_trends"] = basis, clamped, trends
        first = solution.mesh.element_keys.index(read[found[0][0]].element)
        corners, touching = elements_at_held_corners(deck, solution), elements_touching_held(deck, solution) or set()
        summary["fpf_held"] = held_sentence(first in corners) if plate and (first in corners or first in touching) else None
        moving = [(CRITERION.get(c, c), t) for c, t in trends.items() if t is not None]
        trend = ("; ".join(f"by {name}, {trend_words(t, study)}" for name, t in moving) + ".") if moving else ""
        out += [r"\needspace{16\baselineskip}" + r"\section{First-ply failure}",  # the section with its table
                rf"With the strengths {'from our library' if spec.material.library else 'the team gave'} the engine finds the first ply to fail. "
                r"The analysis is linear, so the factor scales the applied "
                r"loading: below 1, the first ply fails before the loading of the model is reached, and the stresses above are those of a linear model "
                r"past that point. No other solver has checked first-ply failure: CalculiX prints no failure index. Plies that reach a "
                r"criterion together tie (in a membrane model plies at the same angle always do, and plies whose stresses differ only in sign "
                r"can); the table names the bottom-most and lists the others. The mode "
                r"``interactive'' means the criterion combines the stress components, so no single one governs. "
                + (r"The answer is read over the gauge section, the elements between the grips at least " + stand_off_words
                   + r" from each tab line, the same distance on every mesh, since a test coupon is accepted when it breaks there. " if gauges else
                   r"The answer is read over the whole model. " + (escape(summary["fpf_held"]) + " " if summary["fpf_held"] else "") if plate else
                   r"The coupon has no gauge section, so the answer is read over the whole model. ")
                + (cited("Over the gauge section, " + trend) if trend and gauges else cited(trend[:1].upper() + trend[1:]) if trend else ""),
                documents.long_table(["Criterion", "Factor", "Loading at failure", "Ply (angle)", f"Element (x, y in {escape(labels['length'])}), where", "Mode"],
                                     rows, r">{\raggedright\arraybackslash}p{2.1cm}rr>{\raggedright\arraybackslash}p{2cm}Y>{\raggedright\arraybackslash}p{1.9cm}")]
        if clamped_rows:
            edge = [(CRITERION.get(c, c), v[4]) for c, v in clamped.items() if v[4] is not None]
            out += [r"\needspace{10\baselineskip}"
                    + r"Beside the answer, not as it: a ply at the clamped edge of a gripped tab, where the rigid tab meets the coupon, reaches the "
                    r"criterion earlier. The stress there grows as the mesh is refined, so its factor is first damage at the grip, not a converged "
                    r"number" + (cited(": " + "; ".join(f"by {name} it moved by {moved_by(t)} at the last refinement" for name, t in edge)
                                       + f" ({CONVERGENCE}).") if edge else "."),
                    documents.long_table(["Criterion", "Factor", "Loading at failure", "Ply (angle)", f"Element (x, y in {escape(labels['length'])}), where", "Mode"],
                                         clamped_rows, r">{\raggedright\arraybackslash}p{2.1cm}rr>{\raggedright\arraybackslash}p{2cm}Y>{\raggedright\arraybackslash}p{1.9cm}")]
    method = test_method_section(spec, deck, solution, units, calculix, study)
    if method is not None:
        out.append(method[0])
        summary["test_method"] = method[1]
    return "\n\n".join(out), summary


VERDICT_WORDS = {"met": "met", "deviation": "deviation", "advisory": "not followed", "note": "note", "na": "does not apply"}


def calculix_method(src, record: dict | None, rows, units: str) -> dict | None:
    """CalculiX's chord modulus at the twin's strain-measurement nodes, from the record (ADR-0072); None without a strain measurement,
    without a record or when the record does not hold those nodes."""
    if record is None:
        return None
    found = extensometer_of(load_spec(src.twin))
    return calculix_test_method(rows, record["units"], units, *found) if found is not None else None


def three(value: float) -> str:
    """A number at three significant figures as prose prints it, without an exponent: 2230, not 2.23e+03 (the standards report three)."""
    return f"{float(f'{value:.3g}'):g}"


def test_method_section(spec, deck, solution, units: str, calculix: dict | None, study: dict | None = None) -> tuple[str, dict] | None:
    """The section on the test standard (ADR-0072): the specimen judged against the standard's clauses, the procedure's clauses left to the
    laboratory, and the quantities the standard reduces a test to, at three significant figures as the standards report them. None for a
    coupon that names no standard and states no strain measurement."""
    inputs = method_inputs(spec)
    if inputs is None:
        return None
    summary = field_data(deck, solution, units, criteria=tuple(spec.output.fpf_criteria), method=inputs)["summary"]
    tm = summary.get("test_method")
    if tm is None:
        return None
    u = tm["units"]
    judged = conformance(spec)
    out = [rf"\section{{The test method{': ' + escape(tm['designation']) if tm['designation'] else ''}}}\label{{sec:test-method}}"]
    if judged is not None:
        words = judged.words()
        out.append(escape(f"{judged.profile.designation} covers the {judged.profile.title.lower()}. {words[:1].upper()}{words[1:]}. Each requirement carries its clause, in our words: read the clause in your own copy of the standard. A "
                          "deviation is reported and does not stop the run, and the model is never said to conform: the test is the laboratory's."))
        out.append(escape("The Level column says what each row is: a requirement the count above is made of (Req.), a recommendation (Rec.) or "
                          "a note; a recommendation or a note that is met is not counted."))
        rows = [rf"{escape(j.requirement.clause)} & {escape(LEVEL_WORDS.get(j.requirement.level, j.requirement.level))} & {escape(j.requirement.text)} & "
                rf"{escape(j.value)} & {escape(j.limit)} & {escape(VERDICT_WORDS[j.state])} \\"
                for j in judged.judged if j.state != "lab"]
        out.append(documents.long_table(["Clause", "Level", "Requirement", "This coupon", "The clause asks", "Verdict"], rows,
                                        r">{\raggedright\arraybackslash}p{1.5cm}>{\raggedright\arraybackslash}p{0.9cm}Y>{\raggedright\arraybackslash}p{2.4cm}"
                                        r">{\raggedright\arraybackslash}p{2.9cm}>{\raggedright\arraybackslash}p{1.5cm}"))
        lab = [j.requirement for j in judged.judged if j.state == "lab"]
        out.append(r"The clauses of the procedure, for the laboratory's report:" + "\n" + r"\begin{itemize}" + "\n"
                   + "\n".join(rf"\item {escape(r.clause)}: {escape(r.text)}" for r in lab) + "\n" + r"\end{itemize}")
    q = []

    def row(name: str, value, unit: str, how: str) -> None:
        q.append(rf"{escape(name)} & {number(value, 3)} & {escape(unit)} & {cited(how)} \\")

    red = tm["reduction"]
    row(f"{red['area'][:1].upper()}{red['area'][1:]} A", tm["area"], u["area"], f"width {three(tm['width'])} times thickness {three(tm['thickness'])} ({red['area_clause']})")
    row("Force along the coupon P", abs(tm["force"]), u["force"], "the moving grip's reaction, or the applied force")
    row("Stress P/A", abs(tm["stress"]), u["stress"], red["stress_clause"])
    if tm.get("hole"):
        h = tm["hole"]
        row("Net area through the hole", h["net_area"], u["area"], "(width less the hole) times thickness (C1869 Eq 5)")
        row("Net stress", abs(h["net_stress"]), u["stress"], "P over the net area")
        row("Width over hole diameter", h["width_to_hole"], "-", "C1869 Eq 7")
        row("Hole diameter over thickness", h["hole_to_thickness"], "-", "C1869 Eq 8")
    s = tm.get("strain")
    lt = tm["laminate_theory"]
    if s:
        c = s["chord"]
        low, high = three(c["from"] * 1e6), three(c["to"] * 1e6)
        name = f"{red['modulus'][:1].upper()}{red['modulus'][1:]}"
        row(f"Strain over the {s['device']}", abs(s["value"]) * 1e6, "microstrain", f"two nodes {three(s['modelled_length'])} {u['length']} apart on the centre line ({red['strain_clause']})")
        row(f"Stress at {low} microstrain", abs(c["stress_from"]), u["stress"], f"force {three(abs(c['force_from']))} {u['force']}")
        row(f"Stress at {high} microstrain", abs(c["stress_to"]), u["stress"], f"force {three(abs(c['force_to']))} {u['force']}")
        row(f"{name}, {low} to {high} microstrain", c["modulus"], u["modulus"], "; ".join(filter(None, (red["modulus_clause"], red["range"], "a linear model gives the same slope over any range"))))
        if calculix:
            row(f"{name}, CalculiX", calculix["calculix"]["modulus"], u["modulus"],
                f"its reaction and its displacements at the same two nodes; ours on the twin {three(calculix['ours']['modulus'])}, {calculix['difference']}. "
                "Its reaction is the total it prints over the grip's node set, which its conventions file (Chapter 6) says may under-report on "
                "shell nodes: whether this difference is the two models' stiffness or that reporting is UNVERIFIED")
        own = lt.get("isotropic", False)
        row("The material's E" if own else "Laminate modulus along the pull", lt["modulus"], u["modulus"],
            "as stated, through the engine's ABD of its one layer" if own else "classical laminate theory, the engine's ABD")
        if s.get("poisson") is not None:
            row("Poisson's ratio", s["poisson"], "-", f"minus the strain across the width over the strain along it, at mid-length ({red['poisson_clause']})")
            row("The material's nu" if own else "Laminate Poisson's ratio", lt["poisson"], "-", "as stated" if own else "classical laminate theory")
    earliest = tm.get("earliest")
    change = None
    if earliest:
        first = tm["fpf"][earliest]
        basis = tm["fpf_basis"]
        change = fpf_trend(study, earliest, gauge=basis == "the gauge section")
        trend = (f"; {trend_words(change, study)}" if change is not None and abs(change) >= study["settled_below"] else "")
        row(f"First-ply-failure stress, {'gross' if red['area'] == 'gross area' else 'on the ' + red['area']} ({CRITERION.get(earliest, earliest)})", abs(first["stress"]), u["stress"],
            f"over {basis}, {first.get('place') or ''}{trend}")
        if "net_stress" in first:
            row("First-ply-failure stress, net", abs(first["net_stress"]), u["stress"], "the same load over the net area" + trend)
        if "strain" in first:
            row("Strain at first-ply failure", abs(first["strain"]) * 1e6, "microstrain", "over the strain measurement" + trend)
    out.append(r"The quantities the standard reduces a test to, from our engine's solution at three significant figures (the standards report three):")
    out.append(documents.long_table(["Quantity", "Value", "Unit", "How"], q, r">{\raggedright\arraybackslash}p{4.2cm}rlY"))
    notes = [r"A first-ply-failure stress is the load at which the first ply fails by the criterion, over the area: not the ultimate strength the "
             r"standard takes at the maximum force of a test, which a linear model cannot give."]
    if tm.get("note_b"):
        notes.append(r"The first ply fails below 6000 microstrain, where D3039's Table 3 note B moves the chord range to 25 to 50\% of the ultimate; "
                     r"a linear model gives no ultimate, so the 1000 to 3000 microstrain chord above stands.")
    out.append(" ".join(notes))
    return "\n\n".join(out), tm


# --------------------------------------------------------------------------------------------- chapter 6, verification

DASH = "--"
NOISE = 1e-9  # a component below this fraction of its set's largest magnitude is the solver's arithmetic, not a value


def settled(values: list[float | None]) -> list[float | None]:
    """A quantity's components read together, with the ones that are numerical noise beside the others set to zero, as the page's table
    does: a 4e-15 MPa shear in a 0° ply is zero, and a table that prints it reads as a difference between the solvers."""
    finite = [abs(v) for v in values if v is not None and np.isfinite(v)]
    scale = max(finite) if finite else 0.0
    return [0.0 if v is not None and np.isfinite(v) and abs(v) < NOISE * scale else v for v in values]
CLT_COLUMN = "Laminate theory at our reaction"  # not the hand check's free-edge laminate under the pull (Section 2.4), which predicts its own reaction
CLT_NOTE = (r"\textbf{Laminate theory at our reaction}: our engine's reaction over the width as $N_y$ with $N_x = N_{xy} = 0$ (free edges), the "
            r"mid-plane strain from the laminate's stiffness, each ply at its middle; its reaction row is ours by construction. The hand check of "
            r"Section~\ref{sec:clt} is laminate theory under the pull itself, so its numbers differ from these by the grips' hold. ")


def validation_section(deck, solution, record: dict, rows, c, units: str) -> str:
    """The validation table and the peaks table of the page, printed from the same engine summary the page reads (ADR-0066): one row per
    quantity of the validation set, one column per source, and the clamped-edge peaks apart, in their own table, named for what they are."""
    labels = documents.UNIT_LABEL[units]
    try:
        check = laminate_check(deck, solution)
    except KernelError as exc:
        return "No validation table for this model: " + escape(str(exc)) + "."
    summary = field_data(deck, solution, units)["summary"]
    clt, peaks = summary.get("clt"), summary.get("ply_peaks", [])
    gauge = check.gauge
    element = gauge.name.rsplit(".", 1)[-1]
    angles = check.angles_deg
    solver_name = {"calculix": "CalculiX", "abaqus": "Abaqus"}.get(record["solver"]["name"], record["solver"]["name"])

    def ref(group: str, component: int, ply: int | None = None) -> float | None:
        for r in rows:
            if r.group == group and r.name == gauge.name and r.component == component and r.ply == ply:
                return float(r.reference)
        return None

    def cell(value: float | None) -> str:
        return number(value, 5) if value is not None else DASH

    def triple(values: list[float | None]) -> list[str]:
        """A quantity's three components as the page prints them: the noise beside the real values set to zero (`settled`)."""
        return [cell(v) for v in settled(values)]

    reactions = [r for r in rows if r.group == "rf" and r.component == 1]
    kernel_reaction = from_si(check.kernel_reaction_N, "force", units)
    same_grip = min(reactions, key=lambda r: abs(r.kernel - kernel_reaction)) if reactions else None

    # the team's Abaqus fields, when the coupon has them: the gauge element's centroid at the layers the team exported
    team_element = None
    if c is not None and c.reports:
        team_element = c.team_element_near((from_si(gauge.xy[0], "length", units), from_si(gauge.xy[1], "length", units)))

    # The Abaqus column is printed only when the team's fields fill it; the page's table has none (the founder, 2026-11-08: "open source
    # calculix is enough"), and an Abaqus run of our own deck is read by tools/abaqus_beside.py instead (ADR-0066 amendment 1)
    with_abaqus = team_element is not None

    def abaqus(component: int, ply: int) -> str:
        try:
            return number(c.value(("S11", "S22", "S12")[component], team_element, ply).reference, 5)
        except KeyError:
            return DASH

    def row(cells: list[str], abaqus_cell: str) -> str:
        return " & ".join(cells + ([abaqus_cell] if with_abaqus else [])) + r" \\"

    table = [row([r"Reaction $R_y$ at the moving grip", escape(labels["force"]), number(clt["Ny"] * clt["width"], 5) if clt else DASH,
                  number(kernel_reaction, 5), number(same_grip.reference, 5) if same_grip is not None else DASH], DASH)]
    theory_strain = triple([float(v) for v in clt["strain"]] if clt else [None] * 3)
    kernel_strain = triple([float(v) for v in check.kernel_strain])
    solver_strain = triple([ref("strain", i) for i in range(3)])
    for i, name in enumerate(("eps_x", "eps_y", "gamma_xy")):
        table.append(row([rf"{documents.MATH[name]} at element {escape(element)}", "--", theory_strain[i], kernel_strain[i], solver_strain[i]], DASH))
    for k, angle in enumerate(angles):
        theory = triple([float(v) for v in clt["plies"][k]["stress_12"]] if clt else [None] * 3)
        kernel = triple([from_si(float(check.kernel_ply_stress_12[k, i]), "stress", units) for i in range(3)])
        solver = triple([ref("ply_stress_local", i, k + 1) for i in range(3)])
        for i, name in enumerate(("sigma_1", "sigma_2", "tau_12")):
            table.append(row([rf"Ply {k + 1} ({angle:g}°) {documents.MATH[name]}", escape(labels["stress"]), theory[i], kernel[i], solver[i]],
                             abaqus(i, k + 1) if with_abaqus else DASH))
    hint = (rf"To find a ply's cell in a viewer: in PrePoMax, open the part of ply $k$ (the $k$-th layer of bricks from the bottom) and read "
            rf"the global component along the ply's fibres (S22 for a 0° ply, S11 for a 90° ply; a ±45° ply needs the rotation) at element {escape(element)}; "
            r"in Abaqus/CAE, Layer $k$, section point MID, averaging off.")
    out = [r"\section{The validation table}\label{sec:validation}",
           rf"One table, the same quantity in every column, at the places where the solvers are expected to agree: the reaction, and the "
           rf"strain and every ply's stress in its own fibre axes at our element {escape(element)}, {escape(gauge_text(gauge, units))}. "
           r"Plies are counted from the bottom face and angles from the coupon's length axis. How each column's value is taken: " + CLT_NOTE
           + rf"\textbf{{Anisotropy}}: the element centroid. \textbf{{{escape(solver_name)}}}: the average of the ply's integration points at "
           r"the same element, as the record compares it. "
           + (r"\textbf{Abaqus}: the element centroid, section point at the ply's middle, from the fields the team exported; -- for a layer "
              r"the team did not export. " if with_abaqus else "")
           + hint,
           documents.long_table(["Quantity", "Unit", CLT_COLUMN, "Anisotropy", escape(solver_name)] + (["Abaqus"] if with_abaqus else []), table,
                                r"Ylrrrr" if with_abaqus else r"Ylrrr", r"\footnotesize")]
    if not peaks:
        return "\n\n".join(out)
    frd_plies = {int(p["ply"]): p for p in (record.get("frd") or {}).get("plies", []) if isinstance(p, dict)}
    rows_out = []
    at_grip = False
    for peak in peaks:
        k = int(peak["ply"])
        # one definition on both sides: each component at its largest magnitude, signed (fields.ply_peaks, frd.frd_ply_peaks' *_max_abs); a
        # record written before the CalculiX side had that definition shows -- rather than a different quantity in the same row
        for i, (name, key) in enumerate((("sigma_1", "s1_max_abs"), ("sigma_2", "s2_max_abs"), ("tau_12", "t12_max_abs"))):
            ours = peak[("S11", "S22", "S12")[i]]
            at_grip = at_grip or ours["touches_grip"]
            x, y = ours["xy"]
            where = f"element {ours['label'].rsplit('.', 1)[-1]} ({x:.4g}, {y:.4g})" + (", touches a grip" if ours["touches_grip"] else "")
            frd = frd_plies.get(k)
            if frd and key in frd:
                xyz = frd.get(f"{key}_xyz")
                place = f" ({', '.join(f'{v:.4g}' for v in xyz)})" if xyz else ""
                viewer = rf"{number(float(frd[key]), 5)} at node {frd.get(f'{key}_node', '?')}{escape(place)}"
            else:
                viewer = DASH
            rows_out.append(rf"{k} ({peak['angle']:g}°) & {documents.MATH[name]} & {number(ours['value'], 5)}, {escape(where)} & {viewer} & {DASH} \\")
    title = "Stress concentration at the clamped edge: not a validation value" if at_grip else "Peaks, per ply"
    out += [rf"\section{{{title}}}\label{{sec:peaks}}",
            rf"Each ply's $\sigma_1$, $\sigma_2$ and $\tau_{{12}}$ in its own fibre axes at their largest magnitude over the whole coupon, with "
            rf"their sign, {escape(labels['stress'])}: the same definition in every column. "
            + (r"A peak marked ``touches a grip'' sits where the rigid tab meets the coupon, a stress concentration that grows as the mesh is "
               r"refined, so the solvers are not expected to agree there and the numbers are not compared. " if at_grip else "")
            + rf"The Anisotropy column is the element centroid. The {escape(solver_name)} column is what a viewer shows: the nodal value, extrapolated from the "
            r"integration points, so a corner node of the tab line reads above the centroid of the same element; its node and position (x, y, z) are "
            r"named so the engineer who opens the \texttt{.frd} in PrePoMax finds it, where S11 is the global $\sigma_{xx}$ across the width and S22 "
            r"the global $\sigma_{yy}$ along the coupon. Von Mises is not a laminate quantity and is not reported. The Abaqus column is empty: no "
            r"Abaqus run of this deck has come back yet, and the team's run is compared by the package's verify scripts (its README.txt), not "
            r"in this table.",
            documents.long_table(["Ply (angle)", "Comp.", "Anisotropy, centroid", escape(solver_name) + ", corner node", "Abaqus"], rows_out,
                                 r">{\raggedright\arraybackslash}p{1.6cm}l>{\raggedright\arraybackslash}p{4.6cm}>{\raggedright\arraybackslash}p{3.6cm}r", r"\footnotesize")]
    return "\n\n".join(out)


def percent_change(change: float | None) -> str:
    """A change from the previous mesh as the page prints it: signed, two figures under 1 %, one decimal above (`percentChange`)."""
    if change is None:
        return DASH
    magnitude = abs(100.0 * change)
    text = "0.00" if magnitude < 1e-3 else f"{magnitude:.2g}" if magnitude < 1 else f"{magnitude:.1f}"
    return ("$-$" if change < 0 and magnitude >= 1e-3 else "+") + text + r"\,\%"


def worst_change(changes: list[float | None] | None) -> float | None:
    """The largest |change| of a triple's components, the one its row reports."""
    finite = [c for c in (changes or []) if c is not None]
    return max(finite, key=abs) if finite else None


def convergence_section(spec, units: str, study: dict | None = None) -> str:
    """The mesh convergence study (ADR-0068), computed while the document is built as every number here is: one column per mesh, each
    cell the value and its change from the previous mesh, a last column saying whether the quantity has settled, and the words."""
    study = study if study is not None else convergence_study(spec)
    out = [r"\section{Mesh convergence: what settles as the mesh is refined}\label{sec:convergence}"]
    if not study["studied"]:
        out.append(escape(f"Not studied: {study['reason']}."))
        return "\n\n".join(out)
    labels = documents.UNIT_LABEL[units]
    meshes, changes, flags, below = study["meshes"], study["changes"], study["settled"], study["settled_below"]
    last = len(meshes) - 1

    def verdict(change: float | None) -> str:
        if change is None:
            return DASH
        return percent_change(change) + (", settled" if abs(change) < below else ", still moving")

    def cells(values: list[str], steps: list[float | None]) -> list[str]:
        return [v + (f" ({percent_change(c)})" if i > 0 and c is not None else "") for i, (v, c) in enumerate(zip(values, steps))] + [verdict(steps[last])]

    def row(name: str, values: list[str], steps: list[float | None]) -> str:
        return " & ".join([name, *cells(values, steps)]) + r" \\"

    def triple(values: list[float]) -> str:  # the triples print as the validation table does: the noise beside the real values as 0 (`settled`)
        return " / ".join(number(v, 5) for v in settled(values))

    far = "hole" in changes  # an open-hole coupon's strain and ply stresses are read at its far-field element (ADR-0068 amendment 1)
    table = [row(f"Reaction force, {escape(labels['force'])}", [number(m["reaction"], 5) for m in meshes], changes["reaction"]),
             row(f"{'Far field' if far else 'Gauge centre'} {documents.MATH['eps_x']} / {documents.MATH['eps_y']} / {documents.MATH['gamma_xy']}",
                 [triple(m["gauge_strain"]) for m in meshes], [worst_change(c) for c in changes["gauge_strain"]])]
    for k, p in enumerate(meshes[0]["plies"]):
        table.append(row(f"Ply {p['ply']} ({p['angle']:g}°) {documents.MATH['sigma_1']} / {documents.MATH['sigma_2']} / {documents.MATH['tau_12']} at the {'far-field element' if far else 'gauge centre'}, "
                         f"{escape(labels['stress'])}", [triple(m["plies"][k]["stress_12"]) for m in meshes], [worst_change(c) for c in changes["plies"][k]["stress_12"]]))
    for k, p in enumerate(meshes[0]["peaks"]):
        table.append(row(rf"Ply {p['ply']} ({p['angle']:g}°) largest $|\sigma_1|$ over the mesh{', clamped edge' if p['touches_grip'] else ''}, {escape(labels['stress'])}",
                         [number(m["peaks"][k]["s1"], 5) for m in meshes], changes["peaks"][k]["s1"]))
    for criterion, steps in changes["fpf"].items():
        table.append(row(f"First-ply failure $R$, {escape(CRITERION.get(criterion, criterion))}, over the mesh", [number(m["fpf"][criterion], 5) for m in meshes], steps))
    for criterion, steps in changes["fpf_gauge"].items():
        table.append(row(f"First-ply failure $R$, {escape(CRITERION.get(criterion, criterion))}, over the gauge section",
                         [number(m["fpf_gauge"][criterion], 5) for m in meshes], steps))
    hole = changes.get("hole")
    if hole is not None:  # an open-hole coupon's own values, as the answer reads them (ADR-0068 amendment 1)
        table.append(row("Stress concentration factor at the hole", [number(m["hole"]["kt"], 5) for m in meshes], hole["kt"]))
        for i, p in enumerate(meshes[0]["hole"]["edge"]):
            table.append(row(f"Tangential stress at the hole's edge, {p['angle']:g}° from the load, {escape(labels['stress'])}",
                             [number(m["hole"]["edge"][i]["value"], 5) for m in meshes], [None if c is None else c[i] for c in hole["edge"]]))
        for i, p in enumerate(meshes[0]["hole"]["across"]):
            table.append(row(f"Stress along the load, {p['radii']:g} hole radii from the centre across the load, {escape(labels['stress'])}",
                             [number(m["hole"]["across"][i]["value"], 5) for m in meshes], [None if c is None else c[i] for c in hole["across"]]))

    def heading(m: dict) -> str:
        if "hole_nodes" in m:
            return escape(f"{m['label'][:1].upper()}{m['label'][1:]}: {m['hole_nodes']} nodes round the hole, {m['rings']} rings, {m['elements']} elements")
        return rf"{m['factor']}$\times$: {m['nx']} by {m['ny']}, {m['elements']} elements"

    header = ["Quantity", *[heading(m) for m in meshes], rf"Last step (settled under {100 * below:g}\,\%)"]
    gauge = list(dict.fromkeys(m["gauge_element"] for m in meshes))
    settled_names = [name for key, name in (("reaction", "the reaction"), ("gauge_strain", "the far-field strain" if far else "the gauge-centre strain"),
                                            ("plies", "every ply's far-field stresses" if far else "every ply's gauge stresses")) if flags[key]]
    moving_names = [name for key, name in (("peaks", "the clamped-edge peaks"), ("fpf", "the first-ply-failure factor over the mesh"),
                                           ("fpf_gauge", "the factor over the gauge section")) if not flags[key]]
    if hole is not None:
        settled_names += [name for key, name in (("hole_kt", "the concentration factor"), ("hole_edge", "the stress around the hole's edge"),
                                                 ("hole_across", "the stress across the width beside the hole")) if flags.get(key)]
        moving_hole = [name for key, name in (("hole_kt", "the concentration factor"), ("hole_edge", "the stress around the hole's edge"),
                                              ("hole_across", "the stress across the width beside the hole")) if key in flags and not flags[key]]
        words = (f"Our engine solved the coupon on its own mesh and on two coarser before it, each with about two thirds of the nodes round the hole "
                 f"and of its rings and elements 1.5 times larger, so the last step ends on the mesh the answer is read on. The strain and the "
                 f"ply stresses are read at the far-field element (element {', then '.join(str(e) for e in gauge)}), the hole's values as the answer "
                 f"reads them; a cell's percentage is the change from the previous mesh, a set's (a triple, the edge, the line across) the largest "
                 f"of its changes against its largest value.")
    else:
        moving_hole = []
        words = (f"Our engine solved the coupon on its own mesh and on refinements that split every element along both axes, and read the same quantities at the "
                 f"gauge-centre element (element {', then '.join(str(e) for e in gauge)}{', the one nearest the probe on each mesh' if len(gauge) > 1 else ''}); a cell's "
                 f"percentage is the change from the previous mesh, a triple's the largest of its components against its largest value.")
    def listed(names: list[str]) -> str:  # "a", "a and b", "a, b and c"
        return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]

    if settled_names:
        words += f" Between the two finest meshes, {listed(settled_names)} moved by less than {100 * below:g} %: these are the numbers a finer mesh confirms."
    if moving_names and hole is None:
        moving = listed(moving_names)
        words += (f" {moving[0].upper() + moving[1:]} still moved by more than {100 * below:g} % at the last refinement: where a gripped tab ends at a free edge "
                  "the elastic solution is singular, so a value read there grows with every refinement and is a trend, not a validation value.")
    elif hole is not None:
        if not flags["peaks"]:
            words += (f" The clamped-edge peaks still moved by more than {100 * below:g} %: where a gripped tab ends at a free edge the elastic solution "
                      "is singular, so a value read there is a trend, not a validation value.")
        rest = [name for key, name in (("fpf", "the first-ply-failure factor over the mesh"), ("fpf_gauge", "the factor over the gauge section"))
                if not flags[key]] + moving_hole
        if rest:
            words += (f" {listed(rest)[0].upper() + listed(rest)[1:]} still moved by {100 * below:g} % or more on the last step to the coupon's own "
                      "mesh: a finer mesh around the hole would move them further.")
    for o in study["left_out"]:
        if "label" in o and o["label"].startswith("mesh coarser"):
            words += f" The {o['label']} was left out: {o['reason']}."
        else:
            words += f" The {o['factor']}x mesh ({o['elements']} elements) was left out: past the study's cap of {study['cap']}."
    # every column wraps (a triple breaks at its slashes), so the table fits the page and its last column, the one the words rest on, is
    # never pushed past the margin
    columns = r">{\raggedright\arraybackslash}p{3.3cm}" + r">{\raggedleft\arraybackslash}X" * len(meshes) + r">{\raggedright\arraybackslash}p{1.7cm}"
    out += [escape(words), documents.long_table(header, table, columns, r"\scriptsize\setlength{\tabcolsep}{3pt}")]
    return "\n\n".join(out)


VERIFICATION_INTRO = (r"Verification asks whether another solver gives the same answer on the same model. It is not validation: that needs a "
                      r"test of a real coupon, and none exists yet for this one.")


def open_verification_chapter(src: Sources, units: str, spec=None, study: dict | None = None) -> str:
    """Chapter 6 of an attempt on which CalculiX did not finish (ADR-0064 amendment 4): the check is open, why, what stands without it,
    the mesh study, and the deck to run it with."""
    return "\n\n".join([
        VERIFICATION_INTRO,
        r"\section{CalculiX, an independent solver: not run on this attempt}\label{sec:summary}",
        escape(f"CalculiX did not finish on this attempt: {src.not_run}. No number of our engine has been compared with it, so this report "
               "is not cross-checked by a second solver, and an engineer should look at the results of Chapter 5 before they are used. They "
               "stand on our engine alone: the hand calculation of Chapter 2 sits beside them, and the mesh study below says how far they "
               "depend on the mesh."),
        r"To run the check yourself: the CalculiX twin of Section~\ref{sec:twin} is in the package, in \texttt{2-our-model/calculix/}, with "
        r"the same twin written as an Abaqus deck for our engine. Run the CalculiX deck on a machine with more memory than this run had (in "
        r"PrePoMax 2.6: File, Import, run it, then File, Open results), and compare its reaction and gauge stresses with Chapter 5.",
        *([convergence_section(spec, units, study)] if spec is not None else []),
    ])


def verification_chapter(src: Sources, deck, solution, record: dict, rows, problems, summaries, units: str, map_drawn: bool, full_tables: bool, c,
                         figures: Path, coupled_reaction: float | None = None, spec=None, study: dict | None = None) -> str:
    solver = record["solver"]
    carried = reaction_row(rows)  # the moving grip's reaction, or under a force the held grip's turned to the load's sign
    twin = None if carried is None else carried[1] * carried[0].kernel
    same = ""
    if coupled_reaction is not None and twin is not None:
        unit = documents.UNIT_LABEL[units]["force"]
        model = ("the coupled model of Chapter 5" if spec is not None and spec.grips is not None and spec.grips.kind == "coupling"
                 else "the model of Chapter 5, whose grips hold the tab nodes directly as the twin's do,")
        same = (f" Our engine gives {model} and the twin the same reaction, {coupled_reaction:.6g} {unit}."
                if abs(coupled_reaction - twin) <= 1e-6 * abs(twin) else
                f" Our engine gives {model} a reaction of {coupled_reaction:.6g} {unit} and the twin {twin:.6g} {unit}.")
    same += (" CalculiX's reaction is the total it prints over the grip's node set, which its conventions, listed below with the "
             "solver's deck, say may under-report on shell nodes; whether the difference between its reaction and ours is the two models' "
             "stiffness or that reporting is UNVERIFIED.")
    missing = unrecorded_probes(src, rows, units)
    out = [VERIFICATION_INTRO,
           r"\section{CalculiX, an independent solver}\label{sec:summary}",
           rf"CalculiX {escape(str(solver['version']))} is an open-source finite element program with its own element ({escape(solver['element_type'])}). "
           r"It ran the CalculiX twin of Section~\ref{sec:twin}; our kernel ran the same twin written as an Abaqus deck, "
           rf"{code(Path(record['deck_kernel']).name)}, and every number of the CalculiX record was compared. Both decks are in the package, in "
           rf"\texttt{{2-our-model/calculix/}}. The record holds values at {escape(record_points(rows, probe_names(src), not plate_without_grips(deck)))} only"
           + (escape(f"; the spec's {' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} not compared") if missing else "")
           + r". Elsewhere Chapter~\ref{ch:results} is our engine's alone." + escape(same) + r" The record and the solver's conventions file are kept with us; this "
           r"chapter and Appendix~\ref{app:record} give what they hold.",
           validation_section(deck, solution, record, rows, c, units),
           *([convergence_section(spec, units, study)] if spec is not None else []),
           r"\section{CalculiX: every group of compared numbers}",
           documents.summary_section(record, rows, problems, summaries, units, METHOD),
           r"To see it yourself in PrePoMax 2.6: File, Import the CalculiX deck from the package (\texttt{2-our-model/calculix/}), run it, then File, "
           r"Open results (.frd).",
           r"\section{CalculiX: the solver and its deck}\label{sec:reference}", documents.reference_section(record, src.record, where=package_name, listings=False),
           r"\section{CalculiX: every compared number}\label{sec:comparison}", documents.comparison_section(rows, summaries, units, map_drawn, full_tables, METHOD)]
    if c is not None:
        out += [r"\section{The team's Abaqus model, side by side}\label{sec:results}", team.results_section(c, figures)]
    return "\n\n".join(out)


METHOD = r"Appendix~\ref{sec:method}"  # where the coupon document explains the comparison rule


def package_name(path: Path) -> str:
    """How the coupon document names a file: by its copy in the package, or by its name when it is kept with us."""
    return f"2-our-model/calculix/{path.name}" if path.suffix == ".inp" else path.name


def probe_names(src: Sources) -> dict[str, str]:
    """The twin's probes: our node or element name ("CFRP-Coupon-1.446") -> probe name ("centre"), read from its Abaqus-format deck."""
    deck = parse_deck(paths.deck_path(src.twin, "abaqus").read_text(encoding="utf-8"), source_path="twin.inp")
    return {f"{keys[0][0]}.{keys[0][1]}": name[len("Probe-"):] for sets in (deck.nsets, deck.elsets) for name, keys in sets.items()
            if name.startswith("Probe-") and len(keys) == 1}


def unrecorded_probes(src: Sources, rows, units: str) -> list[str]:
    """The twin's probes the CalculiX record holds no values at, in words ("probe near_grip, our element 165")."""
    held = {r.name for r in rows if r.group in ("u", "strain")}
    return [f"probe {probe} (our {'element' if probe in load_spec(src.twin).probes.elements else 'node'} {name.rsplit('.', 1)[-1]})"
            for name, probe in probe_names(src).items() if name not in held]


def demoted(text: str) -> str:
    """A reading's own headings one level down, under the subsection that holds it."""
    return text.replace(r"\subsubsection{", r"\paragraph{").replace(r"\subsection{", r"\subsubsection{")


def reading_chapter(src: Sources, card: dict[str, str], c) -> str:
    reading = (escape(f"There is no CalculiX comparison to read on this attempt: CalculiX did not finish ({src.not_run}). ") +
               r"Chapter~\ref{ch:verification} says what stands without it." if src.record is None
               else documents.reading_section(src.record, title="Our reading of the CalculiX comparison")[0] if src.record.with_suffix(".md").is_file()
               else r"No reading of the CalculiX comparison has been written for this coupon yet: Chapter~\ref{ch:verification} gives every "
                    r"compared number, and Section~\ref{sec:open} what is not shown.")
    out = [r"\section{Reading}\label{sec:reading}", r"\subsection{The CalculiX comparison}", demoted(reading)]
    if c is not None:
        out += [r"\subsection{The team comparison}", demoted(team.reading_section(c))]
    out += [r"\section{What is not shown yet}\label{sec:open}",
            r"\begin{itemize}",
            r"\item " + escape(f"Test data: {card['Test data']}. Until a real coupon is tested, the results are verified against another solver, not validated."),
            r"\item " + escape(f"Standard: {card['Standard']}. Size from: {card['Size from']}."),
            (r"\item The kernel is a flat shell: bending with first-order transverse shear, no buckling, no through-thickness stress "
             r"(Section~\ref{sec:theory})." if card.get("Test") in {TEST_CODES[k][1] for k in BENDING_KINDS} else
             r"\item The kernel is a membrane model: no bending, no buckling, no through-thickness stress (Section~\ref{sec:theory})."),
            r"\end{itemize}"]
    if c is not None:
        out += [r"From the team's side:", team.open_section(c)]
    return "\n\n".join(out)


def record_appendix(record: dict, rows, where, record_path: Path) -> str:
    """What our record of the CalculiX run holds, as a table: the record itself is a file of ours and is not printed (ADR-0112); every
    value it holds is in the comparison tables of Chapter 6, beside our engine's."""
    solver = record["solver"]
    expected = record["expected"]
    base = record_path.parent
    groups = {}
    for r in rows:
        groups[documents.GROUP_SHORT.get(r.group, r.group)] = groups.get(documents.GROUP_SHORT.get(r.group, r.group), 0) + 1
    facts = [("What it is", record["title"]),
             ("Solver", f"CalculiX {solver['version']}, element {solver['element_type']}"),
             ("Run", f"by {solver.get('run_by', 'not stated')} on {solver.get('run_date', 'a date not stated')}"
                     + (f", {solver['machine']}" if solver.get("machine") else "")),
             ("Read from", f"its .{solver['source']} output file"),
             ("Units", units_words(record["units"])),
             ("Values held", f"{len(rows)}: " + ", ".join(f"{n} {name.lower()}" for name, n in groups.items())),
             ("Rule", f"a value agrees within {100 * float(expected['tolerance']):g} % of the larger of its CalculiX value and "
                      f"{100 * float(expected.get('floor', 0.0)):g} % of its group's largest value (Appendix A)"),
             ("Deck our engine solved", f"{where((base / record['deck_kernel']).resolve())}, SHA-256 {record['deck_kernel_sha256'][:16]}..."),
             ("Deck CalculiX ran", f"{where((base / record['deck_reference']).resolve())}, SHA-256 {record['deck_reference_sha256'][:16]}...")]
    return "\n\n".join([
        r"Our record of the CalculiX run is kept with us. It holds CalculiX's numbers in the deck's units, where they were read and both "
        r"decks' digests, so a changed deck is noticed before any number is compared. Every value it holds is in "
        r"Section~\ref{sec:comparison}, beside our engine's.",
        documents.kv_table([(escape(label), escape(value)) for label, value in facts])])


def without_comments(tex: str) -> str:
    """LaTeX without its comments: a line that is only a comment goes, and so does a comment after a space; a % that joins two lines (no
    space before it) and an escaped percent sign stay. The comments of our preamble are notes for us."""
    lines = []
    for line in tex.splitlines():
        if line.lstrip().startswith("%"):
            continue
        lines.append(re.sub(r"(?<=\s)%.*$", "", line).rstrip())
    return "\n".join(lines)


def files_appendix(src: Sources, spec, c, package: Path) -> str:
    if c is not None:
        return team.files_section(c)
    rows = [[code(path), escape(what)] for path, what in package_contents(src, spec, package)]
    return "\n\n".join([rf"Everything is in the package folder {code(package.name)}, which goes to the team as it is. It holds no CalculiX results: "
                        r"run our decks to get them.",
                        team.table(["File", "What it is and how to open it"], rows, r">{\raggedright\arraybackslash}p{6.4cm}Y", r"\footnotesize")])


# --------------------------------------------------------------------------------------------- the title page

def record_points(rows, probes: dict[str, str] | None = None, grips: bool = True) -> str:
    """Where the CalculiX record has values, in words: the grips (a plate's supports, `grips` false), then each node and element by our
    number and its probe's name."""
    probes = probes or {}
    def labels(group: str, word: str) -> str:
        names = sorted({r.name for r in rows if r.group == group}, key=lambda n: (len(n), n))
        return ", ".join(f"our {word} {n.rsplit('.', 1)[-1]}" + (f" ({probes[n]} probe)" if n in probes else "") for n in names)
    held = ("the grips" if grips else "the supports") if any(r.group == "rf" for r in rows) else ""
    return ", ".join(p for p in (held, labels("u", "node"), labels("strain", "element")) if p)


def verified_words(record: dict, rows, summary: dict, probes: dict[str, str] | None, reaction) -> str:
    """The cover's paragraph on the CalculiX check: where the record has values, how many agree, and our reaction against CalculiX's."""
    solver = record["solver"]
    agreeing = sum(r.agrees for r in rows)
    expected = record["expected"]
    return (rf"\textbf{{Verified against CalculiX}} {escape(str(solver['version']))} ({escape(solver['element_type'])}) at "
            rf"{escape(record_points(rows, probes, not summary.get('plate_without_grips')))}, where our record of its run has values: {agreeing} of {len(rows)} compared values agree, each within "
            rf"{number(100 * expected['tolerance'], 3)}\% of the larger of its CalculiX value and {number(100 * expected.get('floor', 0.0), 3)}\% "
            r"of its group's largest value (Chapter~\ref{ch:verification})"
            + (rf"; our engine's reaction is {abs(100 * (abs(reaction.kernel) - abs(reaction.reference)) / abs(reaction.reference)):.3g}\% "
               rf"{'larger' if abs(reaction.kernel) >= abs(reaction.reference) else 'smaller'} than CalculiX's" if reaction else "") + ".")


def title_page(card: dict[str, str], record: dict | None, rows, summary: dict, c, units: str, scored, rubric_version: str,
               probes: dict[str, str] | None = None, study: dict | None = None, not_run: str | None = None) -> str:
    reaction = (reaction_row(rows) or (None, 1.0))[0]
    labels = documents.UNIT_LABEL[units]
    verdict = []
    if "reaction" in summary or ("fpf" in summary and summary.get("plate_without_grips")):
        # a plate held by its supports has no grip whose reaction it could name, and its answer leads all the same (fourth review, M1); a
        # coupon's cover is main's word for word, with no verdict where its summary has no reaction (three-point bending)
        text = r"\textbf{Our engine.}"
        if "reaction" in summary:
            sense = "tension" if summary["reaction"] > 0 else "compression"
            text += rf" The coupon carries {number(abs(summary['reaction']), 6)} {escape(labels['force'])} in {sense}"
        if "fpf" in summary:
            criterion, factor, ply, angle = summary["fpf"]  # the earliest of the criteria, over the answer's basis
            places = summary.get("fpf_places", {})
            basis = summary.get("fpf_basis", "the whole model")
            trends = summary.get("fpf_trends", {})
            where = lambda c2: escape(places[c2][0]) if c2 in places else ""  # noqa: E731
            tied = [p for p in places.get(criterion, ("", []))[1] if p != ply]
            others = "".join(rf" By {escape(CRITERION.get(c2, c2))} it fails at {number(f2, 3)}, {where(c2)}." for c2, f2, _, _ in summary.get("fpf_others", ()))
            trend = trend_words(trends.get(criterion), study)
            text += ((rf"; over {escape(basis)}" if "reaction" in summary else rf" Over {escape(basis)}") + rf" the first ply to fail is ply {ply} ({angle:g}°"
                     + (f", tied with ply{'s' if len(tied) > 1 else ''} {', '.join(map(str, tied))}" if tied else "")
                     + rf") by {escape(CRITERION.get(criterion, criterion))}, at {number(factor, 3)} of the applied loading, {where(criterion)}"
                     + (r", so the loading of this model is past first-ply failure" if factor < 1 else "")
                     + (cited(f"; {trend}") if trend else "") + "."
                     + (" " + escape(summary["fpf_held"]) if summary.get("fpf_held") else "") + others)
            clamped = summary.get("fpf_clamped", {})
            if clamped:
                c2, (f2, p2, a2, _, t2) = min(clamped.items(), key=lambda item: item[1][0])
                text += (rf" Beside the answer, not as it: at the clamped edge of a gripped tab ply {p2} ({a2:g}°) reaches "
                         rf"{escape(CRITERION.get(c2, c2))} earlier, at {number(f2, 3)}, where the stress grows as the mesh is refined"
                         + (cited(f" ({moved_by(t2)} at the last refinement, {CONVERGENCE})") if t2 is not None else "") + ".")
            text += r" No other solver has checked first-ply failure"
        verdict.append(text + ".")
    if summary.get("test_method", {}).get("designation"):
        tm = summary["test_method"]
        s = tm.get("strain")
        red = tm["reduction"]
        verdict.append(rf"\textbf{{Test method.}} Checked against {escape(tm['designation'])} (Section~\ref{{sec:test-method}}): the stress on the "
                       rf"{escape(red['area'])} is {number(abs(tm['stress']), 3)} {escape(tm['units']['stress'])}"
                       + (rf", the {escape(red['modulus'])} {number(s['chord']['modulus'], 3)} {escape(tm['units']['modulus'])}" if s else "") + ".")
    if record is None:  # CalculiX did not finish on this attempt (ADR-0064 amendment 4)
        verdict.append(r"\textbf{Not checked by a second solver.} " + escape(f"CalculiX did not finish on this attempt: {not_run}. ")
                       + r"The results stand on our engine alone; an engineer should look at them before they are used (Chapter~\ref{ch:verification}).")
    else:
        verdict.append(verified_words(record, rows, summary, probes, reaction))
    if c is not None:
        verdict.append(team.verdict(c))
    judged = [s for s in scored if s.result is not None]
    failed = [s.item.id for s in judged if s.result == "Fail"]
    counts = {r: sum(s.result == r for s in judged) for r in ("Pass", "Fail", "N/A", "Not checked")}
    verdict.append(rf"\textbf{{Audit}} (rubric {escape(rubric_version)}, Chapter~\ref{{ch:audit}}): of its {len(scored)} rows for this test, our tools "
                   rf"judge {len(judged)}: {counts['Pass']} pass, {counts['Fail']} fail" + (f" ({escape(', '.join(failed))})" if failed else "")
                   + rf", {counts['N/A']} do not apply and {counts['Not checked']} are not checked yet; the auditor judges the other {len(scored) - len(judged)}.")
    test_data = card["Test data"].strip()
    verdict.append(r"\textbf{Not validated:} " + escape("no test data yet." if test_data.lower() in ("", "none") else f"test data {test_data}."))
    facts = [(escape(label), escape(value)) for label, value in card.items() if label not in ("Coupon", "Test")]
    return "\n".join([
        r"\begin{titlepage}", r"\sffamily",
        r"{\color{accent}\bfseries\small ANISOTROPY \textperiodcentered{} COUPON REPORT}\par", r"\vspace*{1.6cm}",
        rf"{{\fontsize{{26}}{{32}}\selectfont\bfseries\color{{ink}} {escape(card['Coupon'])}}}\par", r"\vspace{0.3cm}",
        rf"{{\Large\bfseries\color{{ink}} {escape(card['Test'].capitalize())} coupon}}\par", r"\vspace{0.4cm}",
        r"{\large\color{muted} What was solved, the physics our engine uses, how the part is built in our engine and in \mbox{Abaqus/CAE}, "
        r"our results, and how they compare with other solvers}\par", r"\vspace{1cm}",
        # a label wraps at its spaces and never hyphenates ("Strain measurement", not "measure-ment")
        r"{\small\begin{tabular}{@{}>{\raggedright\arraybackslash\hyphenpenalty=10000\exhyphenpenalty=10000}p{3.1cm}p{\dimexpr\linewidth-3.6cm}@{}}",
        *[rf"{label} & {value} \\[0.3ex]" for label, value in facts], r"\end{tabular}}\par",
        r"\vfill", r"\verdict{\raggedright " + " ".join(verdict) + r"}\par", r"\vspace{0.6cm}",  # each its own paragraph: no space inside a line
        rf"{{\small\raggedright\color{{muted}} Built {manual.build_date()} by Anisotropy (version {fea_version}, build "
        rf"{escape(documents.git_commit())}). Every number is computed while the document is built, from the coupon's inputs (the values our "
        r"model is generated from, Chapter 3), its decks, our record of the CalculiX run" + (" and, for the team's values, their exports"
                                                                                            if c is not None else "") + r", except in "
        r"the readings of Chapter 7, which are ours, "
        r"written by hand, and say where their numbers come from.\par}",
        r"\end{titlepage}",
    ])


# --------------------------------------------------------------------------------------------- the package

def cae_script(spec) -> str | None:
    """The script that builds the coupon in Abaqus/CAE as a native model (ADR-0094), or None for a coupon it does not draw: only the
    unnotched tension coupon on a structured mesh is tried, so no other mesher is started for it."""
    if spec.kind != "unnotched_tension" or spec.mesh.mesher != "structured":
        return None
    try:
        return write_cae_script(build_model(spec))
    except CaeScriptError:
        return None


def package_contents(src: Sources, spec, package: Path, readme: bool = False) -> list[tuple[str, str]]:
    """The package of a coupon the team has not built, in the same numbered folders as one with a team model (ADR-0043 amendment 2),
    without 1-team-model/. With `readme`, the list as README.txt prints it below its steps, so a row may point to "step 1 above"; the PDF's
    appendix gives the command itself, and names the README's step only when the README has the steps (`every_layer`)."""
    c = src.coupon
    run = ("step 1 above" if readme else job_command(c) + " (README.txt, step 1)") if every_layer(spec) else job_command(c)
    out = [("README.txt", "this list, as plain text"), (f"{c}.pdf", "the coupon document"),
           (f"{package.name}-audit.xlsx", "the audit form: our tools' results locked; the auditor's results, observations and verdict to fill in"),
           (f"2-our-model/abaqus/{c}-abaqus.inp", "our deck, for Abaqus: run it as a job, " + run),
           *([(f"2-our-model/abaqus/{c}-build.py", "builds the same coupon in Abaqus/CAE as a model you can edit, with its partitions, layup, grips, "
                                                   "seeds and output requests: File, Run Script (this click path is not checked by us), or from a "
                                                   f"terminal, abaqus cae noGUI={c}-build.py -- save={c}.cae")] if cae_script(spec) is not None else []),
           (f"2-our-model/calculix/{paths.deck_path(src.twin, 'ccx').name}", "the CalculiX twin, with the grips as direct constraints. PrePoMax: File, "
                                                                            "Import, then run it"),
           (f"2-our-model/calculix/{paths.deck_path(src.twin, 'abaqus').name}", "the same twin in Abaqus format: what our engine solved for the "
                                                                               "comparison with CalculiX (Chapter 6); not the deck to build from")]
    if material_file(spec) is not None:
        out.append(material_file(spec))
    out.append(("4-results/ours-all-plies.csv", "our S11, S22 and S12 in each ply's material axes, and Mises, for every ply of every element"))
    if every_layer(spec):
        out += [("4-results/ours-every-output.csv", "every output Abaqus shows, ours: per element and ply, S11, S22, S12, Mises, Tresca, the "
                                                    "pressure, the three principal stresses, E11, E22, E12, and the zone; the columns of "
                                                    "abaqus_every_output.py's file"),
                ("4-results/ours-every-output.json", "what the comparison reads beside it: the zones, our reaction at the top grip, the "
                                                     "acceptance limits"),
                (f"{VERIFY}/abaqus_every_output.py", "reads your job's .odb: every element and ply, the same columns, and the reactions "
                                                     "(abaqus python; uses abaqus_extract_fields.py beside it)"),
                (f"{VERIFY}/abaqus_extract_fields.py", "its helpers"),
                (f"{VERIFY}/compare_every_output.py", "puts your values beside ours by zone and gives the verdict (abaqus python, or any "
                                                      "Python 3)")]
    return out


# the scripts the team's engineers run on their own Abaqus job (ADR-0089 amendment 3); fea/tools holds the same files
VERIFY = "5-verify"
VERIFY_TOOLS = ("abaqus_every_output.py", "abaqus_extract_fields.py", "compare_every_output.py")


def every_layer(spec) -> bool:
    """Whether the coupon's deck asks Abaqus for every ply's middle (the tension coupon's, ADR-0089): the package then carries every
    output of ours and the scripts that compare the team's run with it."""
    return bool(spec.output.abaqus.every_layer)


RESULTS_FOLDER = "results"  # where the verify steps write the team's files, inside the package folder


def job_command(c: str) -> str:
    """The command that runs our deck as an Abaqus job named for the coupon, from the package folder."""
    return f"abaqus job={c} input=2-our-model/abaqus/{c}-abaqus.inp interactive"


def verify_commands(c: str) -> tuple[str, str, str]:
    """The three commands of the verify steps, complete, as they are pasted in the package folder: run the job, read its ODB, compare."""
    return (job_command(c),
            f"abaqus python {VERIFY}/abaqus_every_output.py {c}.odb --out {RESULTS_FOLDER}",
            f"abaqus python {VERIFY}/compare_every_output.py 4-results/ours-every-output.csv {RESULTS_FOLDER}/{c}-every-output.csv "
            f"--out {RESULTS_FOLDER}/{c}-comparison.csv")


def verify_lines(c: str, script: bool = False, failure: bool = True) -> list[str]:
    """The README's steps for the engineer who verifies the coupon: run, read the ODB, compare, send back. Every command is complete, so
    it is pasted as it is, from the package folder. With `script`, the line naming the script that builds the model in Abaqus/CAE
    (ADR-0094). With `failure` (the deck's material has *Fail Stress), a paragraph for row C7: the deck as written asks for no failure
    indices, so it says where to add them before the job and where to read them after it."""
    run, read, compare = verify_commands(c)
    abaqus = chapter_number("ch:abaqus")
    lines = ["How to verify every output (Abaqus 2024 or later: its Python 3 runs the scripts), from this folder:",
             f"1. {run}",
             f"   runs our deck as the job {c}. To build the coupon in Abaqus/CAE by Chapter {abaqus} of the PDF instead, name its job {c}:",
             "   S4 elements (Reduced integration unticked), the same partitions and seeds, and S and E at the middle of every ply.",
             *([f"   2-our-model/abaqus/{c}-build.py builds that model for you (File, Run Script), with a job ready to submit."] if script else []),
             f"2. {read}",
             f"   writes {RESULTS_FOLDER}/{c}-every-output.csv (every element and ply) and {RESULTS_FOLDER}/{c}-every-output-RF.csv (the reactions).",
             f"3. {compare}",
             "   prints the comparison by zone and the verdict; the CSV holds every value, yours beside ours.",
             "4. Put back in the folder you received this package in: your job's .inp, the two CSVs of step 2, the printout of step 3 and its CSV,",
             "   and the audit form filled in. What does not agree is what we fix."]
    if failure:
        lines += ["For the audit's first-ply-failure row (C7): the deck as written asks for no failure indices. Before step 1, add CFAILURE to the",
                  f"last data line of the *Element Output in 2-our-model/abaqus/{c}-abaqus.inp, so that it reads S, E, SF, SE, CFAILURE; in",
                  f"Abaqus/CAE, add it to the field output request instead (Chapter {abaqus}, Job and outputs). After the job, read TSAIH and MSTRS",
                  "in Visualization at the element and ply that row C7 names."]
    return lines + [""]


def fill(folder: Path, src: Sources, spec, text: str, card: dict[str, str], c, deck, solution, attempt: str | None) -> None:
    """Every file of the package except the PDF, compiled into it afterwards, and the audit form. `attempt` is the attempt the package
    delivers."""
    if c is not None:
        c.attempt = attempt
        team.fill_share(c, folder)  # the team's deck, our model, the material, the side-by-side files and the README
        return
    lib = library_material(spec.material.library, spec.material.dataset) if spec.material.library else None
    for sub in ("2-our-model/abaqus", "2-our-model/calculix", "3-material", "4-results"):
        (folder / sub).mkdir(parents=True)
    (folder / "2-our-model/abaqus" / f"{src.coupon}-abaqus.inp").write_text(text, encoding="utf-8", newline="\n")
    script = cae_script(spec)
    if script is not None:
        (folder / "2-our-model/abaqus" / f"{src.coupon}-build.py").write_text(script, encoding="utf-8", newline="\n")
    shutil.copy2(paths.deck_path(src.twin, "ccx"), folder / "2-our-model/calculix")
    shutil.copy2(paths.deck_path(src.twin, "abaqus"), folder / "2-our-model/calculix")
    deck_units = deck_units_of(spec.units)  # the files of the package are in the deck's system, as the decks are (ADR-0061)
    if material_file(spec) is not None:
        team.write_material_csv(folder / material_file(spec)[0], lib, spec_material(spec), deck_units)
    team.write_all_plies(folder / "4-results" / "ours-all-plies.csv", solution, deck, deck_units)
    if every_layer(spec):
        write_every_output(folder / "4-results" / "ours-every-output.csv", folder / "4-results" / "ours-every-output.json", spec, solution,
                           deck_units, src.coupon, spec.output.abaqus.element, fea_version)
        (folder / VERIFY).mkdir()
        for name in VERIFY_TOOLS:
            shutil.copy2(paths.FEA / "tools" / name, folder / VERIFY / name)
    contents = package_contents(src, spec, folder, readme=True)
    width = max(len(path) for path, _ in contents)
    lines = [team.README_MARK, f"{card['Coupon']}, {card['Test']}: our model and its document", "",
             *[f"{label + ':':14} {value}" for label, value in card.items()], "",
             f"Attempt:       {attempt or 'none named'} (our attempt this package delivers)",
             f"Built {manual.build_date()} by Anisotropy (version {fea_version}, build {documents.git_commit()}).",
             f"Start with the PDF. Numbers in the files are in {units_words(deck_units)}"
             + (f"; the PDF states the coupon in {units_words(spec.units)}, as the team did." if deck_units != spec.units else "."),
             "There is no 1-team-model folder: the team has not built this coupon yet.", "",
             *(verify_lines(src.coupon, script is not None, failure=any(m.fail_stress for m in deck.materials.values())) if every_layer(spec) else []),
             *[f"{path.ljust(width)}  {what}" for path, what in contents]]
    (folder / "README.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------------------------- the document

def build_document(src: Sources, pdf: bool, theory: bool, full_tables: bool = False, write_summary: bool = True,
                   attempt: str | None = None, study: dict | None = None) -> tuple[Path, Path]:
    """The coupon document (its PDF when Tectonic is installed and `pdf` is set, else the LaTeX) and the package folder; with
    `write_summary`, the team comparison's figures for the case page too (beside the model, so off for a scratch build). `attempt` is
    the attempt the package delivers, as `tools/run_coupon.py` names the run that built it; without it, the case page's accepted one.
    `study` is the mesh convergence study that run made of this spec, printed as it is (ADR-0064 amendment 1); without it, solved here."""
    spec = load_spec(src.spec)
    card = dict(coupon_card(spec))
    if not card:
        raise SystemExit(f"{documents.rel(src.spec)} has no [coupon] table: a coupon document names its coupon (ADR-0038)")
    units = spec.units  # the coupon's own: the problem, the results and the cover are read in it (ADR-0061)
    deck_units = deck_units_of(units)  # the decks, the record, the verification, the audit and the package files are in the deck's system
    text = write_abaqus(build_model(spec))
    committed = paths.deck_path(src.spec, "abaqus")
    if committed.is_file() and committed.read_text(encoding="utf-8").replace("\r\n", "\n") != text:
        raise SystemExit(f"{documents.rel(committed)} is not what the generator writes from {src.spec.name} today; run fea/tools/regenerate_decks.py first")
    deck_file = committed if committed.is_file() else src.latex / f"{src.spec.stem}-abaqus.inp"
    deck = to_si(parse_deck(text, source_path=deck_file.name), deck_units)
    solution = solve_deck(deck)
    if src.record is not None:
        record = load_record(src.record)
        rows, problems = comparison_rows(record)
        summaries = summarize(rows)
        rec_deck, rec_solution = solve_record(record)
    else:  # CalculiX did not finish on this attempt (ADR-0064 amendment 4): the twin's kernel deck alone, for the hand check beside it
        record, rows, problems, summaries = None, [], [], []
        rec_deck = read_deck(paths.deck_path(src.twin, "abaqus"), deck_units)
        rec_solution = solve_deck(rec_deck)
    c = team.Comparison(src.manifest) if src.manifest is not None else None
    if c is not None and c.spec_path != src.spec.resolve():
        raise SystemExit(f"{documents.rel(src.manifest)}: ours.spec must be the coupon's spec {documents.rel(src.spec)}")
    if c is not None and record is None:
        raise SystemExit(f"{src.coupon}: the team comparison sets the team's model beside CalculiX's, which did not finish on this attempt")

    out_dir = src.latex  # the LaTeX and its figures; what goes to the team is the package folder in documents/ (ADR-0043)
    figures = out_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    if not committed.is_file():
        deck_file.write_text(text, encoding="utf-8", newline="\n")  # a spec without a committed deck (a fixture): the guide reads this copy
        committed = deck_file
    package = team.package_folder(src.documents, src.coupon)
    if c is not None:
        c.package = package
    map_drawn = False
    if record is not None:
        documents.difference_figure(rows, figures / "differences.png")
        map_drawn = documents.element_map(rows, summaries, element_centroids(rec_solution, deck_units), rec_solution, deck_units, figures / "element-map.png")
    study = study if study is not None else convergence_study(spec)  # once: the results, the cover and the verification chapter cite the same study (ADR-0068)
    results, summary = results_chapter(spec, deck, solution, units, figures, calculix_method(src, record, rows, units), study)
    abaqus = abaqus_chapter(src, spec, deck, solution, deck_units, committed, c, figures)

    # the audit (ADR-0043): our tools score the rubric; the chapter and the form show the same rows
    rubric = load_rubric()
    attempt = attempt or accepted_attempt(src)
    b1 = next(item for item in rubric.items if item.id == "B1").tolerance.length_m  # the rebuilt deck is held to the model match's tolerance
    rebuilt = audit.compare_rebuilt(audit.rebuilt_deck(src.team_files), deck, deck_units, b1)
    commit = documents.git_commit()
    lib = (f"{spec.material.library}, dataset {spec.material.dataset}" if spec.material.library
           else spec_material(spec).source if spec.material.source else None)  # the audit's B6 row states it
    fpf = summary.get("fpf")  # criterion, factor of the applied loading, ply, angle
    evidence = audit.gather(test_code=TEST_CODES[spec.kind][0], units=deck_units, card=coupon_card(spec), deck=deck, solution=solution, material=lib,
                            guide=audit.guide_counts(abaqus, rebuild.tag), c=c, fpf=fpf, rebuilt=rebuilt, fpf_others=summary.get("fpf_others", ()),
                            fpf_notes=summary.get("fpf_notes", ()), every_output=every_layer(spec), fpf_basis=summary.get("fpf_basis"),
                            build_chapter=chapter_number("ch:abaqus"), peaks_chapter=chapter_number("ch:verification"))
    scored = score(rubric, evidence)
    audited = audit.audited(card=card, package=package.name, attempt=attempt)
    compared = audit.files_compared(c=c, our_deck=f"2-our-model/abaqus/{c.spec_path.stem if c is not None else src.coupon}-abaqus.inp",
                                    physics=tuple((s.item.check, "the auditor judges" if s.result is None else "not built yet" if s.result == "Not checked"
                                                   else "our tools judge") for s in scored if s.item.section == "D"),
                                    every_output=every_layer(spec), job=job_command(src.coupon))
    build_record = audit.build_record(team_deck=c.team_deck_path.name if c is not None else None, team_sha256=evidence.team_deck_sha256,
                                      fea_version=fea_version, commit=commit, run_by=operator(), built=manual.build_date())
    form = f"{package.name}-audit.xlsx"

    physics_text, labelled = physics_chapter(theory, spec, deck, solution, rec_deck, rec_solution, record, rows, deck_units,
                                             TEST_CODES[spec.kind][0], summary)
    headline = f"{card['Coupon']}, {card['Test']}"
    parts = [
        r"\documentclass[11pt,letterpaper,oneside]{report}", without_comments(documents.PREAMBLE), CHAPTER_STYLE,
        rf"\hypersetup{{pdftitle={{{escape(headline)}: coupon report}}}}",
        r"\pagestyle{fancy}\fancyhf{}\renewcommand{\headrulewidth}{0pt}",
        rf"\fancyhead[L]{{\sffamily\footnotesize\color{{muted}}Anisotropy \textperiodcentered{{}} Coupon report \textperiodcentered{{}} {escape(headline)}}}",
        r"\fancyhead[R]{\sffamily\footnotesize\color{muted}\thepage}",
        r"\fancyfoot[C]{\sffamily\scriptsize\color{muted}" + ("Compared with CalculiX at the probes of Chapter 6" if record is not None
                                                                else "Not compared with a second solver on this attempt (Chapter 6)") + r"; not validated against a coupon test.}",
        r"\fancypagestyle{plain}{\fancyhf{}\fancyfoot[C]{\sffamily\scriptsize\color{muted}\thepage}\renewcommand{\headrulewidth}{0pt}}",
        r"\begin{document}",
        title_page(card, record, rows, summary, c, units, scored, rubric.version, probe_names(src), study, src.not_run),
        r"\tableofcontents",
        chapter("ch:problem"), problem_chapter(spec, card, c, units, figures, src.spec, tension_choices(src.team_files)),
        chapter("ch:physics"), physics_text,
        chapter("ch:engine"), engine_chapter(src, spec, deck, deck_units, committed),
        chapter("ch:abaqus"), abaqus,
        chapter("ch:results"), results,
        chapter("ch:verification"),
        open_verification_chapter(src, deck_units, spec, study) if record is None else
        verification_chapter(src, deck, solution, record, rows, problems, summaries, deck_units, map_drawn, full_tables, c, figures,
                             from_si(summary["reaction_N"], "force", deck_units) if "reaction_N" in summary else None, spec, study),
        chapter("ch:reading"), reading_chapter(src, card, c),
        chapter("ch:audit"), audit.chapter(rubric, scored, audited + compared, form, deck_units, escape, code, team.table, documents.kv_table,
                                           team_built=c is not None, every_output=every_layer(spec), job=job_command(src.coupon)),
        r"\appendix",
        *([] if record is None else [  # no record: nothing was mapped or judged (ADR-0064 amendment 4)
            r"\chapter{How the CalculiX numbers were mapped and judged}\label{sec:method}",
            documents.method_section(record, listings=False).replace(r"\subsection{", r"\section{"),  # sections of the appendix chapter, A.1, A.2
            r"\chapter{The CalculiX record}\label{app:record}", record_appendix(record, rows, package_name, src.record)]),
        r"\chapter{The files in the package}\label{sec:files}", files_appendix(src, spec, c, package),
    ]
    if documents.truncated(rows, full_tables) and (full_tables or len(rows) <= documents.FULL_TABLE_LIMIT):
        parts += [r"\chapter{The full CalculiX comparison table}", documents.comparison_table(rows, deck_units)]
    parts.append(r"\end{document}")
    tex = out_dir / f"{src.coupon}.tex"
    tex_text = for_the_team("\n\n".join(parts), labelled) + "\n"
    tex.write_text(tex_text, encoding="utf-8")
    named = our_code_named(tex_text.split(r"\begin{document}", 1)[1], package_scripts(src, spec))
    if named:  # a reading note or a team file written by hand can name one; the generated text never does (fea/tests/test_coupon_document.py)
        print(f"{src.coupon}: WARNING, the document names code or files of ours, which its reader must not see: {', '.join(named)}")
    if manual.UNMAPPED:
        print("Characters without a LaTeX mapping (check how they render):", " ".join(sorted(manual.UNMAPPED)))
    print(f"{src.coupon}: LaTeX written to {tex}")

    def fill_package(folder: Path) -> None:
        fill(folder, src, spec, text, card, c, deck, solution, attempt)
        write_form(folder / form, rubric, scored, audited, deck_units, tables=form_tables(rubric, evidence, scored), files=compared, record=build_record)

    team.write_package(package, fill_package)
    result = None
    if pdf:
        compiler = manual.tectonic()
        if compiler is None:
            print("Tectonic not found; no PDF.")
        else:
            subprocess.run([compiler, "--outdir", str(package), str(tex)], check=True)  # the one PDF, straight into the package
            result = package / f"{src.coupon}.pdf"
            print(f"{src.coupon}: document written to {result}")
    print(f"{src.coupon}: package written to {package}")
    if c is not None and write_summary:
        print(f"{src.coupon}: team comparison figures written to {team.write_team_summary(c)}")
    return (tex if result is None else result), package


# What a reader of a coupon document must never see (ADR-0112): a listing of code, a path of our repository, the name of one of our packages
# or of a file of ours (a spec, a record, a script of our tools), a command of ours. The package's Abaqus files are the reader's own and
# are allowed by name (`allowed`).
LISTING = re.compile(r"\\begin\{(?:enginecode|lstlisting)\}|\\codefrom\{|\\filefrom\{")
OUR_NAMES = re.compile(r"anisotropy[_-](?:fea|engine)|(?<![\w-])(?:docs|fea|engine|lib|api|scripts|tools|\.local)/[\w./-]*|"
                       r"(?<![\w/-])[\w./-]+\.(?:py|toml|md)\b|\buv run\b|\bpytest\b")


def our_code_named(text: str, allowed: tuple[str, ...] = ()) -> list[str]:
    """Every listing of code, path of our repository and name of a file or package of ours in a coupon document's LaTeX or README, outside
    the names in `allowed` (the Abaqus scripts the package carries): [] for a document fit to go to its reader."""
    plain = text.replace(r"\allowbreak{}", "").replace(r"\_", "_").replace(r"\-", "")
    found = [m.group(0) for m in LISTING.finditer(plain)]
    found += [m.group(0) for m in OUR_NAMES.finditer(plain) if not any(m.group(0).endswith(name) for name in allowed)]
    return list(dict.fromkeys(found))


def package_scripts(src: Sources, spec) -> tuple[str, ...]:
    """The scripts a package carries for the engineer to run in Abaqus, the reader's own and named freely: the build script, and the verify
    scripts, which the audit's rubric names in every package."""
    return ((f"{src.coupon}-build.py",) if cae_script(spec) is not None else ()) + VERIFY_TOOLS


VERBATIM = re.compile(r"(\\begin\{(plainfile|enginecode|lstlisting)\}.*?\\end\{\2\})", re.S)
ENGINE_PRINTED = ("1", "2", "3", "4", "5")  # the engine theory's sections the physics chapter prints, each labelled sec:engine-<number>
# the engine theory's section titles, lower case, by number: "laminate stiffness" is "3" (engine/docs/theory.md, "## 3. Laminate stiffness")
ENGINE_TITLES = {m[2].strip().lower(): m[1] for m in re.finditer(r"^## (\d+)\. ([^(`\n]+)", (ROOT / "engine/docs/theory.md").read_text(encoding="utf-8"), re.M)
                 if m[1] in ENGINE_PRINTED}
# a pointer to the engine's theory, by number ("engine theory, Sections 3 and 4", as our own text writes it) or by title ("engine theory,
# laminate stiffness", as fea/docs/theory.md writes it, since every document numbers the engine's sections its own way)
ENGINE_SECTION = re.compile(r"engine theory, (?:Sections? (\d)(?: and (\d))?|(" + "|".join(sorted(map(re.escape, ENGINE_TITLES), key=len, reverse=True))
                            + r")\b)")
DECISION = re.compile(r"\s*\((?:[^()]*?[;,]\s*)?(?:see )?ADR-\d{4}[^()]*\)|,? as in ADR-\d{4}")


def for_the_team(tex: str, labelled: set[str] | None = None) -> str:
    """The prose the team reads, outside the verbatim blocks (the Abaqus keyword boxes): a pointer to the engine's theory, by number or by
    title, becomes a reference to the step of the hand calculation that works it (`labelled`, the labels Chapter 2 set; None when every
    one is there), or to Chapter 2 when this coupon's hand calculation stops before it; and the numbers of our decision records go, since
    the team does not have them."""
    def ref(number: str) -> str:
        label = f"sec:engine-{number}"
        return rf"\ref{{{label}}}" if labelled is None or label in labelled else ""

    def section(m: re.Match) -> str:
        numbers = [ENGINE_TITLES[m.group(3)]] if m.group(3) else [n for n in (m.group(1), m.group(2)) if n]
        refs = [ref(n) for n in numbers]
        if not all(refs):
            return r"Chapter~\ref{ch:physics}"
        if len(refs) == 2:
            return rf"Sections~{refs[0]} and~{refs[1]}"
        return rf"Section~{refs[0]}"

    def prose(text: str) -> str:
        return DECISION.sub("", ENGINE_SECTION.sub(section, text))
    pieces = VERBATIM.split(tex)
    out, i = [], 0
    while i < len(pieces):
        out.append(prose(pieces[i]))
        if i + 1 < len(pieces):
            out.append(pieces[i + 1])  # the whole verbatim block, as it is
        i += 3
    return "".join(out)


def check(src: Sources) -> list[str]:
    """The regression check: build the coupon again in a scratch folder and compare what our tools find now with the newest audit
    form that came back. Returns the items our tools passed then and do not pass now."""
    forms = sorted(src.team_files.glob("*/*-audit.xlsx")) if src.team_files.is_dir() else []
    if not forms:
        print(f"{src.coupon}: no audit form has come back, so there is nothing to compare with")
        return []
    baseline = read_form(forms[-1])
    before = {row.id: row.result for row in baseline.rows if row.judged_by == "our tools"}
    with tempfile.TemporaryDirectory() as scratch:
        scratch = Path(scratch)
        _, package = build_document(dataclasses.replace(src, documents=scratch / paths.DOCUMENTS, latex=scratch / paths.LATEX), pdf=False,
                                    theory=False, write_summary=False)
        now = our_results(package / f"{package.name}-audit.xlsx")
    lost = regressions(before, now)
    passed = [item for item, result in before.items() if result == "Pass"]
    if lost:
        print(f"{src.coupon}: REGRESSION against the audit of {baseline.date} ({forms[-1].parent.name}): "
              + "; ".join(f"{item} passed, now {now[item]}" for item in lost))
    else:
        print(f"{src.coupon}: the {len(passed)} rows our tools passed in the audit of {baseline.date} still pass")
    return lost


def accepted_attempt(src: Sources) -> str | None:
    """The attempt the package delivers: the case page's accepted attempt, or None when the model folder has no case page."""
    try:
        return read_case(paths.MODELS / src.coupon).accepted
    except (OSError, ValueError):  # no README.md; CasePageError is a ValueError
        return None


BUILT_BY = "Anisotropy engineering"  # who builds a package, as a role: documents name roles and platforms, never a person (ADR-0042)

# The document's chapters in order, by label: the one list the document is built from and the audit form's references are read from
# (row C4 names the chapter that builds the deck in Abaqus/CAE), so the two cannot drift apart.
CHAPTERS = (("ch:problem", "The problem"), ("ch:physics", "The physics: how our engine solves it"), ("ch:engine", "Building the part in our engine"),
            ("ch:abaqus", "Building the part in Abaqus/CAE"), ("ch:results", "Results from our engine"),
            ("ch:verification", "Verification against other solvers"), ("ch:reading", "What this shows and what it does not"),
            ("ch:audit", "The audit"))


def chapter_number(label: str) -> int:
    """The chapter's number in the document, from CHAPTERS."""
    return [name for name, _ in CHAPTERS].index(label) + 1


def chapter(label: str) -> str:
    """The chapter's heading with its label, from CHAPTERS."""
    return rf"\chapter{{{dict(CHAPTERS)[label]}}}\label{{{label}}}"


def operator() -> str:
    """Who built the package, as the form's Record sheet states it: a role, not the git user of this checkout, since the form travels."""
    return BUILT_BY

def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # it prints characters from the library's text, which cp1252 pipes cannot encode
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("coupons", nargs="*", help="coupon folders under .local/fea/")
    parser.add_argument("--all", action="store_true", help="every coupon model under .local/fea/")
    parser.add_argument("--root", type=Path, default=paths.LOCAL, help="the folder holding one folder per coupon (default .local/fea)")
    parser.add_argument("--no-pdf", action="store_true", help="write the LaTeX and the package without its PDF")
    parser.add_argument("--no-theory", action="store_true", help="leave out the physics of the finite element model in Chapter 2 (the hand calculation stays)")
    parser.add_argument("--full-tables", action="store_true", help="print every compared CalculiX number")
    parser.add_argument("--check", action="store_true", help="build nothing: compare our tools' results now with each coupon's newest returned "
                        "audit, and fail when a row they passed no longer passes (run before merging an engine change)")
    args = parser.parse_args()
    found = [d.name for d in paths.model_dirs()]  # the models are local (ADR-0042); a machine without them has none
    if args.all == bool(args.coupons):
        raise SystemExit(f"name coupons or give --all, not both and not neither; the coupons are {found}")
    unknown = sorted(set(args.coupons) - set(found))
    if unknown:
        raise SystemExit(f"no coupon model for {unknown} in .local/fea/; the coupons are {found}")
    chosen = found if args.all else args.coupons
    if args.check:
        lost = [coupon for coupon in chosen if check(sources(coupon, args.root))]
        if lost:
            raise SystemExit(f"regression in {', '.join(lost)}: a row our tools passed in the last audit no longer passes")
        return
    for coupon in chosen:
        if args.all and not calculix_record(paths.MODELS / coupon).is_file():
            print(f"{coupon}: no CalculiX record yet, so no document; run the twin and tools/record_from_dat.py first (its case page says how)")
            continue
        build_document(sources(coupon, args.root), pdf=not args.no_pdf, theory=not args.no_theory, full_tables=args.full_tables)


if __name__ == "__main__":
    main()
