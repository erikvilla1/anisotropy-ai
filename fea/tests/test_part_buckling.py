"""A part's buckling (ADR-0202 amendment 1, slice F6b of the FEA agent): a setup's `"analysis": "buckling"` solves its loads on our
shell and finds the lowest factors on them that buckle it. A cantilever strip of the cross-ply laminate pressed along its length at its
free end buckles at Euler's load, P_cr = pi^2 EI / (4 L^2) with EI = b / d11, moving most across the wall at its tip; pulled, it
buckles at no factor of its loads as stated, only reversed; the standing fails a part whose loads are past its buckling load."""

from __future__ import annotations

import math

import pytest
from test_part_loads import LENGTH, WIDTH, setup, tip
from test_part_modes import d11, strip  # noqa: F401  (the module's strip, made once)

from anisotropy_fea import part_solve
from anisotropy_fea.part_setup import check_part_setup
from anisotropy_fea.part_standing import part_standing


def pressed(mapped: dict, force_N: float, modes: int | None = None) -> dict:
    made = setup(mapped, [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": tip(mapped)["id"]}], "force_N": [-force_N, 0, 0]}])
    made["analysis"] = "buckling"
    if modes is not None:
        made["modes"] = modes
    return made


def euler() -> float:
    return math.pi**2 * (WIDTH * 1e-3 / d11()) / (4 * (LENGTH * 1e-3) ** 2)


def test_a_cantilever_strip_pressed_along_its_length_buckles_at_eulers_load(strip):  # noqa: F811
    path, mapped = strip
    P = 10.0
    solved = part_solve.solve(path, mapped, pressed(mapped, P, modes=2), element_size_mm=2.5)
    answer = solved.answer
    assert answer["analysis"] == "buckling"
    buckling = answer["buckling"]
    assert [m["mode"] for m in buckling["modes"]] == [1, 2]
    assert buckling["lowest_factor"] * P == pytest.approx(euler(), rel=0.01)
    assert buckling["modes"][1]["factor"] > buckling["lowest_factor"]
    moves = buckling["modes"][0]["moves_most"]
    assert moves["how"] == "across the wall" and moves["at_mm"][0] == pytest.approx(LENGTH)
    assert buckling["reversed_lowest_factor"] is None  # pulled, a clamped strip never buckles
    assert answer["walls"][0]["lowest_strength_ratio"] is not None  # the static answer stands beside it
    checks = {c["name"]: c for c in answer["checks"]}
    assert checks["buckling"]["passed"] and checks["equilibrium"]["passed"]
    standing = part_standing(answer, mapped, pressed(mapped, P, modes=2))
    verdicts = {c["name"]: c["verdict"] for c in standing["checks"]}
    assert verdicts["buckling"] == "pass" and verdicts["balance"] == "pass"
    assert f"Lowest buckling factor {buckling['lowest_factor']:.4g}" in standing["opening"]


def test_loads_past_the_buckling_load_fail_the_standing_and_a_pull_buckles_only_reversed(strip):  # noqa: F811
    path, mapped = strip
    over = part_solve.solve(path, mapped, pressed(mapped, 2 * euler(), modes=1), element_size_mm=2.5).answer
    assert over["buckling"]["lowest_factor"] == pytest.approx(0.5, rel=0.01)
    standing = part_standing(over, mapped, pressed(mapped, 2 * euler(), modes=1))
    verdicts = {c["name"]: c["verdict"] for c in standing["checks"]}
    assert verdicts["buckling"] == "fail" and not standing["trusted"]
    pulled = part_solve.solve(path, mapped, pressed(mapped, -10.0, modes=1), element_size_mm=2.5).answer
    assert pulled["buckling"]["lowest_factor"] is None and pulled["buckling"]["modes"] == []
    assert pulled["buckling"]["reversed_lowest_factor"] * 10.0 == pytest.approx(euler(), rel=0.01)
    assert next(c for c in pulled["checks"] if c["name"] == "buckling")["passed"]


def test_a_buckling_setup_states_its_modes_and_needs_a_load(strip):  # noqa: F811
    _, mapped = strip
    ready = check_part_setup(mapped, pressed(mapped, 10.0))
    assert ready["state"] == "ready", ready["problems"]
    assert ready["analysis"] == "buckling" and ready["modes"] == 4
    empty = setup(mapped, [])
    empty["analysis"] = "buckling"
    assert any("loads the part nowhere" in p["says"] for p in check_part_setup(mapped, empty)["problems"])
    solid = {**pressed(mapped, 10.0), "elements": "solid"}
    assert any("Buckling is found with the walls as shells" in p["says"] for p in check_part_setup(mapped, solid)["problems"])
    with pytest.raises(part_solve.PartSolveRefused, match="whole number from 1 to 20"):
        part_solve.setup_ready(mapped, pressed(mapped, 10.0, modes=0))


def test_the_job_checks_a_buckling_solves_static_answer_and_its_factors_with_the_second_solver_and_writes_no_files(strip, tmp_path):  # noqa: F811
    import json
    import subprocess
    import sys

    from anisotropy_fea.calculix import find_ccx
    from anisotropy_fea.part_field import FILE as FIELD_FILE
    from anisotropy_fea.part_field import OUTPUT_KEY as FIELD_KEY
    from anisotropy_fea.part_job import OUTPUT_KEY, REPORT

    if find_ccx() is None:
        pytest.skip("CalculiX is not available")
    path, mapped = strip
    folder = tmp_path / "input"
    folder.mkdir()
    (folder / "part.step").write_bytes(path.read_bytes())
    (folder / "request.json").write_text(json.dumps({"step": "part.step", "part_map": mapped, "setup": pressed(mapped, 10.0, modes=1),
                                                     "element_size_mm": 5.0}), encoding="utf-8")
    done = subprocess.run([sys.executable, "-m", "anisotropy_fea.part_job", str(folder / "request.json"), "--out", str(tmp_path / "model"),
                           "--result", str(tmp_path / "outcome.json"), "--progress", str(tmp_path / "progress.json")],
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stdout + done.stderr
    outcome = json.loads((tmp_path / "outcome.json").read_text(encoding="utf-8"))
    written = json.loads((tmp_path / "model" / REPORT).read_text(encoding="utf-8"))
    assert outcome["outputs"] == {OUTPUT_KEY: str((tmp_path / "model" / REPORT).resolve()),  # no input files state a buckle step yet
                                  FIELD_KEY: str((tmp_path / "model" / FIELD_FILE).resolve())}  # with mode 1 in the result field (ADR-0223)
    lowest = written["buckling"]["lowest_factor"]
    assert outcome["message"].startswith("Solved: the lowest strength ratio is ")
    assert outcome["message"].endswith(f"; the lowest buckling factor is {lowest:.4g}")
    twin = next(c for c in written["checks"] if c["name"] == "twin")
    assert twin["passed"], twin  # the second solver checks the static answer the factors are read on
    factors = next(c for c in written["checks"] if c["name"] == "buckling twin")
    assert factors["passed"] and factors["compared"] == 1 and factors["difference"] < 0.003, factors  # and the factors themselves
    verdicts = {c["name"]: c for c in written["standing"]["checks"]}
    assert verdicts["buckling"]["verdict"] == "pass" and verdicts["second solver"]["verdict"] == "pass"
    assert "; it also finds the buckling factors" in verdicts["second solver"]["says"]


def test_the_second_solver_finds_the_lowest_factors_however_far_past_them_the_loads_are(strip):  # noqa: F811
    """CalculiX's buckle step finds the factors nearest 1, not the lowest: pressed at 20 times Euler's load, it would miss the first two
    (0.05 and 0.45) for the third; its loads are scaled by our lowest factor first, so it finds them."""
    from anisotropy_fea.calculix import find_ccx
    from anisotropy_fea.part_modes import BUCKLING_TWIN, modes_twin_check

    if find_ccx() is None:
        pytest.skip("CalculiX is not available")
    path, mapped = strip
    solved = part_solve.solve(path, mapped, pressed(mapped, 20 * euler(), modes=2), element_size_mm=5.0)
    checked = modes_twin_check(solved)
    assert checked["name"] == BUCKLING_TWIN and checked["passed"] and checked["compared"] == 2, checked
    assert checked["theirs"][0] == pytest.approx(0.05, rel=0.01) and checked["theirs"][1] == pytest.approx(0.45, rel=0.02)


def test_the_second_solver_fails_an_answer_that_missed_the_lowest_mode(strip):  # noqa: F811
    """The twin exists to catch a lowest mode our solve missed: handed an answer whose first mode is the strip's second (0.45 at 20
    times Euler's load, the true lowest 0.05 left out), its runs at a tenth and a hundredth of that load find 0.05 and it fails."""
    import copy
    from dataclasses import replace

    from anisotropy_fea.calculix import find_ccx
    from anisotropy_fea.part_modes import modes_twin_check

    if find_ccx() is None:
        pytest.skip("CalculiX is not available")
    path, mapped = strip
    solved = part_solve.solve(path, mapped, pressed(mapped, 20 * euler(), modes=2), element_size_mm=5.0)
    wrong = copy.deepcopy(solved.answer)
    wrong["buckling"]["modes"] = [{**wrong["buckling"]["modes"][1], "mode": 1}]
    wrong["buckling"]["lowest_factor"] = wrong["buckling"]["modes"][0]["factor"]
    checked = modes_twin_check(replace(solved, answer=wrong))
    assert checked["run"] and not checked["passed"], checked
    assert checked["theirs"][0] == pytest.approx(0.05, rel=0.01)


def test_the_twin_keeps_two_close_modes_of_its_first_run_and_takes_from_the_smaller_loads_only_a_mode_below_it():
    """CalculiX's runs on a shear web twice as long as deep (TN 1222 prints 6.59 and 6.61 for its two lowest), each scaled back: at our
    lowest factor's loads it finds both close modes and the third at 9.90; at a tenth and a hundredth of them its third comes back 11.28,
    unsettled far from 1. The twin keeps the first run's three as found, each one mode, and none of the smaller runs' unsettled ones. Handed
    runs whose smaller loads find a mode below the first run's lowest, it puts that mode first, once, so a mode our solve missed fails."""
    from anisotropy_fea.part_modes import twin_factors

    web = [[6.5373, 6.5631, 9.9027], [6.5373, 6.5631, 11.2809], [6.5374, 6.5631, 11.2858]]
    assert twin_factors(web) == [6.5373, 6.5631, 9.9027]
    missed = [[0.45, 1.25], [0.0501, 0.45, 1.3], [0.05, 0.4502]]
    assert twin_factors(missed) == [0.05, 0.45, 1.25]
    assert twin_factors([]) == []
