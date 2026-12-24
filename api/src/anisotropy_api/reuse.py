"""Identical solves made once (ADR-0234): what makes two solves identical, and where a finished solve is kept for the next one.

A solve is known by its key: a digest of everything that can change its answer, and of the code that makes it. For a plate that is every
row of its form but who filled it in, the date and the notes (`OWN_ROWS`), as sent, so "5000" and "5000.0" are two solves: a needless
solve costs minutes, a wrong match would cost an engineer their trust. For a part it is the STEP file's own bytes and the whole request.
`build` is the digest of the code, the equation solver and the settings a solve depends on. A key that cannot be made whole is None, and
the job is then solved as every job was before.

What is kept is the solve, never the person's copy of it: a plate's solved model with no name, date or note of whoever ran it (the run
tool writes it, `fea/tools/run_coupon.py --keep`), or a part's result files, which state the part alone. It lies in the store under
`solves/`, apart from everyone's coupons and jobs, for at most `KEPT_DAYS` and only while the code is the same. The page, the API's
answers and the job's console say nothing of a solve that was reused.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import shutil
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Any

from .storage import ObjectStore, at_once, content_type, encoding_of

SOLVES = "solves"
KEY = re.compile(r"[0-9a-f]{16}-[0-9a-f]{64}")
OWN_ROWS = frozenset({"filled_by", "date", "notes"})  # a form's rows that reach no number and no kept file (`intake`, "Who fills this in")
PLATE = "plate"  # the coupon form's test whose solves are reused; the others are solved each time (ADR-0234)
KEPT_DAYS = 7
USED = "used"  # what the run tool leaves in a kept solve's folder when it took it (anisotropy_fea.kept_solve.USED)
WHOLE = "kept.json"  # what the run tool writes last of a solve it leaves (anisotropy_fea.kept_solve.MANIFEST): with it, the solve is whole
MANIFEST = re.compile(r"kept-(\d{8})\.json")  # written last: a folder without one is no kept solve
ROOT = Path(__file__).resolve().parents[3]
# what a solve reads of the repository: any change to one of these files is another solver
CODE = ("Dockerfile", "fea/src", "fea/tools", "fea/examples", "fea/uv.lock", "fea/pyproject.toml", "engine/src", "engine/pyproject.toml")
CODE_SUFFIXES = frozenset({".py", ".toml", ".lock", ".json", ".csv", ".txt"})
# the settings a solve depends on, named here and each part of the build (fea/src/anisotropy_fea/calculix.py, factoring.py)
SETTINGS = ("ANISOTROPY_CCX", "ANISOTROPY_CCX_SOLVER", "ANISOTROPY_FACTOR", "ANISOTROPY_SOLVER_MEMORY_GIB")


def _digest(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def _solver_program(environ: Mapping[str, str]) -> str | None:
    """The second solver's program by its content, None where there is none: another program is another solver, whatever it calls itself."""
    found = environ.get("ANISOTROPY_CCX") or shutil.which("ccx")
    path = None if not found else Path(found)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path is not None and path.is_file() else None


def build_of(root: Path, environ: Mapping[str, str]) -> str:
    """The code, the second solver and the settings a solve is made with, as sixteen hex digits."""
    found = hashlib.sha256()
    for part in CODE:
        path = root / part
        files = sorted(p for p in path.rglob("*") if p.is_file() and p.suffix in CODE_SUFFIXES and "__pycache__" not in p.parts) if path.is_dir() else [path]
        for file in files:
            held = hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else "none"
            found.update(f"{file.relative_to(root).as_posix()}\0{held}\n".encode())
    found.update(json.dumps([_solver_program(environ), {name: environ.get(name, "") for name in SETTINGS}], sort_keys=True).encode())
    return found.hexdigest()[:16]


@lru_cache(maxsize=1)
def build() -> str:
    """This container's build, read once: its code does not change while it runs."""
    return build_of(ROOT, os.environ)


def plate_key(values: bytes) -> str | None:
    """The key of a plate's solve from its values file as sent; None for any other test, or for a file that is no such object."""
    try:
        rows = json.loads(values)
        if not isinstance(rows, dict) or rows.get("test") != PLATE:
            return None
        return f"{build()}-{_digest({'kind': PLATE, 'rows': {key: value for key, value in rows.items() if key not in OWN_ROWS}})}"
    except (ValueError, OSError):
        return None


def part_key(kind: str, step: bytes, request: dict[str, Any]) -> str | None:
    """The key of a part's solve: the file's bytes and all it is solved with (its map, its setup, the element size, the mesh study and the
    values swept), whatever a later field of the request is called."""
    try:
        return f"{build()}-{_digest({'kind': kind, 'step': hashlib.sha256(step).hexdigest(), 'request': request})}"
    except (ValueError, OSError):
        return None


def prefix_of(key: str) -> str:
    if not KEY.fullmatch(key):
        raise ValueError(f"{key!r} is not a solve's key")
    built, solve = key.split("-")
    return f"{SOLVES}/{built}/{solve}/"


def is_kept(store: ObjectStore, key: str) -> bool:
    """Whether the store holds that solve whole."""
    prefix = prefix_of(key)
    return any(MANIFEST.fullmatch(name.removeprefix(prefix)) for name in store.keys(prefix))


