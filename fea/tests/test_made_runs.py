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


def mesh(movement=1.0, ratio=4.0, even=True, untrusted=None, away=5.0, farther=5.0, at_holes=None):
    return {"movement_mm": movement, "strength_ratio": ratio, "even": even, "mode": "fibre tension", "untrusted": untrusted, "away_ratio": away,
            "farther_ratio": farther, "away_mode": "in-plane shear", "at_holes_ratio": at_holes}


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


def test_the_parts_own_strength_is_kept_only_for_an_even_straight_pull():
    kept = m.strength(mesh(ratio=4.0), mesh(ratio=4.05), True)
    assert kept["strength_ratio"] == 4.05 and kept["strength_why"] is None
    for meshes, straight, said in (((mesh(), mesh()), False, "held edge"), ((mesh(), mesh(even=False)), True, "not even"),
                                   ((mesh(ratio=4.0), mesh(ratio=3.8)), True, "between the two meshes")):
        none = m.strength(*meshes, straight)
        assert none["strength_ratio"] is None and said in none["strength_why"]


def test_the_ratio_away_from_every_peak_is_kept_only_where_neither_the_mesh_nor_the_distance_changes_it():
    kept = m.strength(mesh(away=5.0), mesh(away=5.1, farther=5.14), False)
    assert kept["strength_away_ratio"] == 5.1 and kept["strength_away_why"] is None and kept["failure_mode"] == "in-plane shear"
    for meshes, said in (((mesh(farther=5.06), mesh()), "still changes with the distance"), ((mesh(), mesh(farther=5.06)), "still changes with the distance"),
                         ((mesh(), mesh(farther=None)), "no ply is read"), ((mesh(away=5.0, farther=5.0), mesh(away=4.8, farther=4.8)), "between the two meshes")):
        none = m.strength(*meshes, False)
        assert none["strength_away_ratio"] is None and none["failure_mode"] is None and said in none["strength_away_why"]


def test_a_ratio_away_from_the_peaks_of_a_part_with_holes_is_kept_only_where_the_study_of_its_holes_followed_it():
    assert m.strength(mesh(), mesh(at_holes=5.0), False)["strength_away_ratio"] == 5.0
    assert m.strength(mesh(), mesh(at_holes=7.0), False)["strength_away_ratio"] == 5.0  # lower than any at the holes
    none = m.strength(mesh(), mesh(at_holes=4.0), False)
    assert none["strength_away_ratio"] is None and "followed a lower ratio" in none["strength_away_why"]


def test_a_ratio_two_meshes_agree_on_is_kept_only_where_a_third_agrees_too():
    fine = mesh(away=5.05, farther=5.05)
    two = m.strength(mesh(), fine, False)
    kept, finest = m.on_a_third_mesh(two, fine, lambda: mesh(away=5.1, farther=5.1))
    assert kept["strength_away_ratio"] == 5.1 == finest["away_ratio"] and kept["strength_away_change"] == pytest.approx(0.05 / 5.05)
    none, finest = m.on_a_third_mesh(two, fine, lambda: mesh(away=4.8, farther=4.8))
    assert none["strength_away_ratio"] is None and none["failure_mode"] is None and finest and none["strength_away_why"].startswith("on a third mesh, it moved 5.2")

    def too_large():
        raise m.NotOffered("it takes about 40,000 elements, over 30,000")

    none, finest = m.on_a_third_mesh(two, fine, too_large)
    assert none["strength_away_ratio"] is None and finest is None and "cannot be solved: it takes about" in none["strength_away_why"]


def test_a_strength_a_check_does_not_trust_is_never_kept_however_well_two_meshes_agree():
    said = "the strength ratio of W1 can read high, on the unsafe side"
    kept = m.strength(mesh(), mesh(untrusted=said), True)
    assert kept["strength_ratio"] is None and kept["strength_away_ratio"] is None
    assert kept["strength_why"] == kept["strength_away_why"] == said


def test_an_inward_corner_is_found_and_a_straight_edge_an_outward_corner_and_the_middle_are_not():
    nodes = np.array([[x, y, 0.0] for y in range(3) for x in range(3)], float)
    quads = np.array([[0, 1, 4, 3], [1, 2, 5, 4], [3, 4, 7, 6]])  # an L of three squares, its inward corner the middle node
    assert m.inward_corners(nodes, quads, np.array(["W1"] * 3)).tolist() == [4]
    assert m.inward_corners(nodes, np.vstack([quads, [4, 5, 8, 7]]), np.array(["W1"] * 4)).tolist() == []


@needs_gmsh
def test_a_plate_clamped_all_round_and_pressed_reads_its_strength_away_from_the_clamp(tmp_path):
    from anisotropy_fea.part_solve import solve

    planned = m.plan(1, 6)  # the flat plate of an L
    part_map = m.draw(planned, tmp_path / "part.step")
    _, setup = m.setup_of(planned, part_map)
    supports, loads, _ = m.WAYS["pressed"](part_map, random.Random(0), 1.0)
    pressed = {**setup, "supports": [{"id": "S1", **supports[0], "holds": "clamped"}], "loads": [{"id": "L1", **loads[0]}]}
    solved = solve(tmp_path / "part.step", part_map, pressed)
    read, (ratio, _) = m.read_away(solved, part_map), m.ratios_of(solved)
    assert 1.05 * ratio.min() < read["away_ratio"] < read["farther_ratio"]
    assert m.mode_at(solved, int(np.argmin(ratio))) == solved.answer["first_ply_failure"]["mode"]


@needs_gmsh
def test_a_plate_with_holes_keeps_the_strength_the_study_of_its_holes_settles():
    record = m.make(20261230, 7)
    assert record["state"] == "solved" and record["strength_ratio"] is None and record["strength_away_ratio"] > 0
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
    assert record["state"] == "solved" and record["straight_pull"] and record["settled"]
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
def test_a_run_made_twice_apart_is_the_same_to_its_last_digit_whatever_shell_starts_it(monkeypatch):
    first = m.apart(["--seed", "20261236", "--one", "962"], 300)
    monkeypatch.setenv("SOMETHING_ELSE", "x" * 5000)
    second = m.apart(["--seed", "20261236", "--one", "962"], 300)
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


def test_a_movement_is_small_beside_the_length_and_where_the_part_is_held_apart_beside_its_thickness():
    assert m.small(6.0, "bent by its end", 400.0, 1.12) and not m.small(8.1, "bent by its end", 400.0, 1.12)
    assert m.small(0.56, "pressed", 400.0, 1.12) and not m.small(6.0, "pressed", 400.0, 1.12) and not m.small(0.57, "held at its holes", 400.0, 1.12)


def test_a_part_that_moves_too_far_keeps_no_ratio():
    for straight in (True, False):
        none = m.strength(mesh(), mesh(), straight, small_movement=False)
        assert none["strength_ratio"] is None and none["strength_away_ratio"] is None and none["failure_mode"] is None
        assert "too far" in none["strength_why"] and "too far" in none["strength_away_why"]
