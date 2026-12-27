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


BOND = ("Two aluminium straps, each 30 mm wide and 2 mm thick, overlap by 25 mm in a single lap and are bonded with a 0.2 mm film whose shear modulus is 900 MPa and strength 40 MPa; aluminium E = 70 GPa. "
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
    assert "shear modulus" in found["needs_for_the_rest"] and all("verage" in row["name"] or row["kind"] == "load per width" for row in found["rows"])  # the averages need none
    assert "refused" in direct.reply([{"quote": "What is the peak shear stress in the adhesive", "rows": ["s1.average_shear"]}])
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
    message = RIVET.replace("How many rivets does it need for 7000 lb", "12 rivets stand in one row across a 15 in width, and the joint carries 7000 lb. What is the margin of safety")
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
    direct = Direct("A strip 45 mm wide and 3 mm thick is at 80 MPa or 210 N/mm or 9 kN in all, on 6 pins with a factor of safety of 1.6; the resin has E = 3.1 GPa and nu = 0.37.")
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


# ------------------------------------------------------------------------------------------------ what a reply may never pass off as something else

TWO = "Give the margin of safety with a factor of 2"
LAP = ("Two plates 3.4 mm thick and 120 mm wide are joined by 4 bolts of 7 mm in one row in single shear, with holes of 7 mm. The bolts hold 290 MPa in shear. "
       "Both plates hold 510 MPa in bearing. The joint carries 22 kN. {ask}")
LAPPED = ("units mm-MPa; shear single; members.inner.thickness 3.4 mm; members.inner.bearing_strength 510 MPa; members.outer.thickness 3.4 mm; members.outer.bearing_strength 510 MPa; "
          "bolt.diameter 7 mm; bolt.hole_diameter 7 mm; bolt.shear_strength 290 MPa; rows.count 1; rows.1.bolts 4; layout.width 120 mm; applied.force 22 kN")


def bonded(ask: str) -> Direct:
    return solved(BOND.format(ask=ask), "bonded_joint", BONDED)


def bolted(ask: str, more: str = "") -> Direct:
    return solved(LAP.format(ask=ask), "bolted_joint", LAPPED + more)


def refused(found) -> str:
    assert isinstance(found, dict) and "refused" in found, found
    return " ".join(found["refused"])


def test_a_factor_equal_to_a_thickness_stated_for_two_parts_is_not_dropped():
    """The 2 mm is one number of the message and two of the joint: the second one is not the factor of 2."""
    direct = bonded(TWO + ".")
    assert "s1.limit_margin" in refused(direct.reply([PEAK_ASK, {"quote": TWO, "rows": ["s1.limit_margin"]}]))
    assert any("factor of 2" in words for words in direct.reply([PEAK_ASK, {"quote": TWO, "cannot": "x"}]).not_used)


def test_a_step_that_counts_the_factor_on_one_result_does_not_stand_for_another():
    direct = bonded(TWO + ".")
    direct.step("design_load", {"load": "s1.load_total", "factor": "2"})
    assert "s1.limit_margin" in refused(direct.reply([PEAK_ASK, {"quote": TWO, "rows": ["s1.limit_margin", "s2.load"]}]))
    direct.step("allowed", {"of": "s1.bent_limit_total", "factor": "2"})
    assert "s1.limit_margin" in refused(direct.reply([PEAK_ASK, {"quote": TWO, "rows": ["s1.limit_margin", "s3.allowed"]}]))
    direct.step("margin", {"reserve_factor": "s1.limit_reserve_factor", "factor": "2"})
    answer = direct.reply([PEAK_ASK, {"quote": TWO, "rows": ["s1.limit_margin", "s4.margin"]}])  # the same result with and without it, each saying which
    assert isinstance(answer, Answer), answer
    assert f"{40 / PEAK / 2 - 1:.4g}" in answer.text


def test_a_design_load_counts_the_factor_for_the_margin_worked_from_it():
    direct = bonded(TWO + ".")
    direct.step("design_load", {"load": "s1.load_total", "factor": "2"})
    direct.step("margin", {"strength": "s1.limit_total", "stress": "s2.load"})
    answer = direct.reply([PEAK_ASK, {"quote": TWO, "rows": ["s3.margin", "s1.limit_margin"]}])
    assert isinstance(answer, Answer), answer
    assert direct.rows["s3.margin"].value == pytest.approx(40 / PEAK / 2 - 1)


def test_a_result_without_the_factor_is_not_shown_alone_where_the_solver_counted_it():
    ask = "What load can the joint carry with a factor of safety of 2"
    direct = bolted(ask + "?", "; safety.factor 2")
    assert "s1.first_total" in refused(direct.reply([{"quote": ask, "rows": ["s1.first_total"]}]))
    direct.step("margin", {"strength": "s1.first_total", "stress": "s1.load_total"})
    assert "s2.reserve_factor" in refused(direct.reply([{"quote": ask, "rows": ["s1.allowed_total", "s2.reserve_factor"]}]))
    answer = direct.reply([{"quote": ask, "rows": ["s1.first_total", "s1.allowed_total"]}])
    assert isinstance(answer, Answer) and f"{4 * 290 * math.pi * 49 / 4 / 2:.0f} N" in answer.text


def test_a_margin_of_the_messages_own_numbers_takes_the_factor_too():
    message = "A strap has a strength of 80 MPa and is stressed to 30 MPa. What is its margin of safety with a factor of safety of 2?"
    direct = Direct(message)
    ask = "What is its margin of safety with a factor of safety of 2"
    direct.step("margin", {"strength": "80 MPa", "stress": "30 MPa"})
    assert "s1.margin" in refused(direct.reply([{"quote": ask, "rows": ["s1.margin"]}]))
    direct.step("margin", {"strength": "80 MPa", "stress": "30 MPa", "factor": "2"})
    answer = direct.reply([{"quote": ask, "rows": ["s2.margin"]}])
    assert isinstance(answer, Answer) and f"{80 / 30 / 2 - 1:.4g}" in answer.text


def test_poissons_ratio_is_no_factor_of_safety():
    direct = solved(BOND.format(ask="What is the margin of safety of the adhesive?").replace("aluminium E = 70 GPa", "aluminium E = 70 GPa, nu = 0.33"), "bonded_joint", BONDED)
    answer = direct.reply([PEAK_ASK, {"quote": "What is the margin of safety of the adhesive", "rows": ["s1.limit_margin"]}])
    assert isinstance(answer, Answer) and any("0.33" in words for words in answer.not_used)


@pytest.mark.parametrize("of, over", [("s1.limit_total", "s1.load_total"), ("s1.load_total", "s1.limit_total"), ("s1.limit_total", "6 kN"), ("6 kN", "s1.limit_total"), ("40 MPa", "s1.peak_shear"),
                                      ("s1.peak_shear", "40 MPa"), ("s1.limit_reserve_factor", "0.2 mm")])
def test_a_ratio_is_no_reserve_factor_by_another_name(of, over):
    """What can be carried over what is there takes the factor, and says what was not checked: that is the step margin."""
    found = bonded("How far is it from failing, with a factor of 2?").step("ratio", {"of": of, "over": over})
    assert "margin" in refused(found) or "same kind" in refused(found)


def test_a_ratio_of_two_results_alike_is_worked():
    message = BOND.format(ask="How much more does it carry with the thicker film, with a factor of 2?").replace("0.2 mm film", "0.2 mm or a 0.4 mm film")
    direct = solved(message, "bonded_joint", BONDED)
    direct.solve("bonded_joint", stated(BONDED.replace("0.2 mm", "0.4 mm")))
    direct.step("ratio", {"of": "s2.limit_total", "over": "s1.limit_total"})
    assert direct.rows["s3.ratio"].value == pytest.approx(direct.rows["s2.limit_total"].value / direct.rows["s1.limit_total"].value)
    direct.step("allowed", {"of": "s1.limit_total", "factor": "2"})
    assert "refused" in direct.step("ratio", {"of": "s2.limit_total", "over": "s4.allowed"})  # one with the factor, one without
    direct.step("ratio", {"of": "s1.peak_shear", "over": "s1.average_shear"})
    assert direct.rows["s5.ratio"].value == pytest.approx(PEAK / 8)


def test_a_ratio_with_an_unnamed_number_of_the_message_still_takes_the_factor():
    """35 MPa may be an allowable the plan never stated: the ratio is held to the factor as a margin is."""
    message = BOND.format(ask="How does that compare with 35 MPa, with a factor of 2?")
    direct = solved(message, "bonded_joint", BONDED)
    direct.step("ratio", {"of": "35 MPa", "over": "s1.peak_shear"})
    assert "s2.ratio" in refused(direct.reply([PEAK_ASK, {"quote": "How does that compare with 35 MPa, with a factor of 2", "rows": ["s2.ratio"]}]))


@pytest.mark.parametrize("name, given", [
    ("margin", {"strength": "s1.first_total", "stress": "s1.bolt_load"}),  # the whole joint over one bolt
    ("margin", {"strength": "s1.first_total", "stress": "5.5 kN"}),  # the same with the message's number
    ("margin", {"strength": "s1.first_load", "stress": "s1.first_total"}),
    ("margin", {"strength": "s1.bearing_inner_reserve_factor", "stress": "0.5"}),  # a plain number is no stress
    ("margin", {"strength": "510 MPa", "stress": "s1.bolt_shear"}),  # a bearing strength over a shear stress
    ("ratio", {"of": "s1.first_total", "over": "s1.bolt_load"}),
    ("ratio", {"of": "s1.first_total", "over": "s1.bolt_shear_per_bolt"}),
    ("design_load", {"load": "290 MPa", "factor": "2"}),  # a strength is not raised by the factor
])
def test_a_margin_sets_like_against_like(name, given):
    direct = bolted("Each bolt then takes 5.5 kN. What is the margin of safety with a factor of 2 or 0.5?")
    refused(direct.step(name, given))


def test_a_margin_of_a_joint_under_its_own_load_is_worked():
    direct = bolted("What is the margin of safety?")
    whole = 4 * 290 * math.pi * 49 / 4 / 22000
    for n, given in enumerate(({"strength": "s1.first_total", "stress": "s1.load_total"}, {"strength": "s1.first_total", "stress": "22 kN"}, {"strength": "s1.bolt_shear_per_bolt", "stress": "s1.bolt_load"}), start=2):
        direct.step("margin", given)
        assert direct.rows[f"s{n}.reserve_factor"].value == pytest.approx(whole)


def test_a_margin_is_of_one_joint():
    direct = solved(BOND.format(ask="And at 9 kN?"), "bonded_joint", BONDED)
    direct.solve("bonded_joint", stated(BONDED.replace("6 kN", "9 kN")))
    assert "refused" in direct.step("margin", {"strength": "s2.limit_total", "stress": "s1.load_total"})
    assert "refused" in direct.step("margin", {"strength": "s1.limit_total", "stress": "9 kN"})


def test_the_factor_is_not_counted_on_both_sides():
    direct = bolted("What is the margin of safety with a factor of 2?")
    direct.step("allowed", {"of": "s1.first_total", "factor": "2"})
    direct.step("design_load", {"load": "s1.load_total", "factor": "2"})
    assert "once" in refused(direct.step("margin", {"strength": "s2.allowed", "stress": "s3.load"}))


def test_a_strength_of_the_message_in_another_form_still_takes_the_factor():
    ask = "What load for each mm of width does a strap carry with a factor of 2"
    direct = Direct(f"A strap 3 mm thick has a strength of 80 MPa. {ask}?")
    direct.step("stress_load", {"stress": "80 MPa", "thickness": "3 mm"})
    assert "s1.load" in refused(direct.reply([{"quote": ask, "rows": ["s1.load"]}]))
    direct.step("allowed", {"of": "s1.load", "factor": "2"})
    assert isinstance(direct.reply([{"quote": ask, "rows": ["s2.allowed"]}]), Answer)


@pytest.mark.parametrize("words", ["The bond is strong and will survive this load", "Peel would not be a problem for this joint", "The plates are far stronger than the glue, so they never break",
                                   "It carries double what is needed", "it takes a fatigue curve of the adhesive"])
def test_the_ais_own_words_are_never_shown(words):
    direct = bonded("How many load cycles does it last?")
    answer = direct.reply([PEAK_ASK, {"quote": "How many load cycles does it last", "cannot": words}])
    assert isinstance(answer, Answer) and answer.text.count("This is not calculated here.") == 1
    assert words.lower() not in answer.text.lower() and not any(words.lower() in line.lower() for line in [*answer.working, *answer.assumptions, *answer.not_used, *answer.asks])


# ------------------------------------------------------------------------- one bolt's load is never set against the whole joint's, however it got there

SHEARED = 290 * math.pi * 49 / 4  # what one bolt of LAP holds, N; its bearing, 510 * 7 * 3.4, is more
SAFE = "What is the margin of safety with a factor of 2"
NEEDS = "How many bolts are needed with a factor of 2"
UNLOADED = LAPPED.replace("; applied.force 22 kN", "")
ONE_BOLTS = ["Each of four bolts carries 10 kN", "Each bolt carries 10 kN", "The bolts carry 10 kN each", "The bolt load is 10 kN", "The most loaded bolt takes 10 kN", "The load on a single 7 mm bolt is 10 kN",
             "10 kN goes into each hole", "10 kN arrives at every hole", "The load is 10 kN a bolt", "Any one of the bolts sees 10 kN", "A bolt gets 10 kN", "10 kN passes through the first fastener"]


def lapped(load: str, ask: str, entries: str = UNLOADED) -> Direct:
    return solved(LAP.format(ask=ask + "?").replace("The joint carries 22 kN", load), "bolted_joint", entries)


@pytest.mark.parametrize("load", [*ONE_BOLTS, "The load is 10 kN", "Another joint carries 10 kN"])
def test_a_load_that_is_not_said_to_be_the_whole_joints_is_not_set_against_it(load):
    """Right for ten kilonewtons on each bolt: 11.16 / 10 / 2 - 1 = -0.442. The whole joint over one bolt read 1.232."""
    direct = lapped(load, SAFE)
    refused(direct.step("margin", {"strength": "s1.first_total", "stress": "10 kN", "factor": "2"}))
    direct.step("design_load", {"load": "10 kN", "factor": "2"})
    refused(direct.step("margin", {"strength": "s1.first_total", "stress": "s2.load"}))
    refused(direct.step("ratio", {"of": "s1.first_total", "over": "s2.load"}))


@pytest.mark.parametrize("load", ONE_BOLTS)
def test_one_bolts_load_is_not_the_whole_that_a_number_of_bolts_has_to_carry(load):
    """Right for the four at ten kilonewtons each: 40 * 2 / 11.16, so 8. One bolt's load as the whole gave 2."""
    direct = lapped(load, NEEDS)
    direct.step("design_load", {"load": "10 kN", "factor": "2"})
    refused(direct.step("count", {"needed": "10 kN", "each": "s1.bolt_shear_per_bolt", "factor": "2"}))
    refused(direct.step("count", {"needed": "s2.load", "each": "s1.bolt_shear_per_bolt"}))
    refused(direct.step("share", {"total": "10 kN", "count": "4"}))
    refused(direct.step("share", {"total": "s2.load", "count": "4"}))
    refused(direct.step("per_width", {"total": "10 kN", "width": "120 mm"}))


@pytest.mark.parametrize("load", ONE_BOLTS)
def test_the_solver_does_not_take_one_bolts_load_for_the_joints_either(load):
    direct = Direct(LAP.format(ask=SAFE + "?").replace("The joint carries 22 kN", load))
    refused(direct.solve("bolted_joint", stated(LAPPED.replace("22 kN", "10 kN"))))


def test_one_bolts_load_is_set_against_what_one_bolt_holds():
    direct = lapped("Each bolt carries 10 kN", SAFE)
    direct.step("design_load", {"load": "10 kN", "factor": "2"})
    direct.step("margin", {"strength": "s1.bolt_shear_per_bolt", "stress": "s2.load"})
    assert direct.rows["s3.margin"].value == pytest.approx(SHEARED / 20000 - 1, rel=1e-3)


def test_a_load_with_its_factor_on_is_still_held_to_the_load_the_joint_was_worked_under():
    direct = lapped("The joint carries 22 kN. Another joint carries 5 kN", SAFE, LAPPED)
    direct.step("design_load", {"load": "5 kN", "factor": "2"})
    assert "worked under" in refused(direct.step("margin", {"strength": "s1.first_total", "stress": "s2.load"}))
    direct.step("design_load", {"load": "22 kN", "factor": "2"})
    direct.step("margin", {"strength": "s1.first_total", "stress": "s3.load"})
    assert direct.rows["s4.margin"].value == pytest.approx(4 * SHEARED / 44000 - 1, rel=1e-3)
    direct.step("share", {"total": "22 kN", "count": "4"})
    direct.step("margin", {"strength": "s1.bolt_shear_per_bolt", "stress": "s5.share", "factor": "2"})
    assert direct.rows["s6.margin"].value == pytest.approx(4 * SHEARED / 44000 - 1, rel=1e-3)


@pytest.mark.parametrize("load", ["How many bolts are needed for 40 kN with a factor of 2", "The splice carries 40 kN. " + NEEDS, "The bolts carry 40 kN in all. " + NEEDS])
def test_a_number_of_bolts_is_found_for_the_whole_load(load):
    direct = Direct(LAP.format(ask="").replace("The joint carries 22 kN. ", load + "?"))
    direct.solve("bolted_joint", stated(UNLOADED))
    direct.step("count", {"needed": "40 kN", "each": "s1.bolt_shear_per_bolt", "factor": "2"})
    assert direct.rows["s2.count"].value == 8


def test_the_factor_does_not_hide_that_a_way_of_failing_is_not_the_first():
    """Bearing over the factor is less than shear without it, and is still not what one bolt holds."""
    direct = lapped("The joint carries 22 kN", NEEDS, LAPPED)
    direct.step("allowed", {"of": "s1.bearing_inner_per_bolt", "factor": "2"})
    assert "not the least" in refused(direct.step("count", {"needed": "22 kN", "each": "s2.allowed"}))


def test_a_load_shared_by_rows_is_not_one_bolts():
    direct = lapped("The joint carries 22 kN on 2 plates", NEEDS, LAPPED)
    direct.step("share", {"total": "s1.first_total", "count": "2"})
    refused(direct.step("count", {"needed": "22 kN", "each": "s2.share", "factor": "2"}))


@pytest.mark.parametrize("words", ["Use a factor of safety nu = 1.5", "The safety factor nu is 1.5", "Use a safety factor ν of 1.5", "Design it with ν = 1.5"])
def test_a_factor_of_safety_written_nu_is_no_poissons_ratio(words):
    direct = solved(BOND.format(ask=f"Give the margin of safety. {words}."), "bonded_joint", BONDED)
    assert "1.5" in refused(direct.reply([PEAK_ASK, {"quote": "Give the margin of safety", "rows": ["s1.limit_margin"]}]))


def test_a_composites_net_section_asks_for_what_it_waits_for():
    direct = Direct("Single shear, one row of 3 bolts of 6 mm across a 60 mm wide composite plate 3 mm thick, both plates alike. The joint carries 9 kN. Tensile strength 400 MPa. What is the net section margin?")
    stated = [("shear", "single", None), ("rows.count", "1", None), ("rows.1.bolts", "3", None), ("bolt.diameter", "6", "mm"), ("members.all.thickness", "3", "mm"), ("members.all.material", "composite", None),
              ("members.all.tension_strength", "400", "MPa"), ("layout.width", "60", "mm"), ("applied.force", "9", "kN")]
    found = direct.solve("bolted_joint", [{"path": path, "value": value, "unit": unit} for path, value, unit in stated])
    assert "rows" not in found and "stress concentration Kte" in found["needs"] and "bearing" not in found["needs"]
