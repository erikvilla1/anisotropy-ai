"""A simple question answered from the solvers with every number written by code (ADR-0248): made-up joints and hand-written replies, no model. Each number is worked here again."""

import math

import pytest

from anisotropy_api.direct import Answer, Direct


def stated(text: str) -> list[dict]:
    out = []
    for one in text.split("; "):
        path, _, value = one.partition(" ")
        number, _, unit = (value, "", "") if value.startswith("=") else value.partition(" ")
        out.append({"path": path, "value": number, "unit": unit or None})
    return out


def solved(message: str, kind: str, text: str) -> Direct:
    direct = Direct(message)
    found = direct.solve(kind, stated(text))
    assert "rows" in found, found
    return direct


BOND = ("Two aluminium straps, each 30 mm wide and 2 mm thick, overlap by 25 mm and are bonded with a 0.2 mm film whose shear modulus is 900 MPa and strength 40 MPa; aluminium E = 70 GPa. "
        "They are pulled with 6 kN. What is the peak shear stress in the adhesive? {ask}")
BONDED = ("adherends.load_in.modulus 70 GPa; adherends.load_out.modulus 70 GPa; steps.count 1; steps.1.length 25 mm; steps.1.load_in_thickness 2 mm; steps.1.load_out_thickness 2 mm; "
          "adhesives.count 1; adhesives.1.shear_modulus 900 MPa; adhesives.1.thickness 0.2 mm; adhesives.1.shear_strength 40 MPa; applied.force 6 kN; applied.width 30 mm")
LAMBDA = math.sqrt(900 / 0.2 * 2 / (70000 * 2))
PEAK = 200 * LAMBDA / 2 / math.tanh(LAMBDA * 25 / 2)
PEAK_ASK = {"quote": "What is the peak shear stress in the adhesive", "rows": ["s1.peak_shear"]}


def test_an_answer_is_the_results_own_name_value_and_unit():
    direct = solved(BOND.format(ask=""), "bonded_joint", BONDED)
    answer = direct.reply([PEAK_ASK])
    assert isinstance(answer, Answer), answer
    assert f"Largest shear stress in the adhesive under the load stated, at the end of the overlap where the part the load comes in through stops: {PEAK:.4g} MPa" in answer.text or f"{PEAK:.4g} MPa" in answer.text
    assert answer.not_used == [] and answer.asks == [] and answer.working


def test_a_factor_stated_for_a_bond_is_never_dropped():
    direct = solved(BOND.format(ask="Give the margin of safety with a factor of 1.5."), "bonded_joint", BONDED)
    ask = "Give the margin of safety with a factor of 1.5"
    refused = direct.reply([PEAK_ASK, {"quote": ask, "rows": ["s1.limit_margin"]}])
    assert "1.5" in refused["refused"][0] and "s1.limit_margin" in refused["refused"][0]
    direct.step("margin", {"reserve_factor": "s1.limit_reserve_factor", "factor": "1.5"})
    answer = direct.reply([PEAK_ASK, {"quote": ask, "rows": ["s2.margin"]}])
    assert isinstance(answer, Answer), answer
    assert f"with the factor of 1.5 counted: the load at which the adhesive reaches its shear strength, with the bond held flat: {40 / PEAK / 1.5 - 1:.4g}" in answer.text
    assert answer.not_used == []


def test_a_factor_is_not_taken_twice_or_made_up():
    direct = solved(BOND.format(ask="Give the margin of safety with a factor of 1.5."), "bonded_joint", BONDED)
    direct.step("margin", {"reserve_factor": "s1.limit_reserve_factor", "factor": "1.5"})
    assert "already" in direct.step("margin", {"reserve_factor": "s2.reserve_factor", "factor": "1.5"})["refused"][0]
    assert "not a factor the message states" in direct.step("margin", {"reserve_factor": "s1.limit_reserve_factor", "factor": "1.4"})["refused"][0]
    assert "design_load" in direct.step("allowed", {"of": "s1.load_total", "factor": "1.5"})["refused"][0]
    assert "allowed" in direct.step("design_load", {"load": "s1.limit_total", "factor": "1.5"})["refused"][0]


def test_a_factor_is_in_no_way_hidden_by_a_value_alike():
    """The film is 1.5 mm and so is nothing else: the factor of 1.5 is not the film's thickness, stated once or twice."""
    message = BOND.format(ask="Give the margin of safety with a factor of 1.5.").replace("0.2 mm film", "1.5 mm film")
    direct = solved(message, "bonded_joint", BONDED.replace("0.2 mm", "1.5 mm"))
    direct.solve("bonded_joint", stated(BONDED.replace("0.2 mm", "1.5 mm")))
    for one in ("s1", "s2"):
        assert "refused" in direct.reply([PEAK_ASK, {"quote": "Give the margin of safety with a factor of 1.5", "rows": [f"{one}.limit_margin"]}])


