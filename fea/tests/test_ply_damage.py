"""The plies that damage (ADR-0141): the law, a bar of one ply, and a cross-ply strip, each against an answer worked out
here and not taken from the code under test. And a lap whose two halves are held on two laws (ADR-0200), carried until it
comes apart, against the load each law's energy gives."""

from __future__ import annotations

import numpy as np
import pytest
from anisotropy_engine.repair.solid import turned_stiffness
from anisotropy_fea.bond_solver import BondError, BondLaw, BondModel, PairLaws, rectangle, simpson_weights, stress_load
from anisotropy_fea.ply_damage import Holder, PlyDamage, largest_load, strain_turn

# A ply of round numbers, so that every answer below can be written by hand. Pa, and J/m^2 for the energies.
E1, E2, G = 100e9, 10e9, 5e9
F1T, F1C, F2T, F6 = 1000e6, 1500e6, 50e6, 80e6
G1T, G1C, G2T, G6 = 80e3, 80e3, 300.0, 800.0
ENERGIES = (G1T, G1C, G2T, G6)


def ply_axes_compliance(nu: float = 0.0) -> np.ndarray:
    """The ply's compliance in its own axes, 6 by 6."""
    s = np.zeros((6, 6))
    s[0, 0], s[1, 1], s[2, 2] = 1 / E1, 1 / E2, 1 / E2
    s[0, 1] = s[1, 0] = s[0, 2] = s[2, 0] = -nu / E1
    s[1, 2] = s[2, 1] = -nu / E2
    s[3, 3], s[4, 4], s[5, 5] = 2.6 / E2, 1 / G, 1 / G
    return s


def bar(count: int = 10, length: float = 10e-3, thickness: float = 1e-3, angle: float = 0.0, weaker: float = 0.99,
        rows: int = 1, nu: float = 0.0, energies=ENERGIES) -> tuple[BondModel, float]:
    """A bar of one ply pulled along its length, held at one end, with one element's strengths lowered so that the break
    happens there. Returns the model and the bar's thickness."""
    nodes, elements, ids = rectangle(np.linspace(0, length, count + 1), np.linspace(0, thickness, rows + 1))
    many = len(elements)
    compliance = np.repeat(ply_axes_compliance(nu)[None], many, axis=0)
    turn = strain_turn(angle)[0]
    plane = [0, 2, 4]
    stiffness = np.repeat((turn.T @ np.linalg.inv(ply_axes_compliance(nu)) @ turn)[np.ix_(plane, plane)][None], many, axis=0)
    fibre, matrix = np.full(many, F1T), np.full(many, F2T)
    middle = nodes[elements][:, :4, 0].mean(axis=1)
    column = np.isclose(middle, middle[np.argmin(np.abs(middle - 0.45 * length))])
    fibre[column] *= weaker
    matrix[column] *= weaker
    plies = PlyDamage(compliance, angle, fibre, F1C, matrix, F6, *energies, np.ones(many, dtype=bool))
    left, right = ids[0, :], ids[-1, :]
    left, right = left[left >= 0], right[right >= 0]
    fixed = np.concatenate([2 * left, [2 * left[0] + 1]])
    # the nodal forces of a stress of 1 Pa along the bar, kept on the far end alone
    balance = stress_load(nodes, elements, np.tile([1.0, 0, 0], (many, 1)))
    load = np.zeros(2 * len(nodes))
    load[2 * right] = balance[2 * right]
    return BondModel(nodes, elements, stiffness, [], [], [], None, fixed, load, plies=plies), thickness


