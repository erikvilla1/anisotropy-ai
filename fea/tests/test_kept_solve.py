"""A plate's solve kept for the next identical run (ADR-0234): the next run's own files are the ones it would have made by solving, in
its own name, and nothing of the first run's name is in what is kept. Everything runs under temporary roots, never .local/."""

import json
import re
from pathlib import Path

import pytest

from anisotropy_fea import kept_solve, paths
from anisotropy_fea.intake import FORM_VERSION, convert
from test_run_coupon import needs_ccx, tool  # noqa: F401  (the fixture)

HARD = [{"region": "Edge-Left", "dofs": [2, 3, 4]}, {"region": "Edge-Right", "dofs": [2, 3, 4]},
        {"region": "Edge-Bottom", "dofs": [1, 3, 5]}, {"region": "Edge-Top", "dofs": [1, 3, 5]}]
PLATE = {"form_version": FORM_VERSION, "input": "plate", "test": "plate", "library": "im7-8552", "angles": [0, 0, 0, 0], "symmetric": "yes",
         "length": 200.0, "width": 200.0, "element_size": 25.0, "nonlinear_geometry": False, "criteria": "all", "supports": HARD,
         "loads": [{"region": "Face", "pressure": 0.03}]}
# what differs between two solves of one model by the machine's clock alone: seconds, and the clock in CalculiX's own files
CLOCK = re.compile(rb'("[a-z_]*seconds": )[0-9.eE+-]+|(solve of [0-9.]+ s|[0-9.]+ s\b)|1U(DATE|TIME)[^\n]*|Total CalculiX Time[^\n]*')


def person(monkeypatch, tmp_path: Path, name: str, **changes) -> Path:
    """A person's own folder of coupons, and their values file as the page sends it."""
    root = tmp_path / name / "fea"
    monkeypatch.setattr(paths, "LOCAL", root)
    monkeypatch.setattr(paths, "MODELS", root)
    path = tmp_path / name / "values.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**PLATE, "filled_by": name, "notes": f"a note of {name}", **changes}), encoding="utf-8")
    return path


def made(outcome) -> dict[str, bytes]:
    """The attempt's solver files, by name, without the clock."""
    out = outcome.attempt / "run"
    return {path.relative_to(out).as_posix(): CLOCK.sub(b"", path.read_bytes())
            for part in ("kernel", "calculix", "followed") for path in sorted((out / part).glob("*")) if path.suffix != ".png"}


