"""A part's plies followed to failure as its loads rise (F7a, ADR-0205): the setup's `"analysis": "progressive"`.

A strip pulled or pressed and free to narrow is in one state everywhere, so in the part flow too its plies fail as laminate theory's
ply discount says (`test_facet_damage.ply_discount`): the same factors, the same plies counted from side A, the same modes. A plate
with a hole fails first at the hole's edge and carries more than its first failure. The check takes the setup and names what it
cannot."""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest
from test_facet_damage import ply_discount
from test_facet_softening import laminate_by_hand
from test_plate_step import Drawn
from test_part_probes import CROSS_PLY, LENGTH, MATERIAL, PLY_MM, WIDTH, edge_at
from test_part_wall_stresses import PULL, free_to_narrow, strip  # noqa: F401 (the strip fixture)

from anisotropy_engine.library import library_material
from anisotropy_fea import facet_softening, part_damage, part_map, part_settle, part_setup, part_solve
from anisotropy_fea.part_job import headline
from anisotropy_fea.part_setup import PartSetupRefused, check_part_setup
from anisotropy_fea.part_standing import standing_of

def softening(mapped: dict, **more) -> dict:
    """The strip free to narrow as a whole part: its edge at y = 0 on rollers along y, in place of the symmetry plane a crack band is
    not answered on (ADR-0205 amendment 9). Its layup is the same about its middle, so nothing turns that edge and the state is one."""
    made = free_to_narrow(mapped, analysis="progressive", **more)
    made["supports"][1] = {"id": "S2", "on": made["supports"][1]["on"], "holds": "held", "freedoms": ["y"]}
    return made


PAGE = Path(__file__).resolve().parents[2] / "tests/fixtures/part-page/skin-panel-surface.json"


@pytest.mark.parametrize(("sign", "size"), [(1.0, 5.0), (-1.0, 5.0), (1.0, 2.5), (1.0, 10.0)])
def test_a_strip_free_to_narrow_fails_ply_by_ply_as_laminate_theory_says_on_any_mesh(strip, sign, size):  # noqa: F811
    path, mapped = strip
    made = free_to_narrow(mapped, analysis="progressive")
    made["loads"][0]["force_N"] = [sign * PULL, 0.0, 0.0]
    solved = part_solve.solve(path, mapped, made, element_size_mm=size)
    found = solved.answer["progressive"]
    lamina = library_material(MATERIAL).lamina
    expected = ply_discount(list(reversed(CROSS_PLY)), sign * PULL / WIDTH * 1e3, lamina, PLY_MM * 1e-3)
    factors = sorted({round(f, 6) for f, _, _ in expected})
    assert found["first_failure_factor"] == pytest.approx(factors[0], rel=1e-5)
    assert found["ultimate_factor"] == pytest.approx(factors[-1], rel=1e-5) and found["stopped"] == "collapse"
    ours = sorted((e["factor"], e["ply"], e["mode"]) for e in found["events"])
    theirs = sorted((f, len(CROSS_PLY) - k, mode) for f, k, mode in expected)  # bottom first counted from side A
    assert [(ply, mode) for _, ply, mode in ours] == [(ply, mode) for _, ply, mode in theirs]
    assert all(e["elements"] == solved.answer["mesh"]["elements"] for e in found["events"])
    assert solved.answer["analysis"] == "progressive" and "The first ply fails at" in found["says"]
    assert found["law"] == "ply discount"  # the default
    assert found["ultimate_settled"] is True and "does not depend on the mesh" in found["says"]  # every failure took the whole wall
    ultimate = next(c for c in solved.answer["checks"] if c["name"] == "ultimate load")
    assert ultimate["passed"] is (found["ultimate_factor"] > 1)


def test_the_check_names_what_a_progressive_analysis_needs(strip):  # noqa: F811
    _, mapped = strip
    made = free_to_narrow(mapped, analysis="progressive")
    assert not check_part_setup(mapped, made)["problems"]
    no_load = copy.deepcopy(made) | {"loads": []}
    says = {p["where"]: p["says"] for p in check_part_setup(mapped, no_load)["problems"]}
    assert "state at least one load, or moves_mm on a support" in says["loads"]
    moved = copy.deepcopy(made)
    moved["supports"][0]["moves_mm"] = [0.1, 0.0, 0.0]
    says = {p["where"]: p["says"] for p in check_part_setup(mapped, moved)["problems"]}
    assert "not both together" in says["loads"]  # the loads are raised, or the moves
    says = {p["where"]: p["says"] for p in check_part_setup(mapped, moved | {"loads": []})["problems"]}
    assert "softened by their fracture energies" in says["S1"] and "crack band" in says["S1"]  # a pull needs the crack band
    moved["supports"][1] = softening(mapped)["supports"][1]
    assert not check_part_setup(mapped, moved | {"loads": [], "law": "crack band"})["problems"]
    with_modes = copy.deepcopy(made) | {"modes": 3}
    with pytest.raises(part_solve.PartSolveRefused):
        part_solve.read_setup(mapped, with_modes)


def test_the_standing_reads_the_ultimate_load(strip):  # noqa: F811
    path, mapped = strip
    made = free_to_narrow(mapped, analysis="progressive")
    solved = part_solve.solve(path, mapped, made, element_size_mm=5.0)
    standing = standing_of(solved.answer, mapped, made)
    names = {c["name"]: c["verdict"] for c in standing["checks"]}
    assert names["ultimate load"] == "pass"
    assert "ultimate load at" in standing["opening"]


def test_a_panel_with_holes_fails_first_at_the_big_holes_edge_and_says_when_it_stops_short(tmp_path, monkeypatch):
    from part_library import LIBRARY
    from test_part_map import written
    from test_plate_step import Drawn

    from anisotropy_fea import facet_damage
    from anisotropy_fea.mesher import gmsh_available

    if gmsh_available() is None:
        pytest.skip("Gmsh is needed")
    monkeypatch.setattr(facet_damage, "MOST_SOLVES", 12)  # the whole path takes about 190 solves (ADR-0205's evidence)
    page = json.loads(PAGE.read_text(encoding="utf-8"))
    path = written(Drawn(tmp_path), next(p for p in LIBRARY if p.name == "skin-panel-surface"))
    made = copy.deepcopy(page["setup"]) | {"analysis": "progressive"}
    solved = part_solve.solve(path, page["read"]["map"], made, element_size_mm=8.0)
    found = solved.answer["progressive"]
    first = found["events"][0]
    assert first["mode"] == "matrix tension" and first["angle_degrees"] == 90.0
    assert math.hypot(first["at_mm"][0] - 150.0, first["at_mm"][1] - 40.0) < 8.0 + 3.0  # at the 16 mm hole's edge
    ratio = solved.answer["walls"][0]["lowest_strength_ratio"]  # the static answer's first failure, by the setup's own criterion
    assert 0.5 * ratio < found["first_failure_factor"] < 2.0 * ratio
    factors = [point["factor"] for point in found["curve"]]
    assert factors == sorted(factors) and found["solves"] == 12
    assert found["stopped"] == "solves" and found["ultimate_factor"] is None and "at least" in found["says"]
    check = next(c for c in solved.answer["checks"] if c["name"] == "ultimate load")
    assert check["passed"] is False and "at least" in check["says"] and found["ultimate_settled"] is False


def test_an_ultimate_load_that_gathered_into_some_elements_is_said_not_settled():
    from anisotropy_fea.part_damage import progressive_words, ultimate_check

    check = ultimate_check(2.5, "collapse", settled=False, first=1.2)
    assert check["passed"] is True and check["settled"] is False and "not settled" in check["says"]
    assert ultimate_check(2.5, "collapse", settled=True, first=1.2)["settled"] is True
    events = [{"factor": 1.2, "walls": ["W1"], "ply": 2, "angle_degrees": 90.0, "mode": "matrix tension"}]
    said = progressive_words(1.2, 2.5, "collapse", events, settled=False)
    assert "not settled" in said and "The first ply failure, 1.2 times the loads, is the number to use." in said