def is_whole(folder: Path) -> bool:
    """Whether the run tool has left its solve in the folder and has finished writing it."""
    try:
        return isinstance(json.loads((folder / WHOLE).read_text(encoding="utf-8")), dict)
    except (OSError, ValueError):
        return False


def keep(store: ObjectStore, key: str, folder: Path, today: dt.date) -> None:
    """A finished solve's folder into the store under its key: the files first and the manifest last, so a solve found is whole. Then the
    ones no job will ask for again go (`forget`)."""
    prefix = prefix_of(key)
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    names = [path.relative_to(folder).as_posix() for path in files]
    at_once([lambda k=prefix + "files/" + name, p=path: store.put(k, p, content_type(p), None, encoding_of(p)) for name, path in zip(names, files, strict=True)])
    manifest = folder.with_name(f"{folder.name}-kept.json")
    manifest.write_text(json.dumps({"files": names}), encoding="utf-8")
    try:
        store.put(f"{prefix}kept-{today:%Y%m%d}.json", manifest, "application/json")
    finally:
        manifest.unlink(missing_ok=True)
    forget(store, key.split("-")[0], today)


def fetch(store: ObjectStore, key: str, folder: Path) -> bool:
    """A kept solve into an empty folder; False, and no folder, when the store does not hold it whole or it cannot be read now: the job is
    then solved."""
    prefix = prefix_of(key)
    try:
        manifest = next((name for name in store.keys(prefix) if MANIFEST.fullmatch(name.removeprefix(prefix))), None)
        if manifest is None:
            return False
        listed = folder.with_name(f"{folder.name}-kept.json")
        store.get(manifest, listed)
        names = json.loads(listed.read_text(encoding="utf-8"))["files"]
        listed.unlink()
        if any(part in ("", ".", "..") for name in names for part in PurePosixPath(name).parts) or any(name.startswith("/") for name in names):
            raise ValueError("a kept file's name leaves its folder")
        at_once([lambda n=name: store.get(f"{prefix}files/{n}", folder / n) for name in names])
        return True
    except Exception as exc:  # the store's own errors, a solve being removed, or the disk's
        print(f"a kept solve could not be fetched, so the job is solved: {type(exc).__name__}", flush=True)
        shutil.rmtree(folder, ignore_errors=True)
        return False


def forget(store: ObjectStore, built: str, today: dt.date) -> None:
    """The kept solves no job will find or that are older than KEPT_DAYS, gone: those of another build and those whose manifest is that
    old. Housekeeping: a failure is said on the console and goes no further."""
    try:
        keys = store.keys(f"{SOLVES}/")
        old = {name.rsplit("/", 1)[0] + "/" for name in keys if (found := MANIFEST.fullmatch(name.rsplit("/", 1)[-1])) and name.count("/") == 3
               and (today - dt.datetime.strptime(found[1], "%Y%m%d").date()).days > KEPT_DAYS}
        gone = [name for name in keys if not name.startswith(f"{SOLVES}/{built}/") or any(name.startswith(prefix) for prefix in old)]
        for name in sorted(gone, key=lambda n: not MANIFEST.fullmatch(n.rsplit("/", 1)[-1])):  # the manifests first: no half solve is ever found
            store.delete(name)
    except Exception as exc:
        print(f"old kept solves could not be removed: {type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}", flush=True)


def pack_part(folder: Path, model: Path, outcome: dict[str, Any], progress: dict[str, Any] | None) -> None:
    """A part's done solve as it is kept: the files its outcome names, by their place in the job's `model` folder, and the outcome and the
    stages it went through, without a path, a time of day or a job."""
    names = {}
    for key, text in outcome["outputs"].items():
        path = Path(text).resolve()
        names[key] = path.relative_to(model.resolve()).as_posix()  # a file of anywhere else is no part of the solve: not kept
        target = folder / "model" / names[key]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    said = {key: outcome.get(key) for key in ("status", "message", "result", "coupon", "attempt", "documents", "seconds", "summary")}
    stages = {key: (progress or {}).get(key) for key in ("stage", "done", "stages")}
    (folder / "outcome.json").write_text(json.dumps({"outcome": {**said, "outputs": names}, "progress": stages}), encoding="utf-8")


def unpack_part(folder: Path, model: Path, progress: Path) -> dict[str, Any] | None:
    """A kept part's solve as this job's own: its files moved into the job's `model` folder, its stages into `progress`, and its outcome
    with the files where they now are; None when the folder does not hold it, and the part is then solved."""
    try:
        held = json.loads((folder / "outcome.json").read_text(encoding="utf-8"))
        outcome = held["outcome"]
        if not all((folder / "model" / name).is_file() for name in outcome["outputs"].values()):
            return None
        shutil.rmtree(model, ignore_errors=True)
        (folder / "model").replace(model)
        progress.write_text(json.dumps({**held["progress"], "outputs": {}, "coupon": None, "attempt": None, "timings": {}}), encoding="utf-8")
        return {**outcome, "outputs": {key: str((model / name).resolve()) for key, name in outcome["outputs"].items()}}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
