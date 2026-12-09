"""A plate's mesh, refined until its answer and its largest deflection settle (ADR-0030 amendment 17): the mesh laid at each size, the
rule run on the answers made-up plates gave, the estimate against a mesh of 14,400 elements, the corner of a simply supported laminate
that bends and twists together, where the answer has no finite value (ADR-0108 amendment 8), the series and its limit, the mesh written
into the spec, the run's quality rows, and what the answer and its sentences say of a study that settled, of one that did not and of one
that met such a corner."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from anisotropy_fea import hole_study as hs
from anisotropy_fea import plate_study as ps
from anisotropy_fea.explain import fact_sheet, result_sentences
from anisotropy_fea.fields import field_data, plate_not_known, plate_summary, run_answer
from anisotropy_fea.intake import FORM_VERSION, build_specs, check_form, designation_for, read_values
from anisotropy_fea.qa import mesh_check, plate_check, plate_watch_check, second_solver_check
from anisotropy_fea.spec import parse_spec, to_si

LABELS = {"length": "mm", "force": "N", "stress": "MPa"}
# A made-up square plate of IM7/8552, 200 mm a side, under a uniform 0.03 MPa, its four edges simply supported and held in their own
# plane along them (the hard support: each edge held across it and along it out of the plane, and turning about itself), on the form's
# 25 mm elements.
HARD = [{"region": "Edge-Left", "dofs": [2, 3, 4]}, {"region": "Edge-Right", "dofs": [2, 3, 4]},
        {"region": "Edge-Bottom", "dofs": [1, 3, 5]}, {"region": "Edge-Top", "dofs": [1, 3, 5]}]
PLATE = dict(test="plate", input="plate", library="im7-8552", angles=[45, 0, -45, 90], symmetric="yes", length=200.0, width=200.0,
             element_size=25.0, supports=HARD, loads=[{"region": "Face", "pressure": 0.03}], nonlinear_geometry=False)
ONE_WAY = dict(PLATE, angles=[0, 0, 0, 0])  # every ply along the plate: D16 and D26 are nought, the corners keep a finite stress

# Solved by our kernel alone on 2026-12-08: on each mesh, by its columns and rows, the answer (the factor the verdict reads, or with no
# criterion the largest sigma_1 over the plate, MPa), the largest deflection (mm), where the answer is read (mm) and whether beside a
# corner of the supports. The first meshes are those the study asks for, in its order; the last of the one-way plate's is 120 by 120,
# 1.5^3 finer than the mesh it settles on, which the estimates are judged against. The quasi-isotropic plate's are those it asks for
# with a limit of 3,000 elements: five from the mesh as built, then the three that end at the finest size the limit allows. With no
# criterion the one-way plate's peak is reached at the four centroids round its middle alike, and is named at the lowest of them
# (`plate_study._peak_of`), which machine solves it.
CASES = {
    "[0]4s": (ONE_WAY, {
        8: (2.10008275868791, 14.919639340982592, (37.5, 87.5), False), 12: (2.0262996819379056, 14.961878866417848, (41.667, 91.667), False),
        18: (2.0115741504299454, 14.982423916825795, (38.889, 94.444), False), 28: (2.00119863100807, 14.992403240340845, (39.286, 96.429), False),
        40: (1.9982093406218986, 14.996039698885372, (42.5, 97.5), False), 120: (1.9940368291228179, 14.999166717608796, (40.833, 99.167), False)}),
    "[0]4s with no criterion": (dict(ONE_WAY, criteria="none"), {
        8: (408.3732952974597, 14.919639340982592, (87.5, 87.5), False), 12: (417.0189303121759, 14.961878866417848, (91.667, 91.667), False),
        18: (420.80409190912553, 14.982423916825795, (94.444, 94.444), False), 28: (422.5675250981919, 14.992403240340845, (96.429, 96.429), False),
        40: (423.19892516225855, 14.996039698885372, (97.5, 97.5), False), 120: (423.73732421178653, 14.999166717608796, (99.167, 99.167), False)}),
    "[45/0/-45/90]s": (PLATE, {
        8: (2.297213304385841, 11.139758210202345, (187.5, 12.5), True), 12: (1.9642790428509618, 11.198262671277414, (191.667, 8.333), True),
        18: (1.7050568851489507, 11.227484438685567, (194.444, 5.556), True), 28: (1.4755017850582748, 11.243440783851849, (196.429, 3.571), True),
        40: (1.3192803500154735, 11.250228539257316, (197.5, 2.5), True), 24: (1.5505249905485043, 11.239100539632387, (195.833, 4.167), True),
        36: (1.3630993322682277, 11.248599983382585, (197.222, 2.778), True), 54: (1.2040164662235784, 11.253648309441433, (198.148, 1.852), True)}),
}
LIMIT = 3000  # the quasi-isotropic plate's element limit in these tests: its series is solved in under two seconds


def spec_of(values: dict, folder: Path):
    """The spec the product's path builds from a plate screen's values, and its text."""
    path = folder / "values.json"
    path.write_text(json.dumps({"form_version": FORM_VERSION, "criteria": "all", **values}), encoding="utf-8")
    checked = check_form(read_values(path))
    text, _ = build_specs(checked, designation_for(checked, folder / "no-coupons"), path.name)
    return to_si(parse_spec(text)), text


def recorded(solves: dict):
    """The study's solve from the recorded answers."""
    def solve(level):
        assert level.mesh.nx == level.mesh.ny
        factor, deflection, xy, corner = solves[level.mesh.nx]
        return {"factor": factor if level.output.fpf_criteria else ps.Peak(factor), "deflection": deflection, "xy": list(xy), "corner": corner}
    return solve


