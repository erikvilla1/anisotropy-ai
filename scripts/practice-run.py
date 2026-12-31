"""Practice run (ADR-0212): every problem of a bank folder worked whole by the product's own agents, from the customer's first message to
the answers the page shows, and graded step by step (`practice_bank.py`): read, build, solve, report.

No browser and no database. A problem with no file is typed in the workspace's start box, whose own reading decides where it goes
(a layered plate stated with its sizes is read into the plate's card and confirmed there, ADR-0233; a template's first draft asked for
where the box asks for one, a part started where it states sizes); a problem with a file is
brought to the part's page and typed in its chat. The part's request is followed in this process as the part's page and the API follow it (ADR-0191
amendment 11, ADR-0206 amendments 9 and 10): the orchestrator lists the stages (`orchestrator.make_stages`); the cad agent's stage is
planned by the start's planner and drawn by the fea package as `/v1/part-requests/{id}/stages/{n}/draw` draws it; each later stage is
planned by the part's planner on the map and the setup the page holds, approved as the page approves a request's stages (once, then
each as it comes), its changes made and checked as `/v1/part-plans/{id}/approve` makes and checks them; its solve run by the very job
the site runs (`anisotropy_fea.part_job`); its answers given and its steps reported by the page's own code (`practice-shown.ts`); a
stage that waits on a result chosen by `orchestrator.make_next`; a question back answered by the problem's next reply, sent as the
page sends it. The page's composer, its router and the request's limits (its calls and their cost) are the site's.

Every request to the model is answered from the answer store or captured, asked, and the attempt worked again from its start (the
replay rounds of `assistant-live.py`), so a rerun pays only for the requests that changed; the drawings, solves and the page's answers
are kept beside the answers by their digest, so a round worked again repeats none. The key's own model is solved by the same job once:
that solve is the reference, and nothing of the answer is typed in a problem.

    uv run --project api python scripts/practice-run.py --bank tests/practice-problems --store .local/practice --budget 1
    --dry-run        work each attempt as far as the stored answers go and say what the rest would cost; nothing is sent
    --references     solve the keys' models alone (free) and print the numbers each answer is held to

The bank may be any folder of problems, so the held-back fifth runs from the private repository with its own key and artifacts. The
log names each problem by its id alone; the report in the store holds the attempts.
"""

from __future__ import annotations

import argparse
import base64
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import practice_bank as bank  # noqa: E402
from assistant_live_common import (JUDGE_MODEL, Capture, OverBudget, Spend, Store, StoredModel, judge_request, key_of,  # noqa: E402
                                   resolve, site_model, site_setting)

SITE_MODEL = site_model()  # the hosted site's; `site_setting` reads the others that change what a request does or costs
FAST_TO_STANDARD = {"claude-opus-5-5": 0.5, "claude-fable-5-2": 0.5}  # a call's standard price over its fast price (`model_costs`)
EMPTY_SETUP = {"schema": "anisotropy.part-setup.v1", "regions": [], "supports": [], "loads": []}  # lib/studio-api.ts `EMPTY_PART_SETUP`
SOLVE_TIMEOUT_S = 1800.0
MOST_ROUNDS = 40  # replay rounds: each asks at most one request of each attempt, and a request may make twelve calls
RUN: dict[str, Any] = {}
# where the attempt working in this thread adds up its time (`Attempt._timed`): each attempt runs in one thread of the pool
LOCAL = threading.local()
TIMED_TOOLS = ("draw", "map", "solve", "run")  # the tools whose seconds count: the page's own reading runs in the browser in no time


class Ended(Exception):
    """The attempt went as far as it can: why, in words for the report."""


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


# The site's switches of how a statement is worked (`settings.py`), by the run's own name for each: a stage planned by its agents alone
# (ADR-0206 amendment 11), a plate stated with its sizes started on the one model (amendment 16), and a statement that names no section
# worked there too (amendment 33). The runner works each as the live site does unless the run names it (ADR-0212 amendment 6).
SITE_SWITCHES = {"agents_plan": "ANISOTROPY_AGENTS_PLAN", "plates_on_model": "ANISOTROPY_PLATES_ON_MODEL",
                 "start_on_model": "ANISOTROPY_START_ON_MODEL"}


def as_the_site(args: argparse.Namespace) -> argparse.Namespace:
    """The run's switches, fast-mode calls and request cap, the live site's where the run does not say (`site_setting`), checked as
    the site checks them at startup (`settings.agents_plan`, `plates_on_model`, `start_on_model`, `fast_features`; the orchestrator
    is on, as the runner works every statement as its stages). A batch run asks at standard speed where the site asks for fast mode: fast mode
    changes only how soon the same model answers, at twice the price, and a batch's answers have no time to measure; its cap is then
    the site's at standard prices (half), so a request stops after the same calls the site's would."""
    from anisotropy_api import settings

    for name, variable in SITE_SWITCHES.items():  # a switch the run does not name is the site's, read as the site reads it at startup
        if getattr(args, name, None) is None:
            read = getattr(settings, name)
            setattr(args, name, read({variable: site_setting(variable) or ""}, orchestrator_on=True))
    if getattr(args, "fast", None) is not None:
        return args
    # the site's planning model (ADR-0225 amendment 3) only where the run asks the site's own model: another named model answers every call
    models = settings.feature_models({"ANISOTROPY_FEATURE_MODELS": site_setting("ANISOTROPY_FEATURE_MODELS") or ""}) if args.model == SITE_MODEL else {}
    args.models = models
    site_fast = site_setting("ANISOTROPY_FAST_FEATURES") or ""
    named = getattr(args, "fast_features", None)
    slowed = named is None and bool(getattr(args, "batch", False)) and bool(site_fast.strip())
    args.fast = settings.fast_features({"ANISOTROPY_FAST_FEATURES": "" if slowed else site_fast if named is None else named},
                                       args.model, models)
    args.standard_for_batch = slowed
    if getattr(args, "cost_cap", None) is None:
        cap = float(site_setting("ANISOTROPY_ORCHESTRATOR_COST_CAP_USD") or 0.30)
        asked = [models.get(name.strip(), args.model) for name in site_fast.split(",") if name.strip()]  # the models the site asks fast
        args.cost_cap = round(cap * max(FAST_TO_STANDARD.get(model, 1.0) for model in asked), 4) if slowed else cap
    return args


# ----------------------------------------------------------------------------------------------------------------- the tools

# The code each kept tool answer comes from (ADR-0212 amendment 5): an answer is kept under what was asked AND that code, so a fix to
# the solver, the drawing, the page's own words or the library's find is made again at the next run, never replayed from a run of
# older code. Paths from the repository's root; a folder stands for every file git tracks in it.
CODE_BEHIND = {
    "draw": ("fea/src", "api/src"),
    "map": ("fea/src", "api/src"),
    "solve": ("fea/src", "api/src", "api/specialists"),
    "named": ("api/src", "library", "api/embedding-model.json"),
    "shown": ("lib", "scripts/practice-shown.ts"),
    "plate": ("fea/src", "scripts/practice-plate.py"),
    "run": ("fea/src", "fea/tools"),
    "at": ("fea/src", "fea/tools"),
}


