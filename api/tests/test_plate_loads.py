"""A load on a plate keeps its unit in a plan and in a proposal the model writes (ADR-0101 amendment 20). Right answers are from the units' definitions."""

from __future__ import annotations

from decimal import Decimal

import pytest
from anisotropy_api import planner, setup_tools
from anisotropy_api.plate_loads import load_question, load_reason
from anisotropy_api.plate_proposals import plate_guard

FORM = {"test": "plate", "units": "mm-MPa", "width": "200", "length": "300", "hole_diameter": "20", "tab_length": "40"}
PLATE = {"form": FORM, "plate": {"supports": [], "loads": [], "regions": []}}
OFFER = {"regions": [{"name": n, "kind": "edge"} for n in ("Edge-Left", "Edge-Right", "Edge-Top", "Edge-Bottom", "Hole")] + [{"name": "Face", "kind": "area"}],
         "here": [], "force_unit": "N", "stress_unit": "MPa", "size": {"x": 200.0, "y": 300.0, "unit": "mm"}}
LBF, INCH = 4.4482216152605, 0.0254


def planned(text, value, unit, region="Edge-Right", tool="force", content=PLATE):
    args = {"region": region, "value": value, "unit": unit, **({"sense": "tension"} if tool == "force" else {"distribution": "uniform"})}
    raw = {"steps": [{"tool": tool, "args": args, "quote": text, "derived": None}], "question": None, "unread": []}
    return planner.check_plan(raw, text, content)


def guarded(text, value, unit, region="Edge-Right", kind="force", **offer):
    load = {"region": region, "kind": kind, "direction": None, "sense": "tension" if kind == "force" else "as_signed", "value": value, "unit": unit, "quote": text, "distribution": "uniform"}
    return plate_guard({"supports": [], "loads": [load]}, text, {**OFFER, **offer})


@pytest.mark.parametrize(("unit", "newtons"), [("kN/cm", 2e3 / 0.01 * 0.3), ("kN per cm", 2e3 / 0.01 * 0.3), ("N/mm", 2 / 0.001 * 0.3), ("lb/in", 2 * LBF / INCH * 0.3), ("kgf/cm", 2 * 9.80665 / 0.01 * 0.3),
                                               ("kip/ft", 2e3 * LBF / (12 * INCH) * 0.3), ("pli", 2 * LBF / INCH * 0.3), ("kN", 2e3), ("daN", 20.0), ("lbf", 2 * LBF)])
def test_a_force_is_the_total_over_its_edge_and_a_dropped_unit_is_refused(unit, newtons):
    text = f"pull the right edge with 2 {unit}"
    checked = planned(text, "2", unit)
    assert checked.ok, checked.reasons
    made = setup_tools.change_setup(PLATE, [s["change"] for s in checked.steps if s["change"]])
    kept = guarded(text, "2", unit)
    for total in (made.content["plate"]["loads"][0]["total"], kept.loads[0]["value"]):
        assert float(total) == pytest.approx(newtons, rel=1e-11)
    over = unit not in ("kN", "daN", "lbf")
    assert ("on 300 mm = " in checked.steps[0]["line"]) is over and ("working" in kept.loads[0]) is over
    # cut short, or left off: refused, and asked about
    for given in (None, "kN") if unit == "kN/cm" else (None,):
        refused = planned(text, "2", given)
        assert not refused.ok and not refused.steps and load_question(refused.reasons)
        dropped = guarded(text, "2", given)
        assert dropped.loads == [] and "the sentence writes 2" in dropped.dropped[0]["reason"]


def test_the_quote_cut_at_the_number_does_not_hide_the_unit():
    text = "The plate is clamped at the left. Pull the right edge with 2 kN/cm"
    load = {"region": "Edge-Right", "kind": "force", "direction": None, "sense": "tension", "value": "2", "unit": "kN", "quote": "Pull the right edge with 2 kN", "distribution": "uniform"}
    kept = plate_guard({"supports": [], "loads": [load]}, text, OFFER)
    assert kept.loads == [] and kept.dropped == [{"key": "load on Edge-Right", "reason": "the sentence writes 2 kN/cm, and the step gives it in kN"}]


