"""Which figures of a message are a fracture energy's, and that a scarf's plan never takes one for its load (ADR-0243 amendment 11). The wordings shared with the website are in
`tests/fixtures/fracture-energy.json`. Every plan here is written by hand and puts the figure where the load belongs, as the worst answer of the model would."""

import json
import time
from pathlib import Path

import pytest

from anisotropy_api import fracture_energy as fe
from anisotropy_api import scarf_planner as sp
from anisotropy_api.planner import decimal_points
from conftest import needs_test_database
from test_joint_planner import joints_api  # noqa: F401
from test_planner import scripted
from test_planner_kinds import contract
from test_scarf_planner import FACTOR_HELD_ASK, FACTOR_HELD_PLAN, a_plan, approve, plan, said, step, worked
from test_scarf_unused import Tries

SHARED = json.loads((Path(__file__).parents[2] / "tests/fixtures/fracture-energy.json").read_text(encoding="utf-8"))["cases"]
TABLE = worked(FACTOR_HELD_PLAN, FACTOR_HELD_ASK)["table"]
Q = "Does it hold?"


def taken(message: str, value: str, unit: str = "N/mm", *then: dict, table: dict = TABLE):
    message = decimal_points(message)
    return sp.check_scarf_plan(plan(step("describe", message, [said("applied.load", value, unit)], False), *then), message, table)


def compared(message: str, *values: str, unit: str = "N/mm"):
    return sp.check_scarf_plan(plan(step("compare", message, [said("applied.load", value, unit) for value in values], question=message)), message, TABLE)


@pytest.mark.parametrize("case", SHARED, ids=lambda case: case["text"])
def test_the_website_and_the_api_give_the_same_figures_to_an_energy(case):
    assert [case["text"][a:b] for a, b in fe.energy_figures(case["text"])] == case["energies"]


@pytest.mark.parametrize("message, value, unit", [
    ("Set the peel fracture energy to 0.3 N/mm.", "0.3", "N/mm"), ("The toughness is 0.3 N/mm.", "0.3", "N/mm"), (f"GIc = 0.3 N/mm. {Q}", "0.3", "N/mm"),
    (f"The adhesive's energy release rate is 1.2 N/mm. {Q}", "1.2", "N/mm"), ("GIc is 0.3 kJ/m²", "0.3", "kJ/m²"), ("GIc is 0.3 kJ/m2", "0.3", "N/mm"), ("GIc is 300 J/m^2", "300", "N/m"),
    ("use a film of 1.7 in-lb/in²", "1.7", "lb/in"), ("the film has 280 J/m²", "280", "N/m"), ("GIc=0.3, GIIc=1.2, and the load is 300 N/mm", "0.3", "N/mm"),
    ("GIc 0.3 N/mm and 300 N/mm on the skin", "0.3", "N/mm"), ("0.4 N/mm opening. 0.4 N/mm is a fracture energy.", "0.4", "N/mm")])
def test_a_load_whose_number_the_words_give_to_an_energy_is_refused_with_why(message, value, unit):
    checked = taken(message, value, unit)
    assert not checked.steps and "to a fracture energy, which is no load" in checked.reasons[0] and checked.asking is None and not checked.ask_now
    assert "The load is still 600 N/mm." in checked.said and any(part["reason"] == "fracture_energy" for part in checked.unread)


@pytest.mark.parametrize("message, value", [
    ("With the high toughness film, 300 N/mm", "300"), ("The load is 2 N/mm and GIc is 2 N/mm.", "2"), ("GIc is 2 N/mm and the load is still 2 N/mm.", "2"), ("the load goes up to 12 N/mm", "12"),
    ("does it hold at 5 N/mm?", "5"), ("GIc 0.3 N/mm. Can it carry 4 N/mm?", "4"), ("it carries 300 N/mm for the cracked skin", "300"), ("make it 250 N/mm", "250"), ("with that toughness, is it fine at 200 N/mm?", "200"),
    ("8 N/mm in tension", "8"), ("0.4 N/mm opening. 0.4 N/mm is the load.", "0.4"), ("the panel is pulled with 45 N/mm", "45"), ("Pull it with 5 N/mm. By the way the toughness is also 5 N/mm.", "5"), ("Tough one: 25 N/mm in the fairing, any margin?", "25"), ("shear stress along the bond for 15 N/mm please", "15"),
    ("the line load goes from 600 N/mm down to 8 N/mm at the tip. Use 8.", "8"), ("drop it to 30 N/mm", "30"), ("At 6 N/mm, does it still hold?", "6"), ("load it to 7 N/mm", "7"), ("running load of 12 N/mm, with 1.7 in-lb/in² toughness", "12"), ("design load is 300 N/mm for mode II", "300")])
