"""The wing's CalculiX model (ADR-0117): its loads, its ply axes and its answers against a thin-walled beam worked here without it;
with spar caps and zones along the span (ADR-0125), its offset shells against the hand calculation's box.

Tests that build the shape skip with a reason when Gmsh is missing, and those that solve skip when CalculiX is missing.
"""

import dataclasses
import math
import tomllib
import types
from pathlib import Path

import numpy as np
import pytest

from anisotropy_engine.buckling import orthotropic_mode_stiffness
from anisotropy_engine.laminate import abd_matrices
from anisotropy_engine.wing import analyze_wing, wing_from_dict
from anisotropy_engine.wing.flutter import TypicalSection, flutter_speed
from anisotropy_engine.wing.section import box_section, member_laminate, skin_buckling_load
from anisotropy_fea import wing_model
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.wing_model import (
    MAX_LAYERS, PATTERNS, SKINS, WEBS, WingModelError, bays, build_wing_model, buckling_cases, case_factors, check_describable, element_loads,
    elset_name, fe_cases, fe_section, layers, panel_buckling, panel_factor, panel_readings, read_modes, run_modes, run_wing_model, schrenk_lift, serendipity,
    stretches, strip_pressure, typical_section, web_elements,
)
from anisotropy_fea.wing_shape import mid_surface_section, reference_depth

EXAMPLE = Path(__file__).parents[2] / "engine" / "examples" / "example-wing.toml"
COARSE = 0.06  # m: a mesh coarse enough for every change's test run; the mesh study is in the ADR
needs_gmsh = pytest.mark.skipif(gmsh_available() is None,
                                reason="Gmsh is not available: from fea/ run `uv sync --extra mesh` (on Linux also apt install libglu1-mesa)")
needs_ccx = pytest.mark.skipif(find_ccx() is None, reason="CalculiX not found: set ANISOTROPY_CCX or put ccx on PATH (docs/installation-fea-tools.md)")


def example(**changes):
    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    for path, value in changes.items():
        *tables, key = path.split(".")
        table = data
        for name in tables:
            table = table[name]
        if value is None:
            table.pop(key)
        else:
            table[key] = value
    return wing_from_dict(data)


# ----------------------------------------------------------------------------------------------- loads, no mesh

def test_the_lift_shape_carries_one_newton_and_the_strip_its_lift_and_moment():
    y = np.linspace(0, 2.0, 200001)
    assert np.trapezoid(schrenk_lift(y, 2.0), y) == pytest.approx(1.0, rel=1e-6)
    x = np.linspace(0.02, 0.4, 100001)
    p = strip_pressure(x, np.full_like(x, 3.0), np.full_like(x, -0.4), 0.02, 0.4, 0.1)
    assert np.trapezoid(p, x) == pytest.approx(3.0, rel=1e-9)
    assert -np.trapezoid(p * (x - 0.1), x) == pytest.approx(-0.4, rel=1e-9)  # nose up positive about the aerodynamic center


def test_serendipity_shape_functions_sum_to_one_and_their_slopes_to_zero():
    for xi, eta in ((0.0, 0.0), (0.3, -0.7), (-1.0, 1.0)):
        n, dxi, deta = serendipity(xi, eta)
        assert n.sum() == pytest.approx(1.0) and dxi.sum() == pytest.approx(0.0, abs=1e-12) and deta.sum() == pytest.approx(0.0, abs=1e-12)


def test_a_layup_becomes_its_face_the_core_and_the_face_mirrored():
    wing, _ = example()
    stack = layers(wing.skin)
    angles = [layer.angle_deg for layer in stack if layer.material == "PLY"]
    assert angles == list(wing.skin.half_stack_deg) + list(wing.skin.half_stack_deg)[::-1]
    assert [layer.material for layer in stack].count("CORE") == 1
    assert sum(layer.thickness_m for layer in stack) == pytest.approx(wing.skin.fiber_thickness_m + wing.skin.core_thickness_m)


def test_the_case_factors_are_the_hand_calculations_running_loads():
    wing, envelope = example()
    result = analyze_wing(wing, envelope)
    case = result.cases[5].case
    factors = case_factors(case, wing, envelope)
    assert factors["lift"] == pytest.approx(case.load_factor * envelope.gross_weight_N / 2)
    assert factors["moment"] == pytest.approx(case.dynamic_pressure_Pa * wing.geometry.chord_m**2 * wing.aerodynamics.pitching_moment_coefficient)


def test_a_core_without_its_stiffness_and_ribs_without_a_layup_are_refused():
    with pytest.raises(WingModelError, match="skin core's stiffness"):
        check_describable(example(**{key: None for key in ("skin.core_modulus", "skin.core_shear_modulus", "skin.core_shear_strength")})[0])
    with pytest.raises(WingModelError, match="no rib layup"):
        check_describable(example(rib=None)[0])


