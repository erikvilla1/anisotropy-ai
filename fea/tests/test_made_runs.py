"""Runs of our library parts made in number (ADR-0252): a run is written down from its number alone, held and loaded by where its part's
edges lie, solved on two meshes, and keeps a value only where it is the part's and not the mesh's."""

import json
import random

import numpy as np
import pytest

from anisotropy_fea import made_runs as m
from anisotropy_fea.mesher import gmsh_available

needs_gmsh = pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available: from fea/ run `uv sync --extra mesh`")


def flat(length=200.0, width=50.0, holes=(), meets=()):
    """A map of one flat rectangle along x, as the part reader states it."""
    edges = [("E1", length, [length / 2, 0, 0]), ("E2", width, [length, width / 2, 0]), ("E3", length, [length / 2, width, 0]), ("E4", width, [0, width / 2, 0])]
    wall = {"id": "W1", "shape": {"is": "flat"}, "normal": [0.0, 0.0, 1.0], "size_mm": [length, width], "area_mm2": length * width, "centre_mm": [length / 2, width / 2, 0],
            "edges": [{"id": i, "length_mm": n, "centre_mm": c, "meets": ["W2"] if i in meets else []} for i, n, c in edges],
            "holes": [{"id": f"H{k}", "is": kind, "centre_mm": [x, width / 2, 0], **({"diameter_mm": 6.0} if kind == "round" else {"size_mm": [9.0, 6.0]})}
                      for k, (x, kind) in enumerate(holes, start=1)]}
    return {"walls": [wall], "bodies": [{"box_mm": [[0.0, 0.0, 0.0], [length, width, 0.0]]}]}


def mesh(movement=1.0, ratio=4.0, known=True, even=False, why=None, untrusted=None, clamp=False):
    return {"movement_mm": movement, "strength_ratio": ratio, "value_known": known, "even": even, "why": why, "mode": "fibre tension", "untrusted": untrusted, "at_a_clamp": clamp}


def test_a_run_is_written_down_from_its_seed_and_number_alone():
    assert m.plan(7, 40) == m.plan(7, 40)
    assert m.plan(7, 40)["sizes"] != m.plan(8, 40)["sizes"]
    assert m.plan(7, 3)["changed"] == {}  # the first run of each design keeps the library's sizes
    assert {m.plan(7, n)["design"] for n in range(len(m.PARTS))} == set(m.PARTS)


def test_every_planned_layup_reads_the_same_from_either_side_and_its_sizes_stay_in_range():
    for number in range(13, 65):
        planned = m.plan(3, number)
        angles = [p["angle_degrees"] for p in planned["plies"]]
        assert angles == angles[::-1] and 8 <= len(angles) <= 24
        own = {s["name"]: s["value"] for s in m.design(planned["design"])["sizes"]}
        for name, value in planned["changed"].items():
            assert m.SIZE_RANGE[0] - 0.01 <= value / own[name] <= m.SIZE_RANGE[1] + 0.01


def test_a_part_is_straight_only_where_a_pull_stretches_it_evenly():
    assert m.straight(flat())
    assert not m.straight(flat(holes=[(50, "round")]))
    notched = flat()
    notched["walls"][0]["area_mm2"] *= 0.9
    assert not m.straight(notched)


def test_a_part_is_offered_only_the_ways_it_can_take():
    assert m.ways_for(flat()) == ["pulled", "bent by its end", "pressed"]
    assert "held at its holes" in m.ways_for(flat(holes=[(50, "round"), (150, "round")]))
    assert "held at its holes" not in m.ways_for(flat(holes=[(50, "round"), (150, "other")]))
    pointed = flat()
    pointed["walls"][0]["edges"][1]["length_mm"] = 1.0  # a side that all but comes to a point is no end to pull
    assert m.ways_for(pointed) == ["pressed"]


def test_a_hole_is_clamped_only_where_it_is_wide_beside_its_walls_thickness():
    plate = flat(holes=[(50, "round"), (150, "round")])
    wide = min(h["diameter_mm"] for h in plate["walls"][0]["holes"])
    assert "held at its holes" in m.ways_for(plate, wide / m.HOLE_OVER_THICKNESS)
    assert "held at its holes" not in m.ways_for(plate, 1.01 * wide / m.HOLE_OVER_THICKNESS)


def test_a_value_worked_out_here_is_kept_at_six_digits():
    assert m.rounded(0.08488465040861333) == m.rounded(0.08488465040470101) == 0.0848847
    assert m.rounded(None) is None


