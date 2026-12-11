"""A part of two walls bonded along a lap, stated as the joint the joint's page holds (ADR-0206 amendment 17): `joint_of` answers
the table a person would type for the same joint, the engine reads both as one joint, and what makes a model no joint worked by
hand is said."""

from __future__ import annotations

import copy

import pytest
from test_part_solve import needs_gmsh
from test_plate_step import Drawn

from anisotropy_engine.joint import joint_from_dict, joint_report
from anisotropy_fea import part_solve
from anisotropy_fea.part_as_joint import joint_of
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import check_part_setup

pytestmark = needs_gmsh

PLY = 0.18288  # mm, the library's cured ply of IM7/8552
LOWER, UPPER = [0, 90, 90, 0, 0, 90, 90, 0], [0, 45, -45, 90, 90, -45, 45, 0]  # from side A; both symmetric
T_LOWER, T_UPPER = len(LOWER) * PLY, len(UPPER) * PLY
LAYER = 0.2  # mm
GAP = (T_LOWER + T_UPPER) / 2 + LAYER
WIDTH, LAP = 25.0, 30.0
GLUE = {"name": "a film adhesive", "thickness_mm": LAYER, "shear_modulus_mpa": 800.0, "poisson_ratio": 0.35, "shear_strength_mpa": 30.0}
PULL = 2500.0  # N


def edge_at(mapped: dict, wall: str, at: float, axis: int = 0) -> dict:
    found = next(w for w in mapped["walls"] if w["id"] == wall)
    edge = min(found["edges"], key=lambda e: abs(e["centre_mm"][axis] - at) + abs(e["length_mm"] - (WIDTH if axis == 0 else 0)) * (axis == 0))
    return {"wall": wall, "edge": edge["id"]}


def region(ident: str, wall: str, angles: list[float], zero=(1, 0, 0)) -> dict:
    return {"id": ident, "walls": [wall], "zero_degrees": list(zero),
            "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": PLY} for a in angles]}


@pytest.fixture(scope="module")
def lap(tmp_path_factory):
    """Two strips 25 mm wide: the lower from x = 0 to 100, the upper from 70 to 170, so they lap over 30 mm."""
    drawing = Drawn(tmp_path_factory.mktemp("lap"))
    path = drawing.write(lambda occ: (occ.addRectangle(0, 0, 0, 100, WIDTH), occ.addRectangle(70, 0, GAP, 100, WIDTH)), "lap.step")
    return path, read_part_map(path)


def lap_setup(mapped: dict, force=(PULL, 0.0, 0.0), **more) -> dict:
    return {"schema": "anisotropy.part-setup.v1", "regions": [region("R1", "W1", LOWER), region("R2", "W2", UPPER)],
            "supports": [{"id": "S1", "holds": "clamped", "on": [edge_at(mapped, "W1", 0.0)]}],
            "loads": [{"id": "L1", "is": "edge force", "on": [edge_at(mapped, "W2", 170.0)], "force_N": list(force)}],
            "connections": [{"id": "J1", "is": "bonded", "walls": ["W1", "W2"], "adhesive": GLUE}], **more}


def typed(mapped: dict, setup: dict) -> dict:
    """The joint as a person types it on the joint's page: each laminate's modulus along the load as the setup's check gives it."""
    by = {r["id"]: r for r in check_part_setup(mapped, setup)["regions"]}
    return {"units": "mm-MPa",
            "adherends": {"load_in": {"modulus": float(f"{by['R2']['Ex_MPa']:.12g}")}, "load_out": {"modulus": float(f"{by['R1']['Ex_MPa']:.12g}")}},
            "steps": [{"length": LAP, "load_in_thickness": float(f"{T_UPPER:.12g}"), "load_out_thickness": float(f"{T_LOWER:.12g}")}],
            "adhesives": [{"name": "a film adhesive", "shear_modulus": 800.0, "thickness": LAYER, "shear_strength": 30.0}],
            "applied": {"load": PULL / WIDTH}}