def test_a_load_stays_a_load(message, value):
    checked = taken(message, value)
    assert checked.ok and checked.steps[0]["change"]["stated"][0]["value"] == float(value), checked.reasons


@pytest.mark.parametrize("message, value", [
    ("the DCB tests came back at 0.7 N/mm, is the repair still ok?", "0.7"), ("our DCB coupons averaged out at 0.7 N/mm", "0.7"), ("the ENF result sits at 2.1 N/mm", "2.1"), ("R-curve plateau at 1.9 N/mm", "1.9"),
    ("data sheet has the film at 1.4 N/mm", "1.4"), ("the lab measured it at 1.1 N/mm, does the repair hold?", "1.1"), ("the film holds 1.3 N/mm", "1.3"), ("the film holds 14 N/mm", "14"), ("the glue is good for 80 N/mm in T-peel", "80"),
    ("the joint takes 0.9 N/mm to open further", "0.9"), ("it takes 0.8 N/mm to unzip the plies", "0.8"), ("this holds 0.6 N/mm per the handbook", "0.6"), ("With 0.3 N/mm does it hold?", "0.3")])
def test_what_a_test_or_the_adhesive_gave_is_asked_of_and_never_taken(message, value):
    checked = taken(message, value)
    assert not checked.steps and checked.ask_now and checked.asking == f"Is {value} N/mm the load, or a fracture energy?"


@pytest.mark.parametrize("message, value", [("0.4 N/mm opening", "0.4"), ("Does it hold with 0.4 N/mm opening?", "0.4"), ("with the high toughness film, 3 N/mm", "3"), ("make it 0.5 N/mm", "0.5"),
                                            ("will the crack grow at 0.6 N/mm?", "0.6"), ("it debonds, take 0.7 N/mm", "0.7"), ("strain energy release rate at the load is 0.4 N/mm", "0.4"), ("fracture energy in tension 0.3 N/mm", "0.3"), ("G at 0.3 N/mm", "0.3"),
                                            ("in pure tension 0.3 N/mm is needed to open the crack", "0.3"), ("with the tougher ply, its fracture energy, along the fibres, 95 N/mm", "95")])
def test_a_small_figure_no_words_settle_is_asked_of_at_once(message, value):
    checked = taken(message, value)
    assert not checked.steps and checked.ask_now and checked.asking == f"Is {value} N/mm the load, or a fracture energy?"


def test_loads_compared_are_held_to_the_same():
    assert "to a fracture energy" in compared("Compare GIc of 0.3 N/mm and 0.5 N/mm", "0.3", "0.5").reasons[0] or compared("Compare GIc of 0.3 N/mm and 0.5 N/mm", "0.3", "0.5").ask_now
    assert compared("Compare 0.3, 0.4 and 0.5 N/mm", "0.3", "0.4", "0.5").asking == "Are 0.3 N/mm, 0.4 N/mm and 0.5 N/mm the loads, or fracture energies?"
    assert compared("Compare loads of 5, 10 and 20 N/mm", "5", "10", "20").ok and compared("Compare 200, 300 and 400 N/mm", "200", "300", "400").ok
    settled = "Compare 0.3, 0.4 and 0.5 N/mm. 0.3 N/mm, 0.4 N/mm and 0.5 N/mm are"
    assert compared(f"{settled} loads.", "0.3", "0.4", "0.5").ok and "fracture energy" in compared(f"{settled} fracture energies.", "0.3", "0.4", "0.5").reasons[0]


def test_a_working_and_a_toughness_said_as_a_stress_are_no_load_either():
    assert "to a fracture energy" in taken("GIc is 0.3 N/mm, twice", "=0.3 N/mm*2").reasons[0]
    message = "KIc is 2 MPa√m"
    checked = sp.check_scarf_plan(plan(step("describe", message, [said("applied.stress", "2", "MPa")], False)), message, TABLE)
    assert "2 MPa√m to a fracture energy" in checked.reasons[0]