def test_a_pulled_part_is_free_to_narrow_at_both_ends():
    import random

    supports, loads, _ = m.pulled(flat(), random.Random(1))
    held = {(item["edge"], freedom) for s in supports for item in s["on"] for freedom in s["freedoms"]}
    assert ("E4", "x") in held and ("E4", "y") not in held and ("E2", "y") not in held
    assert loads[0]["on"] == [{"wall": "W1", "edge": "E2"}] and loads[0]["force_N"][0] > 0 and loads[0]["force_N"][1:] == [0.0, 0.0]


def test_a_strength_is_kept_only_where_it_is_known_on_both_meshes_and_does_not_move():
    kept = m.strength(mesh(ratio=4.0), mesh(ratio=4.05))
    assert kept["strength_ratio"] == 4.05 and kept["strength_known_by"] == "solver" and kept["strength_why"] is None
    moved = m.strength(mesh(ratio=4.0), mesh(ratio=3.8))
    assert moved["strength_ratio"] is None and moved["strength_known_by"] is None and "between the two meshes" in moved["strength_why"]
    unknown = m.strength(mesh(), mesh(known=False, why="it lies at an end of support S1's edges"))
    assert unknown["strength_ratio"] is None and unknown["failure_mode"] is None and unknown["strength_why"].startswith("it lies at")
    level = m.strength(mesh(known=False, even=True), mesh(known=False, even=True))
    assert level["strength_ratio"] == 4.0 and level["strength_known_by"] == "even stress"
    one_only = m.strength(mesh(known=False, even=True), mesh(known=False, even=False, why="a peak"))
    assert one_only["strength_ratio"] is None and one_only["strength_why"] == "a peak"
    assert m.strength(mesh(ratio=None, known=None), mesh(ratio=None, known=None))["strength_why"] == "the solver read no strength ratio"


def test_a_strength_a_check_does_not_trust_is_never_kept_however_well_two_meshes_agree():
    peak = {"name": "stress at holes", "passed": False, "walls": ["W1"], "says": "a peak this sharp is read low"}
    said = m.untrusted({"checks": [{"name": "equilibrium", "passed": True}, {"name": "buckling", "passed": False, "walls": ["W1"], "says": "W1 is pushed"}, peak]})
    assert said == "a peak this sharp is read low" and m.untrusted({"checks": [{**peak, "passed": True}]}) is None
    for known, even in ((True, False), (False, True)):
        kept = m.strength(mesh(), mesh(known=known, even=even, untrusted=said))
        assert kept["strength_ratio"] is None and kept["strength_known_by"] is None and kept["strength_why"] == said


def test_a_strength_read_at_a_clamp_is_never_kept():
    for meshes in ((mesh(clamp=True), mesh()), (mesh(), mesh(clamp=True))):
        kept = m.strength(*meshes)
        assert kept["strength_ratio"] is None and kept["strength_known_by"] is None and "clamped" in kept["strength_why"]


@needs_gmsh
def test_the_lowest_ratio_is_at_a_clamp_where_the_wall_is_clamped_and_not_where_its_edge_is_only_held(tmp_path):
    from anisotropy_fea.part_solve import solve

    planned = m.plan(1, 6)  # the flat plate of an L, all its edges clamped and pressed
    part_map = m.draw(planned, tmp_path / "part.step")
    _, setup = m.setup_of(planned, part_map)
    supports, loads, _ = m.WAYS["pressed"](part_map, random.Random(0), 1.0)
    pressed = {**setup, "supports": [{"id": "S1", **supports[0], "holds": "clamped"}], "loads": [{"id": "L1", **loads[0]}]}
    assert m.at_a_clamp(solve(tmp_path / "part.step", part_map, pressed))
    supports, loads, _ = m.WAYS["pulled"](part_map, random.Random(0), 1.0)
    pulled = {**setup, "supports": [{"id": f"S{i}", **s} for i, s in enumerate(supports, start=1)], "loads": [{"id": "L1", **loads[0]}]}
    assert not m.at_a_clamp(solve(tmp_path / "part.step", part_map, pulled))


@needs_gmsh
def test_a_plate_with_holes_keeps_the_strength_the_study_of_its_holes_settles():
    record = m.make(20261230, 7)
    assert record["state"] == "solved" and record["strength_known_by"] == "solver"
    assert next(c["passed"] for c in record["checks"] if c["name"] == "stress at holes")


def test_stress_is_even_only_where_nothing_singular_lowers_the_ratio():
    assert m.even(4.0, 4.03) and not m.even(4.0, 4.05) and not m.even(4.0, None) and not m.even(None, 4.0)


