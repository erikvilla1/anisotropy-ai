"""The rows round an open-hole coupon's hole, refined until the answer settles (ADR-0030 amendment 13): the estimate of the error left,
the series and its limit, the rows written into the spec, what the answer and its sentences say of a study that settled and of one
that did not, and the [0/90]2s coupon the default rows read 7 % strong, settled on the product's path."""

from __future__ import annotations

import math

import json
import sys
from pathlib import Path

import pytest
from anisotropy_engine.library import library_material

from anisotropy_fea import hole_study as hs
from anisotropy_fea.explain import fact_sheet, number, printed, result_sentences
from anisotropy_fea.fields import hole_not_known, hole_summary, run_answer
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.spec import element_estimate, parse_spec

sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
from lekhnitskii_hole import compared, coupon_values, kt, pull_constants  # noqa: E402

needs_gmsh = pytest.mark.skipif(gmsh_available() is None,
                                reason="Gmsh is not available: from fea/ run `uv sync --extra mesh` (on Linux also apt install libglu1-mesa)")

CROSS_PLY = {"E1": 84115.98, "E2": 84115.98, "G12": 4688.435, "nu12": 0.033797}  # [0/90]2s of IM7/8552 as one ply: its A over its thickness
SPEC = Path(__file__).parents[1] / "checks" / "open-hole-im7-8552" / "open-hole-im7-8552.toml"


LABELS = {"length": "mm", "force": "N", "stress": "MPa"}


def summary_of(spec, folder: Path, criteria: tuple[str, ...] | None = None) -> dict:
    """The run's summary on a spec, as `tools/lekhnitskii_hole.py` reads it: the deck, the solve and the fields, by every criterion the
    deck allows or by `criteria` (none: `()`, as a run with no criterion chosen)."""
    from anisotropy_fea.abaqus_reader import read_deck
    from anisotropy_fea.femodel import build_model
    from anisotropy_fea.fields import field_data
    from anisotropy_fea.kernel import solve_deck
    from anisotropy_fea.test_quantities import method_inputs
    from anisotropy_fea.units import deck_units_of
    from anisotropy_fea.write_abaqus import write_abaqus

    (folder / "deck.inp").write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(folder / "deck.inp", deck_units_of(spec.units))
    return field_data(deck, solve_deck(deck), spec.units, criteria=criteria, method=method_inputs(spec))["summary"]


def spec_of(values: dict, folder: Path):
    """The spec the product's path builds from a tension screen's values, as `tools/lekhnitskii_hole.py` solves it."""
    from anisotropy_fea.intake import FORM_VERSION, check_form, designation_for, read_values, spec_from_values
    from anisotropy_fea.tension_input import complete_tension

    completed, _ = complete_tension(values)
    (folder / "values.json").write_text(json.dumps({"form_version": FORM_VERSION, **completed}), encoding="utf-8")
    checked = check_form(read_values(folder / "values.json"))
    return spec_from_values(checked, designation_for(checked, folder / "none"), "values.json")


# ------------------------------------------------------------------------------------------------------------- the estimate

def test_the_error_left_is_the_grid_convergence_index_with_the_formal_order_and_1_25_where_the_series_confirms_it_and_3_where_not():
    """ADR-0030 amendment 13: where the order the series shows is within a tenth of the formal order 2, the estimate takes the formal
    order and 1.25; otherwise 3, the order held between 0.5 and 2 (the form reported for Roache's index)."""
    found = hs.estimate([1.10, 1.04, 1.04 - 0.06 / 2.25], quantity=hs.HOLE_EDGE)  # steps of 1.5 shrinking by 1.5^2: order 2
    assert found["monotone"] and found["order"] == pytest.approx(2.0) and (found["order_used"], found["safety"]) == (2.0, 1.25)
    assert found["left"] == pytest.approx(1.25 * (0.06 / 2.25) / (1.5**2 - 1) / (1.04 - 0.06 / 2.25))
    found = hs.estimate([1.10, 1.04, 1.01], quantity=hs.HOLE_EDGE)  # ratio 0.5: order ln 2 / ln 1.5 = 1.71, not within a tenth of 2
    assert found["order"] == pytest.approx(math.log(2) / math.log(1.5)) and found["order_used"] == found["order"] and found["safety"] == 3.0
    assert found["left"] == pytest.approx(3.0 * 0.03 / (2.0 - 1.0) / 1.01)
    slow = hs.estimate([1.10, 1.09, 1.0815], quantity=hs.HOLE_EDGE)  # ratio 0.85: order 0.40, held at 0.5
    assert slow["order"] < 0.5 and slow["order_used"] == 0.5 and slow["safety"] == 3.0


def test_a_series_whose_last_step_shrinks_by_chance_shows_an_order_its_elements_do_not_have_and_does_not_settle_on_it():
    """A free mesh's wobble shrank one step of a part's series: an order of 5.3, and an estimate of 0.1 % that called the answer settled
    2.7 % from the closed form (ADR-0169 amendment 5). Planted here, steps of -0.05 then -0.006: order 5.2. Taken as the series shows it,
    times 1.5, it would settle; held to 2 with the factor of 3 it does not."""
    found = hs.estimate([1.10, 1.05, 1.044], quantity=hs.HOLE_EDGE)
    assert found["order"] > 5.0 and (found["order_used"], found["safety"]) == (2.0, 3.0)
    assert found["left"] == pytest.approx(3.0 * 0.006 / (1.5**2 - 1) / 1.044) and not hs.settled(found)
    as_shown = 1.5 * 0.006 / (1.5 ** found["order"] - 1) / 1.044
    assert as_shown < hs.SETTLED, "the old factor on the order as shown would have settled it"
    assert hs.estimate([1.0, 1.0], quantity=hs.HOLE_EDGE) is None  # three answers or no estimate
    assert hs.estimate([1.0, 1.0, 1.0], quantity=hs.HOLE_EDGE)["left"] == 0.0 and hs.settled(hs.estimate([1.0, 1.0, 1.0], quantity=hs.HOLE_EDGE))  # the rows do not move it
    # a series that turns back, or whose steps grow, holds no estimate, so it never settles
    assert hs.estimate([1.0, 0.98, 0.99], quantity=hs.HOLE_EDGE)["monotone"] is False and not hs.settled(hs.estimate([1.0, 0.98, 0.99], quantity=hs.HOLE_EDGE))
    assert hs.estimate([1.0, 0.99, 0.97], quantity=hs.HOLE_EDGE)["monotone"] is False
    assert hs.estimate([1.0, 1.0, 0.99], quantity=hs.HOLE_EDGE)["monotone"] is False


