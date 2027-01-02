"""A damaged part: the load it can still carry, a step patch, and the load with the patch (ADR-0237).

What the numbers are held to is outside the module: the open-hole tests and the point stress formula of Camanho, Maimi and Davila (NASA,
NTRS 20070035071), whose five hole sizes the damaged state is solved for; the buckling load of the part's own buckling solve; the
plain solve of the same part, which a place meshed with no damage in it must give back; the engine's stepped lap by hand, which the
round patch must come to once the wall is held flat as the hand calculation holds it; and the mirror of a part, which must answer as
the part. The rest is the request's reading, the suggestion's rule and the job.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest
from test_part_solve import needs_gmsh
from test_plate_step import Drawn

from anisotropy_engine.library import library_material
from anisotropy_engine.units import PSI
from anisotropy_fea import damaged_part
from anisotropy_fea.damaged_part import (
    FILMS,
    NEAR_BUCKLING,
    OUTPUT_KEY,
    SCHEMA,
    DamagedPartRefused,
    end_length,
    even_groups,
    field_load,
    held_by_matrix,
    load_carried,
    read_adhesive,
    read_asked,
    read_damage,
    read_patch,
    state_field,
    work_damage,
)
from anisotropy_fea.mesh import KernelError
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_field import read_array
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_modes import solve_buckling
from anisotropy_fea.part_shell import solve_on_our_shell
from anisotropy_fea.part_solve import PartSolveRefused, build_model, read_setup

REPO = Path(__file__).parents[2]
MATERIAL = "im7-8552"
FREE_IN_PLANE = "simply supported, free in plane"
QUASI = [45, 0, -45, 90, 90, -45, 0, 45]


def plate(folder: Path, length: float, width: float, holes: tuple = (), name: str = "plate.step") -> tuple[Path, dict]:
    """A flat plate drawn as one surface in the plane z = 0, a corner at the origin, with round holes (x, y, diameter): its STEP file and
    its part map."""
    def build(occ):
        sheet = occ.addRectangle(0, 0, 0, length, width)
        if holes:
            occ.cut([(2, sheet)], [(2, occ.addDisk(x, y, 0, d / 2, d / 2)) for x, y, d in holes])

    path = Drawn(folder).write(build, name)
    return path, read_part_map(path)


def edges(part_map: dict, length: float, width: float) -> dict[str, str]:
    at = {tuple(round(v, 3) for v in edge["centre_mm"][:2]): edge["id"] for edge in part_map["walls"][0]["edges"]}
    return {"left": at[(0, width / 2)], "right": at[(length, width / 2)], "bottom": at[(length / 2, 0)], "top": at[(length / 2, width)]}


def pulled(part_map: dict, length: float, width: float, angles, force_N: float, ply_mm: float = 0.125, held: tuple = (), material=MATERIAL, **more
           ) -> dict:
    """The plate clamped at its left edge, its right edge pulled (or pushed), the edges `held` kept in their plane."""
    on = edges(part_map, length, width)
    supports = [{"id": "S1", "holds": "clamped", "on": [{"wall": "W1", "edge": on["left"]}]}]
    if held:
        supports.append({"id": "S2", "holds": FREE_IN_PLANE, "on": [{"wall": "W1", "edge": on[name]} for name in held]})
    return {"schema": "anisotropy.part-setup.v1", "criterion": "max_stress",
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                         "plies": [{"material": material, "angle_degrees": a, "thickness_mm": ply_mm} for a in angles]}],
            "supports": supports,
            "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": on["right"]}], "force_N": [force_N, 0, 0]}], **more}


def damage(at, diameter: float, depth="through") -> dict:
    return {"wall": "W1", "at_mm": [*at, 0], "diameter_mm": diameter, "depth": depth}


def row(answer: dict, state: str) -> dict:
    return next(r for r in answer["states"] if r["is"] == state)


@pytest.fixture(scope="module")
def flat(tmp_path_factory):
    """A plate 300 x 200 mm of 8 plies, for what is read before anything is meshed."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not installed: uv sync --extra mesh")
    path, found = plate(tmp_path_factory.mktemp("flat"), 300, 200)
    return path, found, pulled(found, 300, 200, QUASI, 1000)


# ------------------------------------------------------------------------------------------------------------------------ the request

def test_the_damage_is_read_with_the_plies_it_goes_through_from_the_side_it_is_on(flat):
    _, part_map, setup = flat
    through = read_damage(damage((150, 100), 30), setup, part_map)
    assert through.through and through.lost == 8 and through.said()["depth_mm"] == pytest.approx(1.0)
    part = read_damage(damage((150, 100), 30, {"plies": 3, "from": "side_b"}), setup, part_map)
    assert not part.through and [p.angle_deg for p in part.from_side()[:3]] == [45, 0, -45] and part.said()["depth_mm"] == pytest.approx(0.375)
    assert part.said()["from"] == "side_b" and through.said()["from"] is None