CAPS = {"front_width": 0.045, "rear_width": 0.045, "half_stack": [0, 0, 45, -45, 0]}
# The caps with a zone from the root to 40 % that adds a 0 degree ply a side, and a thinner skin from 70 % to the tip.
ZONED = {"spar_caps": {**CAPS, "zones": [{"start": 0, "end": 0.4, "half_stack": [0, 0, 0, 45, -45, 0]}]},
         "skin.zones": [{"start": 0.7, "end": 1, "half_stack": [0, 45, -45]}]}


def test_caps_and_zones_are_modelled_and_a_zone_past_the_solvers_limit_is_refused():
    check_describable(example(**ZONED)[0])
    deep = {"spar_caps": {**CAPS, "zones": [{"start": 0, "end": 0.4, "half_stack": [0, 45, 0, -45, 0, 45, 0, -45]}]}}
    with pytest.raises(WingModelError, match="the spar caps' layup from 0 to 0.4 of the half span makes 15"):
        check_describable(example(**deep)[0])


def test_an_element_set_is_the_parts_name_in_capitals_digits_and_underscores():
    assert elset_name("Upper skin") == "UPPER_SKIN" and elset_name("Rib 3") == "RIB_3"
    assert elset_name("Upper skin, between the caps, root to 70 %") == "UPPER_SKIN_BETWEEN_THE_CAPS_ROOT_TO_70"
    assert elset_name("Front spar, 33.3 % to tip") == "FRONT_SPAR_33_3_TO_TIP"


WEB_14 = [45, -45, 45, -45, 45, -45, 0]  # fourteen plies through the web: one more layer than CalculiX solves, the middle pair at 0


def test_past_the_solvers_limit_plies_of_one_angle_side_by_side_are_one_layer():
    wing, _ = example(**{"spar.half_stack": WEB_14})
    stack, ply = layers(wing.spar), wing.spar.material.ply_thickness_m
    assert len(stack) == MAX_LAYERS == 13
    assert [layer.angle_deg for layer in stack] == [45, -45, 45, -45, 45, -45, 0, -45, 45, -45, 45, -45, 45]
    assert stack[6].thickness_m == pytest.approx(2 * ply) and sum(layer.thickness_m for layer in stack) == pytest.approx(14 * ply)
    assert len(layers(example()[0].spar)) == 8, "within the limit every ply stays a layer, the middle pair too"
    check_describable(wing)
    with pytest.raises(WingModelError, match="at most 13 layers through a part.*the spar layup makes 15"):
        check_describable(example(**{"spar.half_stack": [*WEB_14, 90]})[0])


# ----------------------------------------------------------------------------------------------- the model, Gmsh only

@pytest.fixture(scope="module")
def box_model():
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    wing, envelope = example()
    return build_wing_model(wing, envelope, COARSE, skins="box")


@needs_gmsh
def test_each_load_pattern_carries_what_it_says(box_model):
    model = box_model
    x, y = model.mesh.nodes[:, 0], model.mesh.nodes[:, 1]
    x_ac = model.wing.aerodynamics.aerodynamic_center * model.wing.geometry.chord_m
    aileron = model.envelope.aileron
    span = aileron.span_end_m - aileron.span_start_m
    expected = {"lift": (1.0, 0.0), "moment": (0.0, model.wing.geometry.half_span_m), "aileron lift": (span, 0.0), "aileron moment": (0.0, span)}
    assert tuple(model.patterns) == PATTERNS
    for name, (force, moment) in expected.items():
        f = model.patterns[name]
        assert f.sum() == pytest.approx(force, abs=1e-3 * max(force, 1))
        assert -(f * (x - x_ac)).sum() == pytest.approx(moment, abs=1e-3 * max(moment, 1))
    yy = np.linspace(0, 2.0, 200001)
    assert model.patterns["lift"] @ y == pytest.approx(np.trapezoid(schrenk_lift(yy, 2.0) * yy, yy), rel=1e-4)


@needs_gmsh
def test_the_box_keeps_only_what_lies_between_the_spars(box_model):
    model = box_model
    x_front, x_rear = model.section.spar_x_m
    centre = model.mesh.nodes[model.mesh.elements[:, :4]].mean(axis=1)
    skins = np.isin(model.part_of, SKINS)
    assert ((centre[skins, 0] > x_front) & (centre[skins, 0] < x_rear)).all()
    assert np.unique(model.mesh.elements).size == model.mesh.nodes.shape[0]  # no node is left without an element
    assert set(WEBS) <= set(model.part_of)