def test_uneven_steps_are_measured_by_their_own_sizes():
    """Whole rows make uneven steps (32, 48, 72, 112, 160 nodes round a hole: 1.5, 1.5, 1.56, 1.43). An answer exactly 1 + h^2 is
    estimated exactly (before the factor of safety) on any three of them, where a ratio of steps taken as even would not be."""
    rows = [(32, 6), (48, 9), (72, 14), (112, 20), (160, 30)]
    h = [hs.size(n, r) for n, r in rows]
    answers = [1.0 + 50.0 * x**2 for x in h]
    for k in range(3, 6):
        found = hs.estimate(answers[:k], h[:k], quantity=hs.HOLE_EDGE)
        assert found["order"] == pytest.approx(2.0, rel=1e-9)
        assert found["left"] == pytest.approx(hs.SAFETY * (answers[k - 1] - 1.0) / answers[k - 1], rel=1e-9)
    assert hs.size(64, 12) == pytest.approx(1.0 / (64 * 12) ** 0.5)


def test_a_series_keeps_the_rows_parity_round_the_hole_and_eases_the_rings_growth():
    spec = parse_spec(SPEC.read_text(encoding="utf-8"), SPEC.name)  # 32 nodes (8 a quarter, even) and 6 rings, growth 1.2
    finer = hs.scaled(spec, 1.5)
    assert (finer.mesh.hole.circumferential, finer.mesh.hole.radial_layers) == (48, 9)
    assert finer.mesh.hole.growth == pytest.approx(1.2 ** (6 / 9), rel=1e-7)  # the rings keep their span
    assert hs.scaled(spec, 1.0) is spec
    assert hs.scaled(spec, 0.1) is None  # below the fewest nodes a hole takes
    def rows(nodes, rings):
        return spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"hole": spec.mesh.hole.model_copy(
            update={"circumferential": nodes, "radial_layers": rings})})})
    assert [hs.scaled(rows(64, 12), f).mesh.hole.circumferential for f in (1.5, 2.25, 3.375, 5.0625)] == [96, 144, 216, 320]  # 16 a quarter: even
    odd = rows(60, 10)  # 15 a quarter: odd, so an element's side sits on each axis, as it does at every step of its series
    assert [(hs.scaled(odd, f).mesh.hole.circumferential, hs.scaled(odd, f).mesh.hole.radial_layers) for f in (1.5, 2.25)] == [(92, 15), (132, 22)]


def test_the_rows_the_answer_settled_on_are_written_into_the_spec_and_nothing_else_changes():
    text = SPEC.read_text(encoding="utf-8")
    written = hs.with_rows(text, {"nodes": 144, "rings": 27, "growth": 1.0413479})
    hole = parse_spec(written, SPEC.name).mesh.hole
    assert (hole.circumferential, hole.radial_layers, hole.growth, hole.ring_ratio) == (144, 27, 1.0413479, 2.0)
    assert [a for a, b in zip(text.split("\n"), written.split("\n")) if a != b] == [
        line for line in text.split("\n") if line.split("=")[0].strip() in ("circumferential", "radial_layers", "growth") and "=" in line]
    with pytest.raises(ValueError, match="no \\[mesh.hole\\] table"):
        hs.with_rows("[mesh]\nmesher = \"gmsh\"\n", {"nodes": 8, "rings": 1, "growth": 1.0})


def test_a_widened_ring_is_written_into_the_spec_and_the_ring_as_built_is_left_as_it_was():
    text = SPEC.read_text(encoding="utf-8")
    written = hs.with_rows(text, {"nodes": 144, "rings": 27, "growth": 1.1104211, "ring": 4.0})
    hole = parse_spec(written, SPEC.name).mesh.hole
    assert (hole.circumferential, hole.radial_layers, hole.growth, hole.ring_ratio) == (144, 27, 1.1104211, 4.0)
    assert "ring_ratio = 4.0  # the rows the answer settled on (ADR-0030 amendment 15)" in written
    kept = hs.with_rows(text, {"nodes": 144, "rings": 27, "growth": 1.0413479, "ring": 2.0})
    assert [line for line in kept.split("\n") if line.startswith("ring_ratio")] == [line for line in text.split("\n") if line.startswith("ring_ratio")]


# ------------------------------------------------------------------------------------------------------------- the ring (amendment 15)

def test_a_wider_ring_keeps_the_rows_and_the_first_rings_thickness_and_stays_a_row_of_elements_inside_the_plate():
    spec = parse_spec(SPEC.read_text(encoding="utf-8"), SPEC.name)  # 36 mm wide, 6 mm hole, 50 mm tabs, 2 mm elements
    assert hs.widest_ring(spec) == pytest.approx((18.0 - 2.0) / 3.0)
    settled = hs.on_rows(spec, {"nodes": 144, "rings": 27, "growth": 1.0413479})
    wide = hs.with_ring(settled, 4.0)
    first = lambda hole: (hole.ring_ratio - 1.0) * 3.0 * (hole.growth - 1.0) / (hole.growth ** hole.radial_layers - 1.0)  # noqa: E731
    assert (wide.mesh.hole.circumferential, wide.mesh.hole.radial_layers, wide.mesh.hole.ring_ratio) == (144, 27, 4.0)
    assert first(wide.mesh.hole) == pytest.approx(first(settled.mesh.hole), rel=1e-6) and wide.mesh.hole.growth > settled.mesh.hole.growth
    assert element_estimate(wide) <= element_estimate(settled)  # the ring's elements as many, the plate's beyond it fewer
    assert hs.with_ring(settled, 2.0) is settled


def ringed(limit: float, size: float, at_two: float, power: float = 3.0):
    """`converging`, with an error from the ring as well: `at_two` of the answer on a ring of 2 radii, falling as (ring - 1)^-power,
    which refining the rows does not touch."""
    asked = []

    def solve(spec):
        hole = spec.mesh.hole
        asked.append((hole.circumferential, hole.radial_layers, hole.ring_ratio))
        rows = limit * (1.0 + size * (hs.size(hole.circumferential, hole.radial_layers) / hs.size(64, 12)) ** 2.0)
        return rows * (1.0 + at_two * (hole.ring_ratio - 1.0) ** -power)

    return solve, asked


