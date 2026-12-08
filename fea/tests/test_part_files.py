"""A solved part's model as an Abaqus and an Ansys input file (ADR-0180), checked by reading the text back: both files state the mesh
CalculiX solved node for node and element for element, each orientation group's axes (Abaqus's `*Orientation`, Mechanical APDL's
`LOCAL` angles turned back into axes), every region's plies from side B up with their angles, the ply materials by the solve's
out-of-plane rule, the supports, and the loads as the nodal forces CalculiX was given. Then what each program prints is read back:
tables written here from CalculiX's own answer in each program's printed form give no gap, a program 2 % stiffer gives 2 %, and a
table that misses a node is refused. The command writes both files, and refuses downloaded files of another mesh. No Abaqus or Ansys
is run here: their runs are the export check's (ADR-0133). The tee is the one the solve's own tests draw (`test_part_solve.py`), a
skin and a web at right angles, so its two walls take two orientation groups.
"""

from __future__ import annotations

import json
import math
import re

import numpy as np
import pytest
from test_part_solve import (PLY_MM, QUASI, clamped, lamina, needs_ccx, needs_gmsh, part, parts,  # noqa: F401  parts is the fixture
                             pulled, setup)

from anisotropy_fea.part_files import (
    ABAQUS_FILE, ANSYS_FILE, FIRST_SYSTEM, PartFilesError, abaqus_file, ansys_file, compare, main, read_abaqus, read_ansys, system_angles,
    system_axes,
)
from anisotropy_fea.part_mesh_study import settle
from anisotropy_fea.part_solve import MM, MPA, held_nodes, solve

PLIES = [45, -45, 0, 90, 90, 30, -45, 45]  # unsymmetric on purpose: the order through the thickness shows in every file
FORCE = [0.0, 50.0, 100.0]
SIZE = 10.0


def tee_setup() -> dict:
    return setup(["W1", "W2"], PLIES, clamped(("W1", "E4")), pulled(FORCE, ("W2", "E3")), criterion="max_stress",
                 probes=[{"id": "P1", "name": "skin edge", "wall": "W1", "at_mm": [200.0, 20.0, 0.0]},
                         {"id": "P2", "name": "web top", "wall": "W2", "at_mm": [200.0, 50.0, 30.0]}])


@pytest.fixture(scope="module")
def tee(parts):  # noqa: F811  the fixture, by name
    path, mapped = part(parts, "tee")
    return solve(path, mapped, tee_setup(), element_size_mm=SIZE, shell="calculix")  # the files state CalculiX's model (ADR-0182 am. 4)


@needs_gmsh
@needs_ccx
def test_a_sheet_solved_as_one_layer_has_files_of_its_composite_shells_and_a_run_is_read_beside_them(parts, tmp_path, capsys):  # noqa: F811
    """ADR-0180 amendment 1. CalculiX solves a flat strip pulled in its plane as one plane-stress layer of its laminate (ADR-0169
    amendment 5); its files state the same mesh as eight-node composite shells with every ply. Those shells, solved in CalculiX on the
    same mesh, move as the layer does within 1 %, and the command reads a run of the files beside them, not beside the layer."""
    path, mapped = part(parts, "strip")
    stated = setup(["W1"], QUASI, clamped(("W1", "E4")), pulled((1000.0, 0.0, 0.0), ("W1", "E2")))
    layer = solve(path, mapped, stated, element_size_mm=5.0, shell="calculix")
    assert layer.answer["mesh"]["element"] == "CPS8R"
    text = abaqus_file(layer.model, layer.setup, layer.applied)
    assert "CPS8R" not in text
    elements = np.array([numbers(line) for line in block(text, "*Element, type=S8R")], dtype=int)
    assert np.array_equal(elements[:, 1:], layer.model.mesh.elements + 1)
    layers = block(text, f"*Shell Section, elset={layer.model.groups[0].name}, composite")
    assert [float(line.split(", ")[3]) for line in layers] == QUASI[::-1]
    shells = solve(path, mapped, stated, element_size_mm=5.0, shell="calculix", plane=False)
    assert shells.answer["mesh"]["element"] == "S8R" and abaqus_file(shells.model, shells.setup, shells.applied) == text
    ours, theirs = layer.answer["displacement"], shells.answer["displacement"]
    print(f"largest displacement: layer {ours['largest_mm']:.6f} mm, shells {theirs['largest_mm']:.6f} mm")
    # 0.27, 0.59 and 1.05 % softer at 10, 5 and 2.5 mm: CalculiX's shells, a brick through the laminate, part as elements shrink
    assert theirs["largest_mm"] == pytest.approx(ours["largest_mm"], rel=0.01)
    folder = tmp_path / "input"
    folder.mkdir()
    (folder / "part.step").write_bytes(path.read_bytes())
    (folder / "request.json").write_text(json.dumps({"step": "part.step", "part_map": mapped, "setup": stated, "element_size_mm": 5.0}),
                                         encoding="utf-8")
    answered = settle(path, mapped, stated, 5.0)  # the job's mesh: our shell's, in rows across the strip, refined until it settles (ADR-0182)
    run = solve(path, mapped, stated, model=answered.model, shell="calculix", plane=False)  # the files' shells on that mesh
    (tmp_path / "u.txt").write_text(ansys_table(run.displacements), encoding="ascii")
    capsys.readouterr()
    assert main([str(folder / "request.json"), "--ansys", str(tmp_path / "u.txt")]) == 0
    assert re.search(r"largest gap: a node's displacement \d\.\d\de-1\d of", capsys.readouterr().out)  # the shells', not the layer's


