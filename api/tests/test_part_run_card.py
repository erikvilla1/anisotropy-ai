"""What a part's plan card says of its run (ADR-0251 amendment 4): every value of the setup and of the run's own request is on it, a load or a
support left on from before stands open, and what is taken away is said. The setup below holds every key the setup's reader takes."""

import copy
import dataclasses

import pytest

from anisotropy_api import part_planner as pp
from anisotropy_api import part_run_card as prc
from test_part_planner import PANEL_ASK, PANEL_PLAN, checked, offer, plan, step

PLY = {"material": "im7-8552", "angle_degrees": 0.0, "thickness_mm": 0.2}
EDGE, FAR = {"wall": "W1", "edge": "E4"}, {"wall": "W1", "edge": "E2"}
FULL = {
    "schema": "anisotropy.part-setup.v1", "analysis": "progressive", "modes": 3, "law": "crack band", "criterion": "tsai-wu", "f12_star": -0.5, "elements": "shell",
    "regions": [{"id": "R1", "name": "Skin", "walls": ["W1"], "zero_degrees": [1.0, 0.0, 0.0], "drawn_at": {"from_side_a_mm": 0.1},
                 "plies": [PLY, {**PLY, "angle_degrees": 90.0, "dataset": "ncamp-rtd"}, {"material": "M1", "angle_degrees": 45.0, "thickness_mm": 0.3}, {"core": "M2", "thickness_mm": 5.0}]}],
    "supports": [{"id": "S1", "on": [EDGE], "holds": "clamped"}, {"id": "S2", "on": [{"wall": "W1", "hole": "H1"}], "holds": "held", "freedoms": ["x", "rz"], "moves_mm": [0.5, 0.0, 0.25]},
                 {"id": "S3", "on": [{"piece": "C1"}], "holds": "symmetry", "normal": "x"}],
    "loads": [{"id": "L1", "is": "edge force", "on": [FAR], "force_N": [2000.0, 0.0, 0.0]}, {"id": "L2", "is": "edge moment", "on": [FAR], "moment_N_mm": [0.0, 300.0, 0.0]},
              {"id": "L3", "is": "point force", "wall": "W1", "at_mm": [100.0, 40.0, 0.0], "force_N": [0.0, 1.0, 5.0]}, {"id": "L4", "is": "acceleration", "on": ["W1"], "acceleration_m_s2": [0.0, 0.0, -9.81]},
              {"id": "L5", "is": "pressure", "on": ["W1"], "pressure_kPa": 3.0, "pushes_on": "side_a", "distribution": "sine", "varies": [{"along": [1.0, 0.0, 0.0], "points": [[0.0, 1.0], [200.0, 0.5]]}]},
              {"id": "L6", "is": "pressure", "on": [{"piece": "C1"}], "pressure_kPa": 4.0, "acts": {"along": [0.0, 0.0, -1.0], "per": "projected area"}}],
    "patterns": [{"id": "P1", "name": "Limit", "loads": ["L1"]}, {"id": "P2", "name": "Gust", "loads": ["L2"]}], "cases": [{"id": "K1", "name": "Ultimate", "sum": [{"pattern": "P1", "factor": 1.5}, {"pattern": "P2", "factor": 0.5}]}],
    "materials": [{"id": "M1", "name": "Our tape", "E1_MPa": 140000.0, "E2_MPa": 9000.0, "G12_MPa": 5000.0, "nu12": 0.3, "G13_MPa": 4900.0, "G23_MPa": 3100.0, "density_kg_m3": 1580.0, "source": "Datasheet",
                   "strengths_MPa": {"F1t": 2000.0, "F1c": 1500.0, "F2t": 60.0, "F2c": 250.0, "F6": 90.0}},
                  {"id": "M2", "is": "core", "name": "Our foam", "modulus_mpa": 70.0, "shear_modulus_mpa": 27.0, "shear_strength_mpa": 1.1, "density_kg_m3": 75.0, "source": "Sheet"}],
    "fracture_energies": [{"material": "im7-8552", "fibre_tension_kj_m2": 90.0, "fibre_compression_kj_m2": 80.0, "matrix_mode_one_kj_m2": 0.3, "matrix_mode_two_kj_m2": 0.8}],
    "connections": [{"id": "B1", "is": "bonded", "name": "Doubler", "walls": ["W1", "W2"], "adhesive": {"thickness_mm": 0.2, "shear_modulus_mpa": 800.0, "poisson_ratio": 0.35}}],
    "probes": [{"id": "D1", "name": "Gauge", "wall": "W1", "at_mm": [50.0, 20.0, 0.0], "heights": [{"mm": 0.1}, {"of_thickness": 0.25}]}],
    "paths": [{"id": "T1", "name": "Across", "wall": "W1", "from_mm": [0.0, 1.0, 0.0], "to_mm": [100.0, 2.0, 0.0], "points": 11}],
    "pieces": [{"id": "C1", "name": "Pad", "wall": "W1", "edge": "E1", "within_mm": [[0.0, 0.0, 0.0], [10.0, 20.0, 1.0]]}], "refine": [{"id": "F1", "wall": "W1", "edge": "E3", "size_mm": 1.25}],
}
LABELS = {("regions", "name"), ("connections", "name"), ("probes", "name"), ("paths", "name"), ("pieces", "name"), ("connections", "is")}  # no number hangs on them; a connection is only ever "bonded"
NO_VALUE = {"id", "schema", "wall", "walls", "edge", "hole", "piece", "pattern", "material", "core"}  # names of other entries, tried by hand below