def code_mark(paths: tuple[str, ...], root: Path = ROOT) -> str:
    """A digest of the files under `paths` as they stand: each file git tracks there (every file, caches left out, where git cannot
    say), by its path and its bytes."""
    try:
        listed = subprocess.run(["git", "ls-files", "-z", "--", *paths], cwd=root, check=True, capture_output=True).stdout
        files = sorted(name for name in listed.decode("utf-8").split("\0") if name)
    except (OSError, subprocess.CalledProcessError):
        files = sorted(str(f.relative_to(root)) for path in paths for f in ([root / path] if (root / path).is_file() else (root / path).rglob("*"))
                       if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc")
    made = hashlib.sha256()
    for name in files:
        file = root / name
        if file.is_file():  # a file git lists but the tree no longer holds is left out
            made.update(name.encode("utf-8") + b"\0" + hashlib.sha256(file.read_bytes()).digest())
    return made.hexdigest()


class Tools:
    """What draws, reads and solves a part, and what the page decides itself, each answer kept in the store's folder by the digest of
    what was asked, so a replay round, or a rerun, repeats none of it."""

    def __init__(self, folder: Path):
        from anisotropy_api.coupon_jobs import studio_command
        from anisotropy_api.live import LiveSolver

        self.folder = folder / "tools"
        self.code = {kind: code_mark(paths) for kind, paths in CODE_BEHIND.items()}  # once a run: the code stands still while it works
        self.live = LiveSolver(studio_command(), Path(tempfile.mkdtemp(prefix="practice-live-")), 0)
        self.runs = Path(tempfile.mkdtemp(prefix="practice-runs-"))  # each plate's fields file, while this run works
        self.locks: dict[str, threading.Lock] = {}
        self.lock = threading.Lock()

    def _kept(self, kind: str, asked: Any, make) -> Any:
        path = self.folder / kind / f"{digest({'asked': asked, 'code': self.code[kind]})}.json"
        with self.lock:
            lock = self.locks.setdefault(str(path), threading.Lock())
        timing = path.with_name(f"{path.stem}.seconds")  # how long it took to make, beside it, for the report's time (ADR-0212 am. 2)
        with lock:  # two attempts asking the same at once make it once
            if path.exists():
                made = json.loads(path.read_text(encoding="utf-8"))
            else:
                started = time.monotonic()
                made = make()
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(made, ensure_ascii=False), encoding="utf-8")
                timing.write_text(f"{time.monotonic() - started:.3f}", encoding="utf-8")
            seconds = float(timing.read_text(encoding="utf-8")) if timing.exists() else None
        sink = getattr(LOCAL, "sink", None)
        if sink is not None and kind in TIMED_TOOLS:
            sink(kind, seconds, None)
        return made

    def draw(self, description: dict[str, Any]) -> dict[str, Any]:
        """A description drawn as `/v1/part-drawings` draws it: `drawn` with the file and its map, or why not."""
        from anisotropy_api.main import _drawing_words

        def make() -> dict[str, Any]:
            found = self.live.draw_part(json.dumps(description, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8"))
            if found.state == "drawn":
                return {"state": "drawn", "map": found.head["map"], "file_base64": found.head["file_base64"]}
            return {"state": found.state, "problem": _drawing_words(found, self.live.timeout_s)}

        return self._kept("draw", description, make)

    def drawer(self):
        """What the start's planner holds a description to (`part_start.Drawer`): None when it can be drawn, else why not."""
        def draw(description: dict[str, Any]) -> str | None:
            drawn = self.draw(description)
            if drawn["state"] == "unavailable":
                raise RuntimeError("Gmsh is not installed here: no part can be drawn")
            return None if drawn["state"] == "drawn" else drawn["problem"]

        return draw

    def read_step(self, data: bytes) -> dict[str, Any]:
        """A STEP file read into its map as the page's file is read (`/v1/part-maps`)."""
        def make() -> dict[str, Any]:
            found = self.live.read_part(data)
            return {"state": found.state, "map": found.head.get("map"), "problem": found.head.get("problem")}

        return self._kept("map", hashlib.sha256(data).hexdigest(), make)

    def solve(self, data: bytes, part_map: dict[str, Any], setup: dict[str, Any], mesh_study: bool, sweep: dict[str, Any] | None) -> dict[str, Any]:
        """A part solved by the job the site runs (`coupon_jobs.part_job_command`, as `POST /v1/part-solves` starts it), answered as
        the page reads the job (`GET /v1/part-solves/{id}`): its state, its message, the refusal's words and the part-result, its
        standing with the FEA agent's skills."""
        request = {"step": "part.step", "part_map": part_map, "setup": setup, **({"mesh_study": True} if mesh_study else {}),
                   **({"sweep": sweep} if sweep is not None else {})}

        def make() -> dict[str, Any]:
            from anisotropy_api import specialists
            from anisotropy_api.coupon_jobs import part_job_command, part_solve_environment
            from anisotropy_api.main import PART_SOLVE_STATES, PART_SOLVE_STOPPED

            with tempfile.TemporaryDirectory(prefix="practice-solve-") as held:
                folder = Path(held)
                (folder / "part.step").write_bytes(data)
                (folder / "request.json").write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
                command = part_job_command()
                if command is None:
                    raise RuntimeError("uv is not on PATH: no part can be solved")
                try:
                    subprocess.run([*command, str(folder / "request.json"), "--out", str(folder / "out"), "--result", str(folder / "outcome.json"),
                                    "--progress", str(folder / "progress.json")], cwd=ROOT / "fea", env={**part_solve_environment(), "PATH": os.environ.get("PATH", "")},
                                   capture_output=True, text=True, timeout=SOLVE_TIMEOUT_S)
                except subprocess.TimeoutExpired:
                    return {"job_id": "", "state": "stopped", "message": PART_SOLVE_STOPPED, "problem": None, "result": None}
                outcome = json.loads((folder / "outcome.json").read_text(encoding="utf-8")) if (folder / "outcome.json").exists() else {}
                status = str(outcome.get("status") or "stopped")
                state = PART_SOLVE_STATES.get(status, "stopped")
                result = None
                if state == "done":
                    result = json.loads((folder / "out" / "part-result.json").read_text(encoding="utf-8"))
                    standing = result.get("standing")
                    if isinstance(standing, dict) and isinstance(standing.get("situations"), list):
                        result["standing"] = {**standing, "skills": specialists.skills_for("fea", standing["situations"])}
                    elif isinstance(standing, dict):
                        result["standing"] = {**standing, "skills": []}
                return {"job_id": "", "state": state, "stage": None, "stages_done": [], "stages": [], "result": result,
                        "message": PART_SOLVE_STOPPED if state == "stopped" else outcome.get("message"),
                        "problem": outcome.get("message") if state == "failed" else None}

        job = self._kept("solve", {"request": request, "step": hashlib.sha256(data).hexdigest()}, make)
        return {**job, "job_id": f"practice-{digest(request)[:12]}"}

    def named(self, words: str) -> str | None:
        """The name the words call a design of the library by, as the start box asks the library's find (`designNamed`,
        `POST /v1/designs/find` with one design): None when they name none. Our designs only, as a requester with none of their own."""
        from anisotropy_api import design_find

        def make() -> dict[str, Any]:
            found = design_find.find_designs(words=words[:design_find.MOST_WORDS], limit=1)
            return {"named": found[0]["named"] if found and isinstance(found[0].get("named"), str) and found[0]["named"].strip() else None}

        return self._kept("named", words, make)["named"]

    def shown(self, ask: dict[str, Any]) -> dict[str, Any]:
        """What the page decides itself (`scripts/practice-shown.ts`), by the page's own code."""
        def make() -> dict[str, Any]:
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as out:
                json.dump([ask], out, ensure_ascii=False)
            try:
                done = subprocess.run(["npx", "tsx", "scripts/practice-shown.ts", out.name], cwd=ROOT, check=True, capture_output=True, text=True)
            finally:
                Path(out.name).unlink(missing_ok=True)
            return json.loads(done.stdout)[0]

        return self._kept("shown", ask, make)


    def plate(self, values: dict[str, Any], part_map: dict[str, Any] | None = None) -> dict[str, Any]:
        """A plate's values stated as a part (`scripts/practice-plate.py`): the panel to draw, and with its map the part's setup."""
        ask = {"plate": values, "map": part_map}

        def make() -> dict[str, Any]:
            with tempfile.TemporaryDirectory(prefix="practice-plate-") as held:
                path = Path(held) / "ask.json"
                path.write_text(json.dumps(ask, ensure_ascii=False), encoding="utf-8")
                done = subprocess.run(["uv", "run", "--project", "fea", "--extra", "mesh", "python", "scripts/practice-plate.py", str(path)], cwd=ROOT,
                                      env={**os.environ, "ANISOTROPY_ALL_TESTS": "on"}, check=True, capture_output=True, text=True)
            return json.loads(done.stdout)

        return self._kept("plate", ask, make)

    def run_plate(self, values: dict[str, Any]) -> dict[str, Any]:
        """A plate run as its page runs it (`run_coupon.py`, the command of `/v1/coupon-jobs`): its state, its one line, its fact sheet
        and its fields without the arrays of nodes and elements, which are a hundred megabytes and which no answer reads but the value
        at a place (`plate_at`), from the file itself."""
        return self._kept("run", values, lambda: self._run_plate(values))

    def _run_plate(self, values: dict[str, Any]) -> dict[str, Any]:
        from anisotropy_api.coupon_jobs import runner_command

        command = runner_command()
        if command is None:
            raise RuntimeError("uv is not on PATH: no plate can be run")
        with tempfile.TemporaryDirectory(prefix="practice-plate-run-") as held:
            folder = Path(held)
            (folder / "values.json").write_text(json.dumps(values, ensure_ascii=False), encoding="utf-8")
            try:
                done = subprocess.run([*command, str(folder / "values.json"), "--run-by", "practice", "--no-pdf", "--every-test", "--result", str(folder / "outcome.json")],
                                      cwd=ROOT / "fea", env={**os.environ, "ANISOTROPY_COUPONS_ROOT": str(folder / "root")}, capture_output=True, text=True,
                                      timeout=SOLVE_TIMEOUT_S)
            except subprocess.TimeoutExpired:
                return {"state": "stopped", "message": "the run took too long", "fields": None, "explanation": None}
            outcome = json.loads((folder / "outcome.json").read_text(encoding="utf-8")) if (folder / "outcome.json").exists() else {}
            files = outcome.get("outputs") or {}
            if outcome.get("status") != "done" or "fields" not in files:
                said = outcome.get("message") or " | ".join((done.stderr or done.stdout).strip().splitlines()[-3:])
                return {"state": "failed", "message": said, "fields": None, "explanation": None}
            os.replace(shutil.move(files["fields"], self.runs / f"{digest(values)}.part"), self.runs / f"{digest(values)}.json")
            explanation = json.loads(Path(files["explanation"]).read_text(encoding="utf-8")) if "explanation" in files else None
        fields = json.loads((self.runs / f"{digest(values)}.json").read_text(encoding="utf-8"))
        return {"state": "done", "message": outcome.get("result") or outcome.get("message"), "fields": without_arrays(fields),
                "explanation": explanation}

    def plate_at(self, values: dict[str, Any], place: dict[str, Any], quantity: str) -> dict[str, Any] | None:
        """A plate's stored result read at a place, as `/v1/coupon-jobs/{id}/at` reads it; None where the reader fails."""
        from anisotropy_api.coupon_jobs import studio_command

        def make() -> dict[str, Any] | None:
            fields = self.runs / f"{digest(values)}.json"
            if not fields.exists():  # the run is one an earlier practice run kept: its fields are made again, the same
                self._run_plate(values)
            done = subprocess.run([*studio_command(), "place", str(fields), "--place", json.dumps(place), "--quantity", quantity], cwd=ROOT / "fea",
                                  capture_output=True, text=True, timeout=SOLVE_TIMEOUT_S)
            if done.returncode != 0:
                return None
            found = json.loads(done.stdout)
            return {"job_id": "practice", "quantity": quantity, "answers": found.get("answers") or [], "refused": found.get("refused")}

        return self._kept("at", {"values": values, "place": place, "quantity": quantity}, make)


def without_arrays(fields: dict[str, Any]) -> dict[str, Any]:
    """A run's fields with what the page's answers read of them: the summary, the units and what the mesh holds by name."""
    mesh, ply = fields["mesh"], fields["element"].get("ply") or {}
    return {"units": fields["units"], "labels": fields["labels"], "summary": fields["summary"],
            "mesh": {**{k: mesh.get(k) for k in ("plies", "angles", "ply_thickness", "gauge_elements", "node_count", "element_count")},
                     "node_sets": {name: [] for name in mesh.get("node_sets") or {}}, "element_labels": []},
            "element": {"ply": {k: [] for k in ("transverse_shear_12", "transverse_shear_xy") if ply.get(k)}}}


class TimedModel(StoredModel):
    """The store's answers, as `StoredModel` gives them, each told to the attempt working in this thread with the seconds it took when
    it was sent alone (None for a batch's) and its output tokens."""

    def create(self, **params: Any) -> Any:
        answer = super().create(**params)
        sink = getattr(LOCAL, "sink", None)
        if sink is not None:
            key = key_of(params)
            sink("model", self.store.time_of(key), int(((self.store.get(key) or {}).get("usage") or {}).get("output_tokens") or 0))
        return answer


# ----------------------------------------------------------------------------------------------------------------- one attempt

class Attempt:
    """One problem worked as the customer would work it on the part's page, recorded for its grade (`practice_bank.graded`)."""

    def __init__(self, problem: dict[str, Any], assistant: Any, tools: Tools, agents_plan: bool, cost_cap: Decimal,
                 start: dict[str, bool] | None = None):
        from part_setup_check import checker

        self.problem, self.assistant, self.tools, self.agents_plan, self.cost_cap = problem, assistant, tools, agents_plan, cost_cap
        # what the deployment says of the start box (`/v1/assistant`): plates, and statements that name no section, on the one model
        self.start = {"platesOnModel": False, "startOnModel": False, **(start or {})}
        self.checker = checker
        self.part: dict[str, Any] | None = None  # the map, the file and, for a drawn part, its description
        self.setup: dict[str, Any] | None = None  # the setup the page holds
        self.solve_asked: dict[str, Any] | None = None
        self.solved: dict[str, Any] | None = None  # the setup the last solve was sent: a buckling step's has its analysis set to buckling
        self.asked_stages: list[dict[str, Any]] | None = None  # the stages of the request a stage's question ended (`main._stages_for`)
        self.at = "read"
        self.record: dict[str, Any] = {"id": problem["id"], "routed": None, "requests": [], "questions": [], "plans": [], "checks": [],
                                       "job": None, "answers": [], "not_placed": None, "ended": None, "error": None, "calls": 0, "cost_usd": 0.0,
                                       "time": bank.empty_time()}

    def _timed(self, kind: str, seconds: float | None, tokens: int | None) -> None:
        """A model call or a tool's work, added to the step the attempt stands at: timed, or counted as having no time."""
        step = self.record["time"][self.at]
        if kind == "model":
            step["calls"] += 1
            if seconds is None:
                step["untimed_calls"] += 1
                step["untimed_tokens"] += tokens or 0
            else:
                step["model_s"] = round(step["model_s"] + seconds, 3)
        elif seconds is None:
            step["untimed_tools"] += 1
        else:
            step["tools_s"] = round(step["tools_s"] + seconds, 3)

    # the whole conversation -------------------------------------------------------------------------------------------------------
    def run(self) -> dict[str, Any]:
        LOCAL.sink = self._timed
        try:
            self._converse()
        except Ended as ended:
            self.record["ended"] = str(ended)
        except Capture:
            raise
        except OverBudget:
            raise
        except Exception as exc:  # the product's code broke on this problem: a fault of the step it broke in, as the site would answer 500
            self.record["error"] = {"step": self.at, "text": f"{exc.__class__.__name__}: {str(exc)[:300]}"}
            self.record["ended"] = f"the {self.at} broke"
        finally:
            LOCAL.sink = None
        self.record["built"] = {"map": None if self.part is None else self.part["map"], "setup": self.solved or self.setup,
                                "part": None if self.part is None else self.part.get("description"), "solve": self.solve_asked,
                                "marks_points": not (self.record.get("card") or {}).get("confirmed")}  # a plate's page reads its stored result
        return self.record

    def _converse(self) -> None:
        """A problem with a file is brought to the part's page and its words typed in the part's chat; one without is typed in the
        workspace's start box, which carries it whole to the part's page when it starts a part (`_front_door`). Each reply answers
        the question asked before it, in the box the question was asked in."""
        problem = self.problem
        replies = list(problem.get("replies") or [])
        message, asking, stage_asked = problem["ask"], None, None
        typed = True  # typed in the part's chat, so the page's own reading decides where it goes
        if problem.get("step"):
            data = (Path(problem["folder"]) / problem["step"]).read_bytes()
            read = self.tools.read_step(data)
            if read["state"] != "read":
                raise Ended(f"the STEP file was not read: {read.get('problem')}")
            self.part, self.setup = {"map": read["map"], "file": data, "description": None}, copy.deepcopy(EMPTY_SETUP)
        else:
            message, typed = self._front_door(message, replies), False  # the part's page plans a carried statement as it is
            if message is None:  # confirmed on the plate's card, solved and answered there: nothing is left to plan
                return
        while True:
            routed = self.tools.shown({"kind": "route", "message": message, "asking": asking is not None})["route"] if typed else "plan"
            typed = True
            if routed != "plan":
                self.record["routed"] = {"part-reference": "a question of the reference pages", "too long": "too long for the message box"}.get(routed, routed)
                raise Ended(f"the page sent the message to {routed}")
            # a question back is answered by the next message: the page sends the sentence asked, a full stop and the answer
            ask = f"{asking.rstrip(' .' + chr(10) + chr(9))}. {message}" if asking else message
            question, by_stage = self._request(ask, answer=None if stage_asked is None else _answer_of(stage_asked, ask))
            if question is None:
                return
            if not replies:
                raise Ended("it asked back, and the problem has no reply left")
            message, asking, stage_asked = replies.pop(0), ask, (ask if by_stage else None)

    # the start box --------------------------------------------------------------------------------------------------------------
    def _front_door(self, sentence: str, replies: list[str]) -> str | None:
        """The statement as the workspace's start box takes it (`use-start.tsx`, `start` and `draft`, the way `startWay` decides): a
        part started where the words name a design of the library before any other kind of work (ADR-0215); a layered plate stated with
        its sizes read into its card, where `None` is returned once it is confirmed (ADR-0233); a part started where a plate is held or
        loaded at a point or a corner (ADR-0206 amendment 27), where the deployment starts a plate stated with its sizes on the one model
        (amendment 16), or where it works a statement that names no section there (amendment 33); a template's first draft asked for
        where the box reads one, opened on its CAD page when it is made; a part started where the sentence states sizes, the statement
        carried whole to the part's page (the API works sentences as stages, ADR-0206 amendment 9); a section opened or the three
        offered otherwise. The statement the part's page receives, or `Ended` where it goes elsewhere."""
        self.at = "read"
        named = self.tools.named(sentence)
        read = self._start_read(sentence, named)
        if read.get("namedDesign"):  # a statement that names a design of the library is that part, whatever else it would open (ADR-0215)
            self.record["start"] = {"design named": named}
            return sentence
        # a layered plate with its sizes is read into fields and shown to confirm before any other way is taken (ADR-0233)
        if read.get("readsAsPlate") and self._plate_card(sentence, replies):
            return None
        if read.get("needsAPart"):  # a plate held or loaded at a point or a corner, which its page cannot state (ADR-0206 amendment 27)
            self.record["start"] = {"held or loaded at a point": True}
            return sentence
        if read.get("way") == "part-or-draft":  # a plate with its sizes, started on the one model where the deployment says so (amendment 16)
            self.record["start"] = {"plate on the one model": True}
            return sentence
        if read.get("way") == "model":  # a statement that names no section, worked on the one model where the deployment says so (amendment 33)
            self.record["start"] = {"unplaced, on the one model": True}
            return sentence
        if read.get("way") == "fea":  # a question that names no section, answered by the FEA assistant there
            self.record["routed"] = "the fea page (the start box)"
            raise Ended("the start box opened the fea page, not the part's agents")
        drafting = read["route"] == "draft"
        while drafting:
            plan = self._draft(sentence)
            out = self.tools.shown({"kind": "draft", "plan": plan})
            if out["show"] == "open":
                self.record["routed"] = f"a first draft on the {out['page']} template's CAD page (the start box)"
                raise Ended(f"the start box opened a first draft on the {out['page']} template's CAD page, which practice does not follow")
            if out["show"] != "question":
                break
            self.record["questions"].append(out["words"])
            if not replies:
                raise Ended("the start box asked back, and the problem has no reply left")
            sentence = with_answer(sentence, replies.pop(0))  # the answer goes with the sentence, to the drafter again
            read = self._start_read(sentence)
        if read["route"] == "too long":
            self.record["routed"] = "too long for the start box"
            raise Ended("the statement is too long for the start box")
        if (drafting and read["statesSizes"]) or (not drafting and read["startsAPart"]):
            return sentence
        where = read["asBefore"] if drafting else read["target"]
        self.record["routed"] = f"the {where} page (the start box)" if where else "the start box's three sections"
        raise Ended(f"the start box {'opened the ' + where + ' page' if where else 'offered the three sections'}, not the part's agents")

    # the plate's card ---------------------------------------------------------------------------------------------------------------
    def _plate_card(self, sentence: str, replies: list[str]) -> bool:
        """The statement read into the plate's card (`/v1/workspace/readings`) and worked as an engineer works the card: a choice it
        offers picked, what it is missing said with the problem's next reply, then confirmed, run and answered. False where the page
        shows no card, or where the engineer opens the statement without it: something is still open with nothing left to say, the
        plate's page cannot take it, or the card says that something asked is not answered there.

        A pick is the engineer's, who knows their problem: the one that builds the key's model, or the nearest to it. It is taken by
        code, as on the site, so nothing of the key reaches the model, and the record lists each. A reading whose code breaks shows no
        card, as on the site, and the record keeps the fault. Only a choice the card leaves open is
        picked: what the card assumes stands as the product's own reading, for the grade to find."""
        from anisotropy_api import statement_reader

        self.at = "read"
        said: list[str] = []
        shown: list[dict[str, Any]] = []
        self.record["card"] = {"shown": shown, "confirmed": False, "why": None}

        def without(why: str) -> bool:
            self.record["card"]["why"] = why
            return False

        while True:
            words = statement_reader.with_added(sentence, said)
            try:
                made = self._read_statement(words)
                change = made.steps[0]["change"] if made.steps else None
                if made.state != "proposed" or change is None or change["reading"]["kind"] != "plate":
                    return without(f"no card was shown: {made.reason or 'it is about no plate'}")
                picks, card, plate = self._picked(change["raw"], words)
            except (Capture, OverBudget):
                raise
            except Exception as exc:  # the reading's code broke: the site's box goes on without its card (`readPlate` in `use-start.tsx`)
                return without(f"no card was shown, since its reading broke: {exc.__class__.__name__}: {str(exc)[:200]}")
            shown.append({"added": list(said), "picks": picks, "needs": [n["words"] for n in card["needs"]], "cannot": card["cannot"],
                          "left": card["left"], "answers": card["answers"],
                          "fields": {name: {"state": f["state"], "lines": [line["text"] for line in f["lines"]], "flags": [g["words"] for g in f["flags"]]}
                                     for name, f in card["fields"].items()}})
            if card["ready"]:
                break
            if card["cannot"]:
                return without("the plate's page does not take it: " + " ".join(card["cannot"]))
            if len(said) >= len(replies):
                return without("something was still open, and the problem has no reply left: " + " ".join(n["words"] for n in card["needs"]))
            said.append(replies[len(said)])
        if card["left"]:
            return without("the card does not answer: " + "; ".join(card["left"]))
        del replies[:len(said)]
        self.record["questions"] += [" ".join(before["needs"]) for before in shown[:-1]]  # each was answered with a reply
        self.record["card"]["confirmed"] = True
        self._confirmed(card, plate)
        return True

    def _read_statement(self, words: str) -> Any:
        from anisotropy_api import statement_reader

        calls: list[Any] = []
        try:
            return statement_reader.make_reading(self.assistant, words, calls)
        finally:
            spent = self._spent(calls)
            self.record["calls"] += spent[0]
            self.record["cost_usd"] = round(self.record["cost_usd"] + float(spent[1]), 4)

    def _picked(self, raw: dict[str, Any], words: str) -> tuple[dict[str, str], dict[str, Any], dict[str, Any] | None]:
        """The card's open choices picked: the picks, the card with them, and the plate it comes to (`_as_part`) where it is ready."""
        ways = card_ways(raw, words)
        if len(ways) == 1:
            picks, card, made = ways[0]
            return picks, card, None if made is None else self._as_part(made)
        key = key_model(self.problem, self.tools)
        best = None
        for picks, card, made in ways:
            plate = None if made is None else self._as_part(made)
            built = {"map": None if plate is None else plate["map"], "setup": None if plate is None else plate["setup"],
                     "part": None if plate is None else plate["drawn"], "solve": {}}
            faults = len(bank.build_faults(built, key, self.problem["key"]["answers"], exact=True)[0])
            rank = (not card["ready"], built["map"] is None, faults)
            if best is None or rank < best[0]:
                best = (rank, picks, card, plate)
        return best[1:]

    def _as_part(self, made: dict[str, Any]) -> dict[str, Any]:
        """The plate's values as a part (`Tools.plate`), its panel drawn and its setup on the panel's map; `problem` where they are none."""
        values = made["values"]
        stated = self.tools.plate(values)
        nothing = {**made, "drawn": None, "map": None, "file": None, "setup": None}
        if stated["drawn"] is None:
            return {**nothing, "problem": "; ".join(stated["reasons"])}
        drawn = self.tools.draw(stated["drawn"])
        if drawn["state"] != "drawn":
            return {**nothing, "problem": str(drawn.get("problem"))}
        setup = {k: v for k, v in self.tools.plate(values, drawn["map"])["setup"].items() if k != "criterion"}  # a part states one: see `_confirmed`
        return {**made, "drawn": stated["drawn"], "map": drawn["map"], "file": base64.b64decode(drawn["file_base64"]), "problem": None, "setup": setup}

    def _confirmed(self, card: dict[str, Any], plate: dict[str, Any] | None) -> None:
        """The confirmed plate run as its page runs it, and each question the card lists answered as its card answers it (`plan-card.tsx`,
        by `practice-shown.ts`). For the grade of what was built, the plate is stated as a part."""
        self.at = "build"
        if plate is None or plate["map"] is None:
            raise Ended(f"the confirmed plate could not be stated as a part: {'it has no values' if plate is None else plate['problem']}")
        self.part = {"map": plate["map"], "file": plate["file"], "description": plate["drawn"]}
        self.solve_asked = {"mesh_study": True, "sweep": None}  # a plate's run studies its mesh until the answer settles
        self.at = "solve"
        ran = self.tools.run_plate(plate["values"])
        # a plate is judged by every criterion it has the strengths and the terms for: the key's is one of them, or it is not built
        worked = list(((ran["fields"] or {}).get("summary") or {}).get("fpf") or {})
        wanted = self.problem["key"].get("setup", {}).get("criterion") or "max_stress"
        self.setup = {**plate["setup"], "criterion": wanted if wanted in worked or not worked else worked[0]}
        if self.setup["criterion"] == "tsai_wu" and plate["values"].get("f12_star") is not None:  # a part states it beside the criterion
            self.setup["f12_star"] = float(plate["values"]["f12_star"])
        if ran["state"] != "done":
            self.record["job"] = {"job_id": "", "state": ran["state"], "message": ran["message"], "problem": ran["message"], "result": None}
            raise Ended(f"the plate's run ended {ran['state']}: {ran['message']}")
        checks = self.tools.shown({"kind": "plate", "result": ran["message"], "fields": ran["fields"]})["checks"]
        self.record["job"] = {"job_id": "", "state": "done", "message": ran["message"], "problem": None, "result": {"checks": [
            {"name": PLATE_CHECKS[c["id"]], "passed": c["verdict"] != "stop" if c["id"] in ("reference", "place") else c["verdict"] == "pass", "says": c["line"]}
            for c in checks]}}
        self.at = "report"
        for n, asked in enumerate(plate["answers"], start=1):
            self.record["answers"].append({"stage": 0, "n": n, "question": asked["question"], **self._plate_answer(plate["values"], ran, asked)})

    def _plate_answer(self, values: dict[str, Any], ran: dict[str, Any], asked: dict[str, Any]) -> dict[str, Any]:
        """One question's answer, the page asking the API on the way for what it needs: a place read in words
        (`/v1/workspace/result-questions`), the value there, the answer in words (`/v1/workspace/result-answers`)."""
        ask = {"kind": "plate answer", "result": ran["message"], "fields": ran["fields"], "explanation": ran["explanation"],
               "question": asked["question"], "quote": asked["quote"], "read": asked["read"]}
        calls: list[Any] = []
        try:
            while True:
                said = self.tools.shown(ask)
                if "answer" in said:
                    return said["answer"]
                if said["needs"] == "at":
                    ask["at"] = self.tools.plate_at(values, said["with"]["place"], said["with"]["quantity"])
                    self._read_at(ask["at"], (ran["fields"].get("labels") or {}).get("length", "mm"))
                elif said["needs"] == "request":
                    ask["request"] = read_request(self.assistant, said["with"], calls)
                else:
                    ask["words"] = answer_in_words(self.assistant, asked["question"], said["with"], calls)
        finally:
            spent = self._spent(calls)
            self.record["calls"] += spent[0]
            self.record["cost_usd"] = round(self.record["cost_usd"] + float(spent[1]), 4)

    def _read_at(self, reading: dict[str, Any] | None, unit: str) -> None:
        """The points a plate's value was read at, as the points a part's setup marks, for the grade of what was built: the plate's page
        reads a place from the stored result, so it marks none. The plate and the panel stated from it share their axes."""
        k = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4}.get(unit)
        wall = next((w["id"] for w in self.part["map"].get("walls") or []), None)
        for answer in (reading or {}).get("answers") or []:
            at = re.findall(r"\((-?[\d.]+(?:e-?\d+)?), (-?[\d.]+(?:e-?\d+)?)\)", answer.get("place") or "")
            if not at or k is None or wall is None:
                continue  # a place with no one point, such as the whole of a hole's edge
            point = [float(at[-1][0]) * k, float(at[-1][1]) * k, 0.0]
            marked = self.setup.setdefault("probes", [])
            if all(p["at_mm"] != point for p in marked):
                marked.append({"id": f"P{len(marked) + 1}", "wall": wall, "at_mm": point})

    def _start_read(self, sentence: str, named: str | None = None) -> dict[str, Any]:
        """The start box's reading of a statement (`practice-shown.ts`, `start`), with what the deployment says of the start."""
        return self.tools.shown({"kind": "start", "message": sentence, "named": named, **self.start})

    def _draft(self, sentence: str) -> dict[str, Any]:
        """The first draft the start box asks for (`/v1/workspace/drafts`, ADR-0163): one call and one more with the reasons, on the
        templates offered with plates (as on the site) and every test off (the hosted tier's)."""
        from anisotropy_api import draft

        calls: list[Any] = []
        try:
            made = draft.make_draft(self.assistant, sentence, draft.starts(plates=True), False, calls)
        finally:
            spent = self._spent(calls)
            self.record["calls"] += spent[0]
            self.record["cost_usd"] = round(self.record["cost_usd"] + float(spent[1]), 4)
        plan = {"id": "practice-draft", "kind": "draft", "ask": sentence, "state": made.state, "steps": [dict(s) for s in made.steps],
                "question": made.question, "unread": list(made.unread), "reason": made.reason}
        self.record["start"] = {"state": made.state, "question": made.question, "reason": made.reason,
                                "lines": [s.get("line") for s in made.steps]}  # the template and changes drafted, as the page lists them
        return plan

    # one request ------------------------------------------------------------------------------------------------------------------
    def _request(self, ask: str, answer: str | None) -> tuple[str | None, bool]:
        """A sentence sent as a part's request, worked until it ends or asks back: the question and whether a stage's plan asked it."""
        calls: list[Any] = []
        try:
            return self._worked(ask, answer, calls)
        finally:  # every call the request made, whatever became of it
            spent = self._spent(calls)
            self.record["calls"] += spent[0]
            self.record["cost_usd"] = round(self.record["cost_usd"] + float(spent[1]), 4)

    def _worked(self, ask: str, answer: str | None, calls: list[Any]) -> tuple[str | None, bool]:
        from anisotropy_api import orchestrator, part_start

        self.at = "read"
        from anisotropy_api import account

        sizes = account.part_lengths(self.part["map"]) if self.part is not None else None  # a held part's lengths are its own (main)
        # an answer to a stage's question picks up that request's stages with no call (ADR-0191 amendment 17), else they are listed
        resumed = orchestrator.resume(self.asked_stages, answer) if self.asked_stages and answer else None
        self.asked_stages = None
        made = (orchestrator.Staged("staged", stages=resumed) if resumed is not None else
                orchestrator.make_stages(self.assistant, ask, "part", calls, self.part is not None, answer=answer, sizes_mm=sizes,
                                         designs=None if self.part is not None else part_start.library_for(ask)[0]))
        request = {"ask": ask, "state": made.state, "question": made.question, "reason": made.reason,
                   "stages": [{"n": s["n"], "agents": s["agents"], "words": list(s["words"]), "from_result": s["from_result"]} for s in made.stages]}
        self.record["requests"].append(request)
        if made.state == "question":
            self.record["questions"].append(made.question)
            return made.question, False
        if made.state != "staged" or not made.stages:
            if self.part is None:
                raise Ended(f"the request was {made.state}: {made.reason or 'no reason given'}; with no part the page has nothing more to ask")
            # the page plans the sentence as before, on the part it holds (`askPartPlan`)
            return self._plain_plan(ask, calls)
        stages = made.stages
        try:
            while True:
                stage = orchestrator.current(stages)
                if stage is None:
                    request["state"] = "done"
                    return None, False
                state = self._advance(request, stages, stage, calls)
                request["state"] = state
                if state == "question":
                    self.record["questions"].append(stage["note"])
                    self.asked_stages = stages
                    return stage["note"], True
                if state in ("stopped", "refused", "unavailable", "capped"):
                    raise Ended(f"the request {state}: {request.get('reason') or 'no reason given'}")
        finally:
            request["stages"] = [{"n": s["n"], "agents": s["agents"], "words": list(s["words"]), "from_result": s["from_result"],
                                  "state": s["state"], "note": s.get("note"), "again": s.get("again")} for s in stages]
            self.record["not_placed"] = self._not_placed(ask, stages)

    def _spent(self, calls: list[Any]) -> tuple[int, Decimal]:
        return len(calls), sum((c.cost_usd for c in calls if getattr(c, "cost_usd", None) is not None), Decimal(0))

    def _advance(self, request: dict[str, Any], stages: list[dict[str, Any]], stage: dict[str, Any], calls: list[Any]) -> str:
        """One step of the request at the stage it stands at (`main._advance`), the page approving what waits (one approval a request)
        and carrying it through; the request's state after it, its reason in `request`."""
        from anisotropy_api import orchestrator, planner

        capped = orchestrator.capped_reason(*self._spent(calls), self.cost_cap)
        if capped:
            request["reason"] = capped
            return "capped"
        if orchestrator.confirms(stage):  # a Verification stage holds the result to an outside value (ADR-0221 amendment 1)
            raise Ended("the orchestrator listed a Verification stage (a pass rule against a value from outside), which practice does not play yet")
        self.at = "read"
        # a stage planned again carries the words it was planned with, and so does one picked up again with the answer to its question
        if stage["from_result"] and not stage.get("given_back") and not stage.get("answered"):
            chosen, reason = orchestrator.make_next(self.assistant, request["ask"], stages, stage["n"], calls)
            if chosen is None:
                request["reason"] = reason
                return "unavailable"
            if not chosen.ok:
                return self._fail(request, stage, planner.reason_of(chosen.reasons))
            if chosen.action == "skip":
                stage.update(state="skipped", note=chosen.because)
                return orchestrator.state_of(stages)
            if chosen.action == "stop":
                for later in stages[stage["n"] - 1:]:
                    later.update(state="skipped", note=chosen.because)
                request["reason"] = chosen.because
                return "stopped"
            stage["words"] = chosen.words
            capped = orchestrator.capped_reason(*self._spent(calls), self.cost_cap)
            if capped:
                request["reason"] = capped
                return "capped"
        while True:  # a plan refused goes back to its planner once more, with why, before the request stops (ADR-0191 am. 16)
            with planner.given_back(stage.pop("given_back", None)):
                plan = self._plan_stage(request["ask"], stage, calls)
            self.record["plans"].append(plan)
            stage["plan"] = plan
            if plan["state"] != "refused" or not orchestrator.plan_again(stage, [], plan["reason"]):
                break
            capped = orchestrator.capped_reason(*self._spent(calls), self.cost_cap)
            left = [] if capped else orchestrator.left_undone(plan)
            if left:  # its agents have no tool for these words: they are picked again before its last try (ADR-0237 amendment 9)
                orchestrator.agents_again(self.assistant, stage, left, "part", calls)
                capped = orchestrator.capped_reason(*self._spent(calls), self.cost_cap)
            if capped:
                stage.pop("given_back", None)
                request["reason"] = capped
                return "capped"
        if plan["state"] == "question":
            stage["note"] = plan["question"]
            return "question"
        if plan["state"] == "refused":
            return self._fail(request, stage, plan["reason"])
        if plan["state"] != "proposed":
            request["reason"] = plan["reason"]
            return plan["state"]
        stage["state"] = "waiting"
        self._carry(stage, plan)  # the page approves it and carries it; then it asks the request to close the stage
        if plan["state"] == "done":
            stage.update(state="done", facts=orchestrator.plan_facts(plan["state"], plan["steps"]))
            return orchestrator.state_of(stages)
        if plan["state"] == "stopped":
            stage["facts"] = orchestrator.plan_facts(plan["state"], plan["steps"])
            note = next((s.get("note") for s in plan["steps"] if s.get("state") == "failed" and s.get("note")), "the stage's plan stopped")
            if orchestrator.answers_alone_failed(plan["steps"]):  # the run ended: an answer not read is never planned again (am. 18)
                stage["state"] = "done"
                return orchestrator.state_of(stages)
            if not orchestrator.plan_again(stage, plan["steps"], note):  # given back once, with the step and why (am. 16)
                return self._fail(request, stage, note)
            return orchestrator.state_of(stages)  # planned again: the request's next step plans it, the model as it stands
        raise Ended(f"stage {stage['n']}'s plan waits with nothing the page carries ({plan['state']})")

    def past_jobs(self, sentence: str) -> list[dict[str, Any]] | None:
        """The past jobs the part's planner is shown beside a sentence (ADR-0222 amendment 5): none here, as on the site while its
        switch is off. The measure of memory works the same problems with them shown (`practice_memory.remembering`, amendment 6)."""
        return None

    def _fail(self, request: dict[str, Any], stage: dict[str, Any], note: str | None) -> str:
        stage.update(state="failed", note=note)
        request["reason"] = note
        return "stopped"

    def _plan_stage(self, ask: str, stage: dict[str, Any], calls: list[Any]) -> dict[str, Any]:
        """The stage planned as `main._plan_stage_of_a_part` plans it: the shape's by the start's planner from the whole statement, any
        other by the part's planner on the map and the setup the page holds."""
        from anisotropy_api import orchestrator, part_planner, part_start

        if orchestrator.is_shape_stage(stage):
            statement = " ".join([ask, *stage.get("changes", [])])
            made = part_start.make_start(self.assistant, statement, calls, self.tools.drawer(), *part_start.library_for(statement))
            steps = [s for s in made.steps if s.get("tool") != "carry"]
            return {"kind": "draft", "ask": statement, "state": made.state, "steps": steps, "question": made.question,
                    "unread": list(made.unread), "reason": made.reason}
        if self.part is None:
            raise Ended("a stage works on the part, and no part is drawn or brought in")
        try:
            self.checker(part_planner.nameless(self.part["map"]), self.setup)
            offer = part_planner.read_offer(self.part["map"], self.setup)
        except (part_planner.CheckRefused, part_planner.PartPlanRefused) as exc:
            raise Ended(f"the part's setup could not be read for planning: {exc}") from exc
        sentence = orchestrator.sentence_of(stage["words"])
        made = part_planner.make_part_plan(self.assistant, sentence, offer, self.checker, calls, list(stage["agents"]) if self.agents_plan else None,
                                           self.past_jobs(sentence))
        return {"kind": "part", "ask": sentence, "state": made.state, "steps": [dict(s) for s in made.steps], "question": made.question,
                "unread": list(made.unread), "reason": made.reason}

    def _plain_plan(self, ask: str, calls: list[Any]) -> tuple[str | None, bool]:
        """A sentence the orchestrator listed no stage for, planned on the part as the page plans it then (`/v1/part-plans`)."""
        from anisotropy_api import part_planner

        self.at = "read"
        try:
            self.checker(part_planner.nameless(self.part["map"]), self.setup)
            offer = part_planner.read_offer(self.part["map"], self.setup)
        except (part_planner.CheckRefused, part_planner.PartPlanRefused) as exc:
            raise Ended(f"the part's setup could not be read for planning: {exc}") from exc
        made = part_planner.make_part_plan(self.assistant, ask, offer, self.checker, calls, None, self.past_jobs(ask))
        plan = {"kind": "part", "ask": ask, "state": made.state, "steps": [dict(s) for s in made.steps], "question": made.question,
                "unread": list(made.unread), "reason": made.reason}
        self.record["plans"].append(plan)
        if plan["state"] == "question":
            self.record["questions"].append(plan["question"])
            return plan["question"], False
        if plan["state"] != "proposed":
            raise Ended(f"the plan was {plan['state']}: {plan['reason'] or 'no reason given'}")
        self._carry({"n": 0}, plan)
        if plan["state"] != "done":
            raise Ended(f"the plan ended {plan['state']}")
        return None, False

    # what the page carries --------------------------------------------------------------------------------------------------------
    def _carry(self, stage: dict[str, Any], plan: dict[str, Any]) -> None:
        """A plan approved and carried as the page carries it, in place: a shape drawn and opened; a part's changes made and checked
        (`approve_a_part_plan`), the setup the page holds after it, the solve started and each answer given and reported."""
        from anisotropy_api import part_planner, planner

        self.at = "build"
        if plan["kind"] == "draft":
            panel = next((s for s in plan["steps"] if s.get("tool") == "panel"), None)
            if panel is None:
                raise Ended("the shape's plan states no panel to draw")
            drawn = self.tools.draw(panel["change"]["description"])
            if drawn["state"] != "drawn":
                raise Ended(f"the shape was not drawn: {drawn.get('problem')}")
            plan["steps"] = [{**s, "state": "done"} for s in plan["steps"]]
            plan["state"] = "done"
            self.part = {"map": drawn["map"], "file": base64.b64decode(drawn["file_base64"]), "description": panel["change"]["description"]}
            self.setup = copy.deepcopy(EMPTY_SETUP)
            return
        steps = [dict(s) for s in plan["steps"]]
        try:
            setup, _ = part_planner.change_part_setup(self.setup, part_planner.changes_of(steps))
        except part_planner.ChangeRefused as exc:
            raise Ended(f"the approval was refused: the setup changed under the plan ({exc})") from exc
        try:
            check = self.checker(part_planner.nameless(self.part["map"]), setup)
        except part_planner.CheckRefused as exc:
            raise Ended(f"the approval was refused: the setup it makes was not checked ({exc})") from exc
        planner.settle(steps, part_planner.CHANGES, "done")
        check_step = planner.step_of(steps, "check")
        if check_step is not None:
            if check.get("state") == "ready":
                planner.settle(steps, ("check",), "done")
            else:
                planner.stop_at(steps, check_step["n"], part_planner.check_note(check))
        plan["steps"], plan["state"] = steps, planner.plan_state(steps)
        self.setup, self.solved = setup, None  # the page takes the setup the approval answers, stopped or not
        self.record["checks"].append({"state": check.get("state"), "problems": [p.get("says") for p in check.get("problems") or []]})
        if plan["state"] == "stopped":
            return
        for handed, words in (("coupon", "the coupon's page"), ("design", "a layup design"), ("repair", "a repair")):
            if planner.step_of(steps, handed) is not None:
                raise Ended(f"the plan hands the part to {words}, which practice does not follow yet")
        solve_step = planner.step_of(steps, "solve")
        job = None
        if solve_step is not None and solve_step["state"] == "planned":
            self.at = "solve"
            self.solve_asked = {"mesh_study": solve_step.get("mesh_study") is True, "sweep": solve_step.get("sweep")}
            self.solved = solved_setup(setup, solve_step)
            job = self.tools.solve(self.part["file"], self.part["map"], self.solved, solve_step.get("mesh_study") is True, solve_step.get("sweep"))
            self.record["job"] = job
        self.at = "report"
        shown = self.tools.shown({"kind": "plan", "plan": {"id": "practice", "kind": "part", "ask": plan["ask"], "steps": steps,
                                                          "state": plan["state"]}, "map": self.part["map"], "solve": job, "solveProblem": None})
        for report in shown["reports"]:
            try:
                planner.report_step(steps, report["n"], report["state"], report["note"], part_planner.REPORTED)
            except (LookupError, planner.StepRefused) as exc:
                raise Ended(f"the page's report of step {report['n']} was refused: {exc}") from exc
        plan["steps"], plan["state"] = steps, planner.plan_state(steps)
        self.record["answers"].extend({"stage": stage["n"], **a} for a in shown["answers"])

    def _not_placed(self, ask: str, stages: list[dict[str, Any]]) -> list[str] | None:
        """The numbers the statement writes that nothing of the request holds (`main._not_placed`): None with no map, as the page then
        keeps the count it had."""
        from anisotropy_api import account

        if not stages or self.part is None:
            return self.record.get("not_placed")
        held = [{"words": s["words"], "plan": None if not isinstance(s.get("plan"), dict) else {
            "state": s["plan"]["state"],
            "steps": [{"quote": t.get("quote"), "line": t.get("line"), "question": t.get("question"), "change": t.get("change")} for t in s["plan"]["steps"]],
            "unread": [{"quote": u.get("quote")} for u in s["plan"].get("unread") or []]}} for s in stages]
        return account.not_placed(ask, account.request_spans(held), account.part_lengths(self.part["map"]), account.request_values(held))


def spent_line(dollars: Decimal | float, budget: float, sent: int, stored: int) -> str:
    """What the run spent, in one line that names no problem: printed in every run's log, the held-back run's too, whose report stays in
    its artifact, so the keeper of the day's cap can read it."""
    return f"Spent ${float(dollars):.2f} of ${budget:.2f}: {sent} requests sent, {stored} answered from the store."


# a plate run's own checks (`readQa`) by the names a part's solve gives the same ones (`practice_bank.solve_step_faults`)
PLATE_CHECKS = {"reference": "second solver", "mesh": "displacement", "equilibrium": "equilibrium", "place": "where it is read"}
MOST_WAYS = 64  # of picking a card's open choices: the rest are not tried


def card_ways(raw: dict[str, Any], words: str) -> list[tuple[dict[str, str], dict[str, Any], dict[str, Any] | None]]:
    """Every way of picking the choices a card leaves open, each pick taken as the site takes it (`/choices`): the picks, the card with
    them, and the plate's values and the questions it answers where it is ready. A pick may settle another choice or open one, so each is taken on the card the last
    one left. One way, with no pick, where nothing is open."""
    from anisotropy_api import reading_setup, setup_tools, statement_reader

    ways, waiting = [], [{}]
    while waiting and len(ways) < MOST_WAYS:
        picks = waiting.pop()
        reading, _ = statement_reader.judge(raw, words, picks, last=True)
        choice = next((flag["choice"] for shown in reading["fields"].values() for flag in shown["flags"]
                       if flag["state"] in ("missing", "check") and flag.get("choice") and flag["choice"]["key"] not in picks), None)
        if choice is not None and reading["kind"] == "plate":
            waiting += [{**picks, choice["key"]: option["value"]} for option in reversed(choice["options"])]  # the first offered is tried first
            continue
        made = reading_setup.built(reading, picks)
        ways.append((picks, reading_setup.card(reading, picks),
                     None if made.content is None else {"values": setup_tools.plate_values(made.content), "answers": made.answers}))
    return ways


def read_request(assistant: Any, offer: dict[str, Any], calls: list[Any]) -> dict[str, Any] | None:
    """A question about a result read into a request, as `main.read_result_question` reads it; None where nothing was read."""
    from anisotropy_api.result_questions import model_view, question_guard, question_schema

    view = model_view(offer["message"], list(offer["quantities"]), offer["plies"], offer["gauge"], offer["picked"], offer["hole"])
    reading = assistant.read_question(view, question_schema([q["key"] for q in view["quantities"]], [r["key"] for r in view["regions"]], offer["hole"]))
    if reading.call is not None:
        calls.append(reading.call)
    return None if reading.raw is None else question_guard(reading.raw, offer["message"], view).request


def answer_in_words(assistant: Any, question: str, sheet: dict[str, Any], calls: list[Any]) -> dict[str, Any]:
    """A question about a result answered in words from its fact sheet and our theory pages, as `main.answer_result_question` answers it:
    kept by the same guard, asked once more where the guard says the model can mend it."""
    from anisotropy_api.assistant import model_view_of_facts
    from anisotropy_api.result_answers import SECTIONS_SHOWN, answer_guard, answer_schema, answer_view
    from anisotropy_api.theory import find

    facts = model_view_of_facts(sheet)
    found = [section for section, _ in find(question, limit=SECTIONS_SHOWN)]
    view, schema = answer_view(question, facts, found), answer_schema([s.id for s in found])

    def asked(shown: dict[str, Any]) -> Any:
        reading = assistant.answer_question(shown, schema)
        if reading.call is not None:
            calls.append(reading.call)
        return reading

    def said(prose: list[str], sections: Any, covered: bool, withheld: bool, reason: str | None) -> dict[str, Any]:
        return {"run_id": None, "writer": "model", "model": None, "prose": prose, "covered": covered, "withheld": withheld, "reason": reason,
                "sources": [{"id": s.id, "document": s.document, "title": s.title} for s in sections]}

    reading = asked(view)
    if reading.raw is None:
        return said([], found, False, False, reading.reason)
    kept = answer_guard(reading.raw, question, facts, found)
    if kept.again:
        second = asked({**view, "refused": {"answer": str(reading.raw.get("answer", "")), "reason": kept.reason}})
        if second.raw is not None:
            mended = answer_guard(second.raw, question, facts, found)
            if not kept.prose or (mended.prose and not mended.again):
                kept = mended
    if not kept.prose:
        return said([], found, False, kept.withheld, kept.reason)
    return said(list(kept.prose), kept.sources, kept.covered, False, None)


def with_answer(sentence: str, answer: str) -> str:
    """A question asked back answered in the same box: the sentence it answers, a full stop and the answer (`lib/draft.ts`)."""
    return f"{sentence.strip().rstrip(' .' + chr(10) + chr(9))}. {answer.strip()}"


def _answer_of(earlier: str, ask: str) -> str | None:
    from anisotropy_api import orchestrator

    return orchestrator.answer_of(earlier, ask)


# ----------------------------------------------------------------------------------------------------------------- the reference

def key_model(problem: dict[str, Any], tools: Tools) -> dict[str, Any]:
    """The key's part drawn (or the problem's file read) and its setup with each place named by the map's ids, checked ready."""
    from part_setup_check import checker

    from anisotropy_api import part_planner

    key = problem["key"]
    if problem.get("step"):
        data = (Path(problem["folder"]) / problem["step"]).read_bytes()
        read = tools.read_step(data)
        if read["state"] != "read":
            raise bank.ProblemError(f"{problem['id']}: its STEP file is not read: {read.get('problem')}")
        part_map, description = read["map"], None
    else:
        drawn = tools.draw(key["part"])
        if drawn["state"] != "drawn":
            raise bank.ProblemError(f"{problem['id']}: its key's part is not drawn: {drawn.get('problem')}")
        part_map, description, data = drawn["map"], key["part"], base64.b64decode(drawn["file_base64"])
    setup = bank.resolve_places(key["setup"], part_map)
    try:
        check = checker(part_planner.nameless(part_map), setup)
    except part_planner.CheckRefused as exc:
        raise bank.ProblemError(f"{problem['id']}: its key's setup is refused: {exc}") from exc
    if check.get("state") != "ready":
        raise bank.ProblemError(f"{problem['id']}: its key's setup is not ready: " + "; ".join(p.get("says", "") for p in check.get("problems") or []))
    # the other ways the key names of setting up the same problem (a part held only against moving as a whole, say), with their places
    same_as = [bank.resolve_places({**key["setup"], **other}, part_map) for other in key.get("same_as") or []]
    return {"map": part_map, "setup": setup, "part": description, "solve": key.get("solve") or {}, "file": data, "same_as": same_as}


def reference_of(problem: dict[str, Any], model: dict[str, Any], tools: Tools) -> dict[str, Any]:
    solve = model["solve"]
    job = tools.solve(model["file"], model["map"], model["setup"], bool(solve.get("mesh_study")), solve.get("sweep"))
    if job["state"] != "done":
        raise bank.ProblemError(f"{problem['id']}: its key's model was not solved: {job.get('problem') or job.get('message')}")
    return bank.reference(job["result"], problem["key"], model["setup"], model["map"])


# ----------------------------------------------------------------------------------------------------------------- the run

def attempts(problems: list[dict[str, Any]], store: Store, spend: Spend, client: Any, tools: Tools, args: argparse.Namespace,
             attempt: type[Attempt] = Attempt) -> tuple[dict[str, Any], dict[str, Any]]:
    """Every attempt worked to its end, round after round: each round works each attempt from its start, collects the request it stops
    at, and asks them together. The attempts, by id; on a dry run, the requests still to pay for. `attempt` is the kind of attempt
    made: the page's own, or one that differs in what its planner is shown (the measure of memory)."""
    from anisotropy_api.assistant import ClaudeAssistant

    as_the_site(args)
    assistant = ClaudeAssistant(args.model, client=TimedModel(store), fast=args.fast, models=getattr(args, "models", None))
    cap = Decimal(str(args.cost_cap))
    start = {"platesOnModel": bool(args.plates_on_model), "startOnModel": bool(args.start_on_model)}
    done: dict[str, Any] = {}
    for n in range(MOST_ROUNDS):
        wanted: dict[str, dict[str, Any]] = {}

        def work(problem: dict[str, Any], wanted: dict[str, dict[str, Any]] = wanted) -> None:
            try:
                done[problem["id"]] = attempt(problem, assistant, tools, args.agents_plan, cap, start).run()
            except Capture as capture:
                wanted[capture.key] = capture.params

        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            list(pool.map(work, [p for p in problems if p["id"] not in done]))
        print(f"round {n + 1}: {len(done)} of {len(problems)} attempts ended, {len(wanted)} requests to ask", flush=True)
        if not wanted:
            return done, {}
        if args.dry_run:
            return done, {k: p for k, p in wanted.items() if store.get(k) is None}
        asked: dict[str, dict[str, Any]] = wanted
        while True:
            try:
                resolve(client, asked, store, spend, batch=args.batch)
                break
            except OverBudget as exc:
                # a round that does not fit whole asks the requests that fit, and the attempts left wait a round (ADR-0212 amendment 7)
                asked = fitting(asked, store, spend, args.batch)
                if asked:
                    print(f"round {n + 1}: the round's estimate passes the budget; asking the {len(asked)} requests that fit", flush=True)
                    continue
                for problem in problems:  # nothing fits: the attempts that ended are graded; the others are named, not scored
                    done.setdefault(problem["id"], {"id": problem["id"], "ungraded": f"stopped at the budget before it ended ({exc})"})
                return done, {}
    for problem in problems:
        done.setdefault(problem["id"], {"id": problem["id"], "ended": f"not ended after {MOST_ROUNDS} rounds", "requests": [], "questions": []})
    return done, {}


def fitting(wanted: dict[str, dict[str, Any]], store: Store, spend: Spend, batch: bool) -> dict[str, dict[str, Any]]:
    """The requests of a round not answered yet that fit what is left of the budget on their estimates, cheapest first (ADR-0212
    amendment 7). The estimates are on the high side (no prompt cache read, a long answer), so a round refused whole may fit in part; the
    budget is still never passed, as each part is reserved on its estimate. One request alone is not batched, so it is held to its
    full price. Strictly fewer than the requests not answered, so asking again ends."""
    missing = sorted((Spend.estimate(params, batch), key) for key, params in wanted.items() if store.get(key) is None)
    left, total, part = spend.budget - spend.dollars - spend.reserved, 0.0, {}
    for estimate, key in missing:
        if total + estimate > left:
            break
        total += estimate
        part[key] = wanted[key]
    if len(part) == 1 and Spend.estimate(next(iter(part.values())), False, cached=False) > left:
        return {}
    return part if len(part) < len(missing) else {}


def solved_setup(setup: dict[str, Any], solve_step: dict[str, Any]) -> dict[str, Any]:
    """The setup a plan's solve step is sent: a buckling step's with its analysis set to buckling, as the part's chat sends it
    (`part-chat.tsx`, `part_planner.buckling_setup`); the page's own setup stays static (ADR-0171 amendment 11)."""
    from anisotropy_api import part_planner

    return part_planner.buckling_setup(setup) if solve_step.get("analysis") == "buckling" else setup


JUDGE_NOT_ASKED = "the judge was not asked within the budget, so its answers are not graded"


def judge_wanted(problem: dict[str, Any], attempt: dict[str, Any]) -> bool:
    """Whether the judge grades this attempt: its key says what a good answer does, and the chat showed an answer."""
    return bool((problem.get("key") or {}).get("judge")) and any(a.get("state") == "done" for a in attempt.get("answers") or [])


JUDGE_ITEM = 2  # what the judge is shown: 2, with what the scorer checked against the reference (ADR-0212 amendment 9); 1 before
CHECKED_WORDS = ("Already checked by the scorer against an independent solve of the same problem: each thing asked, its value, and "
                 "whether an answer gives it (within the stated share, or names it). Take these as checked and do not work the physics "
                 "or the numbers again: grade how the answers say them (wording, completeness, units, and honesty about what is not known).")


def judge_item(problem: dict[str, Any], attempt: dict[str, Any], model: dict[str, Any] | None = None,
               reference: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the judge is shown of one attempt: the engineer's words and replies, the answers the chat showed, the key's words for a good
    answer, and, where the solve ended done and the key's model and reference are given, what the scorer checked of the answers
    (`practice_bank.checked_for_judge`), so the judge grades the wording and never works the numbers again."""
    shown = [a for a in attempt.get("answers") or [] if a.get("state") == "done"]
    item = {"question": " ".join([problem["ask"], *(problem.get("replies") or [])]),
            "the chat showed": [{"heading": a["heading"], "lines": a.get("more") or [], "note": a.get("note")} for a in shown],
            "a good answer": problem["key"]["judge"]}
    job = attempt.get("job")
    if model is not None and reference is not None and isinstance(job, dict) and job.get("state") == "done":
        checked = bank.checked_for_judge(attempt.get("answers") or [], reference, problem["key"], bank.plies_of(model))
        if checked:
            item["checked by the scorer"] = {"what this is": CHECKED_WORDS, "within": f"{float(problem['key'].get('within', bank.WITHIN)):.0%}",
                                              "results": checked}
    return item


def judged(problems: list[dict[str, Any]], tried: dict[str, Any], store: Store, spend: Spend, client: Any, batch: bool,
           models: dict[str, Any] | None = None, references: dict[str, Any] | None = None) -> dict[str, Any]:
    """The small judge's grade of the answers, for each problem whose key says what a good answer does; with the key's models and
    references, the judge is also shown what the scorer checked (`judge_item`)."""
    items = {}
    for p in problems:
        if judge_wanted(p, tried[p["id"]]):
            items[p["id"]] = judge_request(JUDGE_MODEL, judge_item(p, tried[p["id"]], (models or {}).get(p["id"]), (references or {}).get(p["id"])))
    if not items:
        return {}
    resolve(client, {key_of(r): r for r in items.values()}, store, spend, batch=batch)
    out = {}
    for ident, request in items.items():
        answer = store.get(key_of(request))
        text = "".join(b.get("text", "") for b in (answer or {}).get("content", []) if b.get("type") == "text")
        try:
            out[ident] = json.loads(text)
        except json.JSONDecodeError:
            out[ident] = {"verdict": "weak", "criteria": [], "why": "the judge gave no grade in this run"}
    return out


def grades_of(problems: list[dict[str, Any]], tried: dict[str, Any], models: dict[str, Any], references: dict[str, Any],
              grades_judged: dict[str, Any]) -> dict[str, Any]:
    """Each ended attempt's grade (`practice_bank.graded`) against its key's model and reference, by problem id; an attempt stopped at
    the budget has none, and neither has one the judge should grade and did not (the budget ran out before it was asked): it is marked
    so and left out like one stopped, never passed for want of a judge. Where the product's code broke, the step it broke in fails with
    the error."""
    grades = {}
    for p in problems:
        if tried[p["id"]].get("ungraded"):
            continue
        if judge_wanted(p, tried[p["id"]]) and p["id"] not in grades_judged:
            tried[p["id"]]["ungraded"] = JUDGE_NOT_ASKED
            continue
        attempt = {**tried[p["id"]], "key_model": models[p["id"]], "reference": references[p["id"]], "judged": grades_judged.get(p["id"])}
        grade = bank.graded(attempt, p["key"])
        if attempt.get("error"):
            step = grade["steps"][attempt["error"]["step"]]
            step.update(reached=True, passed=False)
            step["faults"].append(("error", attempt["error"]["text"]))
            grade["whole"] = False
        grades[p["id"]] = grade
    return grades


def report(problems: list[dict[str, Any]], grades: dict[str, Any], tried: dict[str, Any], score: dict[str, Any], header: list[str],
           fit: tuple[float, float] | None = None) -> str:
    marks = {True: "✓", False: "✗"}
    lines = [*header, "", *bank.score_table(score), "", "| Problem | Read | Build | Solve | Report | First fault |", "| --- | --- | --- | --- | --- | --- |"]
    for p in problems:
        g = grades.get(p["id"])
        if g is None:
            lines.append(f"| {p['id']} | | | | | not graded: {tried.get(p['id'], {}).get('ungraded', 'no attempt')} |")
            continue
        cells = [marks[g["steps"][s]["passed"]] if g["steps"][s]["reached"] else "–" for s in bank.STEPS]
        first = next((f"{s}: {kind}, {text}" for s in bank.STEPS for kind, text in g["steps"][s]["faults"]), "")
        lines.append(f"| {p['id']} | {' | '.join(cells)} | {first.replace('|', '/')[:160]} |")
    lines += ["", "## Time (reported, not graded)", "",
              "Each step's seconds: the API's time for each model call made at that step, timed when it was sent alone (≈: answered in a "
              "batch, estimated from its output tokens" + (f" as {fit[0]:.1f} s + {fit[1] * 1000:.1f} s per thousand tokens" if fit else "") + "; ?: "
              "no time and none to estimate from), and the time a drawing, a STEP file's reading and a solve took to make (solves run three "
              "attempts at a time on the runner). The page's own work is not counted.", "",
              *bank.time_table({p["id"]: tried[p["id"]] for p in problems if p["id"] in tried}, fit), "", bank.time_summary(tried, fit)]
    lines += ["", "## Each attempt", ""]
    for p in problems:
        t, g = tried.get(p["id"]) or {}, grades.get(p["id"])
        if t.get("ungraded"):  # stopped at the budget, or not judged: what it did is in the answers kept, not here
            lines += [f"### {p['id']}", "", f"{'Not graded' if t['ungraded'] == JUDGE_NOT_ASKED else 'Not ended'}: {t['ungraded']}.", ""]
            continue
        lines += [f"### {p['id']}", "", f"Ended: {t.get('ended') or 'every stage ended'}. Calls to the model: {t.get('calls', 0)}."]
        for r in t.get("requests") or []:
            lines.append(f"- Request ({r['state']}): " + "; ".join(f"stage {s['n']} {'+'.join(s['agents'])} {s.get('state', 'listed')}" for s in r["stages"])
                         + (f"; reason: {r['reason']}" if r.get("reason") else ""))
        lines += [f"- Asked back: “{q}”" for q in t.get("questions") or []]
        lines += [f"- Answer: {a['heading']}" for a in t.get("answers") or []]
        if g is not None:
            lines += [f"- {s.capitalize()}: {kind}, {text}" for s in bank.STEPS for kind, text in g["steps"][s]["faults"]]
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    try:
        return run()
    finally:
        spend, folder = RUN.get("spend"), RUN.get("store")
        if spend is not None and folder is not None and spend.calls:
            (folder / "spend.json").write_text(json.dumps(spend.calls, ensure_ascii=False), encoding="utf-8")


def run() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--bank", type=Path, default=bank.BANK, help="the folder of problems (default: the public set)")
    parser.add_argument("--only", default="", help="problems to run, by id, comma separated; every problem when empty")
    parser.add_argument("--store", type=Path, default=ROOT / ".local" / "practice", help="where answers, drawings and solves are kept between runs")
    parser.add_argument("--budget", type=float, default=1.0, help="the most this run may spend, in dollars")
    parser.add_argument("--batch", action="store_true", help="ask each round in a half-price batch: rounds wait on the batch, so a run takes hours")
    parser.add_argument("--model", default=os.environ.get("ANISOTROPY_ASSISTANT_MODEL") or SITE_MODEL, help="the model the agents are given (default: the site's)")
    parser.add_argument("--agents-plan", action=argparse.BooleanOptionalAction, default=None,
                        help="plan each working stage by its agents alone, as ANISOTROPY_AGENTS_PLAN=on does (default: as the site)")
    parser.add_argument("--plates-on-model", action=argparse.BooleanOptionalAction, default=None,
                        help="start a plate stated with its sizes on the one model, as ANISOTROPY_PLATES_ON_MODEL=on does (default: as the site)")
    parser.add_argument("--start-on-model", action=argparse.BooleanOptionalAction, default=None,
                        help="work a statement that names no section on the one model, as ANISOTROPY_START_ON_MODEL=on does (default: as the site)")
    parser.add_argument("--cost-cap", type=float, default=None,
                        help="the most one request's calls may cost (default: the live site's ANISOTROPY_ORCHESTRATOR_COST_CAP_USD, or the API's 0.30)")
    parser.add_argument("--fast-features", default=None,
                        help="the kinds of model call that ask for fast mode, comma separated (default: the live site's ANISOTROPY_FAST_FEATURES); "
                             "empty asks every call at standard speed")
    parser.add_argument("--jobs", type=int, default=3, help="attempts worked at the same time")
    parser.add_argument("--dry-run", action="store_true", help="work the attempts as far as the stored answers go, and say what the rest would cost")
    parser.add_argument("--references", action="store_true", help="solve the keys' models alone and print the numbers each answer is held to")
    parser.add_argument("--label", default="", help="a name for this run in the scores table, such as the commit")
    parser.add_argument("--log-report", action="store_true", help="print the whole report to the log too: for the public set only, never the held-back one")
    parser.add_argument("--log-attempts", action="store_true", help="print each attempt's record (its stages, plans, questions and answers) "
                        "to the log too, for whoever cannot download the artifact: for the public set only, never the held-back one")
    args = parser.parse_args()
    as_the_site(args)

    only = {i.strip() for i in args.only.split(",") if i.strip()} or None
    problems = bank.problems(args.bank, only)
    args.store.mkdir(parents=True, exist_ok=True)
    store, spend = Store(args.store), Spend(args.budget)
    RUN.update(spend=spend, store=args.store)
    (args.store / "spend.json").unlink(missing_ok=True)
    tools = Tools(args.store)

    models, references, broken = {}, {}, {}
    for p in problems:  # the references first: a key that cannot be solved is the bank's fault, said before anything is spent
        try:
            models[p["id"]] = key_model(p, tools)
            references[p["id"]] = reference_of(p, models[p["id"]], tools)
        except bank.ProblemError as exc:
            broken[p["id"]] = str(exc)
        print(f"reference {p['id']}: {'ready' if p['id'] in references else 'BROKEN'}", flush=True)
    if args.references:
        print(json.dumps({"references": references, "broken": broken}, indent=1, ensure_ascii=False))
        return 1 if broken else 0
    if not os.environ.get("ANTHROPIC_API_KEY") and not args.dry_run:
        print("ANTHROPIC_API_KEY is not set: the run asks the model with the key the workflow's secret holds.", file=sys.stderr)
        return 2
    import anthropic

    client = anthropic.Anthropic(max_retries=4) if not args.dry_run else None
    working = [p for p in problems if p["id"] not in broken]
    try:
        tried, still = attempts(working, store, spend, client, tools, args)
        if args.dry_run:
            dollars = sum(Spend.estimate(p, batch=args.batch) for p in still.values())
            print(f"{len(working)} problems ({len(broken)} broken). {len(still)} requests of this round are not stored yet, about ${dollars:.2f} "
                  "on the high side; each attempt asks one at a time, about four to eight in all. Nothing was sent.")
            return 0
        ended = [p for p in working if not tried[p["id"]].get("ungraded")]
        try:
            grades_judged = judged(ended, tried, store, spend, client, args.batch, models, references)
        except OverBudget as exc:
            grades_judged = {}
            print(f"The judge was not asked: {exc}.", file=sys.stderr)
    except OverBudget as exc:
        print(f"Stopped before sending: {exc}.", file=sys.stderr)
        return 3
    grades = grades_of(working, tried, models, references, grades_judged)  # marks an attempt the judge did not grade as not graded
    stopped = [p["id"] for p in working if tried[p["id"]].get("ungraded")]
    score = bank.score(grades, {p["id"]: p.get("tags") or [] for p in working})
    at = datetime.now(timezone.utc)
    header = [f"# Practice run, {at:%Y-%m-%d %H:%M} UTC", "",
              f"Bank: {args.bank.name}, {len(problems)} problems{f' ({len(broken)} broken: ' + '; '.join(broken.values()) + ')' if broken else ''}. "
              f"Agents' model: {args.model}{' (each stage by its agents alone)' if args.agents_plan else ''}"
              f"{''.join(f', {n} {m}' for n, m in (getattr(args, 'models', None) or {}).items())}"
              f"{'; plates start on the one model' if args.plates_on_model else ''}"
              f"{'; a statement naming no section starts on the one model' if args.start_on_model else ''}"
              f"{'; fast mode on ' + ', '.join(args.fast) if args.fast else ''}"
              f"{' (standard speed in a batch, where the site asks for fast mode)' if getattr(args, 'standard_for_batch', False) else ''}"
              f"; a request's cap ${args.cost_cap:.2f}; judge: {JUDGE_MODEL}, shown what the scorer checked. "
              f"{spent_line(spend.dollars, args.budget, len(store.sent), len(store.used - store.sent))}"
              + (f" Stopped at the budget: {len(stopped)} attempts are not scored ({', '.join(stopped)}); a rerun takes"
                 " the answers kept and asks only what is left." if stopped else "")]
    fit = bank.time_fit(store.timed_calls())
    text = report(working, grades, tried, score, header, fit)
    (args.store / "report.md").write_text(text + "\n", encoding="utf-8")
    (args.store / "attempts.json").write_text(json.dumps({"tried": tried, "grades": grades}, ensure_ascii=False, default=str), encoding="utf-8")
    scores = args.store / "scores.json"
    kept = json.loads(scores.read_text(encoding="utf-8")) if scores.exists() else []
    kept.append({"at": at.isoformat(), "label": args.label, "bank": args.bank.name, "model": args.model, "agents_plan": args.agents_plan,
                 "plates_on_model": args.plates_on_model, "start_on_model": args.start_on_model, "judge_item": JUDGE_ITEM,
                 "spent_usd": round(spend.dollars, 4), "score": score, "by_problem": {i: g["whole"] for i, g in grades.items()},
                 "not_ended": stopped, "time": bank.time_summary(tried, fit)})
    scores.write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
    # the log names problems by id alone, and shows the score: the held-back problems' words stay in the private store
    print("\n".join(bank.score_table(score)))
    print("\n".join(f"{i}: {'right' if g['whole'] else 'wrong at ' + next(s for s in bank.STEPS if not g['steps'][s]['passed'])}" for i, g in grades.items()))
    print("\n".join(f"{i}: not graded, {JUDGE_NOT_ASKED}" if tried[i]["ungraded"] == JUDGE_NOT_ASKED else f"{i}: not ended, stopped at the budget"
                    for i in stopped))
    print(bank.time_summary(tried, fit))  # no problem named, so the held-back run's log may show it
    print(spent_line(spend.dollars, args.budget, len(store.sent), len(store.used - store.sent)))  # the same: the cap's keeper needs it
    if args.log_report:  # the public set only: its words are public, and the report is otherwise in an artifact alone
        print("\n" + text)
    if args.log_attempts:  # the same, each attempt's record without the part's map and the solve's result, which the artifact keeps
        for i, t in tried.items():
            print(f"\n## attempt {i}\n" + json.dumps({k: v for k, v in t.items() if k not in ("built", "job")}, ensure_ascii=False, default=str, indent=1))
    return 3 if stopped else 0


if __name__ == "__main__":
    sys.exit(main())
