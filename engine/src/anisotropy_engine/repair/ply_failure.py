"""The load that brings the first ply of an adherend to its strength, step by step (ADR-0130 amendment 7).

A lap gives an adherend's force per unit width N at every place along it. In a step it holds a stack of plies, which the lap keeps flat, so
the strain is the same through the stack and follows from its extensional stiffness alone:

    e = A^-1 [N, 0, 0]          sigma_k = T(theta_k) Qbar_k e

Every ply's stress is in proportion to N. The least N, pulling or pressing, that brings one ply to its strength by the criterion chosen
is what the step's stack takes, and that ply is the one that fails first there. Over the step's thickness it is a strength along the load
like a plate's (`plate_failure.Strength`), one for each step, so the search for the load that breaks an adherend is the same one.

It is the first ply's failure, where damage begins, not the last load the laminate carries: what the plies left take is not worked. Not
covered besides: bending, the plies' own stresses from the cure, and the stresses between them, which are highest where a ply ends.
SI throughout: m, Pa, N/m.
"""

import math
from dataclasses import dataclass

import numpy as np

from ..failure import check_criterion, scaled_strength_ratios
from ..laminate import Ply, abd_matrices
from ..rotation import stress_transformation, transformed_reduced_stiffness
from .plate_failure import Strength


@dataclass(frozen=True)
class PlyLimit:
    """The force per unit width (N/m, in size) that brings a stack's first ply to its strength in one direction: the ply (from 0, the bottom
    one), its angle, the mode that governs, and its stresses there (Pa: along the fibres, across them, in-plane shear)."""

    force_n_per_m: float
    ply: int
    angle_deg: float
    mode: str
    stress_pa: tuple[float, float, float]


def laminate_modulus(plies: list[Ply]) -> float:
    """A stack's modulus along the load (Pa), held flat: 1 / (h a11), with a = A^-1."""
    extensional, _, _ = abd_matrices(plies)
    return float(1 / (sum(ply.thickness_m for ply in plies) * np.linalg.inv(extensional)[0, 0]))


def ply_stresses(plies: list[Ply], force_n_per_m: float) -> np.ndarray:
    """Each ply's stresses in its own axes (Pa, a row [sigma1, sigma2, tau12] each) under a force per unit width along the load, the stack
    held flat."""
    extensional, _, _ = abd_matrices(plies)
    strain = np.linalg.solve(extensional, np.array([force_n_per_m, 0.0, 0.0]))
    return np.array([stress_transformation(ply.angle_deg) @ (transformed_reduced_stiffness(ply.material, ply.angle_deg) @ strain) for ply in plies])


def ply_limits(plies: list[Ply], criterion: str = "max_stress", f12_star: float | None = None) -> dict[int, PlyLimit]:
    """What a stack takes before its first ply reaches its strength, pulled (1) and pressed (-1). Of plies that reach it together, within
    rounding, the lowest in the stack is named."""
    check_criterion(plies, criterion, f12_star)
    scale = sum(ply.thickness_m for ply in plies) * 1e6  # solved near an ordinary stress, 1 MPa, so nothing is lost to rounding
    out = {}
    for sign in (1, -1):
        stress = ply_stresses(plies, sign * scale)
        ratios, modes = scaled_strength_ratios(criterion, plies[0].material, stress, f12_star)
        k = int(np.flatnonzero(ratios <= ratios.min() * (1 + 1e-9))[0])
        ratio = float(ratios[k])
        if not math.isfinite(ratio):
            raise ValueError("No ply of the stack is stressed by a load along it")
        out[sign] = PlyLimit(ratio * scale, k, plies[k].angle_deg, modes[k], tuple(float(s) * ratio for s in stress[k]))
    return out


def stack_strength(limits: dict[int, PlyLimit], thickness_m: float) -> Strength:
    """A stack's first-ply strengths along the load over its thickness in a step, as the lap's adherend is held against them."""
    return Strength(limits[1].force_n_per_m / thickness_m, limits[-1].force_n_per_m / thickness_m)
