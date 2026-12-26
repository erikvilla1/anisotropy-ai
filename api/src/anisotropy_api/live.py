"""Our kernel's answer to every edit (ADR-0086): the studio sends the rows as they stand, and gets back the setup check and, when nothing
blocks, the kernel's solve with its answer (ADR-0085), labelled a preview: no mesh study, no CalculiX, no attempt, no document.

A cold `studio_tool.py live` spends about 2 s importing the fea package and 1.5 to 2 s starting Python and `uv`, and well under a second
solving a strip (docs/evaluations/fea/2026-11-10-live-solve.md). So the API keeps warm `studio_tool.py serve` workers, each holding the
package imported, and hands each request to a free one: one JSON line in, one JSON line out (`serve`'s protocol). A worker that does not
answer in time, or stops, is killed and replaced, and the request answered 504 or 503; when every worker is busy for longer than the wait,
429. With no workers configured (`ANISOTROPY_LIVE_WORKERS=0`) each request starts a fresh `studio_tool.py live`.

A model brought in as an Abaqus deck (ADR-0105) is answered by the same workers, one request at a time each, with the deck in place of
the rows (`read_model`): nothing of it is kept once the answer is read.

A flat panel brought in as a STEP file for a plate's sizes (ADR-0147) is never read by a warm worker (`read_step`), nor is any part's
file read into a part map (`read_part`, ADR-0167) or a part's setup checked against its map (`check_part_setup`, ADR-0168): what they
read is from outside, so a process of its own reads it, at most `STEP_AT_ONCE` at one time and one for each signed-in person (`one_read_of`), started
with none of the service's keys (`step_environment`), and is stopped whole when it outlasts the time allowed. The reader ends itself a
little later (`STEP_OWN_LIMIT_OVER_S`) if nothing here is left to stop it. Each limit holds for this process: the API's processes do not
share them.

A model asked for as a file for Abaqus or Ansys (ADR-0129) is written by the same workers from the rows (`model_file`): the setup check
and the program's writer, no solve. A shape changed in CAD is judged by the setup check alone (`check`, ADR-0148). Its shape as a STEP file for a CAD program (ADR-0146) is asked for and answered the same way.
A wing's shape changed in CAD is built by the same workers from its description, with no mesh and no file (`wing_shape`, ADR-0150).

The API reads the files the tool wrote and passes them on as written (`raw`): the fields of a fine mesh run to megabytes, and parsing and
writing them again would cost more than the solve. The API depends on the engine alone; the fea package runs in its own processes (ADR-0051).
"""

from __future__ import annotations

import json
import os
import queue
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .coupon_jobs import FEA
from .processes import OWN_GROUP, run_tool, stop_tool

LIVE_TIMEOUT_S = 30.0  # a live solve answers in about a second; a fine Gmsh mesh in a few
LIVE_WAIT_S = 20.0  # how long a request waits for a free worker, which covers a worker's own start
WING_SHAPE = "wing-shape.json"  # what studio_tool.py's `wing_shape` writes (ADR-0150)
STEP_AT_ONCE = 2  # the STEP files read at one time, each by a process of its own (ADR-0147)
STEP_WAIT_S = 5.0  # how long a STEP file waits for one of them: a read takes about a second, and a waiting request holds a thread of the server
STEP_OF_YOURS = "A file of yours is being read already. Wait for its answer, then read the next file."
# The reader's own limit, past the time allowed here (ADR-0147 amendment 1): it ends itself then (studio_tool.py's `hold_to`), so a
# reader whose API process died mid-read is not left running with someone else's file. This process stops it first while it lives.
STEP_OWN_LIMIT_OVER_S = 5.0
# The names a STEP file's reader is started with, when the API process has them (ADR-0147). The file is someone else's and the kernel
# that reads it is large, so its process is given what uv and Python need to find the fea environment and to write their temporary
# files, and none of the service's keys: no database address, no model key, no store key, no proxy. A name is added here only when
# the reader cannot start without it, and never one whose value is a key or an address with a password in it.
STEP_ENVIRONMENT = frozenset({
    "PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "TMPDIR", "TEMP", "TMP", "LD_LIBRARY_PATH",
    "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_BIN_HOME",
    "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA",  # a local API on Windows
    "UV_CACHE_DIR", "UV_PYTHON", "UV_PYTHON_INSTALL_DIR", "UV_PYTHON_PREFERENCE", "UV_PYTHON_DOWNLOADS", "UV_PROJECT_ENVIRONMENT",
    "UV_NO_SYNC", "UV_FROZEN", "UV_LOCKED", "UV_OFFLINE", "UV_LINK_MODE", "UV_COMPILE_BYTECODE", "UV_NO_CACHE", "UV_NO_CONFIG",
})


