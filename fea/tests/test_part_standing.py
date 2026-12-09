"""A part's answer judged by its own checks (ADR-0186 amendment 1, slice S2 of the FEA agent: its self-checks).

Most results here are written by hand over the part agent's fixtures (`tests/fixtures/part-agent/`), so each check is held to the one
fact that should move it: a balance check that failed, a governing place at a point force, at a support's corner or at a joint, a
deflection large against the part or against the laminate, a twin that differs or could not run, a wall too thick for a shell. Two
results are solved (the strip clamped at one end and bent, a plate pushed by a point force at its middle), so the standing is also held
to what a solve really answers.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from anisotropy_fea.part_mesh_quality import says as quality_says
from anisotropy_fea.part_standing import SCHEMA, VERDICTS, PartStandingRefused, part_standing, standing_of

FIXTURES = Path(__file__).parents[2] / "tests" / "fixtures" / "part-agent"
QUASI = (45, 0, -45, 90, 90, -45, 0, 45)
T = 0.1875  # ply, mm: 16 plies are 3 mm


def part(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def setup(walls=("W1",), supports=(), loads=(), plies=16, t=T) -> dict:
    angles = (QUASI * 4)[:plies]
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": list(walls), "zero_degrees": [1, 0, 0],
                         "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": t} for a in angles]}],
            "supports": list(supports), "loads": list(loads)}


def held(holds: str, *edges: tuple[str, str], ident: str = "S1") -> dict:
    return {"id": ident, "on": [{"wall": w, "edge": e} for w, e in edges], "holds": holds}


def pull(force, *edges: tuple[str, str], ident: str = "L1") -> dict:
    return {"id": ident, "is": "edge force", "on": [{"wall": w, "edge": e} for w, e in edges], "force_N": list(force)}


def point(force, at, wall="W1", ident="L1") -> dict:
    return {"id": ident, "is": "point force", "wall": wall, "force_N": list(force), "at_mm": list(at)}


def result(walls=(("W1", 3.2, (100.0, 20.0, 1.5)),), largest=0.4, on="W1", balanced=True, solver="our shell", size=5.0,
           mesh_passed=True, mesh_walls=(), twin=None, quality="square") -> dict:
    """A part's result with the fields the standing reads: walls with their lowest ratio and its place, the largest displacement, the
    checks, the mesh and the solver."""
    checks = [{"name": "equilibrium", "passed": balanced, "says": "..."},
              {"name": "moment equilibrium", "passed": True, "says": "..."},
              {"name": "mesh at small features", "passed": mesh_passed, "walls": list(mesh_walls),
               "says": "at 5 mm the hole H1 on W1 has too few elements round it" if not mesh_passed else "at 5 mm every hole ..."}]
    if twin is not None:
        checks.append(twin)
    mesh = {"elements": 100, "nodes": 121, "element_size_mm": size, "element": "MITC4", "element_size_from": "the request"}
    if quality == "square":
        quality = shapes()
    if quality is not None:
        mesh["quality"] = quality
    return {"schema": "anisotropy.part-result.v1", "state": "solved", "mesh": mesh,
            "displacement": {"largest_mm": largest, "at_mm": [200.0, 40.0, 0.0], "wall": on, "vector_mm": [0, 0, largest]},
            "walls": [{"id": w, "name": None, "lowest_strength_ratio": r, "ply": 3, "angle_degrees": -45.0, "at_mm": list(at),
                       "criterion": "max_stress", "mode": "shear", "region": "R1"} for w, r, at in walls],
            "supports": [], "loads": [], "probes": [], "checks": checks, "solver": {"name": solver, "version": "0.1.0"}}


def shapes(poor_on=None, beside=(), least=90.0, most=90.0, aspect=1.0) -> dict:
    """A mesh's quality as `mesh_quality` answers it: by default 100 square elements."""
    q = {"elements": 100, "corner_angle_degrees": {"least": least, "least_wall": "W1", "most": most, "most_wall": "W1"},
         "aspect_ratio": {"most": aspect, "wall": "W1", "at_mm": [0.0, 0.0, 0.0]},
         "limits": {"aspect_ratio_most": 10.0, "corner_angle_least_degrees": 10.0, "corner_angle_most_degrees": 160.0},
         "poor": sum((poor_on or {}).values()), "poor_on": dict(poor_on or {}), "beside_lowest": list(beside)}
    q["says"] = quality_says(q)
    return q


