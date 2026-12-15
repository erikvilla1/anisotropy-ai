"""A bending coupon's mesh, refined until its answer and its deflection settle (ADR-0030 amendment 16): the mesh laid at each size, the
rule run on the answers seven strips gave on every mesh it asks for, the estimate against meshes of 43,000 to 57,000 elements, why the
answer has no formal order, an answer that closes by turns, the series and its limit, the mesh written into the spec, and what the
answer and its sentences say of a study that settled and of one that did not."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from anisotropy_fea import bend_study as bs
from anisotropy_fea import hole_study as hs
from anisotropy_fea.explain import fact_sheet, result_sentences
from anisotropy_fea.fields import bend_not_known, bend_summary, field_data, run_answer
from anisotropy_fea.intake import FORM_VERSION, build_specs, check_form, designation_for, read_values
from anisotropy_fea.spec import parse_spec, to_si

LABELS = {"length": "mm", "force": "N", "stress": "MPa"}
OWN = dict(own_name="PLY-A", own_source="constructed", own_E1=120000.0, own_E2=8000.0, own_G12=4000.0, own_nu12=0.3, own_F1t=2000.0,
           own_F1c=1500.0, own_F2t=60.0, own_F2c=200.0, own_F6=90.0)  # MPa, constructed
CROSS = dict(OWN, angles=[0, 90, 0], symmetric="no", ply_thickness="0.25, 0.5, 0.25", length=60.0, width=10.0, span=40.0)  # mm
QUASI = dict(library="im7-8552", angles=[0, 45, -45, 90], symmetric="yes", length=80.0, width=13.0, span=64.0)
ANGLE = dict(OWN, own_E1=140000.0, own_E2=9000.0, own_G12=5000.0, angles=[45, -45, 0], symmetric="yes", ply_thickness="0.15", length=80.0,
             width=15.0, span=60.0)
PULLED = dict(control="force", value=50.0)
PUBLIC = dict(library="im7-8552", angles=[45, 0, -45, 90], symmetric="yes", G13=4688.43, G23=3000.0, length=60.0, width=13.0, span=48.0,
              overhang=6.0, control="displacement", value=1.0, element_size=2.0)  # the public check fea/checks/three-point-im7-8552/ (mm)

# Seven strips solved by our kernel alone on 2026-12-08, by every criterion: on each mesh, by its columns and its rows in each span, the
# answer (the factor the verdict reads, or with no criterion the largest sigma_1 on the nose's line, MPa) and the bend (the deflection
# under the nose in mm, or under a set travel the force on the nose in N). The first meshes are those the study asks for, in its order;
# the last is the finest, 1.5^6 finer in size than the mesh as built (1.5^7 for the public check, whose answer closes by turns), which
# the estimates are judged against.
CASES = {
    "[0/90/0] pushed by 50 N": (dict(CROSS, **PULLED), {
        (8, (8, 16, 16, 8)): (4.394904, 0.7634538), (12, (12, 24, 24, 12)): (4.392238, 0.7639005), (18, (18, 36, 36, 18)): (4.390996, 0.7640987),
        (91, (91, 182, 182, 91)): (4.388762, 0.7642516)}),
    "[0/90/0] with no criterion": (dict(CROSS, **PULLED, criteria="none"), {
        (8, (8, 16, 16, 8)): (341.3044, 0.7634538), (12, (12, 24, 24, 12)): (341.5116, 0.7639005), (18, (18, 36, 36, 18)): (341.6082, 0.7640987),
        (91, (91, 182, 182, 91)): (341.7821, 0.7642516)}),
    "[0/90/0] moved 1 mm": (dict(CROSS, control="displacement", value=1.0), {
        (8, (8, 16, 16, 8)): (3.306173, 65.35619), (12, (12, 24, 24, 12)): (3.307931, 65.32030), (18, (18, 36, 36, 18)): (3.308645, 65.30422),
        (91, (91, 182, 182, 91)): (3.309056, 65.29172)}),
    "IM7/8552 [0/45/-45/90]s pushed by 100 N": (dict(QUASI, control="force", value=100.0), {
        (8, (5, 20, 20, 5)): (2.923678, 1.599021), (12, (8, 30, 30, 8)): (2.908441, 1.600169), (18, (11, 45, 45, 11)): (2.901688, 1.600697),
        (27, (17, 68, 68, 17)): (2.894325, 1.601004), (41, (25, 101, 101, 25)): (2.889231, 1.601073), (62, (38, 152, 152, 38)): (2.888503, 1.601093),
        (93, (57, 228, 228, 57)): (2.887747, 1.601119)}),
    "IM7/8552 [0/90/0/90]s moved 2 mm": (dict(QUASI, angles=[0, 90, 0, 90], control="displacement", value=2.0), {
        (8, (5, 20, 20, 5)): (2.227965, 136.9821), (12, (8, 30, 30, 8)): (2.228868, 136.9347), (18, (11, 45, 45, 11)): (2.229344, 136.9135),
        (93, (57, 228, 228, 57)): (2.229650, 136.8972)}),
    "[45/-45/0]s pushed by 60 N": (dict(ANGLE, control="force", value=60.0), {
        (8, (5, 16, 16, 5)): (0.5678152, 11.76560), (12, (8, 24, 24, 8)): (0.5622563, 11.81491), (18, (12, 35, 35, 12)): (0.5593204, 11.84157),
        (27, (18, 53, 53, 18)): (0.5577671, 11.85599), (40, (27, 80, 80, 27)): (0.5557387, 11.86142), (60, (40, 120, 120, 40)): (0.5553504, 11.86437),
        (90, (60, 179, 179, 60)): (0.5549465, 11.86570)}),
    "IM7/8552 [45/0/-45/90]s moved 1 mm, the public check": (PUBLIC, {
        (6, (3, 12, 12, 3)): (2.169209, 95.07077), (10, (5, 18, 18, 5)): (2.158549, 94.66546), (15, (7, 27, 27, 7)): (2.150041, 94.47590),
        (22, (10, 41, 41, 10)): (2.153052, 94.37890), (33, (15, 61, 61, 15)): (2.151627, 94.33027), (111, (51, 205, 205, 51)): (2.152282, 94.28891)}),
}


def spec_of(values: dict, folder: Path):
    """The spec the product's path builds from a bending screen's values."""
    path = folder / "values.json"
    path.write_text(json.dumps({"input": "tension", "form_version": FORM_VERSION, "test": "three-point bending", "criteria": "all", **values}),
                    encoding="utf-8")
    checked = check_form(read_values(path))
    text, _ = build_specs(checked, designation_for(checked, folder / "no-coupons"), path.name)
    return to_si(parse_spec(text)), text


def recorded(solves: dict):
    """The study's solve from the recorded answers: the factor, or the largest sigma_1 with no criterion, and the bend."""
    def solve(level):
        factor, bend = solves[(level.mesh.nx, tuple(level.mesh.y_seeds))]
        return {"factor": factor if level.output.fpf_criteria else bs.Peak(factor),
                "bend": "force" if level.loading.control == "displacement" else "deflection", "bend_value": bend}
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