@pytest.mark.parametrize("asked, words", [
    ({"wall": "W9"}, "is not a wall of the part map"),
    ({"diameter_mm": 0}, "more than 0"),
    ({"diameter_mm": 250}, "250 mm across, and wall W1 is 200 mm"),
    ({"at_mm": [1, 2]}, "three numbers"),
    ({"depth": {"plies": 9, "from": "side_a"}}, "9 plies deep, and wall W1 has 8"),
    ({"depth": {"plies": 2, "from": "top"}}, "side_a or side_b"),
    ({"depth": "deep"}, '"through", or it is an object'),
    ({"shape": "square"}, "which it does not take"),
])
def test_a_damage_that_cannot_be_one_is_refused_in_a_sentence(flat, asked, words):
    _, part_map, setup = flat
    with pytest.raises(DamagedPartRefused, match=words.replace("(", r"\(")):
        read_damage({**damage((150, 100), 30), **asked}, setup, part_map)


def test_a_wall_whose_material_states_no_strength_is_refused(flat):
    _, part_map, setup = flat
    bare = {"id": "M1", "name": "Tape", "E1_MPa": 150e3, "E2_MPa": 9e3, "G12_MPa": 5e3, "nu12": 0.3}
    own = {**setup, "materials": [bare], "regions": [{**setup["regions"][0], "plies": [{**p, "material": "M1"} for p in setup["regions"][0]["plies"]]}]}
    with pytest.raises(DamagedPartRefused, match="states no strengths"):
        read_damage(damage((150, 100), 30), own, part_map)


@pytest.mark.parametrize("patch, words", [
    ({"steps": 9}, "9 steps cannot be cut in 8 plies"),
    ({"steps": 1}, "no ledge to bond to"),
    ({"steps": 3, "plies_per_step": 2}, "make 4 steps, not 3"),
    ({"step_length_mm": 6, "across_mm": 90}, "state one of the two"),
    ({"across_mm": 20}, "must be wider"),
    ({"step_length_mm": 14}, "does not fit"),
    ({"adhesive": {"shear_modulus_MPa": 800}}, "one of the two is stated"),
    ({"adhesive": {"name": "Super glue"}}, "not one of the film adhesives held here"),
    ({"bolts": 4}, "which it does not take"),
])
def test_a_patch_that_cannot_be_cut_or_bonded_is_refused_in_a_sentence(flat, patch, words):
    _, part_map, setup = flat
    with pytest.raises(DamagedPartRefused, match=words):
        read_patch(patch, read_damage(damage((150, 100), 30), setup, part_map), 0.0, 100.0)


def test_a_patch_is_cut_from_the_side_the_damage_is_on(flat):
    _, part_map, setup = flat
    found = read_damage(damage((150, 100), 30, {"plies": 3, "from": "side_b"}), setup, part_map)
    assert read_patch(None, found, 0.0, 100.0).cut_from == "side_b"
    with pytest.raises(DamagedPartRefused, match="take out the sound plies"):
        read_patch({"cut_from": "side_a"}, found, 0.0, 100.0)


# --------------------------------------------------------------------------------------------------------------------- the suggestion

def test_plies_go_to_the_steps_as_evenly_as_they_can_the_deeper_steps_the_thicker():
    assert even_groups(19, 19) == (1,) * 19
    assert even_groups(19, 6) == (3, 3, 3, 3, 3, 4)
    assert all(sum(even_groups(n, k)) == n for n in range(1, 40) for k in range(1, n + 1))


def test_every_value_stated_is_kept_and_every_other_is_suggested_with_a_reason(flat):
    _, part_map, setup = flat
    found = read_damage(damage((150, 100), 30), setup, part_map)
    whole = read_patch(None, found, 0.0, 100.0)
    assert set(whole.why) == {"adhesive", "bondline", "cut_from", "steps", "step_length"} and whole.groups == (1,) * 8
    stated = read_patch({"cut_from": "side_b", "steps": 4, "step_length_mm": 9.0, "adhesive": {"name": "FM 73", "thickness_mm": 0.15}}, found, 0.0, 100.0)
    assert stated.why == {} and stated.groups == (2,) * 4 and stated.step_length_mm == 9.0 and stated.cut_from == "side_b"
    assert stated.adhesive["name"] == "FM 73" and stated.adhesive["shear_strength_MPa"] == pytest.approx(4.9333 * PSI / 1e3, rel=1e-5)
    assert read_patch({"steps": 4, "across_mm": 90}, found, 0.0, 100.0).step_length_mm == pytest.approx((90 - 30) / 2 / 3)


