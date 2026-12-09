"""A bonded single-lap joint solved in CalculiX (ADR-0194, theory Section 23): the mesh ties every adhesive node to a face node, the
deck holds what the joint states, a joint that cannot be built is refused, and, solved, the tied shells give what the same joint
meshed in bricks throughout gives, the held end and the bond carry the load, and under a ten-thousandth of its load a followed
solve is the linear one."""

import math
from dataclasses import replace

import numpy as np
import pytest

from anisotropy_fea.calculix import ENV_VARIABLE, find_ccx, run_calculix
from anisotropy_fea.frd import read_frd
from anisotropy_fea.lap_joint import (Adherend, Adhesive, LapJoint, LapJointError, build_mesh, joint_from_dict, solve_joint,
                                      write_deck)
from anisotropy_fea.write_calculix import LargeDisplacement

needs_ccx = pytest.mark.skipif(find_ccx() is None, reason=f"CalculiX not found: set {ENV_VARIABLE} or put ccx on PATH (docs/installation-fea-tools.md)")

# Test values only: an aluminium joint and a made-up woven ply (in table()), not any source's numbers.
METAL = Adherend(length_m=0.05, modulus=70e9, poisson=0.33, thickness_m=2e-3)
GLUE = Adhesive(modulus=3e9, poisson=0.35, thickness_m=0.3e-3, layers=2)


def metal_joint(**changes) -> LapJoint:
    joint = LapJoint(lower=METAL, upper=METAL, adhesive=GLUE, width_m=0.01, overlap_m=0.02, load_per_width=50e3, element_size_m=2e-3)
    return replace(joint, **changes)


def table(**changes) -> dict:
    data = {"units": "mm-MPa", "materials": {"woven": {"e1": 60000, "e2": 58000, "e3": 9000, "nu12": 0.05, "nu13": 0.3, "nu23": 0.3,
                                                         "g12": 4000, "g13": 3000, "g23": 3000}},
            "lower": {"length": 60, "plies": [{"thickness": 0.25, "angle": a, "material": "woven"} for a in (0, 45, -45, 0)]},
            "upper": {"length": 40, "modulus": 70000, "poisson": 0.33, "thickness": 1.6},
            "adhesive": {"modulus": 3000, "poisson": 0.35, "thickness": 0.3},
            "width": 10, "overlap": 15, "load_per_width": 40, "element_size": 2.5}
    data.update(changes)
    return data


# --- the mesh and the deck --------------------------------------------------------------------------------------------


def test_every_adhesive_face_node_sits_on_a_node_of_the_shell_face_it_is_tied_to():
    joint = joint_from_dict(table())
    mesh = build_mesh(joint)
    tl, ta, tu = 1.0, 0.3, 1.6
    shells = {"lower": {n for e in mesh.lower for n in e}, "upper": {n for e in mesh.upper for n in e}}
    assert {round(mesh.nodes[n][2], 9) for n in shells["lower"]} == {tl / 2}
    assert {round(mesh.nodes[n][2], 9) for n in shells["upper"]} == {round(tl + ta + tu / 2, 9)}
    for face, shell in ((mesh.adhesive_bottom, "lower"), (mesh.adhesive_top, "upper")):
        plan = {(round(mesh.nodes[n][0], 6), round(mesh.nodes[n][1], 6)) for n in face}
        on_shell = {(round(mesh.nodes[n][0], 6), round(mesh.nodes[n][1], 6)) for n in shells[shell] if -1e-9 <= mesh.nodes[n][0] <= 15 + 1e-9}
        assert plan == on_shell  # the overlap's plan mesh is the shell's own: every tied node is a face node
    assert mesh.levels[0] == pytest.approx(tl) and mesh.levels[-1] == pytest.approx(tl + ta) and len(mesh.levels) == 2 * 2 + 1
    tied = len(mesh.lower_overlap)
    assert tied == len(mesh.upper_overlap) == len(mesh.adhesive) // joint.adhesive.layers == 6 * 4  # 15 mm in 2.5 mm, 10 mm in 2.5 mm


