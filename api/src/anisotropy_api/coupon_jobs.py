"""Coupon jobs: a coupon taken from its input form, its values or its folder to its package in the background, by the command the
founder types (ADR-0050); and the studio's questions to the fea package, one command each (ADR-0051). Nothing here computes a result.

A job runs `fea/tools/run_coupon.py` in the fea project's environment (`uv run --project fea`), keeps its console output for the
status, reads its progress from the JSON file the tool rewrites after every step (`--progress`) and its outcome from the JSON
file the tool writes at the end (`--result`). One job runs at a time: runs share a coupon's folders and its attempt numbers. A
job's status lives in this process; when it ends, its receipt is one run record (ADR-0026).

With the job queue (ADR-0056 stage 3, amendment 3) the work splits over containers, one role each (`ANISOTROPY_JOB_ROLE`):

- `queue`, the API's own container: a job is filed, not run. Its input goes to the object store, its row to the jobs table as
  `queued`, and the Worker hands it to the queue. Its status is read back from the row and its files from the store.
- `solver`, a container of the job's own that the queue's consumer starts: it claims the row, brings the coupons level with the
  store, and runs the tool with a gate (`--gate`). One job at a time names its coupon, under a database lock; at the gate the job
  claims its coupon on its row, where a unique index allows one running job per coupon, so two containers never number attempts
  of one coupon at once. A job whose coupon another job holds goes back to the queue. While it runs, and until its row's last
  write, a heartbeat writes its stage, its log and its sign of life to the row; a thread of its own files the files made so far in
  the store (ADR-0056 amendment 5).

The studio's setup check, the list of coupons and a coupon's values run `fea/tools/studio_tool.py` the same way, and wait for it.

Behind the sign-in each person has a folder of coupons of their own (ADR-0106): on the disk beside the shared one, under a key made
from their signed-in email (`root_of`), and in the store under a prefix of that key. A job, a check, the list and a coupon's values
read and write the folder of the person who asked, and the tools are started with it; with no sign-in (the local API) there is one
folder, .local/fea/, as before.

A wing's finite element check is a job of the same kind (ADR-0119): its row's inputs say `kind = "wing"` and hold the wing's
description, the tool is `anisotropy_fea.wing_check`, and it names no coupon, so it takes no gate and no coupon's folder. It goes
through the same queue, solvers, limits, heartbeat and receipt; its one file, the check's report, is filed under the job's own key.

A part's solve is one too (ADR-0170): its row's inputs say `kind = "part_solve"` and hold only a receipt (the STEP file's size and
SHA-256, the digest of its map and setup, the element size, the counts of walls and regions), the tool is `anisotropy_fea.part_job`,
and its part-result is filed under the job's own key. What it solves travels beside the row, never in it: the STEP file as `part.step`
and its part map and setup as `request.json`, in the job's `input/` folder here, or with the queue in the store under the job's input
keys (`input_key`), from which the solver fetches them. Both are removed from the disk and the store as the run ends, whatever its end
(`forget_inputs`), or as its row is stopped with no run to end it, swept as stale or left by a process that stopped (`forget_ended`);
the part-result and the run record stay.

A part's layup design is one too (ADR-0174), of the kind `part_design`: the tool is `anisotropy_fea.part_design` (ADR-0173), its request
adds the design to the map and setup, and everything above holds for it as for a part's solve: the receipt in the row, the file and
the request beside it and removed as the run ends, the allowlisted environment (`part_solve_environment`), its answer under the job's key.

A repair on a wall of a part is one too (ADR-0176), of the kind `part_repair`: the tool is `anisotropy_fea.part_repair` (ADR-0175), its
request adds the repair to the map and setup, and everything above holds for it as for a part's solve.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, TypeVar

from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from . import reuse
from .access import is_batch_person
from .processes import OWN_GROUP, run_tool, stop_tool
from .records import (EVERYONE, SolveHeld, claim_coupon, claim_job, coupon_owners, coupons_of, fetch_job, insert_job, insert_qa_checks, jobs_started_since, list_jobs,
                      lock_timed_out, naming_lock, owns_job, qa_rows, queue_position, running_job_of, sweep_stale, update_job, write_own_job)
from .storage import ObjectStore, Stopped, content_type, fetch_whole, input_key, job_output_key, owner_key, store_file, store_folder, store_job, sync

if TYPE_CHECKING:
    from .live import LiveSolver

T = TypeVar("T")
REPO = Path(__file__).resolve().parents[3]
FEA = REPO / "fea"
LOCAL_FEA = REPO / ".local" / "fea"  # where the tool keeps the coupons (fea/src/anisotropy_fea/paths.py)
OWNERS_FEA = REPO / ".local" / "fea-owners"  # one folder of coupons per signed-in person, by their key (ADR-0106)
COUPONS_ROOT = "ANISOTROPY_COUPONS_ROOT"  # how a tool is told which folder holds the coupons (fea/src/anisotropy_fea/paths.py)
COUPON_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")  # a coupon's name as a job may give it (schemas.CouponJobRequest)
RUNNER = FEA / "tools" / "run_coupon.py"
STUDIO = FEA / "tools" / "studio_tool.py"
STATES = ("running", "done", "stopped", "refused")  # what the tool and this process know; the jobs table adds `queued` (migration 0008)
LOG_TAIL = 40  # lines of the job's console a status shows
MAX_QA_BYTES = 3_000_000  # a QA file larger than the record could keep (200 checks of 3 x 4000 characters) is not read (ADR-0137)
DESK_WORKERS = 2  # the warm studio tools of the hosted API's container, one for each of its processors (ADR-0056 amendment 20)
CHECK_TIMEOUT_S = 120.0  # a check is one `uv run` start and a model build; a Gmsh mesh takes longest
# A place read on a stored result (ADR-0181): one `uv run` start, the fields file read (tens of megabytes for a fine mesh round a
# hole) and a few seconds for a hole's edge
PLACE_TIMEOUT_S = 60.0
# How many places are read at once, and how long one waits for its turn (ADR-0181 amendment 10): reading a fine plate's fields takes 2.6 GiB
# for its seconds, so two and the server's own 1.6 GiB fit the hosted container's 8 GiB and four do not
PLACES_AT_ONCE = 2
PLACE_WAIT_S = 120.0
PROGRESS = "progress.json"
GATE = "gate"  # the file the tool waits for once it has named the coupon (--gate)
GATE_GO = "go"
# The job queue (ADR-0056 amendment 3). Every number here is a first choice to be revised from the hosted tier's measurements.
TICK_S = 0.1  # how often a solver looks at a job held at the gate
HEARTBEAT_S = 5.0  # a solver writes a running job's row at least this often: its sign of life, stage, log and where its files are
LOOK_S = 1.0  # how often a solver looks at its running job: a new stage or file is filed and written to the row then, not at the next beat (ADR-0056 amendment 11)
SILENT_AFTER = dt.timedelta(minutes=2)  # a running job whose solver has written nothing for this long has lost its container
QUEUED_AFTER = dt.timedelta(hours=1)  # a job queued this long was lost by the queue or ran out of retries
# The most a solver's job may run before the sweep stops its row whatever its heartbeat says (ADR-0056 amendment 16): the Worker's per-job
# limit (JOB_TIMEOUT_MS, 12 minutes, worker/solver-queue.ts), the minute its stop is given (STOP_GRACE_MS) and a minute to spare, so the
# sweep ends only a job whose solver kept beating but did not end it, as a solver the Worker could no longer reach does
OVERRAN_AFTER = dt.timedelta(minutes=14)
NAMING_WAIT_S = 90.0  # the longest a job waits for the naming lock; past it the job goes back to the queue (ADR-0056 amendment 16)
SHUTDOWN_WAIT_S = 20.0  # how long a solver that is shutting down waits for its stopped job to write its own end (`shut_down`)
# Why a solver that is shutting down stopped its job (`shut_down`): its host stops the container with SIGTERM when a release replaces it, or
# to restart it (ADR-0056 amendment 16). scripts/check-hosted.py starts its job once more on these words (SHUT_DOWN_WORDS).
SHUT_DOWN = ("the solver running this job was shut down before the job ended (a new release of the site, or a restart), so it did not "
             "finish; start it again")
# Why a solver ended a job whose row was taken from it (`write_own_job`): the sweep stopped it, past OVERRAN_AFTER or after a silence
LOST = "the job's row was stopped while it ran (it ran too long, or its solver went silent), so it did not finish; start it again"
SWEEP_EVERY_S = 10.0  # a process looks for lost jobs at most this often, on the requests that read jobs
SYNC_EVERY_S = 30.0  # the API's container brings its coupons level with the store at most this often, for the list, values and check
PART_EARLY_KEY = "part_result_early"  # a part's answer before its second solver's check ends (`anisotropy_fea.part_job.EARLY_KEY`,
# ADR-0170 amendment 3): the one file of a job with no coupon that is read while the job runs
PART_EARLY = "part-result-early.json"  # its name in the store, beside the job's inputs and removed with them as the run ends
LIVE_KEYS = ("checklist", "preview", "fields", "explanation", "kernel_summary", "record")  # the files a browser reads while the job still runs:
# the result's, which the tool reports before it draws and builds the package (ADR-0064)
DOCUMENT_SOURCE = "document_source"  # the report as LaTeX with its figures, kept by a run that wrote no PDF (fea/tools/run_coupon.py, ADR-0064 amendment 3)
DOCUMENT_TIMEOUT_S = 300.0  # Tectonic on one report takes half a minute on the hosted tier; past this it is stopped
WING = "wing"  # the kind of a wing's finite element check, in its row's inputs (ADR-0119)
WING_DESCRIPTION = "wing.json"  # the description as the check's tool reads it, in the job's folder
REPAIR_PLIES = "repair_plies"  # the kind of a repair carried until its plies and its bond cannot hold the load (ADR-0141 amendment 1)
REPAIR_DESCRIPTION = "repair.json"  # the repair as that run's tool reads it, in the job's folder
# What the ply run is given as a job: less time than the queue's per-job limit (12 minutes, worker/solver-queue.ts), so a run that
# needs more answers with what it found by then and is not stopped from outside; and the most elements a slice may have.
# the panel without its repair is carried too, first, so the repair's load is given as a share of it (ADR-0141 amendment 3); the two share the time
REPAIR_EARLIER = "earlier.json"  # the coarser runs a study's last ply run joins, written beside its description (ADR-0141 amendment 7)
REPAIR_PLIES_OPTIONS = ["--seconds", "540", "--most", "40000", "--unrepaired"]
PART_SOLVE = "part_solve"  # the kind of a part's solve (ADR-0170)
PART_INPUT = "input"  # the folder of a part's solve that holds what it solves, removed as the run ends
PART_STEP = "part.step"  # the STEP file as the solve's tool reads it: never the name the file was sent with, which is not asked for
PART_REQUEST = "request.json"  # its part map and setup, and the element size, naming the STEP file beside it (anisotropy_fea.part_job)
PART_INPUTS = (PART_REQUEST, PART_STEP)
PART_FORGOTTEN = (*PART_INPUTS, PART_EARLY)  # what goes from the store as a part's run ends: its inputs and its early answer
PART_DESIGN = "part_design"  # the kind of a part's layup design (ADR-0174): a part's job like its solve, its design beside the map and setup
PART_REPAIR = "part_repair"  # the kind of a repair on a wall of a part (ADR-0176): a part's job like its solve, its repair beside the map and setup
PART_DAMAGE = "part_damage"  # the kind of a damaged part and its patch (ADR-0237): what is asked of it goes beside the map and setup
PART_KINDS = (PART_SOLVE, PART_DESIGN, PART_REPAIR, PART_DAMAGE)  # the jobs that open someone else's STEP file, from files beside their rows
# What a part's solve reads beside the names a STEP file's reader is given (`live.step_environment`, ADR-0147): where CalculiX is and the
# memory of the machine it solves on. It opens someone else's STEP file, so it is given those and nothing else of this process: no database
# address, no model key, no store key, no proxy (ADR-0170 amendment 1). A name is added here only when the solve cannot run without it,
# and never one whose value is a key or an address with a password in it.
PART_SOLVE_ENVIRONMENT = frozenset({"ANISOTROPY_CCX", "ANISOTROPY_SOLVER_MEMORY_GIB"})
KEEP, KEPT = "keep", "kept"  # in a solver's job's folder: its own solve for the next identical job, and the one it was handed (ADR-0234)
JOBS_PREFIX = "anisotropy-coupon-jobs-"  # a process's own folder of jobs in the temporary folder, when it is given none
# The container's peak memory, one job per solver container: cgroup v2's file, else cgroup v1's (a Docker host still on v1)
CGROUP_PEAKS = (Path("/sys/fs/cgroup/memory.peak"), Path("/sys/fs/cgroup/memory/memory.max_usage_in_bytes"))


class SolverBusy(RuntimeError):
    """This solver container runs a job already; the consumer tries the next one of the pool (ADR-0056 amendment 6)."""


class JobRefused(RuntimeError):
    """No job, or no check, can run on this machine; the message says what is missing."""


class JobLimited(RuntimeError):
    """The person has reached a per-user limit of the hosted tier (ADR-0056): a job of theirs still runs, or the day's cap is used up."""


class JobBusy(RuntimeError):
    """A job is running; one runs at a time. The message is what the page shows (ADR-0091 amendment 2); the running job's id is kept
    on the exception and printed to the log, never in the answer."""

    def __init__(self, job_id: uuid.UUID):
        super().__init__("Another analysis is running. Wait for it to finish, then run this one.")
        self.job_id = job_id


class JobNotDone(RuntimeError):
    """A file that exists only once the job has ended, asked for while it runs: the package's zip (ADR-0064 amendment 2)."""


class NoDocument(RuntimeError):
    """The job's report cannot be written on request: the job kept no source for it (ADR-0064 amendment 3)."""


class RecordingFailed(RuntimeError):
    """The job ended but its run record could not be written."""


class CheckTimedOut(RuntimeError):
    """The studio tool did not answer in time."""


