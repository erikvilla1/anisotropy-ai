"""A repair's slice with its mirror image joined on (ADR-0141 amendment 16)."""

from __future__ import annotations

import copy
import dataclasses

import numpy as np
import pytest
from anisotropy_engine.repair.repair_file import repair_from_dict
from anisotropy_fea import repair_plies
from anisotropy_fea.ply_damage import Held, Holder, largest_load
from anisotropy_fea.repair_plies import build_plies_model, gauge_chord, headline, plies_report, run_plies, with_earlier
from anisotropy_fea.whole_slice import STRENGTHS, whole_slice
from test_repair_plies import SMALL

GRIPPED = {**SMALL, "patch": {"shape": "strip"}, "panel": {"length": 80.0, "width": 26.0, "held": "ends"}}


@pytest.fixture(scope="module", params=[SMALL, GRIPPED], ids=["round", "gripped strip"])
def pair(request):
    """A half slice as the run builds it, and its whole."""
    built = build_plies_model(repair_from_dict(copy.deepcopy(request.param))[0])
    return built, whole_slice(built.model, built.end, weaker=0)  # two sides exactly alike, so that it can be held to the half


def test_the_whole_slice_has_the_halfs_nodes_once_on_the_cut_and_twice_elsewhere(pair) -> None:
    built, whole = pair
    half, model = built.model, whole.model
    on_cut = int((np.abs(half.nodes[:, 0]) < 1e-12).sum())
    assert len(model.nodes) == 2 * len(half.nodes) - on_cut and len(model.elements) == 2 * len(half.elements)
    # the bond is as long as twice the half's: a pair on the cut stands for both sides of it
    assert model.weight.sum() == pytest.approx(2 * half.weight.sum(), rel=1e-12)
    corners = model.nodes[model.elements[:, :4]]
    x, z = corners[:, :, 0], corners[:, :, 1]
    area = 0.5 * (x * np.roll(z, -1, 1) - np.roll(x, -1, 1) * z).sum(axis=1)
    assert (area > 0).all() and area[: len(half.elements)] == pytest.approx(area[len(half.elements):])


def test_until_a_break_begins_the_whole_slice_answers_as_the_half_does(pair) -> None:
    """The cut is a plane of symmetry there: loads, movements and damage are the half's, cracks and a softening bond among them."""
    built, whole = pair
    one, both = Holder(built.model, tied=built.end), Holder(whole.model, tied=whole.end)
    assert both.onset_load == pytest.approx(one.onset_load, rel=1e-8)
    a, b = one.begin(), both.begin()
    for share in (0.9, 1.2, 1.4):
        half, now = one.hold(share * one.onset_load, a, 2000), both.hold(share * one.onset_load, b, 2000)
        assert half.held and now.held
        a, b, told = half.damage, now.damage, whole.as_half(now)
        assert np.abs(told.displacement - half.displacement).max() < 1e-6 * np.abs(half.displacement).max()
        assert told.movement == pytest.approx(half.movement, rel=1e-6)
        assert max(np.abs(x - y).max() for x, y in zip((told.damage.bond, *told.damage.plies), (half.damage.bond, *half.damage.plies))) < 1e-6
    assert any((x > 0).any() for x in (a.bond, *a.plies)), "damage had begun"


def test_the_whole_slices_pairs_take_the_bondlines_turn_as_by_hand(pair) -> None:
    """The slip a turn of the bondline gives (ADR-0195), on both sides of the cut. Turned rigidly the slice strains no adhesive, so
    no pair slips; moved across the bond by a x^2 + b x, which is not alike either side of the cut, a pair a bondline t thick
    slips t (2 a x + b); and any stress in the pairs puts no force and no moment on the slice."""
    _, whole = pair
    model = whole.model
    x, z = model.nodes.T
    thickness = z[model.over] - z[model.under]
    assert (thickness > 0).all() and (x[model.under] < 0).any() and (x[model.under] > 0).any()
    moved = np.zeros(model.size)
    moved[0::2], moved[1::2] = -1e-3 * z, 1e-3 * x
    assert np.abs(model.jumps(moved)[1]).max() < 1e-9 * 1e-3 * thickness.max()
    a, b = 3.0, 0.02
    moved[0::2], moved[1::2] = 0.0, a * x**2 + b * x
    by_hand = thickness * (2 * a * x[model.under] + b)
    assert np.abs(model.jumps(moved)[1] - by_hand).max() < 1e-9 * np.abs(by_hand).max()
    shear = model.weight * np.random.default_rng(3).normal(size=len(model.weight))
    force = model.turn.T @ shear
    np.add.at(force, 2 * model.over, shear)
    np.add.at(force, 2 * model.under, -shear)
    size = np.abs(shear).sum()
    assert abs(force[0::2].sum()) < 1e-9 * size and abs(force[1::2].sum()) < 1e-9 * size
    assert abs((x * force[1::2] - z * force[0::2]).sum()) < 1e-9 * size * thickness.max()