def test_an_answer_the_ring_moves_is_not_settled_on_its_rows_alone_the_study_begins_again_on_the_wider_ring():
    """ADR-0030 amendment 15: the rows settle on a ring of 2 radii within the estimate, 1 % from the answer, since the ring's error does
    not move with them; the settled rows on a ring of 4 move it 0.96 %, past the mark, so the study begins again on 4 radii from the
    rows as built, settles, and a ring as wide as the plate allows (5.33 radii) moves that 0.03 %: it holds."""
    spec = parse_spec(SPEC.read_text(encoding="utf-8"), SPEC.name)
    solve, asked = ringed(0.44, 0.01, 0.01)
    study = hs.settle(spec, solve)
    assert study["settled"] and study["ring"] == {"built": 2.0, "used": 4.0} and study["rows"]["ring"] == 4.0
    first, second = study["ring_checks"]
    assert (first["ring"], first["wider"], first["held"]) == (2.0, 4.0, False) and first["move"] == pytest.approx(-0.0096, abs=2e-4)
    assert (second["ring"], second["wider"], second["held"]) == (4.0, pytest.approx(16.0 / 3.0), True) and abs(second["move"]) < hs.SETTLED
    rings = [ring for _, _, ring in asked]
    assert rings == [2.0] * 4 + [4.0] + [4.0] * 4 + [pytest.approx(16.0 / 3.0)]  # the series, its check, the series again, its check
    assert [(e["nodes"], e["rings"], e["ring"]) for e in study["solves"]] == [a for a in asked if a[2] in (2.0, 4.0)][:4] + [a for a in asked[5:9]]
    assert study["series"][-1]["ring"] == 4.0 and abs(study["series"][-1]["factor"] / 0.44 - 1.0) < hs.SETTLED


def test_the_ring_is_widened_at_most_three_times_and_an_answer_it_still_moves_is_not_known():
    text = SPEC.read_text(encoding="utf-8").replace("width = 36.0", "width = 400.0")
    spec = parse_spec(text, SPEC.name)
    solve, asked = ringed(0.44, 0.01, 0.05, power=0.5)  # an error the ring sheds slowly: every check moves it past the mark
    study = hs.settle(spec, solve)
    assert study["applies"] and not study["settled"] and len(study["ring_checks"]) == hs.RING_CHECKS
    assert [c["ring"] for c in study["ring_checks"]] == [2.0, 4.0, 8.0] and not any(c["held"] for c in study["ring_checks"])
    assert study["ring"] == {"built": 2.0, "used": 8.0}
    summary = hole_summary(study)
    assert summary["ring"] == {"built": 2.0, "used": 8.0, "checked": 16.0, "moved": study["ring_checks"][-1]["move"], "held": False, "checks": 3}
    assert hole_not_known({"verdict": {"fails": False}, "hole_study": summary})


def test_a_ring_that_reaches_the_plates_side_has_nothing_beyond_it_to_check_and_a_wider_ring_past_the_limit_leaves_the_answer_not_known(monkeypatch):
    text = SPEC.read_text(encoding="utf-8").replace("ring_ratio = 2.0", "ring_ratio = 4.0")
    study = hs.settle(parse_spec(text, SPEC.name), ringed(0.44, 0.01, 0.0)[0])  # 4 radii: checked on the 5.33 the plate allows
    assert study["settled"] and study["ring_checks"][0]["wider"] == pytest.approx(16.0 / 3.0) and study["ring_checks"][0]["held"]
    narrow = parse_spec(SPEC.read_text(encoding="utf-8").replace("ring_ratio = 2.0", "ring_ratio = 5.0"), SPEC.name)
    study = hs.settle(narrow, ringed(0.44, 0.01, 0.0)[0])  # 5 radii: the plate lets it widen by 7 %, under a quarter
    assert study["settled"] and study["ring_checks"] == [{"ring": 5.0, "wider": None, "held": True, "why": "the ring reaches the plate's side"}]
    assert hole_summary(study)["ring"] == {"built": 5.0, "used": 5.0, "checked": None, "moved": None, "held": True, "checks": 1}
    # a wider ring that would pass the element limit: the answer is not checked, so it is not known
    spec = parse_spec(SPEC.read_text(encoding="utf-8"), SPEC.name)
    fits = hs.fits
    monkeypatch.setattr(hs, "fits", lambda level, most: fits(level, most) and level.mesh.hole.ring_ratio <= 2.0)
    study = hs.settle(spec, ringed(0.44, 0.01, 0.0)[0])
    assert not study["settled"] and study["ring_checks"][0]["held"] is None and "passes 40,000 elements" in study["ring_checks"][0]["why"]
    assert hole_not_known({"verdict": {"fails": True}, "hole_study": hole_summary(study)})  # unchecked: not known, even where a ply fails


def test_the_explanation_says_how_the_ring_was_checked():
    from anisotropy_fea.explain import ring_sentence
    facts = lambda **ring: {"hole_ring_built": 2, "hole_ring": 2, "hole_ring_checked": 4, "hole_ring_moved": 0.15, "hole_ring_held": True, **ring}  # noqa: E731
    assert ring_sentence({}) is None  # a result solved before amendment 15
    assert ring_sentence(facts()) == "a refined ring round the hole of 4 radii, not 2, moved it 0.15 %"
    assert ring_sentence(facts(hole_ring=4, hole_ring_checked=8, hole_ring_moved=0.087)) == (
        "its refined ring widened from 2 to 4 hole radii, since a wider ring moved it, and one of 8 radii moved it 0.087 %")
    assert ring_sentence(facts(hole_ring_held=False, hole_ring=8, hole_ring_checked=16, hole_ring_moved=0.7)) == (
        "a refined ring round the hole of 16 radii, not 8, still moved it 0.7 %")
    assert ring_sentence(facts(hole_ring_held=None, hole_ring_moved=None)) == (
        "a refined ring round the hole of 4 radii, to check the one of 2, would pass the element limit")
    assert ring_sentence(facts(hole_ring_checked=None, hole_ring_moved=None)) == (
        "the refined ring round the hole reaches the plate's sides, so no wider ring could check it")


# ------------------------------------------------------------------------------------------------------------- the series