def test_the_suggested_step_is_the_shortest_that_gives_nearly_what_the_longest_does_and_fits(flat):
    _, part_map, setup = flat
    found = read_damage(damage((150, 100), 30), setup, part_map)
    from dataclasses import replace

    patch = read_patch(None, found, 0.0, 1e6)
    limit = {size: damaged_part.hand_limit(replace(patch, step_length_mm=size), found, 0.0) for size in damaged_part.STEP_LENGTHS_MM}
    enough = [size for size, value in limit.items() if value >= damaged_part.ENOUGH * max(limit.values())]
    assert patch.step_length_mm == min(enough)
    # Where the edge leaves no room for a step a ply, more plies go to a step; where none fits, it says so.
    tight = read_patch(None, found, 0.0, 50.0)
    assert tight.reach_mm(found) < 50 and max(tight.groups) > 1 and "leaves no room" in tight.why["steps"]
    with pytest.raises(DamagedPartRefused, match="does not fit"):
        read_patch(None, found, 0.0, 18.0)


def test_a_published_panels_patch_comes_out_at_the_size_its_drawing_prints():
    """DOT/FAA/TC-24/38, drawings A-4 and A-5: a 3.50 in hole, a step of 0.25 in between each ply, 18 plies drawn, 12.00 in across."""
    assert 2 * (3.5 * 25.4 / 2 + 17 * 0.25 * 25.4) == pytest.approx(12.0 * 25.4)
    ply = damaged_part.Ply(MATERIAL, None, 0.0, 0.135 * 25.4e-3 / 18)
    found = damaged_part.Damage("W1", None, "R1", (0, 0, 0), 3.5 * 25.4, "side_a", 18, (ply,) * 18)
    patch = damaged_part.Patch("side_a", even_groups(18, 18), 0.25 * 25.4, {}, (), 0.0)
    assert 2 * patch.reach_mm(found) == pytest.approx(12.0 * 25.4)


@needs_gmsh
def test_a_tested_repaired_panel_lies_between_the_two_loads_its_answer_gives(tmp_path):
    """DOT/FAA/TC-24/38, panel 2 (Section 2.2.2, Table 1): 40 x 24 in, 19 plies of the text's order, 0.1448 in thick, a 3.50 in hole and a
    stepped patch drawn 12.00 in across. It broke at 7,777 microstrain, and the report puts a panel with its notch open at 4,000 to 6,000.
    The report's own material values are not public: IM7/8552's, the library's, stand in for them, and nothing here is fitted to the test.
    """
    length, width = 1016.0, 609.6
    order = [45, 45, 90, -45, 45, 0, 45, 90, -45, 0, 0, -45, 90, 45, 0, -45, 90, 45, 45]
    path, part_map = plate(tmp_path, length, width)
    setup = pulled(part_map, length, width, order, 1e6, ply_mm=0.1448 * 25.4 / 19, held=("bottom", "top"))
    hole = damage((length / 2, width / 2), 3.5 * 25.4)
    # Asked for by its size alone, the patch keeps a ply to a step and the size the drawing prints; so does the size an engineer may ask.
    found = read_damage(hole, setup, part_map)
    for across, step in ((12.0 * 25.4, 5.997), (10.7 * 25.4, 5.08)):
        patch = read_patch({"across_mm": across}, found, 0.0, width / 2)
        assert patch.groups == (1,) * 19 and patch.step_length_mm == pytest.approx(step, rel=1e-3) and 2 * patch.reach_mm(found) == pytest.approx(across)
    answer, _ = work_damage(path, part_map, setup, hole)
    assert answer["patch"]["steps"] == 19 and answer["patch"]["across_mm"] == pytest.approx(12.0 * 25.4, rel=1e-3)  # suggested, not asked for
    damaged, repaired = row(answer, "damaged"), row(answer, "repaired")
    assert 4000 < 1e6 * damaged["carries"]["strain"] < 6000
    assert repaired["adhesive"]["strain"] < 7777e-6 < repaired["carries"]["strain"] < row(answer, "undamaged")["carries"]["strain"]


def test_the_films_are_the_products_own_library():
    rows = {row["id"]: row for row in json.loads((REPO / "lib" / "adhesive-shear-data.json").read_text(encoding="utf-8"))}
    for ident, (name, strength, modulus) in FILMS.items():
        assert rows[ident]["name"] == name and rows[ident]["form"] == "film" and rows[ident]["table"] == 2
        assert [float(v) for v in rows[ident]["RTD"]] == [strength, modulus]
    assert set(FILMS) == {ident for ident, r in rows.items() if r["form"] == "film" and r["RTD"][1] != "**"}
    assert max(FILMS, key=lambda ident: FILMS[ident][1]) == damaged_part.SUGGESTED_FILM
    glue, why = read_adhesive({"name": "fm300", "shear_strength_MPa": 40})
    assert glue["shear_strength_MPa"] == 40 and glue["shear_modulus_MPa"] == pytest.approx(0.1150 * PSI, rel=1e-5) and set(why) == {"bondline"}


# ------------------------------------------------------------------------------------------------------------------- the load carried

