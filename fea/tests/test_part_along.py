"""A wall's elements laid along its plies' fibres past its holes and notches (`part_along`, ADR-0205 amendment 13)."""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np
import pytest
from test_plate_step import Drawn

from anisotropy_fea import part_along, part_damage, part_settle, part_solve
from anisotropy_fea.facet_shell import FacetShell
from anisotropy_fea.facet_softening import Splits, band_widths, longer_than_high
from anisotropy_fea.facet_steps import TooMuchWork
from anisotropy_fea.part_map import read_part_map

PLY = {"id": "M1", "name": "a ply", "E1_MPa": 140000, "E2_MPa": 9000, "G12_MPa": 5000, "nu12": 0.3,
       "strengths_MPa": {"F1t": 2000, "F1c": 1200, "F2t": 60, "F2c": 200, "F6": 90}}
ENERGIES = {"material": "M1", "fibre_tension_kj_m2": 80, "fibre_compression_kj_m2": 60, "matrix_mode_one_kj_m2": 0.3, "matrix_mode_two_kj_m2": 1.0}
LENGTH = min(2 * 0.3 * 9000 / 60**2, 2 * 1.0 * 5000 / 90**2)  # mm: what a split of these plies softens over


def plate(tmp_path, cut, angles=(0, 90, 90, 0), half=(30.0, 20.0), more=None):
    """A flat plate about the origin with `cut(occ)` taken out of it, pressed along x: its file, its map and its setup."""
    def draw(occ):
        sheet = occ.addRectangle(-half[0], -half[1], 0, 2 * half[0], 2 * half[1])
        away = cut(occ)
        sheet = occ.cut([(2, sheet)], away)[0][0][1] if away else sheet
        if more is not None:
            occ.fragment([(2, sheet)], more(occ))
        return sheet

    path = Drawn(tmp_path).write(draw, "plate.step")
    found = read_part_map(path)
    ends = {x: [{"wall": w["id"], "edge": e["id"]} for w in found["walls"] for e in w["edges"] if abs(e["centre_mm"][0] - x) < 1e-6]
            for x in (-half[0], half[0])}
    setup = {"schema": "anisotropy.part-setup.v1", "analysis": "progressive", "law": "crack band", "materials": [PLY], "fracture_energies": [ENERGIES],
             "regions": [{"id": "R1", "walls": [w["id"] for w in found["walls"]], "zero_degrees": [1, 0, 0],
                          "plies": [{"material": "M1", "angle_degrees": a, "thickness_mm": 0.15} for a in angles]}],
             "supports": [{"id": "S1", "on": ends[-half[0]], "holds": "held", "freedoms": ["x", "z", "ry"]}],
             "loads": [{"id": "L1", "is": "edge force", "on": ends[half[0]], "force_N": [-2400, 0, 0]}]}
    return path, found, setup


def hole(radius, x=0.0, y=0.0):
    return lambda occ: [(2, occ.addDisk(x, y, 0, radius, radius))]


def slot(occ, depth=5.0):
    """A slot 1 mm wide with a round end, cut `depth` mm in from the upper edge of a plate 40 wide."""
    return occ.fuse([(2, occ.addRectangle(-0.5, 20.5 - depth, 0, 1, depth))], [(2, occ.addDisk(0, 20.5 - depth, 0, 0.5, 0.5))])[0]


def model_of(path, found, setup, size=1.2):
    return part_solve.build_model(path, found, part_solve.read_setup(found, setup), size)


def reached(found):
    wall = found["walls"][0]
    along, across = np.array([1.0, 0, 0]), np.cross(np.asarray(wall["normal"], dtype=float), [1.0, 0, 0])
    return part_along.reaches(wall, np.asarray(wall["centre_mm"], dtype=float), along, across)