def converging(limit: float, size: float, order: float = 2.0):
    """A made-up answer that tends to `limit` as the hole's rows grow, by `size` times (h / h of 64 nodes and 12 rings)^order with the
    study's own measure h of the rows, and the specs solved."""
    asked = []

    def solve(spec):
        rows = (spec.mesh.hole.circumferential, spec.mesh.hole.radial_layers)
        asked.append(rows)
        return limit * (1.0 + size * (hs.size(*rows) / hs.size(64, 12)) ** order)

    return solve, asked


def test_the_rows_are_refined_until_the_answer_settles_and_the_last_rows_are_the_runs():
    spec = parse_spec(SPEC.read_text(encoding="utf-8"), SPEC.name)
    solve, asked = converging(0.44, 0.01)  # 4 % high on the rows as built, 32 nodes round the hole
    study = hs.settle(spec, solve)
    assert study["applies"] and study["settled"] and not study["at_the_limit"]
    # as built, then 1.5 times as many each step; then the settled rows once more on a ring twice as wide (amendment 15), where this
    # answer, which the ring does not move, holds
    assert asked == [(32, 6), (48, 9), (72, 14), (112, 20), (112, 20)]
    assert study["series"] == study["solves"] and study["estimate"]["left"] < hs.SETTLED
    assert study["rows"] == {"nodes": 112, "rings": 20, "elements": study["series"][-1]["elements"], "growth": study["series"][-1]["growth"],
                             "ring": 2.0}
    (check,) = study["ring_checks"]
    assert check["ring"] == 2.0 and check["wider"] == 4.0 and check["held"] and check["move"] == 0.0 and study["ring"] == {"built": 2.0, "used": 2.0}
    # the estimate is on the safe side of the error the last rows still have
    assert study["estimate"]["left"] > abs(study["series"][-1]["factor"] - 0.44) / study["series"][-1]["factor"]
    # the rule watched: each three meshes in a row against the step the next made, both covered
    assert [(w["meshes"][0]["nodes"], w["next"]["nodes"]) for w in study["watch"]] == [(32, 112)]
    assert all(w["covered"] and w["one_way"] for w in study["watch"]) and study["safety"] == hs.SAFETY  # the series' order is 2: 1.25


def test_the_rule_is_watched_by_the_step_a_fourth_mesh_makes():
    """ADR-0030 amendment 13: the rule's order and factor of safety stand on the amendment's cases, so a run with four meshes or more
    says whether the estimate the first three made covered the step the fourth made, which is the least the third's error can be when
    the series moves one way."""
    def series(*factors):
        return [{"nodes": n, "rings": r, "factor": f} for (n, r), f in zip(((64, 12), (96, 18), (144, 27), (216, 40)), factors)]

    # the cross-ply coupon's first four meshes (CASES): the first three estimated 1.7 % (order 1.80, within a tenth of 2: the formal order
    # and 1.25), the fourth stepped 0.65 %
    (cross,) = hs.watch(series(0.275749, 0.266698, 0.262343, 0.260626))
    assert cross["meshes"] == [{"nodes": 64, "rings": 12}, {"nodes": 96, "rings": 18}, {"nodes": 144, "rings": 27}]
    assert cross["next"] == {"nodes": 216, "rings": 40} and cross["covered"] and cross["one_way"]
    assert cross["estimate"] == pytest.approx(0.01660, abs=5e-5) and cross["step"] == pytest.approx(0.001717 / 0.262343)
    # a fourth mesh that steps further than the three estimated: not covered
    (short,) = hs.watch(series(1.0, 0.99, 0.985, 0.95))
    assert short["covered"] is False and short["step"] > short["estimate"]
    # three that move no one way make no estimate to compare
    (none,) = hs.watch(series(1.0, 0.99, 0.995, 0.994))
    assert none["estimate"] is None and none["covered"] is None
    assert hs.watch(series(1.0, 0.99, 0.985)) == []


def test_where_the_next_rows_pass_the_limit_the_series_ends_at_the_largest_rows_that_fit():
    spec = parse_spec(SPEC.read_text(encoding="utf-8"), SPEC.name)
    most = element_estimate(hs.scaled(spec, 3.0))
    solve, asked = converging(0.44, 0.7, order=1.0)  # slow: no series of 1.5 settles it within the limit
    study = hs.settle(spec, solve, most=most)
    finest = hs.finest_factor(spec, most)
    assert study["at_the_limit"] and not study["settled"]
    assert [(e["nodes"], e["rings"]) for e in study["series"]] == [
        (hs.scaled(spec, finest / s).mesh.hole.circumferential, hs.scaled(spec, finest / s).mesh.hole.radial_layers) for s in (2.25, 1.5, 1.0)]
    assert study["series"][-1]["elements"] <= most < element_estimate(hs.scaled(spec, finest + 1.0 / hs.FINEST_STEPS))
    assert len(asked) == len(set(asked))  # no mesh solved twice
    # rows as built past the limit are left to the setup check, which refuses them
    assert hs.settle(spec, solve, most=10)["applies"] is False


# ------------------------------------------------------------------------------------------------------------- the answer and its words

def summary_with(settled: bool, fails: bool, factors=(0.4706, 0.4533, 0.4445)) -> dict:
    series = [{"nodes": n, "rings": r, "elements": e, "factor": f} for (n, r, e), f in zip(((64, 12, 10556), (96, 18, 13052), (144, 27, 17516)), factors)]
    study = {"applies": True, "settled": settled, "estimate": {"left": 0.0012 if settled else 0.0098, "ratio": 0.5, "monotone": True},
             "mark": hs.SETTLED, "rows": {"nodes": 144, "rings": 27, "elements": 17516, "growth": 1.04}, "solves": series, "series": series,
             "at_the_limit": not settled, "most": 40000, "ratio": hs.RATIO}
    return {"verdict": {"basis": "gauge", "earliest": "max_stress", "fails": fails, "factor": factors[-1]},
            "fpf_gauge": {"max_stress": {"ply": 1, "angle": 0.0, "face": None}},
            "hole_peak": {"peak": 5.458, "measured_to": 4.2194, "beyond": True}, "hole_study": hole_summary(study)}