def test_one_calls_factor_does_not_stand_for_anothers():
    direct = solved(BOND.format(ask="Give the margin of safety with a factor of 1.5."), "bonded_joint", BONDED)
    direct.solve("bonded_joint", stated(BONDED))
    direct.step("margin", {"reserve_factor": "s2.limit_reserve_factor", "factor": "1.5"})
    refused = direct.reply([PEAK_ASK, {"quote": "Give the margin of safety with a factor of 1.5", "rows": ["s3.margin", "s1.limit_margin"]}])
    assert "s1.limit_margin" in refused["refused"][0]


def test_every_part_asked_has_to_be_answered_and_with_its_own_kind_of_result():
    direct = solved(BOND.format(ask="What is the margin of safety of the adhesive?"), "bonded_joint", BONDED)
    assert "leaves out" in direct.reply([PEAK_ASK])["refused"][0]
    wrong = direct.reply([PEAK_ASK, {"quote": "What is the margin of safety of the adhesive", "rows": ["s1.peak_shear"]}])
    assert "asks for a margin of safety" in wrong["refused"][0]
    assert "is no result" in direct.reply([{"quote": "What is the peak shear stress in the adhesive", "rows": ["s1.peak"]}])["refused"][0]
    assert "not words of the message" in direct.reply([{"quote": "What is the bond's strength", "rows": ["s1.peak_shear"]}])["refused"][0]
    assert isinstance(direct.reply([PEAK_ASK, {"quote": "What is the margin of safety of the adhesive", "rows": ["s1.limit_margin"]}]), Answer)


def test_a_value_the_message_does_not_write_is_refused():
    found = Direct(BOND.format(ask="")).solve("bonded_joint", stated(BONDED.replace("40 MPa", "45 MPa")))
    assert "rows" not in found and "45" in found["refused"][0]


def test_a_missing_value_is_asked_for_and_nothing_is_made_up():
    message = BOND.format(ask="").replace(" whose shear modulus is 900 MPa and strength 40 MPa", "")
    direct = Direct(message)
    entries = "; ".join(one for one in BONDED.split("; ") if "shear_modulus" not in one and "shear_strength" not in one)
    found = direct.solve("bonded_joint", stated(entries))
    assert "rows" not in found and "shear modulus" in found["needs"]
    answer = direct.reply([{"quote": "What is the peak shear stress in the adhesive", "needs": "s1"}])
    assert isinstance(answer, Answer) and "shear modulus" in answer.text and answer.asks
    # a value that is in the message is never asked for
    lazy = Direct(BOND.format(ask=""))
    lazy.solve("bonded_joint", stated(entries))
    assert "900" in lazy.reply([{"quote": "What is the peak shear stress in the adhesive", "needs": "s1"}])["refused"][0]


RIVET = ("A rivet lap joins a 0.080 in sheet to a 0.050 in sheet. The rivets are 1/4 in in diameter and allowed 40 ksi in shear. The bearing strengths are 100 ksi for the 0.080 in sheet and "
         "70 ksi for the 0.050 in one. How many rivets does it need for 7000 lb with a factor of safety of 1.5?")
RIVETED = ("units US; shear single; members.inner.thickness 0.080 in; members.inner.bearing_strength 100 ksi; members.outer.thickness 0.050 in; members.outer.bearing_strength 70 ksi; "
           "bolt.diameter 0.25 in; bolt.shear_strength 40 ksi; applied.force 7000 lb; safety.factor 1.5")
MANY = "How many rivets does it need for 7000 lb with a factor of safety of 1.5"