def test_the_load_is_spread_as_a_quadratic_edge_spreads_it_and_adds_up_to_the_force():
    joint = metal_joint(width_m=0.0125, element_size_m=2.5e-3)
    mesh = build_mesh(joint)
    assert sum(mesh.loaded.values()) == pytest.approx(1.0, abs=1e-12)
    shares = sorted(mesh.loaded.items(), key=lambda item: mesh.nodes[item[0]][1])
    assert [round(s * 5 * 6, 9) for _, s in shares] == [1, 4, 2, 4, 2, 4, 2, 4, 2, 4, 1]  # 1/6, 2/3, 1/6 of each of five elements
    deck = write_deck(joint, mesh)
    loads = [float(line.split(",")[2]) for line in deck.split("*CLOAD\n")[1].split("\n*")[0].splitlines()]
    assert sum(loads) == pytest.approx(50e3 * 1e-3 * 12.5)
    assert all(abs(mesh.nodes[n][0] - 50.0) < 1e-9 for n in mesh.loaded) and abs(mesh.nodes[mesh.loaded_middle][1] - 6.25) < 1e-9


def test_the_deck_states_the_layup_bottom_first_the_ties_the_ends_and_the_step():
    deck = write_deck(joint_from_dict(table(held="pinned", loaded="guided", large=True)))
    rows = deck.split("*SHELL SECTION, ELSET=LOWER, COMPOSITE\n")[1].splitlines()[:4]
    assert rows == ["0.25, , woven, OR0", "0.25, , woven, OR45", "0.25, , woven, ORM45", "0.25, , woven, OR0"]
    assert "*ORIENTATION, NAME=OR45\n0.7071067812, 0.7071067812, 0., -0.7071067812, 0.7071067812, 0.\n" in deck
    assert "*SHELL SECTION, ELSET=UPPER, MATERIAL=UPPER-MAT\n1.6\n" in deck and "*ELASTIC\n70000, 0.33\n" in deck
    assert "*ELASTIC, TYPE=ENGINEERING CONSTANTS\n60000, 58000, 9000, 0.05, 0.3, 0.3, 4000, 3000\n3000, 0.\n" in deck
    assert "*TIE, NAME=BOND-LOWER, POSITION TOLERANCE=0.003\nADHESIVE-BOTTOM-NODES, LOWER-TOP\n" in deck
    assert "*TIE, NAME=BOND-UPPER, POSITION TOLERANCE=0.003\nADHESIVE-TOP-NODES, UPPER-BOTTOM\n" in deck
    assert "*BOUNDARY\nHELD, 1, 3\nLOADED, 3, 3\n*STEP, NLGEOM, INC=200\n*STATIC\n0.1, 1.\n" in deck
    assert "RF\n*END STEP\n*STEP, NLGEOM, INC=2\n*STATIC\n1., 1.\n*NODE FILE\nU\n*EL FILE\nS\n*END STEP\n" in deck  # the file written once
    clamped = write_deck(joint_from_dict(table()))
    assert "*BOUNDARY\nHELD, 1, 6\n*STEP\n*STATIC\n" in clamped and "NLGEOM" not in clamped and "LOADED, 3, 3" not in clamped


@pytest.mark.parametrize("change, words", [
    ({"held": "pinned"}, "can turn as a whole"),
    ({"held": "welded"}, "held end is one of"),
    ({"overlap": 70}, "overlap cannot be longer"),
    ({"adhesive": {"modulus": 3000, "poisson": 0.35, "thickness": 0.3, "layers": 0}}, "1 to 8 bricks"),
    ({"upper": {"length": 40, "modulus": 70000, "poisson": 0.33}}, "needs plies, or a modulus"),
    ({"upper": {"length": 40, "modulus": 70000, "poisson": 0.33, "thickness": 1.6, "plies": [{"thickness": 0.2, "angle": 0, "material": "woven"}]}},
     "both plies and a modulus"),
    ({"lower": {"length": 60, "plies": [{"thickness": 0.25, "angle": 0, "material": "carbon"}]}}, "which [materials] does not state"),
    ({"units": "inch"}, "units is one of"),
    ({"bolts": 2}, "does not read: bolts"),
    ({"element_size": 0.1}, "the most solved here"),
    ({"large": "yes"}, "large is true or false"),
])
def test_a_joint_that_cannot_be_built_is_refused_in_words(change, words):
    with pytest.raises(LapJointError, match=words.replace("[", r"\[").replace("]", r"\]")):
        joint = joint_from_dict(table(**change))
        build_mesh(joint)