def summary_of(spec, folder: Path, criteria: tuple[str, ...] | None = None) -> dict:
    from anisotropy_fea.abaqus_reader import read_deck
    from anisotropy_fea.femodel import build_model
    from anisotropy_fea.kernel import solve_deck
    from anisotropy_fea.units import deck_units_of
    from anisotropy_fea.write_abaqus import write_abaqus

    (folder / "deck.inp").write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(folder / "deck.inp", deck_units_of(spec.units))
    return field_data(deck, solve_deck(deck), spec.units, criteria=criteria)["summary"]


def at_mesh(spec, chosen: dict):
    return spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"nx": chosen["nx"], "ny": chosen["ny"]})})


# ------------------------------------------------------------------------------------------------------------- the meshes

def test_each_size_lays_an_even_count_as_the_form_would_and_keeps_a_drawn_region_on_node_lines(tmp_path):
    """The form lays a plate from a size: as many columns and rows as the size goes into the width and the length. The study does so at
    each size, to an even count, so the plate keeps a node line through its middle, and where a count near it keeps every drawn
    region's sides on node lines, that count, so a patch covers the same area on every mesh."""
    spec, _ = spec_of(PLATE, tmp_path)
    assert ps.applies(spec) and (spec.mesh.nx, spec.mesh.ny) == (8, 8)
    assert ps.counts(spec, ps.size_of(spec)) == (8, 8) and ps.size_of(spec) == pytest.approx(0.025)  # metres: the spec is in SI
    assert [ps.counts(spec, ps.size_of(spec) / hs.RATIO**k) for k in range(5)] == [(8, 8), (12, 12), (18, 18), (28, 28), (40, 40)]
    patched, _ = spec_of(dict(PLATE, regions=[{"name": "Patch", "x0": 50.0, "x1": 150.0, "y0": 75.0, "y1": 125.0}]), tmp_path)
    assert ps.applies(patched)
    for k in range(6):
        nx, ny = ps.counts(patched, ps.size_of(spec) / hs.RATIO**k)
        assert nx % 2 == 0 and ny % 2 == 0
        assert all(ps.on_line(x, 0.2, nx) for x in (0.05, 0.15)) and all(ps.on_line(y, 0.2, ny) for y in (0.075, 0.125)), (k, nx, ny)
    assert ps.counts(patched, ps.size_of(spec) / hs.RATIO) == (12, 16)  # 12 rows would cut the patch at 4.5 rows; 16 is the nearest even that does not
    assert ps.nearest(200.0, 25.0, lambda n: False) == 8  # a region no count near it keeps (a sliver at a corner): the nearest even count


