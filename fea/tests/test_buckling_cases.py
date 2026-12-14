"""Idealized aerospace buckling cases (ADR-0202 amendment 3): skin panels between stiffeners, spar webs in shear, rib and stiffener
flanges with a free edge, panels under compression and shear together, orthotropic webs and a blade-stiffened panel, each against a
number printed in a public NACA or NASA report. A file in `checks/buckling_cases/` holds the panel, its edges and its load as a user
sets them on the part (`anisotropy.part-setup.v1`), the printed number with its table and page, the mark fixed from the accuracy the
source states, and the factor our shell gave when the file was set. Every change solves each case again by the product's part solve
and fails when the lowest factor leaves the mark or moves more than `held_to` from the factor set. A case that names
`twin_element_size_mm` is solved again at that size and CalculiX's buckle step checks it mode by mode (`part_modes.modes_twin_check`).

How a case is held (`docs/theory.md`, Section 20.15). A simply supported edge holds the motion out of the wall and the turn along the
edge, the textbook's support; a clamped edge holds both turns too; a free edge holds nothing. The panel's own plane is held only
against moving as a whole: along y on the whole edge y = 0 and along x on a piece one element long at that edge's middle, so the loads,
balanced on every loaded edge, leave the uniform membrane forces the printed numbers are worked on, with no stress from the holds."""

from __future__ import annotations

import math
import tomllib
from pathlib import Path

import pytest
from test_plate_step import Drawn

from anisotropy_fea import part_solve, paths
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map

FILES = sorted(paths.BUCKLING_CASES.glob("*.toml"))
TOP = ("title", "source", "printed", "kind", "mark", "element_size_mm", "found", "held_to", "panel", "load")
EDGE = {  # what an edge holds, in the part's axes, by the way the edge runs
    "along x": {"simply supported": ["z", "ry"], "clamped": ["z", "rx", "ry"], "free": []},
    "along y": {"simply supported": ["z", "rx"], "clamped": ["z", "rx", "ry"], "free": []},
}
UNITS = ("pi^2 D11 / b^2", "pi^2 (D11 D22^3)^(1/4) / b^2")
IN_MM, LB_N, PSI_MPA = 25.4, 4.4482216152605, 4.4482216152605 / 25.4**2


def cases() -> list[tuple[Path, dict]]:
    return [(path, tomllib.loads(path.read_text(encoding="utf-8"))) for path in FILES]


def params(only_twin: bool = False) -> list:
    return [pytest.param(path, case, id=path.stem) for path, case in cases() if not only_twin or "twin_element_size_mm" in case]


@pytest.fixture(scope="module")
def drawn(tmp_path_factory) -> Drawn:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    return Drawn(tmp_path_factory.mktemp("buckling-cases"))


def material(given: dict) -> dict:
    return {"id": "M1", "name": "Panel material", **given}


def bending(case: dict) -> tuple[float, float, float, float]:
    """D11, D22, D12 and D66 of the panel (N mm), from the engine's laminate theory on its plies, bottom face up."""
    from anisotropy_engine.lamina import Lamina
    from anisotropy_engine.laminate import Ply, abd_matrices

    panel = case["panel"]
    given = panel["material"]
    lamina = Lamina(E1=given["E1_MPa"] * 1e6, E2=given["E2_MPa"] * 1e6, G12=given["G12_MPa"] * 1e6, nu12=given["nu12"])
    each = panel["thickness_mm"] * 1e-3 / len(panel["angles"])
    _, _, D = abd_matrices([Ply(material=lamina, angle_deg=angle, thickness_m=each) for angle in panel["angles"]])
    return float(D[0, 0]) * 1e3, float(D[1, 1]) * 1e3, float(D[0, 1]) * 1e3, float(D[2, 2]) * 1e3


def unit_N_per_mm(case: dict) -> float:
    """The printed coefficients' unit of membrane force, N/mm."""
    D11, D22, _, _ = bending(case)
    b = case["panel"]["width_mm"]
    reference = {"pi^2 D11 / b^2": D11, "pi^2 (D11 D22^3)^(1/4) / b^2": (D11 * D22**3) ** 0.25}[case["load"]["unit"]]
    return math.pi**2 * reference / b**2