def test_a_study_that_settled_decides_the_answer_and_one_that_did_not_is_not_known_unless_each_finer_mesh_lowered_a_failing_factor():
    assert hole_not_known(summary_with(True, False)) is False  # settled: the peak's bound of amendment 12 no longer judges a run
    assert hole_not_known(summary_with(False, False)) is True
    assert hole_not_known(summary_with(False, True)) is False  # fails, and R fell at every step: it fails all the same
    assert hole_not_known(summary_with(False, True, (0.4445, 0.4533, 0.4706))) is True  # R rose with the mesh: a fail is not known either
    assert "not_known" not in run_answer(summary_with(True, False)) and run_answer(summary_with(False, False))["not_known"] is True
    # a quick solve has no study: the peak's bound still judges it (amendment 12)
    quick = {**summary_with(True, False), "hole_study": None}
    assert hole_not_known(quick) is True and hole_not_known({**quick, "hole_peak": {"peak": 3.0, "measured_to": 4.2194, "beyond": False}}) is False
    summary = hole_summary({"applies": False, "why": "no criterion"})
    assert summary is None


@needs_gmsh
def test_a_cross_ply_coupon_the_default_rows_read_7_percent_strong_settles_within_the_limit_and_says_so(tmp_path):
    """[0/90]2s as one ply on the tool's coupon (100 by 300 mm, 5 mm hole), strength along the pull only, as the Lekhnitskii regression
    (tests/test_lekhnitskii_hole.py) sets it. The default rows read the stress at the edge 6.95 % under Kt S; the study refines them by
    1.5 until the next would pass the limit, then solves the series ending at the largest rows that fit, which settles. A finer solve
    (512 nodes and 96 rings, 80,444 elements, past the limit) reads R 0.43815 (2026-12-05): the settled rows are within the estimate of it."""
    spec = spec_of(coupon_values(0.0, CROSS_PLY), tmp_path)
    study = hs.settle(spec)
    assert study["settled"] and study["at_the_limit"]
    assert [(e["nodes"], e["rings"]) for e in study["solves"]] == [(64, 12), (96, 18), (144, 27), (216, 40), (136, 26), (208, 39), (312, 58)]
    assert study["ring"]["used"] == 2.0 and study["ring_checks"][0]["held"]  # on 2 mm elements a ring of 4 radii leaves it where it is
    last = study["series"][-1]
    assert last["elements"] <= hs.MOST_ELEMENTS and study["estimate"]["left"] < hs.SETTLED
    assert abs(last["factor"] - 0.43815) / 0.43815 < study["estimate"]["left"]
    assert study["solves"][0]["factor"] == pytest.approx(0.470626, rel=1e-4)  # the default rows: 7 % strong
    # the run's answer on the settled rows, read at the edge against Lekhnitskii's Kt S, and the sentence that says how it was found
    summary = summary_of(hs.scaled(spec, last["nodes"] / spec.mesh.hole.circumferential), tmp_path)
    assert summary["verdict"]["factor"] == pytest.approx(last["factor"], rel=1e-9)
    assert abs(compared(summary, 0.0, CROSS_PLY)["difference"]) < hs.SETTLED
    summary["hole_study"] = hole_summary(study)
    said = " ".join(result_sentences(fact_sheet(summary, {}, "mm-N-MPa", LABELS)))
    assert ("The mesh round the hole was refined until the answer settled: 7 meshes, from 64 to 312 nodes round the hole, the error left "
            "estimated at ") in said
    assert "past the 4.219 the mesh round the hole is measured for" not in said  # the study, not the peak's bound, judges a run


@needs_gmsh
def test_on_elements_large_against_the_hole_the_ring_check_finds_the_error_the_rows_cannot_and_the_answer_settles_on_a_wider_ring(tmp_path):
    """ADR-0030 amendment 15, on the tool's coupon (100 by 300 mm, 5 mm hole, axis 1 across the pull, strength along the pull only) with
    elements of 5 mm, twice the hole's radius. On the default ring of 2 radii the rows settle at R 3.5315 within an estimated 0.48 %,
    1.4 % above the answer on a ring of 6 radii at the largest rows the limit allows (416 nodes and 77 rings, R 3.4833, 2026-12-08): the
    plate's elements beyond the ring read the stress there coarsely, and refining the rows does not touch them. The settled rows on a ring
    of 4 radii move R 1.1 %, so the study begins again on 4 radii, settles, and a ring of 8 moves that 0.09 %."""
    spec = spec_of({**coupon_values(90.0), "element_size": 5.0}, tmp_path)
    assert spec.mesh.hole.ring_ratio == 2.0
    study = hs.settle(spec)
    assert study["settled"] and study["ring"] == {"built": 2.0, "used": 4.0} and study["rows"]["ring"] == 4.0
    first, second = study["ring_checks"]
    assert not first["held"] and first["answer"] == pytest.approx(3.53147, rel=1e-4) and first["move"] < -0.01
    assert second["held"] and second["wider"] == 8.0 and abs(second["move"]) < hs.SETTLED
    last = study["series"][-1]["factor"]
    assert abs(last - 3.48331) / 3.48331 < hs.SETTLED and abs(first["answer"] - 3.48331) / 3.48331 > 0.01
    # the run's answer on the rows and the ring it settled on, and the sentence that says how it was found
    ring = spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"hole": spec.mesh.hole.model_copy(update={"ring_ratio": 4.0})})})
    summary = summary_of(hs.on_rows(ring, study["rows"]), tmp_path)
    assert summary["verdict"]["factor"] == pytest.approx(last, rel=1e-9)
    summary["hole_study"] = hole_summary(study)
    said = " ".join(result_sentences(fact_sheet(summary, {}, "mm-N-MPa", LABELS)))
    assert "; its refined ring widened from 2 to 4 hole radii, since a wider ring moved it, and one of 8 radii moved it 0.0" in said


@needs_gmsh
def test_on_the_products_own_elements_the_ring_check_holds_and_leaves_the_ring_and_the_answer_as_they_were(tmp_path):
    """The check that must not fire (ADR-0030 amendment 15): the same coupon on the product's 2 mm elements. The series settles on 144
    nodes and 27 rings as it did before the check; the check on 4 radii moves R 0.15 %, inside the mark, so the ring stays as built, no
    series begins again, and the answer is the series' own, 0.31 % from the ring of 6 radii at the largest rows (R 3.4833)."""
    spec = spec_of({**coupon_values(90.0), "element_size": 2.0}, tmp_path)
    study = hs.settle(spec)
    assert study["settled"] and study["ring"] == {"built": 2.0, "used": 2.0} and study["rows"]["ring"] == 2.0
    assert [(e["nodes"], e["rings"]) for e in study["solves"]] == [(64, 12), (96, 18), (144, 27)]  # the series as before; the check is kept apart
    (check,) = study["ring_checks"]
    assert check["held"] and check["wider"] == 4.0 and abs(check["move"]) < hs.SETTLED
    last = study["series"][-1]["factor"]
    assert check["answer"] == last and abs(last - 3.48331) / 3.48331 < hs.SETTLED
    summary = summary_of(hs.on_rows(spec, study["rows"]), tmp_path)
    summary["hole_study"] = hole_summary(study)
    said = " ".join(result_sentences(fact_sheet(summary, {}, "mm-N-MPa", LABELS)))
    assert "; a refined ring round the hole of 4 radii, not 2, moved it 0.1545 %." in said  # the sheet keeps four figures


