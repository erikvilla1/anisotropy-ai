"""What the API's coupon studio asks of the fea package, as one command per question (ADR-0051).

    uv run python tools/studio_tool.py check <values.json> --out <dir>     # checklist.json, and preview.json when the inputs build a model
    uv run python tools/studio_tool.py coupons                              # every coupon on this machine, as JSON on stdout
    uv run python tools/studio_tool.py values <coupon>                      # a coupon's rows, as the values JSON the studio edits
    uv run python tools/studio_tool.py live <values.json> --out <dir>       # check + our kernel, no mesh study or CalculiX: the edit-by-edit preview
    uv run python tools/studio_tool.py serve                                # `live` again and again, one JSON line per request: the API's warm worker
    uv run python tools/studio_tool.py fixtures <values.json> --out <dir>   # live + the mesh study: the files the browser tests read
    uv run python tools/studio_tool.py tow <values.json> --out <dir>        # a fibre tow record (ASTM D4018): tow.json, its checklist and result
    uv run python tools/studio_tool.py import <model.inp> --units mm-MPa --out <dir>   # a model brought in as an Abaqus deck: read, drawn and solved
    uv run python tools/studio_tool.py model <values.json> --program ansys --out <dir> # the model as a file for Abaqus or Ansys, no solve
    uv run python tools/studio_tool.py model <values.json> --program step --out <dir>  # the model's shape as a STEP file for a CAD program
    uv run python tools/studio_tool.py step <panel.step> --values <values.json> --out <dir>  # a flat panel read from a STEP file into a plate's size rows
    uv run python tools/studio_tool.py wing-shape <wing.json> --out <dir>   # a wing's shape built from its description, nothing meshed or written
    uv run python tools/studio_tool.py part-setup <request.json> --out <dir> # a part's setup checked against its part map (ADR-0168)
    uv run python tools/studio_tool.py part-reading <request.json> --out <dir> # a part's whole model read at once (ADR-0186)
    uv run python tools/studio_tool.py part-solve <request.json> --out <dir>  # a part's surfaces solved as the part flow does: part-result.json
    uv run python tools/studio_tool.py part-solve <request.json> --out <dir> --shell calculix  # the same mesh solved in CalculiX (ADR-0169)
    uv run python tools/studio_tool.py part-solve <request.json> --out <dir> --shell twin  # both on one mesh: our answer, twin.json
    uv run python tools/studio_tool.py place <fields.json> --place <JSON> --quantity <name>  # a stored result read at a place: JSON on stdout

`check` judges a values file the way `tools/run_coupon.py` will (`checks.setup_checklist`) and exits 0 whatever it finds: the
checklist says. `coupons` reads each coupon's spec and case page. `values` is the inverse of the form's reading
(`intake.values_of_spec`). `live` runs the checks and, when nothing blocks, our engine alone (ADR-0086): checklist.json, preview.json,
fields.json and explanation.json, with the answer (ADR-0085), and timings.json, each stage's seconds; no mesh study, no CalculiX, no attempt,
no document. `serve` is `live` kept warm (ADR-0086): it imports the package once, prints {"ready": true}, then reads one JSON request
per line on stdin, {"values": <path>, "out": <folder>}, and answers each with one line, {"state": ...} or {"error": ...}; anything else
it would print goes to stderr. `fixtures` is `live` and the mesh study a run adds (ADR-0068), on the public values given, so the browser
tests need neither CalculiX nor the API. --root moves the coupons'
folder (default .local/fea, or the environment's ANISOTROPY_COUPONS_ROOT): the API names a signed-in person's own folder with it, and
a request to `serve` may name one too, {"root": <folder>}, since one warm worker answers many people (ADR-0106). `tow` reads a fibre tow record, which is no coupon (ADR-0074), and writes its checklist and,
when nothing blocks, its result (`tow_test.tow_answer`); it exits 0 whatever it finds. `import` takes an Abaqus input deck the engineer
brought (ADR-0105) and the unit system it is written in, and writes import.json (the state, `refused`, `read` or `solved`, the reason
with its line, and what the reader took and skipped) and, for a deck that was taken, preview.json, and for one our kernel solved,
fields.json, summary.json and explanation.json, as `live` writes them; it exits 0 whatever it finds, and `serve` answers it too, for a
request {"deck": <path>, "units": <system>, "name": <the file's name>, "out": <folder>}. `model` writes the model the rows build as a
file another program reads (ADR-0129), `--program abaqus` (the input deck a run writes) or `ansys` (a Mechanical APDL input file):
checklist.json always, and, when nothing blocks but the full run's own tools, model.json (the state `written`, the file's name, its
program, units, size and SHA-256) and the file beside it; a model the program's writer refuses is `refused` with the reason. Nothing is
solved. `--program step` writes the model's shape instead (ADR-0146): each part one solid at its thickness in a STEP file, built by
Gmsh's OpenCASCADE from the model the check built, with the part table in model.json; a shape that cannot be drawn is `refused`, and
without Gmsh (the optional extra `mesh`) the state is `unavailable` and no file is written. `serve` answers it for a request
{"values": <path>, "out": <folder>, "model": <program>}. `step` is the way back in (ADR-0147): it reads a STEP file of one flat
rectangular panel, with no hole or one round hole at its centre, into the size rows of the plate whose values come with it, and writes
step.json: the state `read` with the sizes found, each as the row would hold it in the plate's own units, the layup's thickness beside
the file's, and the rows it would set; `refused` with what the file holds instead, or with the reason the plate's own check gives for
those sizes; `blocked` when the values are not a plate's; `unavailable` without Gmsh. Nothing is changed and nothing is kept: the page
applies the rows. It is asked for as a process of its own and never of `serve`, so a file that stops or stalls the geometry kernel
takes nothing else with it, and with `--limit-s` it ends itself after that time whatever becomes of its caller (`hold_to`). `wing-shape`
judges a wing's shape changed in CAD (ADR-0150): the engine reads the wing file (JSON, as the API holds it), the fea package builds its
parts in Gmsh's OpenCASCADE with no mesh and no file, and wing-shape.json says `built` (the part table, and what the finite element
check still needs, `waiting_on`), `refused` (the reason, the engine's or the shape's) or `unavailable` (no Gmsh here); `serve` answers
it for a request {"wing": <path>, "out": <folder>}. `part-setup` checks a part's setup against its part map (ADR-0168): the
request is JSON, {"part_map", "setup"} and optionally a layup design asked for on it, "design", which is read by the design's own
reader (ADR-0174), or a repair on one wall, "repair", read by the repair's own reader once the setup is ready (ADR-0176), and
part-setup.json says `ready` or `incomplete` with the check (`part_setup`) and the design or the repair read or refused, or
`refused` with the sentence that says why; like `part-map` it is asked for as a process of its own, with `--limit-s`, and never of
`serve`. `part-draw` draws a part stated in sizes (ADR-0206): the request is JSON, a description `anisotropy.drawn-part.v1`
(`drawn_part`) or `anisotropy.drawn-part.v2` (`part_recipe`, ADR-0213, answered with its `features` too), and part-drawn.json says `drawn`, with the description as read, the STEP file it was drawn as (base64, with its size
and SHA-256), and the part map and drawing `part-map` reads from that very file, so a drawn part is from then on a part read from a
file; `refused` with the sentence that says why; or `unavailable` without Gmsh. As `part-map`, a process of its own. `part-resize` draws a
v2 description again at other named sizes and carries its setup over (ADR-0213 amendment 2): part-resized.json says `drawn`, with
the new description, file, map, drawing and features, and the setup carried with `not_found`, what could not be; `refused`; or
`unavailable`; a process of its own too. `part-solve` solves a part's surfaces as the part flow does (ADR-0169) from a request {"step": <the STEP file's name, in the
request's own folder>, "part_map": <the map>, "setup": <the setup>}, and writes part-result.json: `solved` with the part-result,
`refused` with the reason, or `unavailable` without Gmsh or CalculiX; it is asked for as a process of its own, as `step` is. The part
flow answers from our own shell, a part with a hole from CalculiX's (`part_solve.answering_shell`, ADR-0182 amendment 4); `--shell
calculix` or `--shell ours` solves the same mesh on the one named. With `--shell twin` both solve one mesh: part-result.json is our
shell's answer with the twin check among its checks, as the job writes it, and twin.json holds the check and CalculiX's answer
(`part_shell.twin_check`, amendments 3 and 4). `place`
reads a stored result's fields file (a run's, as the job wrote it) at a place named in words (ADR-0181, `places.answer`) and prints
{"answers": [...]} or {"refused": reason}; nothing is solved again, and a file or place that cannot be read exits 1 with the reason.
Nothing here computes a result: the modules named do.
"""

from __future__ import annotations

import time

_STARTED = time.perf_counter()  # the imports below are most of a live solve's start-up (ADR-0086)