def test_a_size_said_after_the_load_is_set_first():
    text = "pull the right edge with 2 kN/cm and make it 400 mm long"
    changes = [{"action": "force", "region": "Edge-Right", "sense": "tension", "value": "2", "unit": "kN/cm"}, {"action": "row", "key": "length", "value": "400", "unit": "mm"}]
    changed = setup_tools.change_setup(PLATE, changes)
    assert changed.ok and changed.content["plate"]["loads"][0]["total"] == "80000", text
    assert changed.done[0].startswith("Edge-Right: ") and "2 kN/cm on 400 mm = 80 kN in total" in changed.done[0]  # the lines keep the changes' order
    # a plain total needs no size, and keeps the order written
    plain = setup_tools.change_setup(PLATE, [{**changes[0], "unit": "kN"}, changes[1]])
    assert plain.content["plate"]["loads"][0]["total"] == "2000"


def test_a_load_per_length_with_no_one_length_is_refused_and_asked():
    unsized = {"form": {**FORM, "length": ""}, "plate": PLATE["plate"]}
    checked = planned("pull the right edge with 2 kN/cm", "2", "kN/cm", content=unsized)
    assert not checked.ok and "What is the plate's length, or the total force?" in load_question(checked.reasons)
    change = {"action": "force", "region": "Hole", "dof": 1, "value": "2", "unit": "kN/cm"}
    refused = setup_tools.change_setup(PLATE, [change]).refused[0]["reason"]
    assert refused == "2 kN/cm is a load per length, and Hole has no one length to multiply it by: give the total force on it"
    assert load_question([f"step 1: {refused}"]).endswith("What is the total force on Hole?")
    assert guarded("push the hole along x with 2 kN/cm", "2", "kN/cm", region="Hole").loads == []
    assert "no length yet" in guarded("pull the right edge with 2 kN/cm", "2", "kN/cm", size={"x": 200.0, "y": None, "unit": "mm"}).dropped[0]["reason"]


@pytest.mark.parametrize(("text", "value", "unit", "asks"), [
    ("pull the right edge with a line load of 40 N", "40", "N", "with both its units"), ("put a lineload of 40 N on the right edge in tension", "40", "N", "with both its units"),
    ("pull the right edge with 40 N lineic", "40", "N", "with both its units"), ("pull the right edge with a force intensity of 40 N", "40", "N", "with both its units"),
    ("pull the right edge with 2 kN, per cm", "2", "kN", "with both its units"), ("pull the right edge with 2 kN/cm near the corner", "2", "kN/cm", "for the whole edge"),
    ("pull the right edge with 2 kN/cm over half of it", "2", "kN/cm", "for the whole edge"), ("pull the right edge with 2 kN/cm except at the corners", "2", "kN/cm", "for the whole edge"),
    ("pull the right edge with 200 kg", "200", "kg", "as a force"), ("pull the right edge with 200 kg", "200", "N", None), ("pull the right edge with 2.5 stone", "2.5", None, None),
    ("pull the right edge with 2 mn", "2", "mn", "as a force")])
def test_a_load_whose_words_or_unit_are_not_a_total_is_asked_about(text, value, unit, asks):
    reason = load_reason(Decimal(value), unit, text, text, "force", "Edge-Right")
    assert reason, text
    if asks:
        assert asks in load_question([f"step 1: {reason}"])
    assert guarded(text, value, unit).loads == []


@pytest.mark.parametrize(("text", "value", "unit"), [
    ("pull the left and right edges with 2 kN each in tension", "2", "kN"), ("put 500 N each in x on the left and right edges", "500", "N"), ("pull the left and right edges with 2 kN each in opposite directions", "2", "kN"),
    ("pull the left and right edges with 2 kN each way", "2", "kN"), ("pull the right edge with 2 kN per edge", "2", "kN"), ("a 300 mm long plate, 200 mm wide, is pulled on its right edge with 2 kN", "2", "kN"),
    ("a linear elastic plate is pulled on the right edge with 2 kN", "2", "kN"), ("the plate with a central hole is pulled on its right edge with 2 kN/cm", "2", "kN/cm"),
    ("clamp the left edge first, then pull the right edge with 2 kN/cm", "2", "kN/cm"), ("apply a load of 2000 in tension on the right edge", "2000", None)])