def verdicts(standing: dict) -> dict[str, str]:
    return {c["name"]: c["verdict"] for c in standing["checks"]}


PLATE = part("skin-panel-surface")  # 200 by 80 mm, held here at E4 (x = 0) and pulled at E2 (x = 200); holes at x = 50 and 150
CANTILEVER = setup(supports=[held("clamped", ("W1", "E4"))], loads=[pull((0, 0, -50), ("W1", "E2"))])


def test_a_result_whose_checks_all_hold_is_trusted_and_its_opening_leads_with_the_governing_value():
    standing = part_standing(result(), PLATE, CANTILEVER)
    assert standing["schema"] == SCHEMA and standing["trusted"] is True
    assert {c["verdict"] for c in standing["checks"]} <= set(VERDICTS)
    assert [c["name"] for c in standing["checks"]] == ["balance", "held", "mesh at small features", "mesh quality", "second solver",
                                                       "singular point", "linear", "shell", "hand value", "solver warnings"]
    assert verdicts(standing) == {"balance": "pass", "held": "pass", "mesh at small features": "pass", "mesh quality": "pass",
                                  "second solver": "not run",
                                  "singular point": "pass", "linear": "pass", "shell": "pass", "hand value": "not run",
                                  "solver warnings": "not run"}
    assert standing["governing"] == {"wall": "W1", "ratio": 3.2, "ply": 3, "at_mm": [100.0, 20.0, 1.5], "criterion": "max_stress",
                                     "mode": "shear"}
    assert standing["opening"].startswith("Lowest strength ratio 3.2 on W1, ply 3. The reactions balance the loads;")
    assert "Not to be trusted" not in standing["opening"]
    assert standing["opening"].endswith("Not checked: second solver, hand value and solver warnings.")


def test_reactions_that_do_not_balance_the_loads_fail_the_answer():
    standing = part_standing(result(balanced=False), PLATE, CANTILEVER)
    assert verdicts(standing)["balance"] == "fail" and standing["trusted"] is False
    assert standing["opening"].split(". ")[1].startswith("Not to be trusted yet: The supports' reactions do not balance")


def test_a_part_the_supports_leave_free_to_turn_fails_held_however_the_solver_answered():
    pinned = setup(supports=[held("pinned", ("W1", "E4"))], loads=[pull((1000, 0, 0), ("W1", "E2"))])
    standing = part_standing(result(), PLATE, pinned)
    held_check = next(c for c in standing["checks"] if c["name"] == "held")
    assert held_check["verdict"] == "fail" and "turn about an axis along +y" in held_check["says"]
    assert standing["trusted"] is False


@pytest.mark.parametrize(("at", "found"), [
    ((1.0, 2.0, 1.5), "an end of the clamped edge W1 E4"),  # the clamp's corner at (0, 0): the stress rises as the mesh is refined
    ((1.0, 40.0, 1.5), None),  # the middle of the clamped edge: the bending the clamp carries, which a finer mesh settles on
    ((100.0, 40.0, 0.0), "the point force L2"),
])
def test_a_governing_value_at_a_point_force_or_a_supports_corner_warns_and_one_along_the_held_edge_does_not(at, found):
    stated = copy.deepcopy(CANTILEVER)
    stated["loads"].append(point((0, 0, -10), (100.0, 40.0, 0.0), ident="L2"))
    standing = part_standing(result(walls=[("W1", 3.2, at)]), PLATE, stated)
    check = next(c for c in standing["checks"] if c["name"] == "singular point")
    if found is None:
        assert check["verdict"] == "pass" and standing["trusted"] is True
    else:
        assert check["verdict"] == "warn" and found in check["says"] and check["walls"] == ["W1"]
        assert "the value may be the mesh's, not the part's" in check["says"]
        assert standing["trusted"] is False  # it warns on the governing wall