# The words the fea package puts in every refusal of a test the studio does not offer yet (anisotropy_fea.enabled.NOT_OFFERED).
NOT_OFFERED = "not offered yet"


class NotOffered(ValueError):
    """A stored coupon of a test the studio does not offer yet (ADR-0089): a 422, not a failure of the tool."""


# The files a customer downloads, by the names the page asks for them (ADR-0091 amendment 2): what the file is, not the program it is
# for. The pipeline's own keys stay as they are for the team's tools and the stored jobs.
FILE_ALIASES = {"solver_input": "abaqus_deck", "reference_input": "prepomax_deck", "reference_results": "prepomax_results"}
NEUTRAL_DECKS = {"solver_input": "Solver input", "reference_input": "Reference solver input"}  # served with a neutral header: its title
# The comment lines a customer's copy of a solver input keeps: the test, the standard, the strain measurement, the mesh, the layup and the
# units. The rest (the tool and spec that wrote it, the coupon's record, the team's model, the material's rights class, notes on our own
# conventions) stays in the team's copy, in the package.
DECK_COMMENTS_KEPT = ("** Test:", "** Standard:", "** Strain measurement:", "** mesh ", "** layup ", "** units of this deck")


def neutral_deck(text: str, title: str) -> str:
    """A solver input as a customer downloads it: every keyword and data line as written, its comments cut to DECK_COMMENTS_KEPT, and the
    title line under *HEADING, when there is one, replaced by `title`."""
    out: list[str] = []
    heading = False
    for line in text.splitlines():
        if line.startswith("**"):
            if line.startswith(DECK_COMMENTS_KEPT):
                out.append(line)
            continue
        if heading and not line.startswith("*"):
            out.append(title)  # the *HEADING's title line: the reference deck's names the program that wrote it
            heading = False
            continue
        heading = line.strip().upper() == "*HEADING"
        out.append(line)
    return "\n".join(out) + "\n"


class UnknownCoupon(KeyError):
    """No coupon of that name on this machine."""


# The tools' option that offers every test for one call or one run (ADR-0089 amendment 5), by whether the request is a founder's.
EVERY_TEST: dict[bool, tuple[str, ...]] = {False: (), True: ("--every-test",)}


def runner_command() -> list[str] | None:
    """`uv run --project fea python fea/tools/run_coupon.py`, or None when uv is not on PATH."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "python", str(RUNNER)]


def studio_command() -> list[str] | None:
    """`uv run --project fea python fea/tools/studio_tool.py`, or None when uv is not on PATH."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "python", str(STUDIO)]


def wing_shape_command() -> list[str] | None:
    """`uv run --project fea --extra mesh python -m anisotropy_fea.wing_shape`, the wing's STEP file and part table (ADR-0116,
    ADR-0118), or None when uv is not on PATH."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "--extra", "mesh", "python", "-m", "anisotropy_fea.wing_shape"]


def wing_check_command() -> list[str] | None:
    """`uv run --project fea --extra mesh python -m anisotropy_fea.wing_check`, a wing's finite element check as a job (ADR-0119),
    or None when uv is not on PATH."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "--extra", "mesh", "python", "-m", "anisotropy_fea.wing_check"]


def repair_model_command() -> list[str] | None:
    """`uv run --project fea python -m anisotropy_fea.repair_model`, the solve of a repair's slice in CalculiX (ADR-0132, ADR-0135);
    None when uv is not on PATH. It needs no Gmsh: the slice's mesh is the engine's rectangles cut into rows and columns."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "python", "-m", "anisotropy_fea.repair_model"]


def slice_scale_command() -> list[str] | None:
    """`uv run --project fea python -m anisotropy_fea.slice_scale`, a solved slice's answer at another load (ADR-0132 amendment 5); None
    when uv is not on PATH. It needs no solver: a slice held flat goes with its load."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "python", "-m", "anisotropy_fea.slice_scale"]


def joint_check_command() -> list[str] | None:
    """`uv run --project fea python -m anisotropy_fea.joint_check`, a bonded joint's hand-worked answer checked by its solid model in
    CalculiX (ADR-0231 amendment 3); None when uv is not on PATH. It needs no Gmsh: the solid's mesh is a lattice of bricks."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "python", "-m", "anisotropy_fea.joint_check"]


def repair_bond_command() -> list[str] | None:
    """`uv run --project fea python -m anisotropy_fea.repair_bond`, a repair's bond followed until it lets go (ADR-0140); None when
    uv is not on PATH. It needs neither Gmsh nor CalculiX: the solve is the fea package's own."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "python", "-m", "anisotropy_fea.repair_bond"]


def repair_plies_command() -> list[str] | None:
    """`uv run --project fea python -m anisotropy_fea.repair_plies`, a repair carried until its plies and its bond cannot hold the
    load, as a job (ADR-0141 amendment 1); None when uv is not on PATH. Like the bond's run it needs neither Gmsh nor CalculiX."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "python", "-m", "anisotropy_fea.repair_plies"]


def part_job_command() -> list[str] | None:
    """`uv run --project fea --extra mesh python -m anisotropy_fea.part_job`, a part's solve as a job (ADR-0170), or None when uv is not
    on PATH. It needs Gmsh to mesh the part and CalculiX to solve it."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "--extra", "mesh", "python", "-m", "anisotropy_fea.part_job"]


def part_design_command() -> list[str] | None:
    """`uv run --project fea --extra mesh python -m anisotropy_fea.part_design`, a part's layup design as a job (ADR-0173, ADR-0174), or
    None when uv is not on PATH. It needs Gmsh and CalculiX, as a part's solve does."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "--extra", "mesh", "python", "-m", "anisotropy_fea.part_design"]


def part_repair_command() -> list[str] | None:
    """`uv run --project fea --extra mesh python -m anisotropy_fea.part_repair`, a repair on a wall of a part as a job (ADR-0175,
    ADR-0176), or None when uv is not on PATH. It needs Gmsh and CalculiX, as a part's solve does: it solves the part as set up first."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "--extra", "mesh", "python", "-m", "anisotropy_fea.part_repair"]