def test_what_is_plainly_a_total_or_over_the_whole_edge_stands(text, value, unit):
    assert load_reason(Decimal(value), unit, text, text, "force", "Edge-Right") is None


def test_a_pressure_in_any_unit_is_that_pressure_and_a_capital_tells_milli_from_mega():
    for unit, pascal in (("kN/m²", 1e3), ("kN/m2", 1e3), ("psf", LBF / (12 * INCH) ** 2), ("bar", 1e5), ("N/mm²", 1e6), ("kPa", 1e3)):
        text = f"press the face with 2 {unit}"
        assert float(guarded(text, "2", unit, region="Face", kind="pressure").loads[0]["value"]) == pytest.approx(2 * pascal / 1e6, rel=1e-11), unit
        assert planned(text, "2", unit, region="Face", tool="pressure").ok, unit
    assert guarded("press the face with 2 kN/m²", "2", "kN", region="Face", kind="pressure").loads == []
    assert guarded("pull the right edge with 2 mN", "2", "mN").loads[0]["value"] == "0.002"
    assert guarded("pull the right edge with 2 MN", "2", "MN").loads[0]["value"] == "2000000"


@pytest.mark.parametrize(("text", "region", "unit", "newtons"), [
    ("pull the right edge with 2 kN/cm and the top edge with 2 kN", "Edge-Right", "kN/cm", 60000), ("pull the right edge with 2 kN/cm and the top edge with 2 kN", "Edge-Right", "kN", None),
    ("pull the right edge with 2 kN/cm and the top edge with 2 kN", "Edge-Top", "kN", 2000), ("pull the right edge with 2 kN/cm and the top edge with 2 kN", "Edge-Top", "kN/cm", None),
    ("On the left edge 2 kN/m acts in tension, on the top edge 2 kN.", "Edge-Left", "kN", None), ("Pull the left and right edges with 2 N/mm. Pull the top edge with 2 N.", "Edge-Left", "N", None)])
def test_one_number_with_two_units_is_held_to_the_words_of_its_own_edge(text, region, unit, newtons):
    checked, kept = planned(text, "2", unit, region=region), guarded(text, "2", unit, region=region)  # each step quotes the whole message
    if newtons is None:
        assert not checked.ok and kept.loads == [] and "the sentence writes 2 " in kept.dropped[0]["reason"] and load_question(checked.reasons)
    else:
        assert checked.ok and float(kept.loads[0]["value"]) == newtons


@pytest.mark.parametrize("words", ["40/mm", "40 N in x per mm", "40 N tension/mm", "40 N per edge millimetre", "40 N p/mm", "40 N by mm", "40 N times its length", "a load per mm of 40 N", "a load flux of 40 N",
                                   "a shear flow of 40 N", "a traction of 40 N", "a running tension of 40 N", "a stress resultant of 40 N", "40 N at every node", "40 N zigzag", "40 N. That is per millimetre."])
def test_a_total_is_taken_only_in_words_that_are_known(words):
    text = f"pull the right edge with {words}"
    checked = planned(text, "40", "N" if " N" in words else None)
    assert not checked.ok and load_question(checked.reasons) and guarded(text, "40", "N" if " N" in words else None).loads == []


@pytest.mark.parametrize("place", ["rising to 4 kN/cm", "for 100 mm", "up to the hole", "below the hole", "on a strip of it", "on the upper region", "towards the bottom", "at mid-height", "peaking at the top",
                                   "along alternate portions", ", fading out at the top", "from y = 100 to y = 200", "staggered", ". It drops to zero at the bottom."])
def test_a_load_per_length_on_a_part_of_the_edge_is_asked_about(place):
    text = f"pull the right edge with 2 kN/cm {place}"
    checked = planned(text, "2", "kN/cm")
    assert not checked.ok and load_question(checked.reasons) and guarded(text, "2", "kN/cm").loads == []