def plate_cut(tmp_path, shape: str, moved: bool, radius: float = 5.0) -> tuple:
    """A made-up 60 by 40 mm ply with a hole of `radius` mm, or a half-round notch in each long edge, alike both ways, held at its left edge: (its file, its map, its setup)."""
    at = [0] if shape == "hole" else [-20, 20]
    path = Drawn(tmp_path).write(lambda occ: occ.cut([(2, occ.addRectangle(-30, -20, 0, 60, 40))], [(2, occ.addDisk(0, y, 0, radius, radius)) for y in at]))
    mapped = part_map.read_part_map(path)
    ends = [[{"wall": "W1", "edge": edge_at(mapped, x)["id"]}] for x in (-30.0, 30.0)]
    strengths = {"F1t": 1000, "F1c": 9000, "F2t": 9000, "F2c": 9000, "F6": 9000}
    made = {"schema": "anisotropy.part-setup.v1", "analysis": "progressive", "law": "crack band",
            "materials": [{"id": "M1", "name": "alike both ways", "E1_MPa": 70000, "E2_MPa": 70000, "G12_MPa": 26923, "nu12": 0.3, "strengths_MPa": strengths}],
            "fracture_energies": [{"material": "M1", "fibre_tension_kj_m2": 71.4, "fibre_compression_kj_m2": 71.4, "matrix_mode_one_kj_m2": 1000,
                                   "matrix_mode_two_kj_m2": 1000}],
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0], "plies": [{"material": "M1", "angle_degrees": 0, "thickness_mm": 0.15}]}],
            "supports": [{"id": "S1", "on": ends[0], "holds": "held", "freedoms": ["x", "z", "ry"]}], "loads": []}
    if moved:
        made["supports"].append({"id": "S2", "on": ends[1], "holds": "held", "freedoms": ["x", "z", "ry"], "moves_mm": [1.0, 0.0, 0.0]})
    else:
        made["loads"] = [{"id": "L1", "is": "edge force", "on": ends[1], "force_N": [600.0, 0.0, 0.0]}]
    return path, mapped, made


@pytest.mark.parametrize(("shape", "moved"), [("hole", True), ("notch", False)])
def test_a_breaking_load_whose_break_starts_at_one_place_says_it_may_read_high_and_never_that_it_settled(tmp_path, shape, moved):
    """ADR-0205 amendment 10: every mesh reads such a load high alike, so three that agree settle nothing. The words are in the
    answer, its check, its headline and its standing, whichever of them a page, a report or an outside agent reads."""
    path, mapped, made = plate_cut(tmp_path, shape, moved)
    answer = part_settle.settle(path, mapped, made, element_size_mm=2.0).answer
    found = answer["progressive"]
    check = next(c for c in answer["checks"] if c["name"] == "ultimate load")
    standing = standing_of(answer, mapped, made)
    assert found["break_starts_at_one_place"] and found["may_read_high_measured_percent"] == 70 and not found["ultimate_settled"] and not check["settled"]
    assert not found["mesh_settled"] and not found.get("meshes_settled") and check.get("left") is None
    for said in (found["says"], check["says"], headline(answer), standing["opening"]):
        assert "may read high, by about 70 % on one plate checked and maybe more on others" in said and "had settled" not in said and "does not hang on the mesh" not in said, said
    assert next(c for c in standing["checks"] if c["name"] == "ultimate load")["verdict"] == "warn"


def test_a_pressed_laminate_breaks_at_the_load_its_plies_split_along_the_fibres_at(tmp_path):
    """ADR-0205 amendment 13: a made-up [0/90/90/0] plate, 60 by 40 mm with a 24 mm hole, pressed. Its plies split along the load from the
    hole's side, and the strip behind the hole carries no more. An independent calculation with the split as a line that slides gives 100.6
    MPa. Rings of elements round the hole lie across the split's path and read 102 to 119."""
    path, mapped, made = plate_cut(tmp_path, "hole", False, radius=12.0)
    made["materials"][0].update(E1_MPa=140000, E2_MPa=9000, G12_MPa=5000, strengths_MPa={"F1t": 2000, "F1c": 1200, "F2t": 60, "F2c": 200, "F6": 90})
    made["fracture_energies"][0].update(fibre_tension_kj_m2=80, fibre_compression_kj_m2=60, matrix_mode_one_kj_m2=0.3, matrix_mode_two_kj_m2=1.0)
    made["regions"][0]["plies"] = [{"material": "M1", "angle_degrees": a, "thickness_mm": 0.15} for a in (0, 90, 90, 0)]
    made["loads"][0]["force_N"] = [-2400.0, 0.0, 0.0]  # 100 MPa on the whole section
    found = part_solve.solve(path, mapped, made, element_size_mm=1.2).answer["progressive"]
    assert found["stopped"] == "gave way" and 0.87 * 100.6 < 100 * found["ultimate_factor"] < 1.03 * 100.6
    assert found["elements_along_fibres"] and found["not_along_fibres_because"] is None and found["may_read_high_measured_percent"] == 5
    assert {e["mode"] for e in found["events"]} == {"fibre compression", "matrix compression"}  # and no mode that never began is listed


def test_a_plate_read_at_the_load_its_first_ply_breaks_at_is_not_said_to_have_settled(tmp_path):
    """Brittle fibres beside a hole: the load falls from the first break on, so the part is read at the curve's first point, before which no
    mode began. The break starts beside the hole all the same, and the answer says so."""
    path, mapped, made = plate_cut(tmp_path, "hole", False, radius=8.0)
    made["materials"][0].update(E1_MPa=140000, E2_MPa=9000, G12_MPa=5000, strengths_MPa={"F1t": 2000, "F1c": 1200, "F2t": 9000, "F2c": 9000, "F6": 9000})
    made["fracture_energies"][0].update(fibre_tension_kj_m2=5, fibre_compression_kj_m2=5, matrix_mode_one_kj_m2=100, matrix_mode_two_kj_m2=100)
    made["regions"][0]["plies"] = [{"material": "M1", "angle_degrees": a, "thickness_mm": 0.15} for a in (0, 90, 90, 0)]
    made["loads"][0]["force_N"] = [-2400.0, 0.0, 0.0]
    answer = part_solve.solve(path, mapped, made, element_size_mm=2.0).answer
    found, check = answer["progressive"], next(c for c in answer["checks"] if c["name"] == "ultimate load")
    assert found["curve"][0]["factor"] == pytest.approx(found["ultimate_factor"], rel=1e-6)
    assert found["break_starts_at_one_place"] and found["may_read_high_measured_percent"] == 70
    assert not found["ultimate_settled"] and not check["settled"] and "does not hang on the mesh" not in found["says"] + check["says"]


def test_three_meshes_that_agree_settle_nothing_where_the_break_starts_at_one_place():
    three = [{"size_mm": s, "largest_force_n": f, "at_move_mm": 0.5, "softens": True, "rows": 1, "elements": 1, "seconds": 1.0, "first_fibre_force_n": None}
             for s, f in ((2.0, 3055.7), (1.35, 3069.1), (0.9, 3069.3))]
    judged = part_settle.judged_pull(three)
    even, uneven = (part_settle.pull_study(three, judged, three, {"break_starts_at_one_place": h}, {"walls": []}, {}, 1.0) for h in (False, True))
    assert even["settled"] and "had settled" in even["says"]
    assert not uneven["settled"] and uneven["left"] is None and "settled" not in uneven["quantities"][0]
    assert "had settled" not in uneven["says"] and "does not show how far they are from the right force" in uneven["says"]


def test_a_crack_band_whose_matrix_cracks_gather_says_its_coarse_teeth_may_read_high_whatever_the_mesh():
    """ADR-0205 amendment 1: a matrix crack followed in coarse teeth may read the ultimate load high, so a mesh that settles does not
    make the answer settled."""
    from anisotropy_fea.part_damage import crack_band_words, ultimate_check

    events = [{"factor": 1.2, "walls": ["W1"], "ply": 2, "angle_degrees": 90.0, "mode": "matrix tension"}]
    said = crack_band_words(1.1, 2.5, "gave way", events, True, None, coarse=True)
    assert "may read the ultimate load high by a few per cent (3 % on the one panel measured)" in said and "not settled" in said
    assert "may read" not in crack_band_words(1.1, 2.5, "gave way", events, True, None)
    check = ultimate_check(2.5, "gave way", settled=False, first=1.1, law="crack band", high_percent=3)
    assert "not settled" in check["says"] and "may read it high by a few per cent" in check["says"] and "not a limit" in check["says"] and "elements of at most" not in check["says"]


