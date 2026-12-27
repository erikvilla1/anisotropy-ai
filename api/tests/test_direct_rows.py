"""The rows the direct route's reply is written from (ADR-0248): made-up cases, each checked by a formula worked here."""

import math

import pytest
from anisotropy_engine.bolted import Bolted, bolted_report, describe_bolted, one_bolt
from anisotropy_engine.joint import Joint, describe_joint, joint_report
from anisotropy_engine.plies import plies_report
from anisotropy_engine.plies_description import describe_plies

from anisotropy_api.direct_rows import BOLT, HALF, HALF_BOLT, WHOLE, WIDTH, results_of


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


def results(kind, text):
    stated = entries(text)
    report = {"bonded_joint": lambda: joint_report(Joint(describe_joint(None, stated, whole=True))), "bolted_joint": lambda: bolted_report(Bolted(describe_bolted(None, stated, whole=True))),
              "laminate": lambda: plies_report(describe_plies(None, stated, whole=True))}[kind]()
    return results_of(kind, report, "s1")


def rows(kind, text):
    found = results(kind, text).rows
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
    assert not [row.name for row in held.values() if "no factor of safety" in row.name and row.of != BOLT]  # what one bolt carries has none in it, and says so
    assert "no factor of safety" in held["bolt_shear_per_bolt"].name
    assert "factor of 1.4 counted, counting only what could be checked" in held["allowed_total"].name  # the other plate's bearing is not stated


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
    rows = {row.id: row for row in results_of("one_bolt", one_bolt(table), "s2").rows}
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


STRONG = "; adhesives.1.shear_strength 36 MPa; adherends.load_in.tension_strength 400 MPa; adherends.load_out.tension_strength 400 MPa"


def surface(load):
    """The largest stress at a strap's surface, in MPa, by Goland and Reissner's moment at the end of a 27 mm lap of 2.3 mm straps, 68 GPa: a rough check of the bending."""
    t, c, E, nu = 2.3, 13.5, 68000.0, 0.0  # a strap that bends as a beam, as the report's does
    u = math.sqrt(3 * (1 - nu**2) / 2) / t * math.sqrt(load / (t * E))
    k = math.cosh(u * c) / (math.cosh(u * c) + 2 * math.sqrt(2) * math.sinh(u * c))
    return load / t * (1 + 3 * k)


def test_what_fails_first_in_a_lap_counts_the_bending_and_not_the_bond_held_flat():
    found = rows("bonded_joint", LAP.replace("7 kN", "60 kN") + STRONG + "; adhesives.1.plastic_strain 0.1")
    assert found["first"].value.startswith("the part the load") and "bending from the offset" in found["first_load"].name
    assert surface(found["first_load"].value) == pytest.approx(400, rel=0.05)
    assert found["first_load"].value < found["failure_load"].value / 2 and "with the bond held flat" in found["failure_load"].name
    assert "s1.first_load" in found["failure_load"].beside and "s1.first_margin" in found["failure_margin"].beside
    assert found["first_total"].value == pytest.approx(found["first_load"].value * 33) and "of the ways that could be checked" in found["first"].name  # no peel strength


def test_peel_that_comes_first_is_said_beside_every_margin_that_is_higher():
    found = rows("bonded_joint", LAP + STRONG + "; adhesives.1.peel_strength 40 MPa")
    assert found["first"].value == "the adhesive in peel" and found["first_margin"].value < 0 < found["limit_margin"].value
    assert {"s1.first_margin", "s1.first", "s1.bent_limit_margin"} == set(found["limit_margin"].beside)
    assert not found["first_margin"].beside and found["bent_peel"].value > 40
    assert found["peak_shear"].beside == ("s1.bent_peak_shear",) and found["bent_peak_shear"].value > found["peak_shear"].value


def test_a_joint_whose_bending_is_not_worked_says_the_bond_is_held_flat_and_what_is_left_out():
    text = LAP.replace("7 kN", "-7 kN") + "; adhesives.1.shear_strength 36 MPa"
    found = results("bonded_joint", text)
    assert all("with the bond held flat" in row.name for row in found.rows if row.carries)
    assert any("bending from the offset" in one and "peel" in one for one in found.not_checked) and "buckling" in found.not_checked
    assert any("no strength is stated" in one for one in found.not_checked)