def strip(angles=(0, 90, 90, 0), ply: float = 0.2e-3, length: float = 20e-3, count: int = 40, grip: int = 6,
          energies=ENERGIES, nu: float = 0.3):
    """A cross-ply strip pulled along the 0 degree plies, with the elements at the loaded end kept elastic so that the
    cracks stay away from where the load is put on. Returns the model, laminate theory's first ply failure and the two hand
    bounds on the last ply failure, all per metre of width."""
    lamina = ply_axes_compliance(nu)
    stiff = np.linalg.inv(lamina)
    # laminate theory in plane stress, written out here
    share = 1 - nu**2 * E2 / E1
    q = np.array([[E1 / share, nu * E2 / share, 0.0], [nu * E2 / share, E2 / share, 0.0], [0.0, 0.0, G]])

    def turned(angle):
        c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
        to_ply = np.array([[c * c, s * s, s * c], [s * s, c * c, -s * c], [-2 * s * c, 2 * s * c, c * c - s * s]])
        return to_ply.T @ q @ to_ply

    a = sum(turned(angle) * ply for angle in angles)
    along = 1 / (a[0, 0] - a[0, 1] ** 2 / a[1, 1])  # the strain along the load per unit of load, the strip free across
    across = -a[0, 1] / a[1, 1] * along
    nodes, elements, ids = rectangle(np.linspace(0, length, count + 1), np.arange(len(angles) + 1) * ply)
    many = len(elements)
    row, column = np.arange(many) % len(angles), np.arange(many) // len(angles)
    angle = np.array(angles, dtype=float)[row]
    turn = strain_turn(angle)
    plane = [0, 2, 4]
    stiffness = np.einsum("eji,jk,ekl->eil", turn, stiff, turn)[:, plane][:, :, plane]
    plies = PlyDamage(np.repeat(lamina[None], many, axis=0), angle, F1T, F1C, F2T, F6, *energies, column < count - grip, across)
    # the end's forces: each ply's stress along the load under a load of 1 N/m, on its own face
    balance = stress_load(nodes, elements, np.array([(turned(one) @ [along, across, 0.0]) for one in angle]))
    right = ids[-1, :]
    right = right[right >= 0]
    load = np.zeros(2 * len(nodes))
    load[2 * right] = balance[2 * right]
    left = ids[0, :]
    left = left[left >= 0]
    fixed = np.concatenate([2 * left, [2 * left[0] + 1]])
    model = BondModel(nodes, elements, stiffness, [], [], [], None, fixed, load, plies=plies)
    first = (F2T / E2) / along  # the 90 degree plies reach their tensile strength across the fibres
    thick_0 = ply * sum(1 for one in angles if one == 0)
    thick_90 = ply * sum(1 for one in angles if one == 90)
    onset = F1T / E1  # the strain along the load at which the 0 degree plies break
    # The two bounds on the largest load the strip can hold. It can hold no more than the whole laminate at that strain,
    # since nothing stiffens; and no less than the 0 degree plies alone at it, since a 90 degree ply whose matrix has
    # cracked right through carries nothing along the load and the 0 degree plies are then the whole strip.
    whole = (thick_0 * q[0, 0] + thick_90 * turned(90)[0, 0]) * onset / (1 - (thick_0 * q[0, 1] + thick_90 * turned(90)[0, 1]) * across)
    alone = thick_0 * (q[0, 0] * onset + q[0, 1] * across * whole) / (1 + 0 * onset)
    return model, first, alone, whole


def test_the_strain_turn_is_the_engines_own_turn() -> None:
    stiffness = np.linalg.inv(ply_axes_compliance(0.3))
    for angle in (0.0, 45.0, -45.0, 90.0, 30.0, -60.0):
        turn = strain_turn(angle)[0]
        assert np.allclose(turn.T @ stiffness @ turn, turned_stiffness(stiffness, angle), rtol=1e-12, atol=0.0)


def test_the_law_peaks_at_the_strength_and_spends_the_fracture_energy() -> None:
    """The point of the crack band: the stress integrated over the strain, times the band's width, is the fracture energy."""
    model, _ = bar(weaker=1.0)
    plies = model.plies
    band = float(plies.fibre_band[0])
    strains = np.linspace(0.0, 4 * G1T / (F1T * band), 400001)
    damage, stresses = plies.begin(), []
    for strain in strains:
        own = np.zeros((len(model.elements), 6))
        own[:, 0] = strain
        damage = plies.damage(own, damage)
        stresses.append(plies.stress(own, damage, (np.ones(len(own), dtype=bool),) * 2)[0, 0])
    stresses = np.array(stresses)
    assert np.max(stresses) == pytest.approx(F1T, rel=1e-4)
    assert float(np.trapezoid(stresses, strains)) * band == pytest.approx(G1T, rel=1e-3)
    assert np.all(np.diff(np.maximum.accumulate(stresses)) >= 0)  # damage only grows, so the stress never rises again


def test_a_pressed_matrix_crack_carries_the_pressure_whole() -> None:
    model, _ = bar(angle=90.0, weaker=1.0)
    plies = model.plies
    open_ = np.zeros((len(model.elements), 6))
    open_[:, 1] = 4 * F2T / E2  # pulled well past the crack's onset
    damage = plies.damage(open_, plies.begin())
    assert damage[2][0] > 0.5
    shut = np.zeros_like(open_)
    shut[:, 1] = -F2T / E2
    pressed = plies.stress(shut, damage, plies.pulled(shut, damage, (np.ones(len(shut), dtype=bool),) * 2))
    assert pressed[0, 1] == pytest.approx(-F2T, rel=1e-9)


@pytest.mark.parametrize("angle", [0.0, 90.0])
@pytest.mark.parametrize("count", [10, 40])
def test_a_bar_breaks_at_its_strength_whatever_the_mesh(angle: float, count: int) -> None:
    """The load the bar breaks at is the weak element's strength times its area, on any mesh: what the crack band is for."""
    model, thickness = bar(angle=angle, count=count)
    held, failed, _ = largest_load(model, within=0.002)
    strength = 0.99 * (F1T if angle == 0.0 else F2T)
    middle = 0.5 * (held[-1].load + failed.load)
    assert middle == pytest.approx(strength, rel=0.003)


