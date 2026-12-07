"""The three-point bending coupon of `checks/three-point-im7-8552/` as a layered 3D solid in CalculiX, a reference for its shell
record that resolves each ply (ADR-0053 amendment 3). It shares no code with the package: the coupon is typed here from the spec, and
`check_spec` refuses to run if the spec has changed.

Coupon: 13 mm wide (x), 60 mm long (y), IM7/8552 [45/0/-45/90]s with the angles from the length axis (+y), plies of 0.0072 in;
E1 162095.74, E2 = E3 8963.18, nu12 0.316, nu13 = nu23 = 0 (the spec's plane-stress statement, as in the CalculiX record), G12 = G13
4688.43, G23 3000 MPa. Twenty-node bricks (C3D20, full integration), m through each ply. Supports: w = 0 on every node of the lines
y = 6 and y = 54 through the whole thickness, so the section rotates but is not indented; the nose: w = -1 mm on every node of y = 30.
In-plane pins: u = v = 0 at (6.5, 6, 0) and u = 0 at (6.5, 54, 0), as the shell's. Readings at the record's places: the nose's total
force, w at (6.5, 18, 0) (node 67), and each ply's stresses and strains (in the ply's axes, the strains' shear as engineering shear) on
both faces at (5.4167, 17), the centroid of element 51: the mean of the four bricks meeting there, each from its 27 integration points
by its own quadratic interpolation, extrapolated to the brick's faces.

    uv run python tools/three_point_layered_solid.py --nx 24 --ny 120 --m 1     # needs ccx on the path; about a minute

On 2026-12-04 (CalculiX 2.21): 24 by 120 bricks, one a ply, against 12 by 60, four a ply, moved no recorded value by more than 0.4 %.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np

G3 = np.array([-math.sqrt(0.6), 0.0, math.sqrt(0.6)])
E1, E2, NU12, G12, G13, G23 = 162095.743962388, 8963.18448111887, 0.316, 4688.4349593544855, 4688.43, 3000.0
T = 0.0072 * 25.4
ANGLES = [45, 0, -45, 90, 90, -45, 0, 45]  # from the length axis +y, bottom first
W, L = 13.0, 60.0


SPEC = Path(__file__).resolve().parents[1] / "checks" / "three-point-im7-8552" / "three-point-im7-8552.toml"


def check_spec() -> None:
    """The spec still states the coupon typed here."""
    import tomllib

    spec = tomllib.loads(SPEC.read_text(encoding="utf-8"))
    g, layup, t = spec["geometry"], spec["layup"], spec["material"]["transverse"]
    stated = (g["width"], g["length"], g["span"], g["overhang"], layup["angles"], layup["symmetric"], layup["angles_from"], t["G13"], t["G23"])
    assert stated == (W, L, 48.0, 6.0, ANGLES[:4], True, "length", G13, G23), f"the spec {SPEC.name} has changed: {stated}"


def lagrange3(xi):
    out = np.ones(3)
    for i in range(3):
        for j in range(3):
            if i != j:
                out[i] *= (xi - G3[j]) / (G3[i] - G3[j])
    return out


def fibre_from_x(a):
    """A ply's fibre angle from +x: the length axis +y is local 1 and local 2 is -x, so +a from local 1 is 90 + a from +x."""
    return math.radians(90.0 + a)