def test_a_run_keeps_the_same_id_and_another_request_has_another():
    record = {"schema": m.SCHEMA, "seed": 1, "number": 2, "design": "c-channel", "sizes": {}, "plies": [], "way": "pulled", "setup": {}, "solver": {}, "commit": "a"}
    assert m.digest(record) == m.digest({**record, "movement_mm": 3.0, "seconds": 9})
    assert m.digest(record) != m.digest({**record, "way": "pressed"})


@needs_gmsh
def test_a_pulled_straight_part_answers_as_laminate_theory_does():
    record = m.make(1, 12)  # the library's Z stiffener
    assert record["state"] == "solved" and record["straight_pull"] and record["settled"] and record["strength_known_by"] == "even stress"
    assert record["along_load_mm"] == pytest.approx(record["by_hand"]["along_load_mm"], rel=1e-3)
    assert record["strength_ratio"] == pytest.approx(record["by_hand"]["strength_ratio"], rel=1e-3)
    assert [p["is"] for p in record["loaded_at"]] == ["edge"] * 3 and all(len(p["centre_mm"]) == 3 for p in record["held_at"])
    json.dumps(record)


@needs_gmsh
def test_a_part_the_drawer_refuses_is_a_refused_run_with_its_reason(monkeypatch):
    planned = m.plan(1, 7)  # the plate with holes, its holes made to meet
    monkeypatch.setattr(m, "plan", lambda seed, number: {**planned, "sizes": {**planned["sizes"], "hole_pitch_mm": 30.0}})
    record = m.make(1, 7)
    assert record["state"] == "refused" and record["why_not"] and record["movement_mm"] is None and record["meshes"] == []


def test_the_reach_of_a_singular_place_is_the_solvers(monkeypatch):
    from types import SimpleNamespace

    from anisotropy_fea import part_solve

    monkeypatch.setattr(part_solve, "singular_places", lambda *_: (np.array([[0.0, 0.0, 0.0]]), ["a held end"]))
    points = SimpleNamespace(ratio=np.array([1.0, 2.0, np.inf]), place=np.array([[0.001, 0, 0], [0.010, 0, 0], [0.02, 0, 0]]))
    solved = SimpleNamespace(points=points, edges=None, model=SimpleNamespace(element_size_mm=2.0), setup=None)
    assert m.lowest_ratios(solved, {}) == (1.0, 2.0)


@needs_gmsh
def test_every_design_of_the_library_states_its_places():
    listed = {entry["design"]: entry["places"] for entry in m.library_places()}
    assert set(m.PARTS) < set(listed) and len(listed) == len(list(m.DESIGNS.glob("*.json")))
    for places in listed.values():
        assert len({(p["is"], p["wall"], p["id"]) for p in places}) == len(places)
    assert [p["is"] for p in listed["lightened-plate"]] == ["wall"] + ["edge"] * 4 + ["hole"] * 3


@needs_gmsh
def test_a_tubes_finer_mesh_follows_its_curve_as_closely_as_the_solver_asks():
    record = m.make(1, 9)
    assert record["state"] == "solved" and record["settled"]
    assert next(c["passed"] for c in record["checks"] if c["name"] == "mesh at small features")


@needs_gmsh
@pytest.mark.skipif(not m.same_addresses(), reason="this machine cannot lay a process's memory out alike each time")
def test_a_run_made_twice_apart_is_the_same_to_its_last_digit():
    first, second = (m.apart(["--seed", "1", "--one", "12"], 300) for _ in range(2))
    assert first["state"] == "solved"
    timed = ("seconds", "meshes")
    assert {k: v for k, v in first.items() if k not in timed} == {k: v for k, v in second.items() if k not in timed}


def test_a_part_too_thick_for_a_shell_is_refused_and_a_thinner_one_is_not():
    tube = {"walls": [{"shape": {"is": "cylinder", "radius_mm": [10.0, 10.0]}}, {"shape": {"is": "flat"}}]}
    assert m.too_curved(tube, 2.0) is None and m.too_curved(flat(), 50.0) is None
    assert "10 mm radius" in m.too_curved(tube, 2.01)
    assert m.too_sheared(None) is None and m.too_sheared(0.15) is None
    assert "stores 23 %" in m.too_sheared(0.2286)


@needs_gmsh
def test_a_part_refused_for_its_shear_keeps_the_share_and_no_result(monkeypatch):
    monkeypatch.setattr(m, "SHEAR_MOST", 0.0)
    record = next(r for r in (m.make(1, number) for number in (6, 19, 32)) if r["way"] != "pulled")
    assert record["state"] == "refused" and "too thick for a shell" in record["why_not"] and record["shear_share"] > 0
    assert record["movement_mm"] is None and record["strength_ratio"] is None and record["meshes"] == []