# The signals a reader is ended by when the kernel falls over on a file (SIGSEGV, SIGBUS, SIGABRT), when it reaches its own limit
# (`studio_tool.hold_to`: SIGALRM, SIGXCPU) or when the machine stops it (SIGKILL). Started directly, such a reader's code is minus the
# signal's number; started through `uv run`, as the service starts it (`studio_command`), uv ends with 128 and the number. The tool
# itself never ends with a code above 2 (`studio_tool.main`).
STEP_ENDED_BY = frozenset(int(getattr(signal, name)) for name in ("SIGSEGV", "SIGBUS", "SIGABRT", "SIGALRM", "SIGXCPU", "SIGKILL") if hasattr(signal, name))


def ended_by(returncode: int) -> int | None:
    """The signal that ended a reader, from its exit code as the process or `uv run` gives it; None when no signal did."""
    if returncode < 0:
        return -returncode
    return returncode - 128 if returncode - 128 in STEP_ENDED_BY else None


def own_folder(folder: Path) -> bool:
    """Whether a folder files are read and swept in is this process's own: not a symbolic link, and on POSIX its user's. The API's folder
    for reads is a name in the machine's temporary folder (`/tmp/anisotropy-live`) that anyone there could take first, as a folder of
    theirs or as a link to someone else's (the third review). A folder not made yet is this process's to make."""
    try:
        if folder.is_symlink():
            return False
        return not folder.exists() or not hasattr(os, "getuid") or folder.stat().st_uid == os.getuid()
    except OSError:
        return False