def test_a_break_is_one_element_wide_along_the_load() -> None:
    """ADR-0141 amendment 6: of two neighbours along the load that would begin to break at the same turn only the more
    strained does, the first in order where they are alike; none begins touching, in a column beside it, one already
    softening or broken through in that way, so a band neither doubles nor wanders to the other column; and neighbours
    across the load, one above the other, break together, as a crack running across the load must."""
    plies = bar(count=10, rows=2)[0].plies
    beside = plies.beside
    first = int(np.flatnonzero(beside[:, 1] >= 0)[0])
    second = int(beside[first, 1])
    assert beside[second, 0] == first
    whole, now = np.zeros(20), np.zeros(20)
    now[[first, second]] = 0.2
    begun = plies.one_band(whole, now)
    assert begun[first] == 0.2 and begun[second] == 0.0  # alike: the first in order
    now[second] = 0.3
    begun = plies.one_band(whole, now)
    assert begun[first] == 0.0 and begun[second] == 0.3  # the more strained
    softening = whole.copy()
    softening[first] = 0.5
    now = softening.copy()
    now[second] = 0.4
    assert plies.one_band(softening, now)[second] == 0.0  # beside one already softening
    assert plies.band_beside(softening)[second] and not plies.band_beside(softening)[first]
    broken = whole.copy()
    broken[first] = 1.0
    now = broken.copy()
    now[second] = 0.4
    assert plies.one_band(broken, now)[second] == 0.0  # beside one broken through: still its band
    # in the bar's two rows (column i, row j is element 2 i + j), with column 4 broken in its lower row, the element diagonally
    # beside it (column 5, upper row) does not begin: the band does not wander; the one straight above it (column 4, upper
    # row) does, and so does one two columns away
    assert set(plies.touching[8][plies.touching[8] >= 0]) == {6, 7, 10, 11}
    lower = whole.copy()
    lower[8] = 1.0
    now = lower.copy()
    now[[9, 11, 13]] = 0.4
    begun = plies.one_band(lower, now)
    assert begun[11] == 0.0 and begun[9] == 0.4 and begun[13] == 0.4
    nodes, elements = bar(count=10, rows=2)[0].nodes, bar(count=10, rows=2)[0].elements
    middles = nodes[elements][:, :4].mean(axis=1)
    above = int(np.flatnonzero(np.isclose(middles[:, 0], middles[first, 0]) & ~np.isclose(middles[:, 1], middles[first, 1]))[0])
    now = whole.copy()
    now[[first, above]] = 0.2
    begun = plies.one_band(whole, now)
    assert begun[first] == 0.2 and begun[above] == 0.2


def test_two_plies_break_apart_and_a_break_stops_at_the_next_ply() -> None:
    """ADR-0141 amendment 6: the one-band rule keeps one band in each ply, never one band across plies. In a bar of two plies
    (column i, row j is element 2 i + j; the lower row at 0 degrees, the upper at 90), a break in the lower ply does not keep
    the upper ply from breaking beside it, diagonally or straight above; two breaks begun at one turn in the two plies, side
    by side, both begin; and a break that has reached the other ply goes no further into it than that ply's own strength takes it."""
    model, _ = bar(count=10, rows=2)
    plies = model.plies
    plies.angle_deg = np.where(np.arange(20) % 2 == 1, 90.0, 0.0)
    plies.setup(model.nodes, model.elements)
    assert set(plies.touching[8][plies.touching[8] >= 0]) == {6, 10}, "only its own ply's elements touch it"
    whole = np.zeros(20)
    lower = whole.copy()
    lower[8] = 1.0
    for other in (9, 11, 7):  # the upper ply straight above the break and diagonally beside it
        now = lower.copy()
        now[other] = 0.4
        assert plies.one_band(lower, now)[other] == 0.4, other
    now = whole.copy()
    now[[8, 11]] = 0.2  # two breaks at one turn, one in each ply, side by side
    begun = plies.one_band(whole, now)
    assert begun[8] == 0.2 and begun[11] == 0.2
    assert not plies.band_beside(lower)[[9, 11, 7]].any() and plies.band_beside(lower)[[6, 10]].all()
    # whether the upper ply breaks is its own: a whole upper ply that has not reached its strength stays whole beside the break
    now = lower.copy()
    assert (plies.one_band(lower, now)[1::2] == 0).all()

