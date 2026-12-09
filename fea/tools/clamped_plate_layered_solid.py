"""A laminated plate clamped on its four edges as a layered 3D solid in CalculiX, a reference for the stress our shell reads at a held
edge (fea/docs/theory.md, Section 20.5; ADR-0182 amendment 14). It shares no code with the shell: the plate is typed here.

Plate: 200 mm square, IM7/8552 (the engine's library values) [45/0/-45/90]s of 0.25 mm plies, 2 mm, angles from x; clamped on its four
edges (every node of the four edge faces held in x, y and z), 30 kPa on its top face. Twenty-node bricks with reduced integration
(C3D20R), one through each ply, the plies' out-of-plane rule E3 = E2, G13 = G12, G23 = E2 / 3, nu13 = nu23 = 0; NX elements along x,
NY along y, graded toward y = 0 and y = 200 from a first row FIRST deep. Readings along the edge y = 0, in windows two cells wide:
the bending moments across it from the clamped face's reactions, M_yy = -sum F_y z and M_yx = -sum F_x z per the window's width, and
the plate's strength ratio there by Tsai-Hill: the edge is held flat along itself (kappa_x = 0), so the curvatures come from M_yy and
M_yx through D, and M_xx = D11 kappa_x + ... follows; the engine puts that state through the plies. The lowest along the edge is the
number our shell's lowest at the edge is held to.

    uv run python tools/clamped_plate_layered_solid.py --nx 48 --ny 48 --first 0.25    # needs ccx on the path; about a minute, 3 GB

On 2026-12-08 (CalculiX 2.21): lowest along the edge 4.9264 (Tsai-Hill), at 48 by 48 with a first row of 0.25 mm; 32 by 32 with
0.5 mm moved the moments at the edge's middle by 0.02 %. With the plies turned a quarter (--angles -45,90,45,0,0,45,90,-45) it is
6.4656.
"""
from __future__ import annotations

import argparse
import math
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from anisotropy_engine.failure import first_ply_failure
from anisotropy_engine.laminate import Ply, abd_matrices
from anisotropy_engine.library import library_material
from anisotropy_engine.response import Loads

SIDE_MM, PLY_MM, PRESSURE_MPA = 200.0, 0.25, 0.03
CORNERS = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0), (0, 0, 2), (2, 0, 2), (2, 2, 2), (0, 2, 2)]
MIDDLES = [(1, 0, 0), (2, 1, 0), (1, 2, 0), (0, 1, 0), (1, 0, 2), (2, 1, 2), (1, 2, 2), (0, 1, 2), (0, 0, 1), (2, 0, 1), (2, 2, 1),
           (0, 2, 1)]


def graded(rows: int, first: float) -> list[float]:
    """Coordinates across the plate, rows / 2 growing geometrically from `first` at each edge to the middle."""
    half, growth = rows // 2, 1.0
    for _ in range(200):
        total = first * (growth**half - 1) / (growth - 1) if growth != 1 else first * half
        growth *= (SIDE_MM / 2 / total) ** (1 / half)
    steps = np.array([first * growth**k for k in range(half)])
    low = np.concatenate([[0.0], np.cumsum(steps * (SIDE_MM / 2) / steps.sum())])
    return list(low) + [SIDE_MM - v for v in reversed(low[:-1])]


def doubled(v: list[float]) -> list[float]:
    out = []
    for a, b in zip(v, v[1:]):
        out += [a, (a + b) / 2]
    return out + [v[-1]]