# ------------------------------------------------------------------------------------------------------------- the meshes

@pytest.mark.parametrize("case", ["[0/90/0] pushed by 50 N", "IM7/8552 [0/45/-45/90]s pushed by 100 N", "[45/-45/0]s pushed by 60 N"])
def test_each_size_lays_the_mesh_the_form_would_and_a_symmetric_strip_keeps_a_symmetric_mesh(case, tmp_path):
    """The form lays a strip's mesh from a size: the columns across the width, and the rows in each span between the support and nose
    lines, each the span over the size to the nearest whole. Each size of the series lays it so, and a strip centred on its supports
    keeps a mesh symmetric about the nose at every size, a half rounded up on both sides whatever the metres left."""
    spec, _ = spec_of(CASES[case][0], tmp_path)
    built = bs.size_of(spec)
    assert bs.counts(spec, built) == (spec.mesh.nx, list(spec.mesh.y_seeds))  # the mesh as built is the size's own
    for k in range(8):
        nx, seeds = bs.counts(spec, built / hs.RATIO**k)
        assert seeds == seeds[::-1], (k, seeds)
        assert bs.elements(bs.mesh_at(spec, built / hs.RATIO**k)) == nx * sum(seeds)


# ------------------------------------------------------------------------------------------------------------- the rule

