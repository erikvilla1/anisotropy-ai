"""A repair's slice with its mirror image joined on (ADR-0141 amendment 16).

The slice is modelled from the repair's middle outward, and the cut there is held as a plane of symmetry. That is exact for as
long as nothing breaks across the fibres, or across a woven ply's weft. From there on it reads high in two ways. A break on the
cut is one crack in the whole slice, and the half gives it, and so its image too, a crack's whole fracture energy each. And a
break away from the cut, as at the hole's edge, has a twin at the same place on the other side, which the half breaks with it:
two breaks at once hold more than the one a real repair breaks along, whose sides are never exactly alike.

So from the load at which the first such break begins, wherever it is, the run goes on in the whole slice: the half's nodes,
elements and pairs, and after them their images, sharing the nodes on the cut. Its damage begins as the half's on both sides, a
break beside the cut then runs on one side of it only, and the image's plies are `WEAKER` than the half's, which settles which
of two equal breaks runs.
"""

from __future__ import annotations

from dataclasses import dataclass, fields

import numpy as np
import scipy.sparse as sp

from .bond_solver import BondModel, PairLaws
from .ply_damage import Damage, Held, PlyDamage

# how much lower the image's strengths are, a share of the half's own: enough to settle which side breaks, too little to matter as a strength
WEAKER = 1e-3
STRENGTHS = ("fibre_tension", "fibre_compression", "matrix_tension", "matrix_shear", "weft_tension", "weft_compression")
# an element's image is counted the other way round, so that its corners still turn the same way
IMAGE_CORNERS = [1, 0, 3, 2, 4, 7, 6, 5]
# what a ply's elements have one value of: its laws, taken by the image as they are but for `STRENGTHS`
LAWS = ("angle_deg", "fibre_tension", "fibre_compression", "matrix_tension", "matrix_shear", "fibre_tension_energy", "fibre_compression_energy",
        "matrix_tension_energy", "matrix_shear_energy", "damages", "width_strain", "woven", "weft_tension", "weft_compression",
        "weft_tension_energy", "weft_compression_energy", "shear_yield", "shear_hardening", "shear_power", "shear_onset", "shear_rate",
        "shear_most", "breaks", "snaps")


@dataclass(frozen=True)
class WholeSlice:
    """The whole slice of a half: its model, and how the two answer to each other. The first elements and pairs of the whole
    are the half's own; `pairs` are the half's pairs that have an image (those on the cut are their own)."""

    half: BondModel
    model: BondModel
    end: np.ndarray  # the movements along the load of the loaded end, tied as the half's are
    pairs: np.ndarray
    mean: sp.csr_matrix  # the half's movements, as the mean of the two sides'

    def _both(self, values: np.ndarray) -> np.ndarray:
        return np.concatenate([values, values])

    def _pairs_both(self, values: np.ndarray) -> np.ndarray:
        return np.concatenate([values, values[self.pairs]])

    def damage(self, damage: Damage) -> Damage:
        """The half's damage on both sides of the cut."""
        return Damage(self._pairs_both(damage.bond), tuple(self._both(one) for one in damage.plies),
                      None if damage.onsets is None else tuple(self._both(one) for one in damage.onsets))

    def ways(self, opened: np.ndarray, pulled: tuple) -> tuple[np.ndarray, tuple]:
        """The ways the half's cracks and pairs were last found (`Holder._ways`), on both sides."""
        return self._pairs_both(opened), tuple(self._both(one) for one in pulled)

    def as_half(self, held: Held) -> Held:
        """A state of the whole told on the half's own elements and pairs: of an element and its image the more damaged, and
        the mean of the two sides' movements, whose stretch along the load is half the whole's."""
        count, bonds = len(self.half.elements), len(self.half.weight)

        def worse(values: np.ndarray) -> np.ndarray:
            own, image = values[:count], values[count:]
            return np.where(np.abs(image) > np.abs(own), image, own)
        bond = held.damage.bond[:bonds].copy()
        bond[self.pairs] = np.maximum(bond[self.pairs], held.damage.bond[bonds:])
        displacement = self.mean @ held.displacement
        return Held(held.load, held.held, Damage(bond, tuple(worse(one) for one in held.damage.plies)), displacement,
                    float(self.half.unit_load @ displacement), held.solves, held.why, None, held.flipped)