def test_the_energy_is_named_as_not_used_beside_an_answer_and_only_once():
    message = f"GIc = 0.3 N/mm. {Q}"
    checked = sp.check_scarf_plan(plan(step("answer", Q, question=Q, asks="strength"), unread=[{"quote": "GIc = 0.3 N/mm", "reason": "not_offered"}]), message, TABLE)
    assert checked.ok and checked.unread == [{"quote": "GIc = 0.3 N/mm", "reason": "fracture_energy"}]
    assert sp.worked(TABLE, checked.steps)["table"]["applied"]["load"] == 600
    loose = sp.check_scarf_plan(plan(step("answer", Q, question=Q, asks="strength")), f"0.4 N/mm opening. {Q}", TABLE)
    assert loose.ok and [part["reason"] for part in loose.unread] == ["not_used"]


def test_the_model_is_asked_once_more_and_the_load_stands():
    message = f"GIc = 0.3 N/mm. {Q}"
    wrong, right = plan(step("describe", "GIc = 0.3 N/mm", [said("applied.load", "0.3", "N/mm")], False), step("answer", Q, question=Q, asks="strength")), plan(step("answer", Q, question=Q, asks="strength"))
    made = sp.make_scarf_plan(who := Tries(wrong, right), message, TABLE, [])
    assert made.state == "proposed" and len(who.reasons) == 2 and "to a fracture energy" in who.reasons[1][0] and [s["tool"] for s in made.steps] == ["answer"] and made.unread == [{"quote": "GIc = 0.3 N/mm", "reason": "fracture_energy"}]


@pytest.mark.parametrize("second", [plan(), plan(step("describe", "The toughness is 0.3 N/mm.", [said("applied.load", "0.3", "N/mm")], False))], ids=["no step", "the same again"])
def test_a_message_that_is_only_an_energy_says_so_and_changes_nothing(second):
    wrong = plan(step("describe", "The toughness is 0.3 N/mm.", [said("applied.load", "0.3", "N/mm")], False))
    made = sp.make_scarf_plan(Tries(wrong, second), "The toughness is 0.3 N/mm.", TABLE, [])
    assert made.state == "refused" and not made.steps and [part["reason"] for part in made.unread] == ["fracture_energy"]
    assert "“The toughness is 0.3 N/mm” changes nothing. The load is still 600 N/mm" in made.reason


def test_the_question_is_put_at_once_with_no_second_call():
    who = Tries(plan(step("describe", "0.4 N/mm opening", [said("applied.load", "0.4", "N/mm")], False)))
    made = sp.make_scarf_plan(who, "0.4 N/mm opening", TABLE, [])
    assert (made.state, made.question, len(who.reasons)) == ("question", "Is 0.4 N/mm the load, or a fracture energy?", 1)


def test_a_long_message_is_read_in_no_time():
    message = "GIc is 0.3 N/mm, the crack opening is 0.4 N/mm, and row 7 has 12 N/mm. " * 60
    start = time.perf_counter()
    fe.figures(message)
    assert time.perf_counter() - start < 2


@needs_test_database
def test_what_the_page_is_told(joints_api, monkeypatch):  # noqa: F811
    """The page's browser test plays these four: a scarf at 600 N/mm, a question with an energy in it, a message that is only an energy, and a figure that may be either."""
    client = joints_api.client
    scripted(monkeypatch, plan(*FACTOR_HELD_PLAN["steps"]))
    first = a_plan(client, FACTOR_HELD_ASK)
    table = approve(client, first)[0].json()["scarf"]
    asks, only, either = f"GIc = 0.3 N/mm. {Q}", "Set the peel fracture energy to 0.3 N/mm.", "0.4 N/mm opening"

    def load(words: str, value: str) -> dict:
        return plan(step("describe", words, [said("applied.load", value, "N/mm")], False))
    scripted(monkeypatch, load("GIc = 0.3 N/mm", "0.3"), plan(step("answer", Q, question=Q, asks="strength")))
    body = a_plan(client, asks, table)
    done = approve(client, body, table)[0].json()
    assert done["scarf"]["applied"]["load"] == 600 and body["unread"] == [{"quote": "GIc = 0.3 N/mm", "reason": "fracture_energy"}]
    contract("scarf-energy.json", {"proposed": body, "approved": done})
    scripted(monkeypatch, load(only, "0.3"), plan())
    body = a_plan(client, only, table)
    assert body["state"] == "refused" and body["reason"].startswith("No fracture energy") and [part["reason"] for part in body["unread"]] == ["fracture_energy"]
    contract("scarf-energy-only.json", {"proposed": body})
    scripted(monkeypatch, load(either, "0.4"))
    body = a_plan(client, either, table)
    assert (body["state"], body["question"]) == ("question", "Is 0.4 N/mm the load, or a fracture energy?")
    contract("scarf-energy-or-load.json", {"proposed": body})


