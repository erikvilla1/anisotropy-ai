"""The rows the direct route's reply is written from (ADR-0248): made-up cases, each checked by a formula worked here."""

import math

import pytest
from anisotropy_engine.bolted import Bolted, bolted_report, describe_bolted, one_bolt
from anisotropy_engine.joint import Joint, describe_joint, joint_report
from anisotropy_engine.plies import plies_report
from anisotropy_engine.plies_description import describe_plies

from anisotropy_api.direct_rows import BOLT, WHOLE, WIDTH, rows_of


def entries(text):
    out = []
    for line in text.split(";"):
        path, value, *unit = line.split()
        try:
            value = float(value)
        except ValueError:
            pass
        out.append({"path": path, "value": value, "unit": " ".join(unit) or None})
    return out


def rows(kind, text):
    stated = entries(text)
    report = {"bonded_joint": lambda: joint_report(Joint(describe_joint(None, stated, whole=True))), "bolted_joint": lambda: bolted_report(Bolted(describe_bolted(None, stated, whole=True))),
              "laminate": lambda: plies_report(describe_plies(None, stated, whole=True))}[kind]()
    found = rows_of(kind, report, "s1")
    assert len({row.id for row in found}) == len(found) == len({row.name for row in found})  # one id and one name each
    assert all(row.id.startswith("s1.") for row in found)
    return {row.id[3:]: row for row in found}


LAP = "adherends.load_in.modulus 68 GPa; adherends.load_out.modulus 68 GPa; steps.count 1; steps.1.length 27 mm; steps.1.load_in_thickness 2.3 mm; steps.1.load_out_thickness 2.3 mm; adhesives.count 1; adhesives.1.shear_modulus 820 MPa; adhesives.1.thickness 0.22 mm; applied.force 7 kN; applied.width 33 mm"


def test_a_lap_names_the_load_on_the_whole_joint_and_on_its_width_apart():
    found = rows("bonded_joint", LAP + "; adhesives.1.shear_strength 36 MPa")
    exponent = math.sqrt(820 / 0.22 * 2 / (68000 * 2.3))
    average, half = 7000 / 33 / 27, exponent * 27 / 2
    peak = average * half / math.tanh(half)
    assert found["step1_exponent"].value == pytest.approx(exponent, rel=1e-6)
    assert found["average_shear"].value == pytest.approx(average, rel=1e-6)
    assert found["peak_shear"].value == pytest.approx(peak, rel=1e-6)
    assert found["shear_at_start"].value == pytest.approx(found["shear_at_end"].value, rel=1e-6)
    assert found["limit_reserve_factor"].value == pytest.approx(36 / peak, rel=1e-6)
    assert found["limit_margin"].value == pytest.approx(36 / peak - 1, rel=1e-6)
    assert (found["limit_total"].of, found["limit_load"].of) == (WHOLE, WIDTH)
    assert found["limit_total"].value == pytest.approx(found["limit_load"].value * 33, rel=1e-6)
    assert (found["limit_total"].unit, found["limit_load"].unit) == ("N", "N/mm")


def test_a_lap_with_no_strength_offers_no_limit_and_no_margin():
    found = rows("bonded_joint", LAP)
    assert not [key for key in found if "limit" in key or "margin" in key or "reserve" in key or "first" in key]


def test_a_double_lap_says_what_each_of_its_two_bonds_passes():
    found = rows("bonded_joint", "middle load_in; " + LAP)
    assert found["load_each_bond"].value == pytest.approx(7000 / 33 / 2, rel=1e-6)
    assert found["peak_place"].value == "at the end of the overlap where the outer parts stop"  # the middle one is the less stiff, and carries all of the load there
    assert found["stress_load_out"].value == pytest.approx(7000 / 33 / 4.6, rel=1e-6)


BOLTS = "units mm-MPa; shear single; members.inner.thickness 3.4 mm; members.inner.bearing_strength 510 MPa; members.outer.thickness 3.4 mm; bolt.diameter 7 mm; bolt.hole_diameter 7 mm; bolt.shear_strength 290 MPa; rows.count 1; rows.1.bolts 4; layout.width 120 mm; stiffness.method equal; concentration.method none; applied.force 22 kN"


def test_bolts_name_the_whole_joints_load_and_one_bolts_apart():
    found = rows("bolted_joint", BOLTS)
    shear, bearing = 290 * math.pi * 49 / 4, 510 * 7 * 3.4
    assert found["bolt_load"].value == pytest.approx(5500) and found["bolt_load"].of == BOLT
    assert found["load_total"].value == pytest.approx(22000) and found["load_total"].of == WHOLE
    assert found["bolt_shear_per_bolt"].value == pytest.approx(shear) and found["bolt_shear_total"].value == pytest.approx(4 * shear)
    assert found["bearing_inner_per_bolt"].value == pytest.approx(bearing) and found["bearing_inner_total"].value == pytest.approx(4 * bearing)
    assert found["first"].value == "shear of the bolts" and "could be checked" in found["first"].name  # the other plate's bearing is not stated