@needs_gmsh
def test_a_ring_that_reaches_a_narrow_strips_sides_is_not_checked_and_the_run_says_so_as_a_limit(tmp_path):
    """A 16 mm strip with the 5 mm hole on 2 mm elements: the ringed square of 2 radii can widen only to 2.4 radii (a row of elements
    inside each side), under a quarter more, so there is nothing beyond it to check (ADR-0030 amendment 15). The answer settles on its
    rows, the ring is left as built, and the explanation and the QA check say that no wider ring could check it."""
    from anisotropy_fea.qa import hole_check
    spec = spec_of({**coupon_values(90.0), "width": 16.0, "element_size": 2.0}, tmp_path)
    assert hs.widest_ring(spec) == pytest.approx(2.4)
    study = hs.settle(spec)
    assert study["settled"] and study["ring"] == {"built": 2.0, "used": 2.0}
    assert study["ring_checks"] == [{"ring": 2.0, "wider": None, "held": True, "why": "the ring reaches the plate's side"}]
    assert [(e["nodes"], e["rings"]) for e in study["solves"]] == [(64, 12), (96, 18), (144, 27), (216, 40)]  # no solve for a check
    summary = summary_of(hs.on_rows(spec, study["rows"]), tmp_path)
    summary["hole_study"] = hole_summary(study)
    assert summary["hole_study"]["ring"] == {"built": 2.0, "used": 2.0, "checked": None, "moved": None, "held": True, "checks": 1}
    said = " ".join(result_sentences(fact_sheet(summary, {}, "mm-N-MPa", LABELS)))
    assert "; the refined ring round the hole reaches the plate's sides, so no wider ring could check it." in said
    qa = hole_check(study)
    assert qa["verdict"] == "pass" and qa["message"].endswith("Its refined ring reaches the plate's sides, so no wider ring could check it.")


@needs_gmsh
def test_a_study_that_cannot_settle_within_its_limit_leaves_the_answer_not_known_with_its_series(tmp_path):
    """The same coupon held to 20,000 elements: no series that fits settles, so the answer is not known from this mesh, the factor
    reads as holding, and the sentence gives the series rather than its last value as the answer."""
    values = {**coupon_values(0.0, CROSS_PLY), "own_F1t": 3000.0}  # strong enough to hold as read
    spec = spec_of(values, tmp_path)
    study = hs.settle(spec, most=20_000)
    assert study["applies"] and not study["settled"] and study["at_the_limit"]
    assert all(entry["elements"] <= 20_000 for entry in study["solves"]) and len(study["series"]) == 3
    summary = summary_of(spec, tmp_path)
    summary["hole_study"] = hole_summary(study)
    assert summary["verdict"]["fails"] is False and hole_not_known(summary) and run_answer(summary)["not_known"] is True
    assert [entry["factor"] for entry in summary["hole_study"]["series"]] == [entry["factor"] for entry in study["series"]]
    said = " ".join(result_sentences(fact_sheet(summary, {}, "mm-N-MPa", LABELS)))
    assert "the laminate reads as holding at the applied loading" in said
    assert ("The mesh round the hole was refined to the finest the element limit allows, " in said
            and "and the answer did not settle (the factor on the last meshes " in said
            and "whether the laminate holds is not known from this mesh." in said)


@needs_gmsh
def test_with_no_criterion_the_study_settles_the_peak_stress_at_the_hole_by_the_same_rule_and_says_it_is_a_stress(tmp_path):
    """ADR-0030 amendment 14. The cross-ply coupon above with no criterion chosen: the run has no factor, and on the rows as built its
    stress at the hole's edge reads 6.8 % under Lekhnitskii's Kt S, as the factor read 7 % strong. The study settles the peak stress at
    the hole instead, by the same series, estimate and mark: the same seven meshes, settled at the limit, and on the settled rows the
    peak is within the estimate of Kt S (0.19 % under, the estimate 0.40 %, 2026-12-08). The run's fields give that peak, and its
    sentences say what settled: a stress, not a strength."""
    spec = spec_of({**coupon_values(0.0, CROSS_PLY), "criteria": "none"}, tmp_path)
    assert spec.output.fpf_criteria == []
    study = hs.settle(spec)
    assert study["applies"] and study["on"] == "peak" and study["settled"] and study["at_the_limit"]
    assert [(e["nodes"], e["rings"]) for e in study["solves"]] == [(64, 12), (96, 18), (144, 27), (216, 40), (136, 26), (208, 39), (312, 58)]
    last = study["series"][-1]
    assert isinstance(last["factor"], hs.Peak) and study["estimate"]["left"] < hs.SETTLED
    k = kt(**pull_constants(**CROSS_PLY, angle=0.0))

    def against_closed_form(summary: dict) -> float:
        far = summary["test_method"]["force"] / summary["test_method"]["area"]  # S: the reaction over the gross section
        return summary["hole_edge"]["value"] / (k * far) - 1.0

    first = summary_of(spec, tmp_path, criteria=())
    assert first["verdict"] is None and first["hole_edge"]["value"] == pytest.approx(study["solves"][0]["factor"], rel=1e-9)
    assert against_closed_form(first) < -0.06  # the rows as built: read low with no word of it before this amendment
    summary = summary_of(hs.scaled(spec, last["nodes"] / spec.mesh.hole.circumferential), tmp_path, criteria=())
    assert summary["hole_edge"]["value"] == pytest.approx(last["factor"], rel=1e-9)
    assert abs(against_closed_form(summary)) < study["estimate"]["left"]
    summary["hole_study"] = hole_summary(study)
    assert summary["hole_study"]["on"] == "peak" and not hole_not_known(summary) and run_answer(summary) is None
    said = " ".join(result_sentences(fact_sheet(summary, {}, "mm-N-MPa", LABELS)))
    assert said.startswith("No failure criterion was asked for, so first-ply failure is not reported. The peak stress at the hole is "
                           f"{number(printed(last['factor']))} MPa")
    assert ("With no failure criterion, the mesh round the hole was refined until the peak stress at the hole settled: 7 meshes, from 64 to "
            "312 nodes round the hole, the error left estimated at ") in said and "It is a stress, not a strength." in said
    # held to 20,000 elements it does not settle, and the sentence says the stress is not known from this mesh
    short = hs.settle(spec, most=20_000)
    assert short["on"] == "peak" and not short["settled"]
    summary["hole_study"] = hole_summary(short)
    assert hole_not_known(summary)
    said = " ".join(result_sentences(fact_sheet(summary, {}, "mm-N-MPa", LABELS)))
    assert "and the peak stress at the hole did not settle (on the last meshes " in said and "it is not known from this mesh" in said