def leaves(value, path=()):
    if isinstance(value, dict):
        for key, held in value.items():
            yield from leaves(held, (*path, key))
    elif isinstance(value, list):
        for n, held in enumerate(value):
            yield from leaves(held, (*path, n))
    else:
        yield path


def changed(setup: dict, path: tuple, other=None) -> dict:
    made = copy.deepcopy(setup)
    at = made
    for key in path[:-1]:
        at = at[key]
    held = at[path[-1]]
    at[path[-1]] = other if other is not None else held * 2 + 7 if isinstance(held, (int, float)) else f"{held}x"
    return made


def words(setup: dict) -> list[tuple[str, str]]:
    return [(said.what, said.words) for said in prc.said_of(setup, offer("skin-panel-surface"))]


NAMED = [path for path in leaves(FULL) if [k for k in path if isinstance(k, str)][-1] not in NO_VALUE and path[:1] != ("schema",) and path[:3] != ("regions", 0, "zero_degrees") and "along" not in path
         and path[0] != "patterns" and path[-1] != "dataset" and (path[0], path[-1]) not in LABELS]


@pytest.mark.parametrize("path", NAMED, ids=lambda p: "-".join(str(k) for k in p))
def test_every_value_of_a_setup_is_on_the_card(path):
    assert words(changed(FULL, path)) != words(FULL)


@pytest.mark.parametrize("path, other", [
    (("regions", 0, "zero_degrees"), [0.0, 1.0, 0.0]), (("regions", 0, "walls"), ["W2"]), (("regions", 0, "plies", 0, "material"), "as4-8552"), (("supports", 0, "on"), [FAR]), (("supports", 1, "on"), [{"wall": "W1", "hole": "H2"}]),
    (("loads", 0, "on"), [EDGE]), (("loads", 2, "wall"), "W2"), (("loads", 3, "on"), ["W2"]), (("loads", 4, "on"), ["W2"]), (("loads", 4, "varies", 0, "along"), [0.0, 1.0, 0.0]), (("loads", 5, "acts", "along"), [0.0, 0.0, 1.0]),
    (("patterns", 0, "name"), "Proof"), (("patterns", 0, "loads"), ["L3"]), (("cases", 0, "sum", 0, "pattern"), "P2"), (("fracture_energies", 0, "material"), "as4-8552"), (("connections", 0, "walls"), ["W1", "W3"]),
    (("probes", 0, "wall"), "W2"), (("paths", 0, "wall"), "W2"), (("pieces", 0, "edge"), "E2"), (("refine", 0, "edge"), "E2")], ids=lambda v: "-".join(str(k) for k in v) if isinstance(v, tuple) else "")
def test_where_an_entry_stands_is_on_the_card(path, other):
    assert words(changed(FULL, path, other)) != words(FULL)


@pytest.mark.parametrize("key", [k for k, v in FULL.items() if isinstance(v, list) and k != "regions"])
def test_an_entry_taken_away_is_said(key):
    assert words({**FULL, key: FULL[key][:-1]}) != words(FULL)


def test_a_key_with_no_words_of_its_own_is_printed_by_its_name():
    held = copy.deepcopy(FULL)
    held["cure_degrees"] = 177.0
    held["loads"][0]["follows"] = "the wall"
    said = [w for _, w in words(held)]
    assert "cure: 177°" in said and any(w.endswith("follows: the wall") for w in said)


def proposed(raw: dict, sentence: str, setup: dict | None = None, name: str = "skin-panel-surface") -> dict:
    got = checked(raw, sentence, name, setup)
    assert got.steps, got.reasons
    return prc.of(offer(name, setup), got.steps)


def values(card: dict, part: str) -> dict[str, list[str]]:
    return {r["what"]: r["values"] for r in card[part]}


def panel() -> dict:
    return pp.change_part_setup(offer("skin-panel-surface").setup, pp.changes_of(checked(PANEL_PLAN, PANEL_ASK).steps))[0]