@pytest.mark.parametrize("size", [5.0, 2.5])
def test_with_fracture_energies_the_strip_softens_its_plies_and_carries_what_the_ply_discount_says(strip, size):  # noqa: F811
    """In one state everywhere a crack band and a ply discount start every mode at the same load; the strip gives way at the ply
    discount's last failure to within the bisection's half per cent. The published energies are used and named."""
    path, mapped = strip
    made = softening(mapped, law="crack band")
    solved = part_solve.solve(path, mapped, made, element_size_mm=size)
    found = solved.answer["progressive"]
    lamina = library_material(MATERIAL).lamina
    expected = ply_discount(list(reversed(CROSS_PLY)), PULL / WIDTH * 1e3, lamina, PLY_MM * 1e-3)
    factors = sorted({round(f, 6) for f, _, _ in expected})
    assert found["law"] == "crack band" and found["stopped"] == "gave way"
    assert found["first_failure_factor"] == pytest.approx(factors[0], rel=1e-4)
    assert found["ultimate_factor"] == pytest.approx(factors[-1], rel=0.006)
    assert [e["material"] for e in found["fracture_energies"]] == [MATERIAL]
    assert "Camanho" in found["fracture_energies"][0]["from"]
    assert "crack band" in found["says"]


@pytest.mark.parametrize("pulled", [False, True])
@pytest.mark.parametrize(("cut", "named"), [
    ({"holds": "symmetry", "normal": "y"}, "S2 is a symmetry plane"),
    ({"holds": "symmetry", "normal": "x"}, "S2 is a symmetry plane"),
    ({"holds": "held", "freedoms": ["rz", "y", "rx"]}, "S2 holds its edges in y, rx and rz, as a symmetry plane does"),
])
def test_a_crack_band_is_not_answered_on_a_part_cut_at_a_symmetry_plane(strip, cut, named, pulled):  # noqa: F811
    """A break along the cut would take its energy twice, once in the part and once in its mirror image (ADR-0205 amendment 9). The
    check says so before any solve, whichever name the cut goes by, and the solve refuses it in the same words."""
    path, mapped = strip
    made = pulled_by_its_end(mapped) if pulled else softening(mapped, law="crack band")
    made["supports"][1] = {"id": "S2", "on": made["supports"][1]["on"]} | cut
    checked = check_part_setup(mapped, made)
    says = {p["where"]: p["says"] for p in checked["problems"]}
    assert checked["state"] != "ready" and list(says) == ["S2"]
    assert says["S2"].startswith(named) and "would read too strong" in says["S2"] and says["S2"].endswith("Model the whole part")
    with pytest.raises(part_solve.PartSolveRefused, match="would read too strong"):
        part_solve.solve(path, mapped, made, element_size_mm=10.0)


def test_other_answers_on_a_cut_part_stay_as_they_are(strip):  # noqa: F811
    """The ply discount uses no fracture energy, a static answer breaks nothing, and an edge held any other way is no cut."""
    _, mapped = strip
    assert not check_part_setup(mapped, free_to_narrow(mapped, analysis="progressive"))["problems"]
    assert not check_part_setup(mapped, free_to_narrow(mapped))["problems"]
    for freedoms in (["y"], ["y", "rx"], ["y", "z", "rx", "rz"]):
        made = softening(mapped, law="crack band")
        made["supports"][1]["freedoms"] = freedoms
        assert not check_part_setup(mapped, made)["problems"]


def test_the_check_reads_the_fracture_energies_a_setup_states(strip):  # noqa: F811
    _, mapped = strip
    stated = {"material": MATERIAL, "fibre_tension_kj_m2": 80.0, "fibre_compression_kj_m2": 100.0, "matrix_mode_one_kj_m2": 0.3,
              "matrix_mode_two_kj_m2": 0.8}
    made = softening(mapped, fracture_energies=[stated])
    assert not check_part_setup(mapped, made)["problems"]
    static = free_to_narrow(mapped, fracture_energies=[stated])
    with pytest.raises(PartSetupRefused, match="progressive failure analysis"):
        check_part_setup(mapped, static)
    with pytest.raises(PartSetupRefused, match="does not use them"):
        check_part_setup(mapped, made | {"law": "ply discount"})
    with pytest.raises(PartSetupRefused, match="progressive failure analysis's"):
        check_part_setup(mapped, free_to_narrow(mapped, law="crack band"))
    assert not check_part_setup(mapped, softening(mapped, law="crack band"))["problems"]
    other = softening(mapped, fracture_energies=[stated | {"material": "as4-3501-6"}])
    says = {p["where"]: p["says"] for p in check_part_setup(mapped, other)["problems"]}
    assert "which no ply is made of" in says["fracture_energies"]
    wrong = softening(mapped, fracture_energies=[stated | {"matrix_mode_one_kj_m2": 0.0}])
    with pytest.raises(PartSetupRefused, match="from 0.01 to 1000 kJ/m"):
        check_part_setup(mapped, wrong)


def test_the_energies_a_setup_states_are_the_ones_the_plies_soften_by(strip):  # noqa: F811
    path, mapped = strip
    stated = {"material": MATERIAL, "fibre_tension_kj_m2": 40.0, "fibre_compression_kj_m2": 50.0, "matrix_mode_one_kj_m2": 0.2,
              "matrix_mode_two_kj_m2": 0.6}
    made = softening(mapped, fracture_energies=[stated])
    found = part_solve.solve(path, mapped, made, element_size_mm=5.0).answer["progressive"]
    assert found["law"] == "crack band"
    assert found["fracture_energies"] == [stated | {"from": "stated in the setup"}]


def test_the_crack_band_asks_for_the_energies_of_a_material_without_published_ones(strip, monkeypatch):  # noqa: F811
    path, mapped = strip
    monkeypatch.setattr(part_damage, "PUBLISHED_ENERGIES", {})
    made = softening(mapped, law="crack band")
    with pytest.raises(part_solve.PartSolveRefused, match="none are known for"):
        part_solve.solve(path, mapped, made, element_size_mm=5.0)
    # the setup's check says so before any solve, so an agent can ask for them: under loads the ply discount is the other way
    assert not check_part_setup(mapped, made)["problems"]
    monkeypatch.setattr(part_setup, "PUBLISHED_ENERGIES", {})
    says = {p["where"]: p["says"] for p in check_part_setup(mapped, made)["problems"]}
    assert "none are known for im7-8552: state its four fracture energies" in says["fracture_energies"]
    assert says["fracture_energies"].endswith("or follow the plies by the ply discount, which needs none")
    says = {p["where"]: p["says"] for p in check_part_setup(mapped, pulled_by_its_end(mapped))["problems"]}
    assert says["fracture_energies"].endswith("matrix mode one and matrix mode two)")
    stated = pulled_by_its_end(mapped, fracture_energies=[{"material": "im7-8552", "fibre_tension_kj_m2": 80.0, "fibre_compression_kj_m2": 100.0,
                                                           "matrix_mode_one_kj_m2": 0.3, "matrix_mode_two_kj_m2": 0.8}])
    assert not check_part_setup(mapped, stated)["problems"]


def pulled_by_its_end(mapped: dict, move_mm: float = 4.0, **more) -> dict:
    """The strip free to narrow with no load on it, its end at x = LENGTH held along x and moved by `move_mm`: a coupon pulled by
    its grip, its plies softened by their fracture energies."""
    made = softening(mapped, law="crack band") | {"loads": []}
    made["supports"].append({"id": "S3", "on": [{"wall": "W1", "edge": edge_at(mapped, LENGTH)["id"]}], "holds": "held",
                             "freedoms": ["x"], "moves_mm": [move_mm, 0.0, 0.0]})
    return made | more