@needs_gmsh
def test_every_group_holds_one_layup_whose_elements_face_its_normal(box_model):
    model = box_model
    corners = model.mesh.nodes[model.mesh.elements[:, :4]]
    normals = np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1])
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    for group in model.groups:
        assert abs(group.normal @ group.reference) < 1e-12
        assert (normals[group.members] @ group.normal).min() > math.cos(math.radians(1.01 + 2.0))  # half a step, plus the tilt allowed


# ----------------------------------------------------------------------------------------------- solved, Gmsh and CalculiX

def thin_walled_box(wing):
    """The box at the skins' mid-surface as a thin-walled beam, written here without the model: its bending stiffness for a
    vertical load (with the section's product of inertia) and its Bredt torsion stiffness."""
    section = mid_surface_section(wing)
    x_front, x_rear = section.spar_x_m

    def stiffness(layup):
        A, _, _ = abd_matrices(layup.plies())
        a = np.linalg.inv(A)
        return 1 / a[0, 0], 1 / a[2, 2]  # the plies alone: a core carries no load in the plane
    skin_E, skin_G = stiffness(wing.skin)
    spar_E, spar_G = stiffness(wing.spar)
    walls = []
    for curve in (section.upper, section.lower):
        inside = curve[(curve[:, 0] >= x_front - 1e-12) & (curve[:, 0] <= x_rear + 1e-12)]
        walls += [(p, q, skin_E, skin_G) for p, q in zip(inside[:-1], inside[1:])]
    walls += [(np.array([x, top]), np.array([x, bottom]), spar_E, spar_G)
              for x, top, bottom in zip(section.spar_x_m, section.spar_top_m, section.spar_bottom_m)]
    EA = sum(E * np.linalg.norm(q - p) for p, q, E, _ in walls)
    xc = sum(E * np.linalg.norm(q - p) * (p[0] + q[0]) / 2 for p, q, E, _ in walls) / EA
    zc = sum(E * np.linalg.norm(q - p) * (p[1] + q[1]) / 2 for p, q, E, _ in walls) / EA
    Izz = Ixx = Ixz = 0.0
    for p, q, E, _ in walls:
        d, s, a = q - p, np.linalg.norm(q - p), p - (xc, zc)
        Izz += E * s * (a[1] ** 2 + a[1] * d[1] + d[1] ** 2 / 3)
        Ixx += E * s * (a[0] ** 2 + a[0] * d[0] + d[0] ** 2 / 3)
        Ixz += E * s * (a[0] * a[1] + (a[0] * d[1] + a[1] * d[0]) / 2 + d[0] * d[1] / 3)
    xs = np.linspace(x_front, x_rear, 20001)
    enclosed = np.trapezoid(np.interp(xs, *section.upper.T) - np.interp(xs, *section.lower.T), xs)
    flexibility = sum(np.linalg.norm(q - p) / G for p, q, _, G in walls)
    return Izz - Ixz**2 / Ixx, 4 * enclosed**2 / flexibility


@pytest.fixture(scope="module")
def solved(box_model, tmp_path_factory):
    if find_ccx() is None:
        pytest.skip("CalculiX not found")
    return run_wing_model(box_model, tmp_path_factory.mktemp("wing"))


@needs_gmsh
@needs_ccx
def test_a_fourteen_ply_web_is_solved_as_thirteen_layers(tmp_path):
    """CalculiX stops on a section of 14 layers (MAX_LAYERS); the joined pair keeps the web's stiffness and the solve goes through."""
    wing, envelope = example(**{"spar.half_stack": WEB_14})
    model = build_wing_model(wing, envelope, COARSE, skins="box")
    sections = model.deck.split("*SHELL SECTION")[1:]
    assert max(sum(", PLY, " in line or ", CORE_" in line for line in block.splitlines()[1:]) for block in sections) == MAX_LAYERS
    results = run_wing_model(model, tmp_path)
    assert results.point_layer.max() == MAX_LAYERS - 1 and np.isfinite(results.displacement["lift"]).all()