def flat_panel(case: dict, drawn: Drawn, element_mm: float) -> tuple[Path, dict, dict]:
    panel, load = case["panel"], case["load"]
    a, b = panel["length_mm"], panel["width_mm"]
    path = drawn.write(lambda occ: occ.addRectangle(0, 0, 0, a, b), f"panel-{a:g}-{b:g}.step")
    mapped = read_part_map(path)
    named = {}
    for edge in mapped["walls"][0]["edges"]:
        x, y, _ = edge["centre_mm"]
        named[{abs(x) < 1e-6: "x0", abs(x - a) < 1e-6: "xa", abs(y) < 1e-6: "y0", abs(y - b) < 1e-6: "yb"}[True]] = edge["id"]
    holds = {"x0": EDGE["along y"][panel["ends"]], "xa": EDGE["along y"][panel["ends"]],
             "y0": EDGE["along x"][panel["sides"][0]] + ["y"], "yb": EDGE["along x"][panel["sides"][1]]}
    setup = {"schema": "anisotropy.part-setup.v1", "materials": [material(panel["material"])],
             "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                          "plies": [{"material": "M1", "angle_degrees": angle, "thickness_mm": panel["thickness_mm"] / len(panel["angles"])}
                                    for angle in panel["angles"]]}],
             "pieces": [{"id": "C1", "wall": "W1", "edge": named["y0"],
                         "within_mm": [[a / 2 - element_mm / 2, -1, -1], [a / 2 + element_mm / 2, 1, 1]]}],
             "supports": [], "loads": [], "analysis": "buckling", "modes": 3}
    for edge, freedoms in holds.items():
        if freedoms:
            setup["supports"].append({"id": f"S{len(setup['supports']) + 1}", "on": [{"wall": "W1", "edge": named[edge]}], "holds": "held",
                                      "freedoms": freedoms})
    setup["supports"].append({"id": f"S{len(setup['supports']) + 1}", "on": [{"piece": "C1"}], "holds": "held", "freedoms": ["x"]})
    unit = unit_N_per_mm(case)
    Nx, Nxy = load["kx"] * unit, load["ks"] * unit  # compression along the length is positive
    forces = {"xa": [-Nx * b, Nxy * b, 0.0], "x0": [Nx * b, -Nxy * b, 0.0], "yb": [Nxy * a, 0.0, 0.0], "y0": [-Nxy * a, 0.0, 0.0]}
    for edge, force in forces.items():
        if any(force):
            setup["loads"].append({"id": f"L{len(setup['loads']) + 1}", "is": "edge force", "on": [{"wall": "W1", "edge": named[edge]}],
                                   "force_N": force})
    return path, mapped, setup


def blade_panel(case: dict, drawn: Drawn, element_mm: float) -> tuple[Path, dict, dict]:
    """A flat skin with equal blades standing on it along its length, as NASA TP-2215 states one: sizes in inches, the walls' mid-surfaces
    meeting at the skin's. Its ends are simply supported, each wall held out of its plane by the turn along the end; the blades' sideways
    motion at the ends is left to the skin, whose own plane is held as a flat panel's is (a hold of it there would stop the skin widening
    under the compression at six points and press it across, a stress the report's prebuckling forces do not have)."""
    panel, load = case["panel"], case["load"]
    L, W = panel["length_in"] * IN_MM, panel["width_in"] * IN_MM
    pitch, height = W / panel["blades"], panel["blade_height_in"] * IN_MM

    def build(occ):
        skin = occ.addRectangle(0, 0, 0, L, W)
        blades = []
        for k in range(panel["blades"]):
            blade = occ.addRectangle(0, 0, 0, L, height)
            occ.rotate([(2, blade)], 0, 0, 0, 1, 0, 0, math.pi / 2)
            occ.translate([(2, blade)], 0, pitch / 2 + k * pitch, 0)
            blades.append(blade)
        occ.fragment([(2, skin)], [(2, blade) for blade in blades])

    path = drawn.write(build, "blade-stiffened-panel.step")
    mapped = read_part_map(path)
    skins = [wall for wall in mapped["walls"] if abs(wall["normal"][2]) > 0.5]
    blades = [wall for wall in mapped["walls"] if abs(wall["normal"][2]) <= 0.5]
    E, nu = panel["E_psi"] * PSI_MPA, panel["nu"]
    G = E / (2 * (1 + nu))
    per = LB_N / IN_MM  # N/mm in a lb/in.
    Nx_skin, Nx_blade = load["Nx_scale"] * load["skin_Nx_lb_per_in"] * per, load["Nx_scale"] * load["blade_Nx_lb_per_in"] * per
    Nxy = load["Nxy_scale"] * load["skin_Nxy_lb_per_in"] * per
    ends_skin, ends_blade, side_0, side_W, loads = [], [], [], [], []
    for wall in skins:
        for edge in wall["edges"]:
            x, y, _ = edge["centre_mm"]
            on, length = {"wall": wall["id"], "edge": edge["id"]}, edge["length_mm"]
            if abs(x) < 1e-6 or abs(x - L) < 1e-6:
                inward = 1.0 if abs(x) < 1e-6 else -1.0
                ends_skin.append(on)
                loads.append((on, [inward * Nx_skin * length, -inward * Nxy * length, 0.0]))
            elif abs(y) < 1e-6:
                side_0.append(on)
                loads.append((on, [-Nxy * length, 0.0, 0.0]))
            elif abs(y - W) < 1e-6:
                side_W.append(on)
                loads.append((on, [Nxy * length, 0.0, 0.0]))
    for wall in blades:
        for edge in wall["edges"]:
            x = edge["centre_mm"][0]
            if abs(x) < 1e-6 or abs(x - L) < 1e-6:
                on = {"wall": wall["id"], "edge": edge["id"]}
                ends_blade.append(on)
                loads.append((on, [(1.0 if abs(x) < 1e-6 else -1.0) * Nx_blade * edge["length_mm"], 0.0, 0.0]))
    first = side_0[0]
    ply = lambda thickness_in: [{"material": "M1", "angle_degrees": 0, "thickness_mm": thickness_in * IN_MM / 2}] * 2
    setup = {"schema": "anisotropy.part-setup.v1",
             "materials": [material({"E1_MPa": E, "E2_MPa": E, "G12_MPa": G, "nu12": nu, "G13_MPa": G, "G23_MPa": G})],
             "regions": [{"id": "R1", "walls": [wall["id"] for wall in skins], "zero_degrees": [1, 0, 0],
                          "plies": ply(panel["skin_thickness_in"])},
                         {"id": "R2", "walls": [wall["id"] for wall in blades], "zero_degrees": [1, 0, 0],
                          "plies": ply(panel["blade_thickness_in"])}],
             "pieces": [{"id": "C1", "wall": first["wall"], "edge": first["edge"],
                         "within_mm": [[L / 2 - element_mm / 2, -1, -1], [L / 2 + element_mm / 2, 1, 1]]}],
             "supports": [{"id": "S1", "on": ends_skin, "holds": "held", "freedoms": ["z", "rx"]},
                          {"id": "S2", "on": ends_blade, "holds": "held", "freedoms": ["z", "rx"]},
                          {"id": "S3", "on": side_0, "holds": "held", "freedoms": ["y", "z", "ry"]},
                          {"id": "S4", "on": side_W, "holds": "held", "freedoms": ["z", "ry"]},
                          {"id": "S5", "on": [{"piece": "C1"}], "holds": "held", "freedoms": ["x"]}],
             "loads": [{"id": f"L{k + 1}", "is": "edge force", "on": [on], "force_N": force}
                       for k, (on, force) in enumerate(loads) if any(force)],
             "analysis": "buckling", "modes": 3}
    return path, mapped, setup


