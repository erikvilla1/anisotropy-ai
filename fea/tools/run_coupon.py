"""Take a coupon from its input form, its values file or its folder, to its package with one command (ADR-0049, ADR-0051).

    uv run python tools/run_coupon.py <filled form>.xlsx --run-by "<role>"   # a new coupon: its form is read first
    uv run python tools/run_coupon.py <values>.json --run-by "<role>"        # the same rows as the workspace sends them
    uv run python tools/run_coupon.py <coupon> --run-by "<role>"             # a coupon that has its specs, after an edit

Runs the steps of the case page's Rebuild section in order, with its placeholders filled: reads the input (as coupon_from_form.py),
writes the decks (as regenerate_decks.py --ccx), starts the next attempt (as new_attempt.py), solves the coupon with our engine
(build_model.py, without its drawings) while CalculiX solves the twin beside it (started on the twin's deck; run_calculix.py collects
it, ADR-0056 amendment 11) and writes the CalculiX record (record_from_dat.py).
That is the result: the progress file says it (`result`) before anything else is made, so the studio shows it while the rest is
built (ADR-0064). Then what is read beside it: the mesh convergence study (convergence_study.py; after the result since ADR-0064
amendment 3), the engine's drawings (build_model.py --drawings only) and the package (as docs/models/coupon.py). Last it adds the attempt's row to the case page's attempt log, a failed try included, refreshes the page's
result and lists the files to open. It stops at the first step before the result that fails and names it; a document that fails
after the result leaves the result standing, and the row and the outcome say which document is missing and why. CalculiX failing, or
its record, leaves our engine's result standing too: the run ends done with the second solver's check not run and why, and writes the
quality checks and the package with that check open (ADR-0064 amendment 4). Nothing is written before CalculiX
is found (ANISOTROPY_CCX or ccx on PATH) and the coupon's case page reads. An input that the setup check blocks is refused with the
failing items named, before anything is written.

Options: --machine (default: the operating system and the CalculiX version found), --replace (with an input: rewrite the specs of a
coupon that has them), --no-pdf (the package without its PDF, where Tectonic is missing or the PDF is written on request: the run
then keeps the report's LaTeX and figures as `document_source`, ADR-0064 amendment 3), --no-theory, --result <file> (the outcome
as JSON, for the API's coupon jobs), --progress <file> (the stage reached and the files made so far, rewritten after every step, for
the studio), --gate <file> (once the coupon is named and its specs are written, wait for this file before the attempt: `go` goes on,
any other text refuses the run with that text; the hosted tier's solver claims the coupon there, ADR-0056 amendment 3).
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import zipfile
import json
import math
import os
import platform
import re
import runpy
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from anisotropy_fea import __version__, bend_study, enabled, hole_study, paths, plate_study
from anisotropy_fea.standards.conformance import conformance
from anisotropy_fea.test_quantities import STRAIN_PROBES
from anisotropy_fea.attempts import AttemptError, attempt_number, attempts, start_attempt
from anisotropy_fea.calculix import FITTED_PLIES, MACHINE_MEMORY_VARIABLE, CalculixError, ccx_version, discard_ahead, find_ccx, start_calculix, twin_too_large
from anisotropy_fea.calculix_summary import calculix_summary, extensometer_of
from anisotropy_fea.case_pages import ATTEMPT_ROW, CasePageError, fill, page_blocks, read_case, reaction_difference, record_summary, rel
from anisotropy_fea.checks import setup_checklist
from anisotropy_fea.femodel import build_model
from anisotropy_fea.fields import run_answer
from anisotropy_fea.kept_solve import Kept, keep, kept_solve, model_digest
from anisotropy_fea.intake import VALUES_SUFFIX, IntakeError, convert, gauge_probes, read_input, values_of_spec
from anisotropy_fea.preview import preview_data
from anisotropy_fea.qa import qa_record, run_checks
from anisotropy_fea.quality import element_quality
from anisotropy_fea.spec import follows_shape, full_angles, load_spec

from regenerate_decks import regenerate  # noqa: E402  (tools share a folder)

TOLERANCE, FLOOR = 0.03, 0.02  # the CalculiX record's, as the case page's Rebuild section gives them (intake.next_commands)
LEFT_OUT = {  # why the record keeps the gauge probes only, in the words the coupons' records use
    "open_hole_tension": "gauge node and far element only: beside the hole the bilinear kernel element and S8R differ in the small components",
    None: "centre probe only: the near-grip element sits beside a tab line, where the two element types are not expected to agree in the small components",
}
COUPON_DOCUMENT = "anisotropy_models_coupon"  # docs/models/coupon.py, loaded under the name its tests use
INPUT_SUFFIXES = (".xlsx", VALUES_SUFFIX)
STAGES = ("the setup check", "the input", "the decks", "the attempt", "our engine", "CalculiX", "the CalculiX record", "the result",
          "the mesh study", "the drawings", "the package", "the outputs")
FOLLOWED_STAGE = "the followed solve"
# an open-hole coupon's hole rows refined until its answer settles, by our engine alone, before the decks are written (ADR-0030 amendment 13)
HOLE_STAGE = "the mesh round the hole"
HOLE_STUDY = "hole-study.json"  # the attempt's run/hole-study.json: every solve of that study, its estimate and the rows the run uses
# a bending coupon's mesh refined until its answer and its deflection settle, by our engine alone, before the decks (ADR-0030 amendment 16)
BEND_STAGE = "the mesh along the strip"
BEND_STUDY = "bend-study.json"  # the attempt's run/bend-study.json: every solve of that study, its estimates and the mesh the run uses
# a plate's mesh refined until its answer and its largest deflection settle, by our engine alone, before the decks (ADR-0030 amendment 17)
PLATE_STAGE = "the plate's mesh"
PLATE_STUDY = "plate-study.json"  # the attempt's run/plate-study.json: every solve of that study, its estimates and the mesh the run uses
# a plate with its shape followed (ADR-0142): CalculiX solves it once more after the linear check, and no study or report is made of it
FOLLOWED_STAGES = (*STAGES[:STAGES.index("the result")], FOLLOWED_STAGE, "the result", "the outputs")
FOLLOWED = "followed"  # the attempt's run/followed/: a plate solved with its shape followed (ADR-0142)
FOLLOWED_DOCUMENTS = "no report for a run with nonlinear geometry"  # the report and the mesh study describe a linear answer; the page reads these words
DOCUMENT_STAGES = STAGES[STAGES.index("the mesh study"):]  # after the result: made in the background of the studio's view (ADR-0064; the study since its amendment 3)
STUDIO = "studio"  # the attempt's run/studio/: the checklist and the preview the studio showed before the run, and the rows it ran on
SETUP_KEYS = ("checklist", "preview", "values")  # that folder's files by key: kept on a run's outputs whatever became of the run
TWIN_STEPS = ("CalculiX", "the CalculiX record")  # the second solver's check: its failure leaves our engine's result standing (ADR-0064 amendment 4)
NOT_RUN = "the second solver's check not run"  # how a result without that check begins; the page reads these words (lib/studio-copy.ts)
KILLED = re.compile(r"\(exit -9\)|exit -9\b|code (?:-9|137)\b|SIGKILL")  # a solver the system stopped: on our host, past its memory (gap 7 of B02)
KEPT_STEPS = {"our engine": "kernel", "CalculiX": "calculix", FOLLOWED_STAGE: FOLLOWED}  # the solvers' steps a kept solve stands in for, by its part (ADR-0234)
GATE_GO = "go"  # the word at the gate that lets a held run go on
GATE_POLL_S = 0.1
GATE_WAIT_S = 600.0  # a held run that hears nothing in this long is refused: whatever was to answer has gone


class Refused(ValueError):
    """The run cannot start; nothing was written."""


class StepFailed(RuntimeError):
    """A step stopped the run; the attempt's row says which."""

    coupon: str | None = None
    attempt: Path | None = None