def whole_slice(model: BondModel, end: np.ndarray, *, weaker: float = WEAKER) -> WholeSlice:
    """The whole slice of `model`, a half cut at the first coordinate 0 with every node there held along the load. `end` are
    the movements of its loaded end; the image's end is held along the load, and pulls back what the load pulls.
    The image's plies have strengths lower by `weaker`, a share of the half's (0: two sides exactly alike).
    Beside the cut a break is one side's: `PlyDamage.one_band` keeps the two columns either side of it from breaking both."""
    nodes, elements, plies = model.nodes, model.elements, model.plies
    count, scale = len(nodes), float(nodes[:, 0].max())
    on_cut = np.abs(nodes[:, 0]) <= 1e-9 * scale
    if not np.isin(2 * np.flatnonzero(on_cut), model.fixed).all():
        raise ValueError("A slice is joined to its image only where it is held along the load on the cut")
    image = np.where(on_cut, np.arange(count), 0)
    image[~on_cut] = count + np.arange(int((~on_cut).sum()))
    whole_nodes = np.concatenate([nodes, nodes[~on_cut] * [-1.0, 1.0]])
    size = 2 * len(whole_nodes)
    # what the half's movements are on each side of the whole: its own, and its image's with the movement along the load turned round
    every = np.arange(2 * count)
    own = sp.csr_matrix((np.ones(2 * count), (every, every)), shape=(2 * count, size))
    turned = np.where(every % 2 == 0, -1.0, 1.0)
    theirs = sp.csr_matrix((turned, (every, 2 * np.repeat(image, 2) + every % 2)), shape=(2 * count, size))

    pair_on_cut = on_cut[model.under]
    pairs = np.flatnonzero(~pair_on_cut)
    weight = np.where(pair_on_cut, 2.0, 1.0) * model.weight  # a pair on the cut stands for the bond on both sides of it
    law = model.law
    if isinstance(law, PairLaws):
        law = PairLaws(*(np.concatenate([(values := getattr(law, one.name)), values[pairs]]) for one in fields(PairLaws) if one.init))
    turn = None
    if model.turn is not None:  # a pair's slip turns round with its image; one on the cut takes the mean of the two sides' slopes
        share = sp.diags(np.where(pair_on_cut, 0.5, 1.0))
        first = share @ model.turn @ own - sp.diags(np.where(pair_on_cut, 0.5, 0.0)) @ model.turn @ theirs
        turn = sp.vstack([first, -(model.turn @ theirs).tocsr()[pairs]]).tocsr()
    stiffening = None if model.stiffening is None else (own.T @ model.stiffening @ own + theirs.T @ model.stiffening @ theirs).tocsr()

    laws = {name: np.concatenate([(values := np.broadcast_to(getattr(plies, name), (len(elements),))), values * (1 - weaker) if name in STRENGTHS else values])
            for name in LAWS}
    station = {}
    if plies.stations is not None:
        stations = np.asarray(plies.stations)
        station = {"stations": np.concatenate([stations, stations + stations.max() + 1]), "heights": np.concatenate([plies.heights, plies.heights]),
                   "under_patch": None if plies.under_patch is None else np.concatenate([plies.under_patch, plies.under_patch])}
    both = PlyDamage(np.concatenate([plies.compliance, plies.compliance]), band=plies.band, **laws, **station)

    fixed_across = model.fixed[model.fixed % 2 == 1]
    fixed = np.concatenate([fixed_across, 2 * image[fixed_across // 2] + 1, 2 * image[np.asarray(end) // 2]])
    joined = BondModel(whole_nodes, np.concatenate([elements, image[elements][:, IMAGE_CORNERS]]), np.concatenate([model.stiffness, model.stiffness]),
                       np.concatenate([model.under, image[model.under[pairs]]]), np.concatenate([model.over, image[model.over[pairs]]]),
                       np.concatenate([weight, weight[pairs]]), law, fixed, own.T @ model.unit_load + theirs.T @ model.unit_load,
                       plies=both, tied=model.tied, stiffening=stiffening, turn=turn)
    return WholeSlice(model, joined, np.asarray(end), pairs, 0.5 * (own + theirs))