import argparse
import hashlib
import json
import math
import re
import signal
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from anisotropy_fea import enabled, paths
from anisotropy_fea.abaqus_reader import read_deck
from anisotropy_fea.case_pages import CasePageError, read_case
from anisotropy_fea.checks import ITEMS, SHAPE_LISTS, Checklist, CheckItem, plate_shape, setup_checklist, shape_checklist
from anisotropy_fea.convergence import convergence_study
from anisotropy_fea.explain import explanation
from anisotropy_fea.fields import field_data
from anisotropy_fea.imported import import_model
from anisotropy_fea.femodel import laminate_section
from anisotropy_fea.forms import text_of
from anisotropy_fea.intake import FIELDS, IntakeError, read_input, values_of_spec
from anisotropy_fea.kernel import solve_deck
from anisotropy_fea.mesh import KernelError
from anisotropy_fea.places import answer as place_answer, read_fields
from anisotropy_fea.preview import preview_data, shape_data
from anisotropy_fea.spec import PLATE_KINDS, TEST_CODES, SpecError, layup_text, load_spec
from anisotropy_fea.test_quantities import method_inputs
from anisotropy_fea.tow_test import tow_answer
from anisotropy_fea.units import UNIT_LABEL, deck_units_of
from anisotropy_fea.write_abaqus import write_abaqus, write_abaqus_download
from anisotropy_fea.write_ansys import AnsysWriterError, write_ansys

IMPORT_SECONDS = time.perf_counter() - _STARTED
# The full run's own tools: CalculiX, which checks our result, and the document builder. Our kernel needs neither, so a live solve goes
# ahead without them; the checklist still says so, and the full run stays blocked until they are installed (ADR-0086).
RUN_ONLY = ("solver", "document")
# The programs a model is written for on request (ADR-0129): the writer and how the file's name ends.
# The Abaqus file says first how Abaqus/CAE opens it (ADR-0129 amendment 5); the rest is the deck a run writes.
MODEL_PROGRAMS = {"abaqus": (write_abaqus_download, "-abaqus.inp"), "ansys": (write_ansys, "-ansys.cdb")}
# The model's shape for a CAD program (ADR-0146): no writer of text, the solids are built by Gmsh's OpenCASCADE (`coupon_shape`).
STEP = "step"
MODEL_FILES = (*MODEL_PROGRAMS, STEP)
# The rows a STEP file of a flat panel sets on a plate (ADR-0147): its size. The thickness is the layup's and is no row.
STEP_ROWS = ("length", "width", "hole_diameter")
PLATE_TEST = TEST_CODES[PLATE_KINDS[0]][1]