@pytest.mark.parametrize("text", ["A tensile force of 2 kN acts on the right edge of the plate.", "pull the right edge with 2 kN net", "pull the right edge with 2 kN per the drawing", "pull the right edge with 2 kN until failure",
                                  "squeeze the left and right edges with 2 kN each in", "push the left and right edges with 2 kN each in to the plate", "pull the left and right edges with 2 kN each in simple tension",
                                  "Clamp the left edge. The right edge sees a pull of 2 kN per the test plan. Report the maximum stress at the middle of the plate.",
                                  "[45/-45/0/90]s plate of T300/5208, 2.1 mm thick, pulled on the right edge with 2 kN", "pull the right edge with a total of 2 kN spread evenly along its 300 mm length"])
def test_a_total_said_in_ordinary_words_stands(text):
    checked = planned(text, "2", "kN")
    assert checked.ok, checked.reasons
    assert guarded(text, "2", "kN").loads[0]["value"] == "2000"


@pytest.mark.parametrize("text", ["push the right edge with 300 lb each in", "pull the right edge with 300 lb each in", "pull the left and right edges with 300 lb each in", "Push the right edge in x with 300 lb each in.",
                                  "apply 300 lbf each in to the right edge", "push the right edge with 300 lb each in, clamp the left edge"])
def test_each_in_on_one_edge_or_with_a_pull_is_asked_about(text):
    unit = "lbf" if "lbf" in text else "lb"
    checked = planned(text, "300", unit)
    assert not checked.ok and "for each inch?" in (load_question(checked.reasons) or "") and guarded(text, "300", unit).loads == []


def test_each_in_as_a_way_on_two_edges_or_with_a_sense_stands():
    for text in ("push the left and right edges with 300 lb each in", "compress the left and right edges by 300 lb each in to the plate", "pull the right edge with 300 lb each in tension", "push the right edge with 300 lb each in x"):
        assert planned(text, "300", "lb").ok and guarded(text, "300", "lb").loads, text


def test_a_total_on_a_part_of_the_edge_is_asked_about():
    for text in ("pull the right edge with 2 kN over half of it", "pull the middle of the right edge with 2 kN", "pull the right edge at its upper corner with 2 kN"):
        assert not planned(text, "2", "kN").ok and guarded(text, "2", "kN").loads == [], text


def test_other_reasons_ask_nothing_of_a_unit():
    assert load_question([]) is None
    assert load_question(["step 1: 2 kg is not a force this plate takes", "step 2: Hole is not a region of this model"]) is None


@pytest.mark.parametrize("words", ["on a length of 50 mm", "over a 50 mm width", "over 25% of it", "on ¼ of the edge", "over 0.4 of its length", "at its upper end", "where y > 100", "on the 100 mm edge", ", x 2", ", factored by 1.5",
                                   "per mm of thickness", ", on a length of 50 mm", ". That is over 25% of it.", ". That is at its upper end."])
def test_a_number_or_an_end_that_makes_another_load_is_asked_about(words):
    for value, unit in (("40", "N/mm"), ("14", "kN")):
        if unit == "kN" and "thickness" in words:
            continue
        text = f"clamp the left edge and pull the right edge with {value} {unit} {words}"
        assert not planned(text, value, unit).ok and guarded(text, value, unit).loads == [], text


@pytest.mark.parametrize("text", ["pull the right edge with 2 kN/cm on its 300 mm length", "pull the right edge with 2 kN/cm along the whole edge", "pull the right edge with 2 kN/cm in tension, then clamp the left edge", "pull the right edge with 2 kN/cm on each edge"])
def test_a_load_per_length_on_all_of_the_edge_stands(text):
    assert planned(text, "2", "kN/cm").ok and guarded(text, "2", "kN/cm").loads, text