@needs_gmsh
@needs_ccx
def test_the_box_bends_and_twists_as_a_thin_walled_beam_of_the_same_walls(box_model, solved):
    model, results = box_model, solved
    EI, GJ = thin_walled_box(model.wing)
    L = model.wing.geometry.half_span_m
    y = np.linspace(0, L, 2001)
    lift = schrenk_lift(y, L)
    moment = np.array([np.trapezoid(np.where(y >= s, lift * (y - s), 0), y) for s in y])
    section = fe_section(model, results)
    front, rear = (np.unique(model.mesh.elements[model.mesh.element_sets[name]]) for name in WEBS)
    tip = np.abs(model.mesh.nodes[:, 1] - L) < 1e-9
    w = results.displacement["lift"][np.r_[front[tip[front]], rear[tip[rear]]], 2].mean()
    assert np.trapezoid(moment * (L - y), y) / w == pytest.approx(EI, rel=0.05)  # 1.5 % at 40 mm; the clamped root stiffens a little
    assert section.torsion_stiffness == pytest.approx(GJ, rel=0.07)  # 4 % at 40 mm, the root's warping held
    assert model.section.spar_x_m[0] < section.shear_center_m < model.section.spar_x_m[1]
    # The hand calculation works the same thin-walled box (ADR-0115 amendment 3), without the core's own small stiffness.
    hand = box_section(model.wing)
    assert hand.EI == pytest.approx(EI, rel=0.01) and hand.GJ == pytest.approx(GJ, rel=0.01)
    assert section.shear_center_m == pytest.approx(hand.shear_center_m, rel=0.02)  # 0.2 % at 40 mm


@needs_gmsh
@needs_ccx
def test_the_cases_and_their_checks_follow_the_hand_calculation_in_kind(box_model, solved):
    model, results = box_model, solved
    hand = analyze_wing(model.wing, model.envelope)
    fe = fe_cases(model, results, box_section(model.wing).shear_center_m)
    assert [c.case.number for c in fe] == [c.case.number for c in hand.cases]
    for c, h in zip(fe, hand.cases):
        assert c.applied_lift_N == pytest.approx(c.factors["lift"] + c.factors.get("aileron lift", 0.0)
                                                 * (model.envelope.aileron.span_end_m - model.envelope.aileron.span_start_m), rel=1e-3)
        assert np.sign(c.tip_deflection_m) == np.sign(h.tip_deflection)
        assert c.tip_deflection_m == pytest.approx(h.tip_deflection, rel=0.1)  # 2 % at 40 mm: both at mid-thickness
        assert {check.name for check in c.checks} == {"skin plies", "spar plies", "rib plies", "core shear"}
        assert min(check.margin_ultimate for check in c.root_checks) <= c.governing.margin_ultimate


@needs_gmsh
@needs_ccx
def test_panel_buckling_takes_each_bays_own_loads(box_model, solved):
    model, results = box_model, solved
    cases = buckling_cases(model)
    assert [c.number for c in cases] == [6, 7, 8, 9]  # the maneuver corners, two at each load factor with the same root moment
    found = panel_buckling(model, results, cases)
    assert [b.case.number for b in found] == [6, 7, 8, 9]
    up, down = found[0], found[2]
    assert up.part == "Upper skin" and down.part == "Lower skin"
    assert all(b.loads[0] < 0 for b in found)  # the bay that buckles is the one in compression
    hand = analyze_wing(model.wing, model.envelope).cases[5]
    skin = next(check for check in hand.checks if check.name == "skin buckling")
    assert up.factor == pytest.approx(skin.strength_ratio, rel=0.05)  # 1.30 times it when the bay's mean load was read
    loads = element_loads(model, results.stress["lift"], results)
    upper = model.part_of == "Upper skin"
    assert loads[upper, 0].mean() < 0 < loads[model.part_of == "Lower skin", 0].mean()


@pytest.mark.parametrize("cored", [True, False])
@pytest.mark.parametrize("half_stack", [[0, 45, -45, 0], [0, 0, 0, 0, 45, -45], [90, 90, 90, 0], [45, -45, -45, 45]])
def test_a_pressed_panel_of_any_length_buckles_as_the_hand_calculation_says(half_stack, cored):
    """From 1 to 60 widths long: the model's plate keeps the bending-twisting coupling the hand's drops, so it reads at or below it
    (12 % at most here), and never high: a series of 12 sines read 3.3 times too high at 40 widths."""
    wing, _ = example(**{"skin.half_stack": half_stack} | ({} if cored else {"skin.core_thickness": None, "skin.core_density": None,
                      "skin.core_modulus": None, "skin.core_shear_modulus": None, "skin.core_shear_strength": None}))
    skin, width = member_laminate(wing.skin), 0.18
    for widths in (1, 1.7, 2.78, 4, 4.99, 5.01, 7, 10, 12, 22, 40, 60):
        hand = skin_buckling_load(skin.D, width, widths * width, skin.core_shear)
        assert 0.88 < panel_factor(skin, widths * width, width, [-1, 0, 0]) / hand < 1.01, widths