def test_a_crack_is_driven_from_the_point_that_takes_it_furthest() -> None:
    """ADR-0141 amendment 6: a bar bent in its plane strains its fibres more at one face than at its middle. The fibre break's
    nearness is that of the integration point most strained along the fibres, above the mean's; in a bar pulled evenly the
    two are the same."""
    model, _ = bar(count=10, rows=1)
    plies = model.plies
    damage = plies.begin()
    pulled = np.zeros(2 * len(model.nodes))
    pulled[0::2] = 1e-3 * model.nodes[:, 0]  # an even strain of 1e-3 along the bar
    even_mean = plies.nearness_each(plies.own_strain(pulled, 1.0, damage), damage)["fibre_tension"]
    even_points = plies.nearness_each(plies.own_strain(pulled, 1.0, damage), damage, plies.own_points(pulled, 1.0, damage))["fibre_tension"]
    assert np.allclose(even_points, even_mean, rtol=1e-12)
    bent = np.zeros_like(pulled)
    z = model.nodes[:, 1] - model.nodes[:, 1].mean()
    bent[0::2] = -2.0 * z * model.nodes[:, 0]  # u = -kappa z x: the fibres strain -kappa z, 1e-3 at the faces of a 1 mm bar
    mean = plies.nearness_each(plies.own_strain(bent, 1.0, damage), damage)["fibre_tension"]
    most = plies.nearness_each(plies.own_strain(bent, 1.0, damage), damage, plies.own_points(bent, 1.0, damage))["fibre_tension"]
    assert np.allclose(mean, 0.0, atol=1e-9)  # the mean of a bent bar's strain along it is none
    gauss = 1 / np.sqrt(3)  # the integration points sit at 1/sqrt(3) of the half thickness
    strain = most * plies.fibre_tension / E1  # the strain read, each element's strength (one column is weaker) taken out
    assert np.allclose(strain[plies.fibre_follows], 2.0 * 0.5e-3 * gauss, rtol=1e-9)


def test_a_break_begins_at_the_strain_its_strongest_point_reached_the_strength_at_whatever_the_load_step() -> None:
    """ADR-0141 amendment 8: an element pulled and bent at once strains its fibres more at one face than at its middle. The
    load is raised by a step, so the break is found a little past the load at which the most strained point reached the
    strength, by up to the step; the mean strain it begins at is the one at that load, the same for a step of a thousandth
    and one of 15 %. Its line then gives the damage the strains found call for."""
    model, _ = bar(count=10, rows=1)
    plies = model.plies
    z = model.nodes[:, 1] - model.nodes[:, 1].mean()
    bent = np.zeros(2 * len(model.nodes))
    bent[0::2] = (1e-3 - 1.0 * z) * model.nodes[:, 0]  # an even strain of 1e-3 and a bend of 0.5e-3 at the faces of a 1 mm bar
    none = plies.begin()
    mean = plies.nearness_each(plies.own_strain(bent, 1.0, none), none)["fibre_tension"]
    most = plies.nearness_each(plies.own_strain(bent, 1.0, none), none, plies.own_points(bent, 1.0, none))["fibre_tension"]
    assert (most > 1.2 * mean).all() and (mean > 0).all()
    k = int(np.argmax(most))
    seen = []
    for past in (1.001, 1.05, 1.15):
        load = past / float(most[k])  # the load found at, `past` times the one at which the element's most strained point is at the strength
        _, onsets = plies.damage_and_onsets(load * plies.own_strain(bent, 1.0, none), none, load * plies.own_points(bent, 1.0, none), plies.begin_onsets())
        seen.append(float(onsets[0][k]))
    assert np.allclose(seen, mean[k] / most[k], rtol=1e-9)


@pytest.mark.parametrize("rise", [1.02, 1.05, 1.15, 1.4])
def test_a_bar_pulled_and_bent_breaks_at_one_load_whatever_the_loads_step(rise) -> None:
    """ADR-0141 amendment 8, worked by hand: a bar one element thick, pulled by P and bent by a couple in proportion to it, has
    the same stress in every element, P/t and half as much again at its faces. An integration point sits at 1/sqrt(3) of the
    half thickness, so the most strained one is at the strength F when P/t = F / (1 + 0.5 / sqrt(3)). The bar can carry no more:
    from there its weakest column softens under a load that does not fall. Taken from the load it was found at, the break
    began too strong by up to the load's step, and the bar held that much more: 14.9 % at a step of 15 %."""
    model, thickness = bar(count=10, rows=1)
    end = np.flatnonzero(np.isclose(model.nodes[:, 0], model.nodes[:, 0].max()))
    bottom, _, top = end[np.argsort(model.nodes[end, 1])]
    # a stress of -0.5 Pa on the bottom face to 0.5 Pa on the top, as forces on the quadratic edge's nodes
    model.unit_load[2 * bottom] -= 0.5 * thickness / 6
    model.unit_load[2 * top] += 0.5 * thickness / 6
    held, failed, holder = largest_load(model, rise=rise, within=0.002)
    by_hand = 0.99 * F1T / (1 + 0.5 / np.sqrt(3))  # the weaker column's strength
    assert holder.onset_load == pytest.approx(by_hand, rel=1e-6)
    assert held[-1].load == pytest.approx(by_hand, rel=0.003) and failed.load == pytest.approx(by_hand, rel=0.003)


