"""Run CalculiX on a deck and read what it printed (ADR-0030).

`find_ccx` locates the solver (an explicit path, then `ANISOTROPY_CCX`, then `ccx` on PATH); `run_calculix` runs
it in a working folder and collects the `.dat`, `.frd` and `.sta` outputs, warnings and errors (`start_calculix` and
`finish_calculix` are its two halves, for a run started ahead of its step); `parse_dat` turns
the `.dat` text into blocks of numbers keyed by what CalculiX printed, with the header kept verbatim so nothing
is lost. The `.dat` wording was read from a real run (CalculiX 2.22, 2026-10-15); the parser tolerates the
small variations the manual's examples show.
"""

from __future__ import annotations

import io
import math
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

ENV_VARIABLE = "ANISOTROPY_CCX"


class CalculixError(RuntimeError):
    """CalculiX could not be run, reported an error, or produced no readable output."""


def find_ccx(ccx: str | Path | None = None) -> Path | None:
    """The solver executable: the argument, then ANISOTROPY_CCX, then `ccx` or `ccx_dynamic` on PATH; None when absent."""
    for candidate in (ccx, os.environ.get(ENV_VARIABLE)):
        if candidate:
            path = Path(candidate)
            if path.is_file():
                return path
            raise CalculixError(f"CalculiX executable not found at {path} (from {'the argument' if candidate == ccx else ENV_VARIABLE})")
    for name in ("ccx", "ccx_dynamic", "ccx_static"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


@dataclass(frozen=True)
class CalculixResult:
    deck_path: Path
    workdir: Path
    ccx: Path
    version: str | None
    returncode: int
    stdout: str
    elapsed_s: float
    dat_text: str
    frd_path: Path | None
    sta_text: str | None
    warnings: tuple[str, ...]
    errors: tuple[str, ...]


def ccx_version(ccx: Path) -> str | None:
    """The version line `ccx -v` prints, such as "2.22"."""
    try:
        done = subprocess.run([str(ccx), "-v"], capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(r"Version\s+([\d.]+)", done.stdout + done.stderr)
    return match.group(1) if match else None


SOLVER_VARIABLE = "ANISOTROPY_CCX_SOLVER"  # the equation solver a run names in its deck while it runs: spooles or pardiso; unset, none (ADR-0056 amendment 14)
SOLVERS = {"spooles": "SPOOLES", "pardiso": "PARDISO"}
SOLVED_STEPS = re.compile(rb"(?im)^(\*(?:STATIC|BUCKLE|FREQUENCY)(?:[ \t]*,[^\r\n]*)?)[ \t]*(?=\r?$)")  # the procedure lines we write
PARDISO_MEMORY = 1.15  # PARDISO's peak memory over SPOOLES' on the same deck: 5.39 against 4.74 GiB (21,684 elements, 16 plies, four threads)


def chosen_solver() -> str | None:
    """The equation solver a run names (`ANISOTROPY_CCX_SOLVER`): `spooles`, or `pardiso` where the CalculiX build has it. Unset, the
    run names none and the deck is run as written, by the build's own default: SPOOLES in Ubuntu's build. Another value is refused,
    never read as one of the two."""
    value = os.environ.get(SOLVER_VARIABLE, "").strip().lower()
    if value and value not in SOLVERS:
        raise CalculixError(f"{SOLVER_VARIABLE} is {value!r}: it names spooles or pardiso")
    return value or None


def solver_named(deck: bytes, solver: str | None) -> bytes:
    """The deck with `SOLVER=` on every static, buckling and frequency step that names none. A deck that names its solver keeps it,
    and with no solver chosen the deck is returned as it is.
    CalculiX picks its own default by how it was built (PaStiX, then PARDISO, then SPOOLES), so the same deck is solved by another
    solver on another build unless the run names one (ADR-0056 amendment 14)."""
    if solver is None:
        return deck
    name = SOLVERS[solver].encode()
    return SOLVED_STEPS.sub(lambda m: m.group(1) if b"SOLVER" in m.group(1).upper() else m.group(1) + b", SOLVER=" + name, deck)


def solver_environment(threads: int) -> dict[str, str]:
    """The environment CalculiX runs in: `threads` for the assembly, one thread for the equation solver. SPOOLES on more than one
    thread (CCX_NPROC_EQUATION_SOLVER above 1, CalculiX 2.21 as Ubuntu and our image ship it) gives a different answer on every run of
    the same deck, now and then a wrong one: the public coupon's reaction 15,989 N instead of 16,097.7 N, its ply stresses 1 % off
    (ADR-0056 amendment 7). The assembly on many threads gives the same answer every time, as fast.
    With PARDISO chosen (`chosen_solver`) the equation solver gets the same `threads`, and MKL is asked for the same answer on every
    run (`MKL_CBWR`): three runs of a 21,684-element deck on four threads then print the same file, byte for byte, where without it
    they differ in the last printed digit (ADR-0056 amendment 14)."""
    count = str(max(1, int(threads)))
    if chosen_solver() == "pardiso":
        return {"MKL_CBWR": "AUTO", "MKL_THREADING_LAYER": "GNU", "MKL_INTERFACE_LAYER": "LP64", **os.environ, "OMP_NUM_THREADS": count,
                "CCX_NPROC_EQUATION_SOLVER": count}
    return {**os.environ, "OMP_NUM_THREADS": count, "CCX_NPROC_EQUATION_SOLVER": "1"}


MACHINE_MEMORY_VARIABLE = "ANISOTROPY_SOLVER_MEMORY_GIB"  # the memory of the machine a run solves on, in GiB; unset, no bound (ADR-0064 amendment 5)
# Peak resident memory, measured 2026-12-02 in a cloud container (CalculiX 2.21) on a 360 by 120 mm plate with a 6 mm hole of 4, 8, 16,
# 24 and 32 plies, meshed at 2.5, 1.75 and 1.25 mm (9,872, 18,442 and 36,288 elements; 32 plies at the first two): fourteen runs; and
# 2026-12-04 at 40 plies on the first two meshes (5.21 and 9.58 GiB; the 32-ply run on the first measured again, 3.75 GiB against 3.76).
# CalculiX as the product runs it (`solver_environment`: two threads for the assembly, one for SPOOLES), 1.43 to 10.47 GiB: every run
# within 2.7 % of the fit (fitted for the smallest largest miss), and a 10-ply open hole of 39,952 elements left out of it, 7.44 GiB
# measured, 7.17 by the fit. CalculiX solves a composite shell as one brick through its plies, so its equations follow the elements
# and the plies add integration points.
TWIN_MEMORY_FIT = (0.14936, 0.00076457, 0.00022407, 0.033641)  # MiB per element: a + b plies + c plies^2, times (elements / 20,000)^d
# Our engine beside it (examples/build_model.py, the whole Python process), 0.26 to 2.24 GiB: within 4.5 %; the open hole 1.28 measured
# and by the fit; at 40 plies 1.04 and 1.84 measured, 1.03 and 1.84 by the fit.
ENGINE_MEMORY_FIT = (0.10808, 0.0081739, 0.0021971)  # GiB, then MiB per element and MiB per element and ply
BESIDE_GIB = 0.5  # the API's process and the run's own beside the two solvers (the API measured at 0.12 GiB after two runs)
TWIN_MARGIN = 1.06  # on CalculiX's estimate: twice the fit's largest miss (2.7 %), rounded up
FITTED_PLIES = 40  # the most plies measured, and the most the coupon form holds (20 ply rows, mirrored; ADR-0064 amendment 6)


def twin_memory_gib(elements: int, plies: int) -> float:
    """CalculiX's peak memory, in GiB, for a twin of `elements` S8R elements and `plies` plies, from `TWIN_MEMORY_FIT`, and
    `PARDISO_MEMORY` times it where the run names PARDISO."""
    a, b, c, d = TWIN_MEMORY_FIT
    fitted = elements * (a + b * plies + c * plies * plies) * (max(elements, 1) / 20_000) ** d / 1024
    return fitted * (PARDISO_MEMORY if chosen_solver() == "pardiso" else 1.0)


def engine_memory_gib(elements: int, plies: int) -> float:
    """Our engine's peak memory, in GiB, on the same model, from `ENGINE_MEMORY_FIT`: it solves while CalculiX does (ADR-0056 amendment 11)."""
    base, per_element, per_ply = ENGINE_MEMORY_FIT
    return base + elements * (per_element + per_ply * plies) / 1024


def machine_memory() -> float | None:
    """The memory of the machine a run solves on (`ANISOTROPY_SOLVER_MEMORY_GIB`), or None when no bound is set: a machine of our own
    runs every check it is asked for. A value that is not a positive number is refused, so a typing slip never lifts the bound."""
    text = os.environ.get(MACHINE_MEMORY_VARIABLE, "").strip()
    try:
        memory = float(text) if text else None
    except ValueError:
        memory = -1.0
    if memory is not None and not memory > 0:
        raise CalculixError(f"{MACHINE_MEMORY_VARIABLE} is {text!r}: give the solver machine's memory in GiB, such as 8")
    return memory


def twin_room_gib(elements: int, plies: int, machine: float) -> float:
    """What a machine of `machine` GiB leaves CalculiX on this model: our engine beside it and `BESIDE_GIB` taken first, then
    `TWIN_MARGIN` on the estimate."""
    return (machine - engine_memory_gib(elements, plies) - BESIDE_GIB) / TWIN_MARGIN


def twin_too_large(elements: int, plies: int) -> tuple[float, float] | None:
    """The memory the twin needs and the room its machine leaves it, when it needs more; None when it fits or there is no bound. Past
    `FITTED_PLIES` its memory was never measured: the need is then infinite, and the twin is not started."""
    machine = machine_memory()
    if machine is None:
        return None
    need = twin_memory_gib(elements, plies) if plies <= FITTED_PLIES else math.inf
    room = twin_room_gib(elements, plies, machine)
    return None if need <= room else (need, max(room, 0.0))


def elements_within(machine: float, plies: int) -> int:
    """The most elements a twin of `plies` plies may have on a machine of `machine` GiB, by `twin_too_large`'s rule."""
    fits = lambda n: twin_memory_gib(n, plies) <= twin_room_gib(n, plies, machine)  # noqa: E731
    low, high = 0, 1
    while fits(high):
        low, high = high, high * 2
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if fits(middle) else (low, middle)
    return low


@dataclass
class CalculixStart:
    """A CalculiX run that was started and not yet collected (`start_calculix`): the process, the deck it reads and where its console goes."""

    deck_path: Path
    workdir: Path
    job: str
    ccx: Path
    process: subprocess.Popen
    console: Path
    deck_text: str
    began: float
    ended: float | None = None  # time.perf_counter() when the solver ended, set by the thread that waits for it
    as_written: bytes | None = None  # the deck's bytes before the run named its solver in it, put back when the run is collected or stopped
    as_run: bytes | None = None  # and as the solver read them
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def put_back(self) -> None:
        """The deck reads again as it was written: the solver's name belongs to this run on this build, not to the deck. Once, and
        only while the deck still reads as this run left it, so a deck written since is never undone."""
        with self._lock:
            deck, written, self.as_written = self.workdir / f"{self.job}.inp", self.as_written, None
            if written is not None and deck.is_file() and deck.read_bytes() == self.as_run:
                deck.write_bytes(written)


AHEAD: dict[Path, CalculixStart] = {}  # runs started ahead of their step in this process, by the deck they read (ADR-0056 amendment 11)


def start_calculix(deck_path: Path | str, ccx: str | Path | None = None, workdir: Path | str | None = None, threads: int = 1,
                   ahead: bool = False) -> CalculixStart:
    """Copy the deck into the working folder as <job>.inp and start `ccx -i <job>` there, its console written to <job>.log; returns
    at once. `finish_calculix` waits for it and collects the outputs. With `ahead`, the run is kept by its deck, and the
    `run_calculix` of the same deck with the same text collects it instead of starting the solver again (ADR-0056 amendment 11)."""
    solver = find_ccx(ccx)
    if solver is None:
        raise CalculixError(f"CalculiX not found: pass ccx=, set {ENV_VARIABLE}, or put ccx on PATH (docs/installation-fea-tools.md)")
    deck_path = Path(deck_path)
    workdir = Path(workdir) if workdir is not None else deck_path.parent
    workdir.mkdir(parents=True, exist_ok=True)
    job = deck_path.stem
    target = workdir / f"{job}.inp"
    if ahead:
        discard_ahead(target)  # before this run names its solver in the deck: the run it replaces puts the deck back as it ends
    if target.resolve() != deck_path.resolve():
        shutil.copyfile(deck_path, target)
    written = target.read_bytes()
    named = solver_named(written, chosen_solver())
    if named != written:
        target.write_bytes(named)
    console = workdir / f"{job}.log"  # the console, kept beside the deck for a failed run too
    began = time.perf_counter()
    with console.open("w", encoding="utf-8", newline="\n") as log:
        process = subprocess.Popen([str(solver), "-i", job], cwd=workdir, stdout=log, stderr=subprocess.STDOUT, env=solver_environment(threads))
    start = CalculixStart(deck_path, workdir, job, solver, process, console, written.decode("utf-8", errors="replace"), began,
                          as_written=written if named != written else None, as_run=named)

    def wait() -> None:
        process.wait()
        start.ended = time.perf_counter()

    threading.Thread(target=wait, name=f"ccx-{job}", daemon=True).start()
    if ahead:
        AHEAD[target.resolve()] = start
    return start


def discard_ahead(deck: Path | None = None) -> None:
    """Stop and forget the runs started ahead and not collected: the one reading `deck`, or every one. A run that failed before
    its CalculiX step leaves no solver running."""
    for key in ([deck.resolve()] if deck is not None else list(AHEAD)):
        start = AHEAD.pop(key, None)
        if start is not None:
            if start.process.poll() is None:
                start.process.kill()
                start.process.wait()
            start.put_back()


def finish_calculix(start: CalculixStart, timeout_s: float = 600.0) -> CalculixResult:
    """Wait for a started run, up to `timeout_s` from its start, and collect the outputs."""
    job, workdir = start.job, start.workdir
    try:
        start.process.wait(timeout=max(0.0, timeout_s - (time.perf_counter() - start.began)))
    except subprocess.TimeoutExpired as exc:
        start.process.kill()
        start.process.wait()
        start.put_back()
        raise CalculixError(f"CalculiX did not finish {job} within {timeout_s:g} s") from exc
    start.put_back()
    elapsed = (start.ended if start.ended is not None else time.perf_counter()) - start.began
    stdout = start.console.read_text(encoding="utf-8", errors="replace") if start.console.exists() else ""
    warnings = tuple(_paragraphs(stdout, "*WARNING"))
    errors = tuple(_paragraphs(stdout, "*ERROR"))
    dat = workdir / f"{job}.dat"
    sta = workdir / f"{job}.sta"
    frd = workdir / f"{job}.frd"
    result = CalculixResult(
        deck_path=start.deck_path, workdir=workdir, ccx=start.ccx, version=ccx_version(start.ccx), returncode=start.process.returncode, stdout=stdout,
        elapsed_s=elapsed, dat_text=dat.read_text(encoding="utf-8", errors="replace") if dat.exists() else "",
        frd_path=frd if frd.exists() else None, sta_text=sta.read_text(encoding="utf-8", errors="replace") if sta.exists() else None,
        warnings=warnings, errors=errors,
    )
    if errors or start.process.returncode != 0:
        detail = "\n".join(errors) if errors else stdout[-2000:]
        known = diagnose(stdout)
        raise CalculixError(f"CalculiX failed on {job} (exit {start.process.returncode}):" + (f" {known}\n" if known else "\n") + detail)
    if not result.dat_text.strip():
        raise CalculixError(f"CalculiX wrote no .dat for {job}; the deck has no *NODE PRINT or *EL PRINT request")
    return result


def same_deck(deck: bytes, started: str) -> bool:
    """Whether a deck reads as the text a run was started on: the same with or without the solver that run named in it, on any line
    ending. A step that finds its deck so leaves it alone, since the run started ahead may be reading it."""
    solver = chosen_solver()
    return (solver_named(deck, solver).replace(b"\r\n", b"\n")
            == solver_named(started.encode("utf-8", errors="replace"), solver).replace(b"\r\n", b"\n"))


def run_calculix(deck_path: Path | str, ccx: str | Path | None = None, workdir: Path | str | None = None,
                 timeout_s: float = 600.0, threads: int = 1) -> CalculixResult:
    """Copy the deck into the working folder as <job>.inp, run `ccx -i <job>` there, and collect the outputs. A run of this deck
    started ahead in this process (`start_calculix(..., ahead=True)`) is collected instead, when the deck still reads as it did then;
    one whose deck has changed since is stopped and the solver run again."""
    deck_path = Path(deck_path)
    target = (Path(workdir) if workdir is not None else deck_path.parent) / f"{deck_path.stem}.inp"
    ahead = AHEAD.pop(target.resolve(), None)
    if ahead is not None:
        if deck_path.is_file() and same_deck(deck_path.read_bytes(), ahead.deck_text):
            return finish_calculix(ahead, timeout_s)
        if ahead.process.poll() is None:
            ahead.process.kill()
        ahead.process.wait()
        ahead.put_back()  # only a deck that still reads as that run left it; the step's new deck stays
    return finish_calculix(start_calculix(deck_path, ccx, workdir, threads), timeout_s)


KNOWN_FATALS = (  # a text CalculiX prints without an *ERROR paragraph, and what it means in our words (fea/checks/calculix-conventions.toml)
    ("GPart_makeYCmap", "the SPOOLES solver stopped while ordering the equations (\"fatal error in GPart_makeYCmap: bad input\"); it does so on "
                        "large expanded composite shells (55,733 equations failed, 41,496 solved, 2026-11-08) whatever the material, so the input "
                        "is not at fault: a coarser mesh solves, and PaStiX or PARDISO solve the same deck where a CalculiX build has them"),
)


def diagnose(stdout: str) -> str | None:
    """Our words for a known fatal text in CalculiX's console, or None when none is there."""
    for marker, words in KNOWN_FATALS:
        if marker in stdout:
            return words
    return None


def point_heights(points: np.ndarray, thicknesses, per_layer: int = 2, in_plane: int = 4) -> np.ndarray:
    """The height above the mid-surface of each printed integration point of an S8R shell, composite or of one layer, from its number
    alone, in the unit of `thicknesses` (the layers' thicknesses, bottom first). CalculiX expands the shell into one C3D20R brick and
    numbers its points layer by layer from the bottom; in each layer `in_plane` points at each of `per_layer` Gauss levels, the levels
    from the bottom up (its reduced 2 x 2 x 2 rule; fea/checks/calculix-conventions.toml, point_order). So no COORD print is needed:
    CalculiX 2.21 keeps an element's printed coordinates in a table of 27 points (printoutint.f, coords(3,27)) and an 8-point layer
    each, so COORD on more than three layers writes past it, and on 14 or more stops the run with "stack smashing detected"."""
    t = np.asarray(thicknesses, dtype=float)
    number = np.asarray(points, dtype=np.int64) - 1
    if t.ndim != 1 or t.size == 0 or np.any(t <= 0.0):
        raise CalculixError(f"layer thicknesses must be positive, bottom first; got {t.tolist()}")
    if number.size and (number.min() < 0 or number.max() >= t.size * per_layer * in_plane):
        raise CalculixError(f"integration points 1 to {t.size * per_layer * in_plane} belong to {t.size} layers; got {number.min() + 1} to {number.max() + 1}")
    layer, level = number // (per_layer * in_plane), number % (per_layer * in_plane) // in_plane
    gauss = np.polynomial.legendre.leggauss(per_layer)[0]  # -1/sqrt(3), +1/sqrt(3) for two levels
    bottom = np.concatenate([[0.0], np.cumsum(t)])[layer] - t.sum() / 2.0
    return bottom + (gauss[level] + 1.0) / 2.0 * t[layer]


def _paragraphs(text: str, marker: str) -> list[str]:
    found = []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if marker in line:
            block = [line.strip()]
            for following in lines[i + 1:i + 6]:
                if not following.strip() or following.lstrip().startswith("*"):
                    break
                block.append(following.strip())
            found.append(" ".join(block))
    return found


# --- the .dat file --------------------------------------------------------------------------------

HEADER = re.compile(r"^\s*(?P<name>[a-z][a-z .]*?)\s*\((?P<cols>[^)]*)\)\s*(?:for\s+(?:surface\s+)?set\s+(?P<set>\S+)\s+and\s+time\s+(?P<time>[-+0-9.Ee]+))?\s*$", re.I)
NUMBER = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([Ee][-+]?\d+)?$")


@dataclass(frozen=True)
class DatBlock:
    quantity: str  # "displacements", "forces", "total force", "stresses", "strains", "coordinates" or the header's own words
    components: tuple[str, ...]
    set_name: str
    time: float
    ids: np.ndarray  # (rows, 1) node labels, (rows, 2) element label and integration point, or (0, 0) for a totals line
    values: np.ndarray  # (rows, k)
    header: str
    tags: tuple[str, ...]  # trailing non-numeric tokens per row, such as a shell or orientation tag

    def row(self, *key: int) -> np.ndarray:
        """The values of one node (`row(label)`) or one integration point (`row(element, point)`)."""
        matches = np.flatnonzero(np.all(self.ids == np.array(key), axis=1))
        if matches.size != 1:
            raise KeyError(f"{self.quantity} for set {self.set_name}: {key} appears {matches.size} times")
        return self.values[int(matches[0])]


@dataclass(frozen=True)
class DatResults:
    blocks: tuple[DatBlock, ...]

    def find(self, quantity: str, set_name: str, time: float | None = None) -> DatBlock:
        hits = [b for b in self.blocks if b.quantity == quantity and b.set_name.upper() == set_name.upper() and (time is None or b.time == time)]
        if not hits:
            raise KeyError(f"no '{quantity}' block for set {set_name!r} in the .dat; blocks: "
                           + ", ".join(f"{b.quantity}[{b.set_name}]" for b in self.blocks))
        return hits[-1]

    def displacements(self, set_name: str, time: float | None = None) -> DatBlock:
        return self.find("displacements", set_name, time)

    def forces(self, set_name: str, time: float | None = None) -> DatBlock:
        return self.find("forces", set_name, time)

    def total_force(self, set_name: str, time: float | None = None) -> np.ndarray:
        return self.find("total force", set_name, time).values[0]

    def stresses(self, set_name: str, time: float | None = None) -> DatBlock:
        return self.find("stresses", set_name, time)

    def strains(self, set_name: str, time: float | None = None) -> DatBlock:
        return self.find("strains", set_name, time)

    def coordinates(self, set_name: str, time: float | None = None) -> DatBlock:
        return self.find("global coordinates", set_name, time)


PLAIN = re.compile(r"[-+0-9.Ee\s]*")  # the characters of numbers and the space between them: no tag, no word


def _plain_rows(rows: list[str], id_count: int) -> np.ndarray | None:
    """A block's rows as one table, (rows, numbers), where every row is numbers alone and all hold the same count of them, more than
    the ids; None otherwise, and `parse_dat` reads the block row by row, which names the line it refuses. The numbers are the ones
    `float` reads from the same text: a printed file of millions of rows is read in seconds, not most of a minute."""
    if not rows:
        return None
    text = "\n".join(rows)
    if PLAIN.fullmatch(text) is None:
        return None
    try:
        table = np.loadtxt(io.StringIO(text), dtype=float, comments=None, ndmin=2)
    except ValueError:  # rows of different counts, or a token that is no number
        return None
    if table.shape[0] != len(rows) or table.shape[1] < id_count + 1:
        return None
    return table


def parse_dat(text: str) -> DatResults:
    """Every printed block: header, then numeric rows until a blank line. Malformed rows are refused by line number."""
    lines = text.splitlines()
    blocks: list[DatBlock] = []
    i = 0
    while i < len(lines):
        match = HEADER.match(lines[i])
        if not match or not lines[i].strip() or "S T E P" in lines[i] or "INCREMENT" in lines[i]:
            i += 1
            continue
        header = lines[i].strip()
        name = re.sub(r"\s+", " ", match["name"].strip().lower())
        components = tuple(c.strip() for c in match["cols"].split(",") if c.strip())
        set_name = match["set"] or ""
        time_value = float(match["time"]) if match["time"] else 0.0
        i += 1
        while i < len(lines) and not lines[i].strip():
            i += 1
        ids, values, tags = [], [], []
        id_count = 2 if components[:2] == ("elem", "integ.pnt.") else (0 if name.startswith("total") else 1)
        first = i
        while i < len(lines) and lines[i].strip():
            i += 1
        table = _plain_rows(lines[first:i], id_count)
        if table is not None:  # every row numbers alone, the same count in each: read at once, the same block as row by row
            blocks.append(DatBlock(quantity=name, components=components, set_name=set_name, time=time_value,
                                   ids=table[:, :id_count].astype(int), values=np.ascontiguousarray(table[:, id_count:]),
                                   header=header, tags=("",) * table.shape[0]))
            continue
        i = first
        while i < len(lines) and lines[i].strip():
            tokens = lines[i].split()
            numeric = [t for t in tokens if NUMBER.match(t)]
            trailing = tokens[len(numeric):]
            if len(numeric) != len(tokens) - len(trailing) or any(not NUMBER.match(t) for t in tokens[:len(numeric)]):
                raise CalculixError(f".dat line {i + 1}: cannot read {lines[i].strip()!r} under {header!r}")
            if len(numeric) < id_count + 1:
                raise CalculixError(f".dat line {i + 1}: too few numbers in {lines[i].strip()!r} under {header!r}")
            ids.append([int(float(t)) for t in numeric[:id_count]])
            values.append([float(t) for t in numeric[id_count:]])
            tags.append(" ".join(trailing))
            i += 1
        width = max((len(v) for v in values), default=0)
        if any(len(v) != width for v in values):
            raise CalculixError(f"ragged rows under {header!r}")
        blocks.append(DatBlock(quantity=name, components=components, set_name=set_name, time=time_value,
                               ids=np.asarray(ids, dtype=int).reshape(len(values), id_count), values=np.asarray(values, dtype=float).reshape(len(values), width),
                               header=header, tags=tuple(tags)))
    if not blocks:
        raise CalculixError("the .dat holds no printed block")
    return DatResults(blocks=tuple(blocks))