@pytest.mark.parametrize("case", CASES)
def test_on_every_strip_it_was_checked_on_the_rule_asks_for_the_same_meshes_and_each_estimate_covers_the_error_left(case, tmp_path):
    """The rule run on the answers each mesh gave, with nothing solved: it asks for the meshes it asked for, every strip settles, and the
    estimate of each quantity is over the error its last value has against the finest mesh. Coverage is measured on these seven strips,
    not proven: an eighth may need its own look (the watch row says so on any run of four meshes or more)."""
    values, solves = CASES[case]
    spec, _ = spec_of(values, tmp_path)
    study = bs.settle(spec, recorded(solves))
    *asked, finest = solves
    assert [(e["nx"], tuple(e["y_seeds"])) for e in study["solves"]] == asked
    assert study["settled"] and not study["at_the_limit"] and study["left"] < hs.SETTLED
    last, (best, bent) = study["series"][-1], solves[finest]
    assert abs(last["factor"] - best) / best < study["estimate"]["answer"]["left"]
    assert abs(last["bend_value"] - bent) / bent < study["estimate"]["bend"]["left"]
    assert study["estimate"]["answer"]["safety"] == hs.SAFETY_UNSURE  # the answer has no formal order: never the confirmed 1.25
    assert study["on"] == ("peak" if "no criterion" in case else "factor") and study["bend"] == ("force" if "moved" in case else "deflection")


def test_the_public_checks_answer_closes_by_turns_and_settles_on_the_range_of_its_last_three(tmp_path):
    """The public IM7/8552 check, moved 1 mm: its answer falls, then rises, then falls, each turn shorter, within 0.15 % of its value
    from the third mesh on, so three meshes never move one way and the order rule alone would refine it to the element limit and call
    it not known. A quantity with no formal order that closes by turns, once four meshes or more are solved, is bounded by the whole range
    of its last three times the unsure factor of 3 (`hole_study.oscillating`): it settles on the fifth mesh at an estimated 0.42 %, 0.030 %
    from a mesh of 56,832 elements."""
    values, solves = CASES["IM7/8552 [45/0/-45/90]s moved 1 mm, the public check"]
    spec, _ = spec_of(values, tmp_path)
    study = bs.settle(spec, recorded(solves))
    steps = [b["factor"] - a["factor"] for a, b in zip(study["series"][1:], study["series"][2:])]
    assert all(s * t < 0.0 for s, t in zip(steps, steps[1:]))  # every step turns back
    found = study["estimate"]["answer"]
    assert found["oscillating"] and not found["monotone"] and -1.0 < found["ratio"] < 0.0
    three = [e["factor"] for e in study["series"][-3:]]
    assert found["left"] == pytest.approx(hs.SAFETY_UNSURE * (max(three) - min(three)) / three[-1], rel=1e-12)
    assert study["series"][-1]["elements"] == 5016 and found["left"] == pytest.approx(0.0042, abs=1e-4)
    assert study["estimate"]["bend"]["monotone"]  # the force on the nose closes one way, as every bend did