def solve(angles: list[float], nx: int, ny: int, first: float, work: Path) -> tuple[np.ndarray, dict[int, np.ndarray], list[float]]:
    lamina = library_material("im7-8552").lamina
    e1, e2, g12, nu12 = lamina.E1 / 1e6, lamina.E2 / 1e6, lamina.G12 / 1e6, lamina.nu12
    xs, ys = list(np.linspace(0.0, SIDE_MM, nx + 1)), graded(ny, first)
    zs = list(np.linspace(-PLY_MM * len(angles) / 2, PLY_MM * len(angles) / 2, len(angles) + 1))
    x, y, z = doubled(xs), doubled(ys), doubled(zs)
    ids: dict[tuple[int, int, int], int] = {}

    def node(i: int, j: int, k: int) -> int:
        return ids.setdefault((i, j, k), len(ids) + 1)

    plies: dict[int, list[list[int]]] = {k: [] for k in range(len(angles))}
    top, number = [], 0
    for i in range(nx):
        for j in range(len(ys) - 1):
            for k in range(len(angles)):
                number += 1
                plies[k].append([number] + [node(2 * i + a, 2 * j + b, 2 * k + c) for a, b, c in CORNERS + MIDDLES])
                if k == len(angles) - 1:
                    top.append(number)
    coords = np.zeros((len(ids) + 1, 3))
    for (i, j, k), n in ids.items():
        coords[n] = (x[i], y[j], z[k])
    held = sorted(n for (i, j, _), n in ids.items() if i in (0, len(x) - 1) or j in (0, len(y) - 1))
    face = sorted(n for (_, j, _), n in ids.items() if j == 0)
    lines = ["*HEADING", "laminated plate clamped on its four edges, a brick through each ply", "*NODE"]
    lines += [f"{n}, {coords[n, 0]:.9g}, {coords[n, 1]:.9g}, {coords[n, 2]:.9g}" for n in range(1, len(ids) + 1)]
    for k, rows in plies.items():
        lines.append(f"*ELEMENT, TYPE=C3D20R, ELSET=P{k}")
        for row in rows:
            lines += [", ".join(str(v) for v in row[:16]) + ",", ", ".join(str(v) for v in row[16:])]
    for name, chosen in (("HELD", held), ("FACE", face)):
        lines.append(f"*NSET, NSET={name}")
        lines += [", ".join(str(v) for v in chosen[s:s + 16]) + "," for s in range(0, len(chosen), 16)]
    lines += ["*MATERIAL, NAME=PLY", "*ELASTIC, TYPE=ENGINEERING CONSTANTS",
              f"{e1:.9g}, {e2:.9g}, {e2:.9g}, {nu12:.9g}, 0., 0., {g12:.9g}, {g12:.9g}", f"{e2 / 3:.9g}, 0.0"]
    for k, angle in enumerate(angles):
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        lines += [f"*ORIENTATION, NAME=O{k}, SYSTEM=RECTANGULAR", f"{c:.12g}, {s:.12g}, 0., {-s:.12g}, {c:.12g}, 0.",
                  f"*SOLID SECTION, ELSET=P{k}, MATERIAL=PLY, ORIENTATION=O{k}"]
    lines += ["*BOUNDARY", "HELD, 1, 3, 0.", "*STEP", "*STATIC", "*DLOAD"] + [f"{e}, P2, {PRESSURE_MPA}" for e in top]
    lines += ["*NODE PRINT, NSET=FACE, TOTALS=NO", "RF", "*END STEP"]
    (work / "plate.inp").write_text("\n".join(lines) + "\n")
    subprocess.run(["ccx", "-i", "plate"], cwd=work, check=True, capture_output=True, env=dict(os.environ, OMP_NUM_THREADS="4"))
    forces = {}
    for row in (work / "plate.dat").read_text().splitlines():
        parts = row.split()
        if len(parts) == 4 and parts[0].isdigit():
            forces[int(parts[0])] = np.array([float(v) for v in parts[1:]])
    return coords, forces, xs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--nx", type=int, default=48)
    parser.add_argument("--ny", type=int, default=48)
    parser.add_argument("--first", type=float, default=0.25, help="the first row's depth at a clamped edge, mm")
    parser.add_argument("--angles", default="45,0,-45,90,90,-45,0,45")
    args = parser.parse_args()
    angles = [float(v) for v in args.angles.split(",")]
    with tempfile.TemporaryDirectory() as folder:
        coords, forces, xs = solve(angles, args.nx, args.ny, args.first, Path(folder))
    plies = [Ply(material=library_material("im7-8552").lamina, angle_deg=a, thickness_m=PLY_MM * 1e-3) for a in angles]
    _, _, d = abd_matrices(plies)
    on = [(n, f) for n, f in forces.items() if abs(coords[n, 1]) < 1e-9]
    lowest = (math.inf, 0.0)
    for c0, c1 in zip(xs[:-2], xs[2:]):  # windows two cells wide, the nodes on their ends counted half
        weight = [0.5 if min(abs(coords[n, 0] - c0), abs(coords[n, 0] - c1)) < 1e-9 else float(c0 < coords[n, 0] < c1) for n, _ in on]
        m_yy = -sum(w * f[1] * coords[n, 2] for w, (n, f) in zip(weight, on)) / (c1 - c0)  # N mm / mm = N
        m_yx = -sum(w * f[0] * coords[n, 2] for w, (n, f) in zip(weight, on)) / (c1 - c0)
        kappa = np.linalg.solve(d[1:, 1:], [m_yy, m_yx])  # kappa_x = 0: the edge is held flat along itself
        ratio = first_ply_failure(plies, Loads(Mx=d[0, 1:] @ kappa, My=m_yy, Mxy=m_yx), "tsai_hill").strength_ratio
        lowest = min(lowest, (ratio, (c0 + c1) / 2))
    print(f"lowest strength ratio along the clamped edge y = 0 (Tsai-Hill): {lowest[0]:.5g} at x {lowest[1]:.4g} mm")


if __name__ == "__main__":
    main()