@pytest.mark.parametrize("size", [5.0, 10.0 / 3, 2.5])
def test_a_strip_pulled_by_a_moved_support_answers_its_curve_its_stiffness_and_its_largest_force_as_laminate_theory(strip, size):  # noqa: F811
    """Free to narrow, the strip is in one state all over, so laminate theory worked by hand gives the curve: the stiffness it
    starts at, the move and the force at which the 90 degree plies crack, and the largest force, where the 0 degree fibres break.
    The moved end shares a corner with the edge on rollers, listed before it: that node moves with the end. At 5 mm the elements are
    longer along the fibres than they can soften in (2 G E1 / X^2, 4.13 mm): they fail at once, at the same largest force, and the
    answer names the length they need."""
    path, mapped = strip
    solved = part_solve.solve(path, mapped, pulled_by_its_end(mapped), element_size_mm=size)
    found = solved.answer["progressive"]
    by_hand = laminate_by_hand(list(reversed(CROSS_PLY)), library_material(MATERIAL).lamina, PLY_MM * 1e-3)
    first, last = by_hand[0], by_hand[-1]  # (the strain along the strip, the force per width just before, the ply, the mode)
    assert first[3] == "matrix tension" and last[3] == "fibre tension"
    assert found["raised"] == "moves" and found["law"] == "crack band" and [m["support"] for m in found["moved"]] == ["S3"]
    pull = found["moved"][0]
    assert pull["along"] == [1.0, 0.0, 0.0] and pull["stated_move_mm"] == 4.0
    assert pull["start_stiffness_n_per_mm"] == pytest.approx(first[1] * WIDTH * 1e-3 / (first[0] * LENGTH), rel=1e-4)
    assert pull["first_failure"]["move_mm"] == pytest.approx(first[0] * LENGTH, rel=1e-4)
    assert pull["first_failure"]["force_n"] == pytest.approx(first[1] * WIDTH * 1e-3, rel=1e-4)
    assert pull["largest_force_n"] == pytest.approx(last[1] * WIDTH * 1e-3, rel=2e-3)
    assert pull["at_move_mm"] == pytest.approx(last[0] * LENGTH, rel=2e-3)
    assert found["ultimate_factor"] == pytest.approx(pull["at_move_mm"] / 4.0, rel=1e-5)
    curve, lamina = pull["curve"], library_material(MATERIAL).lamina
    if size == 5.0:
        snaps = 2 * found["fracture_energies"][0]["fibre_tension_kj_m2"] * 1e3 * lamina.E1 / lamina.strengths.F1t**2 * 1e3  # mm
        assert found["element_needed_mm"] == pytest.approx(snaps, rel=0.01) and found["ultimate_settled"] is False
        check = next(c for c in solved.answer["checks"] if c["name"] == "ultimate load")
        assert f"it needs elements of at most {snaps:.3g} mm" in check["says"]
        return
    # the curve starts at rest, rises to the largest force and is followed down to under half of it, its move turning back
    assert curve[0] == {"move_mm": 0.0, "force_n": 0.0}
    top = max(range(len(curve)), key=lambda i: curve[i]["force_n"])
    assert curve[top] == {"move_mm": pull["at_move_mm"], "force_n": pull["largest_force_n"]}
    assert curve[-1]["force_n"] < found["followed_down_to"] * pull["largest_force_n"] and curve[-1]["move_mm"] < pull["at_move_mm"]
    assert found["stopped"] == "gave way" and found["force_fell"] is True
    # the stages in their order: the 90 degree plies crack, then the largest force, where the 0 degree fibres begin to break
    assert [(s["what"], s["when"]) for s in found["stages"]][:3] == [
        ("matrix tension begins in the 90 degree plies", "before"), ("the largest force", "at"),
        ("fibre tension begins in the 0 degree plies", "at")]
    assert found["stages"][0]["move_mm"] == pytest.approx(first[0] * LENGTH, rel=1e-4)
    assert found["first_fibre_failure"]["when"] == "at" and found["first_fibre_failure"]["angle_degrees"] == 0.0
    cracks = [e for e in found["events"] if e["mode"] == "matrix tension" and e["when"] == "before"]
    assert {e["ply"] for e in cracks} == {k + 1 for k, a in enumerate(CROSS_PLY) if a == 90}
    assert all(e["elements"] == solved.answer["mesh"]["elements"] for e in cracks)  # every element, the strip in one state
    assert "starts at a stiffness of" in found["says"] and "The force is largest at" in found["says"] and "e+" not in found["says"]
    check = next(c for c in solved.answer["checks"] if c["name"] == "ultimate load")
    assert check["passed"] is True and "at a move of" in check["says"] and "within the 4 mm stated" in check["says"]
    assert "the part carries at most" in headline(solved.answer) and "times the loads" not in headline(solved.answer)
    standing = standing_of(solved.answer, mapped, pulled_by_its_end(mapped))
    assert "Pulled by S3" in standing["opening"] and "largest force" in standing["opening"]


GLASS = {"id": "M1", "name": "a made-up glass ply", "E1_MPa": 40000.0, "E2_MPa": 10000.0, "G12_MPa": 4000.0, "nu12": 0.26,
         "strengths_MPa": {"F1t": 1000.0, "F1c": 600.0, "F2t": 33.0, "F2c": 125.0, "F6": 60.0}}


def test_a_ply_whose_matrix_fails_while_it_is_squeezed_across_its_fibres_fails_at_once_and_not_in_thousands_of_steps(strip):  # noqa: F811
    """A cross-ply of a made-up glass ply (ADR-0205 amendment 7). Once the 90 degree plies have cracked, their fibres still hold
    the 0 degree plies from narrowing: the 0 degree plies reach matrix tension by their transverse stress while their strain across
    the fibres is a squeeze, with no shear, so the mode has no opening of its own to soften over. It fails at once: the strip then
    carries its 0 degree fibres' strength, in a few solves, where it took a step an element at loads of nothing."""
    path, mapped = strip
    made = pulled_by_its_end(mapped, move_mm=8.0, materials=[GLASS], fracture_energies=[
        {"material": "M1", "fibre_tension_kj_m2": 75.0, "fibre_compression_kj_m2": 50.0, "matrix_mode_one_kj_m2": 0.35, "matrix_mode_two_kj_m2": 0.9}])
    for ply in made["regions"][0]["plies"]:
        ply["material"] = "M1"
    solved = part_solve.solve(path, mapped, made, element_size_mm=5.0)
    found = solved.answer["progressive"]
    pull = found["moved"][0]
    stages = [(s["what"], s["when"]) for s in found["stages"]]
    assert stages[:4] == [("matrix tension begins in the 90 degree plies", "before"), ("matrix tension begins in the 0 degree plies", "before"),
                          ("the largest force", "at"), ("fibre tension begins in the 0 degree plies", "at")]
    zeros = sum(1 for a in CROSS_PLY if a == 0) * PLY_MM
    assert pull["largest_force_n"] == pytest.approx(1000.0 * zeros * WIDTH, rel=2e-3)  # the 0 degree fibres' strength, nothing else left
    assert pull["at_move_mm"] == pytest.approx(1000.0 / 40000.0 * LENGTH, rel=2e-3)
    assert found["solves"] < 40 and found["stopped"] == "gave way"
    curve = pull["curve"]
    top = max(range(len(curve)), key=lambda i: curve[i]["force_n"])
    rising = [point["move_mm"] for point in curve[:top + 1]]
    assert rising == sorted(rising)  # no step back toward nothing on the way up
    assert all(point["force_n"] >= pull["first_failure"]["force_n"] * (1 - 1e-9) for point in curve[1:top + 1])


def gripped_along_the_pull(mapped: dict, move_mm: float = 4.0, **more) -> dict:
    """The strip as a coupon in a test machine is often stated: each end held along the pull alone, so neither stops it narrowing,
    the end at x = LENGTH moved by `move_mm`. Nothing stops it sliding across the pull, lifting, or turning about the pull or
    about its width (ADR-0169 amendment 20)."""
    made = pulled_by_its_end(mapped, move_mm, **more)
    made["supports"] = [{"id": "S1", "on": [{"wall": "W1", "edge": edge_at(mapped, 0.0)["id"]}], "holds": "held", "freedoms": ["x"]},
                        made["supports"][-1] | {"id": "S2"}]
    return made