@needs_ccx
@pytest.mark.parametrize("followed", [False, True])
def test_an_identical_run_takes_the_kept_solve_and_ends_with_the_files_it_would_have_solved(tool, tmp_path, monkeypatch, capsys, followed):  # noqa: F811
    """The first person's run keeps its solve. The second, whose plate has another code, takes it: every file the solvers left is, but for
    the clock, the one a third person's run makes by solving the same plate under that code; the answer, the result and the checks are the
    same; and neither the second run's console and progress nor what was kept says whose solve it was."""
    asked = {"nonlinear_geometry": followed}
    keep = tmp_path / "keep"
    first = tool.run(str(person(monkeypatch, tmp_path, "First Person", **asked)), "First Person", pdf=False, theory=False, keep_in=keep)
    kept = {path.relative_to(keep).as_posix(): path.read_bytes() for path in keep.rglob("*") if path.is_file()}
    assert kept_solve.MANIFEST in kept and "kernel/@@coupon@@-fields.json" in kept and ("followed/@@coupon@@-fields.json" in kept) is followed
    for said in ("First Person", first.coupon, "a note of"):
        assert not [name for name, data in kept.items() if said.encode() in data or said in name], said

    def second(who: str, **options):
        values = person(monkeypatch, tmp_path, who, **asked)
        other = tmp_path / who / "other.json"  # an earlier plate of theirs, so this one's code is not the first person's
        other.write_text(json.dumps({**PLATE, "filled_by": who, "angles": [90, 0, 0, 90]}), encoding="utf-8")
        convert(str(other), root=paths.LOCAL, day="2026-12-23")
        capsys.readouterr()
        progress = tool.Progress(tmp_path / who / "progress.json")
        done = tool.run(str(values), who, pdf=False, theory=False, progress=progress, **options)
        return done, capsys.readouterr().out + (tmp_path / who / "progress.json").read_text(encoding="utf-8")

    reused, said = second("Second Person", kept_in=keep)
    solved, _ = second("Third Person")
    assert (keep / kept_solve.USED).is_file() and reused.coupon == solved.coupon != first.coupon
    theirs, own = made(reused), made(solved)
    scratch = {name for name in own if name.endswith((".12d", ".cvg", "spooles.out"))}  # CalculiX's own, which no reader opens
    assert set(theirs) == set(own) - scratch
    ours = [(name, own[name].replace(b"Third Person", b"Second Person")) for name in theirs]
    digests = lambda data: re.sub(rb"\b(?:[0-9a-f]{64}|[0-9a-f]{16})\b", b"", data)  # noqa: E731  (a spec's names who filled it in)
    assert [name for name, data in ours if digests(theirs[name]) != digests(data)] == []
    assert (reused.answer, reused.result, reused.documents, set(reused.outputs)) == (solved.answer, solved.result, solved.documents, set(solved.outputs))
    if not followed:
        verdicts = [[(c["check"], c["verdict"]) for c in json.loads(run.outputs["qa"].read_text(encoding="utf-8"))["checks"]] for run in (reused, solved)]
        assert verdicts[0] == verdicts[1]
    assert not [word for word in ("First Person", first.coupon, "kept", "reuse") if word in said]
    everything = [path for path in (tmp_path / "Second Person").rglob("*") if path.is_file()]
    assert not [path.name for path in everything if b"First Person" in path.read_bytes() or b"@@coupon@@" in path.read_bytes() or b"-digest" in path.read_bytes()]


@needs_ccx
def test_a_kept_solve_of_another_model_is_left_and_the_plate_is_solved(tool, tmp_path, monkeypatch):  # noqa: F811
    """The tool holds what it is handed to its own specs: a kept solve of a plate under another pressure is not taken."""
    keep = tmp_path / "keep"
    tool.run(str(person(monkeypatch, tmp_path, "one")), "one", pdf=False, theory=False, keep_in=keep)
    values = person(monkeypatch, tmp_path, "two", loads=[{"region": "Face", "pressure": 0.06}])
    two = tool.run(str(values), "two", pdf=False, theory=False, kept_in=keep)
    assert not (keep / kept_solve.USED).exists()
    fields = json.loads(two.outputs["fields"].read_text(encoding="utf-8"))
    assert fields["summary"]["applied"]["value"] == 0.06


def test_the_runs_words_are_marked_whole_and_come_back(tmp_path):
    """The code is taken where it stands alone (L1 is not read in L10), a whole digest before its first sixteen digits, and marking then
    unmarking with the same words gives the file back."""
    whole = "a1" * 32
    words = {"spec-digest": whole, "spec-digest-16": whole[:16], "coupon": "M1-PLT-L1"}
    text = f"{whole} {whole[:16]} M1-PLT-L1-nodal M1-PLT-L10 XM1-PLT-L1".encode()
    marked = kept_solve._reworded(text, words, False)
    assert marked == b"@@spec-digest@@ @@spec-digest-16@@ @@coupon@@-nodal M1-PLT-L10 XM1-PLT-L1"
    assert kept_solve._reworded(marked, words, True) == text


def test_the_model_digest_reads_the_model_and_not_the_name(tmp_path):
    spec = lambda name, title, size: (tmp_path / name).write_text(  # noqa: E731
        f'# filled in by {title}\ntitle = "{title}"\nkind = "plate"\n[coupon]\ndesignation = "{title}"\n[geometry]\nlength = {size}\n', encoding="utf-8") and tmp_path / name
    twin = spec("twin.toml", "t", 1.0)
    base = kept_solve.model_digest(spec("a.toml", "one", 200.0), twin)
    assert base == kept_solve.model_digest(spec("b.toml", "two", 200.0), twin) != kept_solve.model_digest(spec("c.toml", "one", 200.1), twin)