def test_only_a_quantity_with_no_formal_order_is_bounded_by_its_turns_and_only_from_four_answers():
    """The hole's rule is as it was: at a hole's edge, whose order is 2, three that turn have no estimate and the rows are refined again.
    For a quantity with none, the error left is three times the whole range of the last three, the wider of the two published forms
    (ADR-0030 amendment 16), and only once four answers or more are solved: three cannot show where an oscillation turns. A turn as long
    as the step before, or longer, is not closing: no estimate for any quantity."""
    closing = [2.1690, 2.1585, 2.1500, 2.1531]  # down 0.0085, up 0.0031: ratio -0.36
    hole = hs.estimate(closing, quantity=hs.HOLE_EDGE)
    assert hole == {"ratio": pytest.approx(-0.0031 / 0.0085), "order": None, "left": None, "monotone": False} and not hs.settled(hole)
    turns = hs.estimate(closing, quantity=bs.ANSWER)
    assert turns["oscillating"] and turns["left"] == pytest.approx(3.0 * 0.0085 / 2.1531)
    three = hs.estimate(closing[1:], quantity=bs.ANSWER)
    assert three["oscillating"] and three["left"] is None and not hs.settled(three)
    growing = hs.estimate([2.1690, 2.1585, 2.1500, 2.1600], quantity=bs.ANSWER)
    assert growing["oscillating"] is False and growing["left"] is None and not hs.settled(growing)
    assert hs.settled(hs.estimate([2.1600, 2.1520, 2.1500, 2.1505], quantity=bs.ANSWER))  # 3 x 0.002 / 2.1505 = 0.28 %
    assert not hs.settled(hs.estimate([2.1600, 2.1520, 2.1480, 2.1500], quantity=bs.ANSWER))  # turns, but 3 x 0.004 / 2.15 = 0.56 %


@pytest.mark.parametrize("case, settled_at, error, estimate", [
    ("[0/90/0] pushed by 50 N", 1944, 0.00051, 0.00028), ("IM7/8552 [0/45/-45/90]s pushed by 100 N", 2016, 0.0048, 0.0024)])
def test_with_the_hole_edges_formal_order_the_answer_would_settle_under_its_own_error_on_two_strips(case, settled_at, error, estimate,
                                                                                                   tmp_path, monkeypatch):
    """Why the answer has no formal order (ADR-0030 amendment 16). It is the largest reading on the nose's line, and on every strip that
    is within a millimetre of the strip's free side, inside the layer where the plate's edge bends it, so the point it is read at moves
    as the mesh is refined. On these two strips the first three meshes happened to show an order near 2; taken as the hole edge's
    formal order with its factor of 1.25, the estimate fell to about half the error the finest mesh shows: on the quasi-isotropic strip
    0.24 % against 0.48 %, "settled" by 0.02 % of margin. With no formal order both are covered (the test above)."""
    values, solves = CASES[case]
    spec, _ = spec_of(values, tmp_path)
    monkeypatch.setitem(hs.FORMAL_ORDERS, bs.ANSWER, hs.FORMAL_ORDER)
    study = bs.settle(spec, recorded(solves))
    best = solves[list(solves)[-1]][0]
    last = study["series"][-1]
    assert study["settled"] and last["elements"] == settled_at
    assert study["estimate"]["answer"]["safety"] == hs.SAFETY  # the order shown agreed with 2 within a tenth
    assert study["estimate"]["answer"]["left"] == pytest.approx(estimate, rel=0.05)
    missed = abs(last["factor"] - best) / best
    assert missed == pytest.approx(error, rel=0.05) and missed > study["estimate"]["answer"]["left"]