@dataclass(frozen=True)
class Outcome:
    """What a finished run made: the attempt, the record's summary and every file to open, by key."""

    coupon: str
    attempt: Path
    result: str
    outputs: dict[str, Path]
    documents: str = "written"  # "written", or what is missing and why: a document can fail after the result stands (ADR-0064)
    result_at: float | None = None  # time.perf_counter() when the result was reported
    standard: dict | None = None  # the test standard named and the check's words on it (ADR-0072); None when the coupon names none
    answer: dict | None = None  # the answer in a few values, for a list of past runs (ADR-0109); None for a result without a criterion


class Progress:
    """The stage reached and the files made so far, written as JSON after every step when a path is given (the studio polls it)."""

    def __init__(self, path: Path | None):
        self.path = path
        self.stage: str | None = None
        self.done: list[str] = []
        self.outputs: dict[str, Path] = {}
        self.coupon: str | None = None
        self.attempt: Path | None = None
        self.held = False  # waiting at the gate (--gate)
        self.result: str | None = None  # the result's one line, once the solve and the record are done (ADR-0064)
        self.stages: tuple[str, ...] = STAGES  # the steps this run takes; a followed plate's are FOLLOWED_STAGES, known once its spec is written
        self.timings: dict[str, float] = {}  # the seconds each finished stage took, the evidence of where a job's time goes (ADR-0056 amendment 6)
        self._since: float | None = None

    def start(self, stage: str) -> None:
        now = time.monotonic()
        if self.stage is not None:
            self.done.append(self.stage)
            self.timings[self.stage] = round(now - (self._since if self._since is not None else now), 1)
        self._since = now
        self.stage = stage
        took = f" ({self.timings[self.done[-1]]:.1f} s for {self.done[-1]})" if self.done else ""
        print(f"\n== {stage}{took}", flush=True)
        self.write()

    def finish(self) -> None:
        """The last stage's time, once the run has ended one way or the other."""
        if self.stage is not None and self._since is not None and self.stage not in self.timings:
            self.timings[self.stage] = round(time.monotonic() - self._since, 1)
            self.write()

    def made(self, **outputs: Path) -> None:
        self.outputs.update({key: path for key, path in outputs.items() if path.exists()})
        self.write()

    def write(self) -> None:
        if self.path is None:
            return
        data = {"stage": self.stage, "done": list(self.done), "stages": list(self.stages), "outputs": {key: rel(p) for key, p in self.outputs.items()},
                "coupon": self.coupon, "attempt": None if self.attempt is None else rel(self.attempt), "held": self.held, "result": self.result,
                "timings": dict(self.timings)}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def calculix() -> str:
    """The version of the CalculiX this run will use; refused, before anything is written, when there is none."""
    ccx = find_ccx()
    if ccx is None:
        raise Refused("CalculiX not found: set ANISOTROPY_CCX or put ccx on PATH (docs/installation-fea-tools.md); nothing was written")
    version = ccx_version(ccx)
    if version is None:
        raise Refused(f"{ccx} printed no version for -v; nothing was written")
    return version


def refuse_hidden(name: str) -> None:
    """A coupon of a test the studio does not offer yet (ADR-0089) is not run: its spec's kind is read before anything is written."""
    spec_path = paths.ours(name) / f"{name}.toml"
    if not spec_path.is_file():
        return  # check_coupon has named what is missing
    try:
        enabled.refuse_hidden_kind(load_spec(spec_path).kind, name)
    except enabled.NotOffered as exc:
        raise Refused(str(exc)) from None


def check_coupon(name: str) -> None:
    """Both specs exist, and the case page reads with its attempt log level with the attempt folders, so the next row is the next folder."""
    folder = paths.local_test(name)
    ours = folder / paths.OURS
    missing = [p.name for p in (ours / f"{name}.toml", ours / f"{name}-nodal.toml") if not p.is_file()]
    if missing:
        raise Refused(f"{name}: no {', '.join(missing)} in {rel(ours)}; start the coupon from its input form")
    logged = read_case(folder).attempts
    found = attempts(name)
    if found and attempt_number(found[-1]) > logged:
        raise Refused(f"{name}: ours/runs/ holds {found[-1].name} but the attempt log ends at row {logged:02d}; "
                      f"add the missing rows to {rel(folder / 'README.md')} first (ADR-0039)")


def check_setup(source: str):
    """The studio's setup check on an input file (ADR-0051): refused, with the failing items named, when it blocks the run."""
    checklist, model, quality = setup_checklist(read_input(source), paths.LOCAL)
    if checklist.state == "blocked":
        failing = [f"{item.label}: {item.message}" for item in checklist.items if item.state in ("fail", "missing")]
        raise Refused("the setup check blocks the run: " + "; ".join(failing) + "; nothing was written")
    return checklist, model, quality


def wait_at_gate(gate: Path | None, progress: Progress) -> None:
    """With a gate file, the run holds twice: once before the coupon is named (the progress says `held` with no coupon), so the hosted
    tier's solver can bring its coupons level with the store under its naming lock before the naming reads them, and once when the
    coupon is named and its specs are written, before any attempt is numbered (ADR-0056 amendments 3 and 6). Each time the run waits
    until the file appears and reads it once: `go` goes on; any other text refuses the run with that text. The solver claims the
    coupon at the second hold, so two jobs never number attempts of one coupon at once."""
    if gate is None:
        return
    progress.held = True
    progress.write()
    deadline = time.monotonic() + GATE_WAIT_S
    while not gate.is_file():
        if time.monotonic() > deadline:
            raise Refused(f"no word at the gate {gate.name} in {GATE_WAIT_S:g} s; the run was not continued")
        time.sleep(GATE_POLL_S)
    word = gate.read_text(encoding="utf-8").strip()
    gate.unlink(missing_ok=True)  # read once: the next hold waits for a fresh word
    progress.held = False
    progress.write()
    if word != GATE_GO:
        raise Refused(word or "the gate refused the run")


STEP_PROCESS = "ANISOTROPY_STEP_PROCESS"  # "1": every step in a Python of its own, as before ADR-0049 amendment 1, to tell a step's fault from the run's


class Echo:
    """The console of a step run in this process: every write goes on to the run's console as it comes, and the last line that is not
    blank is kept, as the pipe of a step in its own Python was read. A script asking for UTF-8 is answered: the run's console is."""

    def __init__(self, stream):
        self.stream, self.last, self._line = stream, "", ""

    def write(self, text: str) -> int:
        self.stream.write(text)
        self._line += text
        *ended, self._line = self._line.split("\n")
        for line in ended:
            if line.strip():
                self.last = line.strip()
        if ended:
            self.stream.flush()
        return len(text)

    def flush(self) -> None:
        self.stream.flush()

    def reconfigure(self, **_) -> None:
        pass

    def last_words(self) -> str:
        return self._line.strip() or self.last

    def __getattr__(self, name: str):
        return getattr(self.stream, name)