@pytest.mark.parametrize("text", ["pull the right edge with 40 N. That is a line load.", "pull the right edge with 40 N. Units are per mm.", "Loads are per mm; pull the right edge with 40 N", "clamp the left edge and pull the right edge with a linear load of 40 N",
                                  "pull the right edge with 40 N/\"", "pull the right edge with 40 N, each in", "pull the right edge with 40 N of pure steady pull each in", "pull the right edge with 40 N at every in"])
def test_a_length_named_away_from_the_number_is_asked_about(text):
    assert not planned(text, "40", "N").ok and guarded(text, "40", "N").loads == []


def test_a_load_per_length_on_another_edge_leaves_a_total_alone():
    text = "pull the top edge with 3 N per mm and the right edge with 40 N; do a linear static analysis"
    assert planned(text, "40", "N").ok and guarded(text, "40", "N").loads


@pytest.mark.parametrize("more", [". The loaded length is 70 mm.", ". Apply it on 20% of the edge.", "; 70 mm long", ". Only the top end is loaded.", ". Double it.", " over the 200 mm width", ". The rest is free of load.", ". Spread this over the lower part."])
def test_another_sentence_that_may_say_more_of_a_load_per_length_is_asked_about(more):
    text = f"pull the right edge with 2 kN/cm{more}"
    assert not planned(text, "2", "kN/cm").ok and guarded(text, "2", "kN/cm").loads == []


@pytest.mark.parametrize("more", [". Clamp the left edge.", ". The left edge is clamped. What is the largest stress near the hole?", ", and pull the top edge with 3 kN, both in tension", ". The plate is 2 mm thick with a 20 mm hole.", ". Solve it and report the deflection at the middle."])
def test_a_load_per_length_stands_beside_other_matters(more):
    text = f"pull the right edge with 2 kN/cm{more}"
    assert planned(text, "2", "kN/cm").ok and guarded(text, "2", "kN/cm").loads, text


@pytest.mark.parametrize("text", [
    "Panel 300 by 200 mm, simply supported on all four edges, with a running load of 2 kN/cm along the right edge. AS4/8552, 0.19 mm plies, [0/90]3s, 0 deg along the 300 mm side. At what load does it buckle?",
    "A strip has two 8 mm holes on its center line, 60 mm and 180 mm from the left end. The right edge is pulled by 2 kN/cm. Find the largest ply stress. E1 = 135 GPa, E2 = 9 GPa, v12 = .31",
    "panel 320x200 mm, x along 320. 25 mm dia hole, its centre 80 mm from the left edge and 100 mm from the bottom. Right edge 2 kN/cm tension. first ply failure?"])
def test_a_whole_statement_with_a_load_per_length_stands(text):
    form = {"test": "plate", "units": "mm-MPa", "width": "200", "length": "300", "hole_diameter": "25"}
    force = {"tool": "force", "args": {"region": "Edge-Right", "value": "2", "unit": "kN/cm", "dof": 1}, "quote": text, "derived": None}
    checked = planner.check_plan({"steps": [force], "question": None, "unread": []}, text, {"form": form, "plate": {"supports": [], "loads": [], "regions": []}})
    assert not any("per length" in reason or "part of the edge" in reason for reason in checked.reasons), checked.reasons


@pytest.mark.parametrize("more", [", 60 mm from the left end", ". The plate has a hole. It is loaded 60 mm from the left end", ". y along 70 mm"])
def test_a_place_with_no_hole_beside_it_is_asked_about(more):
    text = f"pull the right edge with 2 kN/cm{more}"
    assert not planned(text, "2", "kN/cm").ok and guarded(text, "2", "kN/cm").loads == []


def asked_about_the_load(text):
    form = {"test": "plate", "units": "mm-MPa", "width": "120", "length": "350", "hole_diameter": "25"}
    force = {"tool": "force", "args": {"region": "Edge-Right", "value": "2", "unit": "kN/cm", "dof": 1}, "quote": text, "derived": None}
    checked = planner.check_plan({"steps": [force], "question": None, "unread": []}, text, {"form": form, "plate": {"supports": [], "loads": [], "regions": []}})
    return any("part of the edge" in reason or "per length" in reason or "does not know" in reason for reason in checked.reasons)