def block(text: str, opening: str) -> list[str]:
    """The data lines under the first line that starts with `opening`, up to the next keyword line."""
    lines = text.splitlines()
    start = next(k for k, line in enumerate(lines) if line.startswith(opening))
    out = []
    for line in lines[start + 1:]:
        if line.startswith("*"):
            break
        if not line.startswith("**"):
            out.append(line)
    return out


def numbers(line: str) -> list[float]:
    return [float(v) for v in line.replace(",", " ").split()]


@needs_gmsh
@needs_ccx
def test_the_abaqus_file_states_the_mesh_the_plies_the_supports_and_the_loads_calculix_solved(tee):
    text = abaqus_file(tee.model, tee.setup, tee.applied)
    mesh = tee.model.mesh
    assert all(len(line.encode("utf-8")) <= 256 and line.isascii() for line in text.splitlines())
    nodes = np.array([numbers(line) for line in block(text, "*Node, nset=NALL")])
    assert nodes[:, 0].tolist() == list(range(1, len(mesh.nodes) + 1))
    assert nodes[:, 1:] == pytest.approx(mesh.nodes / MM, rel=1e-9, abs=1e-9)  # ten figures
    elements = np.array([numbers(line) for line in block(text, "*Element, type=S8R")], dtype=int)
    assert np.array_equal(elements[:, 1:], mesh.elements + 1)
    e1, e2, nu12, g12, g13, g23 = numbers(block(text, "*Elastic, type=LAMINA")[0])
    ply = lamina()
    assert (e1, e2, nu12, g12, g13, g23) == pytest.approx((ply.E1 / MPA, ply.E2 / MPA, ply.nu12, ply.G12 / MPA, ply.G12 / MPA, ply.E2 / 3 / MPA))
    assert len(tee.model.groups) == 2  # the skin and the web
    for group in tee.model.groups:
        members = [int(v) for line in block(text, f"*Elset, elset={group.name}") for v in numbers(line)]
        assert members == (group.members + 1).tolist()
        a = numbers(block(text, f"*Orientation, name=ORI-{group.name}")[0])
        assert a[:3] == pytest.approx(group.reference.tolist()) and a[3:] == pytest.approx(np.cross(group.normal, group.reference).tolist())
        layers = [line.split(", ") for line in block(text, f"*Shell Section, elset={group.name}, composite, orientation=ORI-{group.name}")]
        assert [float(t) for t, *_ in layers] == pytest.approx([PLY_MM] * len(PLIES))
        assert [float(angle) for _, _, _, angle, _ in layers] == PLIES[::-1]  # side B first, as CalculiX's deck lists them
        assert [name for *_, name in layers] == [f"R1-P{k}" for k in range(len(PLIES), 0, -1)]
    _, holds = held_nodes(tee.model, tee.setup)
    held = [int(v) for line in block(text, "*Nset, nset=HELD6") for v in numbers(line)]
    assert held == [n + 1 for n, hold in sorted(holds.items()) if hold.freedoms == (1, 2, 3, 4, 5, 6)] and "HELD6, 1, 6" in text.splitlines()
    loads = np.array([numbers(line) for line in block(text, "*Cload")])
    total = np.zeros(3)
    for _node, dof, value in loads:
        total[int(dof) - 1] += value
    assert total == pytest.approx(FORCE, rel=1e-8, abs=1e-8)  # each force to ten figures