def test_the_study_applies_to_a_plate_loaded_out_of_its_plane_on_columns_and_rows_and_to_nothing_else(tmp_path):
    spec, _ = spec_of(PLATE, tmp_path)
    assert ps.out_of_plane(spec) and ps.applies(spec)
    pulled = spec.model_copy(update={"supports": [*spec.supports, spec.supports[0].model_copy(update={"dofs": [1], "value": 0.001})]})
    assert not ps.out_of_plane(pulled) and not ps.applies(pulled)  # an edge moved along the plate loads it in its plane
    seeded = spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"y_seeds": [4, 4]})})
    assert not ps.applies(seeded)  # rows the engineer seeded as Abaqus would: the mesh is theirs
    assert ps.settle(seeded)["applies"] is False and ps.settle(seeded)["solves"] == []


# ------------------------------------------------------------------------------------------------------------- the rule

@pytest.mark.parametrize("case", ["[0]4s", "[0]4s with no criterion"])
def test_on_a_plate_whose_stress_is_regular_the_rule_settles_and_each_estimate_covers_the_error_left(case, tmp_path):
    """The rule run on the answers each mesh gave, with nothing solved: five meshes, settled on 40 by 40, and the estimate of each
    quantity is over the error its last value has against a mesh of 120 by 120. The deflection shows an order of 1.97, so its formal
    second order is confirmed and takes the factor of 1.25; the answer has none and takes 3."""
    values, solves = CASES[case]
    spec, _ = spec_of(values, tmp_path)
    study = ps.settle(spec, recorded(solves))
    *asked, finest = solves
    assert [e["nx"] for e in study["solves"]] == asked and [e["ny"] for e in study["solves"]] == asked
    assert study["settled"] and not study["corner"] and not study["at_the_limit"] and study["left"] < hs.SETTLED
    assert study["mesh"] == {"size": pytest.approx(0.025 / hs.RATIO**4), "nx": 40, "ny": 40, "elements": 1600}  # the size asked for
    assert study["first"] == {"size": pytest.approx(0.025), "nx": 8, "ny": 8, "elements": 64}
    last, (best, deepest, _, _) = study["series"][-1], solves[finest]
    assert abs(last["factor"] - best) / best < study["estimate"]["answer"]["left"]
    assert abs(last["deflection"] - deepest) / deepest < study["estimate"]["deflection"]["left"]
    assert study["estimate"]["answer"]["safety"] == hs.SAFETY_UNSURE
    assert study["estimate"]["deflection"]["safety"] == hs.SAFETY and study["estimate"]["deflection"]["order"] == pytest.approx(1.965, abs=1e-3)
    assert study["on"] == ("peak" if "no criterion" in case else "factor")
    assert len(study["watch"]) == 4 and all(w["covered"] for w in study["watch"] if w["estimate"] is not None)


def test_the_formal_order_of_a_plates_deflection_is_stated_with_the_others_and_its_answer_has_none():
    assert hs.FORMAL_ORDERS[ps.DEFLECTION] == 2.0 and ps.ANSWER not in hs.FORMAL_ORDERS


@pytest.mark.parametrize("case", CASES)
def test_the_kernel_still_gives_each_plate_its_recorded_first_mesh(case, tmp_path):
    """Ties the recorded series to the kernel as it is: a change that moves the first answer means the plates are solved again."""
    values, solves = CASES[case]
    spec, _ = spec_of(values, tmp_path)
    first = next(iter(solves))
    assert (spec.mesh.nx, spec.mesh.ny) == (first, first)
    found = ps.answer_and_deflection(spec)
    factor, deflection, xy, corner = solves[first]
    assert found["factor"] == pytest.approx(factor, rel=2e-6) and found["deflection"] == pytest.approx(deflection, rel=2e-6)
    assert found["xy"] == pytest.approx(list(xy), abs=1e-3) and found["corner"] is corner