def test_the_load_carried_is_the_one_its_own_pull_is_taken_at():
    """`load_carried` on a law whose answer is known: fibres that break at 2 + aim / 4, whose fixed point is 8 / 3."""
    found = lambda factor: {"carries": {"factor": factor}}  # noqa: E731
    _, got, limit = load_carried(lambda aim: ("s", found(2.0 if aim is None else 2.0 + aim / 4)), lambda: None)
    assert limit is None and got["carries"]["factor"] == pytest.approx(8 / 3, rel=0.02)


def test_a_wall_that_buckles_first_says_so_and_one_that_breaks_on_the_way_does_not():
    def wall(breaks):
        def at(aim):
            if aim is not None and aim >= 1.0:
                raise KernelError("buckles")
            return "s", {"carries": {"factor": breaks(aim or 0.0)}}
        return at

    _, _, limit = load_carried(wall(lambda aim: 5.0), lambda: 1.0)
    assert limit == 1.0
    # a wall bent as it is pushed: what it bends by grows as 1 / (1 - aim), so it breaks at (1 - aim) * 3 = aim, 0.75
    _, got, limit = load_carried(wall(lambda aim: 3.0 * (1 - aim)), lambda: 1.0)
    assert limit is None and got["carries"]["factor"] == pytest.approx(0.75, rel=0.03) and 0.75 < NEAR_BUCKLING


def test_a_load_no_fibre_holds_is_told_from_one_the_fibres_hold(flat):
    _, part_map, _ = flat

    def plies(angles):
        return read_setup(part_map, pulled(part_map, 300, 200, angles, 1000)).regions[0].plies

    along = np.array([1e5, 0.0, 0.0])
    assert held_by_matrix(plies([45, -45, -45, 45]), along)
    assert held_by_matrix(plies([90] * 4), along)
    assert not held_by_matrix(plies(QUASI), along) and not held_by_matrix(plies([0, 90, 90, 0]), along)
    assert not held_by_matrix(plies([45, -45, -45, 45]), np.array([0.0, 0.0, 1e5]))  # sheared, a +-45 laminate's fibres hold it


# -------------------------------------------------------------------------------------------------------------- against what is known

LAMINA = {"id": "M1", "name": "IM7/8552", "E1_MPa": 171420, "E2_MPa": 9080, "G12_MPa": 5290, "nu12": 0.32, "source": "NTRS 20070035071",
          "strengths_MPa": {"F1t": 2326.2, "F1c": 1200.1, "F2t": 62.3, "F2c": 199.8, "F6": 92.3}}
MEASURED = {2: 555.7, 4: 480.6, 6: 438.7, 8: 375.7, 10: 373.7}  # MPa, the same report's open-hole tests, hole diameter in mm


def by_formula(diameter: float) -> float:
    """The report's equation (12): the open-hole strength (MPa) of its laminate in a plate six diameters wide, its fibres read 0.75 mm
    from the hole's edge."""
    e1, e2, g12, nu12 = 171420.0, 9080.0, 5290.0, 0.32
    d = 1 - nu12**2 * e2 / e1
    q11, q22, q12, q66 = e1 / d, e2 / d, nu12 * e2 / d, g12
    a11, a12 = (3 * q11 + 3 * q22 + 2 * q12 + 4 * q66) / 8, (q11 + q22 + 6 * q12 - 4 * q66) / 8  # a quasi-isotropic laminate's own
    fibre = (q11 * a11 - q12 * a12) / (a11**2 - a12**2)  # the 0 degree ply's fibre stress over the laminate's
    narrow = (2 + (1 - 1 / 6) ** 3) / (6 * (1 - 1 / 6))
    x = diameter / (diameter + 2 * 0.75)
    return 2326.2 / (narrow * (2 + x**2 + 3 * x**4) * fibre)


@needs_gmsh
@pytest.mark.parametrize("diameter", [4, 10])
def test_an_open_hole_comes_to_the_published_rules_own_formula(tmp_path, diameter):
    width, length = 6.0 * diameter, 24.0 * diameter
    path, part_map = plate(tmp_path, length, width)
    angles = [90, 0, 45, -45] * 3
    ply = 0.131
    area = width * ply * 24
    setup = pulled(part_map, length, width, angles + angles[::-1], 100 * area, ply, material="M1", materials=[LAMINA])
    answer, _ = work_damage(path, part_map, setup, damage((length / 2, width / 2), diameter), repaired=False)
    strength = 100 * row(answer, "damaged")["carries"]["factor"]
    assert strength == pytest.approx(by_formula(diameter), rel=0.01)
    assert strength == pytest.approx(MEASURED[diameter], rel=0.06)
    assert row(answer, "damaged")["carries"]["from_middle_mm"] == pytest.approx(diameter / 2 + 0.75)
    assert [r["is"] for r in answer["states"]] == ["undamaged", "damaged"] and "patch" not in answer


def test_the_reports_formula_gives_the_strength_it_was_measured_from():
    assert by_formula(6) == pytest.approx(MEASURED[6], rel=0.002)