@pytest.mark.parametrize("core", [None, 2.0, 1.0, 0.5, 0.2])  # the core's shear stiffness over the load the panel buckles at without one
@pytest.mark.parametrize("D", [(1, 1, 0.3, 0.35), (10, 1, 0.4, 0.5), (1, 10, 0.4, 0.5), (1, 1, 0.75, 0.8)])  # D11, D22, D12, D66
def test_the_load_of_a_bay_is_read_where_the_buckle_stands(D, core):
    """A pressed plate whose load falls along it as a lift's bending moment does, by its exact series, on spans of 3 to 22 widths with
    and without ribs, stiff in shear or on a soft core, whose buckle is short and stands at the root. On elements of 0.03 widths the
    reading is never 4 % above the exact load; the mean over a panel's width read up to 1.39 times it on a soft core."""
    D11, D22, D12, D66 = D
    D = np.array([[D11, D12, 0], [D12, D22, 0], [0, 0, D66]], dtype=float)
    shear = None if core is None else core * 2 * math.pi**2 * (math.sqrt(D11 * D22) + D12 + 2 * D66)
    laminate = types.SimpleNamespace(D=D, core_shear=shear)
    for span in (3.0, 6.0, 11.0, 22.0):
        load = lambda x: (1 - x / span) ** 2  # noqa: E731, B023
        for bay in (1.5, 2.78, span):
            count = min(int(24 * bay) + 20, 400)
            m = np.arange(1, count + 1) * math.pi / bay
            x = (np.arange(6 * count) + 0.5) * bay / (6 * count)
            slope = np.cos(np.outer(m, x)) * m[:, None]
            root = 1 / np.sqrt(bay / 2 * orthotropic_mode_stiffness(D, m, math.pi, shear))
            exact = 1 / np.linalg.eigvalsh((slope * load(x)) @ slope.T * bay / x.size * root[:, None] * root)[-1]
            rows = (np.arange(round(bay / 0.03)) + 0.5) * bay / round(bay / 0.03)
            read, tried = math.inf, set()
            for inside, _, half_wave in panel_readings(rows, bay, 1.0, bay / 2, 0.03):
                if half_wave not in tried:  # the first stretch of each size, at the root, has the largest load
                    tried.add(half_wave)
                    read = min(read, panel_factor(laminate, bay, 1.0, [-load(rows[inside]).mean(), 0, 0], half_wave, read))
            assert 0.75 < read / exact < 1.04, (span, bay, read / exact)


def test_a_load_alike_all_along_a_bay_buckles_it_as_its_own_series_says():
    """The ribs at a short bay's ends hold it, a sheared square one 1.75 times over an endless plate: the shorter stretches, which look for
    a load that falls along the bay, find nothing where it does not."""
    wing, _ = example()
    for layup in (wing.skin, wing.spar, wing.spar.model_copy(update={"half_stack_deg": (45, -45)})):
        laminate = member_laminate(layup)
        for bay in (0.6, 1.0, 1.5, 3.0, 7.0):
            rows = (np.arange(40) + 0.5) * bay * 0.1 / 40
            for loads in ([0, 0, 1], [0, 0, -1], [-1, 0, 0.3], [-1, 0, 1], [-1, 0, 0]):
                own = panel_factor(laminate, bay * 0.1, 0.1, loads)
                sizes = {half_wave for _, _, half_wave in panel_readings(rows, bay * 0.1, 0.1, bay * 0.05, 0.01)}
                assert min(panel_factor(laminate, bay * 0.1, 0.1, loads, half_wave) for half_wave in sizes) == pytest.approx(own, rel=1e-9), (bay, loads)


def test_a_bay_is_cut_into_stretches_and_no_place_is_lost():
    places = [(len(inside), middle) for inside, middle in stretches(np.array([0.1, 0.9, 1.1, 2.4]), 2.5, 1.0, 1.25)]
    assert places == [(1, pytest.approx(2.5 / 6)), (2, pytest.approx(1.25)), (1, pytest.approx(12.5 / 6))]


@needs_gmsh
@needs_ccx
def test_a_wing_without_ribs_buckles_near_its_root_where_the_hand_calculation_says(tmp_path):
    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    del data["geometry"]["rib_spacing"], data["rib"]
    wing, envelope = wing_from_dict(data)
    model = build_wing_model(wing, envelope, COARSE, skins="box")
    results = run_wing_model(model, tmp_path)
    hand = {c.case.number: c for c in analyze_wing(wing, envelope).cases}
    found = panel_buckling(model, results, buckling_cases(model))
    assert [b.part for b in found] == ["Upper skin", "Upper skin", "Lower skin", "Lower skin"]
    for b in found:
        skin = next(check for check in hand[b.case.number].checks if check.name == "skin buckling")
        assert b.factor == pytest.approx(skin.strength_ratio, rel=0.06) and b.station_m < 0.1  # 3.3 % above at the root's first stretch