# ------------------------------------------------------------------------------------------------------------- the corner

def test_a_peak_reached_at_mirrored_points_is_named_at_the_same_one_whatever_the_last_digit_says():
    """Four centroids round a plate's middle with the same largest stress, the last digit of each as round-off left it on one machine
    or another: the peak is named nearest the middle, then lowest y, then lowest x, in any order and with any of them a hair larger. A
    value larger by more than round-off is named where it is."""
    import numpy as np

    nodes = np.array([[0.0, 0.0], [200.0, 200.0]])
    mirrored = [(408.3732952974597, 1, (112.5, 112.5)), (408.37329529745975, 2, (87.5, 112.5)), (408.3732952974596, 3, (112.5, 87.5)),
                (408.3732952974597, 4, (87.5, 87.5)), (400.0, 5, (100.0, 100.0))]
    for order in (mirrored, mirrored[::-1], mirrored[2:] + mirrored[:2]):
        peak, e, xy = ps._peak_of(order, nodes)
        assert (e, tuple(xy)) == (4, (87.5, 87.5)) and peak == pytest.approx(408.3732952974597, rel=1e-15)
    peak, e, xy = ps._peak_of([*mirrored, (408.38, 6, (12.5, 187.5))], nodes)
    assert (peak, e, tuple(xy)) == (408.38, 6, (12.5, 187.5))


def test_a_laminate_that_bends_and_twists_together_grows_without_limit_at_a_simply_supported_corner(tmp_path):
    """ADR-0108 amendment 8. The quasi-isotropic plate, simply supported: its answer is read beside the corner at (200, 0) on every mesh,
    a smaller element from it each time, and its factor falls at every step, 2.30 on the mesh as built to 1.20 on the finest the limit
    allows, at an order of 0.4, too slow and too steady to be a mesh closing on a value. Its largest deflection closes all the same (an
    error left of 0.15 %). The same plate with every ply along it, whose D16 and D26 are nought, reads its answer far from any corner
    and settles. The study says the answer grows at a corner; it never calls the last factor the answer."""
    spec, _ = spec_of(PLATE, tmp_path)
    study = ps.settle(spec, most=LIMIT)
    assert [e["nx"] for e in study["solves"]] == [8, 12, 18, 28, 40, 24, 36, 54]
    for entry in study["solves"]:
        factor, deflection, xy, corner = CASES["[45/0/-45/90]s"][1][entry["nx"]]
        assert entry["factor"] == pytest.approx(factor, rel=1e-9) and entry["deflection"] == pytest.approx(deflection, rel=1e-9)
        assert entry["corner"] is corner and entry["xy"] == pytest.approx(list(xy), abs=1e-3)
    assert study["at_the_limit"] and not study["settled"] and study["corner"]
    assert [e["elements"] for e in study["series"]] == [576, 1296, 2916] and study["where"] == pytest.approx([198.148, 1.852], abs=1e-3)
    assert study["estimate"]["answer"]["order"] == pytest.approx(0.404, abs=1e-3) and study["estimate"]["answer"]["left"] > 1.0
    assert hs.settled(study["estimate"]["deflection"]) and study["estimate"]["deflection"]["left"] == pytest.approx(0.00153, abs=1e-5)
    one_way = ps.settle(spec_of(ONE_WAY, tmp_path)[0], recorded(CASES["[0]4s"][1]))
    assert one_way["settled"] and not any(e["corner"] for e in one_way["solves"])


def test_a_corner_that_grows_is_found_only_when_three_meshes_in_a_row_read_it_there_and_each_moves_toward_failure():
    def entry(factor, corner=True):
        return {"factor": factor, "corner": corner}

    assert ps.at_a_corner([entry(2.3), entry(1.96), entry(1.71)])
    assert not ps.at_a_corner([entry(2.3), entry(1.96), entry(1.97)])  # turned back
    assert not ps.at_a_corner([entry(2.3), entry(1.96, False), entry(1.71)])  # one mesh read it elsewhere
    assert not ps.at_a_corner([entry(1.96), entry(1.71)])  # two meshes do not show a trend
    assert ps.at_a_corner([entry(ps.Peak(400.0)), entry(ps.Peak(430.0)), entry(ps.Peak(470.0))])  # with no criterion, the peak rising
    assert not ps.at_a_corner([entry(ps.Peak(470.0)), entry(ps.Peak(430.0)), entry(ps.Peak(400.0))])


