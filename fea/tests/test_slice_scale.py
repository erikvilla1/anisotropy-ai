"""A solved slice scaled to another load is the slice solved at that load (ADR-0132 amendment 5): every number of the report, for a
flush repair, a patch bonded on top of a strip, cut faces that carry load, a pocket's resin and a criterion that is not linear in the
stress. What does not go with the load is refused."""

import json
import math

import pytest

from anisotropy_fea.repair_model import slice_report, solve_slice
from anisotropy_fea.slice_scale import REFUSED, REPORT, ScaleError, headline, main, scaled_report
from test_repair_model import EXAMPLE, SOLVE, STRIP, needs_ccx, stated


def numbers(value, at=""):
    """Every number of a report with its place in it; the solver's seconds are not an answer."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key not in ("seconds", "scaled_from"):
                yield from numbers(item, f"{at}.{key}")
    elif isinstance(value, list):
        for item in value:
            yield from numbers(item, f"{at}[]")
    else:
        yield at, value


def assert_same(scaled: dict, fresh: dict):
    a, b = list(numbers(scaled)), list(numbers(fresh))
    assert [at for at, _ in a] == [at for at, _ in b]
    size = {}  # the largest number of each list or name: a stress near zero is held to its neighbours' size
    for at, value in b:
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
            size[at] = max(size.get(at, 0.0), abs(value))
    for (at, x), (_, y) in zip(a, b):
        if at.startswith(".checks"):  # how nearly the solve met its checks, both far inside them
            assert abs(x) < 1e-3 and abs(y) < 1e-3
        elif isinstance(y, (int, float)) and not isinstance(y, bool) and math.isfinite(y):
            assert x == pytest.approx(y, rel=6e-4, abs=2e-4 * size[at]), at
        else:
            assert x == y, at


@needs_ccx
@pytest.mark.parametrize("path, changes, options, factor", [
    (EXAMPLE, {}, {}, 2.0), (EXAMPLE, {}, {"cut_faces": "bonded", "criterion": "tsai_hill"}, 0.37), (STRIP, SOLVE, {}, 3.5)])
def test_a_slice_scaled_to_a_load_is_the_slice_solved_at_it(path, changes, options, factor):
    repair, load = stated(path, **changes)
    solved, fresh = (slice_report(solve_slice(repair, n, **options), "mm-MPa") for n in (load, factor * load))
    scaled = scaled_report(solved, fresh["load"])
    assert scaled["scaled_from"] == solved["load"]
    assert_same(scaled, fresh)
    assert headline(scaled) == headline(fresh)
    # moved on many times it gathers no rounding, and still says the load it was solved at
    there = solved
    for step in range(1, 41):
        there = scaled_report(there, solved["load"] * (1 + 0.1 * step))
    back = scaled_report(there, fresh["load"])
    assert back["scaled_from"] == solved["load"]
    assert_same(back, fresh)


def small(**over) -> dict:
    """A report with one of everything, for what needs no solve."""
    ply = {"name": "Laminate ply 1 (0°)", "strength_ratio": 4.0, "stress": [100.0, 2.0, 1.0], "along": {"column": 0, "load": [100.0], "stress": [100.0], "used": [0.25]}}
    return {"units": {"length": "mm", "stress": "MPa", "force": "N/mm"}, "load": 100.0, "model": {"hold": "bottom"}, "checks": {"equilibrium": 0.0, "far_field": 0.0},
            "far_field": {"strain_x": 1e-3, "strain_width": -3e-4, "ply_stress_x": [100.0]},
            "bond": {"peak_shear": {"value": 10.0, "r": 5.0, "part": "Adhesive"}, "peak_peel": {"value": 3.0, "r": 5.0, "part": "Adhesive"}, "mean_over": 0.1,
                     "lines": [{"name": "Adhesive", "step": 1, "r": [5.0], "shear": [10.0], "peel": [3.0]}], "cut_faces": []},
            "forces": {"r": [5.0], "patch": [40.0], "laminate": [60.0], "adhesive": [0.0]}, "boundaries": [], "hand": {"peak_shear": 11.0, "elastic_limit_load": 270.0},
            "elastic_limit_load": 300.0, "peel_limit_load": None, "criterion": "max_stress", "plies": [ply], "first_ply": ply | {"load": 400.0},
            "first": {"what": "adhesive", "load": 300.0}} | over


def test_a_value_goes_with_the_load_a_ratio_against_it_and_a_limit_stays():
    out = scaled_report(small(), 250)
    assert (out["load"], out["bond"]["peak_shear"]["value"], out["forces"]["patch"], out["forces"]["r"]) == (250.0, 25.0, [100.0], [5.0])
    assert (out["plies"][0]["strength_ratio"], out["plies"][0]["along"]["used"], out["plies"][0]["along"]["column"]) == (1.6, [0.625], 0)
    assert (out["elastic_limit_load"], out["first_ply"]["load"], out["first"]["load"], out["hand"]["elastic_limit_load"]) == (300.0, 400.0, 300.0, 270.0)


@pytest.mark.parametrize("report, load, words", [
    (small(model={"hold": "ends"}), 200, "gripped at its ends"), (small(), -100, "pull and a push"), (small(), 0, "not zero"), (small(), float("inf"), "finite"),
    (small(), True, "finite"), ({"load": 100}, 200, "could not be read"), (small(plies=None), 200, "could not be read")])
def test_what_does_not_go_with_the_load_is_refused(report, load, words):
    with pytest.raises(ScaleError, match=words):
        scaled_report(report, load)


def test_the_tool_writes_the_scaled_report_or_refuses(tmp_path, capsys):
    given = tmp_path / "solved.json"
    given.write_text(json.dumps({"report": small(), "load": 200}), encoding="utf-8")
    assert main([str(given), "--out", str(tmp_path / "out")]) == 0
    out = json.loads((tmp_path / "out" / REPORT).read_text(encoding="utf-8"))
    assert out["bond"]["peak_shear"]["value"] == 20.0 and out["headline"].startswith("Under 200 N/mm: largest bondline shear 20 MPa")
    given.write_text(json.dumps({"report": small(), "load": -200}), encoding="utf-8")
    assert main([str(given), "--out", str(tmp_path / "out")]) == REFUSED
    assert "refused: A pull and a push" in capsys.readouterr().out


def test_the_line_of_a_slice_says_which_plies_had_no_strength_to_be_checked_against():
    report = {"units": {"force": "N/mm", "stress": "MPa", "length": "mm"}, "load": 90.0, "hand": {"peak_shear": 11.0},
              "bond": {"peak_shear": {"value": 12.0}, "peak_peel": {"value": 1.5}}, "first": {"what": "ply", "load": 469.1},
              "plies": [{"kind": "parent", "strength_ratio": None}, {"kind": "patch", "strength_ratio": 4.7}]}
    assert headline(report).endswith("first, a ply reaches a strength at 469.1 N/mm, with no strength stated to check the laminate's plies against")
    report["plies"][0]["strength_ratio"] = 5.0
    assert headline(report).endswith("a ply reaches a strength at 469.1 N/mm")
