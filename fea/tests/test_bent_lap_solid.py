"""The engine's bending and peel of a single lap (ADR-0184 amendment 46) against the same joint solved in CalculiX, followed as it turns:
shells tied through adhesive bricks (ADR-0194), their ends far enough away for the adherends to come back to the line of the load."""

import numpy as np
import pytest

from anisotropy_engine.repair.bent_lap import BentLap, bent_states, even_sheet
from anisotropy_engine.repair.step_lap import Adhesive as Film
from anisotropy_fea.calculix import ENV_VARIABLE, find_ccx
from anisotropy_fea.lap_joint import Adherend, Adhesive, LapJoint, solve_joint
from anisotropy_fea.write_calculix import LargeDisplacement

pytestmark = pytest.mark.skipif(find_ccx() is None, reason=f"CalculiX not found: set {ENV_VARIABLE} or put ccx on PATH (docs/installation-fea-tools.md)")


@pytest.mark.parametrize(("thin", "deep", "far", "load", "peel_within"), [(3e-3, 2e-3, 0.090, 200e3, 0.12), (1.5e-3, 6e-3, 0.060, 60e3, 0.12)], ids=["far ends", "near ends"])
def test_the_peel_and_the_shear_along_an_unequal_lap_are_the_solved_joints(tmp_path, thin, deep, far, load, peel_within):
    """3 mm on 2 mm, and 1.5 mm on 6 mm that run on for 60 mm only; 70 GPa, 30 mm of lap; no Poisson's ratio, so that the shells bend as beams do. Compared at mid-thickness from two
    bondline thicknesses off the square ends, where the solved values grow with the mesh, in parts of the largest value of each."""
    lap, thick, tensile, nu = 0.030, 0.3e-3, 2160e6, 0.35
    solved = solve_joint(LapJoint(lower=Adherend(length_m=far + lap, modulus=70e9, poisson=0.0, thickness_m=thin),
                                  upper=Adherend(length_m=far + lap, modulus=70e9, poisson=0.0, thickness_m=deep),
                                  adhesive=Adhesive(modulus=tensile, poisson=nu, thickness_m=thick), width_m=1.5e-3, overlap_m=lap, load_per_width=load,
                                  element_size_m=0.75e-3, held="pinned", loaded="guided", large=LargeDisplacement()), tmp_path)
    own = bent_states(BentLap(even_sheet(thin, 70e9), even_sheet(deep, 70e9), Film(tensile / (2 * (1 + nu)), thick), tensile, lap, free_m=(far, far)), load)
    row = next(a for a in solved.along if a.height == "middle")
    x = np.array(row.x_m)
    inside = (x >= 2 * thick) & (x <= lap - 2 * thick)
    for values, mine, most, within in ((row.peel_bond, own.peel_pa[0], own.largest_peel_pa()[0], peel_within), (row.shear_bond, own.shear_pa[0], own.largest_shear_pa()[0], 0.04)):
        apart = np.abs(np.array(values) - np.interp(x, own.x, mine))[inside] / most
        assert apart.max() < within