def test_a_corner_that_grows_leaves_the_answer_not_known_from_this_model_and_its_sentences_and_checks_say_why(tmp_path):
    """The quasi-isotropic plate's run: the fields on the finest mesh the limit allows read the study's last factor, the answer is not
    known, and the sentences name the corner, keep the settled deflection, and say the support decides it, without the held edge's advice
    to solve again on a smaller element, which the run has done. The quality rows warn."""
    spec, _ = spec_of(PLATE, tmp_path)
    study = ps.settle(spec, recorded(CASES["[45/0/-45/90]s"][1]), most=LIMIT)
    summary = summary_of(at_mesh(spec, study["mesh"]), tmp_path)
    assert summary["verdict"]["factor"] == pytest.approx(study["series"][-1]["factor"], rel=1e-9)
    summary["plate_study"] = plate_summary(study, spec.units)
    assert summary["plate_study"]["corner"] and summary["plate_study"]["mesh"] == {"size": pytest.approx(study["mesh"]["size"] * 1000), "nx": 54,
                                                                                   "ny": 54, "elements": 2916}
    assert 200 / 55 < summary["plate_study"]["mesh"]["size"] < 200 / 54  # the finest size the limit allows, which lays 54 by 54
    assert plate_not_known(summary) and run_answer(summary)["not_known"] is True
    said = " ".join(result_sentences(fact_sheet(summary, {}, "mm-N-MPa", LABELS)))
    assert "reads as holding" in said
    assert ("The mesh was refined to the finest the element limit allows, 8 meshes, from 64 to 2916 elements: the largest deflection settled "
            "(the error left estimated at 0.1526 %), but the answer keeps falling at a corner of the supports near (198.1, 1.852 mm)") in said
    assert "solve again with a smaller element size" not in said  # the run refined it: the held edge's advice is not given
    assert "so whether the laminate holds is not known from this model: what the real support does at that corner decides it." in said
    row = plate_check(study)
    assert row["verdict"] == "warn" and "a corner of the supports" in row["message"] and row["evidence"]["corner"] is True
    assert mesh_check(None, plate=study)["verdict"] == "warn"


def summary_with(settled: bool, fails: bool, factors=(1.10, 1.04, 1.01), corner: bool = False) -> dict:
    series = [{"size": s, "elements": e, "factor": f, "deflection": 11.2} for (s, e), f in zip(((5.556, 1296), (3.704, 2916), (2.469, 6561)), factors)]
    mesh = {"size": 2.469, "nx": 81, "ny": 81, "elements": 6561}
    study = {"on": "factor", "settled": settled, "corner": corner, "where": [198.8, 1.2], "left": 0.001 if settled else 0.02,
             "left_each": {"answer": 0.001 if settled else 0.02, "deflection": 0.0005}, "mark": hs.SETTLED, "mesh": mesh,
             "first": {"size": 25.0, "nx": 8, "ny": 8, "elements": 64}, "meshes": 7, "at_the_limit": not settled, "most": 40000, "series": series}
    return {"verdict": {"basis": "whole", "earliest": "max_stress", "fails": fails, "factor": factors[-1]}, "plate_study": study}


def test_a_study_that_did_not_settle_leaves_the_answer_not_known_unless_a_failing_factor_fell_at_every_step_away_from_a_corner():
    """As a bending coupon's: a failing factor that each finer mesh lowered fails all the same. At a corner whose stress has no finite
    value it does not: the model says the stress there passes any strength on a fine enough mesh, which is not what the laminate does,
    so a fail there is not known from this model either. The verdict is never made safer by it: the page shows the answer as not known,
    with the corner named."""
    assert plate_not_known(summary_with(True, False)) is False
    assert plate_not_known(summary_with(False, False)) is True
    assert plate_not_known(summary_with(False, True, (0.99, 0.95, 0.93))) is False
    assert plate_not_known(summary_with(False, True, (0.93, 0.95, 0.99))) is True
    assert plate_not_known(summary_with(False, True, (0.99, 0.95, 0.93), corner=True)) is True
    assert plate_not_known(summary_with(False, False, corner=True)) is True
    assert plate_not_known({"verdict": None}) is False  # a quick solve has no study
    assert plate_summary({"applies": False, "why": "not a plate loaded out of its plane"}, "mm-N-MPa") is None