def build(nx, ny, m):
    nz = m * len(ANGLES)
    xs, ys = np.linspace(0, W, 2 * nx + 1), np.linspace(0, L, 2 * ny + 1)
    zs = np.linspace(-len(ANGLES) * T / 2, len(ANGLES) * T / 2, 2 * nz + 1)
    ids, coords = {}, []
    for k in range(2 * nz + 1):
        for j in range(2 * ny + 1):
            for i in range(2 * nx + 1):
                if (i % 2) + (j % 2) + (k % 2) <= 1:
                    ids[(i, j, k)] = len(coords) + 1
                    coords.append((xs[i], ys[j], zs[k]))
    loc = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0), (0, 0, 2), (2, 0, 2), (2, 2, 2), (0, 2, 2),
           (1, 0, 0), (2, 1, 0), (1, 2, 0), (0, 1, 0), (1, 0, 2), (2, 1, 2), (1, 2, 2), (0, 1, 2),
           (0, 0, 1), (2, 0, 1), (2, 2, 1), (0, 2, 1)]
    elems, eply, eidx = [], [], {}
    for ez in range(nz):
        for ey in range(ny):
            for ex in range(nx):
                eidx[(ex, ey, ez)] = len(elems)
                elems.append([ids[(2 * ex + a, 2 * ey + b, 2 * ez + c)] for a, b, c in loc])
                eply.append(ez // m)
    return dict(nx=nx, ny=ny, m=m, nz=nz, xs=xs, ys=ys, zs=zs, ids=ids, coords=coords, elems=elems, eply=eply, eidx=eidx)


def near(v, grid):
    i = int(np.argmin(np.abs(grid - v)))
    assert abs(grid[i] - v) < 1e-9, (v, grid[i])
    return i


def write(model, path, probe_elems):
    Lines = ["*HEADING", "three-point coupon as a layered 3D solid", "*NODE"]
    Lines += [f"{i},{x:.14g},{y:.14g},{z:.14g}" for i, (x, y, z) in enumerate(model["coords"], 1)]
    for p in range(len(ANGLES)):
        Lines.append(f"*ELEMENT,TYPE=C3D20,ELSET=PLY{p + 1}")
        for e, q in enumerate(model["eply"]):
            if q == p:
                c = model["elems"][e]
                Lines.append(f"{e + 1}," + ",".join(map(str, c[:15])) + ",")
                Lines.append(",".join(map(str, c[15:])))
    Lines += ["*MATERIAL,NAME=IM7", "*ELASTIC,TYPE=ENGINEERING CONSTANTS",
              f"{E1!r},{E2!r},{E2!r},{NU12},0.,0.,{G12!r},{G13!r},", f"{G23!r},0."]
    for p, a in enumerate(ANGLES):
        th = fibre_from_x(a)
        c, s = math.cos(th), math.sin(th)
        Lines += [f"*ORIENTATION,NAME=O{p + 1},SYSTEM=RECTANGULAR", f"{c:.15g},{s:.15g},0.,{-s:.15g},{c:.15g},0.",
                  f"*SOLID SECTION,ELSET=PLY{p + 1},MATERIAL=IM7,ORIENTATION=O{p + 1}"]
    tol = 1e-9
    sets = {"SUPL": [i for i, (x, y, z) in enumerate(model["coords"], 1) if abs(y - 6) < tol],
            "SUPR": [i for i, (x, y, z) in enumerate(model["coords"], 1) if abs(y - 54) < tol],
            "NOSE": [i for i, (x, y, z) in enumerate(model["coords"], 1) if abs(y - 30) < tol]}
    pinl = model["ids"][(near(6.5, model["xs"]), near(6.0, model["ys"]), model["nz"])]
    pinr = model["ids"][(near(6.5, model["xs"]), near(54.0, model["ys"]), model["nz"])]
    quarter = model["ids"][(near(6.5, model["xs"]), near(18.0, model["ys"]), model["nz"])]
    for name, nodes in sets.items():
        Lines.append(f"*NSET,NSET={name}")
        Lines += [",".join(map(str, nodes[i:i + 12])) for i in range(0, len(nodes), 12)]
    Lines += ["*NSET,NSET=QUARTER", str(quarter), "*ELSET,ELSET=PROBE"]
    Lines += [",".join(str(e + 1) for e in probe_elems[i:i + 12]) for i in range(0, len(probe_elems), 12)]
    Lines += ["*BOUNDARY", "SUPL,3,3,0.", "SUPR,3,3,0.", f"{pinl},1,2,0.", f"{pinr},1,1,0.",
              "*STEP", "*STATIC", "*BOUNDARY", "NOSE,3,3,-1.",
              "*NODE PRINT,NSET=QUARTER", "U", "*NODE PRINT,NSET=NOSE,TOTALS=ONLY", "RF", "*NODE PRINT,NSET=SUPL,TOTALS=ONLY", "RF",
              "*EL PRINT,ELSET=PROBE,GLOBAL=YES", "S", "*EL PRINT,ELSET=PROBE,GLOBAL=YES", "E", "*END STEP"]
    path.write_text("\n".join(Lines) + "\n")
    return quarter


def read_dat(path):
    U, S, E, totals = {}, {}, {}, {}
    mode, current = None, None
    lines = path.read_text().splitlines()
    for line in lines:
        low = line.lower()
        starts = {"displacements": "U", "stresses": "S", "strains": "E"}
        hit = next((word for word in starts if word in low), None)
        if hit:
            mode = starts[hit]
            continue
        if "total force" in low:
            mode, current = "T", line.split("set")[1].split()[0]
            continue
        if "forces" in low:
            mode = "F"
            continue
        parts = line.split()
        if not parts:
            continue
        try:
            if mode == "U" and len(parts) == 4:
                U[int(parts[0])] = tuple(map(float, parts[1:]))
            elif mode in ("S", "E") and len(parts) >= 8:
                (S if mode == "S" else E)[(int(parts[0]), int(parts[1]))] = tuple(map(float, parts[2:8]))
            elif mode == "T" and len(parts) == 3:
                totals[current] = tuple(map(float, parts))
        except ValueError:
            pass
    return U, S, E, totals


def at_point(S, e, xi, eta, zeta):
    lx, ly, lz = lagrange3(xi), lagrange3(eta), lagrange3(zeta)
    v = np.zeros(6)
    for iz in range(3):
        for iy in range(3):
            for ix in range(3):
                v += lx[ix] * ly[iy] * lz[iz] * np.array(S[(e + 1, 1 + ix + 3 * iy + 9 * iz)])
    return v


def to_ply(v, a):
    """Global (xx, yy, zz, xy, xz, yz) to the ply's (11, 22, 12)."""
    th = fibre_from_x(a)
    c, s = math.cos(th), math.sin(th)
    sxx, syy, _, sxy, _, _ = v
    return [sxx * c * c + syy * s * s + 2 * sxy * c * s, sxx * s * s + syy * c * c - 2 * sxy * c * s, (syy - sxx) * c * s + sxy * (c * c - s * s)]


def strain_to_ply(v, a):
    """Global strains (xx, yy, zz, xy, xz, yz; CalculiX prints the tensor shear) to the ply's (eps_1, eps_2, gamma_12)."""
    th = fibre_from_x(a)
    c, s = math.cos(th), math.sin(th)
    exx, eyy, _, exy, _, _ = v
    return [exx * c * c + eyy * s * s + 2 * exy * c * s, exx * s * s + eyy * c * c - 2 * exy * c * s, 2 * ((eyy - exx) * c * s + exy * (c * c - s * s))]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--nx", type=int, default=12)
    ap.add_argument("--ny", type=int, default=60)
    ap.add_argument("--m", type=int, default=2)
    ap.add_argument("--work", default=str(Path(tempfile.gettempdir()) / "three-point-layered-solid"))
    a = ap.parse_args(argv)
    check_spec()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    model = build(a.nx, a.ny, a.m)
    ix, iy = near(5.0 + 5.0 / 12.0, model["xs"]), near(17.0, model["ys"])
    assert ix % 2 == 0 and iy % 2 == 0, "the probe point must be a brick corner"
    ex, ey = ix // 2, iy // 2
    four = [(ex - 1, ey - 1, 1, 1), (ex, ey - 1, -1, 1), (ex - 1, ey, 1, -1), (ex, ey, -1, -1)]
    probe = sorted(model["eidx"][(qx, qy, ez)] for qx, qy, _, _ in four for ez in range(model["nz"]))
    job = f"c3pb_nx{a.nx}_ny{a.ny}_m{a.m}"
    write(model, work / f"{job}.inp", probe)
    env = dict(os.environ, OMP_NUM_THREADS="4")
    subprocess.run(["ccx", "-i", job], cwd=work, check=True, stdout=subprocess.DEVNULL, env=env)
    U, S, E, totals = read_dat(work / f"{job}.dat")
    quarter = model["ids"][(near(6.5, model["xs"]), near(18.0, model["ys"]), model["nz"])]
    faces, strains = {}, {}
    for p, ang in enumerate(ANGLES):
        for face, ez, zeta in (("bottom", p * a.m, -1.0), ("top", (p + 1) * a.m - 1, 1.0)):
            vals = [to_ply(at_point(S, model["eidx"][(qx, qy, ez)], xi, eta, zeta), ang) for qx, qy, xi, eta in four]
            faces[f"{p + 1}:{face}"] = [float(np.mean([v[k] for v in vals])) for k in range(3)]
            faces[f"{p + 1}:{face}:spread"] = [float(np.ptp([v[k] for v in vals])) for k in range(3)]
            evals = [strain_to_ply(at_point(E, model["eidx"][(qx, qy, ez)], xi, eta, zeta), ang) for qx, qy, xi, eta in four]
            strains[f"{p + 1}:{face}"] = [float(np.mean([v[k] for v in evals])) for k in range(3)]
    out = dict(nx=a.nx, ny=a.ny, m=a.m, elements=len(model["elems"]), nodes=len(model["coords"]), nose_force=totals["NOSE"][2],
               support_left=totals["SUPL"][2], w_quarter=U[quarter][2], ply_stress_local_51=faces, ply_strain_local_51=strains)
    (work / f"{job}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if not k.startswith("ply_")}))
    for k in ("1:bottom", "1:top", "2:bottom", "4:bottom", "8:top"):
        print(k, [round(v, 4) for v in faces[k]])
    return out


if __name__ == "__main__":
    main()