def test_a_split_starts_beside_a_hole_and_a_slot_and_nowhere_on_a_plain_plate(tmp_path):
    _, found, _ = plate(tmp_path, hole(5.0, y=2.0))
    tips, _ = reached(found)
    centre = float(found["walls"][0]["centre_mm"][1])
    up = float(np.sign(np.asarray(found["walls"][0]["normal"])[2]))
    assert sorted(round(up * tip.height + centre, 6) for tip in tips) == [-3.0, 7.0]
    assert all(tip.radius == pytest.approx(5.0) for tip in tips)
    assert {tip.beyond for tip in tips} == {1, -1}
    _, found, _ = plate(tmp_path, slot)
    tips, ends = reached(found)
    assert len(tips) == 1 and tips[0].radius == pytest.approx(0.5) and tips[0].beyond * tips[0].height < 0  # the wall goes on inward from it
    assert np.ptp(ends) == pytest.approx(40.0)
    tips, _ = reached(plate(tmp_path, lambda occ: [])[1])
    assert tips == []


def test_one_row_has_its_middle_where_the_split_runs_and_the_rows_are_low_beside_what_it_softens_over(tmp_path):
    model = model_of(*plate(tmp_path, hole(12.0)))
    rows = next(iter(model.along.values()))
    assert model.not_along is None
    assert rows.high <= part_along.SOFTENS_OVER * LENGTH * (1 + 1e-9) and rows.length == pytest.approx(2 * rows.high, rel=0.1)
    nodes, elements = model.mesh.nodes * 1e3, model.mesh.elements[:, :4]
    corners = nodes[elements][:, :, :2]
    middle = corners.mean(axis=1)
    row = (np.abs(middle[:, 1]) > 0.97 * 12.0) & (np.abs(middle[:, 1]) < 0.985 * 12.0) & (np.abs(middle[:, 0]) > 4)
    assert row.sum() >= 4 * math.floor((30 - 12) / rows.length)  # it runs from the hole to both ends, over and under
    assert np.ptp(corners[row][:, :, 1], axis=1) == pytest.approx(rows.high, rel=0.1)
    # finer where a finer mesh is asked, so a study's meshes differ
    finer = next(iter(model_of(*plate(tmp_path, hole(12.0)), size=0.3).along.values()))
    assert finer.high == pytest.approx(0.3)


def test_the_strip_bent_over_a_hole_is_laid_as_the_others_are(tmp_path):
    """Its centre of mass lies in the hole, not on the wall: it was left to the free mesher, whose skewed elements moved the load."""
    model = model_of(*plate(tmp_path, hole(10.0)))
    rows = next(iter(model.along.values()))
    corners = model.mesh.nodes[model.mesh.elements[:, :4]][:, :, :2] * 1e3
    middle = corners.mean(axis=1)
    over = (np.abs(middle[:, 0]) < 3) & (np.abs(middle[:, 1]) > 10) & (np.abs(middle[:, 1]) < 10 + 0.8 * rows.high)
    assert over.any() and over.sum() % 4 == 0  # two rows over it and two under it, column by column
    assert np.abs(corners[over][:, :, 0] - middle[over][:, None, 0]).max() < 0.55 * rows.length  # each column upright


def test_a_slots_rows_run_past_its_tip(tmp_path):
    model = model_of(*plate(tmp_path, slot))
    rows = next(iter(model.along.values()))
    tip = rows.tips[0]
    corners = model.mesh.nodes[model.mesh.elements[:, :4]] * 1e3 - rows.origin
    row = np.abs(corners.mean(axis=1) @ rows.across - tip.middle) < 1e-3
    assert np.ptp(corners[row] @ rows.along, axis=1).sum() == pytest.approx(60.0, rel=0.02)  # past the slot's tip, from end to end


def test_no_strip_ends_just_past_where_a_slots_round_end_begins(tmp_path, monkeypatch):
    # a line of the rows 0.03 mm from there squeezed an element flat, and the plate went back to rings and to a load a third too high
    path, found, setup = plate(tmp_path, lambda occ: slot(occ, 6.6))
    model = model_of(path, found, setup, 1.5)
    rows = next(iter(model.along.values()))
    assert np.abs(rows.lines * rows.across[1] + rows.origin[1] - (20.5 - 6.6)).min() < 1e-9
    monkeypatch.setattr(part_along, "CORNER", 0.0)
    assert "misshapen" in model_of(path, found, setup, 1.5).not_along