# ------------------------------------------------------------------------------------------------------------- the limit and the spec

def test_where_the_next_mesh_passes_the_limit_the_series_ends_at_the_finest_that_fits(tmp_path):
    """A made-up answer that closes too slowly to settle within the limit, away from any corner: the study solves the three that end at
    the finest size the limit allows, says it did not settle and that no corner is to blame, and solves no mesh twice. A mesh as built
    past the limit is left to the setup check."""
    spec, _ = spec_of(PLATE, tmp_path)
    asked = []

    def slow(level):
        asked.append((level.mesh.nx, level.mesh.ny))
        h = 1.0 / ps.elements(level) ** 0.5
        return {"factor": 1.0 + 0.5 * h ** 0.5, "deflection": 1.0 + 0.5 * h, "xy": [100.0, 100.0], "corner": False}

    study = ps.settle(spec, slow, most=LIMIT)
    assert study["applies"] and study["at_the_limit"] and not study["settled"] and not study["corner"]
    assert study["series"][-1]["elements"] <= LIMIT < ps.elements(ps.mesh_at(spec, ps.finest_size(spec, LIMIT) / (1 + 1 / ps.FINEST_STEPS)))
    assert len(study["series"]) == 3 and len(asked) == len(set(asked))
    assert ps.settle(spec, slow, most=50)["applies"] is False


def test_at_the_limit_an_answer_that_closes_by_turns_takes_one_coarser_mesh_and_its_turns_are_bounded(tmp_path):
    """A made-up answer away from any corner that turns by a few hundredths of a percent on the three meshes the limit allows (ADR-0030
    amendment 18): the series takes one mesh a step coarser than its first, and the turns are bounded by the range of the last three."""
    spec, _ = spec_of(PLATE, tmp_path)

    def slow(level):
        h = 1.0 / ps.elements(level) ** 0.5
        return {"factor": 1.0 + 0.5 * h ** 0.5, "deflection": 1.0, "xy": [100.0, 100.0], "corner": False}

    three = [e["elements"] for e in ps.settle(spec, slow, most=LIMIT)["series"]]
    turns = dict(zip(three, (1.00040, 1.00020, 1.00037)))
    asked = []

    def turning(level):
        asked.append((level.mesh.nx, level.mesh.ny))
        return {**slow(level), "factor": turns.get(ps.elements(level), slow(level)["factor"])}

    study = ps.settle(spec, turning, most=LIMIT)
    coarser = ps.mesh_at(spec, study["series"][1]["size"] * ps.RATIO)
    assert [e["elements"] for e in study["series"]] == [ps.elements(coarser), *three]
    assert study["at_the_limit"] and study["settled"] and not study["corner"] and study["estimate"]["answer"]["oscillating"]
    assert study["mesh"]["elements"] == three[-1] and len(asked) == len(set(asked))