def test_the_formal_order_of_each_quantity_is_stated_in_one_place_and_a_quantity_it_does_not_name_has_none():
    """ADR-0030 amendment 16: the hole's edge, the deflection under a nose and the force on it close at the elements' second order; the
    answer on a nose's line is not named, so it has none, and neither has any quantity no one has shown an order for. A part's mesh study
    (ADR-0189) keeps the order 2 its two numbers took before the amendment, so its verdicts do not change. Amendment 17 adds
    a plate's largest deflection; a part's displacement at a point closes at order 2 as its largest does, and a stress at a point,
    whose order no one has shown on a part's mesh, has none (ADR-0189 amendment 2, ADR-0182 amendment 16). A part's lowest
    buckling factor is an eigenvalue and closes at order 2 (ADR-0202 amendment 4)."""
    assert hs.FORMAL_ORDERS == {"hole edge": 2.0, "nose deflection": 2.0, "nose force": 2.0, "plate deflection": 2.0,
                                "part lowest strength ratio": 2.0, "part largest displacement": 2.0, "part displacement at a point": 2.0,
                                "part lowest buckling factor": 2.0}
    from anisotropy_fea import part_settle
    assert part_settle.FACTOR_QUANTITY in hs.FORMAL_ORDERS
    from anisotropy_fea import part_mesh_study as pms
    assert set(pms.QUANTITY.values()) <= set(hs.FORMAL_ORDERS)
    assert pms.POINT_DISPLACEMENT in hs.FORMAL_ORDERS and pms.POINT_STRESS not in hs.FORMAL_ORDERS
    assert bs.ANSWER not in hs.FORMAL_ORDERS and set(bs.BENDS.values()) <= set(hs.FORMAL_ORDERS)
    steady = [1.10, 1.04, 1.04 - 0.06 / 2.25]  # steps shrinking by 1.5^2: order 2
    assert hs.estimate(steady, quantity=hs.HOLE_EDGE)["safety"] == hs.SAFETY
    assert hs.estimate(steady, quantity="anything else")["safety"] == hs.SAFETY_UNSURE
    assert hs.estimate(steady, quantity="anything else")["order_used"] == pytest.approx(2.0)
    with pytest.raises(TypeError):
        hs.estimate(steady)  # every caller names its quantity


@pytest.mark.parametrize("case", CASES)
def test_the_kernel_still_gives_each_strip_its_recorded_first_mesh(case, tmp_path):
    """Ties the recorded series to the kernel as it is: a change that moves the first answer means the strips are solved again."""
    values, solves = CASES[case]
    spec, _ = spec_of(values, tmp_path)
    first = next(iter(solves))
    assert (spec.mesh.nx, tuple(spec.mesh.y_seeds)) == first
    found = bs.answer_and_bend(spec)
    assert found["factor"] == pytest.approx(solves[first][0], rel=2e-6) and found["bend_value"] == pytest.approx(solves[first][1], rel=2e-6)


def test_where_the_next_mesh_passes_the_limit_the_series_ends_at_the_finest_that_fits(tmp_path):
    """A made-up answer that closes too slowly to settle within the limit: the study solves the three that end at the finest size the
    limit allows, says it did not settle, and solves no mesh twice. A mesh as built past the limit is left to the setup check."""
    spec, _ = spec_of(dict(CROSS, **PULLED), tmp_path)
    asked = []

    def slow(level):
        asked.append((level.mesh.nx, tuple(level.mesh.y_seeds)))
        h = 1.0 / bs.elements(level) ** 0.5
        return {"factor": 1.0 + 0.5 * h ** 0.5, "bend": "deflection", "bend_value": 1.0 + 0.5 * h}

    most = 3000
    study = bs.settle(spec, slow, most=most)
    assert study["applies"] and study["at_the_limit"] and not study["settled"]
    assert study["series"][-1]["elements"] <= most < bs.elements(bs.mesh_at(spec, bs.finest_size(spec, most) / (1 + 1 / bs.FINEST_STEPS)))
    assert len(study["series"]) == 3 and len(asked) == len(set(asked))
    assert bs.settle(spec, slow, most=100)["applies"] is False