def test_a_crack_whose_plane_holds_the_load_is_not_followed() -> None:
    """A matrix crack in a 0 degree ply and a fibre break in a 90 degree ply lie along the load: a slice along the load
    cannot hold them, and they are left out."""
    along = bar(angle=0.0)[0].plies
    across = bar(angle=90.0)[0].plies
    assert along.fibre_follows.all() and not along.matrix_follows.any()
    assert across.matrix_follows.all() and not across.fibre_follows.any()


def test_an_element_too_long_to_soften_is_refused_in_words() -> None:
    """A crack softens over a band as wide as the element, so its fracture energy must be above the energy the ply holds at
    its strength. The bound for the matrix crack here is 2 G E2 / F2t^2 = 2.4 mm."""
    assert 2 * G2T * E2 / F2T**2 == pytest.approx(2.4e-3, rel=1e-12)  # the crack pulled open
    assert 2 * G6 * G / F6**2 == pytest.approx(1.25e-3, rel=1e-12)  # the same crack slid, which binds first here
    with pytest.raises(BondError, match="too long for a matrix crack in shear to soften"):
        bar(angle=90.0, count=5, length=10e-3)  # 2.0 mm elements
    with pytest.raises(BondError, match="too long for a matrix crack in tension to soften"):
        bar(angle=90.0, count=4, length=10e-3, energies=(G1T, G1C, G2T, 1e6))  # 2.5 mm with the shear energy raised, so tension binds
    bar(angle=90.0, count=10, length=10e-3)  # 1.0 mm, and allowed


def test_the_cross_ply_strips_first_ply_failure_is_laminate_theorys() -> None:
    model, first, alone, upper = strip()
    holder = Holder(model)
    assert holder.onset_load == pytest.approx(first, rel=1e-6)
    assert first < alone < upper  # first ply failure is well below either bound on the last


def test_the_cross_ply_strip_carries_a_load_between_the_two_hand_bounds() -> None:
    """Past first ply failure the 90 degree plies crack and the 0 degree plies carry on. The strip can hold no more than
    the laminate with its 90 degree plies whole, and no less than the laminate with them cracked as far as the fibre's
    onset strain takes them, but for the grip: its 90 degree plies are kept whole, and where they meet the cracked ones the
    load they shed passes into the 0 degree plies over a short length, so the face of a 0 degree ply there is strained beyond
    its mean. Read where it acts (ADR-0141 amendment 6) the fibres break there first, and the strip carries 2.7, 1.8 and
    1.3 % below the lower bound on 1, 0.5 and 0.25 mm elements, closing on it as the mesh is refined."""
    model, first, alone, whole = strip()
    held, failed, _ = largest_load(model, within=0.005)
    assert held[-1].load > 1.75 * first  # it carries well past first ply failure
    assert 0.975 * alone <= held[-1].load <= whole
    assert failed.load > held[-1].load


def test_a_strip_whose_end_moves_as_one_carries_what_its_plies_carry_at_the_fibres_strain() -> None:
    """The load on a strip's end is shared out among its plies as the whole laminate carries it. Once a 90 degree ply has
    cracked, the share left on its face is held by nothing, so the end is tied to move as one and each ply takes what its
    stiffness gives it. Every column of the strip is then the same and the largest load is worked by hand: the 0 degree
    plies at the strain their fibres break at, and the 90 degree plies as far down their softening line as that strain
    takes them. No Poisson's ratio here, so the plies do not press on each other, and no elastic grip."""
    count, length, ply = 40, 20e-3, 0.2e-3
    model, _, alone, whole = strip(grip=0, nu=0.0, count=count, length=length, ply=ply)
    end = 2 * np.flatnonzero(np.isclose(model.nodes[:, 0], length))
    close = 1e-5  # how near to damaging further a state may be and still count as at rest
    held, failed, _ = largest_load(model, within=0.002, tolerance=close, tied=end)
    band = length / count
    breaks, cracks, parted = F1T / E1, F2T / E2, 2 * G2T / (F2T * band)  # the strains: fibres break, matrix cracks, the crack carries nothing
    assert cracks < breaks < parted
    cracked = F2T * (parted - breaks) / (parted - cracks)  # a 90 degree ply's stress at the fibres' strain
    by_hand = 2 * ply * (F1T + cracked)
    assert held[-1].load <= by_hand * (1 + 2 * close) and by_hand <= failed.load
    assert failed.load <= held[-1].load * 1.002 * (1 + 1e-9)
    assert alone < by_hand < whole
    last = held[-1]
    assert np.ptp(last.displacement[end]) < 1e-9 * breaks * length  # one movement
    assert last.movement == pytest.approx(last.displacement[end[0]], rel=1e-9)
    assert last.movement <= breaks * length * (1 + 2 * close)  # and no further than the fibres' strain takes it