def test_the_elements_grow_away_from_a_hole_along_the_rows(tmp_path):
    model = model_of(*plate(tmp_path, hole(5.0)))
    rows = next(iter(model.along.values()))
    assert rows.high == pytest.approx(part_along.BESIDE_RADIUS * 5.0) and rows.length == pytest.approx(2 * rows.high, rel=0.1)
    corners = model.mesh.nodes[model.mesh.elements[:, :4]] * 1e3
    middle, long = corners.mean(axis=1), np.ptp(corners[:, :, 0], axis=1)
    row = np.abs(middle[:, 1] - 0.975 * 5.0) < 1e-3
    x, long = np.abs(middle[row, 0]), long[row]
    assert long[x < 6].max() < 1.15 * rows.length and long.max() == pytest.approx(1.2, rel=0.05)  # to the size asked
    order = np.argsort(x)
    assert (long[order][1:] / long[order][:-1]).max() < 1.15


def test_two_holes_near_each_other_share_their_even_rows_and_far_ones_do_not():
    near = part_along._lengths([(-3.0, 1.0), (2.0, 6.0)], 0.4, 1.2, 50.0)
    assert [at for at, long in near if long == 0.4] == [-3.0, 6.0]
    apart = part_along._lengths([(-3.0, 1.0), (11.0, 16.0)], 0.4, 1.2, 50.0)
    assert (6.0, pytest.approx(0.4 + part_along.GROWTH * 5)) in apart
    rows = part_along.Rows("W1", np.zeros(3), np.eye(3)[0], np.eye(3)[1], np.array([0.0, 1.0]), 0.4, 50.0, (), apart)
    assert rows.before(16.0) - rows.before(11.0) == pytest.approx(5 / 0.4) and rows.before(60.0) - rows.before(50.0) == pytest.approx(10 / 1.2)
    assert rows.before(6.0) - rows.before(1.0) == pytest.approx(math.log(0.9 / 0.4) / 0.1)


@pytest.mark.parametrize(("angles", "why"), [((15, -15, -15, 15), "right angle"), ((0, 45, -45, 90), "right angle")])
def test_where_the_layup_has_no_one_direction_the_answer_says_so(tmp_path, angles, why):
    model = model_of(*plate(tmp_path, hole(5.0), angles))
    assert model.along == {} and why in model.not_along
    said = part_damage.one_place_says("ultimate load", 70, model.not_along)
    assert "do not lie along the plies' fibres" in said and "may carry less" in said


def digests(tmp_path, path, found, setup) -> set:
    """The mesh and the laid walls in three processes, each with an order of its own: another memory, another hash seed."""
    (tmp_path / "asked.json").write_text(json.dumps([found, setup]))
    code = ("import json, sys; from pathlib import Path; from anisotropy_fea import part_solve as p; "
            "found, setup = json.loads(Path(sys.argv[2]).read_text()); "
            "model = p.build_model(Path(sys.argv[1]), found, p.read_setup(found, setup), 1.2); print(p.mesh_digest(model.mesh), *model.along)")
    return {subprocess.run([sys.executable, "-c", code, str(path), str(tmp_path / "asked.json")], capture_output=True, text=True, check=True,
                           env={**os.environ, "PYTHONHASHSEED": str(seed), "PADDING": "x" * 997 * seed}).stdout.strip() for seed in (1, 2, 3)}


def test_a_break_followed_in_rings_has_the_same_mesh_to_the_last_bit_at_every_run(tmp_path):
    """Gmsh numbers and smooths a mesh in an order that changes from process to process, and nodes a few millionths of a metre apart moved
    the load a plate gave way at by up to 3 % (ADR-0205 amendment 14)."""
    (found,) = digests(tmp_path, *plate(tmp_path, hole(5.0), (0, 45, -45, 90)))
    assert len(found.split()) == 1  # no wall in rows