def test_the_peak_stress_at_the_hole_is_read_on_the_hole_and_not_on_the_coupons_own_sides():
    """`fields.hole_edge_stress` reads only the free-edge points inside the outline, and the stress along the edge: at a point where the
    edge runs along the pull, the stress along the pull."""
    from types import SimpleNamespace

    import numpy as np
    from anisotropy_engine.laminate import Ply

    from anisotropy_fea.fields import hole_edge_stress
    from anisotropy_fea.free_edges import EdgeStates

    lamina = library_material("im7-8552").lamina
    section = SimpleNamespace(plies=[Ply(material=lamina, angle_deg=0.0, thickness_m=0.001)])
    # a square of 1 by 1, its outline at 0 and 1, of one section of one ply along the pull
    mesh = SimpleNamespace(xy=np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]), element_section=[0, 0, 0], sections=[section])
    solution = SimpleNamespace(mesh=mesh)
    strain = np.array([[0.0, 0.02, 0.0], [0.0, 0.01, 0.0], [0.0, 0.0, 0.0]])  # the first on the outline, the others inside it
    edges = EdgeStates(element=np.array([0, 1, 2]), xy=np.array([[1.0, 0.5], [0.6, 0.5], [0.5, 0.6]]), strain=strain, curvature=None,
                       strain_12=[], stress_12=[])
    found = hole_edge_stress(solution, edges)
    assert found["point"] == 1 and found["element"] == 1  # the outline's own side, stressed more, is left out
    assert found["value"] == pytest.approx(0.01 * lamina.E2 / (1 - lamina.nu12**2 * lamina.E2 / lamina.E1), rel=1e-9)  # Q22 eps_y
    assert hole_edge_stress(solution, EdgeStates(element=np.array([0]), xy=np.array([[0.0, 0.5]]), strain=strain[:1], curvature=None,
                                                 strain_12=[], stress_12=[])) is None


# ------------------------------------------------------------------------------------------------------------- the cases it was checked on

QUASI = [45, 0, -45, 90, 90, -45, 0, 45]
CROSS = [0, 90, 0, 90, 90, 0, 90, 0]
# ADR-0030 amendment 13: the tool's coupon (100 by 300 mm, 50 mm tabs, 1 mm pull) with eight plies of IM7/8552 of 0.18288 mm and the
# library's strengths, maximum stress and Tsai-Hill, solved by our kernel alone on 2026-12-05. `solves`: R on each mesh the rule asked
# for, in its order (nodes round the hole, rings). `best`: the best value of finer solves, at 2.25 and 3.375 times the last rows where
# they fit 160,000 elements, extrapolated where both ran; for [0/90]2s the lowest of three finer solves, which scatter by 0.01 %.
# [0/15/0/-15]s at 216 nodes and 40 rings solved on 2026-12-05 for the factor of 3, which asks for it.
CASES = {
    "[45/0/-45/90]s, 5 mm hole": (QUASI, 5.0, {(64, 12): 0.504019, (96, 18): 0.501720, (144, 27): 0.500798}, 0.500137),
    "[90]8, 5 mm hole": ([90] * 8, 5.0, {(64, 12): 0.566865, (96, 18): 0.565140, (144, 27): 0.564451}, 0.563984),
    "[0/15/0/-15]s, 5 mm hole": ([0, 15, 0, -15, -15, 0, 15, 0], 5.0, {(64, 12): 0.282788, (96, 18): 0.271466, (144, 27): 0.268717,
                                                                      (216, 40): 0.268266}, 0.267598),
    "[0/90]2s, 5 mm hole": (CROSS, 5.0, {(64, 12): 0.275749, (96, 18): 0.266698, (144, 27): 0.262343, (216, 40): 0.260626, (136, 26): 0.262718,
                                         (208, 39): 0.260702, (312, 58): 0.260228}, 0.260014),
    "[0]8, 5 mm hole": ([0] * 8, 5.0, {(64, 12): 0.206389, (96, 18): 0.189334, (144, 27): 0.179395, (216, 40): 0.176206, (136, 26): 0.181082,
                                       (208, 39): 0.175966, (312, 58): 0.175105}, 0.175061),
    "[45/0/-45/90]s, 40 mm hole": (QUASI, 40.0, {(160, 30): 0.497569, (240, 45): 0.497140, (360, 68): 0.496957}, 0.496845),
    "[0/90]2s, 40 mm hole": (CROSS, 40.0, {(160, 30): 0.325500, (240, 45): 0.323689, (360, 68): 0.323256}, 0.323175),
}


def case_spec(angles: list[float], hole: float, folder: Path, ply: float = 0.18288):
    lamina = library_material("im7-8552").lamina
    material = {"E1": lamina.E1 / 1e6, "E2": lamina.E2 / 1e6, "G12": lamina.G12 / 1e6, "nu12": lamina.nu12}
    strengths = {f"own_{key}": getattr(lamina.strengths, key) / 1e6 for key in ("F1t", "F1c", "F2t", "F2c", "F6")}
    values = {**coupon_values(0.0, material), **strengths, "criteria": "all", "ply_thickness": ply, "angles": angles, "hole_diameter": hole}
    return spec_of(values, folder)