def test_a_governing_value_on_the_seam_where_a_web_stands_on_a_skin_warns_as_a_joint():
    tee = part("stiffened-skin-surfaces")
    stated = setup(walls=("W1", "W2"), supports=[held("clamped", ("W1", "E4"), ("W2", "E4"))],
                   loads=[pull((0, 0, -50), ("W1", "E2"))])
    on_seam = part_standing(result(walls=[("W1", 5.0, (120.0, 60.0, 0.0)), ("W2", 2.1, (120.0, 50.0, 1.0))]), tee, stated)
    check = next(c for c in on_seam["checks"] if c["name"] == "singular point")
    assert check["verdict"] == "warn" and "the corner where W2 meets W1" in check["says"] and check["walls"] == ["W2"]
    away = part_standing(result(walls=[("W1", 5.0, (120.0, 90.0, 0.0)), ("W2", 2.1, (120.0, 50.0, 25.0))]), tee, stated)
    assert verdicts(away)["singular point"] == "pass"


def test_a_deflection_large_against_the_part_warns_and_one_large_only_against_the_laminate_warns_only_where_two_edges_are_held():
    turned = part_standing(result(largest=25.0), PLATE, CANTILEVER)  # 12.5 % of the 200 mm side
    linear = next(c for c in turned["checks"] if c["name"] == "linear")
    assert linear["verdict"] == "warn" and "12 % of the part's longest side" in linear["says"] and turned["trusted"] is False
    cantilever = part_standing(result(largest=4.0), PLATE, CANTILEVER)  # 1.3 times the 3 mm laminate, held at one edge: bends freely
    assert verdicts(cantilever)["linear"] == "pass"
    both_ends = setup(supports=[held("pinned", ("W1", "E4"), ("W1", "E2"))], loads=[point((0, 0, -10), (100.0, 20.0, 0.0))])
    stiffens = part_standing(result(largest=4.0), PLATE, both_ends)
    linear = next(c for c in stiffens["checks"] if c["name"] == "linear")
    assert linear["verdict"] == "warn" and "1.3 times its laminate's 3 mm thickness" in linear["says"]


def test_a_twin_that_agrees_passes_one_that_differs_warns_and_one_that_could_not_run_says_why():
    agrees = {"name": "twin", "passed": True, "says": "..."}
    differs = {"name": "twin", "passed": False, "says": "..."}
    stopped = {"name": "twin", "passed": False, "run": False, "why": "it is not installed where this ran", "says": "..."}
    assert verdicts(part_standing(result(twin=agrees), PLATE, CANTILEVER))["second solver"] == "pass"
    warned = part_standing(result(twin=differs), PLATE, CANTILEVER)
    assert verdicts(warned)["second solver"] == "warn" and warned["trusted"] is False
    not_run = next(c for c in part_standing(result(twin=stopped), PLATE, CANTILEVER)["checks"] if c["name"] == "second solver")
    assert not_run == {"name": "second solver", "verdict": "not run", "says": "it is not installed where this ran", "walls": []}
    calculix = next(c for c in part_standing(result(solver="CalculiX"), PLATE, CANTILEVER)["checks"] if c["name"] == "second solver")
    assert calculix["verdict"] == "not run" and "the solver that would check it" in calculix["says"]


def test_a_mesh_check_that_warns_on_another_wall_than_the_governing_one_leaves_the_answer_trusted():
    tee = part("stiffened-skin-surfaces")
    stated = setup(walls=("W1", "W2"), supports=[held("clamped", ("W1", "E4"), ("W2", "E4"))], loads=[pull((0, 0, -50), ("W1", "E2"))])
    walls = [("W1", 5.0, (120.0, 90.0, 0.0)), ("W2", 2.1, (120.0, 50.0, 25.0))]
    elsewhere = part_standing(result(walls=walls, mesh_passed=False, mesh_walls=["W1"]), tee, stated)
    assert verdicts(elsewhere)["mesh at small features"] == "warn" and elsewhere["trusted"] is True
    on_it = part_standing(result(walls=walls, mesh_passed=False, mesh_walls=["W2"]), tee, stated)
    assert on_it["trusted"] is False