@pytest.mark.parametrize("text", [
    "pull the right edge with 2 kN/cm. On a 70 mm strip.",
    "pull the right edge with 2 kN/cm. The coupon is gripped on 60 mm of it.", "pull the right edge with 2 kN/cm. The specimen carries two of these.", "pull the right edge with 2 kN/cm. The plies stop 60 mm short.",
    "pull the right edge with 2 kN/cm. Mesh it finer on the loaded 60 mm.", "pull the right edge with 2 kN/cm. The plate is 120 mm wide at the pulled 60 mm.", "pull the right edge with 2 kN/cm, on a strip 70 mm wide", "pull the right edge with 2 kN/cm. On 70 mm of the plate.",
    "pull the right edge with 2 kN/cm. Over 70 mm of the panel.", "pull the right edge with 2 kN/cm. Along the plate for 70 mm.", "pull the right edge with 2 kN/cm. Just the 70 mm by the hole.",
    "pull the right edge with 2 kN/cm. Next to the hole, 30 mm.", "pull the right edge with 2 kN/cm. The coupon carries 5 plies of that.",
    "pull the right edge with 2 kN/cm. On the left half of the laminate.", "pull the right edge with 2 kN/cm. Through the thickness.", "pull the right edge with 2 kN/cm. A strip of 70 mm.",
    "pull the right edge with 2 kN/cm. Plate is held, 70 mm of it.", "pull the right edge with 2 kN/cm. What is the stress with 70 mm of the edge?",
    "pull the right edge with 2 kN/cm. Find the stress for a 70 mm strip.", "pull the right edge with 2 kN/cm. Show the stress when 40 mm is pulled.",
    "pull the right edge with 2 kN/cm. Run it on 70 mm.", "pull the right edge with 2 kN/cm. Solve for the top 70 mm.", "pull the right edge with 2 kN/cm. Clamp the left edge over 70 mm.",
    "pull the right edge with 2 kN/cm. There is a hole at the left end, 70 mm.", "pull the right edge with 2 kN/cm. Bottom half of the plate is bare.",
    "pull the right edge with 2 kN/cm. Stress is over the lower 70 mm.", "pull the right edge with 2 kN/cm. Do the lower half.", "pull the right edge with 2 kN/cm. Do 70 mm.",
    "pull the right edge with 2 kN/cm. Is on 70 mm.", "pull the right edge with 2 kN/cm. Material covers 70 mm.", "pull the right edge with 2 kN/cm. Report the stress, 70 mm in.",
    "Over 70 mm, pull the right edge with 2 kN/cm", "On the top 70 mm, pull the right edge with 2 kN/cm", "On a 70 mm strip, pull the right edge with 2 kN/cm",
    "On a strip of the plate 70 mm wide, pull the right edge with 2 kN/cm", "The strip is 70 mm. pull the right edge with 2 kN/cm", "70 mm of the plate. pull the right edge with 2 kN/cm",
    "Near the hole, pull the right edge with 2 kN/cm", "For the upper half of the plate pull the right edge with 2 kN/cm", "pull the right edge with 2 kN/cm. Hold the lower 70 mm of the edge.",
    "pull the right edge with 2 kN/cm. The clamp leaves 70 mm loaded.", "pull the right edge with 2 kN/cm. It is fixed at 70 mm.", "pull the right edge with 2 kN/cm. Clamped below 70 mm.",
    "pull the right edge with 2 kN/cm. The plate is loaded over its lower part.", "pull the right edge with 2 kN/cm. Plate edge 70 mm.",
    "pull the right edge with 2 kN/cm. Thickness of 70 mm is pulled.", "pull the right edge with 2 kN/cm. The mesh is loaded in 3 mm elements.",
    "pull the right edge with 2 kN/cm. Mesh for the lower third.", "pull the right edge with 2 kN/cm. What about 1.5 of that?", "pull the right edge with 2 kN/cm. Report stress at 1.5 times.",
    "pull the right edge with 2 kN/cm. Ply 3 takes it.", "pull the right edge with 2 kN/cm. Only 4 plies take it.", "pull the right edge with 2 kN/cm. The hole is at the edge, load clear of it.",
    "pull the right edge with 2 kN/cm. The plate is 70 mm there.", "pull the right edge with 2 kN/cm. The panel sees 80% of that.", "pull the right edge with 2 kN/cm. Two such loads.",
    "pull the right edge with 2 kN/cm. Repeat on the plate.", "pull the right edge with 2 kN/cm. The load stops at the hole.",
    "pull the right edge with 2 kN/cm. The plate is loaded from 20 to 90 mm.", "pull the right edge with 2 kN/cm. Pull 3 kN on the top 70 mm.", "pull the right edge with 2 kN/cm. And 1 kN/cm more.",
    "pull the right edge with 2 kN/cm. Laminate factor 1.5.", "pull the right edge with 2 kN/cm. Safety factor 1.5.", "pull the right edge with 2 kN/cm. Hole to hole.",
    "pull the right edge with 2 kN/cm. From the hole up.", "pull the right edge with 2 kN/cm. Between the holes.", "pull the right edge with 2 kN/cm. The grips are 70 mm.",
    "pull the right edge with 2 kN/cm. Tab width 70 mm.", "pull the right edge with 2 kN/cm. Loaded width 70 mm.", "pull the right edge with 2 kN/cm. Width 70 mm.",
    "pull the right edge with 2 kN/cm. 70 mm wide.", "pull the right edge with 2 kN/cm. The panel is 70 mm wide.", "pull the right edge with 2 kN/cm. The panel is 7 cm wide.",
    "pull the right edge with 2 kN/cm. Material is loaded over 70 mm.", "pull the right edge with 2 kN/cm. The plate is 350 mm long and pulled on 70 mm.",
    "pull the right edge with 2 kN/cm. The plate is 120 mm wide, 70 mm of it loaded.", "pull the right edge with 2 kN/cm. Does it cover 70 mm?",
    "pull the right edge with 2 kN/cm. Can it stop at 70 mm?", "pull the right edge with 2 kN/cm. Material thickness 2 mm on the lower half.",
    "pull the right edge with 2 kN/cm. Compute this for a 70 mm length."])