def test_at_the_limit_an_answer_that_closes_by_turns_takes_one_coarser_mesh_and_its_turns_are_bounded(tmp_path):
    """A made-up answer that turns by a few hundredths of a percent on the three meshes the limit allows (ADR-0030 amendment 18): three
    cannot show where it turns (`hole_study.TURNS_FROM`), so the series takes one mesh a step coarser than its first, and the turns are
    bounded by the range of the last three. An answer that closes one way too slowly takes no such mesh."""
    spec, _ = spec_of(dict(CROSS, **PULLED), tmp_path)
    most = 3000

    def slow(level):
        h = 1.0 / bs.elements(level) ** 0.5
        return {"factor": 1.0 + 0.5 * h ** 0.5, "bend": "deflection", "bend_value": 1.0}

    three = [e["elements"] for e in bs.settle(spec, slow, most=most)["series"]]
    turns = dict(zip(three, (1.00040, 1.00020, 1.00037)))
    asked = []

    def turning(level):
        asked.append((level.mesh.nx, tuple(level.mesh.y_seeds)))
        return {**slow(level), "factor": turns.get(bs.elements(level), slow(level)["factor"])}

    study = bs.settle(spec, turning, most=most)
    coarser = bs.mesh_at(spec, study["series"][1]["size"] * bs.RATIO)
    assert [e["elements"] for e in study["series"]] == [bs.elements(coarser), *three]
    assert study["at_the_limit"] and study["settled"] and study["estimate"]["answer"]["oscillating"]
    assert study["estimate"]["answer"]["left"] == pytest.approx(hs.SAFETY_UNSURE * 0.0002 / 1.00037)
    assert study["mesh"]["elements"] == three[-1] and len(asked) == len(set(asked))
    assert hs.turns_unbounded({"oscillating": True, "left": None}, 3) and not hs.turns_unbounded({"oscillating": True, "left": None}, 4)
    assert not hs.turns_unbounded({"oscillating": False, "left": None}, 3) and not hs.turns_unbounded(None, 3)


def test_the_mesh_the_answer_settled_on_is_written_into_the_spec_and_nothing_else_changes(tmp_path):
    spec, text = spec_of(dict(CROSS, **PULLED), tmp_path)
    written = bs.with_mesh(text, {"nx": 18, "y_seeds": [18, 36, 36, 18]})
    settled = to_si(parse_spec(written))
    assert (settled.mesh.nx, list(settled.mesh.y_seeds)) == (18, [18, 36, 36, 18])
    assert settled.model_copy(update={"mesh": spec.mesh, "source_sha256": spec.source_sha256}) == spec  # the text's digest is its own
    changed = [line for line, was in zip(written.split("\n"), text.split("\n")) if line != was]
    assert len(changed) == 2 and all("the mesh the answer settled on (ADR-0030 amendment 16)" in line for line in changed)
    with pytest.raises(ValueError):
        bs.with_mesh("[geometry]\nlength = 1.0\n", {"nx": 1, "y_seeds": [1]})


# ------------------------------------------------------------------------------------------------------------- the answer and its words

def test_a_strip_settles_on_the_products_path_and_its_answer_and_sentences_say_how(tmp_path):
    """The [0/90/0] strip solved for real: three meshes, the answer on the last, and its sentences say the mesh was refined until the
    answer and the deflection under the nose settled."""
    spec, _ = spec_of(dict(CROSS, **PULLED), tmp_path)
    study = bs.settle(spec)
    assert study["settled"] and [e["elements"] for e in study["solves"]] == [384, 864, 1944]
    summary = summary_of(bs.mesh_at(spec, study["mesh"]["size"]), tmp_path)
    assert summary["verdict"]["factor"] == pytest.approx(study["series"][-1]["factor"], rel=1e-9)
    summary["bend_study"] = bend_summary(study, spec.units)
    assert summary["bend_study"]["mesh"] == {"size": pytest.approx(0.555555556), "nx": 18, "y_seeds": [18, 36, 36, 18], "partitions": [10.0, 30.0, 50.0],
                                             "elements": 1944}
    assert not bend_not_known(summary) and "not_known" not in run_answer(summary)
    said = " ".join(result_sentences(fact_sheet(summary, {}, "mm-N-MPa", LABELS)))
    assert ("The mesh was refined until the answer and the deflection under the loading nose settled: 3 meshes, from 384 to 1944 elements, "
            "the error left estimated at ") in said


