"""Whether a part's loads push any of its walls, and the word said beside an answer that did not check their buckling (ADR-0202
amendment 5).

A static answer, and a part's plies followed to failure, judge the plies alone. A thin wall that is pushed can bend away long before
any ply reaches its strength, so an answer on a pushed wall that found no buckling says so: a strength read alone is an upper bound.

What a wall carries in its own plane is its membrane force per width, N = (Nx, Ny, Nxy), the plies' stresses added up through the
thickness. Its smallest principal value is the hardest push in any direction,

    N_min = (Nx + Ny) / 2 - sqrt(((Nx - Ny) / 2)^2 + Nxy^2),

below zero under a push and under shear, which pushes along one diagonal. Against the wall's own mean force (root of the mean
square over its area), a wall counts as pushed where N_min is a push of more than three tenths of it over more than a twentieth of the
wall, or of more than a tenth of it over more than a third (`PUSHED`). The limits leave out what every pulled part has: a push beside a
hole, up to a hole half as wide as its strip, and the sideways squeeze near a grip. They are limits on a word, not on a
number: no stress, ratio or load changes with them. A wall that only bends carries next to no membrane force, and one whose largest
mean membrane stress is under `BENDS` of its largest ply stress is not counted.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from .part_solve import PartModel, Points, Setup

CHECK = "buckling"  # the check's name, as a buckling solve names its own (`part_modes.buckling_check`)
PUSHED = ((0.3, 0.05), (0.1, 1 / 3))  # a push past this share of the wall's mean force, over more than this share of its area
BENDS = 1e-3
JUDGED = ("static", "progressive")  # the analyses that judge plies alone; a buckling solve finds the factor itself


def membrane_forces(model: PartModel, setup: Setup, points: Points) -> np.ndarray:
    """Each element's mean membrane force (ne, 3) [Nx, Ny, Nxy], N/m, in its region's 0 degree direction: each ply's mean stress over the
    element's points, turned from its fibre axes, times its thickness, added through the plies."""
    ne, most = len(model.region_of), max(len(region.plies) for region in setup.regions)
    counts = np.zeros((ne, most))
    mean = np.zeros((ne, most, 3))
    np.add.at(counts, (points.element, points.ply), 1.0)
    np.add.at(mean, (points.element, points.ply), points.stress_12)
    mean /= np.maximum(counts, 1.0)[:, :, None]
    out = np.zeros((ne, 3))
    for k, region in enumerate(setup.regions):
        mine = model.region_of == k
        for p, ply in enumerate(region.plies):
            c, s = np.cos(np.radians(ply.angle_deg)), np.sin(np.radians(ply.angle_deg))
            s1, s2, t12 = mean[mine, p].T
            out[mine] += ply.thickness_m * np.stack([c * c * s1 + s * s * s2 - 2 * c * s * t12, s * s * s1 + c * c * s2 + 2 * c * s * t12,
                                                     c * s * (s1 - s2) + (c * c - s * s) * t12], axis=1)
    return out


def pressed_walls(model: PartModel, setup: Setup, points: Points) -> list[str]:
    """The walls the loads push (see the module), in the order the mesh holds them."""
    if not len(points.element):
        return []
    thickness = np.array([region.thickness_m for region in setup.regions])[model.region_of]
    largest = np.zeros(len(model.region_of))
    np.maximum.at(largest, points.element, np.abs(points.stress_12).max(axis=1))
    return pressed(membrane_forces(model, setup, points), model.mesh.nodes[model.mesh.elements[:, :4]], largest * thickness, model.wall_of)


def pressed(N: np.ndarray, corners: np.ndarray, bends: np.ndarray, wall_of: np.ndarray) -> list[str]:
    """The walls that membrane forces N (ne, 3), N/m, push: `corners` (ne, 4, 3) each element's, `bends` (ne,) its largest ply stress
    times its thickness, N/m, and `wall_of` (ne,) its wall's name."""
    area = 0.5 * np.linalg.norm(np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1]), axis=1)
    half, radius = (N[:, 0] + N[:, 1]) / 2, np.hypot((N[:, 0] - N[:, 1]) / 2, N[:, 2])
    lowest, size = half - radius, np.abs(half) + radius
    out = []
    for wall in dict.fromkeys(str(w) for w in wall_of):
        mine = wall_of == wall
        whole = float(area[mine].sum())
        mean = float(np.sqrt((area[mine] * size[mine] ** 2).sum() / whole))
        if mean <= BENDS * float(bends[mine].max()):
            continue
        if any(float(area[mine][lowest[mine] < -push * mean].sum()) > share * whole for push, share in PUSHED):
            out.append(wall)
    return out


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def not_checked(walls: list[str], analysis: str) -> dict:
    """The check an answer on pushed walls carries where its buckling was not found: not run, the walls, and why it matters."""
    named = _and(walls) if len(walls) <= 6 else f"{len(walls)} walls"
    first = "before its plies fail" if analysis == "progressive" else "before these loads are reached"
    return {"name": CHECK, "passed": False, "run": False, "walls": walls,
            "says": f"{named} {'is' if len(walls) == 1 else 'are'} pushed by the loads, and whether the part buckles {first} was not "
                    "checked: a thin part can buckle at far less than this answer, so ask for the load it buckles at"}


def said_beside(answer: dict, model: PartModel, setup: Setup, points: Points) -> None:
    """The answer with that check on it, where its setup asks for an analysis that judges plies alone and its loads push a wall."""
    if setup.analysis in JUDGED and (walls := pressed_walls(model, setup, points)):
        answer["checks"].append(not_checked(walls, setup.analysis))


def said_of_cases(answer: dict, cases: list[dict]) -> None:
    """The governing case's answer with the check of every load case: a wall pushed in any one of them (`cases`, their answers) is named,
    since the answer stands for them all."""
    pushed = [c for case in cases for c in case["checks"] if c.get("name") == CHECK and c.get("run") is False]
    if not pushed:
        return
    walls = list(dict.fromkeys(wall for c in pushed for wall in c["walls"]))
    answer["checks"] = [c for c in answer["checks"] if c.get("name") != CHECK] + [not_checked(walls, "static")]