@pytest.fixture(scope="module")
def worked(tmp_path_factory):
    """A plate 300 x 200 mm with a hole of its own, its damage three plies deep from side B, pulled: the part, its answer and states."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not installed: uv sync --extra mesh")
    path, part_map = plate(tmp_path_factory.mktemp("worked"), 300, 200, ((240, 160, 12),))
    setup = pulled(part_map, 300, 200, QUASI, 40e3, held=("bottom", "top"))
    asked = damage((120, 90), 30, {"plies": 3, "from": "side_b"})
    answer, states = work_damage(path, part_map, setup, asked)
    return path, part_map, setup, asked, answer, states


def test_the_answer_has_the_three_states_the_patch_and_what_it_rests_on(worked):
    _, _, _, _, answer, _ = worked
    assert answer["schema"] == SCHEMA and [r["is"] for r in answer["states"]] == ["undamaged", "damaged", "repaired"]
    patch = answer["patch"]
    assert patch["cut_from"] == "side_b" and patch["plies"] == 3 and patch["across_mm"] == pytest.approx(30 + 4 * patch["step_length_mm"])
    assert [s["plies"][0]["ply"] for s in patch["each_step"]] == [8, 7, 6]  # counted from side A, cut from side B
    assert [s["plies"][0]["angle_degrees"] for s in patch["each_step"]] == [45, 0, -45]
    glue = row(answer, "repaired")["adhesive"]
    assert glue["factor"] == pytest.approx(patch["adhesive"]["shear_strength_MPa"] / glue["peak_shear_MPa"], rel=1e-4)
    assert row(answer, "repaired")["starts"]["factor"] <= glue["factor"]
    for r in answer["states"]:
        assert r["starts"]["factor"] <= r["carries"]["factor"] * (1 + 1e-9)
        for limit in (r["starts"], r["carries"]):
            assert limit["strain"] == pytest.approx(answer["at_damage"]["strain"] * limit["factor"], rel=1e-4)
            assert [load["id"] for load in limit["loads"]] == [load["id"] for load in answer["loads"]]
            for at, stated in zip(limit["loads"], answer["loads"], strict=True):
                assert at["force_N"] == pytest.approx([limit["factor"] * v for v in stated["force_N"]], rel=1e-4)
    (used,) = answer["materials"]  # with the values the solve took, so a report can print what nobody stated
    held = library_material(MATERIAL).lamina
    assert (used["id"], used["name"], used["nu12"]) == (MATERIAL, "IM7 / 8552", held.nu12)
    assert used["values_MPa"] == pytest.approx({"E1": held.E1 / 1e6, "E2": held.E2 / 1e6, "G12": held.G12 / 1e6, "G13": held.G12 / 1e6, "G23": held.E2 / 3e6,
                                                **{key: getattr(held.strengths, key) / 1e6 for key in ("F1t", "F1c", "F2t", "F2c", "F6")}}, rel=1e-5)
    assert used["assumed"] == ["G13", "G23"], "the record gives neither, so the solve's rule stands in for both"
    assert "NCAMP" in used["source"] and used["strength_basis"] == {
        "F1t": "Normalized mean", "F1c": "Derived lamina mean · normalized", "F2t": "Measured mean", "F2c": "Measured mean",
        "F6": "Measured mean, at 5 % strain"}
    assert any("assumption" in line for line in answer["basis"]) and answer["not_worked"]


def test_a_place_meshed_with_no_damage_in_it_answers_as_the_part_does(worked):
    path, part_map, setup, _, _, states = worked
    plain = solve_on_our_shell(path, part_map, setup).answer
    mine = states["undamaged"].solution.displacement[:, :3]
    # both are linear but for the pull, which a flat plate pulled in its plane does not feel
    assert 1e3 * np.linalg.norm(mine, axis=1).max() == pytest.approx(plain["displacement"]["largest_mm"], rel=2e-3)


def test_each_states_field_says_what_its_answer_does(worked):
    _, part_map, _, _, answer, states = worked
    for name, state in states.items():
        field = state_field(state, part_map, answer["criterion"])
        used = read_array(field["strength_used"]["percent"])
        elements = read_array(field["mesh"]["elements"])
        assert len(used) == len(elements) == row(answer, name)["elements"] and field["shows"] == {"state": name, "factor": 1.0}
        assert field["strength_used"]["largest_percent"] >= 100 / row(answer, name)["starts"]["factor"] * (1 - 1e-6) or name == "repaired"
        ply = read_array(field["strength_used"]["ply"])
        assert ply.min() >= 1 and ply.max() <= 8
        json.dumps(field, allow_nan=False)
    patch = states["repaired"].site.patch
    glue = read_array(field["adhesive_used"]["percent"])
    assert np.isfinite(glue[patch]).all() and np.isnan(glue[~patch]).all()
    assert field["adhesive_used"]["largest_percent"] == pytest.approx(100 / row(answer, "repaired")["adhesive"]["factor"], rel=1e-4), "the most drawn is the answer's limit"
    assert set(field["mesh"]["walls"]) == {"W1", "patch"}


def test_every_states_field_is_drawn_at_the_load_the_damaged_part_carries(worked):
    _, part_map, _, _, answer, states = worked
    factor = field_load(answer)
    assert factor == row(answer, "damaged")["carries"]["factor"]
    plain, field = (state_field(states["repaired"], part_map, answer["criterion"], f) for f in (1.0, factor))
    assert field["shows"] == {"state": "repaired", "factor": factor}
    for part, key, largest in (("strength_used", "percent", "largest_percent"), ("displacement", "mm", "largest_mm"), ("adhesive_used", "percent", "largest_percent")):
        assert field[part][largest] == pytest.approx(factor * plain[part][largest], rel=1e-6)
        assert read_array(field[part][key]) == pytest.approx(factor * read_array(plain[part][key]), rel=1e-5, nan_ok=True)
    assert field["strength_used"]["largest_percent"] == pytest.approx(100 / field["strength_used"]["lowest_ratio"], rel=1e-6)
    glue = read_array(field["adhesive_used"]["percent"])
    assert glue[field["adhesive_used"]["element"]] == np.nanmax(glue)


def test_a_ply_keeps_the_number_it_has_in_the_whole_wall(worked):
    """Under a step and in the patch a ply is named as the wall's drawing numbers it, not by its place in what is left there."""
    _, _, setup, _, answer, states = worked
    wall = [ply["angle_degrees"] for ply in setup["regions"][0]["plies"]]
    for state in answer["states"]:
        for limit in (state["starts"], state["carries"], state.get("near_supports")):
            if limit and limit.get("ply"):
                assert limit["plies"] == 8 and wall[limit["ply"] - 1] == limit["angle_degrees"], limit
    for state in states.values():
        assert [wall[k - 1] for k in state.lowest.ply.tolist()] == state.lowest.angle.tolist()