def test_a_missing_value_is_refused_by_name():
    data = table()
    del data["width"]
    with pytest.raises(LapJointError, match="missing: width"):
        joint_from_dict(data)


# --- solved -----------------------------------------------------------------------------------------------------------


def solid_twin_deck(joint: LapJoint, per_adherend: int = 4) -> tuple[str, int]:
    """The same isotropic joint with each adherend meshed as `per_adherend` twenty-node bricks through its thickness, sharing the
    adhesive's face nodes; the held end's face held in x, y and z, the load spread over the loaded end's face. Test-only: the
    reference the tied shells are held to."""
    mesh = build_mesh(joint)
    tl, ta, tu = (joint.lower.thickness * 1e3, joint.adhesive.thickness_m * 1e3, joint.upper.thickness * 1e3)
    nodes: dict[tuple, int] = {}

    def node(x, y, z):
        key = (round(x, 9), round(y, 9), round(z, 9))
        return nodes.setdefault(key, len(nodes) + 1)

    def bricks(xs, ys, zs):
        out = []
        for i in range(len(xs) - 1):
            for j in range(len(ys) - 1):
                for k in range(len(zs) - 1):
                    x0, x1, y0, y1, z0, z1 = xs[i], xs[i + 1], ys[j], ys[j + 1], zs[k], zs[k + 1]
                    xm, ym, zm = (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2
                    out.append([node(*p) for p in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1),
                                                   (x0, y1, z1), (xm, y0, z0), (x1, ym, z0), (xm, y1, z0), (x0, ym, z0), (xm, y0, z1), (x1, ym, z1),
                                                   (xm, y1, z1), (x0, ym, z1), (x0, y0, zm), (x1, y0, zm), (x1, y1, zm), (x0, y1, zm))])
        return out

    def plan(elements):
        xs = sorted({round(mesh.nodes[e[0]][0], 9) for e in elements} | {round(mesh.nodes[e[1]][0], 9) for e in elements})
        return xs

    ys = sorted({round(mesh.nodes[e[0]][1], 9) for e in mesh.lower} | {round(mesh.nodes[e[2]][1], 9) for e in mesh.lower})
    lower = bricks(plan(mesh.lower), ys, list(np.linspace(0, tl, per_adherend + 1)))
    upper = bricks(plan(mesh.upper), ys, list(np.linspace(tl + ta, tl + ta + tu, per_adherend + 1)))
    adhesive = bricks(plan(mesh.adhesive), ys, list(mesh.levels[::2]))
    out = ["*NODE"] + [f"{n}, {x}, {y}, {z}" for (x, y, z), n in sorted(nodes.items(), key=lambda kv: kv[1])]
    number = 0
    for name, elements in (("LOWER", lower), ("UPPER", upper), ("ADHESIVE", adhesive)):
        out.append(f"*ELEMENT, TYPE=C3D20, ELSET={name}")
        for e in elements:
            number += 1
            out += [", ".join(map(str, [number] + e[:15])) + ",", ", ".join(map(str, e[15:]))]
    first = number - len(adhesive) + 1
    x_held = min(k[0] for k in nodes)
    out += ["*NSET, NSET=HELD"] + [str(n) for k, n in nodes.items() if abs(k[0] - x_held) < 1e-9]
    out += ["*MATERIAL, NAME=METAL", "*ELASTIC", f"{joint.lower.modulus / 1e6}, {joint.lower.poisson}",
            "*MATERIAL, NAME=GLUE", "*ELASTIC", f"{joint.adhesive.modulus / 1e6}, {joint.adhesive.poisson}",
            "*SOLID SECTION, ELSET=LOWER, MATERIAL=METAL", "*SOLID SECTION, ELSET=UPPER, MATERIAL=METAL", "*SOLID SECTION, ELSET=ADHESIVE, MATERIAL=GLUE",
            "*BOUNDARY", "HELD, 1, 3", "*STEP", "*STATIC", "*CLOAD"]
    x_load = max(k[0] for k in nodes)
    q = joint.load_per_width * 1e-3
    zs = list(np.linspace(tl + ta, tl + ta + tu, per_adherend + 1))
    forces: dict[int, float] = {}
    for j in range(len(ys) - 1):
        for k in range(per_adherend):
            y0, y1, z0, z1 = ys[j], ys[j + 1], zs[k], zs[k + 1]
            p = q / tu * (y1 - y0) * (z1 - z0)
            for y, z, w in ((y0, z0, -1 / 12), (y1, z0, -1 / 12), (y1, z1, -1 / 12), (y0, z1, -1 / 12), ((y0 + y1) / 2, z0, 1 / 3), (y1, (z0 + z1) / 2, 1 / 3),
                            ((y0 + y1) / 2, z1, 1 / 3), (y0, (z0 + z1) / 2, 1 / 3)):
                n = nodes[(round(x_load, 9), round(y, 9), round(z, 9))]
                forces[n] = forces.get(n, 0.0) + p * w
    out += [f"{n}, 1, {f}" for n, f in forces.items()]
    tip = nodes[(round(x_load, 9), round(mesh.nodes[mesh.loaded_middle][1], 9), round(tl + ta + tu / 2, 9))]
    out += ["*NSET, NSET=TIP", str(tip), "*NODE PRINT, NSET=TIP", "U", "*NODE FILE", "U", "*EL FILE", "S", "*END STEP"]
    return "\n".join(out) + "\n", first