@needs_gmsh
@needs_ccx
def test_a_short_wing_on_a_soft_core_buckles_no_higher_than_its_core_crimps_at_the_root(tmp_path):
    """Its buckle is a few centimetres long and stands at the root: under the mean load of a panel's width the check read it 1.1 times
    higher than the panel solved on its own, and that it would reach ultimate load."""
    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    del data["geometry"]["rib_spacing"], data["rib"]
    data["geometry"]["half_span"] = 1.1
    data["envelope"]["aileron"] |= {"span_start": 0.6, "span_end": 1.0}
    data["skin"] |= {"core_shear_modulus": 56.0, "core_modulus": 160.0}
    wing, envelope = wing_from_dict(data)
    model = build_wing_model(wing, envelope, 0.04, skins="box")
    results = run_wing_model(model, tmp_path)
    found = panel_buckling(model, results, buckling_cases(model))[0]
    assert found.part == "Upper skin" and found.station_m < 0.04 and found.margin_ultimate < 0 and found.short
    assert found.factor * -found.loads[0] <= member_laminate(wing.skin).core_shear and found.factor == pytest.approx(1.42, rel=0.03)


@needs_gmsh
@needs_ccx
def test_a_short_buckle_is_known_where_longer_ones_in_the_same_row_read_as_low(tmp_path):
    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    data["geometry"] |= {"chord": 0.25, "half_span": 0.3, "rib_spacing": 0.15}
    data["envelope"]["aileron"] |= {"span_start": 0.16, "span_end": 0.28}
    data["skin"] |= {"core_thickness": 3.0, "core_shear_modulus": 80.0, "core_modulus": 240.0}
    wing, envelope = wing_from_dict(data)
    model = build_wing_model(wing, envelope, 0.04, skins="box")
    found = panel_buckling(model, run_wing_model(model, tmp_path), buckling_cases(model))[0]
    assert found.part == "Upper skin" and found.short
    assert found.factor * -found.loads[0] == pytest.approx(member_laminate(wing.skin).core_shear, rel=0.02)  # its core's crimping


@needs_gmsh
@needs_ccx
def test_a_core_without_a_strength_or_read_nowhere_has_no_margin_and_a_foam_core_buckles_the_panels_at_its_crimping_load(box_model, solved, monkeypatch):
    """The same solve read twice (ADR-0117 amendment 4): the core's margin follows its stated strength, and the panels' loads on a skin
    whose core is a light foam's, a twentieth as stiff in shear, buckle it at the load its shear carries and no more."""
    model, center = box_model, box_section(box_model.wing).shear_center_m

    def with_core(**changes):
        skin = model.wing.skin.model_copy(update={"core": model.wing.skin.core.model_copy(update=changes)})
        return dataclasses.replace(model, sections=[dataclasses.replace(s, layup=skin) if s.transverse is not None else s for s in model.sections],
                                   parts={name: dataclasses.replace(part, stack=skin) if part.layup == "skin" else part for name, part in model.parts.items()})
    margin = lambda case: next(check.margin_ultimate for check in case.checks if check.name == "core shear")  # noqa: E731
    given, doubled = fe_cases(model, solved, center), fe_cases(with_core(shear_strength_Pa=3e6), solved, center)
    assert [margin(c) + 1 for c in doubled] == pytest.approx([2 * (margin(c) + 1) for c in given])
    assert all(check.name != "core shear" for c in fe_cases(with_core(shear_strength_Pa=None), solved, center) for check in c.checks)
    foam = with_core(shear_modulus_Pa=15e6)
    crimps = member_laminate(foam.parts["Upper skin"].stack).core_shear
    soft, stiff = (panel_buckling(m, solved, buckling_cases(m))[0] for m in (foam, model))
    assert soft.factor < 0.25 * stiff.factor and soft.factor * -min(soft.loads[:2]) <= crimps * (1 + 1e-9)
    monkeypatch.setattr(wing_model, "CROSSING", 100.0)  # as on a wing so short between its ribs that all its core lies beside a crossing
    assert wing_model.core_unread(model) == pytest.approx(1.0)
    assert all(check.name != "core shear" for c in fe_cases(model, solved, center) for check in (*c.checks, *c.root_checks)), "no margin, not an endless one"


@needs_gmsh
@needs_ccx
def test_the_first_modes_and_the_flutter_strip(box_model, solved, tmp_path):
    model = box_model
    modes = run_modes(model, tmp_path)
    assert modes.modes[0].kind == "bending"
    hand = box_section(model.wing).first_bending_frequency_Hz
    assert modes.modes[0].frequency_Hz == pytest.approx(hand, rel=0.05)  # 0.3 % at 40 mm; the model has the ribs' mass too
    assert any(mode.kind == "torsion" for mode in modes.modes)
    strip = typical_section(model, fe_section(model, solved), modes)
    assert isinstance(strip, TypicalSection) and -1 < strip.elastic_axis < 1
    assert flutter_speed(strip, 1.225).speed_m_s > model.envelope.speeds.flutter
    assert read_modes(model, (tmp_path / "wing-modes.dat").read_text(), modes.solve_seconds).modes == modes.modes