def part_damage_command() -> list[str] | None:
    """`uv run --project fea --extra mesh python -m anisotropy_fea.damaged_part`, a damaged part as a job (ADR-0237), or None when uv is
    not on PATH. It needs Gmsh to mesh the part; its solves are our own shell's."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "--extra", "mesh", "python", "-m", "anisotropy_fea.damaged_part"]


def repair_shape_command() -> list[str] | None:
    """`uv run --project fea --extra mesh python -m anisotropy_fea.repair_shape`, a repair's STEP file and the table of its solids
    (ADR-0131, ADR-0135); None when uv is not on PATH."""
    uv = shutil.which("uv")
    return None if uv is None else [uv, "run", "--project", str(FEA), "--extra", "mesh", "python", "-m", "anisotropy_fea.repair_shape"]


def part_solve_environment(environ: dict[str, str] | None = None) -> dict[str, str]:
    """What a part's solve is started with (ADR-0170 amendment 1): what a STEP file's reader is given (`live.step_environment`) and the
    names of `PART_SOLVE_ENVIRONMENT` that `environ` (this process's own by default) holds."""
    from .live import step_environment  # live imports this module

    held = os.environ if environ is None else environ
    return {**step_environment(held), **{name: held[name] for name in PART_SOLVE_ENVIRONMENT if name in held}}


def is_wing(job: "Job") -> bool:
    """Whether a job is a wing's finite element check (ADR-0119), as its row's inputs say."""
    return (job.inputs or {}).get("kind") == WING


def is_repair_plies(job: "Job") -> bool:
    """Whether a job is a repair's ply run (ADR-0141 amendment 1), as its row's inputs say."""
    return (job.inputs or {}).get("kind") == REPAIR_PLIES


def is_part_solve(job: "Job") -> bool:
    """Whether a job is a part's solve (ADR-0170), as its row's inputs say."""
    return (job.inputs or {}).get("kind") == PART_SOLVE


def is_part_design(job: "Job") -> bool:
    """Whether a job is a part's layup design (ADR-0174), as its row's inputs say."""
    return (job.inputs or {}).get("kind") == PART_DESIGN


def is_part_repair(job: "Job") -> bool:
    """Whether a job is a repair on a wall of a part (ADR-0176), as its row's inputs say."""
    return (job.inputs or {}).get("kind") == PART_REPAIR


def is_part_damage(job: "Job") -> bool:
    """Whether a job is a damaged part and its patch (ADR-0237), as its row's inputs say."""
    return (job.inputs or {}).get("kind") == PART_DAMAGE


def is_part_job(job: "Job") -> bool:
    """Whether a job opens someone else's STEP file from the files beside its row: a part's solve, its layup design, a repair on one of
    its walls or the part damaged (`PART_KINDS`)."""
    return (job.inputs or {}).get("kind") in PART_KINDS


def is_tool_job(job: "Job") -> bool:
    """Whether a job is one tool run naming no coupon: a wing's check or a repair's ply run on a description it carries in its row, or
    a part's solve, layup design, repair or damaged part on the files beside it. Such a job takes no gate and no coupon's folder, and its report is stored under
    the job's own key."""
    return is_wing(job) or is_repair_plies(job) or is_part_job(job)


def typesetter() -> str | None:
    """Tectonic, which typesets a report's LaTeX (docs/manual/build.py finds it the same way), or None when it is not on PATH."""
    return shutil.which("tectonic")


def reported(path: Path) -> str:
    """A path as the tool reports one: from the repository root, or absolute when it lies elsewhere (`repository_path` reads it back)."""
    resolved = path.resolve()
    return resolved.relative_to(REPO.resolve()).as_posix() if resolved.is_relative_to(REPO.resolve()) else str(resolved)


def repository_path(text: str) -> Path:
    """A path the tool reported: from the repository root, or absolute when it lies elsewhere."""
    path = Path(text)
    return path if path.is_absolute() else REPO / path


def documents_of_row(outputs: dict, inputs: dict) -> str | None:
    """`documents` for a job read back from its row (ADR-0064 amendment 2): "written" only when the package is there and its PDF too,
    or, for a job that asked for no PDF, the source its report is typeset from when someone asks (amendment 3); what is missing
    otherwise, so "Report ready" is never ticked without a report to have; None when no package was made, which the page reads
    from the outputs."""
    if "package" not in outputs:
        return None
    if "document" in outputs:
        return "written"
    if inputs.get("pdf", True) is False:
        return "written" if DOCUMENT_SOURCE in outputs else "the package was written without the source of its report"
    return "the package was written without its document"


def answer_of_outcome(outcome: dict | None) -> dict | None:
    """A done run's answer in a few values, as its tool wrote it into the outcome (ADR-0109): the basis, the criterion that governs,
    whether a ply fails at the applied loading, the factor, and the ply with its angle and face. Kept only in that shape, since the row
    and the list of past analyses hold it as it is; None for anything else, a factor that is not finite included (no stress, no answer).
    A plate solved with nonlinear geometry says so (`followed`, ADR-0142): its factor is no multiple of the load, and the list words it so.
    An open-hole coupon whose answer is not known from its mesh says so (`not_known`, ADR-0030 amendments 12 and 13): its hole's rows did
    not settle the answer within the element limit, or a quick solve's laminate peaks past what its rows are measured for, so the list
    says it is not known yet."""
    answer = (outcome or {}).get("answer")
    if not isinstance(answer, dict) or (outcome or {}).get("status") != "done":
        return None
    try:
        factor, face = float(answer["factor"]), answer.get("face")
        if not math.isfinite(factor) or answer["basis"] not in ("gauge", "whole") or not isinstance(answer["fails"], bool):
            return None
        kept = {"basis": answer["basis"], "criterion": str(answer["criterion"]), "fails": answer["fails"], "factor": factor,
                "ply": int(answer["ply"]), "angle": float(answer["angle"]), "face": None if face is None else str(face)}
        return {**kept, **({"followed": True} if answer.get("followed") is True else {}),
                **({"not_known": True} if answer.get("not_known") is True else {})}
    except (KeyError, TypeError, ValueError):
        return None


@dataclass
class Job:
    id: uuid.UUID
    actor: str
    inputs: dict  # as the run record keeps them: the input's name and SHA-256, or the coupon; and the options
    folder: Path | None  # the job's own folder: the input as sent, the console log, the progress, the outcome; None for a job read back from its row
    started_at: dt.datetime
    state: str = "running"
    finished_at: dt.datetime | None = None
    outcome: dict | None = None
    run_id: uuid.UUID | None = None
    user_email: str | None = None  # the signed-in email Cloudflare Access verified for the request that started it (ADR-0056)
    stored: dict[str, str] = field(default_factory=dict)  # output key -> where the object store keeps the file (ADR-0050 amendment 2)
    snapshot: dict | None = None  # a job of an earlier process: its row's stage, stages, outputs and log tail, in place of the files
    project_id: uuid.UUID | None = None  # the workspace project it was started for (ADR-0062 part 6)
    process: subprocess.Popen | None = field(default=None, repr=False, compare=False)  # a solver's running tool
    stop_reason: str | None = None  # why a solver stopped the tool, when it did (the per-job timeout)
    claimed_at: dt.datetime | None = None  # when a solver took the queued job up (ADR-0056 amendment 6)
    timings: dict[str, float] = field(default_factory=dict)  # the solver's own phases in seconds: restore, lock wait, gate, upload
    # what a solver has filed of its running job: the files the tool reported and the result's line, as of the last look whose live files
    # are all in the store; the row says these, so a file the row lists can be read (`_live_files`, ADR-0056 amendment 11)
    filed: dict = field(default_factory=lambda: {"outputs": {}, "result": None})
    report: str | None = None  # the report asked for after the run (ADR-0064 amendment 3): "writing", "failed", or None
    ending: bool = False  # the run has ended and its early answer is being removed: nothing more of it is filed (`_live_files`)
    lost: bool = False  # a solver's job whose row is no longer its own (`write_own_job`): nothing more of it is written to the row
    worker: threading.Thread | None = field(default=None, repr=False, compare=False)  # a solver's thread that runs the job (`_solve`)
    solve_key: str | None = None  # what a solver's job solves, by its key, when its solve may be kept and an identical one taken (ADR-0234)
    solve_kept: bool = False  # that solve is in the store: filed while the job still ran, so its end files it no more (ADR-0234 amendment 1)
    keeping: threading.Lock = field(default_factory=threading.Lock, repr=False)  # held while it is being filed
    beat: threading.Event | None = field(default=None, repr=False, compare=False)  # set to end the job's heartbeat and its filing of files

    def answer(self) -> dict | None:
        """The answer in a few values once the job is done (ADR-0109); None before, and for a job that kept none."""
        return answer_of_outcome(self.outcome) if self.state == "done" else None

    def all_timings(self) -> dict[str, float]:
        """The tool's stage times and the solver's phases, one dictionary for the row and the page."""
        progress = self.progress() or {}
        return {**(progress.get("timings") or {}), **self.timings}

    @property
    def log(self) -> Path | None:
        return None if self.folder is None else self.folder / "console.log"

    def log_tail(self) -> list[str]:
        if self.folder is None:
            return list((self.snapshot or {}).get("log_tail", []))
        if not self.log.is_file():
            return []
        return self.log.read_text(encoding="utf-8", errors="replace").splitlines()[-LOG_TAIL:]

    def progress(self) -> dict | None:
        """The stage and the files so far, as the tool last wrote them; None before the first step or when the file is half-written.
        For a job read back from its row, what the row kept."""
        if self.folder is None:
            return self.snapshot
        path = self.folder / PROGRESS
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    @classmethod
    def from_row(cls, row) -> "Job":
        """A job as its row in the jobs table keeps it, for a job that another process ran (ADR-0050 amendment 2)."""
        outcome = None if row.state in ("queued", "running") else {"status": row.state, "message": row.message, "coupon": row.coupon,
                                                                   "attempt": row.attempt, "outputs": dict(row.outputs),
                                                                   "documents": documents_of_row(dict(row.outputs), dict(row.inputs or {})),
                                                                   "answer": getattr(row, "answer", None)}
        # a running row's message is the result once its solver reported it (`_heartbeat`); the documents are still being made
        snapshot = {"stage": row.stage, "done": list(row.stages_done), "stages": list(row.stages), "outputs": dict(row.outputs), "coupon": row.coupon,
                    "attempt": row.attempt, "log_tail": list(row.log_tail), "message": row.message,
                    "result": row.message if row.state == "running" else None, "timings": dict(getattr(row, "timings", None) or {})}
        return cls(row.id, row.actor, dict(row.inputs), None, row.started_at, state=row.state, finished_at=row.finished_at, outcome=outcome,
                   run_id=row.run_id, user_email=row.user_email, stored=dict(row.stored), snapshot=snapshot, project_id=getattr(row, "project_id", None),
                   claimed_at=getattr(row, "claimed_at", None))


Recorder = Callable[[Job, str, dict], "uuid.UUID | None"]  # writes the receipt of an ended job; None when recording is off


class CouponJobs:
    """The coupon jobs of this API process, at most one running, and the studio tool. `command` and `studio` are the tools'
    command lines without their arguments."""

    def __init__(self, command: list[str] | None, recorder: Recorder, root: Path | None = None, studio: list[str] | None = None,
                 store: ObjectStore | None = None, table: Engine | None = None, local_root: Path | None = None, per_day: int | None = None,
                 role: str | None = None, owners_root: Path | None = None, wing: list[str] | None = None, plies: list[str] | None = None,
                 part: list[str] | None = None, design: list[str] | None = None, repair: list[str] | None = None,
                 damage: list[str] | None = None,
                 reuse: bool = False, solve_fresh: frozenset[str] = frozenset(), desk: LiveSolver | None = None):
        """`store` is the object store a done job's files go to and `table` the database holding the jobs table (ADR-0050 amendment
        2); None keeps the files on the local disk and the status in this process, as before. `local_root` is where the tool keeps
        the coupons made with no sign-in, .local/fea/ by default, and `owners_root` where each signed-in person's folder of coupons
        is (ADR-0106), .local/fea-owners/ by default and beside a `local_root` that is given. `per_day`, with the table, is the hosted
        tier's per-user limit: one running job per
        person and at most that many a day (ADR-0056); None means no such limit. `role` is the job queue's (ADR-0056 amendment 3):
        "queue" files jobs for the queue, "solver" runs the queued job it is given; None runs every job here. `wing` is the wing
        check's command line without its arguments (ADR-0119); None refuses a wing's check. `plies` is the same for a repair's ply
        run (ADR-0141 amendment 1), `part` for a part's solve (ADR-0170), `design` for a part's layup design (ADR-0174) and `repair` for a
        repair on a wall of a part (ADR-0176). `reuse` makes an identical solve once, with the queue (ADR-0234), but for the signed-in
        emails in `solve_fresh`, whose jobs are always solved for themselves. `desk` is a pool of warm studio tools that answers the
        setup check, the list and a coupon's rows (ADR-0056 amendment 20); None starts the tool anew for each."""
        self.desk = desk
        self.reuse, self.solve_fresh = reuse, solve_fresh
        self.command, self.recorder, self.root, self.studio, self.wing, self.plies = command, recorder, root, studio, wing, plies
        self.part, self.design, self.repair, self.damage = part, design, repair, damage
        self.store, self.table, self.local_root = store, table, local_root or LOCAL_FEA
        self.owners_root = owners_root or (OWNERS_FEA if local_root is None else local_root.with_name(local_root.name + "-owners"))
        if per_day is not None and table is None:
            raise ValueError("a per-user limit counts jobs in the jobs table, so it needs the table")
        if role not in (None, "queue", "solver"):
            raise ValueError(f"no job role {role!r}; 'queue', 'solver' or None")
        if role is not None and (store is None or table is None):
            raise ValueError(f"the {role} role passes jobs between containers through the jobs table and the object store, so it needs both")
        self.per_day, self.role = per_day, role
        self.synced_at: dict[str | None, float] = {}  # by owner's key, None for the shared folder
        self.swept_at: float | None = None
        self.process = str(uuid.uuid4())
        self.jobs: dict[uuid.UUID, Job] = {}
        self.lock = threading.Lock()
        self.taking: uuid.UUID | None = None  # the job a solver is taking up: claimed, or about to be, and not yet among `jobs` (`take`)
        self.reports: dict[uuid.UUID, str] = {}  # the reports asked for in this process and not written: "writing" or "failed" (ADR-0064 amendment 3)
        self.places = threading.BoundedSemaphore(PLACES_AT_ONCE)
        self.typesetting = threading.Lock()  # one report at a time: Tectonic takes a core of this container for its half minute
        # told as a job ends (its id and its state) and after a sweep stopped some (no id): the plans whose run the job was settle it
        # there (ADR-0144 amendment 2). None tells no one.
        self.on_end: Callable[..., object] | None = None

    def get(self, job_id: uuid.UUID) -> Job | None:
        """A job of this process, or of an earlier one from the jobs table. A job read from its row takes its report's state as it was
        before the row was read: `_write_document` lets a report go only once the row lists its document, so a read never finds the
        report neither being written nor written (ADR-0064 amendment 3)."""
        job = self.jobs.get(job_id)
        if job is None and self.table is not None:
            with self.lock:
                report = self.reports.get(job_id)
            self.sweep()
            row = fetch_job(self.table, job_id)
            job = None if row is None else Job.from_row(row)
            if row is not None and row.state == "queued" and not row.message:
                ahead = queue_position(self.table, row.id, row.started_at)
                job.snapshot["message"] = f"queued; {ahead} ahead" if ahead else "queued"  # the words a customer reads (ADR-0091)
            if job is not None:
                job.report = report  # this read's own job; one of this process gains its document under the lock before the report goes
            return job
        if job is not None:
            with self.lock:
                job.report = self.reports.get(job.id)
        return job

    def _ended(self, job_id: uuid.UUID | None = None, state: str | None = None) -> None:
        """Whoever listens is told a job ended (`on_end`). Housekeeping: what it raises is said on the console and goes no further."""
        if self.on_end is None:
            return
        try:
            self.on_end(job_id, state)
        except Exception as exc:  # noqa: BLE001
            print(f"coupon job {job_id}: its end was not passed on: {str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__}", flush=True)

    def busy(self) -> bool:
        """Whether this process runs a job now: what a solver answers when the pool is asked which of its solvers is free."""
        with self.lock:
            return self.taking is not None or any(job.state == "running" for job in self.jobs.values())

    def coupons_of(self, user_email: str | None) -> set[str]:
        """The names of the coupons that owner's jobs alone have run, here and in the jobs table (ADR-0104)."""
        with self.lock:
            here = list(self.jobs.values())
        owners = {((job.outcome or {}).get("coupon") or (job.progress() or {}).get("coupon"), job.user_email) for job in here}
        if self.table is not None:
            owners |= coupon_owners(self.table)
        return coupons_of({(coupon, email) for coupon, email in owners if coupon}, user_email)

    def sweep(self, force: bool = False) -> int:
        """With the job queue, stop the jobs nothing will finish (`records.sweep_stale`), at most every SWEEP_EVERY_S unless `force`;
        0 without the queue. Whoever listens is told each time it looked (`on_end`, with no job named), whether or not it stopped one:
        an end that was missed, or a job that never started, is found by the listener's own look."""
        if self.role is None or (not force and self.swept_at is not None and time.monotonic() - self.swept_at < SWEEP_EVERY_S):
            return 0
        self.swept_at = time.monotonic()
        try:
            stopped = sweep_stale(self.table, dt.datetime.now(dt.timezone.utc), silent_after=SILENT_AFTER, queued_after=QUEUED_AFTER,
                                  overran_after=OVERRAN_AFTER)
        except SQLAlchemyError:
            return 0  # a sweep is housekeeping; the request it rides on goes on
        self.forget_ended(stopped)  # a part's solve's file goes with its job, whether or not anyone asks after it (ADR-0170)
        self._ended()
        return len(stopped)

    def root_of(self, user_email: str | None) -> Path:
        """Where the coupons of whoever asked are kept (ADR-0106): a signed-in person's own folder, named by their key; with no email
        (the local API, or a service token) the shared one."""
        return self.local_root if user_email is None else self.owners_root / owner_key(user_email)

    def _tool_env(self, user_email: str | None) -> dict[str, str]:
        """The environment a tool is started with: this process's, and the coupons' folder of whoever asked, so the tool and the API
        always mean the same folder."""
        return {**os.environ, "PYTHONIOENCODING": "utf-8", COUPONS_ROOT: str(self.root_of(user_email).resolve())}

    def _env_of(self, job: Job) -> dict[str, str]:
        """The environment a job's tool is started with: a part's solve, layup design or repair, which opens someone else's STEP file,
        gets the names of `part_solve_environment` alone (ADR-0170 amendment 1, ADR-0174, ADR-0176); every other job gets `_tool_env`."""
        return part_solve_environment() if is_part_job(job) else self._tool_env(job.user_email)

    def has_coupon(self, name: str, user_email: str | None) -> bool:
        """Whether the folder of whoever asked holds a coupon of that name: its spec is there."""
        self.refresh(user_email)
        return COUPON_NAME.fullmatch(name) is not None and (self.root_of(user_email) / name / "ours" / f"{name}.toml").is_file()

    def refresh(self, user_email: str | None = None) -> None:
        """The API's container under the job queue: the coupons of whoever asked brought level with the store, at most every
        SYNC_EVERY_S, since the solvers write them; the list, a coupon's values and the setup check read them from this disk."""
        owner = None if user_email is None else owner_key(user_email)
        if self.role != "queue" or (owner in self.synced_at and time.monotonic() - self.synced_at[owner] < SYNC_EVERY_S):
            return
        try:
            sync(self.store, self.root_of(user_email), owner=owner)
        except Exception as exc:  # the store's own errors or the disk's: the disk as it is serves, a little behind
            print(f"the coupons could not be brought level with the store: {str(exc).splitlines()[0]}", flush=True)
        self.synced_at[owner] = time.monotonic()

    def listed(self, user_email: str | None = EVERYONE) -> list[Job]:
        """The jobs, newest first: this process's, and from the jobs table those of earlier processes; `user_email` keeps one
        owner's (ADR-0104)."""
        self.sweep()
        with self.lock:
            here = {key: job for key, job in self.jobs.items() if user_email == EVERYONE or job.user_email == user_email}
            reports = dict(self.reports)  # before the rows, as in `get`
        jobs = dict(here)
        if self.table is not None:
            for row in list_jobs(self.table, user_email=user_email):
                if row.id not in jobs:
                    jobs[row.id] = Job.from_row(row)
                    jobs[row.id].report = reports.get(row.id)
        with self.lock:
            for job in here.values():
                job.report = self.reports.get(job.id)
        return sorted(jobs.values(), key=lambda job: job.started_at, reverse=True)

    def _folder(self) -> Path:
        if self.root is None:
            self.root = Path(tempfile.mkdtemp(prefix=JOBS_PREFIX))
        self.root.mkdir(parents=True, exist_ok=True)
        return self.root

    def start(self, actor: str, inputs: dict, options: list[str], *, form: tuple[str, bytes] | None = None, coupon: str | None = None,
              values: bytes | None = None, user_email: str | None = None, project_id: uuid.UUID | None = None,
              job_id: uuid.UUID | None = None) -> Job:
        """Start a job from a filled-in form (its file name and bytes), the values (the JSON file's bytes) or a coupon's name; refused
        while another runs. `user_email` is the signed-in email, when Access is in front of the API, kept for the job's receipt;
        `project_id` the workspace project the job is run for, already known to be the requester's (ADR-0062 part 6). With the job
        queue the job is filed, not run (`_enqueue`). `job_id` is the id the job is given when the caller has written it down before
        the start (a plan's approval, ADR-0144 amendment 2); a new one otherwise."""
        if self.role == "solver":
            raise JobRefused("this container runs the queued jobs it is given; a job starts through the API's own container")
        if sum(x is not None for x in (form, coupon, values)) != 1:
            raise ValueError("a job starts from a form, the values or a coupon: one of the three")
        if self.role == "queue":
            return self._enqueue(actor, inputs, options, form=form, coupon=coupon, values=values, user_email=user_email, project_id=project_id,
                                 job_id=job_id)
        if self.command is None:
            raise JobRefused("uv is not on PATH; a coupon job runs fea/tools/run_coupon.py through `uv run --project fea`")
        if self.per_day is not None:
            self._within_limits(actor, user_email)
        with self.lock:
            busy = next((job for job in self.jobs.values() if job.state == "running"), None)
            if busy is not None:
                print(f"coupon job refused: {busy.id} is running; one runs at a time", flush=True)
                raise JobBusy(busy.id)
            job_id = job_id or uuid.uuid4()
            job = Job(job_id, actor, inputs, self._folder() / str(job_id), dt.datetime.now(dt.timezone.utc), user_email=user_email, project_id=project_id)
            job.folder.mkdir(parents=True)
            source = coupon
            if form is not None:
                (job.folder / form[0]).write_bytes(form[1])
                source = str(job.folder / form[0])
            if values is not None:
                name = f"values-{job_id.hex[:8]}.json"
                (job.folder / name).write_bytes(values)
                source = str(job.folder / name)
            self.jobs[job.id] = job
        if self.table is not None:  # the row before the work, so a process that stops mid-job leaves a row to mark stopped
            try:
                insert_job(self.table, job_id=job.id, actor=actor, user_email=user_email, inputs=inputs, started_at=job.started_at, process=self.process,
                           project_id=project_id)
            except SQLAlchemyError as exc:
                with self.lock:
                    del self.jobs[job.id]
                shutil.rmtree(job.folder, ignore_errors=True)
                raise JobRefused(f"the job could not be registered in the jobs table, so it was not started: {str(exc).splitlines()[0]}") from exc
        args = [*self.command, source, *options, "--result", str(job.folder / "outcome.json"), "--progress", str(job.folder / PROGRESS)]
        threading.Thread(target=self._run, args=(job, args), name=f"coupon-job-{job.id}", daemon=True).start()
        return job

    def _enqueue(self, actor: str, inputs: dict, options: list[str], *, form: tuple[str, bytes] | None, coupon: str | None, values: bytes | None,
                 user_email: str | None, project_id: uuid.UUID | None, job_id: uuid.UUID | None = None) -> Job:
        """The job queue's start (ADR-0056 amendment 3): the per-user limits, the input filed in the store, the row `queued` with the
        source and the options a solver needs. The Worker hands the job to the queue once the answer says so."""
        self.sweep()
        if self.per_day is not None:
            self._within_limits(actor, user_email)
        job_id, now = job_id or uuid.uuid4(), dt.datetime.now(dt.timezone.utc)
        source = coupon
        if coupon is None:
            name, data = form if form is not None else (f"values-{job_id.hex[:8]}.json", values)
            folder = self._folder() / str(job_id)
            folder.mkdir(parents=True)
            (folder / name).write_bytes(data)
            source = input_key(str(job_id), name)
            try:
                self.store.put(source, folder / name, content_type(folder / name))
            except Exception as exc:  # boto3's own errors or the disk's: either way the solver could not read the input
                raise JobRefused(f"the job's input could not be filed in storage, so it was not queued: {str(exc).splitlines()[0]}") from exc
            finally:
                shutil.rmtree(folder, ignore_errors=True)
        try:
            insert_job(self.table, job_id=job_id, actor=actor, user_email=user_email, inputs=inputs, started_at=now, process=self.process,
                       project_id=project_id, state="queued", source=source, options=options,
                       solve_key=None if values is None else self._solve_key(user_email, lambda: reuse.plate_key(values)))
        except SQLAlchemyError as exc:
            raise JobRefused(f"the job could not be registered in the jobs table, so it was not queued: {str(exc).splitlines()[0]}") from exc
        return Job(job_id, actor, inputs, None, now, state="queued", user_email=user_email, project_id=project_id,
                   snapshot={"stage": None, "done": [], "stages": [], "outputs": {}, "coupon": None, "attempt": None, "log_tail": [],
                             "message": "queued"})

    def start_wing(self, actor: str, inputs: dict, user_email: str | None = None, project_id: uuid.UUID | None = None) -> Job:
        """Start a wing's finite element check (ADR-0119): `inputs` hold the kind, the wing's title and its description, which the
        engine has read already; `project_id` the wing project it is run for, already known to be the requester's (ADR-0122). Like a coupon job it is refused while another runs here, within the per-user limits, and with the
        queue it is filed for a solver: the description travels in the row, so nothing is filed in the store first."""
        if inputs.get("kind") != WING or not isinstance(inputs.get("description"), dict):
            raise ValueError("a wing's check starts from its kind and its description")
        return self._start_tool(actor, inputs, user_email, project_id)

    def start_repair_plies(self, actor: str, inputs: dict, user_email: str | None = None) -> Job:
        """Start a repair's ply run (ADR-0141 amendment 1): `inputs` hold the kind, the repair's title, its description, which the
        engine has read already, and `finer`, how many steps finer than its own mesh the run is made on. A job as a wing's check
        is one: refused while another runs here, within the per-user limits, and filed for a solver with the queue."""
        if inputs.get("kind") != REPAIR_PLIES or not isinstance(inputs.get("description"), dict) or inputs.get("finer") not in (0, 1, 2):
            raise ValueError("a repair's ply run starts from its kind, its description and how much finer its mesh is")
        if "earlier" in inputs and (inputs.get("finer") != 2 or not isinstance(inputs["earlier"], list) or len(inputs["earlier"]) != 2):
            raise ValueError("a ply run that settles a load joins the two runs on the coarser meshes, and is itself two steps finer")
        return self._start_tool(actor, inputs, user_email, None)

    def start_part_solve(self, actor: str, inputs: dict, step: bytes, part_map: dict, setup: dict, element_size_mm: float | None = None,
                         user_email: str | None = None, mesh_study: bool = False, sweep: dict | None = None) -> Job:
        """Start a part's solve (ADR-0170): `inputs` hold the kind and the receipt the run record keeps, never the file or what it
        solves; `step` is the STEP file, `part_map` and `setup` what the API's check found ready, `element_size_mm` the size asked for
        (None: the solve's own), `mesh_study` whether to solve it on three meshes and answer with the study (ADR-0189). A job as a wing's
        check is one: refused while another runs here, within the per-user limits, and filed for a solver with the queue. The file and the
        request go beside the row (`PART_INPUTS`), never in it."""
        if inputs.get("kind") != PART_SOLVE or any(key in inputs for key in ("part_map", "setup", "file", "file_base64")):
            raise ValueError("a part's solve starts from its kind and a receipt; the file and what it solves travel beside its row")
        request = {"step": PART_STEP, "part_map": part_map, "setup": setup}
        if element_size_mm is not None:
            request["element_size_mm"] = element_size_mm
        if mesh_study:
            request["mesh_study"] = True
        if sweep is not None:  # the part solved once for each value listed (ADR-0171 amendment 7)
            request["sweep"] = sweep
        files = {PART_REQUEST: json.dumps(request, ensure_ascii=False, allow_nan=False).encode("utf-8"), PART_STEP: step}
        return self._start_tool(actor, inputs, user_email, None, files, lambda: reuse.part_key(PART_SOLVE, step, request))

    def _solve_key(self, user_email: str | None, key: Callable[[], str | None]) -> str | None:
        """What a job solves, by its key, when an identical solve may stand for its own (ADR-0234): with the switch on, for a signed-in
        person who is not one of those whose jobs are always solved for themselves (the founders, the reviewers, and the made-up people
        of a set of problems solved at once, whose repeats must each be a solve, ADR-0241)."""
        if not self.reuse or user_email is None or user_email.strip().lower() in self.solve_fresh or is_batch_person(user_email):
            return None
        return key()

    def start_part_design(self, actor: str, inputs: dict, step: bytes, part_map: dict, setup: dict, design: dict,
                          element_size_mm: float | None = None, user_email: str | None = None) -> Job:
        """Start a part's layup design (ADR-0174) as a part's solve is started: `inputs` hold the kind and the receipt alone; the STEP
        file and the request, {step, part_map, setup, design, element_size_mm?} as `anisotropy_fea.part_design` reads it (ADR-0173), go
        beside the row, never in it."""
        if inputs.get("kind") != PART_DESIGN or any(key in inputs for key in ("part_map", "setup", "design", "file", "file_base64")):
            raise ValueError("a part's design starts from its kind and a receipt; the file and what it designs travel beside its row")
        request = {"step": PART_STEP, "part_map": part_map, "setup": setup, "design": design}
        if element_size_mm is not None:
            request["element_size_mm"] = element_size_mm
        files = {PART_REQUEST: json.dumps(request, ensure_ascii=False, allow_nan=False).encode("utf-8"), PART_STEP: step}
        return self._start_tool(actor, inputs, user_email, None, files)

    def start_part_repair(self, actor: str, inputs: dict, step: bytes, part_map: dict, setup: dict, repair: dict,
                          element_size_mm: float | None = None, user_email: str | None = None) -> Job:
        """Start a repair on a wall of a part (ADR-0176) as a part's solve is started: `inputs` hold the kind and the receipt alone; the
        STEP file and the request, {step, part_map, setup, repair, element_size_mm?} as `anisotropy_fea.part_repair` reads it (ADR-0175),
        go beside the row, never in it."""
        if inputs.get("kind") != PART_REPAIR or any(key in inputs for key in ("part_map", "setup", "repair", "file", "file_base64")):
            raise ValueError("a part's repair starts from its kind and a receipt; the file and what it repairs travel beside its row")
        request = {"step": PART_STEP, "part_map": part_map, "setup": setup, "repair": repair}
        if element_size_mm is not None:
            request["element_size_mm"] = element_size_mm
        files = {PART_REQUEST: json.dumps(request, ensure_ascii=False, allow_nan=False).encode("utf-8"), PART_STEP: step}
        return self._start_tool(actor, inputs, user_email, None, files)

    def start_part_damage(self, actor: str, inputs: dict, step: bytes, part_map: dict, setup: dict, damaged: dict,
                          element_size_mm: float | None = None, user_email: str | None = None) -> Job:
        """Start a damaged part (ADR-0237) as a part's solve is started: `inputs` hold the kind and the receipt alone; the STEP file and
        the request, {step, part_map, setup, damage, patch?, repaired?, element_size_mm?} as `anisotropy_fea.damaged_part` reads it, go
        beside the row, never in it."""
        if inputs.get("kind") != PART_DAMAGE or any(key in inputs for key in ("part_map", "setup", "damage", "patch", "file", "file_base64")):
            raise ValueError("a damaged part starts from its kind and a receipt; the file and what it works travel beside its row")
        request = {"step": PART_STEP, "part_map": part_map, "setup": setup, **damaged}
        if element_size_mm is not None:
            request["element_size_mm"] = element_size_mm
        files = {PART_REQUEST: json.dumps(request, ensure_ascii=False, allow_nan=False).encode("utf-8"), PART_STEP: step}
        return self._start_tool(actor, inputs, user_email, None, files)

    def _tool_of(self, job_or_inputs) -> tuple[list[str] | None, str, str]:
        """A tool job's command line without its arguments (None where it cannot run here), the module it runs and what to call
        it in a message."""
        inputs = job_or_inputs if isinstance(job_or_inputs, dict) else (job_or_inputs.inputs or {})
        if inputs.get("kind") == REPAIR_PLIES:
            return self.plies, "anisotropy_fea.repair_plies", "a repair's ply run"
        if inputs.get("kind") == PART_SOLVE:
            return self.part, "anisotropy_fea.part_job", "a part's solve"
        if inputs.get("kind") == PART_DESIGN:
            return self.design, "anisotropy_fea.part_design", "a part's layup design"
        if inputs.get("kind") == PART_REPAIR:
            return self.repair, "anisotropy_fea.part_repair", "a part's repair"
        if inputs.get("kind") == PART_DAMAGE:
            return self.damage, "anisotropy_fea.damaged_part", "a damaged part"
        return self.wing, "anisotropy_fea.wing_check", "a wing's check"

    def _start_tool(self, actor: str, inputs: dict, user_email: str | None, project_id: uuid.UUID | None,
                    files: dict[str, bytes] | None = None, solve_key: Callable[[], str | None] | None = None) -> Job:
        """Start a job that is one tool run (`is_tool_job`) on the description in its inputs, or on `files`, by name, which go beside
        its row: into the job's input folder here, or with the queue into the store under its input keys, from which the solver that
        takes it fetches them. `solve_key` makes the key of what it solves, for a kind whose solves are reused (ADR-0234)."""
        if self.role == "solver":
            raise JobRefused("this container runs the queued jobs it is given; a job starts through the API's own container")
        command, module, what = self._tool_of(inputs)
        if self.role == "queue":
            self.sweep()
            if self.per_day is not None:
                self._within_limits(actor, user_email)
            job_id, now = uuid.uuid4(), dt.datetime.now(dt.timezone.utc)
            source = self._file_inputs(job_id, files) if files else None
            try:
                insert_job(self.table, job_id=job_id, actor=actor, user_email=user_email, inputs=inputs, started_at=now, process=self.process, state="queued",
                           project_id=project_id, source=source, solve_key=None if solve_key is None else self._solve_key(user_email, solve_key))
            except SQLAlchemyError as exc:
                self._forget_stored(job_id, files or {})
                raise JobRefused(f"the job could not be registered in the jobs table, so it was not queued: {str(exc).splitlines()[0]}") from exc
            return Job(job_id, actor, inputs, None, now, state="queued", user_email=user_email, project_id=project_id,
                       snapshot={"stage": None, "done": [], "stages": [], "outputs": {}, "coupon": None, "attempt": None, "log_tail": [], "message": "queued"})
        if command is None:
            raise JobRefused(f"uv is not on PATH; {what} runs {module} through `uv run --project fea`")
        if self.per_day is not None:
            self._within_limits(actor, user_email)
        with self.lock:
            busy = next((job for job in self.jobs.values() if job.state == "running"), None)
            if busy is not None:
                print(f"{what} refused: {busy.id} is running; one runs at a time", flush=True)
                raise JobBusy(busy.id)
            job_id = uuid.uuid4()
            job = Job(job_id, actor, inputs, self._folder() / str(job_id), dt.datetime.now(dt.timezone.utc), user_email=user_email, project_id=project_id)
            job.folder.mkdir(parents=True)
            for name, data in (files or {}).items():
                (job.folder / PART_INPUT).mkdir(exist_ok=True)
                (job.folder / PART_INPUT / name).write_bytes(data)
            self.jobs[job.id] = job
        if self.table is not None:
            try:
                insert_job(self.table, job_id=job.id, actor=actor, user_email=user_email, inputs=inputs, started_at=job.started_at, process=self.process,
                           project_id=project_id)
            except SQLAlchemyError as exc:
                with self.lock:
                    del self.jobs[job.id]
                shutil.rmtree(job.folder, ignore_errors=True)
                raise JobRefused(f"the job could not be registered in the jobs table, so it was not started: {str(exc).splitlines()[0]}") from exc
        threading.Thread(target=self._run, args=(job, self._tool_args(job)), name=f"{inputs.get('kind')}-{job.id}", daemon=True).start()
        return job

    def _file_inputs(self, job_id: uuid.UUID, files: dict[str, bytes]) -> str:
        """The queue's start of a job with files (ADR-0170): each filed in the store under the job's input key, through a folder of
        this disk that is removed at once; returns the key of the first, the row's `source`. A file that cannot be filed refuses the
        job, the ones filed before it removed again."""
        folder = Path(tempfile.mkdtemp(prefix="inputs-", dir=self._folder()))
        try:
            for name, data in files.items():
                (folder / name).write_bytes(data)
                self.store.put(input_key(str(job_id), name), folder / name, content_type(folder / name))
        except Exception as exc:  # boto3's own errors or the disk's: either way the solver could not read the input
            self._forget_stored(job_id, files)
            raise JobRefused(f"the job's input could not be filed in storage, so it was not queued: {str(exc).splitlines()[0]}") from exc
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        return input_key(str(job_id), next(iter(files)))

    def _forget_stored(self, job_id: uuid.UUID, names) -> None:
        """A job's input files gone from the store, each by its input key; a key the store does not hold is not an error. Housekeeping:
        a failure is said on the console and goes no further."""
        for name in names:
            try:
                self.store.delete(input_key(str(job_id), name))
            except Exception as exc:  # the store's own errors: the file stays, and the console says which
                print(f"job {job_id}: its input {name} could not be removed from storage: {str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__}",
                      flush=True)

    def forget_inputs(self, job: Job) -> None:
        """A part's solve's, layup design's or repair's STEP file and request removed as its run ends (ADR-0170, ADR-0174, ADR-0176): its
        input folder from this disk and, with a store, its input keys from the store, whatever the run's end. Nothing for any other job.
        Safe to repeat: the API's container asks it again of a stopped job it reads back, in case a delete failed."""
        if not is_part_job(job):
            return
        if job.folder is not None:
            shutil.rmtree(job.folder / PART_INPUT, ignore_errors=True)
        if self.store is not None:
            self._forget_stored(job.id, PART_FORGOTTEN)

    def forget_ended(self, ended: list[tuple[uuid.UUID, dict]]) -> None:
        """The same for jobs whose rows were stopped with no run to end them (ADR-0170), by id and inputs: swept as stale
        (`records.sweep_stale`), or left running by a process that stopped (`records.stop_orphans`). A part's solve's input keys go
        from the store, and its input folder from this disk wherever a jobs folder of this process or of an earlier one keeps it
        (`JOBS_PREFIX` in the temporary folder, which an earlier process's own folder is); a part's layup design's and repair's alike
        (ADR-0174, ADR-0176).
        Nothing for any other job."""
        for job_id, inputs in ended:
            if (inputs or {}).get("kind") not in PART_KINDS:
                continue
            folders = [] if self.root is None else [self.root / str(job_id) / PART_INPUT]
            folders += Path(tempfile.gettempdir()).glob(f"{JOBS_PREFIX}*/{job_id}/{PART_INPUT}")
            for folder in folders:
                shutil.rmtree(folder, ignore_errors=True)
            if self.store is not None:
                self._forget_stored(job_id, PART_FORGOTTEN)

    def _tool_args(self, job: Job) -> list[str]:
        """A tool job's command line for a job whose folder exists: its description written there first, or, for a part's solve, the
        request already beside its STEP file in the job's input folder (a part's layup design's and repair's alike)."""
        command, _, _ = self._tool_of(job)
        if is_part_job(job):
            return [*command, str(job.folder / PART_INPUT / PART_REQUEST), "--out", str(job.folder / "model"), "--result", str(job.folder / "outcome.json"),
                    "--progress", str(job.folder / PROGRESS)]
        plies = is_repair_plies(job)
        description = job.folder / (REPAIR_DESCRIPTION if plies else WING_DESCRIPTION)
        description.write_text(json.dumps(job.inputs["description"]), encoding="utf-8")
        args = [*command, str(description), "--out", str(job.folder / "model"), "--result", str(job.folder / "outcome.json"),
                "--progress", str(job.folder / PROGRESS)]
        if not plies:
            return args
        args = [*args, *REPAIR_PLIES_OPTIONS, "--finer", str(int(job.inputs.get("finer") or 0))]
        if job.inputs.get("earlier") is not None:  # the last run of a study joins the coarser runs' loads (ADR-0141 amendment 7)
            earlier = job.folder / REPAIR_EARLIER
            earlier.write_text(json.dumps(job.inputs["earlier"]), encoding="utf-8")
            args += ["--earlier", str(earlier)]
        return args

    def _within_limits(self, actor: str, user_email: str | None) -> None:
        """The hosted tier's per-user limits (ADR-0056), from the jobs table: one running job per person, and at most `per_day` jobs
        started since midnight UTC, whatever became of them. Refused with the reason the page shows, in the person's words (ADR-0091
        amendment 2); the job's id and the actor go to the log, not to the answer."""
        running = running_job_of(self.table, user_email, actor)
        if running is not None:
            print(f"coupon job refused for the actor {actor}: {running.id} is still {running.state}; one runs at a time per person", flush=True)
            still = "waiting to start" if running.state == "queued" else "running"
            raise JobLimited(f"Your analysis started at {running.started_at:%H:%M} UTC is still {still}. Wait for it to finish, "
                             "then run this one.")
        midnight = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        started = jobs_started_since(self.table, user_email, actor, midnight)
        if started >= self.per_day:
            print(f"coupon job refused for the actor {actor}: {started} started today, the cap is {self.per_day}", flush=True)
            raise JobLimited(f"You have started {started} {'analysis' if started == 1 else 'analyses'} today, the most allowed per day. You can "
                             "start another after midnight UTC, or contact us for a higher limit.")

    def _tool_name(self, job: Job) -> str:
        """The tool a job runs, as its console and a status name it."""
        return self._tool_of(job)[1] if is_tool_job(job) else Path((self.command or ["run_coupon.py"])[-1]).name

    def _run(self, job: Job, args: list[str]) -> None:
        result = job.folder / "outcome.json"
        try:
            with job.log.open("wb") as log:
                done = subprocess.run(args, stdout=log, stderr=subprocess.STDOUT, cwd=FEA, env=self._env_of(job), check=False)
            outcome = json.loads(result.read_text(encoding="utf-8")) if result.is_file() else {
                "status": "stopped", "message": f"{self._tool_name(job)} exited with code {done.returncode} and wrote no outcome; "
                                                "the end of its console says why", "coupon": None, "attempt": None, "outputs": {}}
        except (OSError, json.JSONDecodeError) as exc:
            outcome = {"status": "stopped", "message": f"the job could not run: {exc}", "coupon": None, "attempt": None, "outputs": {}}
        self._finish(job, outcome)

    def _finish(self, job: Job, outcome: dict, before_row: Callable[[], None] | None = None, **row) -> None:
        """An ended job: its files to the store when there is one, its receipt, its status here and its row (with `row`'s extra columns).
        `before_row` runs right before the row's write: a solver ends its heartbeat there, and the write carries the last sign of life.
        A part's solve's STEP file and request go first: the run has ended (ADR-0170); its early answer with them (amendment 3)."""
        with self.lock:
            job.ending = True
            job.stored.pop(PART_EARLY_KEY, None)
        self.forget_inputs(job)
        state = outcome["status"] if outcome.get("status") in STATES[1:] else "stopped"
        lost = self._lost_row(job)
        if lost:  # the row was stopped while the job ran: no result past it, and nothing of it is filed (ADR-0056 amendment 16)
            state, outcome = "stopped", {**outcome, "status": "stopped", "message": job.stop_reason or LOST, "outputs": {}}
        if not lost and state in ("done", "stopped") and self.store is not None and outcome.get("coupon") and outcome.get("attempt"):
            # the files outlive this container only in the store (ADR-0050 amendment 2); a stopped run's deck, console and status files too, so the
            # fault can be read later (ADR-0030 amendment 3)
            uploading = time.monotonic()
            try:
                job.stored = self._store(job, outcome)
                job.timings["upload_s"] = round(time.monotonic() - uploading, 1)
            except Exception as exc:  # boto3 raises its own families, the disk OSError: either way the files are not durable
                if state == "done":
                    state = "stopped"
                    outcome = {**outcome, "status": "stopped", "message": f"the job ended ({outcome.get('message')}) but its files could not be copied "
                                                                          f"to storage: {str(exc).splitlines()[0]}; its result is withheld", "outputs": {}}
                else:
                    print(f"coupon job {job.id}: the stopped run's files could not be copied to storage: {str(exc).splitlines()[0]}", flush=True)
        elif state == "done" and self.store is not None and is_tool_job(job):  # a wing's check or a repair's ply run names no coupon: its report under the job's own key
            try:
                job.stored = self._store_wing(job, outcome)
            except Exception as exc:  # as above: no result the store does not hold
                state = "stopped"
                outcome = {**outcome, "status": "stopped", "message": f"the job ended ({outcome.get('message')}) but its files could not be copied "
                                                                      f"to storage: {str(exc).splitlines()[0]}; its result is withheld", "outputs": {}}
        if state == "done" and job.solve_key is not None:
            self._keep_solve(job, outcome)
        if job.solve_key is not None:  # a solve's copies are as large as the solve: gone from this disk whatever the job's end
            for name in (KEEP, KEPT):
                shutil.rmtree(job.folder / name, ignore_errors=True)
        try:
            run_id = self.recorder(job, state, outcome)
        except RecordingFailed as exc:  # no result without its receipt (ADR-0026)
            state, run_id = "stopped", None
            outcome = {**outcome, "message": f"the job ended ({outcome.get('message')}) but its run record could not be written: {exc}; "
                                             "its result is withheld", "outputs": {}}
        finished_at = dt.datetime.now(dt.timezone.utc)
        if before_row is not None:
            before_row()
            row = {**row, "heartbeat_at": dt.datetime.now(dt.timezone.utc)}
        if self.table is not None:  # the row first, then this process's state: whoever sees the job ended here finds its row ended too
            progress = job.progress() or {}
            fields = dict(state=state, stage=progress.get("stage"), stages_done=list(progress.get("done", [])), stages=list(progress.get("stages", [])),
                          coupon=outcome.get("coupon"), attempt=outcome.get("attempt"), message=outcome.get("message"), outputs=dict(outcome.get("outputs") or {}),
                          stored=dict(job.stored), finished_at=finished_at, run_id=run_id, log_tail=job.log_tail(), timings=job.all_timings(),
                          claimed_at=job.claimed_at, answer=answer_of_outcome(outcome) if state == "done" else None, **row)
            try:
                if self.role != "solver":
                    update_job(self.table, job.id, **fields)
                    written = True
                else:  # a solver writes the end of a row that is still its own, never over an end written elsewhere
                    written = not lost and write_own_job(self.table, job.id, self.process, **fields)
                    if not written:
                        print(f"coupon job {job.id}: its row was no longer this solver's at the end, so it was left as it was", flush=True)
            except (SQLAlchemyError, LookupError) as exc:
                outcome = {**outcome, "message": f"{outcome.get('message')}; its row in the jobs table could not be updated: {str(exc).splitlines()[0]}"}
            else:
                if written and state == "done" and not is_tool_job(job):  # a coupon run's checks; a wing's check or a repair's ply run writes none
                    self._record_qa(job, outcome, finished_at)
        with self.lock:
            job.outcome, job.run_id, job.finished_at = outcome, run_id, finished_at
            job.state = state
        self._ended(job.id, state)

    def qa_file(self, job: Job, outcome: dict | None = None) -> dict | None:
        """The QA file a done run's tool wrote (ADR-0137): only from the job's own folder or the coupons' folder of the job's owner
        (ADR-0106), never from another person's or anywhere else, and only a file of a QA record's size; None when the run wrote none
        or it cannot be read."""
        try:
            outputs = ((outcome if outcome is not None else job.outcome) or {}).get("outputs") or {}
            text = outputs.get("qa") if isinstance(outputs, dict) else None
            if not isinstance(text, str):
                return None
            path = repository_path(text).resolve()
            roots = [self.root_of(job.user_email).resolve(), *([job.folder.resolve()] if job.folder is not None else [])]
            if not any(path.is_relative_to(root) for root in roots) or not path.is_file() or path.stat().st_size > MAX_QA_BYTES:
                return None
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # a path or a file that is not one, however it fails: no checks, never a job left running
            return None
        return data if isinstance(data, dict) else None

    def _record_qa(self, job: Job, outcome: dict, recorded_at: dt.datetime) -> None:
        """A done job's checks into the QA record, once (ADR-0137). A record that cannot be written leaves the job as it ended, with no
        checks, which the page reads as not checked; the reason goes to the log. Nothing here may keep the job from ending."""
        try:
            qa = self.qa_file(job, outcome)
            if qa is None:
                print(f"coupon job {job.id}: no QA file to record", flush=True)
                return
            insert_qa_checks(self.table, job.id, qa_rows(qa), recorded_at)
        except Exception as exc:  # the record's own refusals, the database's, or anything else: logged, and the job ends as it did
            print(f"coupon job {job.id}: its QA record was not written: {type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}", flush=True)

    def _store(self, job: Job, outcome: dict) -> dict[str, str]:
        """An ended job's files into the store: every reported file by key, the package zip when there is one, and the coupon's folder,
        under its owner's prefix when the job has one (ADR-0106)."""
        coupon, attempt = outcome["coupon"], Path(outcome["attempt"]).name
        owner = None if job.user_email is None else owner_key(job.user_email)
        outputs = {key: repository_path(path) for key, path in (outcome.get("outputs") or {}).items()}
        outputs = {key: path for key, path in outputs.items()  # the same rule as output_file: under the repository or the job's folder
                   if path.resolve().is_relative_to(REPO.resolve()) or path.resolve().is_relative_to(job.folder.resolve())}
        package = outputs.get("package")
        archive = self._archive(job, package) if package is not None and package.is_dir() else None
        stored = store_job(self.store, coupon, attempt, outputs, archive, owner)
        folder = self.root_of(job.user_email) / coupon
        if folder.is_dir():
            store_folder(self.store, folder, coupon, owner)
        return stored

    def _store_wing(self, job: Job, outcome: dict) -> dict[str, str]:
        """A wing check's files into the store under the job's own key (ADR-0119): the report, by its key."""
        stored = {}
        for key, text in (outcome.get("outputs") or {}).items():
            path = repository_path(text)
            if self._servable(job, path):
                object_key = job_output_key(str(job.id), path.name)
                self.store.put(object_key, path, content_type(path))
                stored[key] = object_key
        return stored

    def package_archive(self, job: Job) -> Path:
        """The finished job's package folder as a zip in the job's folder, made once; JobNotDone while the job has not ended, since its
        package is still being written (ADR-0064 amendment 2)."""
        if job.outcome is None:
            raise JobNotDone(f"coupon job {job.id} is {job.state}: its package is zipped once it is done")
        package = repository_path(job.outcome["outputs"]["package"])
        if not package.is_dir():
            raise FileNotFoundError(f"the package folder {job.outcome['outputs']['package']} is no longer there")
        return self._archive(job, package)

    def _archive(self, job: Job, package: Path) -> Path:
        folder = job.folder if job.folder is not None else self._folder() / str(job.id)  # a job read back from its row has no folder yet
        folder.mkdir(parents=True, exist_ok=True)
        archive = folder / f"{package.name}.zip"
        if not archive.is_file():
            shutil.make_archive(str(archive.with_suffix("")), "zip", root_dir=package.parent, base_dir=package.name)
        return archive

    def output_url(self, job: Job, key: str, filename: str | None = None) -> str | None:
        """A short-lived link to a job's file in the object store, or None when the file is served from the disk: no store, a job of
        this process still running, or a file the store does not hold (ADR-0050 amendment 2); an ended job's stored files, a stopped
        run's deck and console among them, come from the store. A job read back from its row has no
        disk here, so its files come from the store while it runs too: with the job queue its solver files them as they are made.
        With `filename`, the link hands the file out under that name (ADR-0091)."""
        if self.store is None or key not in job.stored or (job.state not in ("done", "stopped") and job.folder is not None):
            return None
        return self.store.link(job.stored[key], filename=filename)

    def output_file(self, job: Job, key: str) -> Path:
        """One of the job's files by its key, from the outcome once it is done or from the progress while it runs: `package` is the
        zip; every other key is the file the tool reported, which must lie under the repository or the job's folder."""
        with self.lock:
            outputs = dict((job.outcome or {}).get("outputs") or (job.progress() or {}).get("outputs") or {})
        if key not in outputs:
            raise KeyError(", ".join(sorted(outputs)) or "no file yet")
        if job.folder is None and self.store is not None and key in job.stored and key != "package":  # read back from its row: from the store
            cached = self._folder() / str(job.id) / "stored" / key / Path(job.stored[key]).name
            if not cached.is_file():  # several places asked of one result at once each fetch it whole (ADR-0181 amendment 3)
                fetch_whole(self.store, job.stored[key], cached)
            return cached
        if key == "package":
            return self.package_archive(job)
        path = repository_path(outputs[key]).resolve()
        if not (path.is_relative_to(REPO.resolve()) or (job.folder is not None and path.is_relative_to(job.folder.resolve()))):
            raise PermissionError(f"the file {outputs[key]} lies outside the repository and the job's folder")
        if not path.is_file():
            raise FileNotFoundError(f"the file {outputs[key]} is no longer there")
        return path

    # --- the report on request (ADR-0064 amendment 3) ------------------------------------------------------------------------

    def write_document(self, job: Job) -> str:
        """The report of a done job as a PDF, when someone asks for it: "written" when the job has it already, else "writing", the
        typesetting started in the background unless it is under way. JobNotDone while the job runs or when it did not end done;
        NoDocument when it kept no source to typeset; JobRefused without Tectonic on this machine. The PDF is typeset from the job's
        own `document_source`, the LaTeX and figures its run wrote, so it is that run's report whatever was run since."""
        with self.lock:
            state, outputs = job.state, dict((job.outcome or {}).get("outputs") or {})
        if state != "done":
            raise JobNotDone(f"coupon job {job.id} is {state}: its report is written once it is done")
        if "document" in outputs:
            return "written"
        if DOCUMENT_SOURCE not in outputs:
            raise NoDocument(f"coupon job {job.id} kept no source for its report")
        if typesetter() is None:
            raise JobRefused("Tectonic is not on PATH; a report's PDF is typeset by it (docs/installation-fea-tools.md)")
        with self.lock:
            if self.reports.get(job.id) == "writing":
                return "writing"
            self.reports[job.id] = "writing"
            job.report = "writing"
        threading.Thread(target=self._write_document, args=(job,), name=f"coupon-report-{job.id}", daemon=True).start()
        return "writing"

    def _write_document(self, job: Job) -> None:
        """The background half of `write_document`: typeset, file, and say how it ended. A written report goes from `reports` as its
        document is filed (`_file_document`); a failure is kept as "failed" for the page and printed with its cause; the next ask tries
        again."""
        try:
            with self.typesetting:
                started = time.monotonic()
                self._file_document(job, self._typeset(job))
            print(f"coupon job {job.id}: its report was written on request in {time.monotonic() - started:.1f} s", flush=True)
        except Exception as exc:  # the store, the disk, the zip or Tectonic: the page hears "failed", the log the cause
            print(f"coupon job {job.id}: its report was not written: {(str(exc).splitlines() or [type(exc).__name__])[0]}", flush=True)
            with self.lock:
                self.reports[job.id] = "failed"

    def _typeset(self, job: Job) -> Path:
        """The job's report source unpacked into a folder of the job's own and typeset there; returns the PDF."""
        compiler = typesetter()
        if compiler is None:
            raise JobRefused("Tectonic is not on PATH")
        source = self.output_file(job, DOCUMENT_SOURCE)
        folder = (job.folder if job.folder is not None else self._folder() / str(job.id)) / "report"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        with zipfile.ZipFile(source) as archive:
            for member in archive.namelist():  # our own tool wrote it; a name that leaves the folder is refused all the same
                if not (folder / member).resolve().is_relative_to(folder.resolve()):
                    raise ValueError(f"the report's source names a file outside its folder: {member}")
            archive.extractall(folder)
        sources = sorted(folder.glob("*.tex"))
        if len(sources) != 1:
            raise ValueError(f"the report's source holds {len(sources)} .tex files; one is the report")
        done = subprocess.run([compiler, "--outdir", str(folder), str(sources[0])], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              cwd=folder, timeout=DOCUMENT_TIMEOUT_S, check=False)
        pdf = sources[0].with_suffix(".pdf")
        if done.returncode != 0 or not pdf.is_file():
            last = ((done.stderr or done.stdout).strip().splitlines() or ["no message"])[-1]
            raise RuntimeError(f"Tectonic exited with code {done.returncode}: {last[:300]}")
        return pdf

    def _file_document(self, job: Job, pdf: Path) -> None:
        """The typeset report filed as the job's `document`: in the store beside the job's other files when they are there, else in the
        package folder on this disk, where a run with its PDF writes it. The row first, then this process's job."""
        with self.lock:
            outcome = dict(job.outcome or {})
            outputs, stored = dict(outcome.get("outputs") or {}), dict(job.stored)
        coupon, attempt = outcome["coupon"], Path(outcome["attempt"]).name
        owner = None if job.user_email is None else owner_key(job.user_email)
        package = repository_path(outputs["package"]) if "package" in outputs else None
        where = reported(pdf)
        if self.store is not None and stored:
            stored["document"] = store_file(self.store, coupon, attempt, "document", pdf, owner)
            if package is not None:
                where = reported(package / pdf.name)  # where the run would have written it; the store hands it out
        elif package is not None and package.is_dir():
            shutil.copyfile(pdf, package / pdf.name)
            where = reported(package / pdf.name)
            if job.folder is not None:
                (job.folder / f"{package.name}.zip").unlink(missing_ok=True)  # a zip made before the report: the next one holds it
        outputs["document"] = where
        if self.table is not None:
            update_job(self.table, job.id, outputs=outputs, stored=stored)
        with self.lock:  # the document and the report's going under one lock: a read finds the report being written or written, never both
            live = self.jobs.get(job.id)
            for one in {id(j): j for j in (job, live) if j is not None}.values():
                one.outcome = {**(one.outcome or {}), "outputs": outputs}
                one.stored = stored
                one.report = None
            self.reports.pop(job.id, None)

    # --- the solver (the job queue, ADR-0056 amendment 3) ------------------------------------------------------------------

    def take(self, job_id: uuid.UUID) -> Job | None:
        """A solver's start: the queued job claimed and run in the background. The job as it stands when this solver has it already
        (running or ended); None when its row is not queued (another solver took it, it ended, or there is none), so a message
        delivered twice runs the job once. `SolveHeld` when another solver makes the same solve now (ADR-0234)."""
        if self.role != "solver":
            raise JobRefused("this container does not run queued jobs; ANISOTROPY_JOB_ROLE=solver does")
        if self.command is None:
            raise JobRefused("uv is not on PATH; a coupon job runs fea/tools/run_coupon.py through `uv run --project fea`")
        with self.lock:
            job = self.jobs.get(job_id)
            if job is not None and job.state != "queued":
                return job
            busy = next((other.id for other in self.jobs.values() if other.state == "running" and other.id != job_id), self.taking)
            if busy is None:  # held from here to the job's place among `jobs`, so of two asked at once this solver takes one
                self.taking = job_id
        if busy is not None:  # one job at a time on this container's disk; the pool's next solver takes it (ADR-0056 amendment 6)
            raise SolverBusy(f"this solver runs coupon job {busy}; another solver takes {job_id}")
        try:
            return self._take_up(job_id)
        finally:
            with self.lock:
                self.taking = None

    def _take_up(self, job_id: uuid.UUID) -> Job | None:
        """The queued job claimed and started here, once `take` holds this solver for it; None when its row is not queued."""
        now = dt.datetime.now(dt.timezone.utc)
        solve_key, kept = self._kept_of(job_id)
        try:
            row = claim_job(self.table, job_id, self.process, now, None if kept else solve_key)
        except SolveHeld:  # an identical solve runs elsewhere: the job stays queued, and a solver that went silent is found (ADR-0234)
            self.sweep()
            raise
        if row is None:
            return None
        folder = self._folder() / str(job_id)
        shutil.rmtree(folder, ignore_errors=True)  # a job sent back to the queue and given to this container again starts afresh
        folder.mkdir(parents=True)
        job = Job(row.id, row.actor, dict(row.inputs), folder, row.started_at, user_email=row.user_email, project_id=row.project_id, claimed_at=now,
                  solve_key=solve_key)
        job.worker = threading.Thread(target=self._solve, args=(job, row.source, list(row.options)), name=f"coupon-solve-{job.id}", daemon=True)
        with self.lock:
            self.jobs[job.id] = job
        job.worker.start()
        return job

    def _kept_of(self, job_id: uuid.UUID) -> tuple[str | None, bool]:
        """What a queued job solves, by its key, and whether the store holds that solve (ADR-0234). No key with the switch off here, for a
        job filed without one, and for one filed by another build of the solver, which this one solves for itself and keeps nothing of."""
        row = fetch_job(self.table, job_id) if self.reuse else None
        key = None if row is None else row.solve_key
        if key is None or key.split("-")[0] != reuse.build():
            return None, False
        try:
            return key, reuse.is_kept(self.store, key)
        except Exception as exc:  # the store for a moment: the job takes its turn as if nothing were kept
            print(f"coupon job {job_id}: the store could not say whether its solve is kept: {type(exc).__name__}", flush=True)
            return key, False

    def _note_reused(self, job: Job) -> None:
        """The row's own mark that the job took a kept solve (ADR-0234), for us alone; a mark that cannot be written keeps no job."""
        try:
            write_own_job(self.table, job.id, self.process, solve_reused=True)
        except SQLAlchemyError as exc:
            print(f"coupon job {job.id}: its row was not marked: {type(exc).__name__}", flush=True)

    def _keep_solve(self, job: Job, outcome: dict | None = None) -> None:
        """A job's own solve into the store for the next identical one (ADR-0234): what a plate's tool left in the job's folder, while the
        job still runs (no `outcome`, amendment 1) or at its end, or a part's files as its outcome names them. Written before the row's
        last write, so whoever waits for this job finds it, and once. A solve that cannot be kept is solved again by the next: nothing
        here may keep the job from ending."""
        folder = job.folder / KEEP
        try:
            with job.keeping:  # the end of the job waits for a filing under way
                if job.solve_kept:
                    return
                if outcome is not None and is_part_solve(job) and outcome.get("repeatable") is True:
                    reuse.pack_part(folder, job.folder / "model", outcome, job.progress())
                if folder.is_dir():
                    started = time.monotonic()
                    reuse.keep(self.store, job.solve_key, folder, dt.datetime.now(dt.timezone.utc).date())
                    job.solve_kept = True
                    if outcome is not None:  # the job's own end was held up by it
                        job.timings["upload_s"] = round(job.timings.get("upload_s", 0.0) + time.monotonic() - started, 1)
        except Exception as exc:
            print(f"coupon job {job.id}: its solve was not kept: {type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}", flush=True)

    def stop(self, job_id: uuid.UUID, reason: str) -> Job | None:
        """A solver's running job stopped with the reason (the per-job timeout); its tool is killed and the job ends `stopped`."""
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None or job.state != "running":
                return job
            job.stop_reason = reason
            process = job.process
        if process is not None:
            stop_tool(process)  # uv, the tool and the solver it started (ADR-0051 amendment 1)
        return job

    def shut_down(self, reason: str = SHUT_DOWN, wait_s: float = SHUTDOWN_WAIT_S) -> int:
        """This solver's process is stopping: its host sends SIGTERM when a release replaces its container, or to restart it, and may let
        it run for minutes before it ends it (ADR-0056 amendment 16). Every job it runs is stopped with the reason, as at the per-job
        limit, and given `wait_s` to write its own end; the row of one that has not by then is ended here, while it is still this
        solver's, and its heartbeat stopped, so no row stays `running` behind a solver that will not finish it. Returns how many jobs
        were stopped; 0 outside a solver."""
        if self.role != "solver" or self.table is None:
            return 0
        with self.lock:
            running = [job for job in self.jobs.values() if job.state == "running"]
        for job in running:
            self.stop(job.id, reason)
        until = time.monotonic() + wait_s
        for job in running:
            if job.worker is not None:
                job.worker.join(max(0.0, until - time.monotonic()))
        for job in running:
            if job.state != "running":
                continue
            with self.lock:
                job.lost = True  # whatever the run does later, it writes nothing more to the row
            if job.beat is not None:
                job.beat.set()
            now = dt.datetime.now(dt.timezone.utc)
            try:
                write_own_job(self.table, job.id, self.process, state="stopped", message=reason, finished_at=now, heartbeat_at=now, coupon=None)
            except SQLAlchemyError as exc:  # the sweep stops the row once its beat is old
                print(f"coupon job {job.id}: its row could not be ended as the solver shut down: {str(exc).splitlines()[0]}", flush=True)
            with self.lock:
                job.outcome = {"status": "stopped", "message": reason, "coupon": None, "attempt": None, "outputs": {}}
                job.state, job.finished_at = "stopped", now
        return len(running)

    def _solve(self, job: Job, source: str, options: list[str]) -> None:
        """A solver's job: the heartbeat from here to the row's last write, the finish's uploads included, and the running job's files
        on a thread of their own (ADR-0056 amendment 5), so neither a slow bucket nor the end of the job silences the row."""
        beat = threading.Event()
        job.beat = beat
        beating = threading.Thread(target=self._heartbeat, args=(job, beat), name=f"coupon-heartbeat-{job.id}", daemon=True)
        filing = threading.Thread(target=self._live_files, args=(job, beat), name=f"coupon-live-files-{job.id}", daemon=True)
        beating.start()
        filing.start()

        def last_beat() -> None:
            """The heartbeat's end, right before the row's last write, so no beat lands after it; the filing thread ends on its own."""
            beat.set()
            beating.join()

        try:
            try:
                outcome, requeued = self._solve_steps(job, source, options)
            except Exception as exc:  # the store, the database or the disk failed around the tool: the job ends with the reason
                if job.process is not None:
                    stop_tool(job.process)
                outcome, requeued = {"status": "stopped", "message": f"the solver could not run the job: {str(exc).splitlines()[0]}", "coupon": None,
                                     "attempt": None, "outputs": {}}, None
            if requeued is not None:
                last_beat()
                self._requeue(job, requeued)
                return
            if job.stop_reason is not None:
                outcome = {**outcome, "status": "stopped", "message": job.stop_reason, "outputs": {}}
            self._finish(job, outcome, last_beat, peak_memory_bytes=peak_memory())
        finally:
            last_beat()  # whatever happened above, the threads end

    def _solve_steps(self, job: Job, source: str, options: list[str]) -> tuple[dict, str | None]:
        """Run the tool with the gate; returns the outcome, and the reason when the job goes back to the queue instead."""
        if is_tool_job(job):
            return self._solve_wing(job), None
        argument = source
        started = time.monotonic()

        def stopped() -> bool:  # the per-job limit, the solver shutting down or a row taken: the copies below end, not the job's wait
            return job.stop_reason is not None

        if "/" in source:  # an object key: the form or the values as sent, filed by the API's container
            argument = str(job.folder / Path(source).name)
            self.store.get(source, Path(argument))
            job.timings["input_s"] = round(time.monotonic() - started, 1)
        # This container's coupons are the store's, nothing else: a warm solver fetches only what changed since its last job and deletes
        # what the store no longer holds, where wiping the disk first fetched every coupon on every job (ADR-0056 amendment 9). The bulk
        # of it outside the lock; only what changes meanwhile is fetched under it. The coupons are the job's owner's (ADR-0106): the
        # tool is started with their folder, nothing of anyone else's is fetched, and what an earlier job of another person left on
        # this disk is removed first.
        owner = None if job.user_email is None else owner_key(job.user_email)
        coupons = self.root_of(job.user_email)
        for left in (sorted(self.owners_root.iterdir()) if self.owners_root.is_dir() else []):
            if left != coupons:
                shutil.rmtree(left, ignore_errors=True)
        try:  # a stop reaches the copy too (ADR-0056 amendment 17): a copy that stalls never keeps a stopped job running
            sync(self.store, coupons, prune=True, owner=owner, stop=stopped)
        except Stopped:
            return {"status": "stopped", "message": job.stop_reason, "coupon": None, "attempt": None, "outputs": {}}, None
        job.timings["restore_s"] = round(time.monotonic() - started, 1)
        result, gate = job.folder / "outcome.json", job.folder / GATE
        args = [*self.command, argument, *options, "--result", str(result), "--progress", str(job.folder / PROGRESS), "--gate", str(gate)]
        kept = job.folder / KEPT
        if job.solve_key is not None:  # an identical plate's solve handed to the tool, or this one's asked of it for the next (ADR-0234)
            started = time.monotonic()
            taken = reuse.fetch(self.store, job.solve_key, kept)
            job.timings["restore_s"] = round(job.timings["restore_s"] + time.monotonic() - started, 1)
            args += ["--kept", str(kept)] if taken else ["--keep", str(job.folder / KEEP)]
        with job.log.open("wb") as log:
            # The tool starts outside the naming lock: its Python start-up and the setup check owe nothing to other solvers. It holds
            # before it names the coupon; the lock then covers one sync and the naming, up to the second hold (ADR-0056 amendment 6).
            with self.lock:  # a job stopped before its tool started (the per-job limit, the solver shutting down) never starts it
                if job.stop_reason is not None:
                    return {"status": "stopped", "message": job.stop_reason, "coupon": None, "attempt": None, "outputs": {}}, None
                process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, cwd=FEA, env=self._tool_env(job.user_email), **OWN_GROUP)
                job.process = process
            first = self._first_hold(job, process)
            waiting = None
            if process.poll() is None:
                started = time.monotonic()
                try:
                    with naming_lock(self.table, NAMING_WAIT_S):
                        job.timings["lock_wait_s"] = round(time.monotonic() - started, 1)
                        started = time.monotonic()
                        sync(self.store, coupons, owner=owner, stop=stopped)
                        if first == "unnamed":
                            open_gate(gate, GATE_GO)
                        waiting = self._at_gate(job, process)
                        job.timings["gate_s"] = round(time.monotonic() - started, 1)
                except OperationalError as exc:  # the lock held past NAMING_WAIT_S: no stop reaches a wait for it, so it is bounded here
                    if not lock_timed_out(exc):
                        raise
                    waiting = (f"waiting: another job held the naming of coupons for more than {NAMING_WAIT_S:g} s; this one goes back to the "
                               "queue and runs shortly")
                    open_gate(gate, waiting)  # the tool, held before it named its coupon, is refused there and ends
                except Stopped:  # stopped under the lock: the stop has ended the tool already; the naming lock is let go on the way out
                    process.wait()
                    return {"status": "stopped", "message": job.stop_reason, "coupon": None, "attempt": None, "outputs": {}}, None
            if waiting is not None:
                process.wait()
                return {}, waiting
            process.wait()
        if (kept / reuse.USED).is_file():
            self._note_reused(job)
        outcome = json.loads(result.read_text(encoding="utf-8")) if result.is_file() else {
            "status": "stopped", "message": f"{Path(self.command[-1]).name} exited with code {process.returncode} and wrote no outcome; the end of "
                                            "its console says why", "coupon": None, "attempt": None, "outputs": {}}
        return outcome, None

    def _solve_wing(self, job: Job) -> dict:
        """A solver's wing check (ADR-0119), a repair's ply run (ADR-0141 amendment 1) or a part's solve (ADR-0170): no coupons to bring
        level and no gate, since it names none; the tool run to its end, killable by the per-job timeout like a coupon's."""
        command, module, what = self._tool_of(job)
        if command is None:
            return {"status": "stopped", "message": f"uv is not on PATH; {what} runs {module}", "coupon": None, "attempt": None, "outputs": {}}
        if is_part_job(job):  # what it solves or designs, from the store into the job's input folder (ADR-0170); removed as the run ends
            for name in PART_INPUTS:
                self.store.get(input_key(str(job.id), name), job.folder / PART_INPUT / name)
        args, result = self._tool_args(job), job.folder / "outcome.json"
        if job.solve_key is not None and reuse.fetch(self.store, job.solve_key, job.folder / KEPT):  # an identical part's solve (ADR-0234)
            outcome = reuse.unpack_part(job.folder / KEPT, job.folder / "model", job.folder / PROGRESS)
            if outcome is not None:
                job.log.write_text(f"done: {outcome.get('message')}\n", encoding="utf-8")
                self._note_reused(job)
                return outcome
        with job.log.open("wb") as log:
            with self.lock:  # as `_solve_steps`: a job stopped before its tool started never starts it
                if job.stop_reason is not None:
                    return {"status": "stopped", "message": job.stop_reason, "coupon": None, "attempt": None, "outputs": {}}
                process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, cwd=FEA, env=self._env_of(job), **OWN_GROUP)
                job.process = process
            process.wait()
        return json.loads(result.read_text(encoding="utf-8")) if result.is_file() else {
            "status": "stopped", "message": f"{self._tool_name(job)} exited with code {process.returncode} and wrote no outcome; the end of its console says why",
            "coupon": None, "attempt": None, "outputs": {}}

    def _first_hold(self, job: Job, process: subprocess.Popen) -> str | None:
        """Wait until the tool holds for the first time, or ends. "unnamed" when it holds before naming the coupon (the tool since ADR-0056
        amendment 6, which then holds a second time with the coupon named), "named" when its first hold already names the coupon (an
        older tool, or the tests' stand-in, with one gate), None when it ended first."""
        while process.poll() is None:
            progress = job.progress() or {}
            if progress.get("held"):
                return "named" if progress.get("coupon") else "unnamed"
            time.sleep(TICK_S)
        return None

    def _at_gate(self, job: Job, process: subprocess.Popen) -> str | None:
        """Under the naming lock: wait until the tool holds at the gate with its coupon named, or ends first. Claim the coupon on the
        job's row; with it, file the coupon's folder in the store (its new specs and codes are then what the next job reads) and let
        the tool go on. When another running job holds the coupon, refuse the tool at the gate and return why the job waits."""
        while process.poll() is None:
            progress = job.progress() or {}
            coupon = progress.get("coupon")
            if progress.get("held") and coupon:
                holder = claim_coupon(self.table, job.id, coupon)
                if holder is not None and self.sweep(force=True):  # the holder's solver may be gone: its row is stopped, and the coupon free
                    holder = claim_coupon(self.table, job.id, coupon)
                if holder is not None:
                    reason = (f"waiting: another job ({holder.id}) is solving the coupon {coupon}; this one runs when it ends, so the two do not "
                              "number the same attempt")
                    open_gate(job.folder / GATE, reason)
                    return reason
                folder = self.root_of(job.user_email) / coupon
                if folder.is_dir():
                    store_folder(self.store, folder, coupon, None if job.user_email is None else owner_key(job.user_email))
                open_gate(job.folder / GATE, GATE_GO)
                return None
            time.sleep(TICK_S)
        return None

    @staticmethod
    def _servable(job: Job, path: Path) -> bool:
        """A file the tool reported that may be handed out: it exists, under the repository or the job's folder (as `output_file`)."""
        resolved = path.resolve()
        return path.is_file() and (resolved.is_relative_to(REPO.resolve()) or (job.folder is not None and resolved.is_relative_to(job.folder.resolve())))

    def _requeue(self, job: Job, reason: str) -> None:
        """Back to the queue: the row `queued` again with the reason, its coupon let go; the solver's timer sends the job to the queue again.
        The row first, then this process's state, so whoever sees the job `queued` here finds the row so too. A row no longer this
        solver's (the sweep stopped it while the job waited) stays as it is, and the job ends here as stopped (ADR-0056 amendment 16)."""
        if write_own_job(self.table, job.id, self.process, state="queued", coupon=None, attempt=None, stage=None, stages_done=[], stages=[], outputs={},
                         stored={}, message=reason, heartbeat_at=None, log_tail=job.log_tail()):
            with self.lock:
                job.state, job.process = "queued", None
            return
        with self.lock:
            job.lost = True
            job.outcome = {"status": "stopped", "message": LOST, "coupon": None, "attempt": None, "outputs": {}}
            job.state, job.process, job.finished_at = "stopped", None, dt.datetime.now(dt.timezone.utc)
        self._ended(job.id, "stopped")

    def _lost(self, job: Job) -> None:
        """The job's row is no longer this solver's (`write_own_job` refused a beat): the sweep stopped it, past OVERRAN_AFTER or after a
        silence, or another process did. Its tool is stopped, its heartbeat and its filing end, and nothing more of it is written to the
        row (ADR-0056 amendment 16)."""
        with self.lock:
            if job.lost:
                return
            job.lost = True
            job.stop_reason = job.stop_reason or LOST
            process = job.process
        print(f"coupon job {job.id}: its row is no longer this solver's, so its tool is stopped and the row is left as it is", flush=True)
        if process is not None:
            stop_tool(process)
        if job.beat is not None:
            job.beat.set()

    def _lost_row(self, job: Job) -> bool:
        """Whether a solver's ended job has lost its row: known already, or the row no longer `running` under this process. False outside
        a solver, and when the row cannot be read now: the row's last write is guarded all the same (`write_own_job`)."""
        if self.role != "solver" or self.table is None:
            return False
        if job.lost:
            return True
        try:
            return not owns_job(self.table, job.id, self.process)
        except SQLAlchemyError:
            return False

    def _heartbeat(self, job: Job, stop: threading.Event) -> None:
        """From the claim to the row's last write, the finish's uploads included: the row's sign of life, stage, files, log and where
        the store keeps the files so far, written at least every HEARTBEAT_S and within LOOK_S of a new stage or a newly filed file,
        so the page hears of a step when it happens (ADR-0056 amendment 11). The files and the result's line are the ones
        `_live_files` has filed, so a file the row lists can be read. The write alone, nothing else, so that a slow bucket never
        delays the sign of life (`_live_files` uploads). A failed beat is tried again at the next look; one that takes longer than
        a beat is reported on the console, since the sweep stops a job silent for SILENT_AFTER (ADR-0056 amendment 5)."""
        said, last = None, None
        while not stop.wait(min(LOOK_S, HEARTBEAT_S)):
            started = time.monotonic()
            try:
                progress = job.progress() or {}
                with self.lock:
                    stored, filed = dict(job.stored), dict(job.filed)
                saying = json.dumps([progress.get("stage"), progress.get("done"), progress.get("attempt"), filed, stored], sort_keys=True, default=str)
                if saying == said and last is not None and started - last < HEARTBEAT_S:
                    continue
                if not write_own_job(self.table, job.id, self.process, heartbeat_at=dt.datetime.now(dt.timezone.utc), stage=progress.get("stage"),
                                     stages_done=list(progress.get("done", [])), stages=list(progress.get("stages", [])), attempt=progress.get("attempt"),
                                     outputs=dict(filed.get("outputs") or {}), stored=stored, log_tail=job.log_tail(), message=filed.get("result"),
                                     timings=job.all_timings(), claimed_at=job.claimed_at):
                    self._lost(job)  # the row was taken from this solver: it beats no more, so it never keeps a row it will not end alive
                    return
                said, last = saying, started
            except Exception as exc:  # the database for a moment: the next look tries again
                print(f"coupon job {job.id}: a heartbeat failed: {str(exc).splitlines()[0]}", flush=True)
            took = time.monotonic() - started
            if took > HEARTBEAT_S:
                print(f"coupon job {job.id}: a heartbeat took {took:.1f} s", flush=True)

    def _live_files(self, job: Job, stop: threading.Event) -> None:
        """Every LOOK_S while the job runs: the files a browser reads while it runs (LIVE_KEYS, and a part's early answer,
        PART_EARLY_KEY) into the store as the tool reports them, and again when the tool has written one anew (the fields get CalculiX's numbers, then the mesh study), apart from the
        heartbeat (ADR-0056 amendment 5). What the tool had reported at a look, the result's line with it, is kept as filed once
        that look's files are all in the store: the heartbeat says no more than that, so the page never asks for a file the store
        does not hold yet, nor reads the result's line before the fields that go with it (ADR-0056 amendment 11). A failed upload is
        tried again at the next look."""
        marks: dict[str, tuple[int, int]] = {}
        while not stop.wait(min(LOOK_S, HEARTBEAT_S)):
            try:
                progress = job.progress() or {}
                coupon, attempt = progress.get("coupon"), progress.get("attempt")
                outputs = dict(progress.get("outputs") or {})
                early = repository_path(outputs[PART_EARLY_KEY]) if outputs.get(PART_EARLY_KEY) else None
                if early is None or coupon or not self._servable(job, early):
                    outputs.pop(PART_EARLY_KEY, None)
                else:  # a part's answer before its second solver's check ends (ADR-0170 amendment 3), beside the job's inputs,
                    # where every end of a run removes it (`forget_inputs`); written once, so filed once. A run that ends while it
                    # is filed has it removed here: `_finish` may have looked before it was there
                    object_key = input_key(str(job.id), PART_EARLY)
                    with self.lock:
                        ending = job.ending
                    if not ending and PART_EARLY_KEY not in marks:
                        self.store.put(object_key, early, content_type(early))
                        with self.lock:
                            ending = job.ending
                            if not ending:
                                job.stored[PART_EARLY_KEY] = object_key
                                marks[PART_EARLY_KEY] = (0, 0)
                        if ending:
                            self.store.delete(object_key)
                    if ending:
                        outputs.pop(PART_EARLY_KEY, None)
                for key in LIVE_KEYS:
                    path = repository_path(outputs[key]) if outputs.get(key) else None
                    if path is None or not (coupon and attempt) or not self._servable(job, path):
                        outputs.pop(key, None)  # not there to file yet: the row lists it once it is
                        continue
                    status = path.stat()
                    mark = (status.st_mtime_ns, status.st_size)
                    if marks.get(key) != mark:
                        object_key = store_file(self.store, coupon, Path(attempt).name, key, path,
                                                None if job.user_email is None else owner_key(job.user_email))
                        marks[key] = mark
                        with self.lock:
                            job.stored[key] = object_key
                with self.lock:
                    job.filed = {"outputs": outputs, "result": progress.get("result")}
                if job.solve_key is not None and not job.solve_kept and reuse.is_whole(job.folder / KEEP):
                    self._keep_solve(job)  # the solve and its checks are made: whoever waits for it need not wait for the drawings (ADR-0234 am. 1)
            except Exception as exc:  # the store for a moment: the next look tries again
                print(f"coupon job {job.id}: a running job's file could not be filed: {str(exc).splitlines()[0]}", flush=True)

    # --- the studio tool -------------------------------------------------------------------------------------------------

    def _studio(self, args: list[str], timeout_s: float, every: bool = False, user_email: str | None = None) -> subprocess.CompletedProcess:
        """The studio tool, asked once. `every` offers every test for this call (`--every-test`, ADR-0089 amendment 5): the caller says
        so for a founder's sign-in, and for nobody else. `user_email` is whoever asked: the tool is started with their folder of
        coupons (ADR-0106), the shared one for None."""
        if self.studio is None:
            raise JobRefused("uv is not on PATH; the studio's questions run fea/tools/studio_tool.py through `uv run --project fea`")
        try:
            return run_tool([*self.studio, *EVERY_TEST[every], *args], cwd=FEA, env=self._tool_env(user_email), timeout_s=timeout_s)
        except subprocess.TimeoutExpired:
            raise CheckTimedOut(f"the studio tool did not answer in {timeout_s:g} s") from None
        except OSError as exc:
            raise JobRefused(f"the studio tool could not run: {exc}") from exc

    def _at_the_desk(self, ask: Callable[[LiveSolver], T]) -> T | None:
        """A short question answered by a warm studio tool (ADR-0056 amendment 20): a twentieth of the time a tool started for it
        takes, and none of the memory. None where there is no desk, or it could not answer (every one of its tools stayed busy, or
        one fell over): the tool is then started for this question alone, as before, and says itself what is wrong."""
        if self.desk is None:
            return None
        from .live import LiveBusy, LiveRefused, LiveTimedOut  # `live` reads this module

        try:
            return ask(self.desk)
        except LiveTimedOut as exc:
            raise CheckTimedOut(f"the studio tool did not answer in {self.desk.timeout_s:g} s") from exc
        except (LiveBusy, LiveRefused) as exc:
            print(f"a warm studio tool did not answer, one is started: {exc}", flush=True)
            return None

    def check(self, values: bytes, timeout_s: float | None = None, every: bool = False, user_email: str | None = None) -> dict:
        """The setup check of a values file (ADR-0051): the checklist, and the preview when the inputs build a model. The coupon is
        named among the coupons of whoever asked (`user_email`, ADR-0106)."""
        self.refresh(user_email)
        warm = self._at_the_desk(lambda desk: desk.check(values, every, self.root_of(user_email)))
        if warm is not None:
            return {"checklist": warm.checklist, "preview": json.loads(warm.raw["preview"]) if "preview" in warm.raw else None}
        folder = Path(tempfile.mkdtemp(prefix="check-", dir=self._folder()))
        try:
            source = folder / "values.json"
            source.write_bytes(values)
            done = self._studio(["check", str(source), "--out", str(folder / "out")], timeout_s or CHECK_TIMEOUT_S, every, user_email)
            checklist_path = folder / "out" / "checklist.json"
            if done.returncode != 0 or not checklist_path.is_file():
                tail = (done.stderr or done.stdout).strip().splitlines()[-3:]
                raise JobRefused("the studio tool failed: " + (" | ".join(tail) or f"exit code {done.returncode}"))
            checklist = json.loads(checklist_path.read_text(encoding="utf-8"))
            preview_path = folder / "out" / "preview.json"
            preview = json.loads(preview_path.read_text(encoding="utf-8")) if preview_path.is_file() else None
            return {"checklist": checklist, "preview": preview}
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def place(self, job: Job, place: dict, quantity: str, timeout_s: float | None = None) -> dict:
        """A job's result read at a place named in words (ADR-0181): its fields file, as the run wrote it, asked of the studio tool's
        `place`, which prints {"answers": [...]} or {"refused": reason}. Nothing is solved again. KeyError while the job has no fields
        yet, FileNotFoundError when they are gone, JobRefused when the tool fails, CheckTimedOut when it outlasts the time allowed.
        PLACES_AT_ONCE are read at a time and the rest wait their turn, so many people's questions together do not fill the memory."""
        fields = self.output_file(job, "fields")
        if not self.places.acquire(timeout=PLACE_WAIT_S):
            raise CheckTimedOut("many results are being read just now; ask again in a minute")
        try:
            done = self._studio(["place", str(fields), "--place", json.dumps(place), "--quantity", quantity], timeout_s or PLACE_TIMEOUT_S,
                                user_email=job.user_email)
        finally:
            self.places.release()
        try:
            found = json.loads(done.stdout) if done.returncode == 0 else None
        except json.JSONDecodeError:
            found = None
        if not isinstance(found, dict) or not ("answers" in found or "refused" in found):
            tail = (done.stderr or done.stdout).strip().splitlines()[-3:]
            raise JobRefused("the studio tool failed: " + (" | ".join(tail) or f"exit code {done.returncode}"))
        return found

    def tow(self, values: bytes, timeout_s: float | None = None, every: bool = False) -> dict:
        """A fibre tow record (ADR-0074): its checklist and, when nothing blocks, its result, as `studio_tool.py tow` writes them."""
        self.refresh()
        folder = Path(tempfile.mkdtemp(prefix="tow-", dir=self._folder()))
        try:
            source = folder / "values.json"
            source.write_bytes(values)
            done = self._studio(["tow", str(source), "--out", str(folder / "out")], timeout_s or CHECK_TIMEOUT_S, every)
            answer_path = folder / "out" / "tow.json"
            if done.returncode != 0 or not answer_path.is_file():
                tail = (done.stderr or done.stdout).strip().splitlines()[-3:]
                raise JobRefused("the studio tool failed: " + (" | ".join(tail) or f"exit code {done.returncode}"))
            return json.loads(answer_path.read_text(encoding="utf-8"))
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def list_coupons(self, timeout_s: float | None = None, user_email: str | None = None) -> list[dict]:
        """Every coupon in the folder of whoever asked (ADR-0106; the shared one for None), as the studio tool lists them."""
        self.refresh(user_email)
        warm = self._at_the_desk(lambda desk: desk.coupons(self.root_of(user_email)))
        if warm is not None:
            return warm
        done = self._studio(["coupons"], timeout_s or CHECK_TIMEOUT_S, user_email=user_email)
        if done.returncode != 0:
            raise JobRefused("the studio tool failed: " + (done.stderr.strip().splitlines() or ["no message"])[-1])
        return json.loads(done.stdout)

    def coupon_values(self, name: str, timeout_s: float | None = None, every: bool = False, user_email: str | None = None) -> dict:
        """A coupon's rows as the values object; UnknownCoupon when the folder of whoever asked has no coupon of that name."""
        self.refresh(user_email)
        warm = self._at_the_desk(lambda desk: desk.coupon_values(name, every, self.root_of(user_email)))
        if warm is not None and "refused" not in warm:
            return warm
        done = None if warm is not None else self._studio(["values", name], timeout_s or CHECK_TIMEOUT_S, every, user_email)
        if done is None or done.returncode != 0:
            message = warm["refused"] if done is None else (done.stderr.strip().splitlines() or ["no message"])[-1]
            if "no coupon of that name" in message:
                raise UnknownCoupon(message)
            if NOT_OFFERED in message:  # a coupon of a test the studio does not offer yet (ADR-0089): kept, not reopened
                raise NotOffered(message.removeprefix("studio_tool: "))
            raise JobRefused("the studio tool failed: " + message)
        return json.loads(done.stdout)


def open_gate(gate: Path, word: str) -> None:
    """The word at the tool's gate, written whole: to a neighbour first, then moved into place, so the tool never reads half of it."""
    draft = gate.with_name(gate.name + ".draft")
    draft.write_text(word, encoding="utf-8")
    os.replace(draft, gate)


def peak_memory(paths: tuple[Path, ...] = CGROUP_PEAKS) -> int | None:
    """The container's peak memory in bytes from the first cgroup file that reads, or None where none does (a machine that is not a
    container)."""
    for path in paths:
        try:
            return int(path.read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            continue
    try:  # no cgroup file reads (Cloudflare's containers, ADR-0056 amendment 5's evidence): the children's peak resident set, Linux only
        import resource  # not on Windows

        peak_kib = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        return peak_kib * 1024 if peak_kib and sys.platform.startswith("linux") else None
    except (ImportError, OSError):
        return None