def test_the_halfs_damage_is_put_on_both_sides_and_told_back_as_the_worse(pair) -> None:
    built, whole = pair
    rng, count = np.random.default_rng(1), len(built.model.elements)
    begin = Holder(built.model, tied=built.end).begin()
    damage = dataclasses.replace(begin, bond=rng.random(len(begin.bond)), plies=tuple(rng.random(count) for _ in begin.plies))
    both = whole.damage(damage)
    for own, two in zip(damage.plies, both.plies):
        assert np.array_equal(two[:count], own) and np.array_equal(two[count:], own)
    held = Holder(whole.model, tied=whole.end).hold(1.0, whole.damage(begin), 50)
    worse = [one.copy() for one in both.plies]
    worse[0][count + 3] = 2.0
    told = whole.as_half(dataclasses.replace(held, damage=dataclasses.replace(both, plies=tuple(worse))))
    assert told.damage.plies[0][3] == 2.0 and np.array_equal(told.damage.bond, damage.bond)
    assert np.array_equal(np.delete(told.damage.plies[0], 3), np.delete(damage.plies[0], 3))


def test_a_hold_ends_where_a_break_begins_in_a_watched_element_and_says_so(pair) -> None:
    """With the fibres beside the cut weak, the first break is there: the half says "break" and gives no finding of the load."""
    built, _ = pair
    first = np.flatnonzero(built.built.mesh.cell[:, 0] == 0)
    plies = copy.deepcopy(built.model.plies)
    strength = np.array(plies.fibre_tension)
    strength[first] *= 1e-3
    plies.fibre_tension = strength
    holder = Holder(dataclasses.replace(built.model, plies=plies), tied=built.end, watched=first)
    now = holder.hold(holder.onset_load * 1.05, holder.begin(), 500)
    assert (now.why, now.held) == ("break", False)


def test_a_model_not_held_along_the_load_on_the_cut_is_refused(pair) -> None:
    built, _ = pair
    loose = dataclasses.replace(built.model, fixed=built.model.fixed[1:])
    with pytest.raises(ValueError, match="only where it is held along the load on the cut"):
        whole_slice(loose, built.end)


def _case(**changes) -> dict:
    return {**SMALL, **{table: {**SMALL.get(table, {}), **values} for table, values in changes.items()}}


# a small hole through plies at 45 degrees: its fibres break at both of the hole's edges
EDGES = _case(damage={"diameter": 2.5}, parent={"layup": [0, 45, -45, 0]})


def _whole_from_the_first_load(case: dict, seed: int) -> float:
    """The load a whole slice holds that is carried whole from its first load, its elements' strengths at random within 0.1 %: nobody
    says which side is the weaker, and nothing is taken from a half."""
    built = build_plies_model(repair_from_dict(copy.deepcopy(case))[0])
    model, tied = (whole := whole_slice(built.model, built.end, weaker=0)).model, whole.end
    share = 1 + 1e-3 * np.random.default_rng(seed).uniform(-1, 1, len(model.elements))
    for name in STRENGTHS:
        setattr(model.plies, name, getattr(model.plies, name) * share)
    model.plies.setup(model.nodes, model.elements)
    held, _, _ = largest_load(model, solves=max(1000, len(model.weight)), tied=tied)
    return held[-1].load


class _Unwatched(Holder):
    """The half carried on after its break, as every run was before amendment 16."""

    def __init__(self, *args, watched=None, **options) -> None:
        super().__init__(*args, **options)


def test_a_repair_that_breaks_at_the_holes_edges_holds_what_its_whole_slice_does(monkeypatch) -> None:
    """The fault this record's amendment 16 mends, on a small case. The half breaks the fibres at both edges of the hole at once and holds
    more than the whole slice, whose two sides are not exactly alike; the run holds what the whole does. No number is written here: each
    of the three loads is worked out."""
    repair = repair_from_dict(copy.deepcopy(EDGES))[0]
    run = run_plies(repair)
    whole = _whole_from_the_first_load(EDGES, seed=1)
    monkeypatch.setattr(repair_plies, "Holder", _Unwatched)
    half = run_plies(repair)
    assert run.whole_slice and not half.whole_slice
    assert half.load > 1.01 * whole  # 1.8 % high here; the worst found on larger repairs is about 16 %
    assert run.load == pytest.approx(whole, rel=0.01)