def test_the_mesh_the_answer_settled_on_is_written_into_the_spec_as_the_page_downloads_it_and_nothing_else_changes(tmp_path):
    """The columns, and the rows in two halves either side of mid-length, as "Your Abaqus mesh" takes them: the same uniform mesh, laid
    by the path the page's download takes, so the run's files and that file are one model (the test of the run, `test_run_coupon.py`)."""
    spec, text = spec_of(PLATE, tmp_path)
    written = ps.with_mesh(text, {"nx": 40, "ny": 40})
    settled = to_si(parse_spec(written))
    assert (settled.mesh.nx, list(settled.mesh.y_seeds), list(settled.mesh.y_partitions)) == (40, [20, 20], [pytest.approx(0.1)])
    assert ps.elements(settled) == 1600 and ps.size_of(settled) == pytest.approx(0.005)
    assert settled.model_copy(update={"mesh": spec.mesh, "source_sha256": spec.source_sha256}) == spec  # the text's digest is its own
    added = [line for line in written.split("\n") if line not in text.split("\n")]
    assert added == ["nx = 40  # the mesh the answer settled on (ADR-0030 amendment 17)",
                     "y_partitions = [100.0]  # the mesh the answer settled on (ADR-0030 amendment 17): 40 rows, in two halves either side of "
                     "mid-length, as the page's download states them", "y_seeds = [20, 20]"]
    assert [line for line in text.split("\n") if line not in written.split("\n")] == ["nx = 8", "ny = 8  # about 25 mm rows"]
    with pytest.raises(ValueError):
        ps.with_mesh("[geometry]\nlength = 1.0\n", {"nx": 1, "ny": 2})
    with pytest.raises(ValueError):
        ps.with_mesh(text, {"nx": 40, "ny": 39})


# ------------------------------------------------------------------------------------------------------------- the answer and its words

def test_a_plate_settles_on_the_products_path_and_its_answer_sentences_and_checks_say_how(tmp_path):
    """The one-way plate solved for real: five meshes, the answer on the last, its sentences say the mesh was refined until the answer
    and the largest deflection settled, and the quality rows pass, the second solver's saying it compared the first mesh."""
    spec, _ = spec_of(ONE_WAY, tmp_path)
    study = ps.settle(spec)
    assert study["settled"] and [e["elements"] for e in study["solves"]] == [64, 144, 324, 784, 1600]
    summary = summary_of(at_mesh(spec, study["mesh"]), tmp_path)
    assert summary["verdict"]["factor"] == pytest.approx(study["series"][-1]["factor"], rel=1e-9)
    summary["plate_study"] = plate_summary(study, spec.units)
    assert summary["plate_study"]["mesh"] == {"size": pytest.approx(25.0 / hs.RATIO**4), "nx": 40, "ny": 40, "elements": 1600}
    assert summary["plate_study"]["first"] == {"size": pytest.approx(25.0), "nx": 8, "ny": 8, "elements": 64}
    assert not plate_not_known(summary) and "not_known" not in run_answer(summary)
    said = " ".join(result_sentences(fact_sheet(summary, {}, "mm-N-MPa", LABELS)))
    assert ("The mesh was refined until the answer and the plate's largest deflection settled: 5 meshes, from 64 to 1600 elements, "
            "the error left estimated at 0.4312 %.") in said
    assert plate_check(study)["verdict"] == "pass" and mesh_check(None, plate=study)["verdict"] == "pass"
    assert plate_watch_check(study)["verdict"] == "pass"
    assert "It compared the first mesh (64 elements)" in second_solver_check(None, "a stand-in", plate=study)["message"]


def test_with_no_criterion_the_study_settles_the_largest_sigma_1_over_the_plate_and_says_it_is_a_stress(tmp_path):
    spec, _ = spec_of(dict(ONE_WAY, criteria="none"), tmp_path)
    study = ps.settle(spec)
    assert study["on"] == "peak" and isinstance(study["series"][-1]["factor"], ps.Peak) and study["settled"]
    summary = summary_of(at_mesh(spec, study["mesh"]), tmp_path, criteria=())
    summary["plate_study"] = plate_summary(study, spec.units)
    assert run_answer(summary) is None and not plate_not_known(summary)
    said = " ".join(result_sentences(fact_sheet(summary, {}, "mm-N-MPa", LABELS)))
    assert "With no failure criterion, the mesh was refined until the largest sigma_1 over the plate and the plate's largest deflection" in said
    assert "It is a stress, not a strength." in said


# ------------------------------------------------------------------------------------------------------------- the question banks' pages

PAGES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "studio-plate-settle"
BUILD = Path(__file__).resolve().parents[1] / "examples" / "build_model.py"