def test_the_k_method_meets_a_p_k_solution_with_theodorsens_exact_function():
    """An independent check of wing/flutter.py: the p-k method, written here, with C(k) from the Hankel functions. Both find
    the speed at which the damping is zero, where the two methods are the same equations; only C(k) differs."""
    from scipy.special import hankel2

    def exact(k):
        return hankel2(1, k) / (hankel2(1, k) + 1j * hankel2(0, k))

    for k, value in ((0.1, 0.8319 - 0.1723j), (0.3, 0.6650 - 0.1793j), (1.0, 0.5394 - 0.1003j)):
        assert abs(exact(k) - value) < 6e-5  # the values the engine's test keeps

    a, x, r2, sigma, mu = -0.2, 0.1, 6 / 25, 0.4, 20.0
    M, K = np.array([[1, x], [x, r2]]), np.diag([sigma**2, r2])

    def roots(U):
        out = []
        for guess in (sigma, 1.0):
            w = guess
            for _ in range(300):
                k = w / U
                C = exact(k)
                Q = np.array([[1 - 2j * C / k, -(a + 1j / k + 2 * C / k**2 + 1j * C * (1 - 2 * a) / k)],
                              [-a + 2j * (a + 0.5) * C / k, 0.125 + a * a - 1j * (0.5 - a) / k + 2 * (a + 0.5) * C / k**2
                               + 1j * (a + 0.5) * (1 - 2 * a) * C / k]])
                p = np.sqrt(np.linalg.eigvals(-np.linalg.solve(M, K - (k * U) ** 2 / mu * Q)).astype(complex))
                p = np.where(p.imag < 0, -p, p)
                j = int(np.argmin(np.abs(p.imag - w)))
                if abs(p[j].imag - w) < 1e-12:
                    break
                w = (w + p[j].imag) / 2
            out.append(p[j])
        return out
    speeds = np.linspace(1.5, 2.6, 221)
    damping = np.array([[root.real for root in roots(U)] for U in speeds])
    crossing = next(i for i in range(1, len(speeds)) if (damping[i - 1] < 0).all() and (damping[i] >= 0).any())
    branch = int(np.argmax(damping[crossing]))
    t = -damping[crossing - 1, branch] / (damping[crossing, branch] - damping[crossing - 1, branch])
    pk = speeds[crossing - 1] + t * (speeds[crossing] - speeds[crossing - 1])
    strip = TypicalSection(1.0, a, x, math.sqrt(r2), mu * math.pi, sigma / (2 * math.pi), 1 / (2 * math.pi))
    assert flutter_speed(strip, 1.0).speed_m_s == pytest.approx(pk, rel=0.01)  # 2.170 against 2.184


# ----------------------------------------------------------------------------------------------- spar caps and zones (ADR-0125)

@pytest.fixture(scope="module")
def capped_model():
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    wing, envelope = example(spar_caps=CAPS)
    return build_wing_model(wing, envelope, COARSE, skins="box")


@needs_gmsh
def test_a_capped_box_keeps_the_caps_outer_halves_and_offsets_the_skin_to_the_caps(capped_model):
    """The box keeps each cap whole, its outer half too, as the hand calculation counts it, and no skin outside the webs; the skin,
    thicker than the caps, is offset so that its mid-surface lies half its thickness inside the airfoil (the caps' lies there)."""
    model = capped_model
    wing = model.wing
    edges = wing.cap_edges_m
    centre = model.mesh.nodes[model.mesh.elements[:, :4]].mean(axis=1)
    caps, skin = model.kind_of == "cap", model.kind_of == "skin"
    assert centre[caps, 0].min() < edges[0] + 0.03 and centre[caps, 0].max() > edges[3] - 0.03
    assert ((centre[skin, 0] > edges[1]) & (centre[skin, 0] < edges[2])).all()
    sections = {section.kind: section for section in model.sections}
    assert set(sections) == {"cap", "skin", "spar", "rib"} and len(model.sections) == 4
    thickness = wing.skin.fiber_thickness_m + wing.skin.core_thickness_m
    assert sections["skin"].offset == pytest.approx((thickness / 2 - reference_depth(wing)) / thickness)
    assert sections["cap"].offset == sections["spar"].offset == sections["rib"].offset == 0.0
    shells = [line for line in model.deck.splitlines() if line.startswith("*SHELL SECTION")]
    assert sum("OFFSET=" in line for line in shells) == sum(model.sections[g.section].kind == "skin" for g in model.groups)
    assert "*ELSET, ELSET=UPPER_FRONT_SPAR_CAP" in model.deck and "*ELSET, ELSET=LOWER_SKIN_BETWEEN_THE_CAPS" in model.deck
    for group in model.groups:
        assert (model.section_of[group.members] == group.section).all()
    # The airload goes on the caps and the skin between them, from the front cap's fore edge to the rear cap's aft edge.
    x, f = model.mesh.nodes[:, 0], model.patterns["lift"]
    assert f.sum() == pytest.approx(1.0, abs=1e-3) and x[f != 0].min() == pytest.approx(edges[0], abs=1e-9)
    assert x[f != 0].max() == pytest.approx(edges[3], abs=1e-9)