def test_a_stated_factor_is_counted_once_and_the_margin_without_it_is_not_on_offer():
    plain, held = rows("bolted_joint", BOLTS), rows("bolted_joint", BOLTS + "; safety.factor 1.4")
    ratio = 4 * 290 * math.pi * 49 / 4 / 22000
    assert plain["bolt_shear_margin"].value == pytest.approx(ratio - 1) and "no factor of safety counted" in plain["bolt_shear_margin"].name
    assert held["bolt_shear_margin"].value == pytest.approx(ratio / 1.4 - 1) and "factor of 1.4 counted" in held["bolt_shear_margin"].name
    assert held["allowed_total"].value == pytest.approx(ratio * 22000 / 1.4)
    assert not [row.name for row in held.values() if "no factor of safety" in row.name]


PLIES = "units mm-MPa; laminate.layup [0]4; laminate.ply_thickness 0.19 mm; strip.width 21 mm; laminate.E1 118 GPa; laminate.E2 8 GPa; laminate.G12 4.1 GPa; laminate.nu12 0.29; laminate.F1t 1650 MPa; applied.force 9 kN"


def test_a_laminate_all_one_way_is_its_own_ply():
    found = rows("laminate", PLIES)
    stress = 9000 / 21 / 0.76
    assert found["Ex"].value == pytest.approx(118) and found["thickness"].value == pytest.approx(0.76)
    assert found["ply0_fibre"].value == pytest.approx(stress) and found["strain_x"].value == pytest.approx(stress / 118000)
    assert found["first_total"].value == pytest.approx(1650 * 21 * 0.76 / 1000) and found["first_total"].unit == "kN"
    assert found["first_margin"].value == pytest.approx(1650 / stress - 1)


def test_a_laminates_factor_is_counted_in_its_margin_and_its_reserve_factor_alike():
    found = rows("laminate", PLIES + "; check.factor 1.5")
    assert found["first_reserve_factor"].value == pytest.approx(1650 / (9000 / 21 / 0.76) / 1.5)
    assert found["first_margin"].value == pytest.approx(found["first_reserve_factor"].value - 1)
    assert "factor of 1.5 counted" in found["first_margin"].name


def test_a_strength_the_plies_go_towards_and_nobody_stated_is_said_in_the_name():
    found = rows("laminate", PLIES.replace("[0]4", "[0/90]s"))
    assert "counting only the strengths stated" in found["first_total"].name
    assert "counting only the strengths stated" not in rows("laminate", PLIES)["first_total"].name


def test_a_value_nothing_was_stated_for_gives_no_row():
    found = rows("laminate", "units mm-MPa; laminate.layup [0/90]s; laminate.ply_thickness 0.2 mm; laminate.E1 118 GPa; laminate.E2 8 GPa; laminate.nu12 0.29")
    assert "Ex" in found and "Gxy" not in found and not [key for key in found if key.startswith(("first", "section", "ply"))]


def test_one_bolt_gives_its_own_loads_and_nothing_of_the_joint():
    table = {"units": "US", "shear": "single", "members": {"inner": {"thickness": 0.08, "bearing_strength": 100.0}, "outer": {"thickness": 0.05, "bearing_strength": 70.0}},
             "bolt": {"diameter": 0.25, "shear_strength": 40.0}, "applied": {"force": 7000.0}, "safety": {"factor": 1.5}}
    rows = {row.id: row for row in rows_of("one_bolt", one_bolt(table), "s2")}
    assert set(rows) == {"s2.bolt_shear_per_bolt", "s2.bearing_inner_per_bolt", "s2.bearing_outer_per_bolt", "s2.least_per_bolt", "s2.least_by"}
    least = rows["s2.least_per_bolt"]
    assert least.value == pytest.approx(0.25 * 0.05 * 70000) and (least.unit, least.of) == ("lb", BOLT)
    assert "counting only what could be checked" in least.name and "no factor of safety" in least.name
    assert rows["s2.least_by"].value == "bearing in the plate the load leaves through"


def test_a_hole_with_no_width_stated_is_said_not_to_be_counted_in_every_strength():
    text = PLIES.replace("strip.width 21 mm", "strip.hole 5 mm").replace("applied.force 9 kN", "applied.sx 400 MPa")
    strengths = [row.name for key, row in rows("laminate", text).items() if key.startswith(("first", "last", "max_")) or key.endswith("_fails")]
    assert strengths and all("with the hole not counted" in name for name in strengths)
    assert not [row.name for row in rows("laminate", text.replace("strip.hole 5 mm", "strip.hole 5 mm; strip.width 21 mm")).values() if "hole not counted" in row.name]