def test_two_loads_at_once_and_a_shear_load_are_named_as_what_they_are():
    sheared = LAP + "; adhesives.1.shear_strength 36 MPa; adherends.load_in.shear_modulus 26 GPa; adherends.load_out.shear_modulus 26 GPa; applied.shear 100 N/mm"
    both, alone = rows("bonded_joint", sheared), rows("bonded_joint", sheared.replace("; applied.force 7 kN; applied.width 33 mm", ""))
    assert "growing together" in both["limit_load"].name and both["limit_shear"].value / both["limit_load"].value == pytest.approx(100 / (7000 / 33))
    assert alone["load"].name.startswith("Shear load") and alone["limit_load"].name.startswith("The shear load at which")
    assert "shear stress" in alone["stress_load_in"].name and "along the load" not in alone["stress_load_in"].name


def test_parts_and_adhesives_of_one_name_are_told_apart():
    named = LAP.replace("load_out.modulus 68", "load_out.modulus 70") + STRONG.replace("load_out.tension_strength 400", "load_out.tension_strength 250") + "; adherends.load_in.name aluminium; adherends.load_out.name aluminium"
    found = rows("bonded_joint", named)
    assert "the part the load comes in through" in found["stiffness_load_in"].name and "the part the load leaves through" in found["stiffness_load_out"].name
    assert "the part the load leaves through" in str(found["bent_break_load_out_load"].name)
    two = rows("bonded_joint", LAP.replace("adhesives.count 1", "adhesives.count 2") + "; adhesives.2.shear_modulus 820 MPa; adhesives.2.thickness 0.4 mm; adhesives.1.name FM73; adhesives.2.name FM73")
    assert "FM73 (adhesive 1)" in two["adhesive1_peak_shear"].name and "FM73 (adhesive 2)" in two["adhesive2_peak_shear"].name


def test_half_of_a_joint_is_never_called_the_whole():
    half = rows("bolted_joint", BOLTS.replace("shear single", "shear double") + "; applied.on half")
    whole = rows("bolted_joint", BOLTS.replace("shear single", "shear double").replace("22 kN", "44 kN"))
    assert (half["load_total_half"].value, half["load_total_half"].of) == (pytest.approx(22000), HALF) and half["load_total"].value == pytest.approx(44000)
    assert half["bolt_load_half"].of == HALF_BOLT and half["bolt_load"].value == pytest.approx(11000)
    for key in ("load_total", "bolt_load", "first_total", "first_load", "bolt_shear_per_bolt", "bearing_inner_total"):
        assert half[key].value == pytest.approx(whole[key].value) and half[key].of == whole[key].of


def test_bolts_with_no_width_stated_have_the_load_the_joint_fails_at():
    found = rows("bolted_joint", BOLTS.replace("layout.width 120 mm; ", "") + "; safety.factor 1.5")
    assert found["first_total"].value == pytest.approx(4 * 290 * math.pi * 49 / 4) and found["allowed_total"].value == pytest.approx(found["first_total"].value / 1.5)
    assert "first_load" not in found and found["load_total"].value == pytest.approx(22000)


def test_what_was_not_checked_and_assumed_comes_with_the_rows():
    found = results("bolted_joint", BOLTS)
    assert any("bearing in the plate the load leaves through" in one for one in found.not_checked) and any("held flat" in one for one in found.assumptions)
    pushed = results("laminate", PLIES.replace("9 kN", "-9 kN") + "; laminate.F1c 1100 MPa")
    assert "buckling" in pushed.not_checked and pushed.assumptions


ACROSS = PLIES.replace("strip.width 21 mm; ", "") + "; laminate.F1c 1100 MPa; laminate.F2t 45 MPa; laminate.F2c 180 MPa; laminate.F6 80 MPa"


def test_a_laminate_loaded_across_is_named_by_its_own_directions():
    found = rows("laminate", ACROSS.replace("applied.force 9 kN", "applied.Ny 20 N/mm"))
    assert found["Ex"].value == pytest.approx(118) and "0° direction" in found["Ex"].name and not [row.name for row in found.values() if "along the load" in row.name]
    assert found["section_y"].value == pytest.approx(20 / 0.76) and found["strain_y"].value == pytest.approx(20 / 0.76 / 8000)
    assert found["first_load_y"].value == pytest.approx(45 * 0.76) and "90° direction" in found["first_load_y"].name and "first_load" not in found


def test_two_loads_on_a_laminate_say_that_they_grow_together():
    found = rows("laminate", ACROSS.replace("[0]4", "[0/90]s").replace("applied.force 9 kN", "applied.Nx 50 N/mm; applied.Ny 150 N/mm"))
    assert found["first_load_y"].value == pytest.approx(3 * found["first_load"].value)
    assert all("growing together" in found[key].name for key in ("first_load", "first_load_y", "first_stress", "last_load"))