def test_the_gauges_chord_goes_on_in_the_whole_slice_after_a_break(monkeypatch) -> None:
    """A gripped strip with a weak spot in its patch's top ply over the hole's middle, whose fibres break there before the gauge reads the
    chord's second strain: the load of that strain is the whole slice's, held whole from no damage, its gauge read here by hand."""
    case = copy.deepcopy({**GRIPPED, "panel": {**GRIPPED["panel"], "gauge": 25.0}})
    built = build_plies_model(repair_from_dict(case)[0])
    plies, cell = built.model.plies, built.built.mesh.cell
    middle = np.flatnonzero((cell[:, 0] == 0) & (plies.angle_deg == 0))
    strength = np.array(plies.fibre_tension)
    strength[middle[np.argmax(cell[middle, 1])]] *= 0.05
    plies.fibre_tension = strength
    plies.setup(built.model.nodes, built.model.elements)
    joins = []
    monkeypatch.setattr(repair_plies, "whole_slice", lambda *args: joins.append(whole_slice(*args)) or joins[-1])
    holder = Holder(built.model, tied=built.end, watched=np.arange(len(built.model.elements)))
    chord = gauge_chord(built, holder, 2000)
    assert len(joins) == 1 and chord is not None
    low, high = chord["loads"]
    before = Holder(built.model, tied=built.end)
    first = before.hold(low, before.begin(), 2000)
    assert first.held and not (first.damage.plies[0] > 0).any()
    whole = whole_slice(built.model, built.end)
    held = Holder(whole.model, tied=whole.end)
    now = held.hold(high, held.begin(), 2000)
    assert now.held and (now.damage.plies[0] > 0).any()
    # the gauge by hand: what its two ends, at the same place each side of the cut, move apart, over its length
    gauge, nodes = built.built.gauge, whole.model.nodes
    ends = np.flatnonzero(gauge)
    assert (ends % 2 == 0).all()  # it reads movements along the load alone
    stretch = 0.0
    for at in ends:
        x, z = built.model.nodes[at // 2]
        (right,), (left,) = (np.flatnonzero(np.hypot(nodes[:, 0] - side * x, nodes[:, 1] - z) < 1e-12) for side in (1, -1))
        stretch += 0.5 * gauge[at] * (now.displacement[2 * right] - now.displacement[2 * left])
    assert stretch / built.repair.gauge_length_m == pytest.approx(chord["to"], rel=1e-6)
    assert chord["modulus"] == pytest.approx((high - low) / chord["thickness"] / (chord["to"] - chord["from"]), rel=1e-12)


def test_a_run_out_of_its_time_in_the_whole_slice_answers_with_the_largest_load_it_held(monkeypatch) -> None:
    """The time comes while the whole slice is carried, before any load it does not hold was found: the answer is the load it held, "at
    least", and is never its mesh's load in a study."""
    done = []

    class Timed(Holder):
        def hold(self, load, damage, solves=200, until=None):
            if "whole" in done:
                return Held(load, False, damage, self.unit, 0.0, 1, "time")
            now = super().hold(load, damage, solves, until)
            if not len(self.watched) and now.held:
                done.append("whole")
            return now

    monkeypatch.setattr(repair_plies, "Holder", Timed)
    stopped = run_plies(repair_from_dict(copy.deepcopy(EDGES))[0], seconds=3600.0)
    assert done == ["whole"]
    assert stopped.ended == "time" and stopped.not_held is None and stopped.whole_slice
    report = plies_report(stopped, "mm-MPa")
    assert report["load"]["whole_slice"] is True and report["load"]["not_held"] is None
    assert headline(report).startswith(f"This mesh gives at least {report['load']['held']:.4g} N/mm in this model: the run's time came before")
    others = [{**copy.deepcopy(report), "ended": "closed", "load": {**report["load"], "not_held": report["load"]["held"] * 1.004}} for _ in range(2)]
    for one, size in zip(others, (3.0, 2.0)):  # two coarser meshes that ended, each with this very load
        one["model"]["element_size"] *= size
    study = with_earlier(report, others)["study"]
    assert study["estimate"]["unfinished"] is True and study["estimate"]["settled"] is False and study["estimate"]["left"] is None


def test_a_repair_with_no_break_across_its_fibres_is_carried_as_the_half_to_the_end(monkeypatch) -> None:
    """A weak bond through the panel's whole thickness, which gives way before any fibre breaks: the run is the half's, to the last digit."""
    case = _case(adhesive={"shear_strength": 12.0, "peel_strength": 12.0, "peel_energy": 0.1, "shear_energy": 0.4}, steps={"count": 4, "length": 4.0},
                 parent={"layup": [0, 45, -45, 0]}, panel={"length": 120.0})
    repair = repair_from_dict(copy.deepcopy(case))[0]
    run = run_plies(repair)
    monkeypatch.setattr(repair_plies, "Holder", _Unwatched)
    half = run_plies(repair)
    assert run.whole_slice is False
    assert (run.load, run.not_held, run.onset, run.solves, run.held.end_movement_m) == (half.load, half.not_held, half.onset, half.solves, half.held.end_movement_m)