@needs_gmsh
@needs_ccx
def test_the_ansys_file_states_the_same_model_each_groups_axes_by_its_local_system_and_each_layer_from_the_bottom_up(tee):
    text = ansys_file(tee.model, tee.setup, tee.applied)
    mesh = tee.model.mesh
    lines = text.splitlines()
    assert all(len(line) <= 640 and line.isascii() for line in lines)
    start = lines.index("(3i9,6e21.13e3)")
    nodes = np.array([[float(line[27 + 21 * k:27 + 21 * (k + 1)]) for k in range(3)] for line in lines[start + 1:start + 1 + len(mesh.nodes)]])
    assert nodes == pytest.approx(mesh.nodes / MM, abs=1e-9)
    for k, group in enumerate(tee.model.groups):
        local = next(line for line in lines if line.startswith(f"LOCAL,{FIRST_SYSTEM + k},0,"))
        axes = system_axes(*[float(v) for v in local.split(",")[6:9]])
        side = np.cross(group.normal, group.reference)
        assert np.abs(axes - np.column_stack([group.reference, side, group.normal])).max() < 1e-9
    secdata = [line.split(",") for line in lines if line.startswith("SECDATA,")]
    assert [float(angle) for _, _, _, angle, _ in secdata] == PLIES[::-1]
    start = lines.index("(19i10)")
    rows = [[int(line[10 * k:10 * (k + 1)]) for k in range(19)] for line in lines[start + 1:start + 1 + len(mesh.elements)]]
    assert [row[4] for row in rows] == (FIRST_SYSTEM + tee.model.group_of).tolist()  # each element in its group's system
    assert np.array_equal(np.array([row[11:] for row in rows]), mesh.elements + 1) and {row[3] for row in rows} == {1}
    total = np.zeros(3)
    for line in lines:
        if line.startswith("F,"):
            _, _, label, value = line.split(",")
            total["XYZ".index(label[1])] += float(value)
    assert total == pytest.approx(FORCE, rel=1e-8, abs=1e-8)  # each force to ten figures
    assert "D,N_HELD6,ALL,0." in lines and "*CFOPEN,'part-ansys-u','txt'" in lines


@pytest.mark.parametrize("frame", [((1, 0, 0), (0, 0, 1)), ((1, 0, 0), (0, -1, 0)), ((0, 0, 1), (1, 0, 0)), ((0, 1, 0), (0, 0, -1)),
                                   ((0.6, 0.8, 0), (0, 0, 1)), ((1, 1, 1), (1, -1, 0)), ((-0.2, 0.3, 0.9), (0.9, 0.4, 0.06))])
def test_the_local_systems_angles_turn_back_into_its_axes(frame):
    x, z = (np.asarray(v, dtype=float) for v in frame)
    z = z / np.linalg.norm(z)
    x = x - (x @ z) * z
    x = x / np.linalg.norm(x)
    axes = system_axes(*system_angles(x, z))
    assert np.abs(axes - np.column_stack([x, np.cross(z, x), z])).max() < 1e-12


def abaqus_dat(tee, u_m: np.ndarray, reactions: dict[str, np.ndarray]) -> str:
    """A `.dat` as Abaqus/Standard prints `abaqus_file`'s requests: every node's U, then each support's RF with its total."""
    out = ["   Abaqus 2025                                  Date 04-Dec-2026", ""]

    def table(name: str, columns: list[str], rows: list[tuple[int, list[float]]], total: list[float] | None = None) -> None:
        out.extend(["", f"  THE FOLLOWING TABLE IS PRINTED FOR NODES BELONGING TO NODE SET ASSEMBLY_{name}", "",
                    "    NODE FOOT-  " + "  ".join(f"{c:>11}" for c in columns), "        NOTE", ""])
        out.extend(f"{label:9d}     " + " ".join(f"{v:12.5E}" for v in values) for label, values in rows)
        out.append("")
        if total is not None:
            out.extend(["", "TOTAL     " + " ".join(f"{v:12.5E}" for v in total), ""])

    table("NALL", ["U1", "U2", "U3"], [(k + 1, (u_m[k] / MM).tolist()) for k in range(len(u_m))])
    owned, _ = held_nodes(tee.model, tee.setup)
    for k, support in enumerate(tee.setup.supports, start=1):
        rows = [(int(n) + 1, [0.0] * 6) for n in owned[support.id]]
        table(f"SUPPORT{k}", ["RF1", "RF2", "RF3", "RM1", "RM2", "RM3"], rows, [*reactions[support.id].tolist(), 0.0, 0.0, 0.0])
    return "\n".join(out) + "\n"


def ansys_table(u_m: np.ndarray) -> str:
    return "".join(f"{k + 1:10.0f}" + "".join(f"{v:24.15E}" for v in row / MM) + "\n" for k, row in enumerate(u_m))