@needs_gmsh
def test_the_first_row_at_a_steps_end_follows_the_bending_of_the_plies_that_end_there(flat):
    """ADR-0237 amendment 7: the length is the beam's on an elastic foundation, worked here by hand for one ply across the fibres; plies no
    adhesive holds have their own thickness; and the row is a share of the thinner stack's."""
    _, part_map, setup = flat
    ply = read_setup(part_map, setup).regions[0].plies[0]
    E1, E2, nu12, t, k = ply.lamina.E1, ply.lamina.E2, ply.lamina.nu12, ply.thickness_m, 1e14
    across = E2 / (1 - nu12**2 * E2 / E1) * t**3 / 12
    assert end_length((ply,), k) == pytest.approx((4 * across / k) ** 0.25, rel=1e-6)
    assert end_length((ply, ply), k) == pytest.approx(2**0.75 * end_length((ply,), k), rel=1e-6)
    assert end_length((ply,) * 3, None) == pytest.approx(3 * t) and end_length((ply,), 1e6) == pytest.approx(t)


def test_a_repair_with_one_thin_ply_ending_at_a_step_reads_what_rows_four_times_shorter_do(tmp_path, monkeypatch):
    """ADR-0237 amendment 7. With one length for every repair, 0.4 mm, this one read its first crack 114 % and its load 24 % too high."""
    path, part_map = plate(tmp_path, 160, 120)
    asked = path, part_map, pulled(part_map, 160, 120, QUASI, 20e3), damage((80, 60), 24, {"plies": 3, "from": "side_a"}), {"step_length_mm": 8}
    answer, _ = work_damage(*asked)
    solved = damaged_part.solve_state
    monkeypatch.setattr(damaged_part, "solve_state", lambda *a, **k: solved(*a, **{**k, "finer": 4 * k.get("finer", 1.0)}))
    finer, _ = work_damage(*asked)
    for state in ("damaged", "repaired"):
        for limit in ("starts", "carries", "adhesive"):
            if limit in row(answer, state):
                assert row(answer, state)[limit]["factor"] == pytest.approx(row(finer, state)[limit]["factor"], rel=0.03), (state, limit)
    first = row(answer, "repaired")["starts"]
    assert first["factor"] < row(answer, "damaged")["starts"]["factor"]  # it cracks earlier with the patch, where a step ends
    assert first["beside_step"] is True and not any("beside_step" in row(answer, s)[at] for s in ("undamaged", "damaged") for at in ("starts", "carries"))
    assert any(line.startswith("Beside the end of a step") for line in answer["basis"])
    assert any(line.startswith("Where damage ends part of the way through") for line in answer["basis"])  # and without the patch (amendment 11)
    for state in ("damaged", "repaired"):  # and the answer has checked itself
        assert row(answer, state)["settle"]["settled"] and not any("has not settled" in line for line in answer["basis"])