def test_a_wall_in_rings_beside_one_in_rows_has_the_same_mesh_at_every_run_and_the_rows_stay_as_laid(tmp_path, monkeypatch):
    """A flange of an alloy, which does not split, on the edge of a web laid along its plies' fibres: its own hole is meshed in rings."""
    def flange(o):
        corner = [o.addPoint(*p) for p in ((-30, 20, 0), (30, 20, 0), (30, 20, 16), (-30, 20, 16))]
        wall = o.addPlaneSurface([o.addCurveLoop([o.addLine(a, b) for a, b in zip(corner, corner[1:] + corner[:1], strict=True)])])
        return o.cut([(2, wall)], [(2, o.addDisk(-12, 20, 8, 2.6, 2.6, zAxis=[0, 1, 0], xAxis=[1, 0, 0]))])[0]

    path, found, setup = plate(tmp_path, hole(4.0), more=flange)
    web, side = sorted((w["id"] for w in found["walls"]), key=lambda name: abs(next(w for w in found["walls"] if w["id"] == name)["normal"][1]))
    setup["materials"].append({**PLY, "id": "M2", "name": "an alloy", "E1_MPa": 71000, "E2_MPa": 71000, "G12_MPa": 26900,
                               "strengths_MPa": {"F1t": 480, "F1c": 480, "F2t": 480, "F2c": 480, "F6": 290}})
    setup["fracture_energies"].append({**dict.fromkeys(ENERGIES, 20), "material": "M2"})
    setup["regions"] = [{**setup["regions"][0], "walls": [web]},
                        {"id": "R2", "walls": [side], "zero_degrees": [1, 0, 0], "plies": [{"material": "M2", "angle_degrees": 0, "thickness_mm": 0.5}]}]
    (same,) = digests(tmp_path, path, found, setup)
    assert same.split()[1:] == [web]

    moved, smooth = [], part_solve._smoothed_in_order

    def watched(mesh, grids):
        before = [np.array(mesh.getNodes(2, surface)[1]) for surface in grids]
        smooth(mesh, grids)
        moved.extend(np.abs(np.array(mesh.getNodes(2, surface)[1]) - was).max(initial=0.0) for surface, was in zip(grids, before, strict=True))

    monkeypatch.setattr(part_solve, "_smoothed_in_order", watched)
    model = model_of(path, found, setup)
    assert model.along and len(moved) > 10 and max(moved) == 0.0


def test_a_ply_whose_fibres_break_before_it_splits_is_meshed_in_rings_and_nothing_is_said(tmp_path):
    path, found, setup = plate(tmp_path, hole(5.0))
    setup["materials"] = [{**PLY, "strengths_MPa": {"F1t": 1000, "F1c": 1000, "F2t": 900, "F2c": 900, "F6": 600}}]
    model = model_of(path, found, setup)
    assert model.along == {} and model.not_along is None


def test_beside_a_tip_a_split_begins_later_in_a_row_that_is_not_its_own(tmp_path):
    model = model_of(*plate(tmp_path, hole(10.0)))
    rows = next(iter(model.along.values()))
    at = [[4.0, 9.75, 0], [4.5, 9.75 - rows.high, 0], [3.5, 9.75 + 1.2 * rows.high, 0], [0.0, 10.1, 0], [28.0, 9.0, 0], [4.0, -9.75, 0]]
    assert part_along.harder(rows, np.array(at)).tolist() == [1.0, part_along.HARDER, part_along.HARDER, 1.0, 1.0, 1.0]