@pytest.mark.parametrize("message", ["GIc (N/mm) 1.2", "GIc [N/mm] = 1.2", "GIc in N/mm: 1.2", "Toughness, N/mm, 1.2", "GIc (N/mm)\t1.2", "| GIc (N/mm) | 1.2 |", "GIc, GIIc (N/mm): 0.3, 1.2"])
def test_an_energy_whose_unit_stands_first_is_never_the_load(message):
    checked = taken(message, "1.2")
    assert not checked.steps and (checked.ask_now or "to a fracture energy" in checked.reasons[0])


@pytest.mark.parametrize("message", ["load (N/mm) 300", "Load [N/mm]: 300", "the load in N/mm is 300 and GIc in N/mm is 0.3", "300 N/mm (4 plies)"])
def test_a_load_whose_unit_stands_first_is_one(message):
    assert [f.of for f in fe.figures(message) if f.value == 300] == ["load"]


def test_one_number_in_two_units_is_told_apart():
    message = "The load is 2 kip/in and the toughness 2 lb/in"
    assert fe.taken_for_a_load([("2", False, "kip/in")], message) == ([], [])
    energies, unsettled = fe.taken_for_a_load([("2", False, "lb/in")], message)
    assert [f.said for f in energies + unsettled] == ["2 lb/in"]


@pytest.mark.parametrize("message, value", [("Check 250 N/mm for cracking", "250"), ("Check 250 N/mm for mode I failure", "250"), ("300 N/mm for the crack free skin", "300"), ("Err 300 N/mm", "300")])
def test_a_figure_far_above_an_energy_is_asked_of_and_not_refused_for_a_word_behind_it(message, value):
    checked = taken(message, value)
    assert not checked.steps and checked.ask_now


@pytest.mark.parametrize("words", ["1.2, ", "300 or ", "0.3 N/mm to ", "(N/mm) 1.2 ", "The crack took 2 N/mm. ", "GIc 1.2 N/mm ", "the toughness is good, "])
def test_a_long_list_is_read_in_no_time(words):
    start = time.perf_counter()
    fe.figures((words * 6000)[:6000])
    assert time.perf_counter() - start < 3.0


@pytest.mark.parametrize("message", ["GIc (N/mm) - 1.2", "GIc (N/mm) was measured at 1.2", "GIc in N/mm comes to about 1.2", "GIc (N/mm) > 1.2", "GIc (N/mm) min 1.2", "GIc (N/mm), RT: 1.2", "fracture energy N/mm 1.2 at 23 C",
                                     "the load in N/mm is 600, the film's crack value 1.2", "Film data (N/mm)\nmode I 1.2\nmode II 2.4", "interlaminar: 1.2 (N/mm)", "GIc (kJ/m2): 1.2. The load is 600 N/mm",
                                     "GIc (kJ/m2) 1.2, load to come in N/mm", "Fracture toughness [kJ/m²] | 1.2 | tension 600 N/mm", "the opening force was 1.2 N/mm", "load cell read 1.2 N/mm in the DCB test", "FM300 (N/mm), RT: 1.2"])
def test_a_number_with_no_unit_of_its_own_beside_a_word_of_a_crack_is_never_taken(message):
    checked = taken(message, "1.2")
    assert not checked.steps and (checked.ask_now or "to a fracture energy" in checked.reasons[0]), checked.reasons


