"""The stiffnesses a hold keeps from turn to turn (`PlyDamage._work`) are, to the last bit, those worked out whole each time.
The whole work is written out here, as the code did it before it kept anything."""

from __future__ import annotations

import numpy as np
import pytest
from anisotropy_fea.ply_damage import Holder, PlyDamage
from test_ply_damage import BEND, ENERGIES, F1C, F1T, F2T, F6, bending_bar, ply_axes_compliance, strip

LEAST = 1e-6  # RESIDUAL, what a broken element keeps


def in_full(plies: PlyDamage, damage, pulled) -> tuple[np.ndarray, np.ndarray]:
    """Every element's stiffness in its ply's axes and in the slice's."""
    ft, fc, mx, wt, wc = damage[:5]
    fibre, matrix = np.minimum(np.where(pulled[0], ft, fc), 1 - LEAST), np.minimum(mx, 1 - LEAST)
    weft = np.minimum(np.where(pulled[1], wt, wc), 1 - LEAST)
    across = np.where(plies.woven, weft, np.where(pulled[1], matrix, 0.0))
    normal = plies.compliance[:, :3, :3].copy()
    normal[:, 0, 0] /= 1 - fibre
    normal[:, 1, 1] /= 1 - across
    own = np.zeros((len(mx), 6, 6))
    own[:, :3, :3] = np.linalg.inv(normal)
    own[:, 3, 3] = plies._g23 * (1 - np.where(plies.woven, weft, matrix))
    own[:, 4, 4] = plies._g13 * (1 - fibre)
    own[:, 5, 5] = plies._g12 * (1 - fibre) * (1 - matrix) * (1 - weft)
    if len(damage) == 8:
        own[:, 5, 5] *= 1 - np.minimum(damage[7], 1 - LEAST)
    return own, plies._turn.transpose(0, 2, 1) @ own @ plies._turn


def stacks_in_full(plies: PlyDamage, full: np.ndarray) -> np.ndarray:
    """Each station's sums of its elements' stiffness free through the thickness."""
    kept, free = [0, 1, 5], [2, 3, 4]
    reduced = full[:, kept][:, :, kept] - full[:, kept][:, :, free] @ np.linalg.solve(full[:, free][:, :, free], full[:, free][:, :, kept])
    a = np.zeros((int(plies.stations.max()) + 1, 2, 2))
    np.add.at(a, plies.stations, plies.heights[:, None, None] * reduced[:, :2, :2])
    return a


def the_same(plies: PlyDamage, damage, pulled) -> None:
    """The kept work is the whole work, bit for bit."""
    own, full = in_full(plies, damage, pulled)
    assert plies._own_stiffness(damage, pulled).tobytes() == own.tobytes()
    assert plies.stiffness(damage, pulled).tobytes() == full.tobytes()
    assert plies._stacks(damage, pulled).tobytes() == stacks_in_full(plies, full).tobytes()


@pytest.mark.parametrize("bends", [False, True])
def test_the_stiffnesses_kept_are_those_worked_out_whole_whatever_changes(bends) -> None:
    """Damages, ways and shear softening changed in none, a few, one or all of the elements, woven plies among them, in made-up
    steps; and a damage gone back to an earlier one, as when a load is not held."""
    draw = np.random.default_rng(7)
    model = strip(angles=(0, 45, 90, -45), count=30)[0]
    many = len(model.elements)
    column = np.arange(many) // 4
    plies = PlyDamage(np.repeat(ply_axes_compliance(0.3)[None], many, axis=0), np.tile([0.0, 45.0, 90.0, -45.0], 30), F1T, F1C, F2T, F6, *ENERGIES,
                      np.ones(many, dtype=bool), woven=np.tile([False, True, False, False], 30), weft_tension=F1T, weft_compression=F1C,
                      weft_tension_energy=ENERGIES[0], weft_compression_energy=ENERGIES[1], stations=column, heights=np.tile([1e-4, 2e-4, 1e-4, 3e-4], 30),
                      **(BEND if bends else {}))
    plies.setup(model.nodes, model.elements)
    damage, pulled = plies.begin(), (np.ones(many, dtype=bool), np.ones(many, dtype=bool))
    assert len(damage) == (8 if bends else 5)
    first = damage
    for some in (0, 1, 3, 0, 40, many, 2, 0, 5, 1):
        damage, pulled = tuple(one.copy() for one in damage), tuple(one.copy() for one in pulled)
        for one in damage:
            where = draw.choice(many, some, replace=False)
            one[where] = np.minimum(1.0, one[where] + draw.random(some))
        for way in pulled:
            where = draw.choice(many, some, replace=False)
            way[where] = ~way[where]
        the_same(plies, damage, pulled)
    the_same(plies, first, pulled)
    damage[2][5] = 1.0  # a damage written into after it was asked for is seen
    the_same(plies, damage, pulled)


@pytest.mark.parametrize("make", [lambda: strip()[0], bending_bar], ids=["free across its width", "its shear yields"])
def test_every_turn_of_a_hold_solves_what_the_whole_work_gives(make) -> None:
    """A strip whose width follows its damage, and a bar whose shear yields, raised until they give way: each turn's movements
    are those of a holder that has kept nothing."""
    model, count = make(), 0
    many = len(model.elements)
    if make is not bending_bar:
        model.plies.stations, model.plies.heights = np.unique(model.nodes[model.elements][:, 0, 0], return_inverse=True)[1], np.full(many, 2e-4)
        model.plies.setup(model.nodes, model.elements)
    holder = Holder(model)
    answer = holder._answer

    def checked(damage, level=0.0, bent=False):
        nonlocal count
        found, count = answer(damage, level, bent), count + 1
        kept, model.plies._worked = model.plies._worked, None
        fresh = Holder(model)
        fresh.ways = holder.ways
        assert found.tobytes() == fresh._answer(damage, level, bent).tobytes()
        model.plies._worked = kept
        return found

    holder._answer = checked
    damage, load = holder.begin(), holder.onset_load
    for _ in range(12):
        held = holder.hold(load, damage, 40)
        if not held.held:
            break
        damage, load = held.damage, 1.1 * load
    assert count > 10 and any((one > 0).any() for one in held.damage.plies)