def test_a_row_too_long_for_the_plies_that_end_there_is_said_not_to_have_settled(tmp_path, monkeypatch):
    path, part_map = plate(tmp_path, 160, 120)
    monkeypatch.setattr(damaged_part, "END_SHARE", 0.5)
    answer, states = work_damage(path, part_map, pulled(part_map, 160, 120, QUASI, 20e3), damage((80, 60), 24, {"plies": 3, "from": "side_a"}), {"steps": 1})
    settle = row(answer, "repaired")["settle"]
    assert not settle["settled"] and settle["moves"] > damaged_part.SETTLED and settle["load"] in ("starts", "carries", "adhesive")
    assert any("has not settled" in line for line in answer["basis"]) and answer["step_rows"] == damaged_part.STEP_ROWS
    assert "settle" not in row(answer, "undamaged")
    assert damaged_part.settle_check(states["repaired"], lambda: states["repaired"])["moves"] == 0


def test_a_part_and_its_mirror_answer_alike(worked):
    """The same damage counted from side A of the plate laid up the other way round is the plate seen from behind."""
    path, part_map, setup, asked, answer, _ = worked
    angles = [90, 0, 45, 0, 0, -45, 45, 90]
    one, _ = work_damage(path, part_map, pulled(part_map, 300, 200, angles, 40e3), {**asked, "depth": {"plies": 3, "from": "side_b"}}, repaired=False)
    two, _ = work_damage(path, part_map, pulled(part_map, 300, 200, angles[::-1], 40e3), {**asked, "depth": {"plies": 3, "from": "side_a"}}, repaired=False)
    for state in ("undamaged", "damaged"):
        for limit in ("starts", "carries"):
            assert row(one, state)[limit]["factor"] == pytest.approx(row(two, state)[limit]["factor"], rel=1e-3)
    assert row(one, "damaged")["starts"]["ply"] == 9 - row(two, "damaged")["starts"]["ply"]


def pressed(part_map: dict, length: float, width: float, kPa: float, ply_mm: float) -> dict:
    """The plate clamped on all four edges with a pressure on its side A."""
    out = pulled(part_map, length, width, QUASI, 1.0, ply_mm)
    out["supports"] = [{"id": "S1", "holds": "clamped", "on": [{"wall": "W1", "edge": edge["id"]} for edge in part_map["walls"][0]["edges"]]}]
    out["loads"] = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": kPa, "pushes_on": "side_a"}]
    return out


@needs_gmsh
def test_a_pressure_is_worked_only_while_the_wall_stays_near_its_plane(tmp_path):
    """A wall held round its edges that moves more than about half its thickness carries by stretching: a linear solve gives a load that is
    not the part's, and gave the damaged part more than the undamaged one."""
    path, part_map = plate(tmp_path, 120, 80)
    asked = damage((60, 40), 16, {"plies": 3, "from": "side_a"})
    thick, _ = work_damage(path, part_map, pressed(part_map, 120, 80, 100, 1.0), asked, repaired=False)
    for state in thick["states"]:
        assert 0 < state["moves_out_of_plane_mm"] < 0.5 * 8
    assert row(thick, "damaged")["of_undamaged"] < 1 and not any("stretches" in line for line in thick["basis"])
    with pytest.raises(DamagedPartRefused, match=r"it would move about [\d.]+ mm, [\d.]+ times its thickness.*not worked here yet"):
        work_damage(path, part_map, pressed(part_map, 120, 80, 100, 0.125), asked, repaired=False)


@needs_gmsh
def test_a_patch_held_flat_comes_to_the_hand_calculation(tmp_path, monkeypatch):
    """The engine's stepped lap holds the wall flat and takes a slice through the middle. The round patch solved in the part, every node
    held flat, must put the same peak shear in the adhesive, on the line through the middle along the load. The plies lie along the load
    and across it: a ply at an angle to it also ends with a shear sideways, which a slice leaves out (up to a tenth of the peak on a
    quasi-isotropic wall)."""
    path, part_map = plate(tmp_path, 600, 400)
    setup = pulled(part_map, 600, 400, [0, 90, 90, 0] * 2, 100e3, 0.25)
    ours = damaged_part.our_holds

    def flat_holds(model, stated, shell):
        found = ours(model, stated, shell)
        held = {(node, dof): 0.0 for node in range(int(model.mesh.elements[:, :4].max()) + 1) for dof in (2, 3, 4)}
        return found[0], {**held, **found[1]}, found[2]

    monkeypatch.setattr(damaged_part, "our_holds", flat_holds)
    answer, _ = work_damage(path, part_map, setup, damage((300, 200), 60))
    assert row(answer, "repaired")["adhesive"]["factor"] == pytest.approx(answer["patch"]["hand"]["factor"], rel=0.03)