def test_a_part_that_speaks_of_the_plate_or_a_result_may_still_say_where_the_load_lies(text):
    assert asked_about_the_load(text)


@pytest.mark.parametrize("text", [
    "pull the right edge with 2 kN/cm. The plate is 2 mm thick.", "pull the right edge with 2 kN/cm. Find the peak stress at the hole.", "pull the right edge with 2 kN/cm. The hole is 25 mm.",
    "pull the right edge with 2 kN/cm. Report the stress 5 mm from the hole.", "pull the right edge with 2 kN/cm. Report the displacement at the middle of the plate.",
    "pull the right edge with 2 kN/cm. Mesh it with 3 mm elements.", "pull the right edge with 2 kN/cm. Use a 2 mm mesh.", "pull the right edge with 2 kN/cm. The left edge is held in x.",
    "pull the right edge with 2 kN/cm. Clamp the left edge and leave the top and bottom edges free.",
    "pull the right edge with 2 kN/cm. The left edge is fixed. The plate is 2 mm thick with a 25 mm hole.", "pull the right edge with 2 kN/cm. Then solve it.",
    "pull the right edge with 2 kN/cm. What is the largest stress at the hole?", "pull the right edge with 2 kN/cm. How much does the right edge move?",
    "pull the right edge with 2 kN/cm. Temperature is 80 C.", "pull the right edge with 2 kN/cm. Which ply fails first?", "pull the right edge with 2 kN/cm. The layup is [0/90]2s.",
    "pull the right edge with 2 kN/cm. Pull the top edge with 1 kN/cm.", "pull the right edge with 2 kN/cm. Thanks.", "pull the right edge with 2 kN/cm. The plate is 350 mm long and 120 mm wide.",
    "pull the right edge with 2 kN/cm. Use the Tsai-Wu criterion.", "pull the right edge with 2 kN/cm. Material is AS4/3501-6.", "pull the right edge with 2 kN/cm. Find the margin of safety.",
    "pull the right edge with 2 kN/cm. At what load does it fail?", "pull the right edge with 2 kN/cm. Will it buckle?", "pull the right edge with 2 kN/cm. The panel is 12 cm wide.",
    "pull the right edge with 2 kN/cm. The plate is 120 mm wide, 350 mm long and 2 mm thick.", "pull the right edge with 2 kN/cm. The material is T300/5208.",
    "The plate is 120 x 350 mm with a 25 mm hole. pull the right edge with 2 kN/cm", "Clamp the left edge and pull the right edge with 2 kN/cm",
    "I have a plate 120 mm wide and 350 mm long. The left edge is clamped. pull the right edge with 2 kN/cm. What is the peak stress?", "Please pull the right edge with 2 kN/cm",
    "For a plate 2 mm thick with a 25 mm hole, pull the right edge with 2 kN/cm", "pull the right edge with 2 kN/cm and hold the left edge at 0 mm",
    "pull the right edge with 2 kN/cm. What is the stress at the hole edge?", "pull the right edge with 2 kN/cm. Is the factor of safety above 1.5?"])