@needs_ccx
def test_the_tied_shells_give_what_the_joint_meshed_in_bricks_throughout_gives(tmp_path):
    joint = metal_joint()
    shells = solve_joint(joint, tmp_path / "shells")
    deck, _ = solid_twin_deck(joint)
    (tmp_path / "bricks").mkdir()
    (tmp_path / "bricks" / "twin.inp").write_text(deck)
    run = run_calculix(tmp_path / "bricks" / "twin.inp")
    assert run.returncode == 0, run.stdout[-500:]
    after = run.dat_text.split("displacements (vx,vy,vz) for set TIP")[1].splitlines()[1:]
    tip = [float(v) for v in next(line for line in after if line.strip()).split()[1:4]]
    assert shells.loaded_end[-1][2] * 1e3 == pytest.approx(tip[2], rel=0.01)  # the end's movement out of the plane, from the offset's bending
    assert shells.loaded_end[-1][0] * 1e3 == pytest.approx(tip[0], rel=0.01)
    frd = read_frd(run.frd_path)
    mesh = build_mesh(joint)
    by_place = {(round(p[0], 6), round(p[1], 6), round(p[2], 6)): n for n, p in frd.nodes.items()}
    # Mid-thickness only: in the brick model the adhesive's face nodes are shared with the adherends' bricks, so CalculiX's nodal
    # average there mixes the two materials' stresses; at mid-thickness every brick is adhesive, as in the tied model.
    row = next(r for r in shells.along if r.height == "middle")
    y, z = row.y_m * 1e3, mesh.levels[len(mesh.levels) // 2]
    twin = [frd.stress[by_place[(round(x * 1e3, 6), round(y, 6), round(z, 6))]] for x in row.x_m]
    for ours, theirs in ((np.array(row.peel), np.array([s[2] for s in twin]) * 1e6), (np.array(row.shear), np.array([s[5] for s in twin]) * 1e6)):
        scale = np.abs(theirs).max()
        assert np.abs(ours - theirs).max() < 0.03 * scale  # every station, both ends included, within 3 % of the largest
        assert np.sqrt(np.mean((ours - theirs) ** 2)) < 0.01 * scale


@needs_ccx
def test_the_held_end_and_the_bond_carry_the_load(tmp_path):
    joint = metal_joint(width_m=0.02)
    result = solve_joint(joint, tmp_path)
    assert result.reaction[0] == pytest.approx(-result.load * 1.0, rel=1e-6)
    assert abs(result.reaction[2]) < 1e-6 * result.load
    assert result.carried[0] == pytest.approx(result.load, rel=0.02) and result.carried[1] == pytest.approx(result.load, rel=0.02)
    middle = next(a for a in result.along if a.height == "middle")
    peel = np.array(middle.peel)
    assert peel[0] > 0 and peel[-1] > 0 and peel[len(peel) // 2] < peel[0] / 5  # pulled apart at both ends, far less inside


@needs_ccx
def test_under_a_ten_thousandth_of_its_load_a_followed_solve_is_the_linear_one(tmp_path):
    small = metal_joint(load_per_width=5.0)
    linear = solve_joint(small, tmp_path / "linear")
    followed = solve_joint(replace(small, large=LargeDisplacement()), tmp_path / "followed")
    assert followed.loaded_end[-1][2] == pytest.approx(linear.loaded_end[-1][2], rel=2e-3)
    a, b = (next(r for r in res.along if r.height == "middle") for res in (linear, followed))
    assert np.max(np.abs(np.array(a.shear) - np.array(b.shear))) < 2e-3 * np.max(np.abs(a.shear))
    full = solve_joint(replace(small, load_per_width=50e3, large=LargeDisplacement()), tmp_path / "full")
    stiff = solve_joint(replace(small, load_per_width=50e3), tmp_path / "full-linear")
    assert abs(full.loaded_end[-1][2]) < abs(stiff.loaded_end[-1][2])  # the joint turns toward the load's line: less bending than linear says
    assert full.peak("peel")[0] < stiff.peak("peel")[0]
    assert math.isclose(full.load_fractions[-1], 1.0) and len(full.load_fractions) > 1


@needs_ccx
def test_the_command_solves_a_table_and_writes_the_answer_in_millimetres_and_megapascals(tmp_path, capsys):
    import json

    from anisotropy_fea.lap_joint import main

    (tmp_path / "joint.toml").write_text('''units = "mm-MPa"
width = 10
overlap = 20
load_per_width = 50
element_size = 2
held = "clamped"
loaded = "free"
[lower]
length = 50
modulus = 70000
poisson = 0.33
thickness = 2
[upper]
length = 50
modulus = 70000
poisson = 0.33
thickness = 2
[adhesive]
modulus = 3000
poisson = 0.35
thickness = 0.3
''')
    assert main([str(tmp_path / "joint.toml"), str(tmp_path / "out")]) == 0
    report = json.loads((tmp_path / "out" / "lap-joint.json").read_text())
    direct = solve_joint(metal_joint(), tmp_path / "direct")
    assert report["load"] == pytest.approx(500.0) and report["units"]["stress"] == "MPa"
    assert report["loaded_end"][-1]["displacement"][2] == pytest.approx(direct.loaded_end[-1][2] * 1e3, rel=1e-6)
    middle = report["along_the_bond"]["middle"]
    value, x = direct.peak("shear")
    assert middle["largest"]["shear"] == {"value": pytest.approx(value / 1e6, rel=1e-6), "x": pytest.approx(x * 1e3)}
    assert len(middle["x"]) == len(middle["peel"]) == len(middle["shear_bond"])
    assert "Loaded end moves" in capsys.readouterr().out
    (tmp_path / "bad.toml").write_text('units = "mm-MPa"\nwidth = 10\n')
    assert main([str(tmp_path / "bad.toml"), str(tmp_path / "bad")]) == 2
    assert "is missing" in capsys.readouterr().out