@pytest.mark.parametrize("message, value", [("Tension of 90 N/mm. The toughness is not known.", "90"), ("Tension flow of 90 N/mm at cruise. No toughness data for the film.", "90"), ("Tension of 45 N/mm with the film adhesive", "45"),
                                            ("The tension is 90 N/mm and there is no toughness value.", "90"), ("Load 300, all in N/mm, film adhesive", "300"), ("Load: 40 N/mm\nGIc: unknown", "40"), ("will it crack at 80 N/mm?", "80"),
                                            ("Load (N/mm): 45. Toughness 0.8 N/mm.", "45"), ("The skin is cracked. It carries 45 N/mm.", "45"), ("Tension 30 N/mm. Interlaminar shear strength 90 MPa.", "30"), ("What is the failure mode at 45 N/mm?", "45"), ("peel stress in the bond at 45 N/mm?", "45"), ("Fracture energies (J/m2): I 280, II 900. 45 N/mm design load.", "45")])
def test_a_plain_load_beside_a_word_of_an_energy_with_no_figure_is_the_load(message, value):
    assert fe.taken_for_a_load([(value, False, "N/mm")], message) == ([], [])


def test_a_load_with_a_unit_of_its_own_is_not_asked_of_for_a_toughness_beside_it():
    assert fe.taken_for_a_load([("500", False, "N"), ("120", False, "MPa")], "A force of 500 N, a stress of 120 MPa, toughness unknown") == ([], [])


@pytest.mark.parametrize("message, value", [
    ("Fracture energies (kJ/m2): fibre tension 92, fibre compression 80, matrix tension 0.28. The load is 900 N/mm. Does it hold?", "92"),
    ("Fracture energies (N/mm): fibre tension 92, fibre compression 80, matrix tension 0.28. The load is 900 N/mm.", "0.28"), ("Damage evolution, energies. Fibre tension: 92 N/mm. Matrix tension: 0.28 N/mm.", "92"),
    ("Fracture energies: shear 0.5 N/mm. Fibre tension: 92 N/mm.", "92"), ("Gmt 0.28, Gft 92 (all N/mm), load 600", "92")])
def test_an_energy_listed_by_the_direction_of_a_ply_is_never_the_load(message, value):
    checked = taken(message, value)
    assert not checked.steps and (checked.ask_now or "to a fracture energy" in checked.reasons[0]), checked.reasons


@pytest.mark.parametrize("message, value", [("Traction of 80 N/mm on the skin", "80"), ("The load in N/mm is now 45, film as before", "45")])
def test_a_traction_and_a_load_with_its_unit_first_are_loads(message, value):
    assert fe.taken_for_a_load([(value, False, "N/mm")], message) == ([], [])


@pytest.mark.parametrize("value", ["277", "91600"])
def test_an_area_energy_that_heads_a_list_is_no_load_whatever_its_size(value):
    energies, unsettled = fe.taken_for_a_load([(value, False, "N/mm")], "Ply energies (J/m2): longitudinal 91600, transverse 277. Load 500 N/mm.")
    assert energies or unsettled
    assert fe.taken_for_a_load([("500", False, "N/mm")], "Ply energies (J/m2): longitudinal 91600, transverse 277. Load 500 N/mm.") == ([], [])


@pytest.mark.parametrize("message, value", [("GIc [kJ/m2] at a pull of 92, 500 N/mm load", "92"), ("Gc [N/m] with fibre tension 277, load 500 N/mm", "277"), ("Fracture energies (N/m): fibre 277, matrix 0.3. Load 500 N/mm.", "277"),
                                            ("DCB result, tension: 92 N/mm; load 500 N/mm", "92"), ("Gc\nJ/m2\n277\nLoad\nN/mm\n500", "277"), ("Gc N/m 277, load 500 N/mm", "277"), ("Film values in N/mm. Tension: 1.2. Shear: 3. The load is 500 N/mm.", "1.2"), ("GIc\nN/mm\n1.2\nload\nN/mm\n500", "1.2")])
def test_a_number_under_an_energys_heading_does_not_borrow_the_loads_unit(message, value):
    energies, unsettled = fe.taken_for_a_load([(value, False, "N/mm")], message)
    assert energies or unsettled
    assert fe.taken_for_a_load([("500", False, "N/mm")], message) == ([], [])