def test_damage_grows_and_never_falls_while_a_load_is_held() -> None:
    model = strip(count=20, grip=3, energies=(G1T, G1C, 2000.0, G6))[0]
    holder = Holder(model)
    first = holder.hold(holder.onset_load * 1.2, holder.begin())
    assert first.held
    assert (first.damage.plies[2] > 0).any()
    again = holder.hold(holder.onset_load * 1.2, first.damage)
    assert np.all(again.damage.plies[2] >= first.damage.plies[2] - 1e-12)


def test_a_lap_on_two_laws_holds_until_its_stronger_half_runs_at_the_load_its_energy_gives() -> None:
    """Two strips 1 mm thick, one on the other, the lower held at its left end and flat on its back face, the upper pulled at
    its right end; their 100 mm of bond is on one law over the left half and on a law of four times the energy over the
    right (ADR-0200: a law for each pair). Once the overlap is long, a crack at either end runs at the load that frees its
    energy: each length that parts takes the pull off one strip there, so G = P^2 / 2 (1/S - 1/2S) and P = 2 sqrt(G S),
    with S each strip's stiffness along the pull. The left half parts at its own load and the lap holds on; it comes apart
    at the right half's, twice that. The plies are kept whole."""
    size, length, depth, energies = 1e-3, 100e-3, 1e-3, (300.0, 1200.0)
    lines = np.linspace(0, length, int(round(length / size)) + 1)
    n1, e1, lower = rectangle(lines, np.linspace(-depth, 0, 3))
    n2, e2, upper = rectangle(lines, np.linspace(0, depth, 3), start=len(n1))
    nodes, elements = np.vstack([n1, n2]), np.vstack([e1, e2])
    under, over, many = lower[:, -1], upper[:, 0], len(e1) + len(e2)
    compliance = ply_axes_compliance()
    plane = np.linalg.inv(compliance)[np.ix_([0, 2, 4], [0, 2, 4])]
    plies = PlyDamage(np.repeat(compliance[None], many, axis=0), 0.0, F1T, F1C, F2T, F6, *ENERGIES, np.zeros(many, dtype=bool))
    left = nodes[under, 0] < length / 2
    laws = PairLaws.of([BondLaw(1e14, 1e14, 30e6, 30e6, energy, energy) for energy in energies], ~left)
    end = upper[-1][upper[-1] >= 0]
    load = np.zeros(2 * len(nodes))
    load[2 * end] = stress_load(nodes, elements, np.tile([1 / depth, 0.0, 0.0], (many, 1)))[2 * end]
    fixed = np.concatenate([2 * lower[0][lower[0] >= 0], 2 * lower[:, 0] + 1])
    model = BondModel(nodes, elements, np.repeat(plane[None], many, axis=0), under, over, simpson_weights(np.diff(lines)), laws, fixed, load,
                      plies=plies, tied=2 * end)
    held, failed, _ = largest_load(model, tied=model.tied, solves=3000)
    strip = depth / np.linalg.inv(plane)[0, 0]  # a strip's stiffness along the pull, free of stress through its thickness
    weak, strong = (2 * np.sqrt(energy * strip) for energy in energies)
    assert held[-1].load == pytest.approx(strong, rel=0.005) and failed.load == pytest.approx(strong, rel=0.005)
    between = [state for state in held if 1.05 * weak < state.load < 0.95 * strong]
    away = left & (nodes[under, 0] < length / 2 - 5e-3)  # the left half but for its last few millimetres, where the crack waits
    assert between and all((state.damage.bond[away] >= 1).all() and not (state.damage.bond[~left] >= 1).any() for state in between)
    assert not any((state.damage.bond >= 1).any() for state in held if state.load < 0.95 * weak)