def test_a_lap_of_two_strips_is_the_joint_a_person_types_and_the_engine_reads_both_as_one(lap):
    _, mapped = lap
    setup = lap_setup(mapped)
    found = joint_of(mapped, setup)
    assert found.reasons == ()
    assert found.values == typed(mapped, setup)
    assert joint_report(joint_from_dict(found.values)) == joint_report(joint_from_dict(typed(mapped, setup)))
    assert any("Poisson's ratio" in words for words in found.left_out) and any("bending" in words for words in found.left_out)


def test_a_push_is_a_load_below_zero_and_plies_stated_from_another_direction_are_the_same_joint(lap):
    _, mapped = lap
    pushed = joint_of(mapped, lap_setup(mapped, force=(-PULL, 0.0, 0.0)))
    assert pushed.values["applied"]["load"] == -PULL / WIDTH
    turned = lap_setup(mapped)
    turned["regions"] = [region("R1", "W1", [90, 0, 0, 90, 90, 0, 0, 90], zero=(0, 1, 0)),
                         region("R2", "W2", [90, -45, 45, 0, 0, 45, -45, 90], zero=(0, 1, 0))]
    same = joint_of(mapped, turned).values
    plain = joint_of(mapped, lap_setup(mapped)).values
    for key in ("load_in", "load_out"):
        assert same["adherends"][key]["modulus"] == pytest.approx(plain["adherends"][key]["modulus"], rel=1e-9)
    assert same["steps"] == plain["steps"]


def test_a_lap_drawn_along_another_axis_and_standing_is_the_same_joint(tmp_path):
    """The same two strips drawn along y."""
    path = Drawn(tmp_path).write(lambda occ: (occ.addRectangle(0, 0, 0, WIDTH, 100), occ.addRectangle(0, 70, GAP, WIDTH, 100)), "along-y.step")
    mapped = read_part_map(path)
    setup = lap_setup(mapped)
    setup["regions"] = [region("R1", "W1", LOWER, zero=(0, 1, 0)), region("R2", "W2", UPPER, zero=(0, 1, 0))]
    setup["supports"][0]["on"] = [edge_at(mapped, "W1", 0.0, axis=1)]
    setup["loads"][0].update(on=[edge_at(mapped, "W2", 170.0, axis=1)], force_N=[0.0, PULL, 0.0])
    found = joint_of(mapped, setup)
    assert found.reasons == ()
    assert found.values["steps"] == [{"length": LAP, "load_in_thickness": pytest.approx(T_UPPER), "load_out_thickness": pytest.approx(T_LOWER)}]
    assert found.values["applied"] == {"load": PULL / WIDTH}


@pytest.mark.parametrize("change, says", [
    (lambda s, m: s["loads"][0].update(force_N=[PULL, 0.0, 5.0]), "across the joint or out of its plane"),
    (lambda s, m: s["loads"][0].update(on=[edge_at(m, "W1", 100.0)]), "not one force on a whole edge of W2"),
    (lambda s, m: s["loads"].append({"id": "L2", "is": "pressure", "on": ["W1"], "pushes_on": "side_a", "pressure_kPa": 1.0}), "not one force"),
    (lambda s, m: s["supports"][0].update(on=[edge_at(m, "W1", 100.0)]), "away from its far end"),
    (lambda s, m: s["supports"][0].update(holds="held", freedoms=["z"]), "No support holds W1's far end"),
    (lambda s, m: s["supports"][0].update(moves_mm=[0.1, 0.0, 0.0]), "moved by a stated amount"),
    (lambda s, m: s.update(analysis="buckling"), "not the static one"),
])
def test_what_makes_a_model_no_joint_worked_by_hand_is_said(lap, change, says):
    _, mapped = lap
    setup = lap_setup(mapped)
    change(setup, mapped)
    found = joint_of(mapped, setup)
    assert found.values is None
    assert any(says in reason for reason in found.reasons), found.reasons