def test_the_plies_across_a_split_are_charged_by_its_length_not_the_elements(tmp_path):
    from anisotropy_engine.laminate import Ply

    lamina = part_solve.read_setup(*plate(tmp_path, hole(5.0))[1:]).regions[0].plies[0].lamina
    nodes = np.array([[0, 0, 0], [3, 0, 0], [3, 1, 0], [0, 1, 0]], dtype=float) * 1e-3
    from anisotropy_fea.facet_damage import section_of_plies
    plies = [Ply(material=lamina, angle_deg=a, thickness_m=1.5e-4) for a in (0.0, 90.0)]
    shell = FacetShell(nodes, np.array([[0, 1, 2, 3]]), np.zeros(1, dtype=int), (section_of_plies(plies, np.eye(2), plies),), np.array([[1.0, 0, 0]]))
    length = band_widths(shell, [plies], np.zeros(1, dtype=int))
    assert length[0, :, 2] == pytest.approx([1e-3, 3e-3])
    assert longer_than_high(shell, np.array([[1.0, 0, 0]]), length)[0] == pytest.approx([1.0, 3.0])
    assert longer_than_high(shell, np.zeros((1, 3)), length)[0] == pytest.approx([1.0, 1.0])


def test_a_wall_another_stands_on_is_laid_too(tmp_path):
    """A plate with a hole and a fin standing on it along x: its rows keep a line at the fin's foot, and the two meet node on node."""
    def fin(occ):
        line = occ.addLine(occ.addPoint(-30, 14, 0), occ.addPoint(30, 14, 0))
        return [entity for entity in occ.extrude([(1, line)], 0, 0, 12) if entity[0] == 2]

    path, found, setup = plate(tmp_path, hole(5.0), more=fin)
    assert len(found["walls"]) >= 2
    model = model_of(path, found, setup)
    assert model.along, model.not_along
    assert isinstance(part_damage.splits_of(model, _Shell(model)), Splits)


@dataclass(frozen=True)
class Followed:
    """What a followed part's solve hands on: its mesh, and the work it took."""
    model: object
    work: float = 1.0


def test_a_mesh_past_the_ceiling_is_made_in_rings_instead_and_it_is_said(tmp_path, monkeypatch):
    path, found, setup = plate(tmp_path, hole(5.0))
    monkeypatch.setattr(part_damage, "solve_progressive", lambda model, *_: Followed(model))
    laid = part_solve.solve(path, found, setup, element_size_mm=1.2, most_elements=30_000).model
    assert laid.along and laid.not_along is None
    rings = part_solve.solve(path, found, setup, element_size_mm=1.2, most_elements=len(laid.mesh.elements) - 1).model
    assert rings.along == {} and "a solve here takes at most" in rings.not_along


def test_a_solve_past_its_work_is_made_in_rings_instead_and_it_is_said_however_fast_the_clock_runs(tmp_path, monkeypatch):
    """Work decides which mesh answers, and no clock (ADR-0205 amendment 14): over it, rings, with the work of both; and past a job's own
    time, or a study's work, no mesh answers in the other's place."""
    path, found, setup = plate(tmp_path, hole(5.0))

    def followed(model, stated, part_map, stage, began, most_work=None):
        stage("plies soften")
        if most_work is not None and most_work < 7.0:
            raise TooMuchWork(7.0)
        return Followed(model)

    def solve(**more):
        return part_solve.solve(path, found, setup, element_size_mm=1.2, **more)

    monkeypatch.setattr(part_damage, "solve_progressive", followed)
    clock, late = part_solve.time.perf_counter, [0.0]
    monkeypatch.setattr(part_solve.time, "perf_counter", lambda: clock() + late[0])
    for late[0] in (0.0, 1e6):
        assert solve(most_elements=30_000).model.along
    monkeypatch.setattr(part_solve, "ALONG_WORK", 6.0)
    for late[0] in (0.0, 1e6):
        rings = solve(most_elements=30_000)
        assert rings.model.along == {} and "more work" in rings.model.not_along and rings.work == 8.0
    assert solve().model.along  # with no job's ceiling there is no job's work
    with pytest.raises(TooMuchWork):
        solve(most_elements=30_000, most_work=6.0)
    with pytest.raises(part_solve.OutOfTime):
        solve(most_elements=30_000, until=clock() + late[0] - 1.0)