def test_a_wall_too_thick_for_a_shell_warns():
    thick = setup(supports=CANTILEVER["supports"], loads=CANTILEVER["loads"], plies=32, t=0.5)  # 16 mm against an 80 mm width
    standing = part_standing(result(), PLATE, thick)
    shell = next(c for c in standing["checks"] if c["name"] == "shell")
    assert shell["verdict"] == "warn" and shell["walls"] == ["W1"] and standing["trusted"] is False


def test_the_standing_names_no_wall_by_its_files_name_and_changes_nothing_it_reads():
    tee = part("stiffened-skin-surfaces")
    stated = setup(walls=("W1", "W2"), supports=[held("clamped", ("W1", "E4"), ("W2", "E4"))], loads=[pull((0, 0, -50), ("W1", "E2"))])
    answer = result(walls=[("W1", 5.0, (120.0, 60.0, 0.0)), ("W2", 2.1, (120.0, 50.0, 1.0))], largest=30.0)
    before = copy.deepcopy((answer, tee, stated))
    text = json.dumps(part_standing(answer, tee, stated))
    for wall in tee["walls"]:
        if wall.get("name"):
            assert wall["name"] not in text
    assert (answer, tee, stated) == before


def test_a_result_with_no_strength_ratio_opens_with_its_displacement():
    answer = result(walls=[])
    answer["walls"] = [{"id": "W1", "name": None, "lowest_strength_ratio": None}]
    standing = part_standing(answer, PLATE, CANTILEVER)
    assert standing["governing"] is None
    assert standing["opening"].startswith("Largest displacement 0.4 mm on W1; no wall has a strength ratio.")
    assert verdicts(standing)["singular point"] == "pass"


def test_what_is_not_a_part_result_is_refused_and_standing_of_never_stops_an_answer():
    with pytest.raises(PartStandingRefused):
        part_standing({"schema": "anisotropy.coupon-result.v1"}, PLATE, CANTILEVER)
    assert standing_of({"schema": "anisotropy.coupon-result.v1"}, PLATE, CANTILEVER) is None
    assert standing_of(result(), PLATE, CANTILEVER)["trusted"] is True


# --- two solved answers ------------------------------------------------------------------------------------------------------------

from test_part_solve import CROSS_PLY, clamped, needs_gmsh, parts, pulled  # noqa: E402, F401  parts is the fixture
from test_part_solve import part as drawn_part  # noqa: E402
from test_part_solve import setup as solve_setup  # noqa: E402

from anisotropy_fea.part_solve import solve_part  # noqa: E402


@needs_gmsh
def test_the_strip_clamped_and_bent_by_our_shell_is_trusted_with_no_second_solver_yet(parts):  # noqa: F811  the fixture, by name
    path, mapped = drawn_part(parts, "strip")
    stated = solve_setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1.0), ("W1", "E2")))
    answer = solve_part(path, mapped, stated, element_size_mm=5.0)
    standing = part_standing(answer, mapped, stated)
    assert standing["trusted"] is True, standing["opening"]
    assert verdicts(standing)["second solver"] == "not run"  # the job runs the twin; a solve alone does not
    quality = answer["mesh"]["quality"]
    assert quality["elements"] == answer["mesh"]["elements"] and quality["poor"] == 0 and quality["beside_lowest"] == []
    assert 80 <= quality["corner_angle_degrees"]["least"] <= 90 <= quality["corner_angle_degrees"]["most"] <= 100  # a strip: near squares
    assert verdicts(standing)["mesh quality"] == "pass" and "well shaped" in next(c for c in standing["checks"] if c["name"] == "mesh quality")["says"]
    assert standing["governing"]["wall"] == "W1" and standing["governing"]["ratio"] == answer["walls"][0]["lowest_strength_ratio"]