def step_environment(environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """What a STEP file's reader is started with: the names of `STEP_ENVIRONMENT` that `environ` (this process's own by default)
    holds, and the encoding the tools write in."""
    held = os.environ if environ is None else environ
    return {**{name: value for name, value in held.items() if name in STEP_ENVIRONMENT}, "PYTHONIOENCODING": "utf-8"}


class LiveTimedOut(Exception):
    """The tool did not answer in time: 504."""


class LiveBusy(Exception):
    """Every worker stayed busy for the whole wait: 429."""


class LiveRefused(Exception):
    """The tool could not answer (no `uv`, a worker that stopped, an error it reported): 503."""


@dataclass
class LiveAnswer:
    state: str
    checklist: dict
    summary: dict | None  # the solve's summary, for the run record; None when nothing was solved
    raw: dict[str, bytes]  # the files as the tool wrote them: checklist, preview, fields, explanation (those present)
    timings: dict[str, float]
    seconds: float  # at the API, from the request to the files read
    warm: bool  # answered by a warm worker


@dataclass
class ModelAnswer:
    """A model brought in as a deck (ADR-0105), as `studio_tool.py import` answered it."""
    state: str  # refused, read or solved
    head: dict  # import.json: the state, the name, the units, the problem and what the reader took
    summary: dict | None
    raw: dict[str, bytes]  # preview, fields, explanation (those present), as written
    timings: dict[str, float]
    seconds: float
    warm: bool


@dataclass
class ModelFile:
    """The model the rows build, as a file another program reads (ADR-0129), as `studio_tool.py model` answered it."""
    state: str  # written, blocked (the setup check stops it), refused (the program's writer cannot state this model, or its shape cannot be
    # drawn) or, for a STEP file, unavailable (Gmsh is not installed with the fea package here)
    checklist: dict
    head: dict  # model.json: the program, the file's name, its units, size and SHA-256, a STEP file's part table; {} when blocked
    content: bytes | None  # the file, when written
    seconds: float
    warm: bool


@dataclass
class StepRead:
    """A flat panel read from a STEP file for a plate's sizes (ADR-0147), as `studio_tool.py step` answered it."""
    state: str  # read, refused (the file, or the plate's own check of its sizes), blocked (the values are not a plate's) or unavailable (no Gmsh)
    head: dict  # step.json; for a read stopped here, the state and `stopped`: "time" (it outlasted the time allowed) or "ended" (the reader died)
    seconds: float


class _Worker:
    """One `studio_tool.py serve` process: its stdout read by a thread into a queue, so a wait can time out on any platform."""

    def __init__(self, command: list[str]):
        self.process = subprocess.Popen([*command, "serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                        encoding="utf-8", errors="replace", cwd=FEA, env={**os.environ, "PYTHONIOENCODING": "utf-8"}, **OWN_GROUP)
        self.lines: queue.Queue[str | None] = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.ready = False

    def _read(self) -> None:
        assert self.process.stdout is not None
        for line in self.process.stdout:
            self.lines.put(line)
        self.lines.put(None)  # the worker stopped

    def wait_ready(self, timeout_s: float) -> None:
        line = self._line(timeout_s, "start")
        if not json.loads(line).get("ready"):
            raise LiveRefused(f"the live solver started with {line.strip()!r} instead of its ready line")
        self.ready = True

    def _line(self, timeout_s: float, doing: str) -> str:
        try:
            line = self.lines.get(timeout=timeout_s)
        except queue.Empty:
            raise LiveTimedOut(f"the live solver did not {doing} in {timeout_s:g} s") from None
        if line is None:
            raise LiveRefused(f"the live solver stopped (exit code {self.process.poll()})")
        return line

    def ask(self, request: dict, timeout_s: float) -> dict:
        assert self.process.stdin is not None
        try:
            self.process.stdin.write(json.dumps(request) + "\n")
            self.process.stdin.flush()
        except OSError as exc:
            raise LiveRefused(f"the live solver could not be asked: {exc}") from exc
        return json.loads(self._line(timeout_s, "answer"))

    def stop(self) -> None:
        stop_tool(self.process)  # uv, the tool and a solve under way (ADR-0051 amendment 1)


class LiveSolver:
    """The live solves of this process. `command` is the studio tool's (`uv run ... studio_tool.py`), None when `uv` is missing;
    `workers` warm processes, started in the background so the first request finds them warm, or 0 for a fresh process per request."""

    def __init__(self, command: list[str] | None, folder: Path, workers: int, timeout_s: float = LIVE_TIMEOUT_S, wait_s: float = LIVE_WAIT_S):
        self.command, self.folder, self.workers, self.timeout_s, self.wait_s = command, folder, workers, timeout_s, wait_s
        self.idle: queue.Queue[_Worker] = queue.Queue()
        self.stopped = False
        self.started = False
        self.lock = threading.Lock()
        self.steps = threading.BoundedSemaphore(STEP_AT_ONCE)
        self.reading: set[str] = set()  # the signed-in people who have a STEP file being read
        self.reading_lock = threading.Lock()
        self._sweep_steps()  # a STEP file left by a process that died mid-read goes with this one's start

    def _start_one(self) -> None:
        """A new worker, warmed in a thread of its own; it joins the idle queue once it has said it is ready."""
        def warm() -> None:
            worker = _Worker(self.command)
            try:
                worker.wait_ready(max(self.timeout_s, 60.0))
            except (LiveTimedOut, LiveRefused, ValueError) as exc:
                print(f"live solver: a worker did not start: {exc}", flush=True)
                worker.stop()
                return
            if self.stopped:
                worker.stop()
            else:
                self.idle.put(worker)
        threading.Thread(target=warm, daemon=True).start()

    def close(self) -> None:
        self.stopped = True
        while True:
            try:
                self.idle.get_nowait().stop()
            except queue.Empty:
                return

    def solve(self, values: bytes, every: bool = False, root: Path | None = None) -> LiveAnswer:
        """`every` offers every test for this request (ADR-0089 amendment 5): a warm worker is told per request, a fresh one by option.
        `root` is the folder of coupons of whoever asked (ADR-0106), among which the preview names the coupon: one warm worker answers
        many people, so it is told per request too; None is the tool's own folder."""
        if self.command is None:
            raise LiveRefused("uv is not on PATH; the live solve runs fea/tools/studio_tool.py through `uv run --project fea`")
        started = time.perf_counter()
        self.folder.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="live-", dir=self.folder))
        try:
            source, out = folder / "values.json", folder / "out"
            source.write_bytes(values)
            warm = self.workers > 0
            if warm:
                self._ask_a_worker({"values": str(source), "out": str(out), "every": every, **({} if root is None else {"root": str(root.resolve())})})
            else:
                self._run_once([*([] if root is None else ["--root", str(root.resolve())]), *(["--every-test"] if every else []), "live", str(source),
                                "--out", str(out)])
            return self._read(out, time.perf_counter() - started, warm)
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def check(self, values: bytes, every: bool = False, root: Path | None = None) -> LiveAnswer:
        """The setup check alone, nothing solved (ADR-0148): how a shape changed in CAD is judged by the fea package's own rules. `every`
        and `root` as for `solve`. The answer carries the checklist and the preview the tool wrote; no summary."""
        if self.command is None:
            raise LiveRefused("uv is not on PATH; the setup check runs fea/tools/studio_tool.py through `uv run --project fea`")
        started = time.perf_counter()
        self.folder.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="check-", dir=self.folder))
        try:
            source, out = folder / "values.json", folder / "out"
            source.write_bytes(values)
            warm = self.workers > 0
            if warm:
                self._ask_a_worker({"values": str(source), "out": str(out), "check": True, "every": every,
                                    **({} if root is None else {"root": str(root.resolve())})})
            else:
                self._run_once([*([] if root is None else ["--root", str(root.resolve())]), *(["--every-test"] if every else []), "check", str(source),
                                "--out", str(out)])
            return self._read(out, time.perf_counter() - started, warm)
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def coupons(self, root: Path) -> list[dict]:
        """The coupons kept in `root`, by a warm worker (ADR-0056 amendment 20)."""
        return json.loads(self._short({"coupons": True}, root)["coupons"])

    def coupon_values(self, name: str, every: bool, root: Path) -> dict:
        """A coupon's rows, by a warm worker: the values object, or {"refused": reason} (ADR-0056 amendment 20)."""
        found = self._short({"reopen": name, "every": every}, root)
        return json.loads(found["refused"] if "refused" in found else found["values"])

    def _short(self, request: dict, root: Path) -> dict[str, bytes]:
        """A warm worker's short answer: the files it wrote, by name. Only of a `LiveSolver` with workers."""
        self.folder.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="short-", dir=self.folder))
        try:
            self._ask_a_worker({**request, "out": str(folder), "root": str(root.resolve())})
            found = {path.stem: path.read_bytes() for path in folder.glob("*.json")}
            if not found:
                raise LiveRefused("the warm worker wrote no answer")
            return found
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def wing_shape(self, wing: dict) -> dict:
        """A wing's shape built from its description by the fea package (ADR-0150), nothing meshed or written: what `studio_tool.wing_shape`
        wrote, {"state": built | refused | unavailable, ...}, with `seconds` (the whole request) and `warm`."""
        if self.command is None:
            raise LiveRefused("uv is not on PATH; a wing's shape is built by fea/tools/studio_tool.py through `uv run --project fea`")
        started = time.perf_counter()
        self.folder.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="wing-", dir=self.folder))
        try:
            source, out = folder / "wing.json", folder / "out"
            source.write_text(json.dumps(wing), encoding="utf-8")
            warm = self.workers > 0
            if warm:
                self._ask_a_worker({"wing": str(source), "out": str(out)})
            else:
                self._run_once(["wing-shape", str(source), "--out", str(out)])
            path = out / WING_SHAPE
            if not path.is_file():
                raise LiveRefused("the tool wrote no answer for the wing's shape")
            answer = json.loads(path.read_bytes())
            return {**answer, "seconds": time.perf_counter() - started, "built_in": answer.get("seconds"), "warm": warm}
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def read_model(self, content: bytes, name: str, units: str) -> ModelAnswer:
        """A model brought in as an Abaqus deck (ADR-0105): written to a folder of its own, read and solved by the tool, and the folder
        removed, so the deck is on this machine only while it is answered."""
        if self.command is None:
            raise LiveRefused("uv is not on PATH; a model is read by fea/tools/studio_tool.py through `uv run --project fea`")
        started = time.perf_counter()
        self.folder.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="import-", dir=self.folder))
        try:
            source, out = folder / "model.inp", folder / "out"
            source.write_bytes(content)
            warm = self.workers > 0
            if warm:
                self._ask_a_worker({"deck": str(source), "units": units, "name": name, "out": str(out)})
            else:
                self._run_once(["import", str(source), "--units", units, "--name", name, "--out", str(out)])
            head_path = out / "import.json"
            if not head_path.is_file():
                raise LiveRefused("the tool wrote no answer for the model")
            head = json.loads(head_path.read_bytes())
            raw = {part: (out / f"{part}.json").read_bytes() for part in ("preview", "fields", "explanation", "pull") if (out / f"{part}.json").is_file()}
            summary = json.loads((out / "summary.json").read_bytes()) if (out / "summary.json").is_file() else None
            timings = json.loads((out / "timings.json").read_bytes()) if (out / "timings.json").is_file() else {}
            return ModelAnswer(state=head["state"], head=head, summary=summary, raw=raw, timings=timings, seconds=time.perf_counter() - started, warm=warm)
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def model_file(self, values: bytes, program: str, every: bool = False, root: Path | None = None) -> ModelFile:
        """The model the rows build, written for `program` (ADR-0129): the tool's setup check and the program's writer, nothing solved.
        `every` and `root` as for `solve`. The file is read into memory and its folder removed."""
        if self.command is None:
            raise LiveRefused("uv is not on PATH; a model is written by fea/tools/studio_tool.py through `uv run --project fea`")
        started = time.perf_counter()
        self.folder.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="model-", dir=self.folder))
        try:
            source, out = folder / "values.json", folder / "out"
            source.write_bytes(values)
            warm = self.workers > 0
            if warm:
                self._ask_a_worker({"values": str(source), "out": str(out), "model": program, "every": every,
                                    **({} if root is None else {"root": str(root.resolve())})})
            else:
                self._run_once([*([] if root is None else ["--root", str(root.resolve())]), *(["--every-test"] if every else []), "model", str(source),
                                "--program", program, "--out", str(out)])
            checklist_path = out / "checklist.json"
            if not checklist_path.is_file():
                raise LiveRefused("the tool wrote no checklist for the model")
            checklist = json.loads(checklist_path.read_bytes())
            head = json.loads((out / "model.json").read_bytes()) if (out / "model.json").is_file() else {}
            state = head.get("state", "blocked")
            content = None
            if state == "written":
                name = Path(str(head.get("name", ""))).name  # the tool's own name for the file, never a path
                if not name or not (out / name).is_file():
                    raise LiveRefused("the tool named a model file it did not write")
                content = (out / name).read_bytes()
            return ModelFile(state=state, checklist=checklist, head=head, content=content, seconds=time.perf_counter() - started, warm=warm)
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    @contextmanager
    def one_read_of(self, person: str | None) -> Iterator[None]:
        """One STEP file at a time for a signed-in person (ADR-0147): two readers serve everyone, and one person asking twice would
        hold both. A second file of theirs is refused at once with `LiveBusy` in words of its own, before it waits for a reader, and
        the place is given back whatever became of the read. `person` is the signed-in email, to the letter; None (no sign-in in
        front of the API, or a service token) is nobody in particular and is held to `STEP_AT_ONCE` alone."""
        if person is None:
            yield
            return
        with self.reading_lock:
            if person in self.reading:
                raise LiveBusy(STEP_OF_YOURS)
            self.reading.add(person)
        try:
            yield
        finally:
            with self.reading_lock:
                self.reading.discard(person)

    def _sweep_steps(self) -> None:
        """The folders of STEP files whose read ended with nobody to remove them (ADR-0147 amendment 1): an API process that died
        mid-read left its folder, with the file in it. Each reader ends itself `STEP_OWN_LIMIT_OVER_S` after the time allowed, so a folder
        untouched for twice that is no read's any longer, whichever process of this machine made it: it is removed when the API starts
        and before each read. One whose API never starts again stays until the machine's own clearing of its temporary folder."""
        if not own_folder(self.folder):
            print(f"STEP reads' folders were not swept: {self.folder} is a link or another user's", flush=True)  # the cause stays in the log
            return
        gone = time.time() - 2 * (self.timeout_s + STEP_OWN_LIMIT_OVER_S)
        for folder in self.folder.glob("step-*"):
            try:
                if folder.is_dir() and not folder.is_symlink() and folder.stat().st_mtime < gone:
                    shutil.rmtree(folder, ignore_errors=True)
            except OSError:  # removed by another process meanwhile, or not ours to read
                continue

    def read_step(self, content: bytes, values: bytes, root: Path | None = None) -> StepRead:
        """A flat panel read from a STEP file into a plate's sizes (ADR-0147). The file is someone else's: it is written under a name of
        ours to a folder of its own, read by a fresh `studio_tool.py step` in its own process group, never by a warm worker, and the
        folder removed whatever happens here, so the file is on this machine only while it is answered; a folder this process could not
        remove, because it died mid-read, goes at the next start or read (`_sweep_steps`). The reader is told to end itself
        `STEP_OWN_LIMIT_OVER_S` after the time allowed, so it outlives no API process by long. The process is started with
        `step_environment()`, not this process's own environment, so it holds none of the service's keys. A read that outlasts the time
        allowed is stopped whole and answered `refused` with `stopped: "time"`; a reader a signal ended (the kernel fell over on the
        file, or the machine stopped it, its code minus the signal's number or, through `uv run`, 128 and the number: `ended_by`), `refused`
        with `stopped: "ended"`. A folder for reads that is a link or another user's is refused (`own_folder`), and no file is written
        in it. `values` are the plate's, as for a check; `root` as for `solve`. A plate needs every test offered (ADR-0089 amendment 8),
        so the option is always passed. A file waits `STEP_WAIT_S` at most for one of the `STEP_AT_ONCE` readers, not the live solve's
        longer wait, and is then refused with `LiveBusy`."""
        limit = f"{self.timeout_s + STEP_OWN_LIMIT_OVER_S:g}"
        return self._read_file(content, {"values.json": values}, lambda source, files, out: [
            *([] if root is None else ["--root", str(root.resolve())]), "--every-test", "step", str(source), "--values", str(files["values.json"]),
            "--out", str(out), "--limit-s", limit], "step.json")

    def read_part(self, content: bytes) -> StepRead:
        """Any part read from a STEP file into a part map (ADR-0167), by `studio_tool.py part-map`, exactly as `read_step` reads a panel:
        a fresh process of its own in a folder of its own, removed whatever happens, with none of the service's keys, at most
        `STEP_AT_ONCE` at a time, stopped whole when it outlasts the time allowed and ending itself a little later. Answered `read` with
        the map, `refused` with why, or `unavailable` (no Gmsh)."""
        limit = f"{self.timeout_s + STEP_OWN_LIMIT_OVER_S:g}"
        return self._read_file(content, {}, lambda source, files, out: ["part-map", str(source), "--out", str(out), "--limit-s", limit],
                               "part-map.json")

    def draw_part(self, content: bytes) -> StepRead:
        """A part stated in sizes drawn as a STEP file and read back into its part map (ADR-0206), by `studio_tool.py part-draw`, as
        `check_part_setup` checks a setup: the description (JSON) is from outside, so it is written to a folder of its own as
        `request.json` and drawn by a fresh process with none of the service's keys, at most `STEP_AT_ONCE` at a time, stopped whole
        when it outlasts the time allowed, and the folder, the drawn file in it, removed whatever happens. Answered `drawn` with the
        file as base64, its map and its drawing, `refused` with why, or `unavailable` (no Gmsh)."""
        limit = f"{self.timeout_s + STEP_OWN_LIMIT_OVER_S:g}"
        return self._read_file(content, {}, lambda source, files, out: ["part-draw", str(source), "--out", str(out), "--limit-s", limit],
                               "part-drawn.json", source_name="request.json")

    def resize_part(self, content: bytes) -> StepRead:
        """A part described by building moves drawn again at other named sizes, with its setup carried over (ADR-0213 amendment 2,
        ADR-0215), by `studio_tool.py part-resize`, as `draw_part` draws a part: the request (the description, the sizes changed and
        the setup, as JSON) is written to a folder of its own and worked by a fresh process with none of the service's keys, stopped
        whole when it outlasts the time allowed, the folder removed whatever happens. Answered `drawn` with the new file, map, drawing
        and features and the setup carried with `not_found`; `refused` with why; or `unavailable` (no Gmsh)."""
        limit = f"{self.timeout_s + STEP_OWN_LIMIT_OVER_S:g}"
        return self._read_file(content, {}, lambda source, files, out: ["part-resize", str(source), "--out", str(out), "--limit-s", limit],
                               "part-resized.json", source_name="request.json")

    def match_part(self, content: bytes) -> StepRead:
        """A read part held against library designs (ADR-0215), by `studio_tool.py part-match`, as `draw_part` draws a part: the
        request (the map and the designs' descriptions, as JSON) is written to a folder of its own as `request.json` and held by a
        fresh process with none of the service's keys, stopped whole when it outlasts the time allowed, and the folder, the drawings
        in it, removed whatever happens. Answered `matched` with a match per design, `refused` with why, or `unavailable` (no Gmsh)."""
        limit = f"{self.timeout_s + STEP_OWN_LIMIT_OVER_S:g}"
        return self._read_file(content, {}, lambda source, files, out: ["part-match", str(source), "--out", str(out), "--limit-s", limit],
                               "part-match.json", source_name="request.json")

    def check_part_setup(self, content: bytes) -> StepRead:
        """A part's setup checked against its part map (ADR-0168), by `studio_tool.py part-setup`, as `read_part` reads a part's file:
        the request (the map and the setup, as JSON) is from outside, so it is written to a folder of its own as `request.json`, checked
        by a fresh process with none of the service's keys, at most `STEP_AT_ONCE` at a time, stopped whole when it outlasts the time
        allowed, and the folder removed whatever happens. Answered `ready` or `incomplete` with the check, or `refused` with why."""
        limit = f"{self.timeout_s + STEP_OWN_LIMIT_OVER_S:g}"
        return self._read_file(content, {}, lambda source, files, out: ["part-setup", str(source), "--out", str(out), "--limit-s", limit],
                               "part-setup.json", source_name="request.json")

    def read_part_model(self, content: bytes) -> StepRead:
        """A part's whole model read at once (ADR-0186), by `studio_tool.py part-reading`, as `check_part_setup` checks a setup: the
        request (the map, the setup and an element size, as JSON) is from outside, so it is read by a fresh process with none of the
        service's keys, in a folder of its own removed whatever happens. Answered `read` with the reading, or `refused` with why."""
        limit = f"{self.timeout_s + STEP_OWN_LIMIT_OVER_S:g}"
        return self._read_file(content, {}, lambda source, files, out: ["part-reading", str(source), "--out", str(out), "--limit-s", limit],
                               "part-reading.json", source_name="request.json")

    def _read_file(self, content: bytes, beside: dict[str, bytes], arguments, answer_name: str, source_name: str = "shape.step") -> StepRead:
        """A file from outside read by a fresh `studio_tool.py` command (`read_step`, `read_part`, `check_part_setup`): `content` is
        written as `source_name`, `beside` are the files written next to it by name, `arguments` the command's arguments from the file's
        path, those files' paths and the folder it answers in, and `answer_name` the file it answers in."""
        if self.command is None:
            raise LiveRefused("uv is not on PATH; a STEP file is read by fea/tools/studio_tool.py through `uv run --project fea`")
        wait_s = min(self.wait_s, STEP_WAIT_S)
        if not self.steps.acquire(timeout=wait_s):
            print(f"a STEP file was not read: {STEP_AT_ONCE} were being read for {wait_s:g} s", flush=True)  # the cause stays in the log
            raise LiveBusy("The file reader is busy. Try again in a moment.")
        started = time.perf_counter()
        folder = None
        try:
            self._sweep_steps()
            self.folder.mkdir(parents=True, exist_ok=True)
            if not own_folder(self.folder):  # no file from outside is written into a folder someone else could read, or swept from it
                raise LiveRefused(f"the folder STEP files are read in, {self.folder}, is a link or another user's")
            folder = Path(tempfile.mkdtemp(prefix="step-", dir=self.folder))
            source, out = folder / source_name, folder / "out"
            source.write_bytes(content)
            files = {name: folder / name for name in beside}
            for name, data in beside.items():
                files[name].write_bytes(data)
            try:
                done = run_tool([*self.command, *arguments(source, files, out)], cwd=FEA, env=step_environment(), timeout_s=self.timeout_s)
            except subprocess.TimeoutExpired:
                return StepRead(state="refused", head={"state": "refused", "stopped": "time"}, seconds=time.perf_counter() - started)
            except OSError as exc:
                raise LiveRefused(f"the STEP reader could not run: {exc}") from exc
            signal_number = ended_by(done.returncode)
            if signal_number is not None:  # ended by a signal, directly or through uv: the reader did not finish this file
                print(f"a STEP file's reader was ended by signal {signal_number}", flush=True)
                return StepRead(state="refused", head={"state": "refused", "stopped": "ended"}, seconds=time.perf_counter() - started)
            if done.returncode != 0:
                tail = (done.stderr or done.stdout).strip().splitlines()[-3:]
                raise LiveRefused("the STEP reader failed: " + (" | ".join(tail) or f"exit code {done.returncode}"))
            answer = out / answer_name
            if not answer.is_file():
                raise LiveRefused("the tool wrote no answer for the STEP file")
            head = json.loads(answer.read_bytes())
            return StepRead(state=str(head.get("state")), head=head, seconds=time.perf_counter() - started)
        finally:
            if folder is not None:
                shutil.rmtree(folder, ignore_errors=True)
            self.steps.release()

    def _start(self) -> None:
        """The workers, started on the first live request rather than with the API: a process that never solves live starts none."""
        with self.lock:
            if self.started:
                return
            self.started = True
        for _ in range(self.workers):
            self._start_one()

    def _ask_a_worker(self, request: dict) -> None:
        self._start()
        try:
            worker = self.idle.get(timeout=self.wait_s)
        except queue.Empty:
            print(f"live solve refused: every live solver stayed busy for {self.wait_s:g} s", flush=True)  # the cause stays in the log
            raise LiveBusy("The preview is busy. Try again in a moment.") from None  # the page's words (ADR-0091 amendment 2)
        healthy = True
        try:
            answer = worker.ask(request, self.timeout_s)
        except (LiveTimedOut, LiveRefused):
            healthy = False
            raise
        except ValueError as exc:  # a line that is not JSON: the worker is not speaking the protocol
            healthy = False
            raise LiveRefused(f"the live solver answered something that is not JSON: {exc}") from exc
        finally:
            if healthy:
                self.idle.put(worker)
            else:
                worker.stop()
                self._start_one()
        if "error" in answer:
            doing = ("solve this model" if "deck" in request else "write a model of these rows" if "model" in request
                     else "check these rows" if request.get("check") is True else "build this wing's shape" if "wing" in request
                     else "list the coupons" if "coupons" in request else "reopen this coupon" if "reopen" in request
                     else "solve these rows")
            raise LiveRefused(f"the live solver could not {doing}: {answer['error']}")

    def _run_once(self, arguments: list[str]) -> None:
        try:
            done = run_tool([*self.command, *arguments], cwd=FEA, env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout_s=self.timeout_s)
        except subprocess.TimeoutExpired:
            raise LiveTimedOut(f"the live solver did not answer in {self.timeout_s:g} s") from None
        except OSError as exc:
            raise LiveRefused(f"the live solver could not run: {exc}") from exc
        if done.returncode != 0:
            tail = (done.stderr or done.stdout).strip().splitlines()[-3:]
            raise LiveRefused("the live solver failed: " + (" | ".join(tail) or f"exit code {done.returncode}"))

    @staticmethod
    def _read(out: Path, seconds: float, warm: bool) -> LiveAnswer:
        checklist_path = out / "checklist.json"
        if not checklist_path.is_file():
            raise LiveRefused("the live solver wrote no checklist")
        raw = {name: (out / f"{name}.json").read_bytes() for name in ("checklist", "preview", "fields", "explanation") if (out / f"{name}.json").is_file()}
        checklist = json.loads(raw["checklist"])
        summary = json.loads((out / "summary.json").read_bytes()) if (out / "summary.json").is_file() else None
        timings = json.loads((out / "timings.json").read_bytes()) if (out / "timings.json").is_file() else {}
        return LiveAnswer(state=checklist["state"], checklist=checklist, summary=summary, raw=raw, timings=timings, seconds=seconds, warm=warm)