def solved(case: dict, drawn: Drawn, element_mm: float):
    build = {"flat panel": flat_panel, "blade-stiffened panel": blade_panel}[case["kind"]]
    path, mapped, setup = build(case, drawn, element_mm)
    return part_solve.solve(path, mapped, setup, element_size_mm=element_mm)


def test_each_case_states_its_printed_number_its_source_page_and_a_mark_from_the_sources_accuracy():
    assert FILES, f"no buckling case in {paths.BUCKLING_CASES}"
    for path, case in cases():
        assert all(key in case for key in TOP), (path.name, [key for key in TOP if key not in case])
        assert case["kind"] in ("flat panel", "blade-stiffened panel"), path.name
        assert "Table" in case["source"] and "page" in case["source"], path.name  # where the number is printed
        assert 0 < case["mark"] <= 0.02 and 0 < case["held_to"] <= 0.005, path.name
        assert abs(case["found"] / case["load"]["factor"] - 1) <= case["mark"], path.name
        if case["kind"] == "flat panel":
            panel = case["panel"]
            assert panel["ends"] in EDGE["along y"] and all(side in EDGE["along x"] for side in panel["sides"]), path.name
            assert case["load"]["unit"] in UNITS, path.name


def test_each_orthotropic_case_is_the_panel_its_table_is_worked_for():
    """TN D-7996's Table 1 is entered by theta = sqrt(D11 D22) / (D12 + 2 D66) and B = (b / a) (D11 / D22)^(1/4): the panel's laminate,
    by the engine, gives the values the file says it chose them for."""
    checked = 0
    for path, case in cases():
        panel = case["panel"]
        if "theta" not in panel:
            continue
        D11, D22, D12, D66 = bending(case)
        assert math.sqrt(D11 * D22) / (D12 + 2 * D66) == pytest.approx(panel["theta"], rel=1e-3), path.name
        assert panel["width_mm"] / panel["length_mm"] * (D11 / D22) ** 0.25 == pytest.approx(panel["B"], rel=1e-3), path.name
        checked += 1
    assert checked >= 2


@pytest.mark.parametrize(("path", "case"), params())
def test_each_case_buckles_at_its_printed_load_within_its_mark_and_at_the_factor_set(path, case, drawn):
    answer = solved(case, drawn, case["element_size_mm"]).answer
    factor = float(answer["buckling"]["lowest_factor"])
    assert abs(factor / case["load"]["factor"] - 1) <= case["mark"], (path.name, factor, case["load"]["factor"])
    assert abs(factor / case["found"] - 1) <= case["held_to"], (path.name, factor, case["found"])


@pytest.mark.parametrize(("path", "case"), params(only_twin=True))
def test_calculix_finds_the_same_factors_on_the_same_mesh(path, case, drawn):
    """A shear web's two lowest modes lie a few tenths of a percent apart (TN 1222 prints 6.59 and 6.61 at a/b = 2): the twin compares
    them each as found, and passes."""
    from anisotropy_fea.calculix import find_ccx
    from anisotropy_fea.part_modes import modes_twin_check

    if find_ccx() is None:
        pytest.skip("CalculiX is not available")
    checked = modes_twin_check(solved(case, drawn, case["twin_element_size_mm"]))
    assert checked["run"] and checked["passed"] and checked["compared"] == 3, checked