def test_walls_of_two_widths_a_doubler_and_one_wall_are_no_joint(tmp_path):
    drawing = Drawn(tmp_path)
    narrow = drawing.write(lambda occ: (occ.addRectangle(0, 0, 0, 100, WIDTH), occ.addRectangle(70, 5, GAP, 100, WIDTH - 10)), "narrow.step")
    mapped = read_part_map(narrow)
    setup = lap_setup(mapped)
    setup["loads"][0]["on"] = [min(({"wall": "W2", "edge": e["id"]} for e in mapped["walls"][1]["edges"]),
                                   key=lambda entry: -next(e for e in mapped["walls"][1]["edges"] if e["id"] == entry["edge"])["centre_mm"][0])]
    found = joint_of(mapped, setup)
    assert found.values is None and any("not of one width" in reason for reason in found.reasons)
    one = read_part_map(drawing.write(lambda occ: occ.addRectangle(0, 0, 0, 100, WIDTH), "one.step"))
    alone = {"schema": "anisotropy.part-setup.v1", "regions": [region("R1", "W1", LOWER)],
             "supports": [{"id": "S1", "holds": "clamped", "on": [edge_at(one, "W1", 0.0)]}],
             "loads": [{"id": "L1", "is": "edge force", "on": [edge_at(one, "W1", 100.0)], "force_N": [PULL, 0.0, 0.0]}]}
    assert "two walls bonded to each other once" in joint_of(one, alone).reasons[0]
    rigid = read_part_map(drawing.write(lambda occ: (occ.addRectangle(0, 0, 0, 100, WIDTH), occ.addRectangle(70, 0, GAP - LAYER, 100, WIDTH)),
                                        "rigid.step"))
    bonded = lap_setup(rigid)
    del bonded["connections"][0]["adhesive"]
    assert "no adhesive" in joint_of(rigid, bonded).reasons[0]


def test_the_parts_own_solve_finds_the_layers_largest_shear_where_the_hand_calculation_does_and_near_it(lap):
    """The physics, which equal tables cannot show (a wrong side, width or unit would pass there). The hand calculation leaves the
    bending out; with the lower strip's sides held from moving out of its plane the part's own solve bends little, and its layer's
    largest shear is at the same end of the lap, the held strip's tip, within a tenth of the hand calculation's (7 % measured)."""
    path, mapped = lap
    setup = lap_setup(mapped)
    sides = [{"wall": "W1", "edge": e["id"]} for e in mapped["walls"][0]["edges"] if abs(e["length_mm"] - 100.0) < 1e-6]
    setup["supports"].append({"id": "S2", "holds": "held", "freedoms": ["z"], "on": sides})
    found = joint_of(mapped, setup)
    assert found.reasons == () and any("S2" in words for words in found.left_out)
    by_hand = joint_report(joint_from_dict(found.values))["adhesives"][0]["at_load"]
    solved = part_solve.solve(path, mapped, copy.deepcopy(setup), element_size_mm=1.0)
    layer = solved.answer["connections"][0]["layer"]
    assert by_hand["peak_shear"]["end"] == "start" and by_hand["peak_shear"]["x"] == 0.0  # x = 0 is the held strip's tip
    assert layer["largest_shear"]["at_mm"][0] == pytest.approx(100.0) and layer["largest_shear"]["peak_known"]
    assert layer["largest_shear"]["mpa"] == pytest.approx(by_hand["peak_shear"]["value"], rel=0.1)