@needs_gmsh
def test_a_thin_plate_pushed_buckles_at_the_load_its_own_buckling_solve_gives(tmp_path):
    path, part_map = plate(tmp_path, 300, 200)
    setup = pulled(part_map, 300, 200, QUASI, -20e3, held=("bottom", "top", "right"))
    answer, _ = work_damage(path, part_map, setup, damage((150, 100), 30), repaired=False)
    stated = {**setup, "analysis": "buckling"}
    buckling = solve_buckling(build_model(path, part_map, read_setup(part_map, stated), 15.0, None), read_setup(part_map, stated), part_map,
                              lambda _stage: None, time.monotonic()).answer["buckling"]["lowest_factor"]
    whole = row(answer, "undamaged")["carries"]
    assert whole["is"] == "buckling" and whole["factor"] == pytest.approx(buckling, rel=0.01)
    assert row(answer, "damaged")["carries"]["is"] == "buckling" and answer["at_damage"]["sense"] == "compression"


# ------------------------------------------------------------------------------------------------------------------------- what is refused

@needs_gmsh
@pytest.mark.parametrize("asked, words", [
    (damage((10, 100), 30), "an edge of wall W1 is 10 mm away"),
    (damage((225, 160), 24), "a hole of wall W1"),
    (damage((400, 100), 30), "its nearest point there is"),
])
def test_damage_at_an_edge_at_a_hole_or_off_the_wall_is_refused(worked, asked, words):
    path, part_map, setup, *_ = worked
    with pytest.raises(PartSolveRefused, match=words):
        work_damage(path, part_map, setup, asked)


@needs_gmsh
def test_where_no_patch_fits_the_damaged_part_is_still_answered_with_why(worked):
    path, part_map, setup, *_ = worked
    answer, states = work_damage(path, part_map, setup, damage((22, 100), 30))
    assert [r["is"] for r in answer["states"]] == ["undamaged", "damaged"] and "patch" not in answer and set(states) == {"undamaged", "damaged"}
    assert "does not fit" in answer["no_patch"] and row(answer, "damaged")["carries"]["factor"] > 0


def test_what_is_asked_is_read_before_anything_is_solved(flat):
    _, part_map, setup = flat
    asked = damage((100, 100), 20)
    read, patch = read_asked({"damage": asked, "patch": {"steps": 2}}, setup, part_map)
    assert read.diameter_mm == 20 and patch.steps == 2
    assert read_asked({"damage": asked, "repaired": False}, setup, part_map)[1] is None
    with pytest.raises(DamagedPartRefused, match="leave one of them out"):
        read_asked({"damage": asked, "patch": {"steps": 2}, "repaired": False}, setup, part_map)
    with pytest.raises(DamagedPartRefused, match="true or false"):
        read_asked({"damage": asked, "repaired": "no"}, setup, part_map)


@needs_gmsh
def test_a_hole_inside_the_damage_goes_with_it(worked):
    path, part_map, setup, *_ = worked
    answer, states = work_damage(path, part_map, setup, damage((240, 158), 24), repaired=False)
    assert row(answer, "damaged")["carries"]["factor"] < row(answer, "undamaged")["carries"]["factor"]
    assert not states["damaged"].site.model.holes
    with pytest.raises(DamagedPartRefused, match="only part of the way"):
        work_damage(path, part_map, setup, damage((240, 158), 24, {"plies": 2, "from": "side_a"}))


# ----------------------------------------------------------------------------------------------------------------------------- the job

@needs_gmsh
def test_the_job_writes_the_answer_and_a_field_for_each_state(worked, tmp_path):
    path, part_map, setup, asked, answer, _ = worked
    (tmp_path / "part.step").write_bytes(path.read_bytes())

    def run(request: dict) -> dict:
        (tmp_path / "request.json").write_text(json.dumps({"step": "part.step", "part_map": part_map, "setup": setup, **request}), encoding="utf-8")
        subprocess.run([sys.executable, "-m", "anisotropy_fea.damaged_part", str(tmp_path / "request.json"), "--out", str(tmp_path / "out"),
                        "--result", str(tmp_path / "result.json"), "--progress", str(tmp_path / "progress.json")], check=False, timeout=300)
        return json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))

    outcome = run({"damage": asked, "repaired": False})
    kept = {f"{what}_{state}" for what in ("field", "abaqus", "ansys") for state in ("undamaged", "damaged")}  # and the model files (ADR-0237 am. 5)
    assert outcome["status"] == "done" and set(outcome["outputs"]) == {OUTPUT_KEY, *kept}
    found = json.loads(Path(outcome["outputs"][OUTPUT_KEY]).read_text(encoding="utf-8"))
    # Gmsh does not draw the same mesh in two processes: the loads of the two agree to 2 in 10,000, not digit for digit
    assert row(found, "damaged")["carries"]["factor"] == pytest.approx(row(answer, "damaged")["carries"]["factor"], rel=1e-3)
    progress = json.loads((tmp_path / "progress.json").read_text(encoding="utf-8"))
    assert progress["done"] == progress["stages"] == ["check", "mesh", "undamaged", "damaged"]
    refused = run({"damage": {**asked, "diameter_mm": -1}})
    assert refused["status"] == "refused" and refused["message"] == "The damage's diameter_mm is more than 0"