def write_json(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return path


def write_compact(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    return path


def serve(root: Path) -> None:
    """`live` kept warm for the API (ADR-0086): one JSON request per line on stdin, one JSON answer per line on stdout, until stdin closes.
    A request that fails is answered with its error and the worker stays; everything `live` prints goes to stderr, so stdout carries the
    answers alone. A request's own `root` is the coupons' folder for that request alone (ADR-0106); without one, this worker's. A request
    with `"check": true` is the setup check alone, as the `check` command answers it (ADR-0148); one with `"wing"` is a wing's shape, as
    `wing-shape` answers it (ADR-0150); one with `"coupons": true` or `"reopen": <coupon>` is the list or a coupon's rows, as the
    `coupons` and `values` commands print them, written to `coupons.json` or `values.json` in its folder (ADR-0056 amendment 20)."""
    answers = sys.stdout
    sys.stdout = sys.stderr
    print(json.dumps({"ready": True, "imports": IMPORT_SECONDS}), file=answers, flush=True)
    for line in sys.stdin:
        if not line.strip():
            continue
        started = time.perf_counter()
        try:
            request = json.loads(line)
            if "deck" in request:  # a model brought in as a deck (ADR-0105): no rows, no coupon folder
                answer = {"state": imported(Path(request["deck"]), request["units"], Path(request["out"]), request.get("name"), started=started)}
                print(json.dumps(answer), file=answers, flush=True)
                continue
            if "wing" in request:  # a wing's shape changed in CAD (ADR-0150): built, nothing meshed or written; no rows, no coupon folder
                print(json.dumps({"state": wing_shape(Path(request["wing"]), Path(request["out"]))}), file=answers, flush=True)
                continue
            if request.get("coupons") is True:
                write_compact(Path(request["out"]) / "coupons.json", coupons(request_root(request, root)))
                print(json.dumps({"state": "listed"}), file=answers, flush=True)
                continue
            with enabled.every_test(request.get("every") is True):  # a founder's request (ADR-0089 amendment 5); the next is judged anew
                if "reopen" in request:
                    answer = {"state": reopened(request["reopen"], Path(request["out"]), request_root(request, root))}
                elif "model" in request:  # the model as a file for another program (ADR-0129): nothing is solved
                    answer = {"state": model_file(Path(request["values"]), request["model"], Path(request["out"]), request_root(request, root))}
                elif request.get("check") is True:  # a shape changed in CAD, judged by the setup check alone (ADR-0148): nothing is solved
                    answer = {"state": check(Path(request["values"]), Path(request["out"]), request_root(request, root))}
                else:
                    answer = {"state": live(Path(request["values"]), Path(request["out"]), request_root(request, root), started=started)}
        except Exception as exc:  # the worker outlives a bad request: the API reads the error and asks again
            answer = {"error": f"{type(exc).__name__}: {exc}".splitlines()[0]}
        print(json.dumps(answer), file=answers, flush=True)


def request_root(request: dict, root: Path) -> Path:
    """The coupons' folder one request to `serve` names, or the worker's; one that is not an absolute path is refused."""
    given = request.get("root")
    if given is None:
        return root
    if not isinstance(given, str) or not Path(given).is_absolute():
        raise ValueError(f"a request's root is an absolute path; got {given!r}")
    return Path(given)


def unreadable(path: Path, message: str) -> Checklist:
    """A checklist for a file the reader refused: every item pending but the first, which carries the reason."""
    items = tuple(CheckItem(item_id, label, "fail" if item_id == "identity" else "pending", message if item_id == "identity" else "")
                  for item_id, label in ITEMS)
    return Checklist(items, None, False, 0, "blocked", (message,))


def check(values_path: Path, out: Path, root: Path) -> str:
    """The setup check of a values file: checklist.json and preview.json, nothing solved. Returns the checklist's state."""
    try:
        form = read_input(values_path)
    except IntakeError as exc:
        checklist = unreadable(values_path, str(exc))
        write_json(out / "checklist.json", checklist.as_dict())
        print(f"blocked: {exc}")
        return "blocked"
    checklist, model, quality = setup_checklist(form, root)
    write_json(out / "checklist.json", checklist.as_dict())
    write_preview(out, form, root, model, quality)
    counts = {state: sum(item.state == state for item in checklist.items) for state in ("pass", "warn", "fail", "missing", "pending")}
    print(f"{checklist.state}: " + ", ".join(f"{n} {state}" for state, n in counts.items() if n) + (f"; {checklist.designation}" if checklist.designation else ""))
    return checklist.state


def write_preview(out: Path, form, root: Path, model, quality) -> None:
    """preview.json: the model the setup built, or, for a plate that states no support or no load yet, its shape alone, so that a
    region can be clicked before anything is held (ADR-0101 amendment 1). Nothing is written when neither can be built."""
    if model is not None:
        write_json(out / "preview.json", preview_data(model, quality))
        return
    shape = plate_shape(form, root)
    if shape is not None:
        write_json(out / "preview.json", shape_data(*shape))


def coupons(root: Path) -> list[dict]:
    folders = [d for d in sorted(root.iterdir()) if d.is_dir() and (d / paths.OURS / f"{d.name}.toml").is_file()] if root.is_dir() else []
    out = []
    for folder in folders:
        try:
            spec = load_spec(folder / paths.OURS / f"{folder.name}.toml")
        except (SpecError, ValueError) as exc:  # listed with why, never taking the list down with it
            out.append({"name": folder.name, "designation": folder.name, "kind": "unreadable", "test": "", "title": "", "layup": "", "status": None,
                        "accepted": None, "attempts": 0, "category": None, "problem": f"its spec no longer passes the checks: {str(exc).splitlines()[0]}"})
            continue
        entry = {"name": folder.name, "designation": spec.coupon.designation if spec.coupon else None, "kind": spec.kind, "test": TEST_CODES[spec.kind][1],
                 "title": spec.title, "layup": layup_text(spec), "status": None, "accepted": None, "attempts": 0, "category": None}
        try:
            case = read_case(folder)
            entry.update(status=case.status, accepted=case.accepted, attempts=case.attempts, category=case.category)
        except (CasePageError, OSError) as exc:
            entry["problem"] = str(exc)
        out.append(entry)
    return out


def values(name: str, root: Path) -> dict:
    spec_path = root / name / paths.OURS / f"{name}.toml"
    if not spec_path.is_file():
        raise IntakeError(f"{name}: no coupon of that name under {root} (no {paths.OURS}/{name}.toml)")
    try:
        spec = load_spec(spec_path)
    except (SpecError, ValueError) as exc:
        raise IntakeError(f"{name}: its spec no longer passes the checks, so it cannot be reopened: {str(exc).splitlines()[0]}") from None
    try:
        enabled.refuse_hidden_kind(spec.kind, name)  # a coupon of a test the studio does not offer yet stays kept, not reopened (ADR-0089)
    except enabled.NotOffered as exc:
        raise IntakeError(str(exc)) from None
    return values_of_spec(spec)


def reopened(name: str, out: Path, root: Path) -> str:
    """A coupon's rows for a warm worker's caller: values.json, or the reason it cannot be reopened, in the words of `values`."""
    try:
        write_compact(out / "values.json", values(name, root))
        return "read"
    except IntakeError as exc:
        write_compact(out / "refused.json", {"refused": str(exc)})
        return "refused"


def solved(model, quality, timings: dict[str, float]) -> tuple[dict, dict]:
    """Our kernel on the model the check built: the Abaqus deck as a run writes it, read back and solved, and the fields with the answer
    (ADR-0085). The deck goes to a folder of its own that is removed after, so nothing but the JSON is left behind."""
    spec = model.spec
    clock = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="live-") as folder:
        deck_path = Path(folder) / f"{spec.coupon.designation if spec.coupon else 'coupon'}-abaqus.inp"
        deck_path.write_text(write_abaqus(model), encoding="utf-8", newline="\n")
        deck = read_deck(deck_path, deck_units_of(spec.units))  # the deck is in a deck system; the fields come back in the stated one (ADR-0061)
    timings["deck"] = time.perf_counter() - clock
    clock = time.perf_counter()
    solution = solve_deck(deck)
    timings["solve"] = time.perf_counter() - clock
    coupon = {"designation": spec.coupon.designation if spec.coupon else None, "title": spec.title, "kind": spec.kind,
              "test": TEST_CODES[spec.kind][1], "layup": layup_text(spec)}
    clock = time.perf_counter()
    data = field_data(deck, solution, spec.units, criteria=tuple(spec.output.fpf_criteria), quality=quality, coupon=coupon, method=method_inputs(spec),
                      hole=spec.geometry.hole_diameter)
    timings["fields"] = time.perf_counter() - clock
    return data, coupon


def solvable(checklist: Checklist, model) -> bool:
    """Our kernel can answer: the model builds, and nothing blocks but the full run's own tools (RUN_ONLY)."""
    return model is not None and all(item.state not in ("fail", "missing") or item.id in RUN_ONLY for item in checklist.items)


def live(values_path: Path, out: Path, root: Path, started: float | None = None) -> str:
    """The edit-by-edit preview (ADR-0086): the setup check and, when nothing blocks, our kernel's solve with its answer and explanation;
    the seconds of each stage in timings.json. Returns the checklist's state. Nothing is recorded as an attempt and no file is kept."""
    timings: dict[str, float] = {"imports": IMPORT_SECONDS} if started is None else {}  # a warm worker imported once, before
    clock = time.perf_counter()
    try:
        form = read_input(values_path)
    except IntakeError as exc:
        write_json(out / "checklist.json", unreadable(values_path, str(exc)).as_dict())
        write_json(out / "timings.json", timings)
        print(f"blocked: {exc}")
        return "blocked"
    checklist, model, quality = setup_checklist(form, root)
    timings["check"] = time.perf_counter() - clock
    write_json(out / "checklist.json", checklist.as_dict())
    write_preview(out, form, root, model, quality)
    if not solvable(checklist, model):
        write_json(out / "timings.json", timings)
        print(f"{checklist.state}: nothing solved")
        return checklist.state
    data, coupon = solved(model, quality, timings)
    clock = time.perf_counter()
    write_compact(out / "fields.json", data)  # the largest file by far: no indent (ADR-0086)
    write_json(out / "summary.json", data["summary"])  # what the API records of a live solve, without reading the fields again
    write_json(out / "explanation.json", explanation(data["summary"], coupon, model.spec.units, data["labels"], checklist.as_dict()))
    timings["write"] = time.perf_counter() - clock
    timings["total"] = time.perf_counter() - (_STARTED if started is None else started)
    write_json(out / "timings.json", timings)
    print(f"{checklist.state}: {checklist.designation}, solved by our kernel in {timings['solve']:.2f} s, {timings['total']:.2f} s in all")
    return checklist.state


WING_SHAPE = "wing-shape.json"  # what `wing_shape` writes, which the API reads (live.LiveSolver.wing_shape)


def wing_shape(wing_path: Path, out: Path) -> str:
    """A wing's shape from its description, as CAD judges a change of it (ADR-0150): the engine reads the wing file (JSON), and
    `wing_shape.build_wing_shape` builds its parts with no mesh and no STEP file. Writes wing-shape.json and returns its state: `built`,
    with the part table in the file's units and `waiting_on`, what the finite element check still needs (`wing_model.check_describable`:
    ribs without a layup, a core without its stiffness, too many layers); `refused`, with the engine's or the shape's reason; or
    `unavailable`, no Gmsh here."""
    from anisotropy_engine.wing.wing_file import wing_from_dict
    from anisotropy_fea.mesher import gmsh_available
    from anisotropy_fea.wing_model import WingModelError, check_describable
    from anisotropy_fea.wing_shape import ShapeError, build_wing_shape, part_table

    started = time.perf_counter()
    data = json.loads(wing_path.read_text(encoding="utf-8"))
    try:
        wing, _ = wing_from_dict(data)
    except (ValueError, TypeError, KeyError) as exc:
        answer = {"state": "refused", "reason": str(exc) or exc.__class__.__name__}
    else:
        if gmsh_available() is None:
            answer = {"state": "unavailable", "reason": "Gmsh is not available here; from fea/ run `uv sync --extra mesh`"}
        else:
            try:
                shape = build_wing_shape(wing)
            except (ShapeError, ValueError) as exc:
                answer = {"state": "refused", "reason": str(exc) or exc.__class__.__name__}
            else:
                waiting_on = []
                try:
                    check_describable(wing)
                except WingModelError as exc:
                    waiting_on.append(str(exc))
                answer = {"state": "built", **part_table(shape, data["units"]), "waiting_on": waiting_on}
    answer["seconds"] = time.perf_counter() - started
    write_json(out / WING_SHAPE, answer)
    print(f"{answer['state']}: " + (answer.get("reason") or f"{len(answer.get('parts', []))} parts"))
    return answer["state"]


def model_file(values_path: Path, program: str, out: Path, root: Path) -> str:
    """The model the rows build, as a file another program reads (ADR-0129): the text the program's writer gives for the model the setup
    check built, the same model a live solve and a run use. checklist.json always; model.json and the file when it is written. Returns
    `written`, `blocked` (the check stops it, as it stops a solve) or `refused` (the writer cannot state this model). Nothing is solved
    and nothing is kept in the coupons' folders."""
    if program not in MODEL_FILES:
        raise IntakeError(f"a model is written for {' or '.join(MODEL_PROGRAMS)}, or as {STEP}; got {program!r}")
    try:
        form = read_input(values_path)
    except IntakeError as exc:
        write_json(out / "checklist.json", unreadable(values_path, str(exc)).as_dict())
        print(f"blocked: {exc}")
        return "blocked"
    if program == STEP:
        # a shape has no mesh: the rows, the spec, the material and the plies are judged as for the other files, and no mesh is cut, so
        # an element size costs the shape nothing, inside the element count any setup may state (ADR-0146, ADR-0086 amendment 2)
        checklist, spec = shape_checklist(form, root)
        write_json(out / "checklist.json", checklist.as_dict())
        if not solvable(checklist, spec):
            print(f"{checklist.state}: no model written")
            return "blocked"
        return shape_file(spec, out, file_stem(spec))
    # the file is for another program on the engineer's own machine: not held to our solver's limit (ADR-0086 amendment 1; the founder,
    # 2026-11-24), and held, as every setup is, to the most elements a setup may state (amendment 2)
    checklist, model, _ = setup_checklist(form, root, element_limit=None)
    write_json(out / "checklist.json", checklist.as_dict())
    if not solvable(checklist, model):
        print(f"{checklist.state}: no model written")
        return "blocked"
    stem = file_stem(model.spec)
    write, ending = MODEL_PROGRAMS[program]
    units = deck_units_of(model.spec.units)
    try:
        text = write(model)
    except AnsysWriterError as exc:
        write_json(out / "model.json", {"state": "refused", "program": program, "problem": str(exc)})
        print(f"refused: {exc}")
        return "refused"
    data = text.encode("utf-8")
    out.mkdir(parents=True, exist_ok=True)
    (out / (stem + ending)).write_bytes(data)
    write_json(out / "model.json", {"state": "written", "program": program, "name": stem + ending, "units": units, "bytes": len(data),
                                    "sha256": hashlib.sha256(data).hexdigest(), "nodes": model.mesh.node_count, "elements": model.mesh.element_count})
    print(f"written: {stem + ending}, {len(data)} bytes, {model.mesh.node_count} nodes and {model.mesh.element_count} elements in {units}")
    return "written"


def file_stem(spec) -> str:
    """How a model's file is named before its ending: the coupon's designation, in the characters a file name takes (ADR-0129 amendment 5)."""
    return re.sub(r"[^A-Za-z0-9._-]", "-", (spec.coupon.designation if spec.coupon else None) or "model")


def shape_file(spec, out: Path, stem: str) -> str:
    """The model's shape as a STEP file (ADR-0146): each part one solid at its thickness, built by Gmsh's OpenCASCADE from the spec the
    check judged, and the part table in model.json. Returns `written`, `refused` (the shape cannot be drawn from what the spec states) or
    `unavailable` (Gmsh, the optional extra `mesh`, is not installed here: no file is written)."""
    from anisotropy_fea.coupon_shape import ENDING, build_coupon_shape, part_table
    from anisotropy_fea.mesher import gmsh_available
    from anisotropy_fea.wing_shape import ShapeError

    if gmsh_available() is None:
        problem = "Gmsh is not available; from fea/ run `uv sync --extra mesh` (on Linux the wheel also needs libGLU: apt install libglu1-mesa)"
        write_json(out / "model.json", {"state": "unavailable", "program": STEP, "problem": problem})
        print(f"unavailable: {problem}")
        return "unavailable"
    out.mkdir(parents=True, exist_ok=True)
    path = out / (stem + ENDING)
    try:
        shape = build_coupon_shape(spec, path)
    except ShapeError as exc:
        write_json(out / "model.json", {"state": "refused", "program": STEP, "problem": str(exc)})
        print(f"refused: {exc}")
        return "refused"
    data = path.read_bytes()
    write_json(out / "model.json", {"state": "written", "program": STEP, "name": path.name, "units": "mm", "bytes": len(data),
                                    "sha256": hashlib.sha256(data).hexdigest(), "solids": len(shape.parts),
                                    "parts": part_table(shape, spec.units)})
    print(f"written: {path.name}, {len(data)} bytes, {len(shape.parts)} solid{'' if len(shape.parts) == 1 else 's'} in mm")
    return "written"


MOST_DESIGNS = 64  # the designs one read part is held against in one call (ADR-0215): each is fitted by algebra
MOST_DRAWN = 3  # of those, the designs drawn to see whether the part is the design: each is up to ten drawings
STEP_LIMIT_OVER_S = 5  # the reader's processor time past its own limit before the system kills it outright


def hold_to(limit_s: float | None) -> None:
    """The STEP reader's own limit (ADR-0147 amendment 1): the API stops a read that outlasts its time, but a reader whose API has died
    has nobody to stop it, and the file it holds is someone else's. With `limit_s` this process ends itself once that many seconds have
    passed (an alarm, whose default ends it), and the system ends it once it has used that much processor time (`STEP_LIMIT_OVER_S` later
    it is killed outright), with no core file written of it. The API passes a little more than its own time allowed, so the API is the
    one that stops a read while it lives. Where the system has neither (Windows), nothing is set and the API's own limit is all there is."""
    if not limit_s:
        return
    seconds = max(1, math.ceil(limit_s))
    if hasattr(signal, "alarm"):
        signal.alarm(seconds)
    try:
        import resource
    except ImportError:
        return
    for name, soft in (("RLIMIT_CPU", seconds), ("RLIMIT_CORE", 0)):  # a limit the system set lower already stays as it is
        kind = getattr(resource, name)
        now, hard = resource.getrlimit(kind)
        wanted = soft + STEP_LIMIT_OVER_S if name == "RLIMIT_CPU" else 0
        top = wanted if hard == resource.RLIM_INFINITY else min(hard, wanted)
        resource.setrlimit(kind, (min(soft, top) if now == resource.RLIM_INFINITY else min(soft, top, now), top))


def step_read(step_path: Path, values_path: Path, out: Path, root: Path) -> str:
    """A flat panel read from a STEP file into the size rows of a plate (ADR-0147): step.json, always. `values_path` holds the plate's
    rows as the workspace sends them for a check; their unit system is the one every size here is stated in. Returns `read` (the sizes
    found, the rows they would set and the layup's thickness beside the file's), `refused` (the file is not one flat rectangular panel
    with at most one round hole at its centre, or the plate's own check stops a plate of those sizes: the reason says which),
    `blocked` (the values are not a plate's) or `unavailable` (no Gmsh here). Nothing is changed: the rows are the page's to apply."""
    from anisotropy_fea.mesher import gmsh_available
    from anisotropy_fea.plate_step import SIZE_TOLERANCE_MM, PlateStepRefused, read_plate_step, size_text
    from anisotropy_fea.wing_shape import ShapeError

    def answer(state: str, **data) -> str:
        write_json(out / "step.json", {"state": state, **data})
        print(f"{state}: {data.get('problem') or 'a panel'}")
        return state

    try:
        form = read_input(values_path)
        values = json.loads(values_path.read_text(encoding="utf-8"))
    except IntakeError as exc:
        return answer("blocked", problem=str(exc))
    if text_of(form.cells.get("test")).lower() != PLATE_TEST:
        return answer("blocked", problem=f"a flat panel is read into a plate, and this model is a {text_of(form.cells.get('test')) or 'coupon with no test yet'}")
    units = form.units
    if gmsh_available() is None:
        return answer("unavailable", problem="Gmsh is not available; from fea/ run `uv sync --extra mesh` (on Linux the wheel also needs libGLU: apt install libglu1-mesa)")
    try:
        panel = read_plate_step(step_path, units)
    except PlateStepRefused as exc:
        return answer("refused", problem=str(exc))
    except ShapeError as exc:
        return answer("unavailable", problem=str(exc))
    found = {"length": panel.length, "width": panel.width, "thickness": panel.thickness, "hole_diameter": panel.hole_diameter}
    texts = {key: None if value is None else size_text(value, units) for key, value in found.items()}
    rows = {key: texts[key] or "" for key in STEP_ROWS}  # a panel with no hole leaves the hole's row blank
    unit = UNIT_LABEL[units]["length"]
    sizes = f"{texts['length']} by {texts['width']} {unit}" + (f" with a hole of {texts['hole_diameter']} {unit}" if texts["hole_diameter"] else "")
    stood = {name: [dict(SHAPE_LISTS[name])] for name in SHAPE_LISTS}

    def plate_with(sizes_set: dict, without: Callable[[str], bool] = lambda key: False, lists: dict | None = None):
        """The plate's values with the size rows the file would set, read as the workspace's values are read (so what the plate's size
        chooses, as the element size, follows the new size), and judged by the setup check up to its shape: no mesh is built."""
        data = {key: value for key, value in values.items() if key not in STEP_ROWS and not without(key)} | sizes_set | (lists or {})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "plate.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            return shape_checklist(read_input(path), root)

    # The plate as it would stand with these sizes, judged by its own check, with a support and a load stood in where none is stated yet
    # (as the plate's shape is drawn before it is held). What the check does not accept at a size row refuses the file, in the check's
    # own words: no limit is set here. What it would then stop at on another row (the nodes around a hole, say) is told with the sizes.
    set_rows = {key: float(rows[key]) for key in STEP_ROWS if rows[key]}
    try:
        checklist, _ = plate_with(set_rows, lists={name: values.get(name) or stood[name] for name in stood})
    except IntakeError as exc:
        return answer("refused", problem=f"The file holds a flat panel of {sizes}, and this plate's rows do not take those sizes",
                      check={"state": "fail", "message": str(exc).removeprefix("plate.json: "), "rows": []})
    labels = {FIELDS[key].label_in(units) for key in STEP_ROWS}
    failed = [item for item in checklist.items if item.state == "fail" or (item.state == "missing" and labels & set(item.rows))]
    stopped = [item for item in failed if labels & set(item.rows)]
    if stopped:
        return answer("refused", problem=f"The file holds a flat panel of {sizes}, and this plate's own check does not accept those sizes",
                      check={"state": stopped[0].state, "message": stopped[0].message, "rows": list(stopped[0].rows)})
    then = {"message": failed[0].message, "rows": list(failed[0].rows)} if failed else None
    # The layup's thickness: the plies' sum of the section a plate of this material and layup builds. It does not depend on the plate's
    # size or on what holds it, so it is asked of a plain panel of the file's size with no hole, tabs, boxes or mesh rows of the plate's
    # own (a square ten elements wide where the element size is the engineer's): none of those may hide the thickness. None while the
    # material or the layup is not set.
    plain = {key: set_rows[key] for key in ("length", "width")}
    try:
        side = 10 * float(values.get("element_size"))
        if math.isfinite(side) and side > 0:
            plain = {"length": side, "width": side}
    except (TypeError, ValueError):
        pass
    try:
        _, spec = plate_with(plain, without=lambda key: key == "tab_length" or key.startswith(("hole_", "mesh_")), lists={**stood, "regions": []})
    except IntakeError:
        spec = None
    layup = None
    if spec is not None:
        plies = laminate_section(spec)[1].plies
        thickness_mm = sum(ply.thickness_m for ply in plies) * 1e3
        difference = panel.thickness - thickness_mm
        same = abs(difference) <= SIZE_TOLERANCE_MM
        layup = {"thickness": size_text(thickness_mm, units), "plies": len(plies), "difference": "0" if same else size_text(abs(difference), units),
                 "file_is": "the same" if same else "thicker" if difference > 0 else "thinner"}
    return answer("read", units=units, unit=unit, found=texts, found_mm=found, file_unit=panel.file_unit, length_from=panel.length_from,
                  rows=rows, layup=layup, then=then)


def imported(deck_path: Path, units: str, out: Path, name: str | None = None, started: float | None = None) -> str:
    """A model brought in as an Abaqus deck (ADR-0105): import.json always, with the state and what was read or why not; preview.json for
    a deck that was taken; fields.json, summary.json and explanation.json for one our kernel solved; pull.json for one whose plies soften,
    followed to failure as its boundary moves (amendment 9). Returns the state. No file is kept."""
    clock = time.perf_counter()
    answer = import_model(deck_path.read_bytes(), name or deck_path.name, units)
    seconds = time.perf_counter() - clock
    head = {key: answer.get(key) for key in ("state", "name", "units", "problem", "reading")}
    write_json(out / "import.json", head)
    if answer.get("preview") is not None:
        write_compact(out / "preview.json", answer["preview"])
    if answer["state"] == "solved":
        write_compact(out / "fields.json", answer["fields"])
        write_json(out / "summary.json", answer["fields"]["summary"])
        write_json(out / "explanation.json", answer["explanation"])
        if answer.get("pull") is not None:
            write_compact(out / "pull.json", answer["pull"])
    timings = ({"imports": IMPORT_SECONDS} if started is None else {}) | {"model": seconds, "total": time.perf_counter() - (_STARTED if started is None else started)}
    write_json(out / "timings.json", timings)
    problem = answer.get("problem")
    print(f"{answer['state']}: {answer['name']}" + (f": {problem['message']}" if problem else "") + f" ({seconds:.2f} s)")
    return answer["state"]


def fixtures(values_path: Path, out: Path, root: Path) -> None:
    """`live` and the mesh study a run writes into the fields (ADR-0068): the files the browser tests read."""
    live(values_path, out, root)
    if not (out / "fields.json").is_file():
        raise IntakeError("the values do not build a model that can be solved: see checklist.json in " + str(out))
    (out / "timings.json").unlink()  # a fixture is the result, not one machine's seconds
    (out / "summary.json").unlink()  # it is inside fields.json
    _, model, _ = setup_checklist(read_input(values_path), root)
    fields_path = out / "fields.json"
    data = json.loads(fields_path.read_text(encoding="utf-8"))
    data["summary"]["convergence"] = convergence_study(model.spec)  # as a run writes it into the fields (ADR-0068)
    write_json(fields_path, data)
    print(f"written checklist.json, preview.json, fields.json, explanation.json in {out}")


def part_map_read(step_path: Path, out: Path) -> str:
    """Any part read from a STEP file into a part map (ADR-0167): part-map.json, always. Returns `read` (the map: its bodies, walls,
    holes, edges and joins; surfaces as walls drawn at their mid-surface, and their seams; and beside it, never in it, the drawing the
    page draws the part with, amendment 3), `refused` (the file is not a STEP file, states no unit read here, holds a number that cannot
    be a size, or neither a solid nor a surface: the reason says which) or `unavailable` (no Gmsh here). Nothing is kept or changed: the
    map is the page's and the agent's to show and to ask about."""
    from anisotropy_fea.mesher import gmsh_available
    from anisotropy_fea.part_map import PartMapRefused, read_part
    from anisotropy_fea.wing_shape import ShapeError

    def answer(state: str, **data) -> str:
        write_json(out / "part-map.json", {"state": state, **data})
        print(f"{state}: {data.get('problem') or 'a part map'}")
        return state

    if gmsh_available() is None:
        return answer("unavailable", problem="Gmsh is not available; from fea/ run `uv sync --extra mesh` (on Linux the wheel also needs libGLU: apt install libglu1-mesa)")
    try:
        mapped, drawing = read_part(step_path)
    except PartMapRefused as exc:
        return answer("refused", problem=str(exc))
    except ShapeError as exc:
        return answer("unavailable", problem=str(exc))
    return answer("read", map=mapped, drawing=drawing)


def part_draw(request_path: Path, out: Path) -> str:
    """A part stated in sizes drawn as a STEP file and read back into its part map (ADR-0206): part-drawn.json, always. The request is
    JSON, a description `anisotropy.drawn-part.v1`, or `anisotropy.drawn-part.v2` (`part_recipe`, ADR-0213: sheets, cutouts and the
    other building moves, read back by the reader before it is answered). Returns `drawn` (the description as read, the file as base64
    with its size and SHA-256, the map and the drawing `part-map` answers for that file, and for a v2 description `features`, what each
    move became in the map), `refused` (what the description states cannot be drawn, in a
    sentence) or `unavailable` (no Gmsh here). The map is read from the file written, never made from the description: what the part
    flow knows of a drawn part is what it would know of the same file brought in."""
    import base64

    from anisotropy_fea.drawn_part import draw_part, read_drawn_part
    from anisotropy_fea.mesher import gmsh_available
    from anisotropy_fea.part_map import PartMapRefused, read_part
    from anisotropy_fea.part_recipe import SCHEMA as RECIPE_SCHEMA
    from anisotropy_fea.part_recipe import draw_recipe, read_recipe
    from anisotropy_fea.wing_shape import ShapeError

    def answer(state: str, **data) -> str:
        write_json(out / "part-drawn.json", {"state": state, **data})
        print(f"{state}: {data.get('problem') or 'a drawn part'}")
        return state

    if gmsh_available() is None:
        return answer("unavailable", problem="Gmsh is not available; from fea/ run `uv sync --extra mesh` (on Linux the wheel also needs libGLU: apt install libglu1-mesa)")
    try:
        description = json.loads(request_path.read_bytes())
    except (ValueError, RecursionError):
        return answer("refused", problem="The part's description is not JSON")
    out.mkdir(parents=True, exist_ok=True)
    path = out / "drawn.step"
    if isinstance(description, dict) and description.get("schema") == RECIPE_SCHEMA:  # building moves (ADR-0213): its features too
        try:
            recipe = read_recipe(description)
            drawn = draw_recipe(recipe, path)
        except (ShapeError, PartMapRefused) as exc:
            return answer("refused", problem=str(exc))
        data = path.read_bytes()
        return answer("drawn", description=recipe.stated(), file_base64=base64.b64encode(data).decode("ascii"), bytes=len(data),
                      sha256=hashlib.sha256(data).hexdigest(), map=drawn.part_map, drawing=drawn.drawing, features=drawn.features)
    try:
        part = read_drawn_part(description)
        draw_part(part, path)
        mapped, drawing = read_part(path)
    except (ShapeError, PartMapRefused) as exc:
        return answer("refused", problem=str(exc))
    data = path.read_bytes()
    return answer("drawn", description=part.stated(), file_base64=base64.b64encode(data).decode("ascii"), bytes=len(data),
                  sha256=hashlib.sha256(data).hexdigest(), map=mapped, drawing=drawing)


def part_resize(request_path: Path, out: Path) -> str:
    """A part described by building moves drawn again at other named sizes, and its setup carried to the new drawing (ADR-0213
    amendment 2): part-resized.json, always. The request is JSON {"description": an `anisotropy.drawn-part.v2`, "sizes": {name: value},
    the sizes changed, "setup"?: an `anisotropy.part-setup.v1` stated on the description's drawing at its own sizes}. Both drawings are
    made and read back (`part_recipe.draw_recipe`); the setup is carried by feature, edge name and place (`part_replace.replace_setup`).
    With "held": {"part_map", "motion"} the part held is the engineer's own file, which the description draws (ADR-0226 amendment 1):
    its map, and the motion that lays it in the description's axes. The setup is stated on that file; it is carried onto the
    description's drawing at its own sizes first (`part_onto.setup_onto_drawing`), then to the new sizes, and "sizes" may then be
    empty: the part moved onto its own drawing alone.
    Returns `drawn` (the new description, the new file as base64 with its size and SHA-256, its map, drawing and features, and with a
    setup the setup carried and `not_found`, everything that could not be carried, each with where it was and why), `refused` (the
    request, the sizes or either drawing cannot be, in a sentence) or `unavailable` (no Gmsh here)."""
    import base64
    import tempfile

    from anisotropy_fea.mesher import gmsh_available
    from anisotropy_fea.part_map import PartMapRefused
    from anisotropy_fea.part_onto import setup_onto_drawing
    from anisotropy_fea.part_recipe import SCHEMA as RECIPE_SCHEMA
    from anisotropy_fea.part_recipe import draw_recipe, read_recipe, with_sizes
    from anisotropy_fea.part_replace import replace_setup
    from anisotropy_fea.part_setup import PartSetupRefused, check_part_setup
    from anisotropy_fea.wing_shape import ShapeError

    def answer(state: str, **data) -> str:
        write_json(out / "part-resized.json", {"state": state, **data})
        print(f"{state}: {data.get('problem') or 'a part drawn at new sizes'}")
        return state

    if gmsh_available() is None:
        return answer("unavailable", problem="Gmsh is not available; from fea/ run `uv sync --extra mesh` (on Linux the wheel also needs libGLU: apt install libglu1-mesa)")
    try:
        request = json.loads(request_path.read_bytes())
    except (ValueError, RecursionError):
        return answer("refused", problem="The request is not JSON")
    out.mkdir(parents=True, exist_ok=True)
    if not isinstance(request, dict) or set(request) - {"description", "sizes", "setup", "held"} or not {"description", "sizes"} <= set(request):
        return answer("refused", problem="A resize request states a description and the sizes changed, and may state a setup and the part held; nothing else")
    if not isinstance(request["description"], dict) or request["description"].get("schema") != RECIPE_SCHEMA:
        return answer("refused", problem=f"Only a description of building moves ({RECIPE_SCHEMA}) has named sizes to change")
    held = request.get("held")
    if held is not None and (not isinstance(held, dict) or set(held) != {"part_map", "motion"} or not isinstance(held["part_map"], dict)
                             or not isinstance(held["motion"], dict)):
        return answer("refused", problem="The part held is its own file's `part_map` and the `motion` that lays it in the description's axes")
    if not isinstance(request["sizes"], dict) or (not request["sizes"] and held is None):
        return answer("refused", problem="The sizes changed are an object of at least one name and its new value")
    if "setup" in request and not isinstance(request["setup"], dict):
        return answer("refused", problem="A setup is a JSON object")
    path = out / "drawn.step"
    try:
        recipe = read_recipe(request["description"])
        resized = with_sizes(recipe, request["sizes"]) if request["sizes"] else recipe
        with tempfile.TemporaryDirectory() as folder:
            data = {}
            if held is not None and not request["sizes"]:  # the part moved onto its own drawing, at the sizes it has
                new = draw_recipe(recipe, path)
                if "setup" in request:
                    check_part_setup(held["part_map"], request["setup"])  # refuses a setup that is not one
                    setup, not_found = setup_onto_drawing(request["setup"], held["part_map"], held["motion"], new)
                    data = {"setup": setup, "not_found": not_found}
            else:
                new = draw_recipe(resized, path)
                if "setup" in request:
                    old = draw_recipe(recipe, Path(folder) / "before.step")
                    if held is not None:
                        check_part_setup(held["part_map"], request["setup"])
                        stated, lost = setup_onto_drawing(request["setup"], held["part_map"], held["motion"], old)
                    else:
                        check_part_setup(old.part_map, request["setup"])  # refuses a setup that is not one; one not ready yet is carried as it is
                        stated, lost = request["setup"], []
                    setup, not_found = replace_setup(stated, old, new)
                    data = {"setup": setup, "not_found": lost + not_found}
    except (ShapeError, PartMapRefused, PartSetupRefused) as exc:
        path.unlink(missing_ok=True)
        return answer("refused", problem=str(exc))
    written = path.read_bytes()
    return answer("drawn", description=resized.stated(), file_base64=base64.b64encode(written).decode("ascii"), bytes=len(written),
                  sha256=hashlib.sha256(written).hexdigest(), map=new.part_map, drawing=new.drawing, features=new.features, **data)


def part_match(request_path: Path, out: Path) -> str:
    """A read part held against library designs (ADR-0215): part-match.json, always. The request is JSON, {"part_map": the map as
    `part-map` answered it, "designs": [{"id", "description": `anisotropy.drawn-part.v2`}, ...]}, at most `MOST_DESIGNS` of them, the
    closest first, and optionally "rebuild": true (ADR-0226), with which `designs` may be empty. A solid file's flat walls are read at
    their mid-surface, where a description draws its sheets (`part_recipe.as_mid_surface`). Every design's named sizes are fitted to
    the map by algebra (`part_fit.fit_sizes`), which draws nothing. The first
    `MOST_DRAWN` that fit are then drawn at those sizes and each drawing's map compared with the part's (`part_fit.match_design`);
    where fewer fit, the first designs built with other moves than one sheet and its cutouts (a profile, a tube, a flange, a sheet laid
    on another), which the algebra does not judge, are fitted by drawing them (`part_fit.fit_drawn`), and after them the first flat
    designs that did not fit are held again with a drawing of their own, which finds a cutout that is a notch.
    Returns `matched` with `matches`, one per design in the order asked: its `id`, `fits`, the `sizes` with which were `measured` and
    which `kept`, `changeable` (the redrawn part is the same part) with the `description` at those sizes, `why_not`, `motion` (how
    the file lies in the description's axes, ADR-0226 amendment 1) and `drawn`,
    whether a drawing was made for it (a design that fits and was not drawn is not known to be changeable or not); with "rebuild" also
    `rebuilt`: when no design is changeable, the part rebuilt as its own named sizes and drawn again (`part_rebuild.rebuild_part`:
    `rebuilt`, `sizes`, `description`, `motion`, `notes`, `why_not`), else null. `refused` (the request is not one) or `unavailable` (no
    Gmsh here). Nothing is kept."""
    from anisotropy_fea.mesher import gmsh_available
    from anisotropy_fea.part_fit import fit_sizes, match_design
    from anisotropy_fea.part_rebuild import rebuild_part
    from anisotropy_fea.part_recipe import as_mid_surface

    def answer(state: str, **data) -> str:
        write_json(out / "part-match.json", {"state": state, **data})
        print(f"{state}: {data.get('problem') or 'a part held against designs'}")
        return state

    if gmsh_available() is None:
        return answer("unavailable", problem="Gmsh is not available; from fea/ run `uv sync --extra mesh` (on Linux the wheel also needs libGLU: apt install libglu1-mesa)")
    try:
        request = json.loads(request_path.read_bytes())
    except (ValueError, RecursionError):
        return answer("refused", problem="The request is not JSON")
    designs = request.get("designs") if isinstance(request, dict) else None
    if (not isinstance(request, dict) or not {"part_map", "designs"} <= set(request) <= {"part_map", "designs", "rebuild"}
            or not isinstance(request["part_map"], dict) or not isinstance(designs, list) or not isinstance(request.get("rebuild", False), bool)):
        return answer("refused", problem="The request holds `part_map`, a part map, `designs`, a list, and optionally `rebuild`, true or false")
    rebuild = request.get("rebuild", False)
    if not (0 if rebuild else 1) <= len(designs) <= MOST_DESIGNS or any(
            not isinstance(d, dict) or set(d) != {"id", "description"} or not isinstance(d["id"], str) for d in designs):
        return answer("refused", problem=f"`designs` lists {0 if rebuild else 1} to {MOST_DESIGNS} designs, each with its `id` and its `description`")
    out.mkdir(parents=True, exist_ok=True)
    keys = ("fits", "sizes", "measured", "kept", "changeable", "description", "why_not", "motion")
    try:
        part = as_mid_surface(request["part_map"])
        fits = [fit_sizes(design["description"], part) for design in designs]
        # a design built with other moves than one sheet and its cutouts (a sheet laid on another, ADR-0213 amendment 4) is not judged
        # by the algebra: it is fitted by drawing it
        def drawn_fit(description: object) -> bool:
            moves = [m.get("move") if isinstance(m, dict) else None for m in description.get("moves") or []] if isinstance(description, dict) else []
            return isinstance(description, dict) and isinstance(description.get("moves"), list) and (
                bool(set(moves) - {"sheet", "cutout"}) or moves.count("sheet") != 1)
        other = [drawn_fit(design["description"]) for design in designs]
        order = [n for n, fit in enumerate(fits) if fit.sizes is not None][:MOST_DRAWN]
        order += [n for n in range(len(designs)) if other[n]][:MOST_DRAWN - len(order)]
        order += [n for n, fit in enumerate(fits) if fit.sizes is None and not other[n]][:MOST_DRAWN - len(order)]
        held = {n: match_design(designs[n]["description"], part, out / f"design-{n}.step") for n in order}
        rebuilt = None
        if rebuild and not any(found["changeable"] for found in held.values()):
            rebuilt = rebuild_part(request["part_map"], out / "rebuilt.step")
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as exc:  # a map that is not one: said, never a traceback
        return answer("refused", problem=f"The part map could not be read as one: {type(exc).__name__}")
    matches = []
    for n, (design, fit) in enumerate(zip(designs, fits, strict=True)):
        found = held.get(n) or {"fits": fit.sizes is not None, "sizes": fit.sizes, "measured": list(fit.measured), "kept": list(fit.kept),
                                "changeable": False, "description": None, "why_not": list(fit.reasons), "motion": fit.motion}
        matches.append({"id": design["id"], **{key: found[key] for key in keys}, "drawn": n in held})
    return answer("matched", matches=matches, **({"rebuilt": rebuilt} if rebuild else {}))


def part_setup_check(request_path: Path, out: Path) -> str:
    """A part's setup checked against its part map (ADR-0168): part-setup.json, always. The request is JSON, {"part_map": the map as
    `part-map` answered it, "setup": the setup, `anisotropy.part-setup.v1`, and optionally "design", a layup design asked for on it, or
    "repair", a repair on one wall}. Returns `ready` or `incomplete` with the check (its problems, each region's thickness, in-plane
    constants and mass per area from the engine, each wall's mass; `part_setup.check_part_setup`) or `refused` (the request, the map or
    the setup is not one: the sentence says which). With a design, the answer also holds `design`, read by the design's own reader and
    its family of stacks (`part_design.read_design`, `candidate_stacks`, ADR-0174): `read` with what it was read as, or `refused` with the
    sentence that says which value and why. With a repair and a ready setup, it holds `repair`, read by the repair's own reader
    (`part_repair.read_repair`, ADR-0175, ADR-0176) alike, or `unavailable` where the fea package has no repair. With "damaged", {"damage",
    "patch"?, "repaired"?}, and a ready setup, it holds `damaged`, read by the damaged part's own reader (`damaged_part.read_asked`,
    ADR-0237). A ready setup asked with none of them also holds `plate` (ADR-0206 amendment 13): `is` true with the `values` the plate engine takes for the same problem
    (`part_as_plate.plate_of`), or false with the `reasons` the model is no plate, and `left_out`, what a plate's values do not hold.
    One that states walls bonded to each other holds `joint` the same way (amendment 17): the table the joint's hand calculation
    takes (`part_as_joint.joint_of`), or the reasons the model is no joint worked by hand.
    Nothing is kept or changed."""
    from anisotropy_fea.part_setup import PartSetupRefused, check_part_setup, read_request_with_run

    def answer(state: str, **data) -> str:
        write_json(out / "part-setup.json", {"state": state, **data})
        check = data.get("check")
        run = next((name for name in ("design", "repair", "damaged") if name in data), None)
        said = data.get("problem") or _count_of(len(check["problems"]), "problem")
        print(f"{state}: {said}" + (f"; the {'damaged part' if run == 'damaged' else run} {data[run]['state']}" if run else ""))
        return state

    try:
        part_map, setup, design, repair, damaged = read_request_with_run(request_path.read_bytes())
        checked = check_part_setup(part_map, setup)
    except PartSetupRefused as exc:
        return answer("refused", problem=str(exc))
    if design is not None:
        return answer(checked["state"], check=checked, design=_design_read(design, setup))
    if repair is not None and checked["state"] == "ready":  # the repair's reader reads the setup's regions: only one the check reads
        return answer(checked["state"], check=checked, repair=_repair_read(repair, setup, part_map))
    if damaged is not None and checked["state"] == "ready":
        return answer(checked["state"], check=checked, damaged=_damaged_read(damaged, setup, part_map))
    if checked["state"] == "ready":  # the model as the plate the plate engine takes, or why it is none (ADR-0206 amendment 12)
        from anisotropy_fea.part_as_plate import plate_of

        found = plate_of(part_map, setup)
        plate = ({"is": True, "values": found.values} if found.values is not None else {"is": False, "reasons": list(found.reasons)})
        more = {}
        if setup.get("connections"):  # walls bonded to each other: the model as the joint worked by hand, or why it is none (amendment 17)
            from anisotropy_fea.part_as_joint import joint_of

            lap = joint_of(part_map, setup)
            joint = ({"is": True, "values": lap.values} if lap.values is not None else {"is": False, "reasons": list(lap.reasons)})
            more["joint"] = {**joint, "left_out": list(lap.left_out)}
        return answer(checked["state"], check=checked, plate={**plate, "left_out": list(found.left_out)}, **more)
    return answer(checked["state"], check=checked)


def part_reading(request_path: Path, out: Path) -> str:
    """A part's whole model read at once, the FEA agent's first look (ADR-0186): part-reading.json, always. The request is JSON,
    {"part_map": the map as `part-map` answered it, "setup": the setup, `anisotropy.part-setup.v1`, and optionally "element_size_mm",
    the size a solve will be asked for}. Returns `read` with the reading (`part_reading.read_part_model`: the shape, the layups, the
    supports and loads with their sums and the rigid body check, the mesh the solve will make, what is missing, and a few plain sentences)
    or `refused` with the sentence that says why the request, the map or the setup is not one. Nothing is kept or changed."""
    from anisotropy_fea.part_reading import PartSetupRefused, read_part_model, read_request

    def answer(state: str, **data) -> str:
        write_json(out / "part-reading.json", {"state": state, **data})
        print(f"{state}: {data.get('problem') or data['reading']['state']}")
        return state

    try:
        part_map, setup, size = read_request(request_path.read_bytes())
        reading = read_part_model(part_map, setup, size)
    except PartSetupRefused as exc:
        return answer("refused", problem=str(exc))
    return answer("read", reading=reading)


def _design_read(design, setup: dict) -> dict:
    """A layup design asked for on a setup the check has read (ADR-0174), as the design's job will read it (ADR-0173): `read` with the
    target, the material as named, the angles and regions and whether each was stated, the most plies and how many stacks the family
    holds; or `refused` with the design's own sentence."""
    from anisotropy_fea.part_design import PartDesignRefused, candidate_stacks, read_design

    try:
        wanted = read_design(design, setup)
        stacks = candidate_stacks(wanted)
    except PartDesignRefused as exc:
        return {"state": "refused", "problem": str(exc)}
    return {"state": "read", "target_strength_ratio": wanted.target, "material": wanted.material_id, "dataset": wanted.dataset,
            "named": wanted.material_words, "ply_thickness_mm": wanted.ply_thickness_mm, "most_plies": wanted.most_plies,
            "angles_degrees": list(wanted.angles), "angles_stated": wanted.angles_stated, "regions": list(wanted.regions),
            "regions_stated": wanted.regions_stated, "stacks": len(stacks)}


def _repair_read(repair, setup: dict, part_map: dict) -> dict:
    """A repair on one wall asked for on a ready setup (ADR-0176), as the repair's job will read it (ADR-0175): `read` with what it was
    read as (`RepairAsked.said`), `refused` with the repair's own sentence, or `unavailable` where the fea package holds no repair (the
    API answers that 503, as a deploy's fault)."""
    try:
        from anisotropy_fea.part_repair import PartRepairRefused, read_repair
    except ModuleNotFoundError as exc:
        if exc.name != "anisotropy_fea.part_repair":
            raise
        return {"state": "unavailable", "problem": "The fea package here works no repair on a part"}
    try:
        asked = read_repair(repair, setup, part_map)
    except PartRepairRefused as exc:
        return {"state": "refused", "problem": str(exc)}
    return {"state": "read", **asked.said()}


def _damaged_read(damaged, setup: dict, part_map: dict) -> dict:
    """A damaged part asked for on a ready setup (ADR-0237), as its job will read it: `read` with the damage as it was read, or `refused`
    with the reader's own sentence."""
    from anisotropy_fea.damaged_part import DamagedPartRefused, read_asked

    try:
        read, _ = read_asked(damaged, setup, part_map)
    except DamagedPartRefused as exc:
        return {"state": "refused", "problem": str(exc)}
    return {"state": "read", **read.said()}


def _count_of(n: int, one: str) -> str:
    return f"{n} {one}" if n == 1 else f"{n} {one}s"


def part_solve(request_path: Path, out: Path, shell: str | None = None) -> str:
    """A part's surfaces solved under a setup as the part flow solves them (ADR-0169, ADR-0182 amendment 4): part-result.json, always. The request is JSON, {"step": the STEP
    file's name, a file in the request's own folder (any other path is refused, so a request reaches no other file), "part_map": the file's part map as `part-map` wrote it under "map",
    "setup": the setup (`anisotropy.part-setup.v1`), and optionally "element_size_mm"}. Returns `solved` (the part-result,
    `anisotropy.part-result.v1`: the largest displacement, each wall's lowest strength ratio, each support's reaction, the checks),
    `refused` (the request, the setup or the part cannot be solved as they stand: the reason says why) or `unavailable` (no Gmsh or no
    CalculiX here). Nothing is kept or changed. `shell` None solves on the shell that answers the part (`part_solve.answering_shell`):
    our own, on one mesh (a job refines a hole's rings, `part_hole_study`, then the whole mesh, `part_settle`); "calculix" or "ours" on the one named (`part_shell.solve_on_our_shell` needs no CalculiX);
    "twin" on both, answers ours with the twin check among its checks and writes twin.json, the check and CalculiX's answer
    (`part_shell.twin_check`, amendments 3 and 4)."""
    from anisotropy_fea.calculix import CalculixError
    from anisotropy_fea.mesher import gmsh_available
    from anisotropy_fea.part_job import read_request
    from anisotropy_fea.part_solve import SCHEMA, PartSolveRefused, solve
    from anisotropy_fea.wing_shape import ShapeError

    def answer(state: str, **data) -> str:
        write_json(out / "part-result.json", {"schema": SCHEMA, "state": state, **data})
        print(f"{state}: {data.get('problem') or 'a part solved'}")
        return state

    try:  # the request read as a job reads it (ADR-0170): its STEP file by its name alone, in the request's own folder
        step, part_map, setup, size = read_request(request_path)
    except PartSolveRefused as exc:
        return answer("refused", problem=str(exc))
    if gmsh_available() is None:
        return answer("unavailable", problem="Gmsh is not available; from fea/ run `uv sync --extra mesh` (on Linux the wheel also needs libGLU: apt install libglu1-mesa)")
    try:
        if shell == "ours":
            from anisotropy_fea.part_shell import solve_on_our_shell

            result = solve_on_our_shell(step, part_map, setup, size).answer
        elif shell == "twin":
            from anisotropy_fea.part_shell import solve_on_our_shell, twin_check

            theirs = solve(step, part_map, setup, size, shell="calculix")
            ours = solve_on_our_shell(step, part_map, setup, model=theirs.model)
            check = twin_check(ours, theirs)
            write_json(out / "twin.json", {"check": check, "theirs": theirs.answer})
            result = dict(ours.answer, checks=[*ours.answer["checks"], check])
        else:
            result = solve(step, part_map, setup, size, shell=shell).answer
    except PartSolveRefused as exc:
        return answer("refused", problem=str(exc))
    except (ShapeError, CalculixError) as exc:
        return answer("unavailable", problem=str(exc))
    result.pop("schema", None)
    return answer(result.pop("state"), **result)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=paths.LOCAL, help="the folder holding one folder per coupon (default .local/fea, or ANISOTROPY_COUPONS_ROOT)")
    parser.add_argument("--every-test", action="store_true", help="offer every test for this call, as ANISOTROPY_ALL_TESTS=on does for the "
                        "machine (ADR-0089 amendment 5: the API passes it for a founder's sign-in)")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("check", help="judge a values file; write checklist.json and preview.json")
    p.add_argument("values", type=Path)
    p.add_argument("--out", type=Path, required=True)
    commands.add_parser("coupons", help="every coupon on this machine, as JSON")
    p = commands.add_parser("values", help="a coupon's rows as the values JSON")
    p.add_argument("coupon")
    p = commands.add_parser("live", help="the checks and our kernel's solve of a values file, no mesh study or CalculiX (the preview)")
    p.add_argument("values", type=Path)
    p.add_argument("--out", type=Path, required=True)
    commands.add_parser("serve", help="live, kept warm: one JSON request per line on stdin, one answer per line on stdout")
    p = commands.add_parser("fixtures", help="live and the mesh study of a values file, for the browser tests")
    p.add_argument("values", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("tow", help="a fibre tow record (ASTM D4018): write tow.json, its checklist and result")
    p.add_argument("values", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("import", help="a model brought in as an Abaqus deck: what was read, the model to draw and our kernel's answer")
    p.add_argument("deck", type=Path)
    p.add_argument("--units", required=True, help="the unit system the deck is written in: mm-MPa, m-Pa, in-psi or in-ksi")
    p.add_argument("--name", help="the file's name as the engineer sent it (default the path's)")
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("model", help="the model a values file builds, as a file for Abaqus or Ansys or as a STEP file; nothing is solved")
    p.add_argument("values", type=Path)
    p.add_argument("--program", required=True, choices=sorted(MODEL_FILES))
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("step", help="a flat panel read from a STEP file into a plate's size rows; nothing is changed")
    p.add_argument("file", type=Path)
    p.add_argument("--values", type=Path, required=True, help="the plate's rows as the workspace sends them for a check")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--limit-s", type=float, help="end this process after this many seconds, or this much processor time, whatever else "
                   "becomes of the process that started it (the API passes a little more than its own time allowed)")
    p = commands.add_parser("part-map", help="any part read from a STEP file into a part map: bodies, walls, holes, edges, joins; nothing is changed")
    p.add_argument("file", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--limit-s", type=float, help="end this process after this many seconds, or this much processor time (as for step)")
    p = commands.add_parser("part-draw", help="a part stated in sizes (JSON: anisotropy.drawn-part.v1 or v2) drawn as a STEP file and read into its part map")
    p.add_argument("request", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--limit-s", type=float, help="end this process after this many seconds, or this much processor time (as for step)")
    p = commands.add_parser("part-resize", help="a v2 part drawn again at other named sizes and its setup carried over (JSON: description, "
                            "sizes, setup?)")
    p.add_argument("request", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--limit-s", type=float, help="end this process after this many seconds, or this much processor time (as for step)")
    p = commands.add_parser("part-match", help="a read part held against library designs (JSON: part_map and designs): each design's sizes fitted, the first that fit redrawn and compared")
    p.add_argument("request", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--limit-s", type=float, help="end this process after this many seconds, as for part-map")
    p = commands.add_parser("part-setup", help="a part's setup checked against its part map (JSON: part_map and setup); nothing is changed")
    p.add_argument("request", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--limit-s", type=float, help="end this process after this many seconds, or this much processor time (as for step)")
    p = commands.add_parser("part-reading", help="a part's whole model read at once (JSON: part_map, setup, element_size_mm?); nothing is changed")
    p.add_argument("request", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--limit-s", type=float, help="end this process after this many seconds, or this much processor time (as for step)")
    p = commands.add_parser("part-solve", help="a part's surfaces solved as the part flow does from a request {step, part_map, setup}: part-result.json")
    p.add_argument("request", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--shell", choices=("calculix", "ours", "twin"), default=None,
                   help="the solver of the part's walls: left out, the part flow's (our own shell, CalculiX's for a part with a hole; "
                        "ADR-0182 amendment 4); CalculiX's composite shell; our own shell; or both on one mesh with the twin check (twin.json)")
    p.add_argument("--limit-s", type=float, help="end this process after this many seconds, or this much processor time (as for step)")
    p = commands.add_parser("wing-shape", help="a wing's shape built from its description (JSON), nothing meshed or written: wing-shape.json")
    p.add_argument("wing", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("place", help="a stored result's value at a place named in words (ADR-0181), as JSON; nothing is solved")
    p.add_argument("fields", type=Path, help="the result's fields file, as a run wrote it (or gzipped)")
    p.add_argument("--place", required=True, help="the place, as JSON (anisotropy_fea.places.value_at)")
    p.add_argument("--quantity", required=True, help="the quantity's name, e.g. U2, laminate_sigma_y, S11 or tangential")
    args = parser.parse_args()
    with enabled.every_test(args.every_test):
        answer_command(args)


def read_place(fields: Path, place: str, quantity: str) -> dict:
    """`place`: the result at `fields` read at `place` (JSON) for `quantity` (ADR-0181); a file or a place that cannot be read stops the
    tool with the reason."""
    try:
        found, asked = read_fields(str(fields)), json.loads(place)
    except (OSError, ValueError) as exc:
        sys.exit(f"studio_tool: the result or the place cannot be read: {exc}")
    return place_answer(found, asked, quantity)


def answer_command(args: argparse.Namespace) -> None:
    try:
        if args.command == "check":
            check(args.values, args.out, args.root)
        elif args.command == "coupons":
            print(json.dumps(coupons(args.root), indent=1, ensure_ascii=False))
        elif args.command == "values":
            print(json.dumps(values(args.coupon, args.root), indent=1, ensure_ascii=False))
        elif args.command == "live":
            live(args.values, args.out, args.root)
        elif args.command == "serve":
            serve(args.root)
        elif args.command == "import":
            imported(args.deck, args.units, args.out, args.name)
        elif args.command == "model":
            model_file(args.values, args.program, args.out, args.root)
        elif args.command == "step":
            hold_to(args.limit_s)
            step_read(args.file, args.values, args.out, args.root)
        elif args.command == "part-map":
            hold_to(args.limit_s)
            part_map_read(args.file, args.out)
        elif args.command == "part-draw":
            hold_to(args.limit_s)
            part_draw(args.request, args.out)
        elif args.command == "part-resize":
            hold_to(args.limit_s)
            part_resize(args.request, args.out)
        elif args.command == "part-match":
            hold_to(args.limit_s)
            part_match(args.request, args.out)
        elif args.command == "part-setup":
            hold_to(args.limit_s)
            part_setup_check(args.request, args.out)
        elif args.command == "part-reading":
            hold_to(args.limit_s)
            part_reading(args.request, args.out)
        elif args.command == "part-solve":
            hold_to(args.limit_s)
            part_solve(args.request, args.out, args.shell)
        elif args.command == "wing-shape":
            wing_shape(args.wing, args.out)
        elif args.command == "place":
            print(json.dumps(read_place(args.fields, args.place, args.quantity), ensure_ascii=False))
        elif args.command == "tow":
            answer = tow_answer(args.values)
            write_json(args.out / "tow.json", answer)
            print(f"{answer['checklist']['state']}: fibre tow record" + (f", {answer['result']['counts']['valid']} valid specimens" if answer["result"] else ""))
        else:
            fixtures(args.values, args.out, args.root)
    except (IntakeError, SpecError, KernelError, CasePageError) as exc:
        sys.exit(f"studio_tool: {exc}")


if __name__ == "__main__":
    main()