def test_a_strip_gripped_along_the_pull_alone_is_held_as_a_whole_and_answers_as_laminate_theory(strip):  # noqa: F811
    """Its supports leave the strip free to move as a whole four ways, and the moves push it in none: it is held there at the
    fewest points, which the answer says, and it carries what laminate theory worked by hand says, the same as the strip held on
    rollers along its lower edge, on three meshes."""
    path, mapped = strip
    made = gripped_along_the_pull(mapped)
    assert not check_part_setup(mapped, made)["problems"]
    solved = part_settle.settle(path, mapped, made, element_size_mm=5.0)
    found = solved.answer["progressive"]
    pull = found["moved"][0]
    by_hand = laminate_by_hand(list(reversed(CROSS_PLY)), library_material(MATERIAL).lamina, PLY_MM * 1e-3)
    first, last = by_hand[0], by_hand[-1]
    assert pull["start_stiffness_n_per_mm"] == pytest.approx(first[1] * WIDTH * 1e-3 / (first[0] * LENGTH), rel=1e-4)
    assert pull["first_failure"]["move_mm"] == pytest.approx(first[0] * LENGTH, rel=1e-4)
    assert pull["first_failure"]["force_n"] == pytest.approx(first[1] * WIDTH * 1e-3, rel=1e-4)
    assert pull["largest_force_n"] == pytest.approx(last[1] * WIDTH * 1e-3, rel=2e-3)
    assert pull["at_move_mm"] == pytest.approx(last[0] * LENGTH, rel=2e-3)
    assert found["ultimate_settled"] is True and len(found["meshes"]) == 3
    on_rollers = part_solve.solve(path, mapped, pulled_by_its_end(mapped), element_size_mm=5.0).answer["progressive"]["moved"][0]
    alone = part_solve.solve(path, mapped, made, element_size_mm=5.0).answer["progressive"]["moved"][0]
    for key in ("start_stiffness_n_per_mm", "largest_force_n", "at_move_mm"):
        assert alone[key] == pytest.approx(on_rollers[key], rel=1e-6)
    whole = next(c for c in solved.answer["checks"] if c["name"] == "held as a whole")
    assert whole["passed"] is True and len(whole["holds"]) == 4 and "its supports' moves do not push it" in whole["says"]
    assert sorted({h["along"] for h in whole["holds"]}) == ["y", "z"]  # never along the pull
    standing = standing_of(solved.answer, mapped, made)
    held = next(c for c in standing["checks"] if c["name"] == "held")
    assert held["verdict"] == "pass" and held["says"].startswith("the supports' moves do not push the part")
    assert "where its supports' moves do not push it" in standing["opening"]


def test_a_laminate_that_bends_away_once_its_plies_crack_is_not_said_to_be_in_two(strip):  # noqa: F811
    """[0/30/90/45], pulled with its ends free to turn: once its 45, 90 and 30 degree plies have cracked, its 0 degree fibres alone hold
    it, whole and off its middle, so it bends and is more than ten times softer. The run stops there, short of the end: the force is
    called the largest until there, never the most the part carries. Plies at 90 degrees alone, cracked, are in two."""
    path, mapped = strip
    made = gripped_along_the_pull(mapped)
    made["regions"][0]["plies"] = [{**made["regions"][0]["plies"][0], "angle_degrees": a} for a in (0, 30, 90, 45)]
    answer = part_settle.settle(path, mapped, made, element_size_mm=5.0).answer
    found = answer["progressive"]
    assert found["stopped"] == "bent" and not any("fibre" in event["mode"] for event in found["events"])
    assert "in two" not in found["says"].replace("It is not in two", "") and "held by plies still whole" in found["says"]
    check = next(c for c in answer["checks"] if c["name"] == "ultimate load")
    assert not check["passed"] and not check["settled"] and "at most" not in check["says"] and "the largest force was not reached" in check["says"]
    assert "meshes" not in check["says"] and "at most" not in headline(answer) and "short of the break" in headline(answer)
    made["regions"][0]["plies"] = [{**ply, "angle_degrees": 90} for ply in made["regions"][0]["plies"]]
    parted = part_solve.solve(path, mapped, made, element_size_mm=5.0).answer
    assert parted["progressive"]["stopped"] == "traced" and "in two" in parted["progressive"]["says"]


@pytest.mark.parametrize("angles", [(0,) + (90,) * 7, (0,) + (90,) * 15, (0, 0, 90, 90, 90, 90, 45, 45, 90, 90), (90, 90, 60, 60, 45, 45)])
def test_what_whole_plies_hold_across_their_fibres_counts_as_whole(strip, angles):  # noqa: F811
    """Plies beside the 0 degree one never crack, and bent with it they hold most of the strip's work across their fibres: with the
    fibres' own work alone these strips read under half whole, and were said to be in two."""
    path, mapped = strip
    made = gripped_along_the_pull(mapped, move_mm=6.0)
    made["regions"][0]["plies"] = [{**made["regions"][0]["plies"][0], "angle_degrees": a} for a in angles]
    found = part_solve.solve(path, mapped, made, element_size_mm=5.0).answer["progressive"]
    assert found["stopped"] == "bent" and not found["ultimate_settled"]


@pytest.mark.parametrize("angles", [(45, 45, -45, -45), (90, 45), (10,) * 4])
def test_a_strip_whose_every_ply_has_cracked_across_is_in_two(strip, angles):  # noqa: F811
    path, mapped = strip
    made = gripped_along_the_pull(mapped, move_mm=6.0)
    made["regions"][0]["plies"] = [{**made["regions"][0]["plies"][0], "angle_degrees": a} for a in angles]
    assert part_solve.solve(path, mapped, made, element_size_mm=5.0).answer["progressive"]["stopped"] == "traced"


def test_a_static_pull_gripped_along_the_pull_alone_reads_the_one_state_of_the_strip(strip):  # noqa: F811
    path, mapped = strip
    made = gripped_along_the_pull(mapped) | {"analysis": "static"}
    del made["law"]
    answer = part_solve.solve(path, mapped, made, element_size_mm=5.0).answer
    by_hand = laminate_by_hand(list(reversed(CROSS_PLY)), library_material(MATERIAL).lamina, PLY_MM * 1e-3)
    assert answer["walls"][0]["lowest_strength_ratio"] == pytest.approx(by_hand[0][0] * LENGTH / 4.0, rel=1e-4)
    assert any(c["name"] == "held as a whole" for c in answer["checks"])


def test_a_pull_the_part_can_follow_as_a_whole_or_one_a_load_pushes_where_it_is_free_is_still_refused(strip):  # noqa: F811
    """Moved at one end and held nowhere else, or moved alike at both ends, the strip goes with its supports unstrained: no force
    to answer, said in words. In a static solve, a force across the pull pushes the strip where its grips leave it free: it moves
    without bound, as before."""
    path, mapped = strip
    made = gripped_along_the_pull(mapped)
    alone = made | {"supports": [made["supports"][1]]}
    alike = made | {"supports": [made["supports"][0] | {"moves_mm": [4.0, 0.0, 0.0]}, made["supports"][1]]}
    for carried in (alone, alike, {k: v for k, v in alone.items() if k != "law"} | {"analysis": "static"}):
        with pytest.raises(part_solve.PartSolveRefused, match="follow the moves set on it as a whole, so the moves strain nothing"):
            part_solve.solve(path, mapped, carried, element_size_mm=5.0)
    long_edge = next(e for e in mapped["walls"][0]["edges"] if abs(e["centre_mm"][1]) < 1e-6)
    pushed = {k: v for k, v in made.items() if k != "law"} | {"analysis": "static", "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": long_edge["id"]}], "force_N": [0.0, 50.0, 0.0]}]}
    with pytest.raises(part_solve.PartSolveRefused, match="moves without bound"):
        part_solve.solve(path, mapped, pushed, element_size_mm=5.0)