def test_a_known_other_matter_is_not_asked_about(text):
    assert not asked_about_the_load(text)


@pytest.mark.parametrize("text", ["All loads are per ply. @", "Per face, @", "@. Per ply.", "@. Loads are given per laminate.", "The loads below are for one ply. @", "@. The right edge is free below the hole.", "@, clamped above the hole",
                                  "@. Starting at the hole.", "@. The line of load stops at the hole.", "@. Peak at the hole.", "@. Highest at the hole.", "@. At the hole."])
def test_a_load_per_ply_or_one_that_ends_at_the_hole_is_asked_about(text):
    assert asked_about_the_load(text.replace("@", "pull the right edge with 2 kN/cm"))


@pytest.mark.parametrize("text", ["@. What is the peak stress at the hole?", "@. Find the stress in each ply.", "@. Report the stress 5 mm from the hole."])
def test_a_result_at_the_hole_or_in_each_ply_is_not_asked_about(text):
    assert not asked_about_the_load(text.replace("@", "pull the right edge with 2 kN/cm"))


def test_a_load_per_length_goes_with_its_own_edge_after_the_plans_size_step():
    text = "make the plate 500 mm long and pull the right edge with 2 kN/cm over the 300 mm edge"
    size = {"tool": "size", "args": {"key": "length", "value": "500", "unit": "mm"}, "quote": "make the plate 500 mm long", "derived": None}
    force = {"tool": "force", "args": {"region": "Edge-Right", "value": "2", "unit": "kN/cm", "dof": 1}, "quote": text, "derived": None}
    form = {"test": "plate", "units": "mm-MPa", "width": "200", "length": "300", "hole_diameter": "20", "tab_length": "40"}
    content = {"form": form, "plate": {"supports": [], "loads": [], "regions": []}}
    assert not planner.check_plan({"steps": [size, force], "question": None, "unread": []}, text, content).ok


@pytest.mark.parametrize("more", ["E = 70 GPa / nu = 0.3", "E = 70 GPa / aluminium", "E = 10 Msi/nu = 0.3", "yield 250 MPa / steel"])
def test_a_slash_after_another_values_unit_is_no_per_of_the_load(more):
    text = f"Pull the right edge with 4500 N, {more}"
    assert load_reason(Decimal("4500"), "N", text, text, "force", "Edge-Right") is None
    assert load_reason(Decimal("4500"), None, text, text, "force", "Edge-Right") and load_reason(Decimal("4500"), "kN", text, text, "force", "Edge-Right")


@pytest.mark.parametrize("load", ["4500 N / m, E = 70 GPa / nu = 0.3", "4500 N, 100 mm / from the top"])
def test_a_slash_of_the_load_itself_or_a_place_after_one_is_still_asked_about(load):
    text = f"Pull the right edge with {load}"
    assert load_reason(Decimal("4500"), "N", text, text, "force", "Edge-Right")
