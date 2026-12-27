"""A repair's slice with its mirror image joined on (ADR-0141 amendment 16)."""

from __future__ import annotations

import copy
import dataclasses

import numpy as np
import pytest
from anisotropy_engine.repair.repair_file import repair_from_dict
from anisotropy_fea.ply_damage import Holder
from anisotropy_fea.repair_plies import build_plies_model
from anisotropy_fea.whole_slice import whole_slice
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