@needs_gmsh
@needs_ccx
def test_what_each_program_prints_reads_back_and_sets_beside_calculixs_answer(tee):
    balanced = {"S1": -np.asarray(FORCE)}
    found = compare(tee, read_abaqus(tee.model, tee.setup, abaqus_dat(tee, tee.displacements, balanced)))
    assert found["program"] == "Abaqus" and found["version"] == "Abaqus 2025" and found["same_place"]
    assert found["largest"]["node"] < 1e-5 and found["largest"]["reported"] < 1e-4  # five figures printed
    assert found["equilibrium"] < 1e-9
    assert [what for what, _, _ in found["rows"]] == ["largest displacement", *[f"P{k} moves along {a}" for k in (1, 2) for a in "xyz"]]
    probes = {p["id"]: p["displacement_mm"] for p in tee.answer["probes"]}
    assert [a for _, a, _ in found["rows"][1:]] == pytest.approx(probes["P1"] + probes["P2"], abs=1e-6)  # the part-result's six decimals
    exact = compare(tee, read_ansys(tee.model, ansys_table(tee.displacements)))
    assert exact["largest"]["node"] < 1e-12 and exact["largest"]["reported"] < 1e-12 and "equilibrium" not in exact
    stiffer = compare(tee, read_ansys(tee.model, ansys_table(tee.displacements / 1.02)))
    assert stiffer["largest"]["node"] == pytest.approx(1 - 1 / 1.02) and stiffer["largest"]["reported"] == pytest.approx(1 - 1 / 1.02)


@needs_gmsh
@needs_ccx
def test_a_table_that_misses_a_node_or_a_total_is_refused(tee):
    short = "".join(ansys_table(tee.displacements).splitlines(keepends=True)[:-1])
    with pytest.raises(PartFilesError, match=r"printed \d+ nodes; the model has \d+"):
        read_ansys(tee.model, short)
    with pytest.raises(PartFilesError, match="4 columns"):
        read_ansys(tee.model, "1 0.0 0.0\n")
    dat = abaqus_dat(tee, tee.displacements, {"S1": -np.asarray(FORCE)})
    with pytest.raises(PartFilesError, match="no total for SUPPORT1"):
        read_abaqus(tee.model, tee.setup, re.sub(r"\nTOTAL .*\n", "\n", dat))


@needs_gmsh
@needs_ccx
def test_the_command_writes_both_files_reads_a_run_back_and_refuses_files_of_another_mesh(parts, tmp_path, capsys):  # noqa: F811
    path, mapped = part(parts, "tee")
    folder = tmp_path / "input"
    folder.mkdir()
    (folder / "part.step").write_bytes(path.read_bytes())
    (folder / "request.json").write_text(json.dumps({"step": "part.step", "part_map": mapped, "setup": tee_setup(), "element_size_mm": SIZE}),
                                         encoding="utf-8")
    assert main([str(folder / "request.json"), "--out", str(tmp_path / "files")]) == 0
    answered = settle(path, mapped, tee_setup(), SIZE)  # the job's mesh: our shell's, narrow walls in rows, refined until it settles (ADR-0182)
    direct = solve(path, mapped, tee_setup(), model=answered.model, shell="calculix", plane=False)  # the files' shells on that mesh
    assert (tmp_path / "files" / ABAQUS_FILE).read_text(encoding="ascii") == abaqus_file(direct.model, direct.setup, direct.applied)
    assert (tmp_path / "files" / ANSYS_FILE).read_text(encoding="ascii") == ansys_file(direct.model, direct.setup, direct.applied)
    (tmp_path / "u.txt").write_text(ansys_table(direct.displacements), encoding="ascii")
    capsys.readouterr()
    assert main([str(folder / "request.json"), "--ansys", str(tmp_path / "u.txt"), "--files", str(tmp_path / "files")]) == 0
    said = capsys.readouterr().out
    assert "Ansys (version not printed) beside CalculiX" in said and re.search(r"largest gap: a node's displacement \d\.\d\de-1\d of", said)
    edited = (tmp_path / "files" / ABAQUS_FILE).read_text(encoding="ascii").replace("*Static", "*Static\n** changed")
    (tmp_path / "files" / ABAQUS_FILE).write_text(edited, encoding="ascii")
    assert main([str(folder / "request.json"), "--ansys", str(tmp_path / "u.txt"), "--files", str(tmp_path / "files")]) == 2
    assert capsys.readouterr().out.strip() == ("refused: part-abaqus.inp is not the file this solve writes (another mesh, setup or version): its "
                                               "numbers would not be this model's")
    assert math.isfinite(direct.answer["displacement"]["largest_mm"])