def test_a_glued_stack_whose_plies_slip_never_holds_more_than_the_energies_its_bond_and_plies_spend() -> None:
    """ADR-0200 amendment 2: a stack of two layers glued on a strip that lies flat, the stack held at one end and the strip pulled at
    the other, the first 8 mm of the glue parted already. A crack that runs frees N^2 / 2 (1/S_stack - 1/S_both) a length, S each part's
    stiffness along the pull. With the layers whole that is the glue's energy. With a weak, tough plane between them it is the glue's and what
    the plane spends as the crack passes, so the load rises, and by no more than that."""
    modulus, shear, thick, strip, layer = 24e9, 3.4e9, 10e9, 1.65e-3, 0.22e-3
    glue, plane = BondLaw(4e12, 4e12, 48e6, 48e6, 981.0, 981.0), BondLaw(1e14, 1e14, 12e6, 12e6, 1506.0, 1506.0)
    size, start, length = 0.5e-3, 6e-3, 28e-3
    x = np.linspace(-start, length, int(round((start + length) / size)) + 1)
    on = x[int(round(start / size)):]
    n1, e1, base = rectangle(on, np.linspace(-strip, 0, 3))
    n2, e2, low = rectangle(x, np.linspace(0, layer, 2), start=len(n1))
    n3, e3, top = rectangle(x, np.linspace(layer, 8 * layer, 3), start=len(n1) + len(n2))
    nodes, elements = np.vstack([n1, n2, n3]), np.vstack([e1, e2, e3])
    glued = len(base)
    under, over = np.concatenate([base[:, -1], low[:, -1]]), np.concatenate([low[-glued:, 0], top[:, 0]])
    weight = np.concatenate([simpson_weights(np.diff(on)), simpson_weights(np.diff(x))])
    compliance = np.diag([1 / modulus, 1 / modulus, 1 / thick, 1 / shear, 1 / shear, 1 / shear])
    stiffness = np.repeat(np.diag([modulus, thick, shear])[None], len(elements), axis=0)
    end = np.concatenate([ids[-1][ids[-1] >= 0] for ids in (base, low, top)])
    left = np.concatenate([ids[0][ids[0] >= 0] for ids in (low, top)])
    load = np.zeros(2 * len(nodes))
    load[2 * end[0]] = 1.0
    stack, both = modulus * 8 * layer, modulus * (8 * layer + strip)
    freed = {}
    for name, between in (("whole", BondLaw(1e14, 1e14, 1e9, 1e9, 1e6, 1e6)), ("slips", plane)):
        first = np.arange(len(under)) < glued
        plies = PlyDamage(np.repeat(compliance[None], len(elements), axis=0), 0.0, F1T, F1C, F2T, F6, *ENERGIES, np.zeros(len(elements), dtype=bool))
        model = BondModel(nodes, elements, stiffness, under, over, weight, PairLaws.of([glue, between], ~first),
                          np.concatenate([2 * left, 2 * base[:, 0] + 1]), load, plies=plies, tied=2 * end)
        holder = Holder(model, tied=model.tied)
        damage, pull = holder.begin(), 0.9 * np.sqrt(2 * glue.shear_energy / (1 / stack - 1 / both))
        damage.bond[first & (nodes[under, 0] < 8e-3)] = 1.0
        while (now := holder.hold(pull, damage, 300)).held:
            damage, last, pull = now.damage, pull, 1.02 * pull
        assert (now.damage.bond[first & (nodes[under, 0] < 12e-3)] >= 1).all()  # past it the crack ran on through the glue
        freed[name] = last**2 / 2 * (1 / stack - 1 / both)
        wake = ~first & (nodes[under, 0] > 0)
        gone = now.damage.bond[wake]
        onset, final = between.onset_slip, between.final_slip
        most = onset * final / (final - gone * (final - onset))  # the largest slip a pair's damage says it has had
        spent = 0.5 * between.shear_strength * (most - (1 - gone) * between.shear_stiffness * most * onset / between.shear_strength)
        freed[name + " most"] = glue.shear_energy + float(np.where(gone > 0, spent, 0.0).max())
    assert freed["whole"] == pytest.approx(glue.shear_energy, rel=0.05) and freed["whole most"] == glue.shear_energy
    assert 1.08 * freed["whole"] < freed["slips"] < 1.01 * freed["slips most"]


# A ply whose shear yields and softens (ADR-0203), round numbers: yield 40 MPa, C 1000 MPa, n 0.5, onset 30 MPa, alpha 0.3, dmax 0.6
BEND = dict(shear_yield=40e6, shear_hardening=1000e6, shear_power=0.5, shear_onset=30e6, shear_rate=0.3, shear_most=0.6)


def shear_curve(effective: np.ndarray, bend=BEND) -> tuple[np.ndarray, np.ndarray]:
    """The law of a ply whose shear yields, worked by hand from its effective stress s on a rising path: the engineering
    shear strain, s / G and twice the plastic strain e that the yield stress y0 + C e^n = s asks; and the shear carried,
    (1 - d12) s with d12 = min(alpha ln(s / S), dmax) past S."""
    plastic = np.where(effective > bend["shear_yield"], ((effective - bend["shear_yield"]) / bend["shear_hardening"]) ** (1 / bend["shear_power"]), 0.0)
    strain = effective / G + 2 * plastic
    softened = np.where(effective > bend["shear_onset"], np.minimum(bend["shear_rate"] * np.log(np.maximum(effective, bend["shear_onset"]) / bend["shear_onset"]), bend["shear_most"]), 0.0)
    return strain, (1 - softened) * effective


def bending_bar(count: int = 8, length: float = 8e-3, thickness: float = 1e-3, angle: float = 45.0, bend=BEND) -> BondModel:
    """A bar of one ply whose shear yields, pulled along its length and held at one end, strong enough elsewhere that nothing
    cracks on the way."""
    nodes, elements, ids = rectangle(np.linspace(0, length, count + 1), np.linspace(0, thickness, 2))
    many = len(elements)
    turn = strain_turn(angle)[0]
    plane = [0, 2, 4]
    stiffness = np.repeat((turn.T @ np.linalg.inv(ply_axes_compliance()) @ turn)[np.ix_(plane, plane)][None], many, axis=0)
    plies = PlyDamage(np.repeat(ply_axes_compliance()[None], many, axis=0), angle, F1T, F1C, 500e6, 500e6, G1T, G1C, 1e5, 1e5,
                      np.ones(many, dtype=bool), **bend)
    left, right = ids[0, :], ids[-1, :]
    left, right = left[left >= 0], right[right >= 0]
    fixed = np.concatenate([2 * left, [2 * left[0] + 1]])
    balance = stress_load(nodes, elements, np.tile([1.0, 0, 0], (many, 1)))
    load = np.zeros(2 * len(nodes))
    load[2 * right] = balance[2 * right]
    return BondModel(nodes, elements, stiffness, [], [], [], None, fixed, load, plies=plies)