def test_the_setups_check_answers_a_ready_setup_that_bonds_walls_with_the_joint_beside_the_plate(lap, tmp_path):
    """`studio_tool.py part-setup`: a ready setup with a bond holds `joint`, the table or the reasons; one with none holds no such key."""
    import json
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import studio_tool

    _, mapped = lap
    request = tmp_path / "request.json"
    request.write_text(json.dumps({"part_map": mapped, "setup": lap_setup(mapped)}), encoding="utf-8")
    assert studio_tool.part_setup_check(request, tmp_path / "out") == "ready"
    answer = json.loads((tmp_path / "out" / "part-setup.json").read_text(encoding="utf-8"))
    assert answer["plate"]["is"] is False
    assert answer["joint"]["is"] is True and answer["joint"]["values"] == joint_of(mapped, lap_setup(mapped)).values
    pushed = lap_setup(mapped, force=(PULL, 10.0, 0.0))
    request.write_text(json.dumps({"part_map": mapped, "setup": pushed}), encoding="utf-8")
    studio_tool.part_setup_check(request, tmp_path / "out2")
    answer = json.loads((tmp_path / "out2" / "part-setup.json").read_text(encoding="utf-8"))
    assert answer["joint"]["is"] is False and "across the joint" in answer["joint"]["reasons"][0]


def test_the_librarys_single_lap_joint_drawn_at_its_own_gap_then_at_the_gap_its_bond_asks_for_is_a_ready_joint(tmp_path):
    """The joint stated in words (ADR-0206 amendment 26): the design is drawn before any layup is known, at its own gap; the setup's
    check then says how far apart the sheets lie bonded; drawn again at that gap with the setup carried over, the setup is ready and
    reads as the joint worked by hand."""
    import base64
    import json
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    from studio_tool import part_resize

    from anisotropy_fea.part_recipe import draw_recipe, read_recipe

    recipe = json.loads((Path(__file__).parents[2] / "library" / "designs" / "single-lap-joint.json").read_text(encoding="utf-8"))["recipe"]
    first = draw_recipe(read_recipe(recipe), tmp_path / "lap.step")
    mapped = first.part_map
    lower, upper = (wall["id"] for wall in sorted(mapped["walls"], key=lambda wall: wall["centre_mm"][2]))
    far = {wall["id"]: max(wall["edges"], key=lambda e: e["centre_mm"][1]) for wall in mapped["walls"]}
    near = {wall["id"]: min(wall["edges"], key=lambda e: e["centre_mm"][1]) for wall in mapped["walls"]}
    setup = {"schema": "anisotropy.part-setup.v1", "regions": [region("R1", lower, LOWER, zero=(0, 1, 0)), region("R2", upper, UPPER, zero=(0, 1, 0))],
             "supports": [{"id": "S1", "holds": "clamped", "on": [{"wall": lower, "edge": near[lower]["id"]}]}],
             "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": upper, "edge": far[upper]["id"]}], "force_N": [0.0, PULL, 0.0]}],
             "connections": [{"id": "J1", "is": "bonded", "walls": [lower, upper], "adhesive": GLUE}]}
    checked = check_part_setup(mapped, setup)
    bond = checked["connections"][0]
    assert checked["state"] != "ready" and bond["gap_mm"] == pytest.approx(2.2) and bond["bonded_gap_mm"] == pytest.approx(GAP)

    request = tmp_path / "request.json"
    request.write_text(json.dumps({"description": recipe, "sizes": {"bond_gap_mm": round(2.2 + bond["bonded_gap_mm"] - bond["gap_mm"], 6)},
                                   "setup": setup}), encoding="utf-8")
    assert part_resize(request, tmp_path / "out") == "drawn"
    again = json.loads((tmp_path / "out" / "part-resized.json").read_text(encoding="utf-8"))
    assert again["not_found"] == [] and len(base64.b64decode(again["file_base64"])) > 1000
    ready = check_part_setup(again["map"], again["setup"])
    assert ready["state"] == "ready", ready["problems"]
    found = joint_of(again["map"], again["setup"])
    assert found.reasons == () and found.values["steps"][0]["length"] == pytest.approx(12.5)
    assert found.values["applied"]["load"] == pytest.approx(PULL / 25.0) and found.values["adhesives"][0]["thickness"] == LAYER