def test_a_job_of_several_solves_takes_rings_and_says_so_only_where_the_elements_would_have_been_laid(tmp_path):
    path, found, setup = plate(tmp_path, hole(5.0))
    stated = part_solve.read_setup(found, setup)
    rings = part_solve.build_model(path, found, stated, 1.2, in_rings=part_solve.IN_TURN)
    assert rings.along == {} and rings.not_along == part_solve.IN_TURN
    said = part_damage.one_place_says("ultimate load", 70, rings.not_along)
    assert "since a job that solves the part several times over does not have the time for it, so a split along the fibres is held back" in said
    whole = plate(tmp_path, lambda occ: [])
    assert part_solve.build_model(whole[0], whole[1], part_solve.read_setup(*whole[1:]), 4.0, in_rings=part_solve.IN_TURN).not_along is None


def a_pull(size, along, not_along, force=1000.0, work=1.0):
    """What a pull's study asks of a solve: its model, its setup and its answer, on a mesh of this size."""
    model = SimpleNamespace(element_size_mm=size, across=0, round_a_hole=64, along=along, not_along=not_along, laid_across={})
    found = {"raised": "moves", "moved": [{"largest_force_n": force, "at_move_mm": 1.0}], "stopped": "gave way", "element_needed_mm": None, "break_starts_at_one_place": True,
             "may_read_high_measured_percent": 70, "law": "crack band"}
    region = SimpleNamespace(walls=("W1",), plies=(1, 2, 2, 1))
    return SimpleNamespace(model=model, work=work, setup=SimpleNamespace(regions=(region,), analysis="progressive"),
                           answer={"seconds": 1.0, "mesh": {"elements": 100, "element": part_settle.OUR_ELEMENT}, "progressive": found, "checks": [{"name": "ultimate load", "says": "", "settled": False}]})


@pytest.mark.parametrize(("laid", "why"), [(True, None), (False, "laid along them the solve would take more work than it is given here")])
def test_a_pulls_further_meshes_are_laid_as_its_first_and_share_its_work(monkeypatch, laid, why):
    """A first mesh that took more than its work along the fibres is not tried along them again at the next size; and the coarser meshes of
    one laid along them are given what the first left of the pull's work, not each its own."""
    monkeypatch.setattr(part_damage, "pulled_words", lambda *_, **__: "")
    rows = {"W1": SimpleNamespace(high=1.0)} if laid else {}
    first, asked = a_pull(1.0, rows, why, work=0.6 * part_settle.PULL_STOP_WORK), []

    def run(step, part_map, setup, size, workdir, ccx, most, stage, **more):
        asked.append(more.get("in_rings"))
        assert more["most_work"] == pytest.approx(0.4 * part_settle.PULL_STOP_WORK - (len(asked) - 1))
        if laid:
            raise TooMuchWork(more["most_work"])
        return a_pull(size, rows, why)

    wall = {"id": "W1", "area_mm2": 2400.0, "holes": []}
    found = part_settle.settle_pull(first, run, "p.step", {"walls": [wall]}, {}, None, None, 30_000, None).answer["progressive"]
    if laid:
        assert asked == [None] and [m["size_mm"] for m in found["meshes"]] == [1.0]
    else:
        assert asked == [why, why] and len(found["meshes"]) == 3


def test_a_break_beside_the_hole_is_told_from_one_at_the_grip(tmp_path):
    rows = next(iter(model_of(*plate(tmp_path, hole(5.0))).along.values()))
    assert part_along.beside_a_tip(rows, [1.0, 5.2, 0]) and part_along.beside_a_tip(rows, [-4.0, -4.9, 0])
    assert not part_along.beside_a_tip(rows, [29.0, 5.0, 0]) and not part_along.beside_a_tip(rows, [0.0, 19.0, 0])


class _Shell:
    def __init__(self, model):
        self.nodes, self.elements = model.mesh.nodes, model.mesh.elements[:, :4]
        self.element_count = len(self.elements)