# ---------------------------------------------- a message that speaks of fracture: only the number called the load is it (ADR-0243 amendment 13)

@pytest.mark.parametrize("message, value", [
    ("Mode I 268 and mode II 780 J/m2. The scarf sees 400 N/mm.", "268"), ("Mode I 268 and mode II 780 J/m2. The scarf sees 400 N/mm.", "780"), ("From the DCB and the ENF: 268, 780. The load is 400 N/mm.", "268"),
    ("Mode I 268, 500 N/mm applied, mode II 780.", "268"), ("The matrix toughness is unknown. For the fibres it is 92 N/mm.", "92"), ("Across the fibres the ply has 92 N/mm, its toughness between plies is 0.3 N/mm.", "92"),
    ("Damage data of the ply: tension 92 N/mm, compression 79 N/mm.", "79"), ("The crack takes 92 N/mm.", "92"), ("Toughness data. Interface 268, load 400 N/mm.", "268")])
def test_a_number_the_words_do_not_call_the_load_is_never_taken_beside_an_energy(message, value):
    checked = taken(message, value)
    assert not checked.steps and (checked.ask_now or "to a fracture energy" in checked.reasons[0]), checked.reasons


@pytest.mark.parametrize("message, value", [
    ("Mode I 268 and mode II 780 J/m2. The scarf sees 400 N/mm.", "400"), ("The toughness is 268 J/m2 and the load is 40 N/mm.", "40"), ("GIc 268 J/m2. Does it hold 40 N/mm?", "40"), ("GIc 268 J/m2. Shear flow 60 N/mm.", "60"),
    ("Nx = 90 N/mm, GIc = 268 J/m2", "90"), ("Tension of 90 N/mm, GIc 268 J/m2.", "90"), ("Design tension 5 N/mm, it is only a fairing. GIc 1.2 N/mm.", "5"), ("Will the patch peel off at 90 N/mm? GIc is 268 J/m2.", "90"),
    ("Running load (N/mm): 90. Toughness (J/m2): 268.", "90"), ("Loads of 80, 90 and 100 N/mm. GIc 268 J/m2.", "80"), ("Compare 200, 300 and 400 N/mm, GIc 268 J/m2", "300"), ("The cracked skin of carbon fibre sees a tension of 90 N/mm", "90"),
    ("What is the peel at 90 N/mm?", "90"), ("Which mode does it fail in, with 90 N/mm?", "90")])
def test_a_number_called_the_load_stays_the_load_beside_an_energy(message, value):
    assert fe.taken_for_a_load([(value, False, "N/mm")], message) == ([], [])


@pytest.mark.parametrize("unit", ["J/m2", "J/m²", "J m^-2", "J·m⁻²", "J m-2", "J.m^{-2}"])
def test_an_area_energy_is_read_with_a_power_below_too(unit):
    energies, unsettled = fe.taken_for_a_load([("268", False, "N/mm")], f"The interface has 268 {unit}. The load is 400 N/mm.")
    assert [f.value for f in energies] == [268] and not unsettled


@pytest.mark.parametrize("modulus", ["G = 700 MPa", "G of 700 MPa", "G is about 0.7 GPa", "G (MPa) = 700", "G = 700 N/mm2", "shear modulus G = 700", "G (shear modulus) 700", "G at 100 ksi"])
def test_a_shear_modulus_is_no_energy(modulus):
    """Read as an energy's name, "G = 700 MPa" had a plain load up to 150 N/mm asked of."""
    assert fe.taken_for_a_load([("120", False, "N/mm")], f"Adhesive {modulus}. It is 120 N/mm in the laminate.") == ([], [])


@pytest.mark.parametrize("message", ["G = 0.3 N/mm", "G at 0.3 N/mm", "G is 0.3 N/mm under a stress of 40 MPa"])
def test_an_energy_release_rate_named_g_is_still_one(message):
    energies, unsettled = fe.taken_for_a_load([("0.3", False, "N/mm")], message)
    assert energies or unsettled