def test_a_load_and_a_support_left_on_from_before_stand_open():
    held = {**panel(), "loads": [*panel()["loads"], {"id": "L9", "is": "point force", "wall": "W1", "at_mm": [100.0, 40.0, 0.0], "force_N": [0.0, 0.0, -50.0]}]}
    card = proposed(plan(step("solve", "solve")), "solve", held)
    assert not card["changes"]
    assert values(card, "worked_at")["Loads"] == ["Force of 2000 N along x in total on the end at x = 200 mm (edge E2 of W1)", "force of 50 N along −z at (100, 40, 0) mm on W1"]
    assert values(card, "worked_at")["Supports"] == ["The end at x = 0 mm (edge E4 of W1): clamped"]


def test_a_plan_that_sets_the_part_up_says_each_value_it_sets_and_the_runs_own():
    card = proposed(PANEL_PLAN, PANEL_ASK)
    assert [c["what"] for c in card["changes"]] == ["Loads", "Supports", "Ply material", "Layup"]
    assert values(card, "worked_at")["Strength check"] == ["Maximum stress, chosen by the software"]
    assert "buckling" in values(card, "rest")["Left out"][0]


def test_a_material_no_layup_uses_is_said_not_to_be_used():
    held = {**panel(), "materials": [FULL["materials"][0]]}
    card = proposed(plan(step("solve", "solve")), "solve", held)
    rows = {**values(card, "worked_at"), **values(card, "rest")}
    assert rows["Ply material, not used by this run"][0].startswith("Our tape")


REPAIR = {"wall": "W2", "at_point_mm": [1.0, 2.0, 3.0], "damage_diameter_mm": 25.0, "kind": "flush", "cut_from": "side_a", "steps": 4, "cover": None, "adhesive_shear_strength_mpa": 30.0}
DAMAGE = {"damage": {"wall": "W1", "at_mm": [100.0, 40.0, 0.0], "diameter_mm": 20.0, "depth": {"plies": 5, "from": "side_a"}}, "patch": {"across_mm": 84.0, "steps": 4}, "repaired": True}
DESIGN = {"target_strength_ratio": 1.5, "material": "im7-8552", "dataset": "ncamp-rtd", "ply_thickness_mm": 0.18, "most_plies": 32, "angles_degrees": [0.0, 45.0], "regions": ["R1"]}


@pytest.mark.parametrize("run", [{"tool": "repair", "repair": REPAIR}, {"tool": "damage", "damage": DAMAGE}, {"tool": "design", "design": DESIGN},
                                 {"tool": "solve", "sweep": {"what": "total_thickness", "walls": ["W1"], "values": [1.0, 2.0]}}, {"tool": "solve", "sweep": {"what": "load", "load": "L1", "values": [1000.0, 2000.0]}}],
                         ids=["repair", "damage", "design", "thicknesses", "forces"])
def test_every_value_of_the_runs_own_request_stands_open(run):
    held = offer("skin-panel-surface", panel())
    key = next(k for k in run if k != "tool")
    was = prc.of(held, [run])
    for path in leaves(run[key]):
        if path[-1] in ("dataset", "what", "load", "regions") or path[0] == "regions" or path == ("repaired",):
            continue
        other = {"material": "as4-8552", "cover": 2}.get(path[-1])
        now = prc.of(held, [{**run, key: changed(run[key], path, other)}])
        assert now["worked_at"] != was["worked_at"], path


def test_a_damage_held_from_the_run_before_is_the_was_of_its_new_size_and_a_plain_solve_says_it_is_not_used():
    held = dataclasses.replace(offer("skin-panel-surface", panel()), damaged=DAMAGE)
    wider = {**DAMAGE, "damage": {**DAMAGE["damage"], "diameter_mm": 30.0}}
    assert prc.of(held, [{"tool": "damage", "damage": wider}])["changes"] == [{"what": "Damage", "now": "Diameter: 30 mm", "was": "Diameter: 20 mm"}]
    alone = prc.of(held, [{"tool": "damage", "damage": {**DAMAGE, "repaired": False}}])
    assert any("none" in (c["now"] or "").lower() and c["what"] == "Patch" for c in alone["changes"])
    plain = values(prc.of(held, [{"tool": "solve"}]), "worked_at")
    assert {"Damage, not used by this run", "Patch, not used by this run"} <= set(plain)


def test_a_buckling_solve_says_how_many_factors_and_a_plan_that_opens_the_coupon_page_has_no_card():
    held = offer("skin-panel-surface", panel())
    card = prc.of(held, [{"tool": "solve", "analysis": "buckling"}])
    assert values(card, "worked_at")["Analysis"] == ["The answer to the loads and the factors the part buckles at, the lowest 4"]
    assert "buckling" not in values(card, "rest")["Left out"][0]
    assert prc.of(held, [{"tool": "coupon"}]) is None