def test_a_number_of_rivets_is_found_from_the_weakest_way_of_failing_with_the_factor():
    direct = solved(RIVET, "bolted_joint", RIVETED)
    assert "not the least" in direct.step("count", {"needed": "7000 lb", "each": "s1.bolt_shear_per_bolt", "factor": "1.5"})["refused"][0]
    direct.step("count", {"needed": "7000 lb", "each": "s1.least_per_bolt"})
    assert "1.5" in direct.reply([{"quote": MANY, "rows": ["s2.count"]}])["refused"][0]
    direct.step("count", {"needed": "7000 lb", "each": "s1.least_per_bolt", "factor": "1.5"})
    answer = direct.reply([{"quote": MANY, "rows": ["s3.count", "s1.least_by"]}])
    assert isinstance(answer, Answer), answer
    each = min(40000 * math.pi / 64, 100000 * 0.25 * 0.08, 70000 * 0.25 * 0.05)
    assert f": {math.ceil(7000 * 1.5 / each)}\n" in answer.text and "Number needed, at least, with the factor of 1.5 counted: 7000 lb over 875 lb each (least load one bolt can carry)" in answer.text
    assert "Not checked: " in answer.text and "tension across the holes" in answer.text and "shear-out" in answer.text
    assert answer.not_used == [] and not any("1 row" in line for line in answer.working)  # nobody said how many rows


def test_a_counted_joint_takes_its_factor_in_the_solver_and_no_step_adds_it_again():
    message = RIVET.replace("How many rivets does it need for 7000 lb", "12 rivets stand in one row across a 15 in width and carry 7000 lb. What is the margin of safety")
    direct = solved(message, "bolted_joint", RIVETED + "; layout.width 15 in; rows.count 1; rows.all.bolts 12")
    margin = next(row for row in direct.rows if row.startswith("s1.bearing_outer") and row.endswith("margin"))
    assert "already" in direct.step("margin", {"reserve_factor": margin.replace("margin", "reserve_factor"), "factor": "1.5"})["refused"][0]
    answer = direct.reply([{"quote": "What is the margin of safety with a factor of safety of 1.5", "rows": [margin]}])
    assert isinstance(answer, Answer), answer
    assert f"{12 * 70000 * 0.25 * 0.05 / 7000 / 1.5 - 1:.4g}" in answer.text


def test_a_result_is_shown_in_the_unit_asked_for():
    direct = solved(BOND.format(ask="What load does the adhesive reach its strength at, in kN?"), "bonded_joint", BONDED)
    ask = "What load does the adhesive reach its strength at, in kN"
    answer = direct.reply([PEAK_ASK, {"quote": ask, "rows": ["s1.limit_total"]}])
    assert isinstance(answer, Answer), answer
    assert f": {40 / PEAK * 6:.4g} kN" in answer.text
    assert "in kN" in direct.reply([PEAK_ASK, {"quote": ask, "rows": ["s1.peak_shear"]}])["refused"][0]


def test_what_nothing_here_works_is_said_in_words_without_a_number_or_a_verdict():
    direct = solved(BOND.format(ask="How many load cycles does it last?"), "bonded_joint", BONDED)
    ask = {"quote": "How many load cycles does it last"}
    assert "a number" in direct.reply([PEAK_ASK, ask | {"cannot": "It lasts about 10000 cycles."}])["refused"][0]
    assert "a number" in direct.reply([PEAK_ASK, ask | {"cannot": "It lasts a hundred cycles."}])["refused"][0]
    assert "a verdict" in direct.reply([PEAK_ASK, ask | {"cannot": "It is safe for any number of cycles."}])["refused"][0]
    answer = direct.reply([PEAK_ASK, ask | {"cannot": "it takes a fatigue curve of the adhesive, measured at the joint's stress ratio"}])
    assert isinstance(answer, Answer) and "This is not calculated here. It takes a fatigue curve" in answer.text


def test_a_value_nothing_used_is_said():
    direct = solved(BOND.format(ask="").replace("aluminium E = 70 GPa", "aluminium E = 70 GPa, nu = 0.33"), "bonded_joint", BONDED)
    answer = direct.reply([PEAK_ASK])
    assert isinstance(answer, Answer) and any("0.33" in words for words in answer.not_used) and "not used here" in answer.text


