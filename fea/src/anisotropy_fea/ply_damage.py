"""Plies that damage: a fibre break and a matrix crack as bands of softening elements (ADR-0141).

A ply's solid elements (`bond_solver`, eight nodes, four integration points) lose stiffness in two ways, each a crack the ply
can hold. In the ply's own axes, 1 along the fibres, 2 across them in the ply, 3 through the thickness:

    fibre     a crack across the fibres (its normal is 1). It begins when E1 e1 reaches the tensile strength, or -E1 e1 the
              compressive one, and lowers the ply's stiffness along 1 and in the shears 12 and 13.
    matrix    a crack along the fibres, through the ply (its normal is 2). It begins on the line
              (E2 <e2> / F2t)^2 + (G12 g12 / F6)^2 = 1 and lowers the stiffness along 2 (only while the crack is pulled open)
              and in the shears 12 and 23.

After onset the stress falls in a straight line with the strain, as a bond's does with its opening (`bond_solver.softening`:
the matrix crack is that law, with the strain times the band's width as the opening and the slip). A crack spends its
fracture energy per unit of its own area, whatever the mesh: the strain at which the stress reaches zero is set from the
width of the band of elements the crack forms in (the crack band of Bazant and Oh), so that a wider band softens over less
strain. The band is one column of integration points wide along the load, `BAND` of an element's length, and the crack's
plane cuts it at the ply's angle: the width across a fibre break is that length times |cos angle|, across a matrix crack
times |sin angle|. A crack whose plane holds the load's direction (a matrix crack in a 0 degree ply, a fibre break in a 90
degree ply) cannot form in a slice along the load and is not followed.

The damage enters the ply's compliance, the strains for its stresses: each damaged term is divided by (1 - d). So a ply
pulled along one axis alone carries (1 - d) times its elastic stress, the two-line law exactly, and the ply's stiffness
stays one an elastic solid may have. A matrix crack pressed shut carries the pressure with the whole stiffness. Damage only
grows. Nothing is done about a ply parting from its neighbour (delamination) or crushing across its fibres.

A woven ply (ADR-0197) has fibres both ways, its warp along 1 and its weft along 2, so it has no crack along its fibres that
opens: its weft breaks as its warp does, pulled apart or crushed, when E2 e2 reaches its weft's strength (F2t, F2c), across a
band at the ply's angle as a matrix crack's is, and lowers the stiffness along 2 and in the shears 12 and 23. Its crack
between the two slides only: it begins when G12 g12 reaches F6 and spends the shear energy, the matrix crack's law with no
opening, and lowers the shear 12 alone. Every element carries five damages, the warp's (the fibre's) in tension and
compression, the matrix crack's, and the weft's in tension and compression; a unidirectional ply's weft stays whole.

A ply may also say that its shear yields and softens before any crack (ADR-0203), as a fabric's resin does, in the form of
Johnson's fabric model that Abaqus offers as its ply fabric material. Its effective shear stress is the undamaged one,
s = G12 (g12 - gp), with gp the plastic part of the engineering shear strain. It yields where |s| reaches the yield stress
y0 + C e^n, e the plastic strain so far as half of gp (the tensor's), and on yielding gp grows until |s| is on it again. Its
shear damage begins where |s| reaches S and grows as d12 = min(alpha ln(r), dmax), r the largest |s| / S so far; the shear
the ply carries is (1 - d12) s. The plastic strain enters the solve as a strain of its own (as the width strain does), and
the crack in shear, where one is followed, is read on the elastic part of the strain with the stiffness d12 leaves. Every
element of such a model carries three more numbers: gp, e and d12.

SI units throughout. A slice's width strain is the load factor times `width_strain`, one value for every element (a strip's
stations each have their own, ADR-0132 amendment 3) or one for all.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp

from .bond_solver import BondError, BondModel, _element_dofs, _strain_matrices, softening
from .factoring import SamePlaces

BAND = 1.0  # of an element's length along the load: the width of the band a crack forms in (the element: it damages as one)
RESIDUAL = 1e-6  # of its stiffness: what a wholly damaged term keeps, so that a broken ply does not leave the equations without an answer
ACROSS = 0.1  # a crack is followed only when its normal has at least this much of the load's direction in it
PLANE = (0, 2, 4, 1)  # of a slice's six stresses (xx, yy, zz, yz, xz, xy): the three in the plane, then the one across the width
SIX = ((0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2))  # a symmetric three by three's own terms


def strain_turn(angle_deg) -> np.ndarray:
    """The matrices (m, 6, 6) that give a ply's six strains in its own axes (11, 22, 33, 23, 13, 12, engineering shears) from
    those in the slice's axes (xx, yy, zz, yz, xz, xy), the ply turned by `angle_deg` about the thickness. Its transpose
    gives the slice's stresses from the ply's."""
    angle = np.radians(np.atleast_1d(np.asarray(angle_deg, dtype=float)))
    c, s = np.cos(angle), np.sin(angle)
    turn = np.zeros((len(angle), 6, 6))
    turn[:, 0, 0], turn[:, 0, 1], turn[:, 0, 5] = c * c, s * s, s * c
    turn[:, 1, 0], turn[:, 1, 1], turn[:, 1, 5] = s * s, c * c, -s * c
    turn[:, 2, 2] = 1.0
    turn[:, 3, 3], turn[:, 3, 4] = c, -s
    turn[:, 4, 3], turn[:, 4, 4] = s, c
    turn[:, 5, 0], turn[:, 5, 1], turn[:, 5, 5] = -2 * s * c, 2 * s * c, c * c - s * s
    return turn


@dataclass
class _Worked:
    """The elements' stiffnesses at one damage (`PlyDamage._work`): what they were found from, each in its ply's axes and in the
    slice's, and, where they were asked for, the stations' sums and each element's share of them (`PlyDamage._stacks`), with the
    elements whose share is behind their stiffness."""

    left: np.ndarray
    own: np.ndarray
    full: np.ndarray
    behind: np.ndarray
    reduced: np.ndarray | None = None
    stacks: np.ndarray | None = None


@dataclass
class PlyDamage:
    """What the solids of a `BondModel` need to damage, one value for each element. `compliance` is the ply's elastic
    compliance in its own axes (m, 6, 6); the four strengths (Pa) and the four fracture energies (J/m^2) are the fibre's in
    tension and compression and the matrix crack's in tension and shear. `damages` says which elements may damage at all
    (an adhesive's or a part left elastic do not); `width_strain` is the strain across the width per unit of load factor."""

    compliance: np.ndarray
    angle_deg: np.ndarray
    fibre_tension: np.ndarray
    fibre_compression: np.ndarray
    matrix_tension: np.ndarray
    matrix_shear: np.ndarray
    fibre_tension_energy: np.ndarray
    fibre_compression_energy: np.ndarray
    matrix_tension_energy: np.ndarray
    matrix_shear_energy: np.ndarray
    damages: np.ndarray
    width_strain: np.ndarray | float = 0.0
    band: float = BAND
    woven: np.ndarray | bool = False  # each element's ply is a woven fabric (ADR-0197)
    weft_tension: np.ndarray | float = 1.0  # a woven ply's weft's strengths (Pa) and fracture energies (J/m^2)
    weft_compression: np.ndarray | float = 1.0
    weft_tension_energy: np.ndarray | float = 1.0
    weft_compression_energy: np.ndarray | float = 1.0
    shear_yield: np.ndarray | float = 0.0  # a ply whose shear yields and softens (ADR-0203): its effective yield stress y0 (Pa); 0: none
    shear_hardening: np.ndarray | float = 0.0  # C (Pa), of y0 + C e^n
    shear_power: np.ndarray | float = 1.0  # n
    shear_onset: np.ndarray | float = 0.0  # S (Pa), where its shear damage begins
    shear_rate: np.ndarray | float = 0.0  # alpha, of d12 = min(alpha ln(r), dmax)
    shear_most: np.ndarray | float = 0.0  # dmax
    # which elements' fibres (a woven ply's warp and weft) may break: all, unless a strip pulled evenly is to break across one
    # section (`repair_plies`, the panel without its repair)
    breaks: np.ndarray | bool = True
    # which elements' fibres, once broken, carry nothing at once rather than soften over their fracture energy: those of a long strip
    # pulled evenly, whose whole length springs back into the one section that breaks (ADR-0141 amendment 12)
    snaps: np.ndarray | bool = False
    # a slice free across the width station by station (a strip, the panel without its repair, and a round repair's panel past
    # its patch): each element's station (its column) and height. With them the width strain follows each station's damaged stack
    # (`width_now`); without, it is the load factor times `width_strain` whatever the damage
    stations: np.ndarray | None = None
    heights: np.ndarray | None = None
    # the stations of a round repair's patch, True for each of their elements: they strain across the width as the panel past the
    # patch does on average, which runs beside them too and holds them (ADR-0141 amendment 12)
    under_patch: np.ndarray | None = None
    _b: list = field(init=False, repr=False, default_factory=list)
    _worked: _Worked | None = field(init=False, repr=False, compare=False, default=None)  # the last stiffnesses found (`_work`)

    def setup(self, nodes: np.ndarray, elements: np.ndarray) -> None:
        """Take the model's nodes and elements: the strain matrices, each element's length along the load, and from it the
        width of the band each crack forms in. Refused when a band is too wide for its ply to soften in."""
        m = len(elements)
        self.compliance = np.asarray(self.compliance, dtype=float)
        if self.compliance.shape != (m, 6, 6):
            raise BondError("The plies' compliance must be six by six for every element")
        names = ("angle_deg", "fibre_tension", "fibre_compression", "matrix_tension", "matrix_shear", "fibre_tension_energy",
                 "fibre_compression_energy", "matrix_tension_energy", "matrix_shear_energy", "width_strain")
        weft = ("weft_tension", "weft_compression", "weft_tension_energy", "weft_compression_energy")
        bend = ("shear_yield", "shear_hardening", "shear_power", "shear_onset", "shear_rate", "shear_most")
        for name in names + weft + bend:
            setattr(self, name, np.broadcast_to(np.asarray(getattr(self, name), dtype=float), (m,)).copy())
        self.damages = np.broadcast_to(np.asarray(self.damages, dtype=bool), (m,)).copy()
        self.woven = np.broadcast_to(np.asarray(self.woven, dtype=bool), (m,)).copy()
        self.breaks = np.broadcast_to(np.asarray(self.breaks, dtype=bool), (m,)).copy()
        self.snaps = np.broadcast_to(np.asarray(self.snaps, dtype=bool), (m,)).copy()
        for name in names[1:-1]:
            if np.any(~(getattr(self, name)[self.damages] > 0)):
                raise BondError(f"A ply's {name.replace('_', ' ')} must be a positive number")
        for name in weft:
            if np.any(~(getattr(self, name)[self.damages & self.woven] > 0)):
                raise BondError(f"A woven ply's {name.replace('_', ' ')} must be a positive number")
        self.yields = self.damages & (self.shear_yield > 0)  # the elements whose shear yields (ADR-0203)
        self.softens = self.damages & (self.shear_onset > 0)  # and whose shear softens (either or both, amendment 1)
        self.bends = self.yields | self.softens
        for group, which, what in ((bend[:3], self.yields, "yields"), (bend[3:], self.softens, "softens")):
            for name in group:
                if np.any(~(getattr(self, name)[which] > 0)):
                    raise BondError(f"A ply whose shear {what} needs its {name.replace('_', ' ')} as a positive number")
        if np.any(self.shear_most[self.softens] > 1):
            raise BondError("A ply's largest shear damage is at most 1")
        self.follows_width = self.stations is not None
        if self.follows_width:
            self.stations = np.asarray(self.stations, dtype=int)
            self.heights = np.asarray(self.heights, dtype=float)
            if self.stations.shape != (m,) or self.heights.shape != (m,) or np.any(~(self.heights > 0)):
                raise BondError("A slice free across the width needs every element's station and its height")
            self._whole_width = None  # each station's width strain under the unit load with no damage, found at the first call
            self._held, self._beside = None, None
            if self.under_patch is not None and np.any(self.under_patch):
                count = int(self.stations.max()) + 1
                held, lengths, along = np.zeros(count, dtype=bool), np.zeros(count), np.asarray(nodes)[np.asarray(elements)][:, :, 0]
                held[self.stations[np.asarray(self.under_patch, dtype=bool)]] = True
                lengths[self.stations] = along.max(axis=1) - along.min(axis=1)
                if held.all():
                    raise BondError("A round repair needs some of its panel past its patch")
                self._held, self._beside = held, np.where(held, 0.0, lengths) / lengths[~held].sum()
        self._worked = None
        self._b = [(b, weight) for b, weight in _strain_matrices(nodes, elements)]
        area = sum(weight for _, weight in self._b)
        self._mean = sum(b * (weight / area)[:, None, None] for b, weight in self._b)  # the mean strains of an element from its movements
        self._dofs = _element_dofs(elements)
        # each element's neighbours along the load, the elements of the same ply across its two edges that cross the load
        # (`one_band`): a crack's band is one element wide, so a break that begins beside one already softening is that
        # crack's, not a second band of it
        corners = np.asarray(elements)[:, :4]
        lefts = {tuple(sorted(edge)): e for e, edge in enumerate(corners[:, [3, 0]].tolist())}
        rights = {tuple(sorted(edge)): e for e, edge in enumerate(corners[:, [1, 2]].tolist())}
        self.beside = -np.ones((m, 2), dtype=int)
        for e, edge in enumerate(corners[:, [1, 2]].tolist()):
            self.beside[e, 1] = lefts.get(tuple(sorted(edge)), -1)
        for e, edge in enumerate(corners[:, [3, 0]].tolist()):
            self.beside[e, 0] = rights.get(tuple(sorted(edge)), -1)
        other = np.maximum(self.beside, 0)
        same = (self.beside >= 0) & np.isclose(self.angle_deg[other], self.angle_deg[:, None]) & (self.woven[other] == self.woven[:, None])
        self.beside = np.where(same, self.beside, -1)
        # the elements of the same ply touching each one in the two columns beside it (`band_beside`): its neighbours along the
        # load and the ones above and below those, across the edges along the load
        bottoms = {tuple(sorted(edge)): e for e, edge in enumerate(corners[:, [0, 1]].tolist())}
        tops = {tuple(sorted(edge)): e for e, edge in enumerate(corners[:, [2, 3]].tolist())}
        above = np.array([bottoms.get(tuple(sorted(edge)), -1) for edge in corners[:, [2, 3]].tolist()], dtype=int)
        below = np.array([tops.get(tuple(sorted(edge)), -1) for edge in corners[:, [0, 1]].tolist()], dtype=int)
        def of(index: np.ndarray, at: np.ndarray) -> np.ndarray:
            return np.where(at >= 0, index[np.maximum(at, 0)], -1)
        touching = [self.beside[:, 0], self.beside[:, 1]]
        for side in (self.beside[:, 0], self.beside[:, 1]):
            touching += [of(above, side), of(below, side)]
        for over in (above, below):
            touching += [of(self.beside[:, 0], over), of(self.beside[:, 1], over)]
        touching = np.stack(touching, axis=1)
        other = np.maximum(touching, 0)
        same = (touching >= 0) & np.isclose(self.angle_deg[other], self.angle_deg[:, None]) & (self.woven[other] == self.woven[:, None])
        self.touching = np.where(same, touching, -1)
        self._size = 2 * len(nodes)
        self._turn = strain_turn(self.angle_deg)
        self._e1, self._e2 = 1 / self.compliance[:, 0, 0], 1 / self.compliance[:, 1, 1]
        self._g23, self._g13, self._g12 = 1 / self.compliance[:, 3, 3], 1 / self.compliance[:, 4, 4], 1 / self.compliance[:, 5, 5]
        along = nodes[elements][:, :, 0]
        length = self.band * (along.max(axis=1) - along.min(axis=1))
        c, s = np.abs(np.cos(np.radians(self.angle_deg))), np.abs(np.sin(np.radians(self.angle_deg)))
        self.fibre_follows, self.matrix_follows = self.damages & (c >= ACROSS), self.damages & (s >= ACROSS)
        self.weft_follows = self.matrix_follows & self.woven & self.breaks  # a weft break's plane is a matrix crack's
        self.fibre_follows = self.fibre_follows & self.breaks
        self.fibre_band, self.matrix_band = np.where(self.fibre_follows, length * c, 1.0), np.where(self.matrix_follows, length * s, 1.0)
        # the strain at which a crack's stress reaches zero, over the strain at onset: above 1 or the band cannot soften
        self._more_ft = 2 * self.fibre_tension_energy * self._e1 / (self.fibre_tension**2 * self.fibre_band)
        self._more_fc = 2 * self.fibre_compression_energy * self._e1 / (self.fibre_compression**2 * self.fibre_band)
        self._more_wt = 2 * self.weft_tension_energy * self._e2 / (self.weft_tension**2 * self.matrix_band)
        self._more_wc = 2 * self.weft_compression_energy * self._e2 / (self.weft_compression**2 * self.matrix_band)
        limits = [(self.fibre_follows, self._more_ft, "fibre break in tension"), (self.fibre_follows, self._more_fc, "fibre break in compression"),
                  (self.matrix_follows & ~self.woven, 2 * self.matrix_tension_energy * self._e2 / (self.matrix_tension**2 * self.matrix_band),
                   "matrix crack in tension"),
                  (self.matrix_follows, 2 * self.matrix_shear_energy * self._g12 / (self.matrix_shear**2 * self.matrix_band), "matrix crack in shear"),
                  (self.weft_follows, self._more_wt, "weft break in tension"), (self.weft_follows, self._more_wc, "weft break in compression")]
        for follows, more, words in limits:
            if np.any(more[follows & ~self.snaps] <= 1.0):
                worst = float(np.min(more[follows & ~self.snaps]))
                raise BondError(f"An element is too long for a {words} to soften in it: its length along the load must be under "
                                f"{worst:.3g} of what it is (the fracture energy is spent before the strength is reached)")

        for name in ("_more_ft", "_more_fc", "_more_wt", "_more_wc"):  # a break that snaps: nothing left a millionth past its strength
            setattr(self, name, np.where(self.snaps, 1 + 1e-6, getattr(self, name)))

    def begin(self) -> tuple[np.ndarray, ...]:
        """No damage: the fibre's in tension and in compression, the matrix crack's, and the weft's in tension and in compression
        (a woven ply's, ADR-0197), one value for each element."""
        m = len(self.angle_deg)
        if self.bends.any():  # and a ply whose shear yields: its plastic shear strain, plastic strain so far and shear damage
            return tuple(np.zeros(m) for _ in range(8))
        return np.zeros(m), np.zeros(m), np.zeros(m), np.zeros(m), np.zeros(m)

    def five(self, damage) -> tuple[np.ndarray, ...]:
        """A damage as its five arrays: one of three, from before woven plies, has its weft whole."""
        if len(damage) == 5:
            return tuple(damage)
        if len(damage) == 8:
            return tuple(damage[:5])
        ft, fc, mx = damage
        return ft, fc, mx, np.zeros_like(mx), np.zeros_like(mx)

    def shear_state(self, damage) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """A damage's plastic shear strain gp (engineering), its plastic strain so far e and its shear damage d12 (ADR-0203):
        zero where no ply's shear yields."""
        if len(damage) == 8:
            return damage[5], damage[6], damage[7]
        zero = np.zeros_like(damage[0])
        return zero, zero, zero

    def effective_shear(self, own: np.ndarray, damage) -> np.ndarray:
        """Each element's effective shear stress G12 (g12 - gp), in its ply's axes (ADR-0203)."""
        return self._g12 * (own[:, 5] - self.shear_state(damage)[0])

    def shear_yield_now(self, damage) -> np.ndarray:
        """The effective shear stress at which each element yields further, y0 + C e^n (without end where its shear never yields)."""
        _, plastic, _ = self.shear_state(damage)
        return np.where(self.yields, self.shear_yield + self.shear_hardening * plastic**self.shear_power, np.inf)

    def _bend(self, own: np.ndarray, damage) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """The plastic shear strain, plastic strain so far and shear damage after these strains (ADR-0203). Where the effective
        stress is past the yield stress, the plastic strain grows by the e that brings it back on the yield stress,
        |s| - 2 G12 e = y0 + C (e0 + e)^n, found by halving (the left side falls and the right rises as e grows)."""
        shear, plastic, softened = self.shear_state(damage)
        trial = self.effective_shear(own, damage)
        size = np.abs(trial)
        over = self.yields & (size > self.shear_yield_now(damage))
        if over.any():
            g, y0, c, n, e0 = self._g12[over], self.shear_yield[over], self.shear_hardening[over], self.shear_power[over], plastic[over]
            low, high = np.zeros(over.sum()), (size[over] - y0 - c * e0**n) / (2 * g)
            for _ in range(80):
                middle = 0.5 * (low + high)
                past = size[over] - 2 * g * middle > y0 + c * (e0 + middle) ** n
                low, high = np.where(past, middle, low), np.where(past, high, middle)
            grown = 0.5 * (low + high)
            shear, plastic = shear.copy(), plastic.copy()
            shear[over] += 2 * grown * np.sign(trial[over])
            plastic[over] += grown
            size = np.abs(self._g12 * (own[:, 5] - shear))
        ratio = np.where(self.softens, size / np.where(self.softens, self.shear_onset, 1.0), 0.0)
        now = np.where(ratio > 1, np.minimum(self.shear_rate * np.log(np.maximum(ratio, 1.0)), self.shear_most), 0.0)
        return shear, plastic, np.where(self.softens, np.maximum(softened, now), softened)

    def plastic_stress(self, damage, pulled) -> np.ndarray | None:
        """The stress each element's plastic shear strain takes out of it, in the slice's axes (m, 6): its stiffness times
        that strain. None where no ply's shear yields."""
        if len(damage) != 8:
            return None
        own = np.zeros((len(damage[0]), 6))
        own[:, 5] = self._own_stiffness(damage, pulled)[:, 5, 5] * damage[5]
        return self.in_slice_axes(own)

    def own_strain(self, displacement: np.ndarray, factor: float, damage=None, pulled=None) -> np.ndarray:
        """Every element's six mean strains in its ply's axes (m, 6) for the model's displacements at a load factor; with the
        damage, the width strain it leaves (`width_now`)."""
        strain = np.einsum("eki,ei->ek", self._mean, displacement[self._dofs])
        full = np.zeros((len(strain), 6))
        full[:, 0], full[:, 1], full[:, 2], full[:, 4] = strain[:, 0], self.width_now(damage, pulled, factor), strain[:, 1], strain[:, 2]
        return np.einsum("eij,ej->ei", self._turn, full)

    def own_points(self, displacement: np.ndarray, factor: float, damage=None, pulled=None) -> np.ndarray:
        """Every element's six strains in its ply's axes at each of its integration points (m, points, 6), as `own_strain`
        gives the mean: where a crack is driven from (ADR-0141 am. 6), since beside a cut's tip the mean of an element that
        the tip touches only at a corner reads its strain low."""
        moved = displacement[self._dofs]
        width = self.width_now(damage, pulled, factor)
        full = np.zeros((len(moved), len(self._b), 6))
        for k, (b, _) in enumerate(self._b):
            strain = np.einsum("eki,ei->ek", b, moved)
            full[:, k, 0], full[:, k, 1], full[:, k, 2], full[:, k, 4] = strain[:, 0], width, strain[:, 1], strain[:, 2]
        return np.einsum("eij,epj->epi", self._turn, full)

    def _stacks(self, damage, pulled) -> np.ndarray:
        """Each station's a_ij (`_stack_width`), found once for a damage and its cracks' ways."""
        worked = self._work(damage, pulled)
        if worked.stacks is None:
            index = np.arange(len(worked.full)) if worked.reduced is None else np.flatnonzero(worked.behind)
            if worked.reduced is None:
                worked.reduced = np.zeros((len(worked.full), 2, 2))
            full, kept, free = worked.full[index], [0, 1, 5], [2, 3, 4]
            reduced = full[:, kept][:, :, kept] - full[:, kept][:, :, free] @ np.linalg.solve(full[:, free][:, :, free], full[:, free][:, :, kept])
            worked.reduced[index] = self.heights[index, None, None] * reduced[:, :2, :2]
            worked.behind[:] = False
            worked.stacks = np.zeros((int(self.stations.max()) + 1, 2, 2))
            np.add.at(worked.stacks, self.stations, worked.reduced)
        return worked.stacks

    def _stack_width(self, damage, pulled, factor: float) -> np.ndarray:
        """Each station's strain across the width with this damage, its stack free across the width and carrying the load
        factor along it: with a_ij the sums of each element's stiffness free through its thickness (`plane_stress_stiffness`)
        times its height, p_i those of the stress its plastic shear strain takes out (ADR-0203), and the in-plane shear held
        at none, as a balanced laminate's, a_11 e_x + a_12 e_y = N + p_x and a_12 e_x + a_22 e_y = p_y."""
        a = self._stacks(damage, pulled)
        rhs = np.zeros((len(a), 2))
        rhs[:, 0] = factor
        plastic = self.plastic_stress(damage, pulled)  # in the plane of the ply: nothing through the thickness to take out
        if plastic is not None:
            np.add.at(rhs, self.stations, self.heights[:, None] * plastic[:, :2])
        return np.linalg.solve(a, rhs[:, :, None])[:, 1, 0]

    def width_now(self, damage=None, pulled=None, factor: float = 1.0) -> np.ndarray:
        """Each element's strain across the width at a load factor. A slice free across the width (`stations`) strains as its
        station's stack does with the damage, cracks lowering its stiffness and plastic shear strains taking stress out, by as
        much more than with none as that stack gives (`_stack_width`), so that with no damage it is `width_strain` exactly;
        otherwise, and with no damage given, the load factor times `width_strain`. The stations under a round repair's patch
        (`under_patch`) strain by as much more as the panel past the patch does, the mean over its length: that panel runs beside the
        patch too, and holds it. So wherever the panel past the patch is whole, a round repair keeps the undamaged width strain."""
        if not self.follows_width or damage is None:
            return factor * self.width_strain
        if pulled is None:
            pulled = (np.ones(len(self.angle_deg), dtype=bool),) * 2
        if self._whole_width is None:
            whole = self.begin()
            self._whole_width = self._stack_width(whole, pulled, 1.0)
        more = self._stack_width(damage, pulled, factor) - factor * self._whole_width
        if self._held is not None:
            more = np.where(self._held, self._beside @ more, more)
        return factor * self.width_strain + more[self.stations]

    def _matrix_law(self, own: np.ndarray, damage):
        """The matrix crack's two-line law at each element's strains: the size of its opening and slip, and the sizes at
        which the law begins to soften and ends, in those proportions. A ply whose shear yields (ADR-0203) slides by the
        elastic part of its shear strain, with the stiffness its shear damage leaves."""
        band = self.matrix_band
        shear, _, softened = self.shear_state(damage)
        opening = np.where(self.woven, 0.0, np.maximum(band * own[:, 1], 0.0))  # a woven ply's crack slides only
        kn, ks, slip = self._e2 / band, self._g12 * (1 - softened) / band, band * (own[:, 5] - shear)
        size = np.sqrt(opening**2 + slip**2)
        safe = np.where(size > 0, size, 1.0)
        cn, cs = np.where(size > 0, opening / safe, 0.0), np.where(size > 0, np.abs(slip) / safe, 1.0)
        onset = 1.0 / np.sqrt((kn * cn / self.matrix_tension) ** 2 + (ks * cs / self.matrix_shear) ** 2)
        final = 2.0 / (onset * (kn * cn**2 / self.matrix_tension_energy + ks * cs**2 / self.matrix_shear_energy))
        return size, onset, final

    def damage(self, own: np.ndarray, before, points: np.ndarray | None = None, onsets=None):
        """Every element's five damages (`five`) after its strains in the ply's axes (m, 6), from the damage it had; and, in a
        model where a ply's shear yields (ADR-0203), its plastic shear strain, plastic strain so far and shear damage. With
        `points`, the strains at each integration point (`own_points`), and `onsets`, each break's mean strain at its onset
        (`begin_onsets`), a break begins where its most strained point reaches the strength and then softens on its mean strain
        (ADR-0141 am. 6; `damage_and_onsets`); without them, today's law on the mean. A matrix crack and a ply's shear, from the mean."""
        return self.damage_and_onsets(own, before, points, onsets)[0]

    def begin_onsets(self) -> tuple[np.ndarray, ...]:
        """No break begun: for each of the four breaks (the fibre's pulled and crushed, a woven ply's weft's pulled and crushed),
        each element's mean strain at its onset over the strain at the strength, 0 where it has not begun."""
        m = len(self.angle_deg)
        return tuple(np.zeros(m) for _ in range(4))

    def damage_and_onsets(self, own: np.ndarray, before, points: np.ndarray | None = None, onsets=None):
        """`damage`, and each break's onsets after it (`begin_onsets`). A break begins in an element when the most strained of
        its integration points (or its mean, without `points`) reaches the strength, at its mean strain then, s of the strain at
        the strength (1 in an even field). The strains given may be past that turn, by as much as the load was raised by, so s is
        the mean over the most strained point: what the mean was when that point reached the strength, the element strained in
        the same shape (ADR-0141 amendment 8). Taken as the mean found, a break would begin the stronger the longer the load's
        step. From there the element's stress along the break, on its mean strain r (over the strain at the strength), falls on a
        line from s F at r = s to nothing at r = m / s, m the band's own ratio (`setup`): the element spends the break's energy
        over its band whatever s is, and with s = 1 this is the law of Section 13.2."""
        ft, fc, mx, wt, wc = self._cracks(own, before)
        was = self.five(before)
        onsets = self.begin_onsets() if onsets is None else onsets
        reach = [self._ratios(own)]
        if points is not None:
            reach += [self._ratios(points[:, k]) for k in range(points.shape[1])]
        most = [np.maximum.reduce([one[k] for one in reach]) for k in range(4)]
        mean = reach[0]
        follows = (self.fibre_follows, self.fibre_follows, self.weft_follows, self.weft_follows)
        more = (self._more_ft, self._more_fc, self._more_wt, self._more_wc)
        damages, after = [], []
        for k, (old, onset) in enumerate(zip((was[0], was[1], was[3], was[4]), onsets)):
            begins = follows[k] & (onset <= 0) & (most[k] >= 1)
            tried = np.where(begins, np.clip(mean[k] / np.maximum(most[k], 1.0), 1e-6, 1.0), onset)
            grown = np.where(follows[k] & (tried > 0), np.maximum(old, self._line(mean[k], tried, more[k])), old)
            now = self.one_band(old, grown)
            damages.append(now)
            after.append(np.where((grown > 0) & (now <= 0), 0.0, tried))  # a break kept from beginning (`one_band`) has not begun
        five = damages[0], damages[1], mx, damages[2], damages[3]
        if len(before) == 8:
            five = five + self._bend(own, before)
        return five, tuple(after)

    def _ratios(self, own: np.ndarray) -> tuple[np.ndarray, ...]:
        """Each break's strain over the strain at its strength (m, 6 strains in the ply's axes): the fibre's pulled and crushed,
        the weft's pulled and crushed."""
        e1, e2 = own[:, 0], own[:, 1]
        return (self._e1 * e1 / self.fibre_tension, -self._e1 * e1 / self.fibre_compression, self._e2 * e2 / self.weft_tension,
                -self._e2 * e2 / self.weft_compression)

    @staticmethod
    def _line(ratio: np.ndarray, onset: np.ndarray, more: np.ndarray) -> np.ndarray:
        """A break's damage at the mean strain `ratio` (over the strain at the strength) on its line from s F at r = s to nothing
        at r = m / s (`damage_and_onsets`): d = 1 - s (m' - r) / ((m' - s) r), m' = m / s; 0 below the onset, 1 past the end."""
        s = np.where(onset > 0, onset, 1.0)
        end = more / s
        r = np.maximum(ratio, s)
        return np.clip(1 - s * (end - r) / ((end - s) * r), 0.0, 1.0) * (onset > 0)

    @staticmethod
    def _held_at(amount: np.ndarray, onset: np.ndarray, more: np.ndarray) -> np.ndarray:
        """The mean strain, over the strain at the strength, up to which a break's damage `amount` has been on its line
        (`_line`): r = s m' / ((1 - d)(m' - s) + s)."""
        s = np.where(onset > 0, onset, 1.0)
        end = more / s
        d = np.minimum(amount, 1 - 1e-12)
        return s * end / ((1 - d) * (end - s) + s)

    def _cracks(self, own: np.ndarray, before):
        """The five damages (`five`) with the matrix crack's grown at these strains (m, 6), from the damage there was; the
        breaks' are grown by `damage_and_onsets`."""
        e2 = own[:, 1]
        ft, fc, mx, wt, wc = self.five(before)
        shear, _, softened = self.shear_state(before)
        g12 = own[:, 5] - shear
        band = self.matrix_band
        opening = np.where(self.woven, 0.0, band * e2)  # a woven ply's crack slides only
        cracked = softening(self._e2 / band, self._g12 * (1 - softened) / band, self.matrix_tension, self.matrix_shear, self.matrix_tension_energy,
                            self.matrix_shear_energy, opening, band * g12, mx)
        return ft, fc, np.where(self.matrix_follows, cracked, mx), wt, wc

    def band_beside(self, amount: np.ndarray) -> np.ndarray:
        """Whether each element is whole in a way of breaking (`amount` its damage in it) while an element of its ply touching
        it in a column beside it (`touching`) has begun to break in that way, softening or broken through."""
        have = self.touching >= 0
        theirs = np.where(have, amount[np.maximum(self.touching, 0)], 0.0)
        return (amount <= 0) & (theirs > 0).any(axis=1)

    def one_band(self, before: np.ndarray, now: np.ndarray) -> np.ndarray:
        """A fibre (or weft) break runs straight through its ply along one column of elements (ADR-0141 am. 6): a break does
        not begin in an element touching, in a column beside it, one of its ply that has begun to break in that way, softening
        or broken through, and of two such elements beginning at the same turn only the one strained the more begins (the
        first of the two in the model's order, where they are strained alike, as two columns either side of a sharp cut are).
        Otherwise a cut whose tip sits on an element's edge breaks in both columns beside it, or its band wanders from one
        column to the other as it runs, and spends its fracture energy more than once. A break may begin anywhere else, in
        another ply above or below it among them."""
        starts = (before <= 0) & (now > 0)
        if not starts.any():
            return now
        may = starts & ~self.band_beside(before)  # those not beside a band already begun; of these, rivals touching
        have = self.touching >= 0
        other = np.maximum(self.touching, 0)
        theirs = np.where(have, now[other], 0.0)
        rival = have & may[other]
        beaten = (rival & ((theirs > now[:, None]) | ((theirs == now[:, None]) & (self.touching < np.arange(len(now))[:, None])))).any(axis=1)
        return np.where(starts & ~(may & ~beaten), before, now)

    def nearness_each(self, own: np.ndarray, damage, points: np.ndarray | None = None, onsets=None) -> dict[str, np.ndarray]:
        """How near each element is to damaging further in each of its five ways (`five`), whatever damage it has: its
        strains over the strains, in the same proportions, at which that damage would grow (1 or more where it grows already;
        0 where the crack is not followed or has nothing left to lose). A break not yet begun is as near as its most strained
        point (`points`), or its mean without them; one begun, as its mean strain over the strain its damage has been to on its
        line (`damage_and_onsets`). The matrix crack's, from the mean."""
        each = self._nearness_at(own, damage)
        onsets = self.begin_onsets() if onsets is None else onsets
        reach = [self._ratios(own)] + ([self._ratios(points[:, k]) for k in range(points.shape[1])] if points is not None else [])
        mean = reach[0]
        ft, fc, mx, wt, wc = self.five(damage)
        ways = (("fibre_tension", ft, self.fibre_follows, self._more_ft), ("fibre_compression", fc, self.fibre_follows, self._more_fc),
                ("weft_tension", wt, self.weft_follows, self._more_wt), ("weft_compression", wc, self.weft_follows, self._more_wc))
        for k, (name, amount, follows, more) in enumerate(ways):
            most = np.maximum.reduce([one[k] for one in reach])
            begun = onsets[k] > 0
            near = np.where(begun, mean[k] / self._held_at(amount, onsets[k], more), most)
            each[name] = np.where(follows & (amount < 1) & ~self.band_beside(amount), near, 0.0)
        return each

    def _nearness_at(self, own: np.ndarray, damage) -> dict[str, np.ndarray]:
        """`nearness_each` at one set of strains (m, 6)."""
        ft, fc, mx, wt, wc = self.five(damage)

        def held(amount, more):  # the strain, over the onset's, up to which a damage of this amount has been
            return more / (more - np.minimum(amount, 1 - 1e-12) * (more - 1))

        size, onset, final = self._matrix_law(own, damage)
        shear = {}
        if len(damage) == 8:  # a ply whose shear yields (ADR-0203): its effective stress over the stress at which it yields further,
            # and over the stress at which its shear damage grows (1 or more where either grows already)
            size_s = np.abs(self.effective_shear(own, damage))
            softened = damage[7]
            further = self.shear_onset * np.exp(np.where(self.softens, softened / np.where(self.softens, self.shear_rate, 1.0), 0.0))
            shear = {"shear_yield": np.where(self.yields, size_s / self.shear_yield_now(damage), 0.0),
                     "shear_softening": np.where(self.softens & (softened < self.shear_most), size_s / np.where(self.softens, further, 1.0), 0.0)}
        return shear | {
            "fibre_tension": np.where(self.fibre_follows & (ft < 1) & ~self.band_beside(ft), self._e1 * own[:, 0] / (self.fibre_tension * held(ft, self._more_ft)), 0.0),
            "fibre_compression": np.where(self.fibre_follows & (fc < 1) & ~self.band_beside(fc), -self._e1 * own[:, 0] / (self.fibre_compression * held(fc, self._more_fc)), 0.0),
            "matrix": np.where(self.matrix_follows & (mx < 1), size / (onset * held(mx, final / onset)), 0.0),
            "weft_tension": np.where(self.weft_follows & (wt < 1) & ~self.band_beside(wt), self._e2 * own[:, 1] / (self.weft_tension * held(wt, self._more_wt)), 0.0),
            "weft_compression": np.where(self.weft_follows & (wc < 1) & ~self.band_beside(wc), -self._e2 * own[:, 1] / (self.weft_compression * held(wc, self._more_wc)), 0.0),
        }

    def nearness(self, own: np.ndarray, damage, points: np.ndarray | None = None, onsets=None) -> tuple[np.ndarray, np.ndarray]:
        """How near each element is to damaging further (`nearness_each`): its fibres' (a woven ply's warp or weft, whichever
        is nearer), then its matrix crack's."""
        each = self.nearness_each(own, damage, points, onsets)
        fibre = np.maximum.reduce([each["fibre_tension"], each["fibre_compression"], each["weft_tension"], each["weft_compression"]])
        if "shear_yield" in each:  # a ply whose shear yields or softens further damages its matrix (ADR-0203)
            return np.maximum(fibre, 0.0), np.maximum.reduce([each["matrix"], each["shear_yield"], each["shear_softening"]])
        return np.maximum(fibre, 0.0), each["matrix"]

    def _left(self, damage, pulled) -> np.ndarray:
        """What each element's stiffness is found from (5, m): the damage its fibre, its matrix, its weft and its stiffness along
        2 answer with, the cracks pulled open or pressed as `pulled` says (the fibre's, and the matrix's or the weft's: the stress
        along 1, and along 2), and its ply's shear damage (ADR-0203)."""
        ft, fc, mx, wt, wc = self.five(damage)
        fibre = np.minimum(np.where(pulled[0], ft, fc), 1 - RESIDUAL)
        matrix = np.minimum(mx, 1 - RESIDUAL)
        weft = np.minimum(np.where(pulled[1], wt, wc), 1 - RESIDUAL)  # zero in a unidirectional ply
        across = np.where(self.woven, weft, np.where(pulled[1], matrix, 0.0))  # what lowers the stiffness along 2
        softened = np.minimum(damage[7], 1 - RESIDUAL) if len(damage) == 8 else np.zeros(len(mx))
        return np.stack([fibre, matrix, weft, across, softened])

    def _work(self, damage, pulled) -> _Worked:
        """The elements' stiffnesses with this damage. A turn of a hold asks for the same ones several times, and from one turn to
        the next few elements change: only those are worked again whose stiffness is found from something else than at the last
        call (`_left`, by value). The others keep the last call's to the last bit, since each element's is worked by itself. Not
        to be written to."""
        left, last = self._left(damage, pulled), self._worked
        if last is None:
            changed, own, full = np.arange(left.shape[1]), np.zeros((left.shape[1], 6, 6)), np.zeros((left.shape[1], 6, 6))
        else:
            changed = np.flatnonzero((left != last.left).any(axis=0))
            if not len(changed):
                return last
            own, full = last.own.copy(), last.full.copy()  # a stiffness given earlier stays as it was
        own[changed] = self._stiffness_left(left[:, changed], changed)
        full[changed] = self._turn[changed].transpose(0, 2, 1) @ own[changed] @ self._turn[changed]
        own.flags.writeable = full.flags.writeable = False
        behind = np.zeros(left.shape[1], dtype=bool) if last is None else last.behind
        behind[changed] = True
        self._worked = _Worked(left, own, full, behind, None if last is None else last.reduced)
        return self._worked

    def _stiffness_left(self, left: np.ndarray, index: np.ndarray) -> np.ndarray:
        """The stiffness in their plies' axes (n, 6, 6) of the elements `index` with what their damage leaves (`_left`): the damaged
        terms of the compliance divided by what is left."""
        fibre, matrix, weft, across, softened = left
        normal = self.compliance[index, :3, :3]  # a copy: `index` is an array
        normal[:, 0, 0] /= 1 - fibre
        normal[:, 1, 1] /= 1 - across
        own = np.zeros((len(fibre), 6, 6))
        own[:, :3, :3] = np.linalg.inv(normal)
        own[:, 3, 3] = self._g23[index] * (1 - np.where(self.woven[index], weft, matrix))
        own[:, 4, 4] = self._g13[index] * (1 - fibre)
        own[:, 5, 5] = self._g12[index] * (1 - fibre) * (1 - matrix) * (1 - weft) * (1 - softened)
        return own

    def _own_stiffness(self, damage, pulled) -> np.ndarray:
        """Each element's stiffness in its ply's axes (m, 6, 6) with its damage (`_stiffness_left`)."""
        return self._work(damage, pulled).own

    def pulled(self, own: np.ndarray, damage, pulled) -> tuple[np.ndarray, np.ndarray]:
        """Whether each element's cracks are pulled open at these strains: the sign of the stress on each."""
        stress = np.einsum("eij,ej->ei", self._own_stiffness(damage, pulled)[:, :3, :3], own[:, :3])
        return stress[:, 0] > 0, stress[:, 1] > 0

    def stiffness(self, damage, pulled) -> np.ndarray:
        """Each element's stiffness in the slice's axes (m, 6, 6) with its damage."""
        return self._work(damage, pulled).full

    def stress(self, own: np.ndarray, damage, pulled) -> np.ndarray:
        """Each element's six mean stresses in its ply's axes (m, 6) at these strains, with its damage (and less its plastic
        shear strain, ADR-0203)."""
        if len(damage) == 8:
            own = own.copy()
            own[:, 5] -= damage[5]
        return np.einsum("eij,ej->ei", self._own_stiffness(damage, pulled), own)

    def in_slice_axes(self, stress: np.ndarray) -> np.ndarray:
        """Stresses given in each element's ply axes (m, 6) in the slice's axes (xx, yy, zz, yz, xz, xy)."""
        return np.einsum("eji,ej->ei", self._turn, stress)


def _row_products(first: sp.csr_matrix, second: sp.csr_matrix) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Every entry of a row of the first matrix times every entry of the same row of the second: the row, the two columns and
    the product. Their sum over the rows, each times a number of its own w, is first' diag(w) second."""
    counts = np.diff(second.indptr)
    row = np.repeat(np.arange(first.shape[0]), np.diff(first.indptr))
    times = counts[row]
    entry = np.repeat(np.arange(len(row)), times)
    other = np.arange(len(entry)) - np.repeat(np.cumsum(times) - times, times) + second.indptr[row[entry]]
    return row[entry], first.indices[entry].astype(int), second.indices[other].astype(int), first.data[entry] * second.data[other]


@dataclass(frozen=True)
class Damage:
    """The damage of a whole model: each pair's of the bond, and each element's five of the plies (`PlyDamage.five`; None
    when the solids do not damage)."""

    bond: np.ndarray
    plies: tuple[np.ndarray, ...] | None
    onsets: tuple[np.ndarray, ...] | None = None  # each break's mean strain at its onset (`PlyDamage.begin_onsets`, ADR-0141 am. 6)


# how near, as a share of the movement, the two states a crack flipping open and closed passes between must be for a hold to
# end in them (`Holder.hold`)
FLIP_TOLERANCE = 0.01


@dataclass(frozen=True)
class Held:
    """What became of a model under one load. `held` says whether the damage stopped growing with the model still
    carrying the load; `damage` and `displacement` are the state it stopped in (or the last one reached)."""

    load: float
    held: bool
    damage: Damage
    displacement: np.ndarray
    movement: float
    solves: int
    why: str  # "stopped" (the damage stopped growing), "parted" (the model came apart), "solves" (it was still growing at the limit)
    # or "time" (the caller's time came first: nothing is known of whether the model holds this load) or "break" (a break began
    # in an element of `Holder.watched`: nothing is known of the load from a model halved at a plane of symmetry)
    pulled: tuple | None = None  # each crack's way at the state it stopped in (`PlyDamage.pulled`), when the model has plies
    flipped: bool = False  # it ended with a crack at the point of closing flipping open and closed, both states at rest


class Holder:
    """Holds a model under a load and lets its damage grow until it stops. At each turn the model is solved as an elastic
    one with the stiffness its damage leaves (every element's and every pair's, straight to its present state), and each
    element and pair then takes the damage of the strains found; the damage never falls. Where the damage stops, the state
    is one the model can rest in under that load; where it never stops, the model cannot carry the load."""

    def __init__(self, model: BondModel, *, tolerance: float = 1e-3, parted: float = 50.0, tied: np.ndarray | None = None,
                 watched: np.ndarray | None = None) -> None:
        if model.plies is None:
            raise BondError("Holding a load is for a model whose solids damage")
        self.model, self.plies, self.tolerance, self.parted = model, model.plies, tolerance, parted
        # `tied` are movements that stay one movement (a loaded end that moves as one): the first stands for them all in the
        # equations, and takes the sum of their loads. A load shared out among them by the whole model's stiffness would
        # otherwise stay on a ply after it has broken, with nothing left to hold it.
        self.moving = np.setdiff1d(np.arange(model.size), model.fixed)
        tied = model.tied if tied is None else np.setdiff1d(np.asarray(tied, dtype=int), model.fixed)
        self.free = np.setdiff1d(self.moving, tied[1:])
        self.solves = 0
        # the elements of a model halved at a plane of symmetry in which a break ends the half's answer (`whole_slice`): a hold in which
        # a break across the fibres, or a woven ply's weft, begins in one of them ends there, not held, and says "break"
        self.watched = np.zeros(0, dtype=int) if watched is None else np.asarray(watched, dtype=int)
        self.flips = 0  # holds ended with a crack at the point of closing flipping open and closed (`hold`)
        # What the turns share. An element's stiffness matrix is its nine stiffnesses, each times a matrix of the element's
        # shape alone (kept, six of them: the stiffness is symmetric); the forces a stress in the elements puts on the nodes
        # are one matrix times it (`_balance`); and every entry's place in the model's matrix is found once: the solids', the
        # bond's, and those of the turning (ADR-0195). So the matrix has the same places at every turn, and CHOLMOD finds its
        # order once (`factoring.SamePlaces`).
        pieces, balance = np.zeros((len(model.elements), 6, 16, 16)), np.zeros((len(model.elements), 16, 3))
        for b, weight in _strain_matrices(model.nodes, model.elements):
            balance += b.transpose(0, 2, 1) * weight[:, None, None]
            for index, (k, m) in enumerate(SIX):
                piece = np.einsum("ei,ej,e->eij", b[:, k], b[:, m], weight)
                pieces[:, index] += piece if k == m else piece + piece.transpose(0, 2, 1)
        self._pieces = pieces.reshape(len(pieces), 6, 256)
        position = np.full(model.size, -1)
        position[self.free] = np.arange(len(self.free))
        position[tied[1:]] = position[tied[:1]]
        self._position = position[self.moving]
        dofs = _element_dofs(model.elements)
        self._balance = sp.csr_matrix((balance.ravel(), (np.repeat(dofs, 3, axis=1).ravel(), np.tile(np.arange(3 * len(dofs)).reshape(-1, 3), (1, 16)).ravel())),
                                      shape=(model.size, 3 * len(dofs)))
        rows, cols = position[np.repeat(dofs, 16, axis=1).ravel()], position[np.tile(dofs, (1, 16)).ravel()]
        ux, uy, ox, oy = 2 * model.under, 2 * model.under + 1, 2 * model.over, 2 * model.over + 1
        bond_rows, bond_cols = position[np.concatenate([ux, ox, ux, ox, uy, oy, uy, oy])], position[np.concatenate([ux, ox, ox, ux, uy, oy, oy, uy])]
        solid_in, bond_in = (rows >= 0) & (cols >= 0), (bond_rows >= 0) & (bond_cols >= 0)
        size = len(self.free)
        moving = np.flatnonzero(position >= 0)
        keep = sp.csr_matrix((np.ones(len(moving)), (moving, position[moving])), shape=(model.size, size))
        # the bondline's turn in each pair's slip (ADR-0195): its terms in the shear's matrix, each a number times one pair's shear
        self._turn_pair, self._turn_share, turn_rows, turn_cols = np.zeros(0, dtype=int), np.zeros(0), np.zeros(0, dtype=int), np.zeros(0, dtype=int)
        if model.turn is not None and len(model.weight):
            pairs, both = np.arange(len(model.weight)), np.ones(len(model.weight))
            slip = sp.csr_matrix((np.concatenate([both, -both]), (np.concatenate([pairs, pairs]), np.concatenate([ox, ux]))), shape=model.turn.shape)
            slip, turn = (slip @ keep).tocsr(), (model.turn @ keep).tocsr()
            self._turn_pair, turn_rows, turn_cols, self._turn_share = (np.concatenate(part) for part in zip(
                _row_products(turn, slip), _row_products(turn, turn), _row_products(slip, turn)))
        # the solids stiffened by the stress the load leaves in them, per unit of load (ADR-0195)
        turning = sp.coo_matrix((size, size)) if model.stiffening is None else (keep.T @ model.stiffening @ keep).tocoo()
        self._turning = None if model.stiffening is None else turning.data
        keys = np.concatenate([np.where(solid_in, cols * size + rows, size * size), np.where(bond_in, bond_cols * size + bond_rows, size * size),
                               turn_cols * size + turn_rows, turning.col.astype(int) * size + turning.row])
        places, self._slot = np.unique(keys, return_inverse=True)
        places = places[places < size * size]  # the last place is no entry: what a held movement's row or column would add to
        # every term of the matrix's entries, in the order they are summed in, kept from turn to turn: the solids' worked again
        # only in the elements whose stiffness has changed (`_answer`), the rest written anew
        self._terms = np.zeros(len(keys))
        self._solid_terms = self._terms[: len(rows)].reshape(len(pieces), 256)
        self._six = np.full((len(pieces), 6), np.nan)  # the stiffnesses the solids' terms were found from
        self._indices = (places % size).astype(np.int32)
        self._indptr = np.searchsorted(places // size, np.arange(size + 1)).astype(np.int32)
        self._size, self._entries = size, len(places)
        self._factors = SamePlaces()
        self._open = np.zeros(len(model.weight), dtype=bool)
        whole = self.begin()
        self._pulled = (np.ones(len(model.elements), dtype=bool), np.ones(len(model.elements), dtype=bool))
        for _ in range(8):  # which cracks would be pulled open and which pairs pressed is found from the whole model's answer
            unit = self._answer(whole)
            now_open, now_pulled = self._ways(unit, 1.0, whole)
            same = np.array_equal(now_open, self._open) and all(np.array_equal(a, b) for a, b in zip(now_pulled, self._pulled))
            self._open, self._pulled = now_open, now_pulled
            if same:
                break
        self.elastic_movement = float(model.unit_load @ unit)
        near = self._near(unit, 1.0, whole)
        if not near > 0:
            raise BondError("The load stresses neither the bond nor a ply")
        self.onset_load = 1.0 / near
        if self._turning is not None:  # stiffened, the answer does not grow with the load: the onset is found by solving again at it
            for _ in range(30):
                now = 1.0 / self._near(self._answer(whole, self.onset_load), 1.0, whole)
                settled = abs(now - self.onset_load) <= 1e-9 * abs(self.onset_load)
                self.onset_load = now
                if settled:
                    break
            else:
                raise BondError("The load at which the slice first softens did not settle")
        self.unit = unit

    def begin(self) -> Damage:
        return Damage(self.model.damage.copy(), self.plies.begin(), self.plies.begin_onsets())

    @property
    def ways(self) -> tuple[np.ndarray, tuple]:
        """Which pairs were last found open and which cracks pulled open (`_ways`): where the next hold begins from."""
        return self._open, self._pulled

    @ways.setter
    def ways(self, found: tuple[np.ndarray, tuple]) -> None:
        self._open, self._pulled = found

    def _ways(self, displacement: np.ndarray, factor: float, damage: Damage):
        opening = self.model.jumps(displacement)[0] if len(self.model.weight) else np.zeros(0)
        return opening > 0, self.plies.pulled(self.plies.own_strain(displacement, factor, damage.plies, self._pulled), damage.plies, self._pulled)

    def _answer(self, damage: Damage, level: float = 0.0, bent: bool = False) -> np.ndarray:
        """The displacements under the unit load of the model with this damage, each crack and pair the way it was last
        found (open or pressed); a model stiffened by its load (ADR-0195) is stiffened as at the load `level`. `bent`: the
        displacements under the load `level` itself, with the plastic shear strains the damage holds (ADR-0203), which do
        not grow with the load."""
        model, plies = self.model, self.plies
        full = plies.stiffness(damage.plies, self._pulled)
        plane = [0, 2, 4]
        six = np.stack([full[:, plane[k], plane[m]] for k, m in SIX], axis=1)
        changed = np.flatnonzero((six != self._six).any(axis=1))
        if len(changed):
            self._solid_terms[changed] = (six[changed, None, :] @ self._pieces[changed])[:, 0]
            self._six = six
        values = [np.zeros(0)]
        if bent:  # the plastic shear strains do not grow with the load, nor the width strain they leave
            width = plies.width_now(damage.plies, self._pulled, level)
            load = level * model.unit_load - self._balance @ (full[:, plane, 1] * width[:, None] - plies.plastic_stress(damage.plies, self._pulled)[:, plane]).ravel()
        else:
            load = model.unit_load - self._balance @ (full[:, plane, 1] * plies.width_now(damage.plies, self._pulled)[:, None]).ravel()
        if len(model.weight):
            law = model.law
            shear = model.weight * (1 - damage.bond) * law.shear_stiffness
            peel = model.weight * np.where(self._open, 1 - damage.bond, 1.0) * law.peel_stiffness
            values.append(np.concatenate([shear, shear, -shear, -shear, peel, peel, -peel, -peel]))
            values.append(self._turn_share * shear[self._turn_pair])
        if self._turning is not None:
            values.append(level * self._turning)
        self._terms[self._solid_terms.size :] = np.concatenate(values)
        data = np.bincount(self._slot, weights=self._terms, minlength=self._entries)[: self._entries]
        matrix = sp.csc_matrix((data, self._indices, self._indptr), shape=(self._size, self._size))
        answer = np.zeros(model.size)
        solved = self._factors.solve(matrix, np.bincount(self._position, weights=load[self.moving], minlength=self._size))
        answer[self.moving] = solved[self._position]
        self.solves += 1
        return answer

    def _strains(self, displacement: np.ndarray, factor: float, damage: Damage) -> tuple[np.ndarray, np.ndarray]:
        """Every element's strains, the mean and at each integration point, with the cracks the way they were last found."""
        return (self.plies.own_strain(displacement, factor, damage.plies, self._pulled),
                self.plies.own_points(displacement, factor, damage.plies, self._pulled))

    def _near(self, displacement: np.ndarray, factor: float, damage: Damage, strains: tuple[np.ndarray, np.ndarray] | None = None) -> float:
        """How near the nearest pair or element is to damaging further (above 1: it must); `strains` are `_strains`, where the
        caller has them."""
        model = self.model
        own, points = self._strains(displacement, factor, damage) if strains is None else strains
        fibre, matrix = self.plies.nearness(own, damage.plies, points, damage.onsets)
        largest = max(float(fibre.max()), float(matrix.max()))
        if len(model.weight):
            law = model.law
            opening, slip = model.jumps(displacement)
            after = softening(law.peel_stiffness, law.shear_stiffness, law.peel_strength, law.shear_strength, law.peel_energy,
                              law.shear_energy, opening, slip, damage.bond)
            grows = after > damage.bond
            if grows.any():  # a pair's nearness: 1 and as much more as its damage would grow
                largest = max(largest, 1.0 + float((after - damage.bond)[grows].max()))
            elif not (damage.bond > 0).any():
                largest = max(largest, float(law.index(opening, slip).max()))
        return largest

    def hold(self, load: float, damage: Damage, solves: int = 200, until: float | None = None) -> Held:
        """Hold the model under `load` from the given damage until the damage stops growing. `until` is a time by
        `time.perf_counter`: a hold still turning then ends not held, and says "time", which is no finding about the load. A load
        not held leaves the ways the cracks were solved in (`_ways`) as they were when it began, so the next hold, from the last
        load held, begins from that load's ways and not from those of a slice that has already given way."""
        entered = (self._open, self._pulled)
        held = self._hold(load, damage, solves, until)
        if not held.held:
            self._open, self._pulled = entered
        return held

    def _hold(self, load: float, damage: Damage, solves: int, until: float | None) -> Held:
        model, plies = self.model, self.plies
        unit = model.unit_load
        bends = len(damage.plies) == 8  # a ply whose shear yields (ADR-0203): its plastic strain is a load of its own
        before, rested, last = None, False, None  # the ways two turns back, whether the damage stopped growing last turn, its movement
        for turn in range(solves):
            answer = self._answer(damage, load, bent=True) if bends else load * self._answer(damage, load)
            movement = float(unit @ answer)
            if until is not None and time.perf_counter() > until:
                return Held(load, False, damage, answer, movement, turn + 1, "time")
            if abs(movement) > self.parted * abs(load * self.elastic_movement):
                return Held(load, False, damage, answer, movement, turn + 1, "parted")
            now_open, now_pulled = self._ways(answer, load, damage)
            same = np.array_equal(now_open, self._open) and all(np.array_equal(a, b) for a, b in zip(now_pulled, self._pulled))
            # a crack at the point of closing may open under one way and close under the other, turn after turn: where the
            # ways come back to those of two turns before and the damage grows under neither, the slice rests under the load
            back = before is not None and np.array_equal(now_open, before[0]) and all(np.array_equal(a, b) for a, b in zip(now_pulled, before[1]))
            before = solved = (self._open, self._pulled)  # the ways this turn's answer was solved with
            self._open, self._pulled = now_open, now_pulled
            own, points = self._strains(answer, load, damage)
            near = self._near(answer, load, damage, (own, points))
            if near <= 1 + self.tolerance and same:
                return Held(load, True, damage, answer, movement, turn + 1, "stopped", solved[1])
            # the two states a flipping crack passes between are both a rest only where the damage grows under neither and the
            # model's movement under the load is the same in both within FLIP_TOLERANCE; otherwise the hold turns on
            if near <= 1 + self.tolerance and back and rested and abs(movement - last) <= FLIP_TOLERANCE * abs(movement):
                self.flips += 1
                return Held(load, True, damage, answer, movement, turn + 1, "stopped", solved[1], flipped=True)
            rested, last = near <= 1 + self.tolerance, movement
            bond = damage.bond
            if len(model.weight):
                law = model.law
                opening, slip = model.jumps(answer)
                bond = softening(law.peel_stiffness, law.shear_stiffness, law.peel_strength, law.shear_strength, law.peel_energy,
                                 law.shear_energy, opening, slip, bond)
            five, onsets = plies.damage_and_onsets(own, damage.plies, points, damage.onsets)
            damage = Damage(bond, five, onsets)
            if len(self.watched):
                fibre_t, fibre_c, _, weft_t, weft_c = plies.five(five)
                if any((one[self.watched] > 0).any() for one in (fibre_t, fibre_c, weft_t, weft_c)):
                    return Held(load, False, damage, answer, movement, turn + 1, "break")
        return Held(load, False, damage, answer, movement, solves, "solves")


def largest_load(model: BondModel, *, rise: float = 1.15, within: float = 0.005, solves: int = 200, tolerance: float = 1e-3,
                 most: int = 60, tied: np.ndarray | None = None) -> tuple[list[Held], Held, Holder]:
    """The largest load the model holds. The load is raised from first softening by `rise` at a time for as long as the model
    holds it, and the largest is then closed in on until the load held and the load not held are `within` of each other.
    Returns every load held, in order, the smallest load found that the model does not hold, and the holder. `tied` are
    movements that stay one movement, as `Holder` takes them."""
    holder = Holder(model, tolerance=tolerance, tied=tied)
    damage = holder.begin()
    first = holder.hold(holder.onset_load / (1 + tolerance), damage, solves)
    if not first.held:
        raise BondError("The model does not hold the load at which it first softens")
    held, failed = [first], None
    for _ in range(most):
        last = held[-1]
        if failed is not None and failed.load <= last.load * (1 + within):
            break
        aim = last.load * rise if failed is None else 0.5 * (last.load + failed.load)
        now = holder.hold(aim, last.damage, solves)
        if now.held:
            held.append(now)
        else:
            failed = now
    if failed is None:
        raise BondError("The model held every load tried")
    return held, failed, holder