@pytest.mark.parametrize("page, values, most", [("settled", ONE_WAY, None), ("corner", PLATE, LIMIT)])
def test_the_plate_pages_the_question_banks_ask_on_are_the_products_own_results(page, values, most, tmp_path):
    """tests/fixtures/studio-plate-settle/<page>.json.gz are the results the question banks ask of a plate whose mesh the run refined
    (pages "plate-settled" and "plate-corner", tests/assistant-questions/harness.ts): the fields and the explanation `build_model.py`
    writes from the spec the study settled on and its study, as a run writes them. "settled": the one-way plate, settled on 1,600
    elements. "corner": the quasi-isotropic plate simply supported, with the element limit at 3,000 so its fields stay small, its answer
    growing at a corner. The fields' nodal and element arrays are left out (some ten megabytes): the banks' plate questions read the
    summary, the mesh and the explanation. Rewrite them with  ANISOTROPY_WRITE_FIXTURES=1 uv run pytest tests/test_plate_study.py -k
    pages_the_question  after a change to the study or to what the fields hold."""
    import gzip
    import subprocess
    import sys

    spec, text = spec_of(values, tmp_path)
    study = ps.settle(spec, **({"most": most} if most else {}))
    (tmp_path / "plate.toml").write_text(ps.with_mesh(text, study["mesh"]), encoding="utf-8")
    (tmp_path / "plate-study.json").write_text(json.dumps(study), encoding="utf-8")
    subprocess.run([sys.executable, str(BUILD), str(tmp_path / "plate.toml"), "--out", str(tmp_path / "out"), "--drawings", "without",
                    "--plate-study", str(tmp_path / "plate-study.json")], check=True, capture_output=True)
    whole = json.loads(next((tmp_path / "out").glob("*-fields.json")).read_text(encoding="utf-8"))
    fields = {key: value for key, value in whole.items() if key not in ("nodal", "element")}
    explanation = json.loads(next((tmp_path / "out").glob("*-explanation.json")).read_text(encoding="utf-8"))
    path = PAGES / f"{page}.json.gz"
    if os.environ.get("ANISOTROPY_WRITE_FIXTURES") == "1":
        PAGES.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(json.dumps({"fields": fields, "explanation": explanation}, separators=(",", ":")).encode("utf-8"), mtime=0))
    pinned = json.loads(gzip.decompress(path.read_bytes()))
    for kept, today in ((pinned["fields"]["summary"], fields["summary"]),):
        assert kept["plate_study"]["settled"] is today["plate_study"]["settled"] and kept["plate_study"]["corner"] is today["plate_study"]["corner"]
        assert kept["plate_study"]["mesh"] == today["plate_study"]["mesh"]
        assert kept["verdict"]["factor"] == pytest.approx(today["verdict"]["factor"], rel=1e-6)
    assert pinned["explanation"]["sentences"] == explanation["sentences"]
    assert (study["settled"], study["corner"]) == ((True, False) if page == "settled" else (False, True))


def test_a_mesh_as_built_one_step_short_of_the_limit_takes_its_series_in_even_steps_and_settles(tmp_path):
    """A plate typed with an element size whose next step passes the limit (ADR-0030 amendment 20): the three that end at the finest
    size that fits are in the study's own steps, the first coarser than the mesh as built, so an answer that closes at the second order
    settles. Clamped at the mesh as built the series was two meshes here, and the answer was said not to settle."""
    spec, _ = spec_of(PLATE, tmp_path)  # 8 by 8 on the form's 25 mm elements; the next step, 12 by 12, passes 100

    def smooth(level):
        h = 1.0 / ps.elements(level) ** 0.5
        return {"factor": 1.0 + 0.05 * h**2, "deflection": 1.0 + 0.05 * h**2, "xy": [100.0, 100.0], "corner": False}

    study = ps.settle(spec, smooth, most=100)
    series = [e["elements"] for e in study["series"]]
    assert study["at_the_limit"] and study["settled"] and not study["corner"]
    assert len(series) == 3 and series[0] < ps.elements(spec) < series[-1] <= 100
    assert study["mesh"]["elements"] == series[-1]
