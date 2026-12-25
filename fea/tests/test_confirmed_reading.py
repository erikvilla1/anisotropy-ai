"""A plate problem read from its words and confirmed (ADR-0233), solved: the setups the API makes of two statements
(tests/fixtures/planner/reading-solved.json, written by api/tests/test_reading_setup.py), solved by our kernel and read at the places the
words name, beside the closed forms. An angle counted from the wrong axis, an edge held in the wrong direction or a load turned the wrong
way moves them by more than the tolerance."""

import json
import math
import subprocess
import sys

import pytest

from anisotropy_fea import explain, paths, places

SOLVED = json.loads((paths.ROOT / "tests" / "fixtures" / "planner" / "reading-solved.json").read_text(encoding="utf-8"))


def answers(name: str, tmp_path, **changed) -> list[float]:
    values = tmp_path / "values.json"
    values.write_text(json.dumps({**SOLVED[name]["values"], **changed}), encoding="utf-8")
    done = subprocess.run([sys.executable, str(paths.ROOT / "fea" / "tools" / "studio_tool.py"), "--root", str(tmp_path / "none"), "--every-test", "live",
                           str(values), "--out", str(tmp_path)], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    fields = places.read_fields(tmp_path / "fields.json")
    return [places.answer(fields, read["place"], read["quantity"])["answers"][0]["value"] for read in SOLVED[name]["reads"]]


def test_a_sine_pressure_on_simply_supported_edges_gives_the_closed_form(tmp_path):
    deflection, stress = answers("sine", tmp_path)
    side, ply, load = 300.0, 0.25, 0.001  # mm, MPa: [0/90/90/0], 0 along x
    e1, e2, g12, nu12 = 140e3, 10e3, 5e3, 0.3
    k = 1 - nu12**2 * e2 / e1
    q11, q22, q12 = e1 / k, e2 / k, nu12 * e2 / k
    outer, inner = 2 * ((2 * ply) ** 3 - ply**3) / 3, 2 * ply**3 / 3
    d11, d22 = q11 * outer + q22 * inner, q22 * outer + q11 * inner
    d12, d66 = q12 * (outer + inner), g12 * (outer + inner)
    middle = load * (side / math.pi) ** 4 / (d11 + 2 * (d12 + 2 * d66) + d22)
    assert deflection == pytest.approx(-middle, rel=0.005)
    top = -(2 * ply) * middle * (math.pi / side) ** 2 * (q11 + q12)  # pressed down, the top face is squeezed
    assert stress == pytest.approx(top * math.sin(math.pi * 100 / side), rel=0.01)  # asked a third of the way along y


def test_a_shear_flow_on_the_four_edges_gives_its_own_stress(tmp_path):
    (stress,) = answers("shear", tmp_path)
    assert stress == pytest.approx(20 / 0.04, rel=1e-3)  # lb/in over four plies of 0.01 in


def test_a_force_over_a_free_edge_bends_a_strip_as_a_cantilever(tmp_path):
    (deflection,) = answers("cantilever", tmp_path)
    assert deflection == pytest.approx(-0.2 * 200**3 / (3 * 140e3 * 20 / 12), rel=0.01)  # P L^3 / 3 E I, a strip ten times as long as wide


def test_an_edge_free_to_slide_along_itself_moves_a_thick_plate_and_hardly_a_thin_one(tmp_path):
    """Why the card asks (ADR-0232 amendment 1): at a hundred times the thickness it may assume, at ten it may not."""
    held = SOLVED["sine"]["values"]
    side, box = held["length"], held["length"] * 1e-4
    corners = [{"name": "Corner-A", "x0": 0, "x1": box, "y0": 0, "y1": box}, {"name": "Corner-B", "x0": side - box, "x1": side, "y0": 0, "y1": box}]
    free = [{**s, "dofs": [3]} for s in held["supports"]] + [{"region": "Corner-A", "dofs": [1, 2]}, {"region": "Corner-B", "dofs": [2]}]

    def moved(times: int) -> float:
        ply = side / times / 4
        folders = [tmp_path / f"{times}-{k}" for k in ("held", "free")]
        for folder in folders:
            folder.mkdir()
        return answers("sine", folders[1], ply_thickness=ply, supports=free, regions=corners)[0] / answers("sine", folders[0], ply_thickness=ply)[0] - 1

    assert 0 < moved(100) < 0.005 and moved(10) > 0.015


@pytest.mark.parametrize("value, load, back", [(-0.2, "along z, down onto the plate", "pushing the plate up"), (0.2, "along z, up", "holding the plate down")])
def test_the_fact_sheet_says_which_way_the_load_runs_apart_from_the_way_the_supports_push(value, load, back, tmp_path):
    """ADR-0099 amendment 17: an answer read the supports' push as the load's, since the sheet gave the load no way of its own."""
    [stated] = SOLVED["cantilever"]["values"]["loads"]
    answers("cantilever", tmp_path, loads=[{**stated, "total": value}])
    fields = json.loads((tmp_path / "fields.json").read_text(encoding="utf-8"))
    facts = explain.fact_sheet(fields["summary"], fields["coupon"], fields["units"], fields["labels"])
    assert (facts["applied_direction"], facts["reaction_sense"], facts["reaction_set"]) == (load, back, "the supports") and "sense" not in facts
    assert f"{load}: the supports carry" in " ".join(explain.result_sentences(facts))