def exit_code(exc: SystemExit) -> int:
    """The code a Python would end with on this SystemExit: 0 for none, the number given, or 1 with the message printed, as
    `raise SystemExit("why")` does."""
    if exc.code is None:
        return 0
    if isinstance(exc.code, int):
        return exc.code
    print(exc.code, file=sys.stderr)
    return 1


def script(step: str, args: list[str], cwd: Path) -> None:
    """One of our scripts, its output echoed to the console as it comes; a nonzero exit stops the run at `step`, and the message
    carries the script's own last words, so the job's message says what happened, not only the exit code. It runs in this process
    (ADR-0049 amendment 1): the analysis code is imported once per run, where a Python per step imported it five times, 2 to 4 s each;
    with ANISOTROPY_STEP_PROCESS=1 each step runs in a Python of its own, as before."""
    if os.environ.get(STEP_PROCESS) == "1":
        return script_process(step, args, cwd)
    path = Path(args[0])
    echo = Echo(sys.stdout)
    argv, here, search = sys.argv, os.getcwd(), list(sys.path)
    sys.argv = [str(path), *args[1:]]
    sys.path.insert(0, str(path.parent))  # as `python <script>` puts the script's folder first, for the neighbours it imports
    code = 0
    try:
        os.chdir(cwd)
        with contextlib.redirect_stdout(echo), contextlib.redirect_stderr(echo):
            try:
                runpy.run_path(str(path), run_name="__main__")
            except SystemExit as exc:
                code = exit_code(exc)
            except Exception:  # a Python of its own would print the traceback and end with 1
                traceback.print_exc()
                code = 1
    finally:
        sys.argv = argv
        sys.path[:] = search
        os.chdir(here)
        echo.flush()
    if code:
        last = echo.last_words()
        words = f": {last[:300]}" if last else ""
        raise StepFailed(f"{step}: {path.name} exited with code {code}{words}")