def test_a_working_from_a_number_that_is_not_called_the_load_is_asked_of():
    message = "Mode I 268 and mode II 780 J/m2. The scarf sees 400 N/mm."
    assert [f.value for f in fe.taken_for_a_load([("=268*2", True, "N/mm")], message)[1]] == [268]
    assert fe.taken_for_a_load([("=400*1.5", True, "N/mm")], message) == ([], [])
    assert fe.taken_for_a_load([("=12000/25", True, "N/mm")], "12000 N on a strip 25 mm wide, GIc 268 J/m2") == ([], [])


def test_the_answer_to_the_question_settles_a_number_with_no_unit():
    message = "From the DCB and the ENF: 268, 780. 268 N/mm is the load."
    assert fe.taken_for_a_load([("268", False, "N/mm")], message) == ([], [])
    message = "From the DCB and the ENF: 268, 780. 268 N/mm is a fracture energy."
    assert [f.value for f in fe.taken_for_a_load([("268", False, "N/mm")], message)[0]] == [268]


@pytest.mark.parametrize("message, value, unit", [
    ("Shear flow q = 60 N/mm, GIIc 0.8 N/mm", "60", "N/mm"), ("Load case 2: 95 N/mm. The film's toughness is 1.1 N/mm.", "95", "N/mm"), ("Is 120 N/mm safe with a GIc of 260 J/m2?", "120", "N/mm"),
    ("What is the peak shear at 90 N/mm? GIIc is 0.8 N/mm.", "90", "N/mm"), ("The joint reacts 110 N/mm; its GIc is 0.9 N/mm", "110", "N/mm"), ("P = 85 N/mm, GIc = 0.3 N/mm", "85", "N/mm"),
    ("GIc 0.2 N/mm\nLoad 90 N/mm\nWidth 100 mm", "90", "N/mm"), ("| load | 90 N/mm |\n| GIc | 0.2 N/mm |", "90", "N/mm"), ("The joint is under 90 N/mm. GIc = 0.2 N/mm", "90", "N/mm"),
    ("The line load on the joint is 125 N/mm. GIc = 260 J/m2 and GIIc = 900 J/m2.", "125", "N/mm"), ("Load intensity 115 N/mm. ERR limit 0.3 N/mm.", "115", "N/mm"),
    ("The adhesive is tough, 90 N/mm should be fine, right?", "90", "N/mm"), ("Will the edge delaminate at 90 N/mm?", "90", "N/mm"), ("We saw disbonds in service. Tension is 90 N/mm.", "90", "N/mm"),
])
def test_the_ways_engineers_call_a_number_the_load_beside_an_energy(message, value, unit):
    assert fe.taken_for_a_load([(value, False, unit)], message) == ([], [])


@pytest.mark.parametrize("message, value", [("Try 140 N/mm. The toughness is 1.9 N/mm.", "140"), ("Between frames the skin runs at 110 N/mm. GIc is 1.1 N/mm.", "110"), ("margin for 90 N/mm please, toughness 0.2 N/mm", "90")])
def test_the_one_figure_left_when_every_energy_has_its_own_is_the_load(message, value):
    assert fe.taken_for_a_load([(value, False, "N/mm")], message) == ([], [])


@pytest.mark.parametrize("message, value", [
    ("The plates have 90 N/mm, the film a toughness of 1.9 N/mm", "90"), ("DCB tests gave 90 N/mm and the toughness is 1.9 N/mm", "90"), ("Tension 92 N/mm, compression 79 N/mm, GIc 0.3 N/mm", "79"),
    ("The toughness of the skin is 1.9 N/mm, 12 N/mm goes into the crack", "12"), ("The toughness is 1.9 N/mm. Try 6 N/mm.", "6"),
    ("The film: mode I 1.4, mode II 4.4 N/mm. Joint at 300 N/mm.", "1.4"), ("In mode II the interface gives way at 95 N/mm", "95"), ("The work of fracture is 95 N/mm. Load 300 N/mm.", "95"),
    ("Translaminar toughness 95 N/mm, load 300 N/mm", "95"), ("The J-integral at the tip reaches 12 N/mm, load 300 N/mm", "12"),
])
def test_one_that_a_part_has_or_a_test_gave_is_not_left_over(message, value):
    energies, unsettled = fe.taken_for_a_load([(value, False, "N/mm")], message)
    assert energies or unsettled
