"""An airfoil's coordinate file read into a sheet's airfoil points (ADR-0213 amendment 3). The files here are made from the NACA
four-digit formula by the engine, in each layout the airfoil collections publish."""

from __future__ import annotations

import numpy as np
import pytest
from test_part_recipe import needs_gmsh, part, sheet

from anisotropy_engine.wing.airfoil import naca4
from anisotropy_fea.airfoil_file import AirfoilFileRefused, read_airfoil_file
from anisotropy_fea.part_recipe import draw_recipe, read_recipe

X = [round(float(v), 6) for v in (1 - np.cos(np.linspace(0.0, np.pi, 41))) / 2]


def surfaces(digits="2412"):
    foil = naca4(digits)
    upper = [[x, round(foil.surface_heights(x)[0], 6)] for x in X]
    lower = [[x, round(foil.surface_heights(x)[1], 6)] for x in X]
    lower[0] = upper[0]  # one nose
    return upper, lower


def selig(upper, lower, name="NACA 2412 made from the formula"):
    rows = upper[::-1] + lower[1:]
    return name + "\n" + "\n".join(f" {x:.6f}  {y:.6f}" for x, y in rows) + "\n"


def lednicer(upper, lower, name="NACA 2412 MADE FROM THE FORMULA"):
    block = lambda side: "\n".join(f"  {x:.6f}  {y:.6f}" for x, y in side)  # noqa: E731
    return f"{name}\n       {len(upper)}.       {len(lower)}.\n\n{block(upper)}\n\n{block(lower)}\n"


def test_both_layouts_read_as_the_same_surfaces_from_the_nose_upper_above():
    upper, lower = surfaces()
    one, two = read_airfoil_file(selig(upper, lower)), read_airfoil_file(lednicer(upper, lower).encode())
    assert one["upper"] == two["upper"] == upper and one["lower"] == two["lower"] == lower and one["measured"] == two["measured"]
    assert one["name"] == "NACA 2412 made from the formula"
    flipped = read_airfoil_file(selig(lower, upper))  # a file that runs over the lower surface first
    assert flipped["upper"] == upper and flipped["lower"] == lower
    assert read_airfoil_file(selig(upper, lower, name="").lstrip("\n"))["name"] == ""  # no name line


def test_an_airfoil_is_measured_from_its_points_as_the_naca_digits_state_it():
    measured = read_airfoil_file(selig(*surfaces("2412")))["measured"]  # 2 % camber at 40 %, 12 % thick
    assert measured["camber"] == pytest.approx(0.02, abs=2e-4) and measured["camber_at"] == pytest.approx(0.4, abs=0.03)
    assert measured["thickness"] == pytest.approx(0.12, abs=1e-3) and measured["thickness_at"] == pytest.approx(0.3, abs=0.03)
    assert measured["trailing_gap"] == pytest.approx(0.00253, abs=2e-5)  # the formula's open trailing edge
    symmetric = read_airfoil_file(lednicer(*surfaces("0012")))["measured"]
    assert symmetric["camber"] == 0.0 and symmetric["camber_at"] == 0.0


@needs_gmsh
def test_a_file_draws_as_the_formula_draws(tmp_path):
    upper, lower = surfaces("0012")
    found = read_airfoil_file(selig(upper, lower))
    from_file = draw_recipe(read_recipe(part(sheet("web", **{"is": "airfoil", "chord_mm": 450, "points": {"upper": found["upper"],
                                                                                                               "lower": found["lower"]}}))),
                            tmp_path / "file.step")
    formula = draw_recipe(read_recipe(part(sheet("web", **{"is": "airfoil", "chord_mm": 450, "naca": "0012"}))), tmp_path / "naca.step")
    (a,), (b,) = from_file.part_map["walls"], formula.part_map["walls"]
    assert from_file.part_map["kind"]["is"] == "plate" and a["area_mm2"] == pytest.approx(b["area_mm2"], rel=2e-4)


@pytest.mark.parametrize("text, says", [
    ("", "empty"),
    ("NACA 0012\n", "no points"),
    ("NACA 0012\n1.0 0.0\n0.5 0.06 0.1\n0 0\n0.5 -0.06\n1 0\n", "Line 3 is not two numbers"),
    ("NACA 0012\n1.0 0.0\n0.5 sixty\n", "Line 3 is not two numbers"),
    ("NACA 0012\n 3. 3.\n0 0\n0.5 0.06\n1 0\n0 0\n1 0\n", "states 3 and 3 points"),
    ("NACA 0012\n 3. 3.\n0 0\n0.5 0.06\n1 0\n0 0.01\n0.5 -0.06\n1 0\n", "two noses, line 3 and line 6"),
    ("NACA 0012\n 2.5 3\n", "Line 2 is not two points counts"),
    ("NACA 0012\n0.99 0.001\n0.5 0.06\n0 0\n0.5 -0.06\n1 0\n", "ends on line 2 at x = 0.99, 0.01 short of"),
    ("NACA 0012\n1 0.001\n0.5 0.06\n0.01 0\n0.5 -0.06\n1 0\n", "at x = 0.01, 0.01 off x = 0"),
    ("NACA 0012\n1 0.001\n0.3 0.06\n0.5 0.05\n0 0\n0.5 -0.06\n1 0\n", "turns back between lines 3 and 4"),
    ("NACA 0012\n1 0\n0.5 -0.01\n0 0\n0.5 0.01\n1 0.001\n0.5 0.0\n", "ends on line 7 at x = 0.5"),
    ("NACA 0012\n1 0\n0 0\n", "fewer than three points"),
    ("NACA 0012\n1 0.001\n0.5 0.06\n0 0.001\n0 -0.001\n0.5 -0.06\n1 -0.001\n", "Lines 4 and 5 both lie at the least x"),
    ("NACA 0012\n1.00003 0.001\n0.5 0.06\n0 0\n0.5 -0.06\n0.99997 -0.001\n", "at x = 1.00003, 3e-05 past the trailing edge"),
    ("NACA 0012\n1 0.001\n0.5 0.06\n0 0\n0.5 -0.06\n0.99997 -0.001\n", "at x = 0.99997, 3e-05 short of the trailing edge"),
    ("NACA 0012\n1 0\n0.8 -0.03\n0.5 0.05\n0 0\n0.5 -0.05\n0.8 0.03\n1 0\n", "cannot be drawn: the upper surface is not above"),
])
def test_a_file_that_is_not_one_airfoil_is_refused_with_the_line(text, says):
    with pytest.raises(AirfoilFileRefused, match=says):
        read_airfoil_file(text)


def test_a_file_of_more_points_than_a_surface_holds_is_refused_not_thinned():
    many = [round(k / 250, 6) for k in range(251)]
    foil = naca4("0012")
    upper = [[x, round(foil.surface_heights(x)[0], 6)] for x in many]
    lower = [[x, -y] for x, y in upper]
    with pytest.raises(AirfoilFileRefused, match="holds 251 points; a surface is drawn through at most 200"):
        read_airfoil_file(selig(upper, lower))
    with pytest.raises(AirfoilFileRefused, match="larger than"):
        read_airfoil_file(b"x" * (300 * 1024))