def script_process(step: str, args: list[str], cwd: Path) -> None:
    """`script` with the step in a Python of its own (ANISOTROPY_STEP_PROCESS=1), its output echoed line by line."""
    process = subprocess.Popen([sys.executable, *args], cwd=cwd, env={**os.environ, "PYTHONIOENCODING": "utf-8"}, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    last = ""
    assert process.stdout is not None
    for line in process.stdout:
        print(line, end="", flush=True)
        if line.strip():
            last = line.strip()
    process.wait()
    if process.returncode:
        words = f": {last[:300]}" if last else ""
        raise StepFailed(f"{step}: {Path(args[0]).name} exited with code {process.returncode}{words}")


def not_run_why(step: str, message: str) -> str:
    """Why the second solver's check was not run, in words a customer reads (no solver is named to them, ADR-0091): from the step that
    failed and its message. A solver the system stopped (SIGKILL, exit -9) is most likely past the memory of its machine: the largest
    models need more than the hosted solver's 8 GiB (B02's gap 7, 2026-12-02)."""
    if step == "the CalculiX record":
        return "its results could not be read"
    if KILLED.search(message):
        return "it was stopped before it finished, most likely because this model needs more memory than its machine has"
    if "did not finish" in message:
        return "it did not finish in the time a run is given"
    return "it stopped with an error on this model"


def too_large_why(need: float, room: float) -> str:
    """Why the second solver's check was not started, in words a customer reads (ADR-0064 amendment 5): the memory it would need and
    what its machine leaves it beside our engine."""
    if math.isinf(need):
        return f"its memory has not been measured on more than {FITTED_PLIES} plies, so it was not started"
    return f"this model needs about {need:.1f} GB of memory for it, more than the {room:.1f} GB its machine has left for it, so it was not started"


def study_of(path: Path) -> dict | None:
    """The run's mesh convergence study as tools/convergence_study.py wrote it, for the package to print instead of solving it again
    (ADR-0064 amendment 1); None when the run has none, and the package then solves it itself."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def package(name: str, pdf: bool, theory: bool, attempt: str | None = None, study: dict | None = None, not_run: str | None = None) -> Path:
    """The coupon's document and package, built in this process so that they read the coupon where this run wrote it; returns the
    package folder, which docs/models/coupon.py names by the day it is built. `attempt` is this run's, which the package names as the one
    it delivers: its results are this run's, not the case page's accepted attempt (on a new coupon, the reading of its input). `study`
    is this run's convergence study, which the document prints as it is. `not_run`, why the second solver's check was not run: the
    document is then built without a CalculiX record, with that check open (ADR-0064 amendment 4)."""
    module = sys.modules.get(COUPON_DOCUMENT)
    if module is None:
        spec = importlib.util.spec_from_file_location(COUPON_DOCUMENT, paths.ROOT / "docs" / "models" / "coupon.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[COUPON_DOCUMENT] = module
        spec.loader.exec_module(module)
    try:
        _, folder = module.build_document(module.sources(name, paths.LOCAL, not_run=not_run), pdf=pdf, theory=theory, attempt=attempt, study=study)
    except SystemExit as exc:  # the document code stops with a message, as a script does
        raise StepFailed(f"the package: {exc}") from None
    except Exception as exc:  # any other failure of the document is reported on the run, which stands (ADR-0064), and names the error
        raise StepFailed(f"the package: {type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else 'no message'}") from exc
    return folder


def settle_hole(spec: Path, progress: Progress) -> dict | None:
    """An open-hole coupon's hole rows refined until its answer settles (ADR-0030 amendment 13), by our engine alone, before the decks:
    the main spec then states the rows the answer settled on, or the finest the element limit allows when it did not, so the answer,
    the fields and the files for Abaqus and Ansys are on that mesh. The twin keeps the rows as built: it checks that CalculiX and our
    engine solve one model alike (on the study's first mesh), not the mesh. None for any other coupon."""
    loaded = load_spec(spec)
    if loaded.kind != "open_hole_tension" or not hole_study.applies(loaded) or follows_shape(loaded):
        return None
    at = progress.stages.index("the decks")
    progress.stages = (*progress.stages[:at], HOLE_STAGE, *progress.stages[at:])
    progress.start(HOLE_STAGE)
    study = hole_study.settle(loaded)
    # with no criterion the study settles the peak stress at the hole, in the spec's stress units (amendment 14)
    what, reading = ("the peak stress at the hole", "peak stress") if study.get("on") == "peak" else ("the answer", "factor")
    for entry in study["solves"]:
        print(f"  {entry['nodes']} nodes round the hole, {entry['rings']} rings, a ring of {entry['ring']:g} radii, {entry['elements']:,} elements: "
              f"{reading} {entry['factor']:.6g} ({entry['seconds']:.1f} s)", flush=True)
    for check in study.get("ring_checks", []):  # the ring checked on the settled rows (amendment 15)
        print(f"  ring check: {check['ring']:g} radii, then {check['wider']:g}: " + (f"moved {check['move']:.3%}" if "move" in check else check["why"])
              if check.get("wider") else f"  ring check: {check['why']}", flush=True)
    if study.get("applies"):
        found = study["estimate"] or {}
        left = found.get("left")
        rows = study["rows"]
        print(f"{what} {'settled' if study['settled'] else 'did not settle'} on {rows['nodes']} nodes and {rows['rings']} rings, a ring of "
              f"{rows['ring']:g} radii" + ("" if left is None else f": the error left estimated at {left:.3%}"), flush=True)
        hole = loaded.mesh.hole
        if (rows["nodes"], rows["rings"], rows["ring"]) != (hole.circumferential, hole.radial_layers, hole.ring_ratio):
            write_whole(spec, hole_study.with_rows(spec.read_text(encoding="utf-8"), rows))
    else:
        print(f"the hole's rows are not refined: {study['why']}", flush=True)
    return study


def settle_bending(spec: Path, progress: Progress) -> dict | None:
    """A bending coupon's mesh refined until its answer and its deflection settle (ADR-0030 amendment 16), by our engine alone, before
    the decks, as an open-hole coupon's rows are (`settle_hole`): the main spec then states the columns and rows the study settled on,
    or the finest the element limit allows when it did not. The twin keeps the mesh as built. None for any other coupon."""
    loaded = load_spec(spec)
    if not bend_study.applies(loaded) or follows_shape(loaded):
        return None
    at = progress.stages.index("the decks")
    progress.stages = (*progress.stages[:at], BEND_STAGE, *progress.stages[at:])
    progress.start(BEND_STAGE)
    study = bend_study.settle(loaded)
    what = "the peak stress on the nose's line" if study.get("on") == "peak" else "the answer"
    bend = "force on the nose" if study.get("bend") == "force" else "deflection"
    for entry in study["solves"]:
        print(f"  {entry['nx']} columns, {entry['rows']} rows, {entry['elements']:,} elements: {'peak stress' if study.get('on') == 'peak' else 'factor'} "
              f"{entry['factor']:.6g}, {bend} {entry['bend_value']:.6g} ({entry['seconds']:.1f} s)", flush=True)
    if study.get("applies"):
        left = study.get("left")
        print(f"{what} and the {bend} {'settled' if study['settled'] else 'did not settle'} on {study['mesh']['nx']} columns and "
              f"{study['mesh']['rows']} rows" + ("" if left is None else f": the error left estimated at {left:.3%}"), flush=True)
        if (study["mesh"]["nx"], list(study["mesh"]["y_seeds"])) != (int(loaded.mesh.nx), [int(n) for n in loaded.mesh.y_seeds]):
            write_whole(spec, bend_study.with_mesh(spec.read_text(encoding="utf-8"), study["mesh"]))
    else:
        print(f"the strip's mesh is not refined: {study['why']}", flush=True)
    return study


def settle_plate(spec: Path, progress: Progress, kept: Kept | None = None) -> dict | None:
    """A plate's mesh refined until its answer and its largest deflection settle (ADR-0030 amendment 17), by our engine alone, before the
    decks, as a bending coupon's is (`settle_bending`): the main spec then states the columns and rows the study settled on, or the
    finest the element limit allows when it did not. The twin keeps the mesh as built. None for any other model. The study of a kept
    solve of the same model is that solve's (ADR-0234)."""
    loaded = load_spec(spec)
    if not plate_study.applies(loaded) or follows_shape(loaded):
        return None
    at = progress.stages.index("the decks")
    progress.stages = (*progress.stages[:at], PLATE_STAGE, *progress.stages[at:])
    progress.start(PLATE_STAGE)
    study = kept.plate_study if kept is not None and kept.plate_study is not None else plate_study.settle(loaded)
    what = "the peak stress along the fibres" if study.get("on") == "peak" else "the answer"
    for entry in study["solves"]:
        print(f"  {entry['nx']} columns, {entry['ny']} rows, {entry['elements']:,} elements: {'peak stress' if study.get('on') == 'peak' else 'factor'} "
              f"{entry['factor']:.6g}, largest deflection {entry['deflection']:.6g} ({entry['seconds']:.1f} s)", flush=True)
    if study.get("applies"):
        left = study.get("left")
        print(f"{what} and the largest deflection {'settled' if study['settled'] else 'did not settle'} on {study['mesh']['nx']} columns and "
              f"{study['mesh']['ny']} rows" + ("" if left is None else f": the error left estimated at {left:.3%}")
              + ("; the answer grows at a corner of the supports" if study.get("corner") else ""), flush=True)
        if (study["mesh"]["nx"], study["mesh"]["ny"]) != (int(loaded.mesh.nx), int(loaded.mesh.ny)):
            write_whole(spec, plate_study.with_mesh(spec.read_text(encoding="utf-8"), study["mesh"]))
    else:
        print(f"the plate's mesh is not refined: {study['why']}", flush=True)
    return study


def write_whole(path: Path, text: str) -> None:
    """A file a reader may open while the run goes on (the fields the page shows), written whole: to a neighbour, then moved into
    place, so nobody reads half of it."""
    draft = path.with_name(path.name + ".draft")
    draft.write_text(text, encoding="utf-8")
    os.replace(draft, path)


def beside(fields_path: Path, record: Path, twin: Path | None = None) -> None:
    """CalculiX's reaction, gauge ply stresses and .frd peaks written into the fields file's summary as `calculix`, so the page shows
    them beside ours from the one file it reads (ADR-0030 amendment 6); with the twin's spec, its chord modulus too (ADR-0072)."""
    try:
        data = json.loads(fields_path.read_text(encoding="utf-8"))
        data["summary"]["calculix"] = calculix_summary(record, data["units"], extensometer_of(load_spec(twin)) if twin is not None else None)
        write_whole(fields_path, json.dumps(data))
        print(f"written    {rel(fields_path)} (CalculiX's numbers beside ours)")
    except (OSError, ValueError, KeyError) as exc:  # the page then shows ours alone, and says nothing of CalculiX's; the record itself stands
        print(f"CalculiX's numbers were not written beside ours in {rel(fields_path)}: {str(exc).splitlines()[0]}")


def convergence_into(fields_path: Path, study_path: Path) -> None:
    """The mesh convergence study written into the fields file's summary as `convergence` (ADR-0068), so the page shows which numbers
    settle as the mesh is refined from the one file it reads."""
    try:
        data = json.loads(fields_path.read_text(encoding="utf-8"))
        data["summary"]["convergence"] = json.loads(study_path.read_text(encoding="utf-8"))
        write_whole(fields_path, json.dumps(data))
        print(f"written    {rel(fields_path)} (the mesh convergence study in the summary)")
    except (OSError, ValueError, KeyError) as exc:  # the page then shows the result without the study; the study file itself stands
        print(f"the convergence study was not written into {rel(fields_path)}: {str(exc).splitlines()[0]}")


def add_row(folder: Path, cells: list[str]) -> None:
    """The attempt's row, after the last row of the case page's attempt log."""
    readme = folder / "README.md"
    text = readme.read_text(encoding="utf-8").replace("\r\n", "\n")
    start = text.index("\n## Attempt log\n")
    end = text.find("\n## ", start + 1)
    last = list(ATTEMPT_ROW.finditer(text, start, len(text) if end < 0 else end))[-1]
    after = text.find("\n", last.start()) + 1 or len(text)
    row = "| " + " | ".join(cell.replace("|", "/") for cell in cells) + " |\n"
    readme.write_text(text[:after] + row + text[after:], encoding="utf-8", newline="\n")


def refresh_page(folder: Path) -> None:
    """The case page's generated blocks, rewritten from the record as tools/case_pages.py would."""
    readme = folder / "README.md"
    text = readme.read_text(encoding="utf-8").replace("\r\n", "\n")
    readme.write_text(fill(text, page_blocks(folder, text), readme), encoding="utf-8", newline="\n")


def write_studio(out: Path, checklist, model, quality) -> dict[str, Path]:
    """The checklist and the preview of this attempt's input, in run/studio/, so the attempt keeps what the studio showed."""
    out.mkdir(parents=True, exist_ok=True)
    written = {}
    if checklist is not None:
        path = out / "checklist.json"
        path.write_text(json.dumps(checklist.as_dict(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        written["checklist"] = path
    if model is not None:
        path = out / "preview.json"
        path.write_text(json.dumps(preview_data(model, quality), indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        written["preview"] = path
    return written


def start_ahead(twin: Path, folder: Path) -> None:
    """CalculiX started on the twin's deck as "the decks" wrote it, so that it solves beside our engine and its step collects what it
    wrote (`calculix.run_calculix`; ADR-0056 amendment 11). Nothing is started for a step in a Python of its own, without the deck or
    without the solver: the step then runs the solver itself, or says what is missing, as before."""
    deck = paths.deck_path(twin, "ccx")
    try:
        if os.environ.get(STEP_PROCESS) == "1" or not deck.is_file() or find_ccx() is None:
            return
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / deck.name
        target.write_text(deck.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        start_calculix(target, threads=os.cpu_count() or 1, ahead=True)  # every core for the assembly, one for SPOOLES (ADR-0056 amendments 6 and 7)
        print(f"CalculiX started on {rel(target)}, beside our engine")
    except (OSError, CalculixError) as exc:  # the step runs it and reports the fault where it belongs
        print(f"CalculiX was not started ahead: {str(exc).splitlines()[0]}")


def mesh_study(name: str, out: Path, spec: Path, progress: Progress, kept: Kept | None = None) -> Path | None:
    """After the result (ADR-0064 amendment 3): the mesh convergence study, written into the fields the result shows; returns its file,
    or None when it was not written. A reading beside the result, never a reason to stop the run (ADR-0068)."""
    study, fields = out / "kernel" / f"{name}-convergence.json", out / "kernel" / f"{name}-fields.json"
    progress.start("the mesh study")
    if kept is not None and study.is_file():  # laid in with the solve, and in its fields already (ADR-0234)
        progress.made(convergence=study, fields=fields)
        return study
    try:
        script("the mesh study", [str(paths.FEA / "tools/convergence_study.py"), str(spec), "--out", str(study)], paths.FEA)
    except StepFailed as exc:
        print(f"{exc}; the run goes on without the mesh study")
    if not study.is_file():
        return None
    convergence_into(fields, study)
    progress.made(convergence=study, fields=fields)
    return study


def write_qa(path: Path, checklist, record: Path | None, study: Path | None, not_run: str | None = None, fields: Path | None = None,
             hole: dict | None = None, bend: dict | None = None, plate: dict | None = None) -> Path | None:
    """The run's quality checks and its verdict (ADR-0137), from the setup checklist, the CalculiX record and the mesh study the run
    made, or why the second solver's check was not run (ADR-0064 amendment 4), a shell's thickness from its fields (ADR-0053 amendment
    5), an open-hole coupon's study of the rows round its hole (ADR-0030 amendment 13), a bending coupon's study of its mesh (amendment
    16) and a plate's (amendment 17); returns the file, or None when it could not be written. A reading beside the result, never a reason to stop the run."""
    try:
        data = json.loads(study.read_text(encoding="utf-8")) if study is not None else None
        summary = json.loads(fields.read_text(encoding="utf-8")).get("summary", {}) if fields is not None and fields.is_file() else {}
        written = qa_record(run_checks(None if checklist is None else checklist.as_dict(), record, data if isinstance(data, dict) else None,
                                       not_run, thickness=summary.get("shell_thickness"), hole=hole, bend=bend, plate=plate))
        path.write_text(json.dumps(written, indent=1, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
        print(f"written    {rel(path)} (the quality checks: {written['verdict']})")
        return path
    except Exception as exc:  # whatever fails here, the result already stands: the run goes on without its checks
        print(f"the quality checks were not written: {type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else path.name}")
        return None


def report_source(name: str, target: Path) -> Path:
    """The report as LaTeX with the figures it names, one zip in the attempt's run folder: what its PDF is typeset from when someone
    asks for it, for a run that wrote none (ADR-0064 amendment 3). The coupon's latex/ folder is rewritten by its next attempt; this is
    the attempt's own copy."""
    folder = paths.latex(name)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(folder / f"{name}.tex", f"{name}.tex")
        for figure in sorted((folder / "figures").glob("*")):
            if figure.is_file():
                archive.write(figure, f"figures/{figure.name}")
    return target


def run(source: str, run_by: str, machine: str | None = None, replace: bool = False, pdf: bool = True, theory: bool = True,
        progress: Progress | None = None, gate: Path | None = None, keep_in: Path | None = None, kept_in: Path | None = None) -> Outcome:
    """Every step for one coupon, from a filled-in form (.xlsx), a values file (.json) or the name of a coupon that has its specs.
    With `gate`, the run waits there once the coupon is named, before the decks and the attempt (`wait_at_gate`). A plate's solve is
    left in `keep_in` for the next identical run, and taken from `kept_in` when that holds the solve of this very model (ADR-0234): the
    solvers' steps then lay its files in, and every other step runs as ever."""
    progress = progress or Progress(None)
    day = date.today().isoformat()
    version = calculix()
    machine = machine or f"{platform.system()} {platform.release()}, CalculiX {version}"
    checklist = model = quality = None
    if source.lower().endswith(INPUT_SUFFIXES):
        progress.start("the setup check")
        checklist, model, quality = check_setup(source)
        wait_at_gate(gate, progress)  # the first hold: the solver syncs its coupons under the naming lock before the naming reads them
        progress.start("the input")
        intake = convert(source, root=paths.LOCAL, day=day, replace=replace)
        for path in intake.written:
            print(f"written    {rel(path)}")
        name = intake.designation.name
    else:
        wait_at_gate(gate, progress)  # the first hold, before the coupon's folder is read
        name = source
    progress.coupon = name
    check_coupon(name)
    refuse_hidden(name)  # one workflow first: a stored coupon of a hidden test is kept, not run (ADR-0089)
    wait_at_gate(gate, progress)
    folder = paths.local_test(name)
    spec, twin = paths.ours(name) / f"{name}.toml", paths.ours(name) / f"{name}-nodal.toml"
    if model is None:  # a coupon run on its specs: the preview of the model as the specs stand
        loaded = load_spec(spec)
        model = build_model(loaded)
        quality = element_quality(model.mesh.xy, model.mesh.corners)
    hole = settle_hole(spec, progress)  # before the decks, so every file of the run is on the rows it settled on (ADR-0030 amendment 13)
    bend = settle_bending(spec, progress)  # before the decks too, so every file of the run is on the mesh it settled on (amendment 16)
    is_plate = load_spec(spec).kind == "plate"
    digest = model_digest(spec, twin) if is_plate and (keep_in is not None or kept_in is not None) else None
    kept = None if digest is None else kept_solve(kept_in, digest)
    plate = settle_plate(spec, progress, kept)  # and a plate's (amendment 17)
    progress.start("the decks")
    for path in (spec, twin):
        for line in regenerate(path, ccx=True):
            print(line)
    progress.start("the attempt")
    attempt, deleted = start_attempt(name, day)
    for path in deleted:
        print(f"deleted {rel(path)} (a later attempt has a run of the same kind)")
    number, out = attempt_number(attempt), attempt / "run"
    progress.attempt = attempt
    print(f"attempt folder: {rel(attempt)}")
    progress.made(**write_studio(out / STUDIO, checklist, model, quality))
    hole_path = None
    if hole is not None:
        hole_path = out / HOLE_STUDY
        hole_path.write_text(json.dumps(hole, indent=1) + "\n", encoding="utf-8", newline="\n")
        progress.made(hole_study=hole_path)
    bend_path = None
    if bend is not None:
        bend_path = out / BEND_STUDY
        bend_path.write_text(json.dumps(bend, indent=1) + "\n", encoding="utf-8", newline="\n")
        progress.made(bend_study=bend_path)
    plate_path = None
    if plate is not None:
        plate_path = out / PLATE_STUDY
        plate_path.write_text(json.dumps(plate, indent=1) + "\n", encoding="utf-8", newline="\n")
        progress.made(plate_study=plate_path)
    rows = rows_of_run(spec, out / STUDIO / "values.json")
    if rows is not None:
        progress.made(values=rows)
    record = paths.verification(name) / f"{name}-calculix.toml"
    twin_spec = load_spec(twin)
    kind = twin_spec.kind
    nodes, elements = gauge_probes(kind)
    nodes = (*nodes, *(name for name in STRAIN_PROBES if name in twin_spec.probes.nodes))  # the strain measurement's ends (ADR-0072)
    notes = f"written by fea/tools/run_coupon.py, attempt {number:02d}; {LEFT_OUT.get(kind, LEFT_OUT[None])}"
    if twin_spec.loading is not None and twin_spec.loading.rigid_grip:  # ADR-0030 amendment 7
        notes += "; the coupon states a force: CalculiX's top grip is moved by the travel our kernel finds for it, and its reaction is what it carries there"
    steps = [
        ("our engine", [str(paths.FEA / "examples/build_model.py"), str(spec), "--out", str(out / "kernel"), "--drawings", "without",
                        *(["--hole-study", str(hole_path)] if hole_path is not None else []), *(["--bend-study", str(bend_path)] if bend_path is not None else []),
                        *(["--plate-study", str(plate_path)] if plate_path is not None else [])],
         {"kernel_summary": out / "kernel" / "summary.txt", "fields": out / "kernel" / f"{name}-fields.json",
          "explanation": out / "kernel" / f"{name}-explanation.json"}),
        ("CalculiX", [str(paths.FEA / "examples/run_calculix.py"), str(twin), "--out", str(out / "calculix")],
         {"prepomax_deck": out / "calculix" / f"{name}-nodal-ccx.inp", "prepomax_results": out / "calculix" / f"{name}-nodal-ccx.frd",
          "calculix_console": out / "calculix" / f"{name}-nodal-ccx.log", "calculix_status": out / "calculix" / f"{name}-nodal-ccx.sta"}),
        ("the CalculiX record", [str(paths.FEA / "tools/record_from_dat.py"), str(twin), str(out / "calculix" / f"{name}-nodal-ccx.dat"),
                                 "--version", version, "--run-by", run_by, "--machine", machine, "--tolerance", str(TOLERANCE), "--floor", str(FLOOR),
                                 "--node-probes", *nodes, "--element-probes", *elements, "--notes", notes, "--out", str(record)],
         {"record": record}),
    ]
    followed = follows_shape(load_spec(spec))  # a plate whose shape is followed as the load rises (ADR-0142)
    shown = out / FOLLOWED if followed else out / "kernel"  # whose fields and sentences the result shows
    if followed:
        progress.stages = FOLLOWED_STAGES
        steps[0][2].pop("fields"), steps[0][2].pop("explanation")  # the page reads the fields as soon as a run names them: a followed run names its own
        # the linear steps stay: our kernel and CalculiX's linear step on the same model are the check of the model itself, and the linear
        # answer is what the followed one is set beside. CalculiX then solves it again with the shape followed, and that is the result.
        steps.append((FOLLOWED_STAGE, [str(paths.FEA / "tools/follow_plate.py"), str(spec), "--out", str(out / FOLLOWED)],
                      {"fields": shown / f"{name}-fields.json", "explanation": shown / f"{name}-explanation.json",
                       "calculix_console": shown / "followed.log", "calculix_status": shown / "followed.sta"}))
    what = (f"`fea/tools/run_coupon.py`, run by {run_by}: the decks, our engine on `{spec.name}`, CalculiX {version} on `{twin.name}`, "
            + ("the CalculiX record and the same plate with its shape followed, by CalculiX" if followed else "the CalculiX record and the package"))
    answer = ([("prepomax_deck", "the followed plate as CalculiX solved it: open in PrePoMax (File, Import)", out / FOLLOWED / "followed.inp")] if followed else [
        ("prepomax_deck", "open in PrePoMax (File, Import)", out / "calculix" / f"{name}-nodal-ccx.inp"),
        ("prepomax_results", "its results in PrePoMax (File, Open results)", out / "calculix" / f"{name}-nodal-ccx.frd"),
    ]) + [  # the result: what the studio shows once it is reported
        ("kernel_summary", "our engine: the summary, first-ply failure included" + (" (the linear answer)" if followed else ""), out / "kernel" / "summary.txt"),
        ("fields", ("the shape followed by CalculiX" if followed else "our engine") + ": every field and the summary, for the studio's viewer",
         shown / f"{name}-fields.json"),
        ("explanation", ("the shape followed by CalculiX" if followed else "our engine") + ": the explanation of the result", shown / f"{name}-explanation.json"),
        ("record", "the CalculiX record" + (" (the linear check of the model)" if followed else ""), record),
    ] + [(key, {"checklist": "the setup check of this attempt's input", "preview": "the model the studio showed before the run",
                "values": "the rows of this run, as the studio edits them"}[key], path)
         for key, path in progress.outputs.items() if key in SETUP_KEYS]
    if hole_path is not None:  # the study of the hole's rows the answer is on (ADR-0030 amendment 13)
        answer.append(("hole_study", "our engine: the mesh round the hole, refined until " + ("the peak stress at the hole" if hole.get("on") == "peak"
                       else "the answer") + " settled", hole_path))
    if bend_path is not None:  # the study of the strip's mesh the answer is on (ADR-0030 amendment 16)
        answer.append(("bend_study", "our engine: the mesh along the strip, refined until " + ("the peak stress on the nose's line" if bend.get("on") == "peak"
                       else "the answer") + " and " + ("the force on the nose" if bend.get("bend") == "force" else "the deflection") + " settled", bend_path))
    if plate_path is not None:  # the study of the plate's mesh the answer is on (ADR-0030 amendment 17)
        answer.append(("plate_study", "our engine: the plate's mesh, refined until " + ("the peak stress along the fibres" if plate.get("on") == "peak"
                       else "the answer") + " and the largest deflection settled", plate_path))
    # why the second solver's check was not run: it alone failed (ADR-0064 amendment 4), or it would need more memory than this machine
    # gives it and is not started (amendment 5); a followed plate's answer is CalculiX's own, and its own limits judge it (ADR-0142)
    over = None if followed else twin_too_large(model.mesh.element_count, len(full_angles(load_spec(spec))))
    not_run = None if over is None else too_large_why(*over)
    if over is None and kept is None:
        start_ahead(twin, out / "calculix")  # CalculiX beside our engine; its step collects it (ADR-0056 amendment 11)
    elif over is not None:
        print(f"CalculiX is not started: {too_large_why(*over)} ({MACHINE_MEMORY_VARIABLE}); our engine's result stands without the "
              "second solver's check", flush=True)
    try:
        for step, args, made in steps:
            if not_run is not None and step in TWIN_STEPS:
                continue  # no record of a solver that did not finish
            progress.start(step)
            try:
                laid = False
                if kept is not None and step in KEPT_STEPS:
                    try:
                        kept.lay_in(KEPT_STEPS[step], out, name, spec, twin)
                        laid = True
                    except OSError:  # a file of it cannot be read or written: this model is solved here from this step on
                        kept = None
                if not laid:
                    script(step, args, paths.FEA)
                if step == "the CalculiX record" and kept is None:  # a kept solve's fields hold them already
                    beside(out / "kernel" / f"{name}-fields.json", record, twin)  # CalculiX's numbers into the fields the result shows (ADR-0030 amendment 6)
            except StepFailed as exc:
                if followed or step not in TWIN_STEPS:  # our engine's failure is the result's; a followed plate's answer is CalculiX's own (ADR-0142)
                    raise
                not_run = not_run_why(step, str(exc))
                print(f"{exc}\nThe second solver's check is not run ({not_run}); our engine's result stands and the run goes on", flush=True)
            finally:  # what the step wrote stays reported, a failed step's deck and console included
                progress.made(**made)
        if not_run is not None:
            answer = twin_not_run(answer, record, out / "calculix" / f"{name}-nodal-ccx.log", progress)
        progress.start("the result")
        missing = [path for _, _, path in answer if not path.exists()]
        if missing:
            raise StepFailed(f"the result: {', '.join(rel(path) for path in missing)} not written")
        result = outcome_line(folder) if not_run is None else f"{NOT_RUN}: {not_run}"
        if followed:
            result = f"nonlinear geometry, the shape followed by CalculiX {version}; on the linear check of the model, {result}"
        short = answer_of_run(shown / f"{name}-fields.json")
    except StepFailed as exc:
        add_row(folder, [f"{number:02d}", day, what, "--", f"stopped at {exc}", f"`ours/runs/{attempt.name}/run/`"])
        exc.coupon, exc.attempt = name, attempt
        raise
    finally:
        discard_ahead()  # a run that stopped before its CalculiX step leaves no solver running
    progress.result, result_at = result, time.perf_counter()
    progress.made(**{key: path for key, _, path in answer})
    print(f"\nResult: attempt {number:02d} of {name}: {result}." + ("" if followed else " The mesh study, the drawings and the package follow."), flush=True)
    def keep_solve() -> None:
        """This plate's solve left for the next identical run, once every solver it needs has run on it."""
        if keep_in is None or digest is None or kept is not None or (not_run is not None and over is None):
            return
        try:
            keep(keep_in, out, name, spec, twin, digest, plate)
        except OSError as exc:  # the disk's: the run stands, and the next one solves its own
            print(f"the solve was not kept: {exc.strerror}", flush=True)

    if followed:  # the mesh study and the report are our linear kernel's: beside a followed answer they would describe another one
        progress.start("the outputs")
        keep_solve()
        opens, documents, delivered = [], FOLLOWED_DOCUMENTS, None
    else:
        study = mesh_study(name, out, spec, progress, kept)
        if study is not None:
            keep_solve()
            answer.append(("convergence", "our engine: the mesh convergence study", study))
        qa = write_qa(out / "qa.json", checklist, record, study, not_run, fields=out / "kernel" / f"{name}-fields.json", hole=hole,
                      bend=bend, plate=plate)  # the linear answer's checks, as the study's (ADR-0137)
        if qa is not None:
            answer.append(("qa", "the run's quality checks and its verdict", qa))
            progress.made(qa=qa)
        opens, documents, delivered = documents_of(name, out, spec, pdf, theory, progress, f"{number:02d}", not_run)
    evidence = f"`ours/runs/{attempt.name}/run/`" + ("" if not_run is not None else f"; `ours/{paths.VERIFICATION}/{record.name}`") + ("" if delivered is None else f"; `{paths.DOCUMENTS}/{delivered.name}/`")
    written = ("package written" if pdf else "package written without its PDF") if documents == "written" else documents
    add_row(folder, [f"{number:02d}", day, what, result, written, evidence])
    refresh_page(folder)
    opens = [(key, label, path) for key, label, path in opens if path.exists()] + answer
    outputs = {key: path for key, _, path in opens}
    progress.outputs = {key: path for key, path in progress.outputs.items() if key in outputs or key in SETUP_KEYS}  # the console and status files are kept only for a run that failed
    progress.made(**outputs)
    print(f"\nDone: attempt {number:02d} of {name}; its row is in {rel(folder / 'README.md')}. {result}.")
    if documents != "written":
        print(f"The documents: {documents}")
    for _, label, path in opens:
        print(f"  {label:52} {rel(path)}")
    if not_run is None and not record.with_suffix(".md").is_file():
        print(f"Next, by hand: the record's reading, {rel(record.with_suffix('.md'))}: what the numbers show (ADR-0031); the local tests "
              "name a record without one")
    judged = conformance(load_spec(spec))
    standard = None if judged is None else {"designation": judged.profile.designation, "words": judged.words(), "deviations": len(judged.deviations),
                                            "advisories": len(judged.advisories)}
    return Outcome(name, attempt, result, outputs, documents, result_at, standard, short)


def twin_not_run(answer: list[tuple[str, str, Path]], record: Path, console: Path, progress: Progress) -> list[tuple[str, str, Path]]:
    """The files of a run whose second solver did not finish (ADR-0064 amendment 4): no record and no CalculiX results among them, and
    the solver's console, which says why it stopped. The coupon's record, when there is one, is an earlier attempt's, written from decks
    this attempt has rewritten: it is removed, so that nothing reads it as this attempt's."""
    if record.is_file():
        record.unlink()
        print(f"removed    {rel(record)} (an earlier attempt's record; this attempt has none)")
    for key in ("record", "prepomax_results"):
        progress.outputs.pop(key, None)
    kept = [(key, label, path) for key, label, path in answer if key not in ("record", "prepomax_results") and (key != "prepomax_deck" or path.exists())]
    return kept + ([("calculix_console", "the second solver's console: why it stopped", console)] if console.is_file() else [])


def rows_of_run(spec: Path, path: Path) -> Path | None:
    """The rows of this attempt as the studio edits them (`intake.values_of_spec`), written into the attempt before anything runs, so a
    past run is reopened with the rows it ran on, whatever the coupon's spec has become since (ADR-0109). None for a spec the form cannot
    state: the run goes on without them."""
    try:
        values = values_of_spec(load_spec(spec))
    except (IntakeError, ValueError) as exc:
        print(f"the rows of this run are not kept: {str(exc).splitlines()[0]}")
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return path


def answer_of_run(fields: Path) -> dict | None:
    """The answer in a few values, picked from the summary our engine wrote (`fields.run_answer`); None when the fields hold none."""
    try:
        return run_answer(json.loads(fields.read_text(encoding="utf-8"))["summary"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"the answer is not kept with the run: {type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else fields.name}")
        return None


def outcome_line(folder: Path) -> str:
    """The result's one line, from the CalculiX record: how many recorded values agree, and our reaction against the second solver's.
    The job's message and result carry it to the API's clients, so the solver is not named (ADR-0091)."""
    rows, _ = record_summary(folder)
    reaction = reaction_difference(rows)  # the moving grip's, or under a force the held grip's (ADR-0030 amendment 7)
    return f"{sum(r.agrees for r in rows)} of {len(rows)} recorded values agree with the second solver" + (
        f"; our reaction {reaction} from the second solver's" if reaction else "")


def documents_of(name: str, out: Path, spec: Path, pdf: bool, theory: bool, progress: Progress,
                 attempt: str | None = None, not_run: str | None = None) -> tuple[list[tuple[str, str, Path]], str, Path | None]:
    """After the result (ADR-0064): our engine's drawings and the package, with the second solver's check open when it was not run
    (`not_run`, its amendment 4). Returns the files to open, "written" or what is missing and why, and the package folder when it was
    built. A failure here is reported, not raised: the result already stands."""
    kernel = out / "kernel"
    opens: list[tuple[str, str, Path]] = []
    failed: list[str] = []
    progress.start("the drawings")
    try:
        script("the drawings", [str(paths.FEA / "examples/build_model.py"), str(spec), "--out", str(kernel), "--drawings", "only"], paths.FEA)
    except StepFailed as exc:
        failed.append(f"the drawings not written ({exc})")
    opens.append(("kernel_vtu", "our engine: every ply's stresses, for ParaView", kernel / f"{name}.vtu"))
    progress.made(kernel_vtu=opens[-1][2])
    progress.start("the package")
    delivered = None
    try:
        delivered = package(name, pdf, theory, attempt, study_of(kernel / f"{name}-convergence.json"), not_run)
        progress.made(package=delivered)
    except StepFailed as exc:
        failed.append(f"the package not written ({exc})")
    progress.start("the outputs")
    if delivered is not None and not pdf:
        try:
            opens.append(("document_source", "the report as LaTeX with its figures, for its PDF on request", report_source(name, out / f"{name}-report-source.zip")))
        except (OSError, ValueError) as exc:
            failed.append(f"the report's source not kept ({str(exc).splitlines()[0]})")
    if delivered is not None:
        opens = [("package", "the package for the team", delivered)] + (
            [("document", "its document", delivered / f"{name}.pdf")] if pdf else []) + [
            ("abaqus_deck", "open in Abaqus/CAE", delivered / "2-our-model" / "abaqus" / f"{name}-abaqus.inp")] + opens
        build = delivered / "2-our-model" / "abaqus" / f"{name}-build.py"  # written for the coupons the build script covers (ADR-0094 step 3)
        if build.is_file():
            opens.append(("abaqus_build", "builds the coupon in Abaqus/CAE as a model to edit", build))
    missing = [path for _, _, path in opens if not path.exists()]
    if missing and delivered is not None:
        hint = " (no Tectonic? run again with --no-pdf)" if delivered / f"{name}.pdf" in missing else ""
        failed.append(f"{', '.join(rel(path) for path in missing)} not written{hint}")
    return opens, "; ".join(failed) or "written", delivered


def write_result(path: Path | None, status: str, message: str, coupon: str | None = None, attempt: Path | None = None,
                 outputs: dict[str, Path] | None = None, documents: str | None = None, result: str | None = None, standard: dict | None = None,
                 answer: dict | None = None) -> None:
    """The run's outcome as JSON, for the API's coupon jobs (ADR-0050): done, stopped or refused, and the files by key; for a done
    run, `result` is the result's one line, `documents` "written" or what is missing and why (ADR-0064), `standard` the test
    standard the coupon names with the check's words on it, or None (ADR-0072), and `answer` the answer in a few values, or None
    (ADR-0109)."""
    if path is None:
        return
    data = {"status": status, "message": message, "coupon": coupon, "attempt": None if attempt is None else rel(attempt),
            "outputs": {key: rel(p) for key, p in (outputs or {}).items()}, "result": result, "documents": documents, "standard": standard,
            "answer": answer, "fea_version": __version__}
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # the steps print the library's units (10⁻⁶/°C), as build_model.py does
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", help="a filled-in coupon input form (.xlsx), a values file (.json), or the name of a coupon under .local/fea/ that has its specs")
    parser.add_argument("--run-by", required=True, help="who runs it, as the CalculiX record and the attempt log name them")
    parser.add_argument("--machine", default=None, help="the machine, as the record names it; default the operating system and the CalculiX version")
    parser.add_argument("--replace", action="store_true", help="with an input file: rewrite the two specs of a coupon that already has them")
    parser.add_argument("--no-pdf", action="store_true", help="write the package without its PDF (Tectonic missing, or the PDF is written on request) and keep the report's LaTeX and figures")
    parser.add_argument("--no-theory", action="store_true", help="leave the equations and code of Chapter 2 out of the document")
    parser.add_argument("--result", type=Path, default=None, help="also write the outcome to this JSON file (the API's coupon jobs read it)")
    parser.add_argument("--progress", type=Path, default=None, help="rewrite this JSON file after every step: the stage and the files so far")
    parser.add_argument("--gate", type=Path, default=None, help="once the coupon is named, wait for this file before the attempt: 'go' goes on, other text refuses")
    parser.add_argument("--every-test", action="store_true", help="offer every test for this run, as ANISOTROPY_ALL_TESTS=on does for the machine "
                        "(ADR-0089 amendment 5: the API passes it for a founder's sign-in); the steps this run starts inherit it")
    parser.add_argument("--keep", type=Path, default=None, help="leave a plate's solve in this folder for the next identical run (ADR-0234)")
    parser.add_argument("--kept", type=Path, default=None, help="take a plate's solve from this folder when it is of the same model (ADR-0234)")
    args = parser.parse_args()
    if args.every_test:  # for this run and the steps it starts, which inherit the environment
        os.environ[enabled.ALL_TESTS_VARIABLE] = "on"
    progress = Progress(args.progress)
    try:
        done = run(args.source, args.run_by, args.machine, args.replace, pdf=not args.no_pdf, theory=not args.no_theory, progress=progress,
                   gate=args.gate, keep_in=args.keep, kept_in=args.kept)
    except StepFailed as exc:
        progress.finish()
        write_result(args.result, "stopped", f"stopped at {exc}", exc.coupon, exc.attempt, progress.outputs)
        sys.exit(f"run_coupon: stopped at {exc}; the step's own message is above")
    except (Refused, IntakeError, AttemptError, CasePageError, CalculixError) as exc:
        progress.finish()
        write_result(args.result, "refused", str(exc))
        sys.exit(f"run_coupon: {exc}")
    progress.finish()
    print("timings: " + ", ".join(f"{stage} {seconds:.1f} s" for stage, seconds in progress.timings.items()), flush=True)
    message = done.result if done.documents == "written" else f"{done.result}; {done.documents}"
    write_result(args.result, "done", message, done.coupon, done.attempt, done.outputs, done.documents, done.result, done.standard, done.answer)


if __name__ == "__main__":
    main()