@needs_gmsh
def test_a_plate_pushed_at_its_middle_by_a_point_force_governs_there_and_is_not_trusted(parts):  # noqa: F811  the fixture, by name
    path, mapped = drawn_part(parts, "plate")
    stated = solve_setup(["W1"], CROSS_PLY, clamped(("W1", "E1"), ("W1", "E2"), ("W1", "E3"), ("W1", "E4"), holds="pinned"),
                         [{"id": "L1", "is": "point force", "wall": "W1", "force_N": [0, 0, -1.0], "at_mm": [100.0, 100.0, 0.0]}])
    answer = solve_part(path, mapped, stated, element_size_mm=10.0)
    standing = part_standing(answer, mapped, stated)
    check = next(c for c in standing["checks"] if c["name"] == "singular point")
    assert check["verdict"] == "warn" and "the point force L1" in check["says"], check
    assert standing["trusted"] is False and standing["opening"].split(". ")[1].startswith("Not to be trusted yet")


def test_a_standing_names_the_situations_its_checks_found_for_the_skills_that_load_on_them():
    calm = part_standing(result(), PLATE, CANTILEVER)
    assert calm["situations"] == []
    stated = copy.deepcopy(CANTILEVER)
    stated["loads"].append(point((0, 0, -10), (100.0, 40.0, 0.0), ident="L2"))
    sharp = part_standing(result(walls=[("W1", 3.2, (100.0, 40.0, 0.0))], mesh_passed=False, mesh_walls=["W1"]), PLATE, stated)
    assert sharp["situations"] == ["coarse-at-feature", "point-force", "peak-at-singular-point", "unsettled"]
    pinned = setup(supports=[held("pinned", ("W1", "E4"))], loads=[pull((1000, 0, 0), ("W1", "E2"))], plies=32, t=0.5)
    assert part_standing(result(), PLATE, pinned)["situations"] == ["thick-wall", "free-to-move"]


def test_a_governing_value_at_an_end_of_a_clamped_piece_of_an_edge_warns_where_the_clamp_stops():
    """ADR-0187. A clamp on the middle 40 mm of the x = 0 edge stops at (0, 20) and (0, 60): the stress rises there as a mesh is refined,
    as at a clamped edge's corner; the corner of the edge the clamp does not reach is no singular point."""
    stated = copy.deepcopy(CANTILEVER)
    stated["pieces"] = [{"id": "C1", "wall": "W1", "edge": "E4", "within_mm": [[-1, 20, -1], [1, 60, 1]]}]
    stated["supports"] = [{"id": "S1", "on": [{"piece": "C1"}], "holds": "clamped"}]
    for at, warns in (((1.0, 21.0, 1.5), True), ((1.0, 2.0, 1.5), False)):
        check = next(c for c in part_standing(result(walls=[("W1", 3.2, at)]), PLATE, stated)["checks"] if c["name"] == "singular point")
        assert (check["verdict"] == "warn") is warns, check
        if warns:
            assert "an end of the clamped piece W1 C1" in check["says"]


def test_the_stress_at_holes_check_of_a_settled_study_holds_and_one_not_known_warns_on_its_walls():
    """ADR-0169 amendment 6 read into the standing: a study of a flat sheet's holes that settled passes; one not known from the mesh
    warns on the walls it names, so a governing value there is not trusted; a result with no such check has no such line."""
    base = result(walls=[("W1", 3.2, (100.0, 20.0, 1.5))])
    assert "stress at holes" not in verdicts(part_standing(base, PLATE, CANTILEVER))
    for passed, verdict, trusted in ((True, "pass", True), (False, "warn", False)):
        found = copy.deepcopy(base)
        found["checks"].append({"name": "stress at holes", "passed": passed, "walls": [] if passed else ["W1"],
                                "says": "the stress at the holes settled" if passed else "the stress at the holes of W1 is not known from this mesh"})
        standing = part_standing(found, PLATE, CANTILEVER)
        assert verdicts(standing)["stress at holes"] == verdict and standing["trusted"] is trusted
        assert ("unsettled" in standing["situations"]) is (not passed)


