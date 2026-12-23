"""A plate's solved model kept for the next identical run, and laid into that run's own attempt (ADR-0234).

What is kept is what the two solvers made of the model: our engine's fields, summary, explanation and file for ParaView, CalculiX's
printed values, results, console and status, a followed plate's own files, the study of the plate's mesh and the mesh study. What names
the run it came from is taken out before it is kept: the coupon's code, the digests of its specs and decks (a spec's first line says who
filled it in and when) and the clock CalculiX prints. The next run writes its own specs, decks, record, checks, drawings and package, and
the kept files take that run's code and digests as they are laid in.

The model is known by its digest (`model_digest`): both specs as built from the form, before the mesh is settled, without their title and
the coupon's block of names. A run whose specs give another digest solves its own model, whatever its caller took it for.
"""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import paths

MANIFEST = "kept.json"  # written last: a folder without it is no kept solve
USED = "used"  # left in a kept solve's folder by the run that took it, for its caller
SAME_IN_ALL = ("title", "coupon")  # a spec's keys that name the coupon and state nothing of the model
FOLLOWED = "followed"
SCRATCH = (".12d", ".cvg", ".out")  # what CalculiX leaves for itself; nothing reads it
CODE = "coupon"  # the word that stands for the coupon's code
MARK = "@@{}@@"  # how a word stands in a kept file
CLOCK = re.compile(rb"(?m)^( +1U(?:DATE|TIME) +)(\S[^\r\n]*)")  # the clock CalculiX prints at the head of its results


def model_digest(spec: Path, twin: Path) -> str:
    """The digest of what both specs state of the model, whoever's coupon it is."""
    stated = [{key: value for key, value in tomllib.loads(path.read_text(encoding="utf-8")).items() if key not in SAME_IN_ALL} for path in (spec, twin)]
    return hashlib.sha256(json.dumps(stated, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def run_words(name: str, spec: Path, twin: Path) -> dict[str, str]:
    """What a run's files say of the run itself, by the word that stands for it in a kept file: its specs' and decks' digests, whole and
    as the decks' first lines cut them, and the coupon's code."""
    words = {}
    for key, path in {"spec": spec, "twin": twin, **{f"{kind}-{which}": paths.deck_path(which_spec, kind) for kind in ("abaqus", "ccx")
                                                   for which, which_spec in (("spec", spec), ("twin", twin))}}.items():
        if path.is_file():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            words[f"{key}-digest"], words[f"{key}-digest-16"] = digest, digest[:16]
    return {**words, CODE: name}


def _reworded(data: bytes, words: dict[str, str], back: bool) -> bytes:
    """The file with each of the run's words replaced by its mark, or each mark by the run's word (`back`). The longest word goes first,
    so a whole digest is never read as its first sixteen digits; the code is taken where it stands alone, so L1 is not read in L10."""
    for key, word in sorted(words.items(), key=lambda item: -len(item[1])):
        mark, said = MARK.format(key).encode(), word.encode("utf-8")
        if back:
            data = data.replace(mark, said)
        else:
            data = re.sub(rb"(?<![A-Za-z0-9])" + re.escape(said) + rb"(?![A-Za-z0-9])", lambda _, m=mark: m, data) if said in data else data
    return data


def _files(out: Path, name: str) -> dict[str, Path]:
    """The attempt's files that are kept, by their name in the kept folder."""
    made = {"kernel": ("summary.txt", *(f"{name}{end}" for end in ("-fields.json", "-explanation.json", "-convergence.json", ".vtu"))),
            "calculix": tuple(f"{name}-nodal-ccx{end}" for end in (".dat", ".frd", ".log", ".sta"))}
    found = {f"{part}/{file}": out / part / file for part, files in made.items() for file in files}
    found.update({f"{FOLLOWED}/{path.name}": path for path in sorted((out / FOLLOWED).glob("*")) if path.suffix not in SCRATCH})
    return {_reworded(key.encode(), {CODE: name}, False).decode(): path for key, path in found.items() if path.is_file()}


def keep(folder: Path, out: Path, name: str, spec: Path, twin: Path, digest: str, study: dict | None) -> None:
    """A finished run's solve into `folder`: its files with the run's words marked, then the manifest with the model's digest and the study
    of the plate's mesh."""
    words = run_words(name, spec, twin)
    for key, path in _files(out, name).items():
        target = folder / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(CLOCK.sub(lambda m: m[1] + b" " * len(m[2]), _reworded(path.read_bytes(), words, False)))
    (folder / MANIFEST).write_text(json.dumps({"model": digest, "plate_study": study}), encoding="utf-8")


@dataclass(frozen=True)
class Kept:
    """A kept solve of this run's own model."""

    folder: Path
    plate_study: dict | None

    def lay_in(self, part: str, out: Path, name: str, spec: Path, twin: Path) -> None:
        """One part of the solve (`kernel`, `calculix`, `followed`) into the attempt's folder of that name, in this run's words, with the
        run's own decks beside it where the solver's step leaves them."""
        words, target = run_words(name, spec, twin), out / part
        target.mkdir(parents=True, exist_ok=True)
        for path in sorted((self.folder / part).glob("*")):
            (target / _reworded(path.name.encode(), words, True).decode()).write_bytes(_reworded(path.read_bytes(), words, True))
        decks = {"kernel": {f"{name}-abaqus.inp": (spec, "abaqus")},
                 "calculix": {f"{name}-nodal-ccx.inp": (twin, "ccx"), f"{name}-nodal-kernel.inp": (twin, "abaqus")}}
        for file, (of, kind) in decks.get(part, {}).items():
            (target / file).write_bytes(paths.deck_path(of, kind).read_bytes())
        (self.folder / USED).touch()


def kept_solve(folder: Path | None, digest: str) -> Kept | None:
    """The kept solve in `folder` when it is whole and of the model with this digest; None otherwise, and the run solves its model."""
    if folder is None:
        return None
    try:
        manifest = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
        return Kept(folder, manifest["plate_study"]) if manifest["model"] == digest else None
    except (OSError, ValueError, KeyError, TypeError):
        return None