@pytest.mark.parametrize("name, given, key, value, unit", [
    ("total", {"per_width": "210 N/mm", "width": "45 mm"}, "total", 210 * 45, "N"),
    ("per_width", {"total": "9 kN", "width": "45 mm"}, "per_width", 200, "N/mm"),
    ("stress_load", {"stress": "80 MPa", "thickness": "3 mm"}, "load", 240, "N/mm"),
    ("load_stress", {"load": "210 N/mm", "thickness": "3 mm"}, "stress", 70, "MPa"),
    ("share", {"total": "9 kN", "count": "6"}, "share", 1.5, "kN"),
    ("shear_modulus", {"modulus": "3.1 GPa", "poisson": "0.37"}, "shear_modulus", 3.1 / 2.74, "GPa"),
    ("design_load", {"load": "9 kN", "factor": "1.6"}, "load", 14.4, "kN"),
    ("ratio", {"of": "210 N/mm", "over": "80 MPa"}, None, None, None),
    ("total", {"per_width": "9 kN", "width": "45 mm"}, None, None, None),
    ("share", {"total": "9 kN", "count": "1.6"}, None, None, None),
    ("total", {"per_width": "211 N/mm", "width": "45 mm"}, None, None, None),
    ("stiffness", {"modulus": "=3.1 GPa*2", "thickness": "3 mm"}, None, None, None),
    ("weigh", {"modulus": "3.1 GPa"}, None, None, None),
])
def test_a_step_works_one_simple_thing_on_the_messages_numbers(name, given, key, value, unit):
    direct = Direct("A strip 45 mm wide and 3 mm thick is at 80 MPa or 210 N/mm or 9 kN, on 6 pins with a factor of safety of 1.6; the resin has E = 3.1 GPa and nu = 0.37.")
    found = direct.step(name, given)
    if key is None:
        assert "refused" in found
        return
    row = next(one for one in found["rows"] if one["id"] == f"s1.{key}")
    assert row["value"] == pytest.approx(value) and row["unit"] == unit


def test_two_joints_are_told_apart():
    message = BOND.format(ask="").replace("0.2 mm film", "0.2 mm or a 0.4 mm film")
    direct = solved(message, "bonded_joint", BONDED)
    direct.solve("bonded_joint", stated(BONDED.replace("0.2 mm", "0.4 mm")))
    answer = direct.reply([{"quote": "What is the peak shear stress in the adhesive", "rows": ["s1.peak_shear", "s2.peak_shear"]}])
    assert isinstance(answer, Answer), answer
    assert "A: a bonded joint with adhesives 1 thickness 0.2 mm" in answer.text and "\nB. Largest shear stress" in answer.text
    assert answer.not_used == []


def test_a_result_that_reads_too_strong_alone_is_shown_with_the_lower_ones():
    """The lap held flat has a positive margin; with the bending counted its peel comes first, below the load stated."""
    message = BOND.format(ask="What is the margin of safety of the adhesive in shear?").replace("strength 40 MPa", "strength 40 MPa and peel strength 30 MPa")
    direct = solved(message, "bonded_joint", BONDED + "; adhesives.1.peel_strength 30 MPa")
    flat, first = direct.rows["s1.limit_margin"], direct.rows["s1.first_margin"]
    assert first.value < flat.value
    answer = direct.reply([PEAK_ASK, {"quote": "What is the margin of safety of the adhesive in shear", "rows": ["s1.limit_margin"]}])
    assert isinstance(answer, Answer), answer
    assert f"{first.name}: {first.value:.4g}" in answer.text and "the adhesive in peel" in answer.text
    assert f"{direct.rows['s1.bent_peak_shear'].value:.4g} MPa" in answer.text
    assert "Not checked: " in answer.text and "breaking, as no strength is stated for them" in answer.text and answer.assumptions


def test_a_step_on_such_a_result_is_worked_on_the_lower_ones_too():
    direct = solved(BOND.format(ask="Give the margin of safety with a factor of 1.5."), "bonded_joint", BONDED)
    direct.step("margin", {"reserve_factor": "s1.limit_reserve_factor", "factor": "1.5"})
    answer = direct.reply([PEAK_ASK, {"quote": "Give the margin of safety with a factor of 1.5", "rows": ["s2.margin"]}])
    assert isinstance(answer, Answer), answer
    lower = direct.rows["s1.bent_limit_reserve_factor"].value / 1.5 - 1
    assert lower < 40 / PEAK / 1.5 - 1 and f"{lower:.4g}" in answer.text


def test_a_load_carried_in_another_form_still_takes_the_factor():
    message = BOND.format(ask="What load on the whole joint does the adhesive hold, with a factor of 1.5?")
    direct = solved(message, "bonded_joint", BONDED)
    direct.step("total", {"per_width": "s1.limit_load", "width": "30 mm"})
    assert "1.5" in direct.reply([PEAK_ASK, {"quote": "What load on the whole joint does the adhesive hold, with a factor of 1.5", "rows": ["s2.total"]}])["refused"][0]
    direct.step("allowed", {"of": "s2.total", "factor": "1.5"})
    answer = direct.reply([PEAK_ASK, {"quote": "What load on the whole joint does the adhesive hold, with a factor of 1.5", "rows": ["s3.allowed"]}])
    assert isinstance(answer, Answer), answer
    assert f"{40 / PEAK * 6000 / 1.5:.0f} N" in answer.text