def study(ratio_settled: bool, displacement_settled: bool = True, meshes: int = 3, singular: bool = False, limit: bool = False) -> dict:
    """A mesh study as `part_mesh_study` answers it (ADR-0189), its numbers settled or not."""
    entries = [{"element_size_mm": 5.0 / 1.5**k, "wall": "W1", "elements": 100 * 2**k} for k in range(meshes)]
    numbers = [{"name": "lowest strength ratio", "settled": ratio_settled, "singular": singular and not ratio_settled},
               {"name": "largest displacement", "settled": displacement_settled, "singular": False}]
    return {"schema": "anisotropy.part-mesh-study.v1", "meshes": entries, "numbers": numbers, "at_the_limit": limit,
            "settled": meshes >= 3 and ratio_settled and displacement_settled}


def test_a_mesh_study_whose_numbers_settled_holds_and_one_whose_ratio_does_not_warns_on_the_governing_wall():
    """ADR-0189: the standing reads a study the solve was asked for. Both numbers settled: a pass, said among what held. The ratio not
    settling as at a singular point: a warning on its wall, so the answer is not trusted, and the situation `unsettled`. One mesh, the
    ceiling reached: a warning that nothing is estimated."""
    settled = part_standing({**result(), "mesh_study": study(True)}, PLATE, CANTILEVER)
    line = next(c for c in settled["checks"] if c["name"] == "mesh study")
    assert line["verdict"] == "pass" and line["says"] == ("a mesh study on 3 meshes: the lowest strength ratio settled; the largest "
                                                          "displacement settled")
    assert settled["trusted"] and "a mesh study shows its numbers settled" in settled["opening"]
    singular = part_standing({**result(), "mesh_study": study(False, singular=True)}, PLATE, CANTILEVER)
    line = next(c for c in singular["checks"] if c["name"] == "mesh study")
    assert line["verdict"] == "warn" and line["walls"] == ["W1"] and not singular["trusted"]
    assert "the lowest strength ratio is not settling, as at a singular point" in line["says"] and "unsettled" in singular["situations"]
    short = part_standing({**result(), "mesh_study": study(True, meshes=1, limit=True)}, PLATE, CANTILEVER)
    line = next(c for c in short["checks"] if c["name"] == "mesh study")
    assert line["verdict"] == "warn" and line["says"].startswith("a mesh study on 1 mesh only: a finer mesh would pass the elements")
    assert "mesh study" not in verdicts(part_standing(result(), PLATE, CANTILEVER))  # no study asked for: no line


def test_badly_shaped_elements_beside_the_governing_value_warn_and_ones_elsewhere_are_said_but_hold():
    """A result with no measure says so; elements past a limit away from every lowest strength ratio are said, and the answer stands;
    one beside the governing wall's lowest strength ratio warns there and the answer is not trusted."""
    none = part_standing(result(quality=None), PLATE, CANTILEVER)
    assert verdicts(none)["mesh quality"] == "not run" and none["trusted"] is True
    elsewhere = part_standing(result(quality=shapes({"W1": 3}, least=8.2, most=171.0, aspect=12.5)), PLATE, CANTILEVER)
    check = next(c for c in elsewhere["checks"] if c["name"] == "mesh quality")
    assert check["verdict"] == "pass" and elsewhere["trusted"] is True
    assert check["says"] == ("3 of the 100 elements are badly shaped (a corner under 10 or over 160 degrees, or sides past 10 to 1): 3 on "
                             "W1; none lies beside a wall's lowest strength ratio; the worst have corners between 8.2 and 171 degrees, "
                             "sides at most 12.5 to 1")
    beside = part_standing(result(quality=shapes({"W1": 1}, beside=["W1"], least=7.0)), PLATE, CANTILEVER)
    check = next(c for c in beside["checks"] if c["name"] == "mesh quality")
    assert check["verdict"] == "warn" and check["walls"] == ["W1"] and beside["trusted"] is False
    assert "one lies beside the lowest strength ratio of W1" in check["says"] and "mesh it again there" in check["says"]
    assert "badly shaped" in beside["opening"]