@pytest.mark.parametrize("case", CASES)
def test_on_every_case_it_was_checked_on_the_rule_asks_for_the_same_meshes_and_its_estimate_covers_the_error_left(case, tmp_path):
    """The rule run on the answers each mesh gave, with nothing solved: it asks for the meshes it asked for, and its estimate is over the
    error its answer has against the best value of finer solves. Every case settles but [0]8: on the three ending at the largest rows
    the limit allows its series shows an order of 4.3, and held to 2 with the factor of 3 its estimate is 1.2 %, so it is "Not known
    yet" though its answer is 0.025 % from the best value: the rule careful, not wrong. (A factor of 1.5 on the order as shown, the
    rule as first proposed, settled all eight, but with the order held to 2 it left [0/15/0/-15]s under its own error.)"""
    angles, hole, solves, best = CASES[case]
    spec = case_spec(angles, hole, tmp_path)
    study = hs.settle(spec, lambda level: solves[(level.mesh.hole.circumferential, level.mesh.hole.radial_layers)])
    assert [(e["nodes"], e["rings"]) for e in study["solves"]] == list(solves)
    assert study["settled"] == (case != "[0]8, 5 mm hole") and study["at_the_limit"] == (len(solves) == 7)
    last = study["series"][-1]["factor"]
    assert abs(last - best) / best < study["estimate"]["left"]
    assert (study["estimate"]["left"] < hs.SETTLED) == study["settled"]
    assert (study["solves"][0]["factor"] - best) / best > 0  # the rows as built read every one of them strong
    # the rule watched: where the series from the rows as built ran to four meshes, the estimate the first three made covered the fourth's step
    assert len(study["watch"]) == (1 if len(solves) >= 4 else 0) and all(w["covered"] for w in study["watch"])


@needs_gmsh
@pytest.mark.parametrize("case", CASES)
def test_the_kernel_still_gives_each_case_its_recorded_answer_on_the_rows_as_built(case, tmp_path):
    """Ties the recorded series to the kernel as it is: a change that moves the first answer means the cases are solved again."""
    angles, hole, solves, _ = CASES[case]
    spec = case_spec(angles, hole, tmp_path)
    first = next(iter(solves))
    assert (spec.mesh.hole.circumferential, spec.mesh.hole.radial_layers) == first
    assert hs.answer_factor(spec) == pytest.approx(solves[first], rel=2e-6)


@needs_gmsh
def test_thin_and_thick_plies_give_the_same_answer_on_this_membrane_coupon(tmp_path):
    """Plies of 0.035 mm and of 0.35 mm, every ply alike: R does not depend on the plies' thickness, so the cases above hold for them."""
    answers = []
    for ply in (0.035, 0.35):
        (tmp_path / str(ply)).mkdir()
        answers.append(hs.answer_factor(case_spec(QUASI, 5.0, tmp_path / str(ply), ply=ply)))
    assert answers == pytest.approx([CASES["[45/0/-45/90]s, 5 mm hole"][2][(64, 12)]] * 2, rel=2e-6)


@needs_gmsh
def test_a_coupon_that_names_no_standard_carries_the_peak_stress_at_its_hole_on_the_full_run_and_the_preview(tmp_path):
    """ADR-0030 amendment 14 as first built read the peak stress at the hole only where the coupon named a standard (`method_inputs`
    carries the hole's diameter only then), so a coupon typed with no standard, as the form allows, was studied on that peak and the
    page printed none: no "Peak stress at the hole" line and no value in its sentences (found by a benchmark run, 2026-12-08). The
    public open-hole spec names no standard; with no criterion, the full run's fields (examples/build_model.py, as run_coupon.py runs it)
    and the preview's (tools/studio_tool.py) both carry it, the same value."""
    import subprocess

    from anisotropy_fea.femodel import build_model
    from anisotropy_fea.quality import element_quality
    from anisotropy_fea.spec import load_spec
    from anisotropy_fea.test_quantities import method_inputs

    text = SPEC.read_text(encoding="utf-8").replace('fpf_criteria = ["max_stress", "tsai_hill", "tsai_wu"]', "fpf_criteria = []")
    assert "fpf_criteria = []" in text and "test_method" not in text
    path = tmp_path / "open-hole-no-standard.toml"
    path.write_text(text, encoding="utf-8")
    spec = load_spec(path)
    assert method_inputs(spec) is None and spec.output.fpf_criteria == []
    out = tmp_path / "kernel"
    script = Path(__file__).parents[1] / "examples" / "build_model.py"
    done = subprocess.run([sys.executable, str(script), str(path), "--out", str(out), "--drawings", "without"], capture_output=True)
    assert done.returncode == 0, done.stderr.decode("utf-8", errors="replace")
    summary = json.loads((out / f"{path.stem}-fields.json").read_text(encoding="utf-8"))["summary"]
    edge = summary["hole_edge"]
    assert summary["verdict"] is None and "test_method" not in summary and edge["value"] > 0
    spec_dir = Path(__file__).parents[1] / "tools"
    sys.path.insert(0, str(spec_dir))
    import studio_tool  # noqa: E402

    model = build_model(spec)
    data, _ = studio_tool.solved(model, element_quality(model.mesh.xy, model.mesh.corners), {})
    assert data["summary"]["hole_edge"]["value"] == pytest.approx(edge["value"], rel=1e-9)


def test_a_series_whose_coarse_step_is_the_shorter_shows_its_order_and_one_whose_steps_grow_shows_none():
    """Uneven steps whose coarse ratio is the smaller (ADR-0030 amendment 20): steps of 1.05 then 1.5 make a coarse step about a sixth
    of the fine one at the second order, and the order was not found (the fixed point started below zero). Every order from 0.5 to 3 is
    found on step ratios 1.03 to 2.2 either way round, and a series whose steps grow as the mesh is refined has none."""
    h = [1.05 * 1.5, 1.5, 1.0]
    found = hs.estimate([1.0 + 50.0 * x**2 for x in h], h, quantity=hs.HOLE_EDGE)
    assert found["monotone"] and found["order"] == pytest.approx(2.0, rel=1e-6)
    ratios = (1.03, 1.2, 1.5, 2.2)
    for p in (0.5, 1.0, 2.0, 3.0):
        for r32 in ratios:
            for r21 in ratios:
                sizes = [r32 * r21, r21, 1.0]
                closing = [1.0 + 0.3 * x**p for x in sizes]
                assert hs.observed_order(closing[1] - closing[0], closing[2] - closing[1], r32, r21) == pytest.approx(p, rel=1e-6)
                growing = [1.0 + 0.3 * x**-p for x in sizes]
                assert hs.observed_order(growing[1] - growing[0], growing[2] - growing[1], r32, r21) is None