def test_a_nose_moved_by_a_set_travel_settles_the_force_it_carries(tmp_path):
    spec, _ = spec_of(dict(CROSS, control="displacement", value=1.0), tmp_path)
    study = bs.settle(spec)
    assert study["settled"] and study["bend"] == "force" and study["series"][-1]["bend_value"] == pytest.approx(65.30422, rel=1e-5)


def test_with_no_criterion_the_study_settles_the_largest_sigma_1_on_the_noses_line_and_says_it_is_a_stress(tmp_path):
    spec, _ = spec_of(dict(CROSS, **PULLED, criteria="none"), tmp_path)
    study = bs.settle(spec)
    assert study["on"] == "peak" and isinstance(study["series"][-1]["factor"], bs.Peak) and study["settled"]
    summary = summary_of(bs.mesh_at(spec, study["mesh"]["size"]), tmp_path, criteria=())
    summary["bend_study"] = bend_summary(study, spec.units)
    assert run_answer(summary) is None and not bend_not_known(summary)
    said = " ".join(result_sentences(fact_sheet(summary, {}, "mm-N-MPa", LABELS)))
    assert "With no failure criterion, the mesh was refined until the largest sigma_1 on the loading nose's line and the deflection" in said
    assert "It is a stress, not a strength." in said


def summary_with(settled: bool, fails: bool, factors=(1.10, 1.04, 1.01)) -> dict:
    series = [{"size": s, "elements": e, "factor": f, "bend_value": 0.76} for (s, e), f in zip(((1.25, 384), (0.8333, 864), (0.5556, 1944)), factors)]
    mesh = {"size": 0.5556, "nx": 18, "y_seeds": [18, 36, 36, 18], "partitions": [10.0, 30.0, 50.0], "elements": 1944}
    study = {"on": "factor", "bend": "deflection", "settled": settled, "left": 0.001 if settled else 0.02, "mark": hs.SETTLED, "mesh": mesh,
             "first": {**mesh, "size": 1.25, "nx": 8, "y_seeds": [8, 16, 16, 8], "elements": 384}, "meshes": 3, "at_the_limit": not settled,
             "most": 40000, "series": series}
    return {"verdict": {"basis": "whole", "earliest": "max_stress", "fails": fails, "factor": factors[-1]}, "bend_study": study}


def test_a_study_that_did_not_settle_leaves_the_answer_not_known_unless_each_finer_mesh_lowered_a_failing_factor():
    assert bend_not_known(summary_with(True, False)) is False
    assert bend_not_known(summary_with(False, False)) is True
    assert bend_not_known(summary_with(False, True, (0.99, 0.95, 0.93))) is False  # fails, and R fell at every step: it fails all the same
    assert bend_not_known(summary_with(False, True, (0.93, 0.95, 0.99))) is True  # R rose with the mesh: a fail is not known either
    assert bend_not_known({"verdict": None}) is False  # a quick solve has no study
    assert bend_summary({"applies": False, "why": "not a bending coupon"}, "mm-N-MPa") is None


def test_a_mesh_as_built_one_step_short_of_the_limit_takes_its_series_in_even_steps(tmp_path):
    """As the plate's (ADR-0030 amendment 20): where the mesh as built fits and its next step does not, the three that end at the
    finest size that fits are in the study's own steps, the first coarser than the mesh as built, not clamped at it."""
    spec, _ = spec_of(dict(CROSS, **PULLED), tmp_path)

    def smooth(level):
        h = 1.0 / bs.elements(level) ** 0.5
        return {"factor": 1.0 + 0.05 * h**2, "bend": "deflection", "bend_value": 1.0 + 0.05 * h**2}

    built = bs.elements(spec)
    study = bs.settle(spec, smooth, most=int(built * 1.5))
    series = [e["elements"] for e in study["series"]]
    assert study["at_the_limit"] and len(series) == 3 and series[0] < built