def slots(occ, apart=0.0):
    """Two slots 5 mm deep, one in from each side edge, `apart` mm from straight opposite."""
    low = slot(occ)
    occ.mirror(low, 0, 1, 0, 0)
    occ.translate(low, apart, 0, 0)
    return slot(occ) + low


def half_round(occ):
    """A wide round notch in from each side edge: less deep than it is wide."""
    return [(2, occ.addDisk(0, y, 0, 5, 5)) for y in (-20, 20)]


@pytest.mark.parametrize(("cut", "angles", "half", "checked"), [
    (hole(5.0), (0, 90, 90, 0), (100.0, 20.0), True), (hole(5.0), (0, 90, 90, 0), (110.0, 20.0), False),
    (hole(5.0), (0, 0, 0, 0), (50.0, 20.0), True), (hole(5.0), (0, 0, 0, 0), (60.0, 20.0), False),
    (hole(5.0), (90, 0, 0, 90), (30.0, 20.0), True), (hole(5.0), (0, 0, 90, 90), (30.0, 20.0), False),
    (hole(5.0), (90, 90, 0, 90, 90), (30.0, 20.0), False), (hole(5.0), (90, 90, 90, 90), (30.0, 20.0), False),
    (slots, (0, 90, 90, 0), (30.0, 20.0), True), (lambda occ: slots(occ, 8.0), (0, 90, 90, 0), (30.0, 20.0), False),
    (half_round, (0, 90, 90, 0), (30.0, 20.0), False), (slot, (0, 90, 90, 0), (30.0, 20.0), False),
    (lambda occ: hole(4.0, x=-20.0)(occ) + hole(4.0, x=20.0)(occ), (0, 90, 90, 0), (50.0, 20.0), False)])
def test_only_the_kinds_of_plate_held_against_a_calculation_are_said_to_read_so_close(tmp_path, cut, angles, half, checked):
    path, found, setup = plate(tmp_path, cut, angles=angles, half=half)
    rows = model_of(path, found, setup).along
    assert len(rows) == 1 and next(iter(rows.values())).checked is checked


def test_a_plate_pressed_along_and_loaded_in_another_way_too_is_not_said_to_read_so_close(tmp_path):
    """Pulled across as well, bent, or with a second support, no plate was held against a calculation."""
    path, found, setup = plate(tmp_path, hole(5.0))
    main, held = setup["loads"][0], setup["supports"][0]
    side = [{"wall": w["id"], "edge": e["id"]} for w in found["walls"] for e in w["edges"] if abs(e["centre_mm"][1] - 20) < 1e-6]
    for more in ({"loads": [main, {"id": "L2", "is": "edge force", "on": side, "force_N": [0, 1440, 0]}]},
                 {"loads": [main, {"id": "L2", "is": "pressure", "on": [w["id"] for w in found["walls"]], "pressure_kPa": 0.001, "pushes_on": "side_a"}]},
                 {"loads": [{**main, "force_N": [-2400, 100, 0]}]},
                 {"supports": [held, {"id": "S2", "on": side, "holds": "held", "freedoms": ["z"]}]}):
        rows = model_of(path, found, {**setup, **more}).along
        assert rows and not any(one.checked for one in rows.values()), more


def test_a_stack_of_two_materials_that_bends_as_it_is_pressed_is_not_said_to_read_so_close(tmp_path):
    path, found, setup = plate(tmp_path, hole(5.0))
    setup["materials"] = [PLY, {**PLY, "id": "M2", "name": "another"}]
    setup["fracture_energies"] = [ENERGIES, {**ENERGIES, "material": "M2"}]
    for of, checked in ((("M1", "M1", "M1", "M2"), False), (("M1", "M2", "M2", "M1"), True)):
        setup["regions"][0]["plies"] = [{**ply, "material": m} for ply, m in zip(setup["regions"][0]["plies"], of, strict=True)]
        assert next(iter(model_of(path, found, setup).along.values())).checked is checked