def test_a_ply_whose_shear_yields_follows_its_law_worked_by_hand() -> None:
    """Sheared along a rising path, the ply's shear stress is the law's at every strain: elastic to the yield stress, then
    hardening as y0 + C e^n on the effective stress, and carrying (1 - d12) of it once past S."""
    plies = bending_bar(angle=0.0).plies
    effective = np.linspace(1e6, 250e6, 600)
    strain, carried = shear_curve(effective)
    damage, got = plies.begin(), []
    assert len(damage) == 8
    for one in strain:
        own = np.zeros((len(plies.angle_deg), 6))
        own[:, 5] = one
        damage = plies.damage(own, damage)
        got.append(plies.stress(own, damage, (np.ones(len(own), dtype=bool),) * 2)[0, 5])
    np.testing.assert_allclose(got, carried, rtol=2e-6)
    assert damage[7][0] == pytest.approx(BEND["shear_most"])  # the shear damage stops at dmax
    assert damage[5][0] == pytest.approx(2 * ((250e6 - 40e6) / 1000e6) ** 2, rel=1e-9)  # gp is twice the tensor's plastic strain


def test_a_ply_whose_shear_yields_is_held_at_the_strain_its_law_gives() -> None:
    """A 45 degree bar held across its width (no width strain), pulled by P: its fibres and across them each carry E e / 2
    at its strain e along it, and its shear strain is -e, so P = (E1 + E2) e / 4 + tau(e) with tau the law's. Held load by
    load, the bar's strain is that, worked by hand, within a part in ten thousand."""
    model = bending_bar()
    effective = np.linspace(0.0, 75e6, 3000)
    strain, carried = shear_curve(effective)
    pulled = (E1 + E2) * strain / 4 + carried
    holder = Holder(model, tolerance=1e-6)
    assert holder.onset_load == pytest.approx((E1 + E2) * (30e6 / G) / 4 + 30e6, rel=1e-9)  # the shear damage begins first, at S
    damage = holder.begin()
    for load in np.linspace(5e6, 0.98 * pulled[-1], 12):
        held = holder.hold(load, damage, solves=2000)
        assert held.held, held.why
        damage = held.damage
        assert held.movement / (8e-3 * 1e-3) == pytest.approx(float(np.interp(load, pulled, strain)), rel=1e-4)


@pytest.mark.parametrize("half", ["yields", "softens"])
def test_a_ply_with_half_its_shear_law_follows_that_half(half) -> None:
    """A ply that only yields hardens and never softens; one that only softens softens and never takes a plastic strain
    (ADR-0203 amendment 1). Each follows its half of the law worked by hand."""
    off = {"shear_onset": 0.0, "shear_rate": 0.0, "shear_most": 0.0} if half == "yields" else {"shear_yield": 0.0, "shear_hardening": 0.0}
    plies = bending_bar(angle=0.0, bend=BEND | off).plies
    by_hand = BEND | ({"shear_onset": 1e30} if half == "yields" else {"shear_yield": 1e30})
    effective = np.linspace(1e6, 250e6, 600)
    strain, carried = shear_curve(effective, by_hand)
    damage, got = plies.begin(), []
    assert len(damage) == 8
    for one in strain:
        own = np.zeros((len(plies.angle_deg), 6))
        own[:, 5] = one
        damage = plies.damage(own, damage)
        got.append(plies.stress(own, damage, (np.ones(len(own), dtype=bool),) * 2)[0, 5])
    np.testing.assert_allclose(got, carried, rtol=2e-6)
    assert (damage[7] == 0).all() if half == "yields" else (damage[5] == 0).all()


def test_a_model_whose_plies_do_not_yield_has_five_damages_as_before() -> None:
    plies = bar()[0].plies
    assert len(plies.begin()) == 5 and not plies.bends.any()


def test_a_ply_whose_shear_yields_needs_every_number_of_its_law() -> None:
    with pytest.raises(BondError, match="softens needs its shear rate"):
        bending_bar(bend=BEND | {"shear_rate": 0.0})
    with pytest.raises(BondError, match="yields needs its shear hardening"):
        bending_bar(bend=BEND | {"shear_hardening": 0.0})
    with pytest.raises(BondError, match="at most 1"):
        bending_bar(bend=BEND | {"shear_most": 1.5})