def test_the_failure_index_is_not_on_offer_where_a_factor_is_stated():
    assert "no factor of safety" in rows("laminate", PLIES)["index"].name and "index" not in rows("laminate", PLIES + "; check.factor 1.5")


def test_a_hole_with_a_width_says_that_the_peak_at_its_edge_is_not_counted():
    found = rows("laminate", PLIES + "; strip.hole 5 mm")
    assert all("peak at the hole's edge not counted" in row.name for key, row in found.items() if row.carries)
    assert "away from the hole" in found["ply0_fibre"].name


def test_the_most_carried_says_where_nothing_more_is_carried_after_the_first_ply():
    assert "which is where the first ply fails" in rows("laminate", PLIES)["last_total"].name


UNLOADED = "; ".join(one for one in ACROSS.split("; ") if not one.startswith("applied."))


def test_a_temperature_change_with_no_expansions_stated_gives_no_stress_and_no_strength():
    """[0/90]s cooled by 250 K: with expansions of -0.3 and 28e-6 the cooling alone cracks the 90° plies, so no strength may be shown as having it in it."""
    text = UNLOADED.replace("[0]4", "[0/90]s") + "; applied.sx 100 MPa; temperature.change -250 K"
    found = results("laminate", text)
    keys = {row.id[3:] for row in found.rows}
    assert "Ex" in keys and not [key for key in keys if key.startswith(("first", "ply", "strain", "index", "max_", "tsai_"))]
    assert not any("with the stress of the temperature change in it" in row.name for row in found.rows)
    assert any("expansion" in words for words in found.not_checked)
    stated = rows("laminate", text.replace("-250 K", "-20 K") + "; laminate.alpha1 -0.3e-6 1/K; laminate.alpha2 28e-6 1/K")
    assert "with the stress of the temperature change in it" in stated["first"].name


def test_the_peak_at_a_hole_says_which_way_the_laminate_is_pulled():
    text = UNLOADED.replace("[0]4", "[90]4") + "; applied.{} 100 MPa; strip.width 60 mm; strip.hole 6 mm"
    found = rows("laminate", text.format("sx"))
    assert all("pulled along the 0° direction, x" in found[key].name for key in ("hole_wide", "hole_strip"))
    assert found["hole_wide"].value == pytest.approx(1 + math.sqrt(2 * (math.sqrt(8 / 118) - 0.29 * 8 / 118) + 8 / 4.1))
    across = results("laminate", text.format("sy"))  # the peak is known for a pull along x alone, and what is left out is said
    assert not [row.id for row in across.rows if "hole_" in row.id]
    assert any("not along x alone" in words for words in across.not_checked)


@pytest.mark.parametrize("load", ["applied.force 10 kN", "applied.sx -80 MPa; applied.sy 50 MPa"])
def test_a_load_the_laminate_still_asks_about_is_in_no_result_and_that_is_said(load):
    """Cooled by 120 K, the strains and the plies' stresses the engine holds are the cooling's alone until it knows the load."""
    text = UNLOADED.replace("[0]4", "[0/90]s") + "; laminate.alpha1 -0.5e-6 1/K; laminate.alpha2 28e-6 1/K; temperature.change -120 K; "
    found = results("laminate", text + load)
    keys = {row.id.partition(".")[2] for row in found.rows}
    if "sx" in load:  # both ways said: the load is in the results
        assert "ply0_fibre" in keys and not any("in no result here" in words for words in found.not_checked)
        return
    assert "Ex" in keys and not [key for key in keys if key.startswith(("first", "last", "ply", "strain", "stretch"))]
    assert any("the load stated, which is in no result here" in words for words in found.not_checked)
    assert "ply0_fibre" in rows("laminate", text + load + "; strip.width 25 mm")


def test_a_failure_that_is_not_given_is_said():
    text = UNLOADED.replace("[0]4", "[0/90]s") + "; applied.sx 100 MPa"
    assert not any("as not every value needed" in words for words in results("laminate", text).not_checked)
    bare = results("laminate", "; ".join(one for one in text.split("; ") if not one.startswith("laminate.F")))
    assert not [row for row in bare.rows if row.id.partition(".")[2].startswith(("first", "last"))]
    assert any("first ply fails" in words and "as not every value needed" in words for words in bare.not_checked)