@pytest.fixture(scope="module")
def capped_solved(capped_model, tmp_path_factory):
    if find_ccx() is None:
        pytest.skip("CalculiX not found")
    return run_wing_model(capped_model, tmp_path_factory.mktemp("capped"))


@needs_gmsh
@needs_ccx
def test_a_capped_box_bends_and_twists_as_the_hand_calculations_box(capped_model, capped_solved):
    """ADR-0125's test of the offsets: the capped box's bending and torsion stiffness and shear center by the model, against the
    hand calculation's section (2026-11-20, 40 mm: 0.3 %, 4.3 % and 0.34 mm; the plain box at 40 mm the same day 2.0 %, 4.2 % and
    0.22 mm; with the offsets left out the capped box was 13 %, 28 % and 2.6 mm off)."""
    model, results = capped_model, capped_solved
    L = model.wing.geometry.half_span_m
    y = np.linspace(0, L, 2001)
    lift = schrenk_lift(y, L)
    moment = np.array([np.trapezoid(np.where(y >= s, lift * (y - s), 0), y) for s in y])
    front, rear = (np.unique(model.mesh.elements[members]) for members in web_elements(model))
    tip = np.abs(model.mesh.nodes[:, 1] - L) < 1e-9
    w = results.displacement["lift"][np.r_[front[tip[front]], rear[tip[rear]]], 2].mean()
    hand = box_section(model.wing)
    section = fe_section(model, results)
    assert np.trapezoid(moment * (L - y), y) / w == pytest.approx(hand.EI, rel=0.02)
    assert section.torsion_stiffness == pytest.approx(hand.GJ, rel=0.05)  # the clamped root holds the box's warping, as on the plain box
    assert section.shear_center_m == pytest.approx(hand.shear_center_m, abs=0.5e-3)


@pytest.fixture(scope="module")
def zoned(tmp_path_factory):
    if gmsh_available() is None or find_ccx() is None:
        pytest.skip("Gmsh or CalculiX is not available")
    wing, envelope = example(**ZONED)
    model = build_wing_model(wing, envelope, COARSE, skins="box")
    return model, run_wing_model(model, tmp_path_factory.mktemp("zoned"))


@needs_gmsh
@needs_ccx
def test_zones_give_each_stretch_its_own_section_and_the_cases_follow_the_hand_calculation(zoned):
    model, results = zoned
    wing = model.wing
    stacks = {(section.kind, section.layup.half_stack_deg) for section in model.sections}
    assert stacks == {("cap", (0, 0, 0, 45, -45, 0)), ("cap", (0, 0, 45, -45, 0)), ("skin", (0, 45, -45, 0)), ("skin", (0, 45, -45)),
                      ("spar", (45, -45, 0, 0)), ("rib", (45, -45))}
    outer_cap = next(s for s in model.sections if s.kind == "cap" and len(s.layup.half_stack_deg) == 5)
    assert outer_cap.offset < 0  # thinner than the root's cap: its mid-surface lies nearer the airfoil than the reference
    hand = analyze_wing(wing, model.envelope)
    fe = fe_cases(model, results, box_section(wing).shear_center_m)
    for c, h in zip(fe, hand.cases):
        assert c.tip_deflection_m == pytest.approx(h.tip_deflection, rel=0.02)  # 0.3 % at 40 mm
    # A rib bay that a zone's edge crosses is a panel per stretch, each of its own layup.
    panels = {(part, round(middle, 3)) for part, _, _, _, middle in bays(model)}
    assert {("Upper skin, between the caps, root to 70 %", 1.25), ("Upper skin, between the caps, 70 % to tip", 1.25)} <= panels
    found = panel_buckling(model, results, buckling_cases(model))
    assert found and all(np.isfinite(b.factor) for b in found)