def test_a_strip_pushed_by_grips_along_the_push_alone_swings_away_and_is_refused(strip):  # noqa: F811
    """The same grips with the end moved inward (ADR-0169 amendment 21): nothing stops the strip turning about its width, and a
    turn relieves the squeeze, so it carries no load, far below the load that crushes its plies. Refused in words when its plies
    are followed to failure, in a static solve, and whichever end is moved; and its buckling factor, which would be that of
    wherever the turn was stopped, is not found for a push or a pull. Held out of its plane at both ends as well, no turn is free
    and it is answered as before."""
    path, mapped = strip
    pushed = gripped_along_the_pull(mapped, move_mm=-4.0)
    static = {k: v for k, v in pushed.items() if k != "law"} | {"analysis": "static"}
    other_end = pushed | {"supports": [pushed["supports"][0] | {"moves_mm": [4.0, 0.0, 0.0]}, {k: v for k, v in pushed["supports"][1].items() if k != "moves_mm"}]}
    for made in (pushed, static, other_end):
        with pytest.raises(part_solve.PartSolveRefused, match="it swings away from the push and carries no load"):
            part_solve.solve(path, mapped, made, element_size_mm=5.0)
    for move in (-0.01, 0.01):
        buckled = {k: v for k, v in gripped_along_the_pull(mapped, move_mm=move).items() if k != "law"} | {"analysis": "buckling"}
        with pytest.raises(part_solve.PartSolveRefused, match="its buckling factor would be that of wherever the turn was stopped"):
            part_solve.solve(path, mapped, buckled, element_size_mm=5.0)
    held_out = pushed | {"supports": [support | {"freedoms": ["x", "z"]} for support in pushed["supports"]]}
    assert part_solve.solve(path, mapped, held_out, element_size_mm=5.0).answer["progressive"]["moved"][0]["largest_force_n"] > 0


def test_a_free_turn_the_held_freedoms_cannot_judge_is_judged_by_the_solved_supports_forces(strip):  # noqa: F811
    """Ends held along the pull and across it, nothing said of the plane's normal (ADR-0169 amendment 22): the strip is free to
    lift and to turn about its length and its width, and a turn about its length changes the ends' held width, which is not the
    moves' own strain. Our shell holds it, solves it and reads the turns' energy from its supports' forces. Pulled, the ends'
    forces hold it against every turn: a static solve and its plies followed to failure answer, the stiffness within a thousandth
    of the strip free to narrow (its ends cannot narrow), on the same mesh every time it is solved. Pushed, a turn releases
    energy and it is refused. The off-axis strip pulled between grips along the pull with one long edge held across it shears as
    it stretches, the edge's forces make a couple, and a turn about its length with a little about its width releases energy:
    refused, where the cross-ply strip so held stays and answers as the strip free to narrow. A solve on CalculiX's shell reads
    no such forces and refuses as before."""
    path, mapped = strip
    free = gripped_along_the_pull(mapped)
    both = free | {"supports": [support | {"freedoms": ["x", "y"]} for support in free["supports"]]}
    static = {k: v for k, v in both.items() if k != "law"} | {"analysis": "static"}
    pulled = part_solve.solve(path, mapped, both, element_size_mm=5.0)
    narrow = part_solve.solve(path, mapped, free, element_size_mm=5.0).answer["progressive"]["moved"][0]
    pull = pulled.answer["progressive"]["moved"][0]
    assert pull["start_stiffness_n_per_mm"] == pytest.approx(narrow["start_stiffness_n_per_mm"], rel=1e-3)
    assert pull["largest_force_n"] == pytest.approx(narrow["largest_force_n"], rel=0.02)
    whole = next(c for c in pulled.answer["checks"] if c["name"] == "held as a whole")
    assert whole["passed"] is True and [h["along"] for h in whole["holds"]] == ["z", "z", "z"]
    again = part_solve.solve(path, mapped, both, element_size_mm=5.0, model=pulled.model).answer["progressive"]["moved"][0]
    assert again["largest_force_n"] == pull["largest_force_n"]
    answer = part_solve.solve(path, mapped, static, element_size_mm=5.0).answer
    assert answer["walls"][0]["lowest_strength_ratio"] > 0 and any(c["name"] == "held as a whole" for c in answer["checks"])
    inward = [support | ({"moves_mm": [-4.0, 0.0, 0.0]} if "moves_mm" in support else {}) for support in both["supports"]]
    for made in (both | {"supports": inward}, static | {"supports": inward}):
        with pytest.raises(part_solve.PartSolveRefused, match="it swings away from the push and carries no load"):
            part_solve.solve(path, mapped, made, element_size_mm=5.0)
    with pytest.raises(part_solve.PartSolveRefused, match="cannot be told before it is solved"):
        part_solve.solve(path, mapped, static, element_size_mm=5.0, shell="calculix")
    long_edge = next(e for e in mapped["walls"][0]["edges"] if abs(e["centre_mm"][1]) < 1e-6)
    tiny = [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": long_edge["id"]}], "force_N": [0.001, 0.0, 0.0]}]
    loaded = part_solve.solve(path, mapped, static | {"loads": tiny}, element_size_mm=5.0).answer  # a load beside the move: the same
    assert loaded["walls"][0]["lowest_strength_ratio"] == pytest.approx(answer["walls"][0]["lowest_strength_ratio"], rel=1e-4)
    for supports in (inward, [support | ({"freedoms": ["x"]}) for support in inward]):
        with pytest.raises(part_solve.PartSolveRefused, match="it swings away from the push and carries no load"):
            part_solve.solve(path, mapped, static | {"supports": supports, "loads": tiny}, element_size_mm=5.0)
    edge_held = free | {"supports": free["supports"] + [{"id": "S9", "on": [{"wall": "W1", "edge": long_edge["id"]}], "holds": "held", "freedoms": ["y"]}]}
    stays = part_solve.solve(path, mapped, edge_held, element_size_mm=5.0).answer["progressive"]["moved"][0]
    assert stays["largest_force_n"] == pytest.approx(narrow["largest_force_n"], rel=1e-6)
    off_axis = edge_held | {"regions": [region | {"plies": [ply | {"angle_degrees": 30} for ply in region["plies"]]} for region in edge_held["regions"]]}
    with pytest.raises(part_solve.PartSolveRefused, match="it swings away from the push and carries no load"):
        part_solve.solve(path, mapped, off_axis, element_size_mm=5.0)


def test_a_pull_stated_short_of_the_break_is_followed_past_it_all_the_same(strip):  # noqa: F811
    """The stated move is only the scale of the pull: a quarter of it answers the same forces at the same moves, the largest force
    past the move stated, and the check says so."""
    path, mapped = strip
    whole = part_solve.solve(path, mapped, pulled_by_its_end(mapped), element_size_mm=5.0).answer["progressive"]["moved"][0]
    solved = part_solve.solve(path, mapped, pulled_by_its_end(mapped, move_mm=1.0), element_size_mm=5.0)
    short = solved.answer["progressive"]["moved"][0]
    assert short["largest_force_n"] == pytest.approx(whole["largest_force_n"], rel=1e-6)
    assert short["at_move_mm"] == pytest.approx(whole["at_move_mm"], rel=1e-6) and short["at_move_mm"] > 1.0
    assert solved.answer["progressive"]["ultimate_factor"] > 1
    check = next(c for c in solved.answer["checks"] if c["name"] == "ultimate load")
    assert "past the 1 mm stated" in check["says"]


def test_a_pull_pushed_the_other_way_presses_the_strip_to_failure(strip):  # noqa: F811
    path, mapped = strip
    found = part_solve.solve(path, mapped, pulled_by_its_end(mapped, move_mm=-4.0), element_size_mm=5.0).answer["progressive"]
    pull = found["moved"][0]
    assert pull["along"] == [-1.0, 0.0, 0.0] and pull["largest_force_n"] > 0  # the support's force on the part along its move
    assert found["first_fibre_failure"]["mode"] == "fibre compression"


def test_a_pull_free_to_narrow_reads_one_largest_force_on_three_meshes_and_says_it_settled(strip):  # noqa: F811
    """The study of a pull's meshes (ADR-0205 amendment 4): in one state all over, the strip breaks at laminate theory's force on
    every mesh whose elements are short enough to soften, so the three read the same and the largest force has settled. Its 5 mm along
    the fibres are longer than the 4.13 mm the fibres can soften in (2 G E1 / X^2), so three finer meshes are judged, and the coarser
    ones, which fail their fibres at once, are left out and said."""
    path, mapped = strip
    made = pulled_by_its_end(mapped)
    solved = part_settle.settle(path, mapped, made, element_size_mm=5.0)
    found = solved.answer["progressive"]
    by_hand = laminate_by_hand(list(reversed(CROSS_PLY)), library_material(MATERIAL).lamina, PLY_MM * 1e-3)
    assert [m["size_mm"] for m in found["meshes"]] == pytest.approx([5.0 / 1.5, 5.0 / 1.5**2, 5.0 / 1.5**3], rel=1e-5)
    assert [m["largest_force_n"] for m in found["meshes"]] == pytest.approx([by_hand[-1][1] * WIDTH * 1e-3] * 3, rel=2e-3)
    assert found["meshes_settled"] is True and found["ultimate_settled"] is True
    check = next(c for c in solved.answer["checks"] if c["name"] == "ultimate load")
    assert check["settled"] is True and check["left"] == pytest.approx(0.0, abs=1e-6) and check["begins_at"] is None
    assert "the largest force had settled" in check["says"] and "left out" in check["says"]
    assert "the largest force had settled" in found["says"] and "does not hang on the mesh" not in found["says"]
    standing = standing_of(solved.answer, mapped, made)
    verdicts = {c["name"]: c["verdict"] for c in standing["checks"]}
    assert verdicts["ultimate load"] == "pass"
    assert verdicts["linear"] == "pass"  # stretched 4 mm in its own plane, 2.7 times its thickness: it does not stiffen for that


def test_a_finer_mesh_the_jobs_time_does_not_hold_is_not_begun_and_one_it_stops_has_no_load(strip, monkeypatch):  # noqa: F811
    """The queue stops a job after 12 minutes: a finer mesh that is not expected to end in time is not started, and one that runs past
    it is stopped. Neither is a mesh of the study, no load of theirs is in the answer, and the answer is not settled and says why."""
    path, mapped = strip
    made, asked, late = pulled_by_its_end(mapped), [], [0.0]
    clock = part_settle.time.perf_counter
    monkeypatch.setattr(part_settle.time, "perf_counter", lambda: clock() + late[0])

    def solve_at(*args, **more):
        asked.append(args[3])
        if len(asked) == 6:  # the third finer mesh: the clock passes the job's time while it is solved
            late[0] = part_settle.PULL_STOP_S
        return part_solve.solve(*args, **more)

    def read(words):
        answer = part_settle.settle(path, mapped, made, element_size_mm=5.0, solve_at=solve_at).answer
        found, check = answer["progressive"], next(c for c in answer["checks"] if c["name"] == "ultimate load")
        assert [m["size_mm"] for m in found["meshes"]] == pytest.approx([5.0 / 1.5, 5.0 / 1.5**2], rel=1e-5)
        assert found["ultimate_settled"] is False and check["settled"] is False and check["left"] is None
        assert words in found["says"] and words in check["says"] and "had settled" not in check["says"]

    read("a finer mesh of 1.48 mm was stopped, since it ran past the time of a job, and has no load")
    assert len(asked) == 6
    asked.clear()
    late[0] = 0.0
    monkeypatch.setattr(part_settle, "PULL_START_S", 0.0)
    answer = part_settle.settle(path, mapped, made, element_size_mm=5.0, solve_at=solve_at).answer["progressive"]
    assert len(asked) == 3 and len(answer["meshes"]) == 1 and not answer["ultimate_settled"]
    assert "a finer mesh of 3.33 mm was not started, since the time of a job would not have held it" in answer["says"]


def test_a_pull_held_by_clamped_grips_says_its_largest_force_has_not_settled_and_where_its_fibres_first_break(strip):  # noqa: F811
    """Clamped grips hold the strip's width, so its fibres first break at a grip's corner, a point whose stress has no value in the
    model: the largest force falls a little on each finer mesh by steps that do not shrink. The answer says not settled, how far
    apart the three lie, and names the corner and the grip that would take it away. Stated at 10/3 mm: the fibres soften in at most
    4.13 mm here, so 5 mm along them is not one of the three; and a break at one place has no third finer mesh tried, yet still names
    its corner where fewer than three soften."""
    path, mapped = strip
    made = pulled_by_its_end(mapped)
    made["supports"] = [{"id": "S1", "on": [{"wall": "W1", "edge": edge_at(mapped, 0.0)["id"]}], "holds": "clamped"},
                        {"id": "S3", "on": [{"wall": "W1", "edge": edge_at(mapped, LENGTH)["id"]}], "holds": "clamped",
                         "moves_mm": [4.0, 0.0, 0.0]}]
    coarse = part_settle.settle(path, mapped, made, element_size_mm=5.0).answer["progressive"]
    assert [m["size_mm"] for m in coarse["meshes"]] == pytest.approx([5.0 / 1.5, 5.0 / 1.5**2], rel=1e-5) and not coarse["ultimate_settled"]
    assert "too few meshes" in coarse["says"] and "an end of the clamped edge" in coarse["says"] and "free to narrow" in coarse["says"]
    solved = part_settle.settle(path, mapped, made, element_size_mm=10.0 / 3)
    found = solved.answer["progressive"]
    forces = [m["largest_force_n"] for m in found["meshes"]]
    assert forces[0] > forces[1] > forces[2] and (forces[0] - forces[2]) / forces[2] < 0.005  # falling, within half a per cent
    assert found["meshes_settled"] is False and found["ultimate_settled"] is False
    check = next(c for c in solved.answer["checks"] if c["name"] == "ultimate load")
    assert check["settled"] is False and "an end of the clamped edge" in check["begins_at"]
    assert "has not settled" in check["says"] and "of one another" in check["says"] and "free to narrow" in check["says"]
    assert standing_of(solved.answer, mapped, made)["opening"].count("not settled") >= 1


def clamped_pull(mapped: dict, **more) -> dict:
    """The strip pulled 4 mm by a clamped end, the other clamped: grips that hold its width."""
    made = pulled_by_its_end(mapped, **more)
    made["supports"] = [{"id": "S1", "on": [{"wall": "W1", "edge": edge_at(mapped, 0.0)["id"]}], "holds": "clamped"},
                        {"id": "S3", "on": [{"wall": "W1", "edge": edge_at(mapped, LENGTH)["id"]}], "holds": "clamped", "moves_mm": [4.0, 0.0, 0.0]}]
    return made


def test_a_pull_with_no_size_given_takes_elements_its_fibre_cracks_can_soften_over_laid_in_rows(strip):  # noqa: F811
    """The default mesh of a pull (ADR-0205 amendment 6): a share of the length at which a fibre crack of the plies' fracture energy
    would snap back, 2 G E1 / X^2, the shorter of tension's and compression's. Its three meshes then all soften, and the break
    gathers into a row of elements. Any other analysis, and a size given, is as before."""
    path, mapped = strip
    lamina = library_material(MATERIAL).lamina
    strengths = lamina.strengths
    stated = {"material": MATERIAL, "fibre_tension_kj_m2": 90.0, "fibre_compression_kj_m2": 60.0, "matrix_mode_one_kj_m2": 0.3,
              "matrix_mode_two_kj_m2": 0.8}
    made = clamped_pull(mapped, fracture_energies=[stated])
    snaps = min(2 * 90e3 * lamina.E1 / strengths.F1t**2, 2 * 60e3 * lamina.E1 / strengths.F1c**2) * 1e3  # mm
    size, rule = part_solve.pull_element_size(mapped, part_solve.read_setup(mapped, made))
    assert 0.95 * part_solve.PULL_BAND * snaps < size <= part_solve.PULL_BAND * snaps and 2.25 * size < snaps
    assert "snap back" in rule
    solved = part_settle.settle(path, mapped, made)
    found = solved.answer["progressive"]
    assert solved.answer["mesh"]["element_size_mm"] == pytest.approx(size)
    assert [m["softens"] for m in found["meshes"] if "softens" in m] == [] and len(found["meshes"]) == 3 and found["stopped"] == "gave way"
    forces = [m["largest_force_n"] for m in found["meshes"]]
    assert max(forces) / min(forces) < 1.03
    # the 90 degree plies crack across at laminate theory's force, all at once: no stage of its own says where that has spread
    begun = next(s for s in found["stages"] if s["what"] == "matrix tension begins in the 90 degree plies")
    by_hand = laminate_by_hand(list(reversed(CROSS_PLY)), library_material(MATERIAL).lamina, PLY_MM * 1e-3)[0]
    assert begun["force_n"] == pytest.approx(by_hand[1] * WIDTH * 1e-3, rel=0.05)
    assert not any("over half of the 90" in s["what"] for s in found["stages"])
    static = free_to_narrow(mapped)
    assert part_solve.pull_element_size(mapped, part_solve.read_setup(mapped, static)) is None


def test_a_break_that_spreads_over_many_rows_is_not_followed_for_ever(monkeypatch):
    """Elements far shorter than a fibre crack's snap-back length let the break spread, and the force hangs just under its largest.
    The run ends once it has gone as long again without a new largest force, and says the largest is at least that. A force that falls
    in that time is not said to hang: it is followed until it is under `GAVE_WAY` of its largest, and the part has broken."""
    from test_facet_softening import pulled

    whole, _ = pulled((0, 90, 90, 0), 1e-3, narrowing=False)
    monkeypatch.setattr(facet_softening, "PATIENCE", 20)  # the wait shorter, for the test: the force has fallen by a fifth in it
    fell, _ = pulled((0, 90, 90, 0), 1e-3, narrowing=False)
    assert fell.stopped == "gave way" and fell.fell_to == facet_softening.GAVE_WAY and whole.fell_to == facet_softening.FELL
    assert fell.solves < whole.solves and fell.ultimate_factor == pytest.approx(whole.ultimate_factor, rel=1e-9)
    monkeypatch.setattr(facet_softening, "PATIENCE", 5)  # and shorter still: the force is within a tenth of its largest yet
    hung, _ = pulled((0, 90, 90, 0), 1e-3, narrowing=False)
    assert hung.stopped == "solves" and hung.ultimate_factor == pytest.approx(whole.ultimate_factor, rel=1e-9)


def test_no_finer_mesh_is_tried_where_none_that_would_be_is_short_enough_for_the_plies(strip):  # noqa: F811
    """A fibre energy so small that its plies soften over a third of a millimetre: two finer meshes would not reach it, so the study
    keeps the answer's own mesh, says how short its elements would have to be, and gives what the coarser meshes read."""
    path, mapped = strip
    stated = {"material": MATERIAL, "fibre_tension_kj_m2": 5.0, "fibre_compression_kj_m2": 5.0, "matrix_mode_one_kj_m2": 0.3,
              "matrix_mode_two_kj_m2": 0.8}
    solved = part_settle.settle(path, mapped, clamped_pull(mapped, fracture_energies=[stated]), element_size_mm=4.0)
    found = solved.answer["progressive"]
    assert solved.answer["mesh"]["element_size_mm"] == pytest.approx(4.0) and found["element_needed_mm"] < 4.0 / 1.5**2
    assert len(found["meshes"]) == 1 and found["ultimate_settled"] is False
    assert "solved too and left out: 9 mm (" in found["says"] and "6 mm (" in found["says"]


def mesh(size, force, move, fibre=None, softens=True):
    return {"size_mm": size, "rows": 0, "elements": 100, "seconds": 0.1, "largest_force_n": force, "at_move_mm": move,
            "first_fibre_force_n": fibre if fibre is not None else force, "softens": softens, "spread": False, "needed_mm": None}


def test_three_forces_closing_one_way_settle_and_three_that_turn_back_do_not():
    closing = [mesh(9.0, 1010.0, 1.01), mesh(6.0, 1002.0, 1.002), mesh(4.0, 1000.4, 1.0004)]
    found = part_settle.judged_pull(closing)
    assert found["settled"] is True and found["left"] < 0.005 and [q["what"] for q in found["quantities"]] == ["largest force", "its move"]
    turning = [mesh(9.0, 1000.0, 1.0), mesh(6.0, 980.0, 0.98), mesh(4.0, 995.0, 0.995)]
    found = part_settle.judged_pull(turning)
    assert found["settled"] is False
    assert part_settle.judged_pull(closing[:2]) == {"settled": False, "quantities": [], "left": None, "order": None}


def test_a_study_whose_fibres_broke_before_the_largest_force_names_the_first_break_as_the_steadier_number():
    turning = [mesh(9.0, 1000.0, 1.0), mesh(6.0, 980.0, 0.98), mesh(4.0, 995.0, 0.995, fibre=930.0)]
    progressive = {"first_fibre_failure": {"at_mm": [50.0, 5.0, 0.0], "force_n": 930.0, "when": "before"}}
    study = part_settle.pull_study(turning, part_settle.judged_pull(turning), turning, progressive, {"walls": []}, {}, 1.0)
    assert study["settled"] is False and study["begins_at"] is None
    assert "before the largest force" in study["says"] and "the steadier number" in study["says"]
    assert [m["largest_force_n"] for m in study["meshes"]] == [1000.0, 980.0, 995.0]


PULLED_PAGE = Path(__file__).resolve().parents[2] / "tests/fixtures/part-page/pulled-strip.json"


def test_the_pages_fixture_of_a_pull_is_what_the_solve_answers_today(strip):  # noqa: F811
    """tests/fixtures/part-page/pulled-strip.json holds the two pulls the part page's tests read (tests/part-page.test.ts, ADR-0171
    amendment 31): this library's strip of [0/90]2s IM7/8552, 200 by 20 mm, pulled 4 mm by its end, once with clamped grips (the
    largest force not settled, its fibres first breaking at a grip's corner) and once free to narrow (settled), each on three
    meshes with the standing the job writes (the clamped setup is the one the part planner makes of the sentence in
    api/tests/test_part_plans_api.py, held equal there), and the strip drawn as the reader draws it for the page's browser test (tests/browser/
    part.spec.ts, ADR-0172 amendment 22). Rewrite it with  ANISOTROPY_WRITE_FIXTURES=1 uv run pytest
    tests/test_part_progressive.py -k pages_fixture  after a change to what a pull answers, and run the page's tests again."""
    import os

    path, mapped = strip
    free = pulled_by_its_end(mapped)
    clamped = copy.deepcopy(free)
    clamped["supports"] = [{"id": "S1", "on": [{"wall": "W1", "edge": edge_at(mapped, 0.0)["id"]}], "holds": "clamped"},
                           {"id": "S2", "on": [{"wall": "W1", "edge": edge_at(mapped, LENGTH)["id"]}], "holds": "clamped",
                            "moves_mm": [4.0, 0.0, 0.0]}]
    today = {"about": "A made-up strip of [0/90]2s IM7/8552, 200 by 20 mm, pulled 4 mm by its end and followed to failure by the "
                      "crack band on three meshes: with clamped grips, and free to narrow. Written by "
                      "fea/tests/test_part_progressive.py.",
             "read": {"map": mapped, "drawing": part_map.read_part(path)[1]}}
    for name, made in (("clamped", clamped), ("free", free)):
        # 10/3 mm: the fibres soften in 4.13 mm at most, and a break at a grip's corner has no third finer mesh tried
        answer = part_settle.settle(path, mapped, made, element_size_mm=10.0 / 3).answer
        today[name] = {"setup": made, "result": answer | {"standing": standing_of(answer, mapped, made)}}
    if os.environ.get("ANISOTROPY_WRITE_FIXTURES") == "1":
        PULLED_PAGE.write_text(json.dumps(today, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    kept = json.loads(PULLED_PAGE.read_text(encoding="utf-8"))
    assert kept["read"]["map"] == json.loads(json.dumps(mapped)) and len(kept["read"]["drawing"]["walls"]) == len(mapped["walls"])
    for name in ("clamped", "free"):
        ours, theirs = today[name]["result"]["progressive"], kept[name]["result"]["progressive"]
        assert set(theirs) == set(ours), name
        assert theirs["ultimate_settled"] is ours["ultimate_settled"] and len(theirs["meshes"]) == len(ours["meshes"]) == 3
        pulled, held = ours["moved"][0], theirs["moved"][0]
        assert held["largest_force_n"] == pytest.approx(pulled["largest_force_n"], rel=1e-4)
        assert held["at_move_mm"] == pytest.approx(pulled["at_move_mm"], rel=1e-4)
        assert held["start_stiffness_n_per_mm"] == pytest.approx(pulled["start_stiffness_n_per_mm"], rel=1e-4)
        assert [s["what"] for s in theirs["stages"]] == [s["what"] for s in ours["stages"]]
