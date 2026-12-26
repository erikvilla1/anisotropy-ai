"""A step's value the sentence fixes by a relation of values it writes: the model names the relation and quotes, the server works the value
out and the plan shows the working (ADR-0207). Every statement here is made up for the test."""

from __future__ import annotations

import pytest
from anisotropy_api import planner
from conftest import needs_test_database
from test_planner import COUPON, PLATE, a_plan, planning, project, scripted, step  # noqa: F401  (planning is a fixture)

SENTENCE = "Pull a 16-ply coupon 2.4 mm thick, 30 mm wide, with 15 % of the 8 kN load, and tell me the stress."


def derived(relation, *inputs):
    return {"relation": relation, "inputs": list(inputs)}


def with_derived(tool, quote, worked, **given):
    return {**step(tool, quote, **given), "derived": worked}


def test_a_row_the_sentence_fixes_by_a_share_is_worked_out_and_shown():
    plan = {"steps": [with_derived("stack", "16-ply coupon 2.4 mm thick", derived("share", "2.4 mm thick", "16-ply"), key="ply_thickness"),
                      step("run", "tell me the stress")], "question": None, "unread": []}
    checked = planner.check_plan(plan, SENTENCE, COUPON)
    assert checked.ok, checked.reasons
    first = checked.steps[0]
    assert first["change"] == {"action": "row", "key": "ply_thickness", "value": "0.15", "unit": "mm"}
    assert first["derived"] == "Ply thickness = 2.4 mm / 16 = 0.15 mm"
    assert first["line"].endswith("(Ply thickness = 2.4 mm / 16 = 0.15 mm)")


def test_a_ratio_names_the_value_by_its_own_other_side():
    sentence = "Set the coupon so that L/w = 12 with w = 25 mm, then run it."
    plan = {"steps": [with_derived("size", "L/w = 12 with w = 25 mm", derived("ratio", "L/w = 12", "w = 25 mm"), key="length"),
                      step("run", "then run it")], "question": None, "unread": []}
    checked = planner.check_plan(plan, sentence, COUPON)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"]["value"] == "300" and checked.steps[0]["derived"] == "L = 12 × 25 mm = 300 mm"


def test_a_load_the_sentence_fixes_by_a_percentage():
    sentence = "Clamp the bottom edge and pull the top edge with 15 % of the 8 kN service load."
    plan = {"steps": [step("hold", "Clamp the bottom edge", region="Edge-Bottom", dofs=[1, 2, 3, 4, 5, 6]),
                      with_derived("force", "pull the top edge with 15 % of the 8 kN service load", derived("percent", "15 %", "8 kN"),
                               region="Edge-Top", sense="tension")],
            "question": None, "unread": []}
    checked = planner.check_plan(plan, sentence, PLATE)
    assert checked.ok, checked.reasons
    assert checked.steps[1]["change"]["value"] == "1.2" and checked.steps[1]["change"]["unit"] == "kN"
    assert checked.steps[1]["derived"] == "Force = 15 % of 8 kN = 1.2 kN"


def test_the_model_gives_no_value_of_its_own_and_no_number_the_sentence_does_not_write():
    worked = derived("share", "2.4 mm thick", "16-ply")
    own = {"steps": [with_derived("stack", "16-ply coupon 2.4 mm thick", worked, key="ply_thickness", value="0.15", unit="mm")],
           "question": None, "unread": []}
    assert planner.check_plan(own, SENTENCE, COUPON).reasons == [
        "step 1: a derived value is the software's to work out: give the step's value and unit as null"]
    computed = {"steps": [step("stack", "16-ply coupon 2.4 mm thick", key="ply_thickness", value="0.15", unit="mm")], "question": None,
                "unread": []}
    assert planner.check_plan(computed, SENTENCE, COUPON).reasons == [
        "step 1: 0.15 is not a number the sentence writes; a value is copied as written and the tools convert it"]


def test_words_that_leave_a_ratio_open_are_asked_of_the_engineer():
    sentence = "A coupon with an aspect ratio of 10 and a width of 25 mm; run it."
    plan = {"steps": [with_derived("size", "aspect ratio of 10", derived("ratio", "aspect ratio of 10", "width of 25 mm"), key="length"),
                      step("run", "run it")], "question": None, "unread": []}
    reasons = planner.check_plan(plan, sentence, COUPON).reasons
    assert reasons == ['step 1: "aspect ratio of 10" does not say which size it divides by which: say it as top over bottom (a/h = 10): '
                       "plan nothing and ask the engineer"]


def test_a_derived_value_feeds_a_later_one_only_by_its_shown_line():
    sentence = "Make the coupon 200 mm long with L/w = 8, and give it eight plies across w."
    width = with_derived("size", "L/w = 8", derived("ratio", "L/w = 8", "200 mm long"), key="width")
    plies = with_derived("stack", "eight plies across w", derived("share", "@w", "eight plies"), key="ply_thickness")
    checked = planner.check_plan({"steps": [width, plies], "question": None, "unread": []}, sentence, COUPON)
    # "200 mm long" names neither L nor w, so the first is asked, and the second has no line before it to take
    assert checked.reasons[0].startswith("step 1: the words do not say whether 200 mm is L or w of L/w = 8: say which")
    assert checked.reasons[1] == ("step 2: the total names @w, and no line of that name is shown before it: a derived value feeds another "
                                  "only once it is shown as its own line")


def test_the_schema_takes_a_relation_and_its_quotes_and_stays_within_the_apis_limits():
    item = planner.plan_schema(COUPON)["properties"]["steps"]["items"]
    assert item["required"] == ["tool", "args", "quote", "derived"]
    worked = item["properties"]["derived"]["anyOf"][0]
    assert worked["properties"]["relation"]["enum"] == ["ratio", "share", "percent", "working"]
    assert worked["properties"]["inputs"] == {"type": "array", "items": {"type": "string"}}


# ------------------------------------------------------------------------------------- a share in each of several cases (amendment)

CASES_SENTENCE = ("A square panel 300 mm a side, six plies of equal thickness, [0/45/-45]s. Solve it at three total thicknesses: "
                  "15 mm, 5 mm and 3 mm, and tell me the stress.")
THICKNESSES = ["15 mm", "5 mm", "3 mm"]


def case_share(case: str) -> dict:
    return {"cases": THICKNESSES, "case": case, "question": None, "unread": [],
            "steps": [with_derived("stack", "six plies of equal thickness", derived("share", case, "six plies of equal thickness"),
                                   key="ply_thickness"),
                      step("run", "Solve it"), step("answer", "tell me the stress", question="What is the stress?")]}


def test_each_case_of_several_totals_works_out_its_own_share_though_one_total_ends_another():
    """A case's own words stay whole when the other cases' are taken out of the sentence: "5 mm" is not the end of "15 mm", so the
    first case keeps its total, and each case works out its ply thickness from its own."""
    for done, case, ply in (([], "15 mm", "2.5"), (["15 mm"], "5 mm", "0.833333333333"), (["15 mm", "5 mm"], "3 mm", "0.5")):
        checked = planner.check_plan(case_share(case), CASES_SENTENCE, COUPON, done)
        assert checked.ok, (case, checked.reasons)
        assert checked.case == case and checked.steps[0]["change"]["value"] == ply


def test_another_cases_words_are_taken_out_as_whole_words_only():
    own = planner.own_words(CASES_SENTENCE, THICKNESSES, "15 mm")
    assert "15 mm" in own and " 5 mm" not in own and "3 mm" not in own
    assert planner.own_words("plies 0.1 mm or 1 mm thick", ["0.1 mm", "1 mm"], "0.1 mm") == "plies 0.1 mm or      thick"


def test_a_case_that_ends_a_longer_decimal_or_number_is_taken_out_only_where_it_stands_whole():
    sentence = "Cores of 10.5 mm, 0.5 mm and 12 mm, then 2 mm, each read the same way."
    cases = ["10.5 mm", "0.5 mm", "12 mm", "2 mm"]
    assert planner.own_words(sentence, cases, "10.5 mm") == "Cores of 10.5 mm,        and      , then     , each read the same way."
    assert planner.own_words(sentence, cases, "12 mm") == "Cores of        ,        and 12 mm, then     , each read the same way."


SHARED = "Lay the plate up as six plies of equal thickness, 3 mm thick in total, and tell me the stress."


@needs_test_database
def test_a_plan_with_a_worked_out_value_is_answered_and_shows_its_working(planning, monkeypatch):  # noqa: F811  (the fixture, imported above)
    """ADR-0207 amendment 2: a step whose value the server worked out is part of the plan the API answers, the working on that step
    alone; before, the answer could not be written and the request failed with a server error."""
    plies = with_derived("stack", "six plies of equal thickness", derived("share", "3 mm thick in total", "six plies of equal thickness"),
                         key="ply_thickness")
    scripted(monkeypatch, {"steps": [plies, step("run", "tell me the stress")], "question": None, "unread": []})
    body = a_plan(planning.client, project(planning.client), SHARED).json()
    assert body["state"] == "proposed", body
    worked = [s for s in body["steps"] if "derived" in s]
    assert len(worked) == 1 and worked[0]["change"]["value"] == "0.5" and worked[0]["derived"] in worked[0]["line"], body["steps"]
    again = planning.client.get(f"/v1/projects/{body['project']}/plans/{body['id']}")
    assert again.status_code == 200 and again.json()["steps"] == body["steps"], "the kept plan reads back as it was answered"



def test_a_value_the_sentence_fixes_by_any_other_sum_is_its_working():
    """ADR-0207 amendment 3: the model writes the sum of the sentence's own numbers, and the server holds each to the sentence, works it and shows it."""
    sentence = "A [0/45/-45/90]s coupon of 0.13 mm plies, 25 mm wide, is pulled by a force that gives a mean stress of 100 MPa. How far does it stretch?"

    def pulled(working):
        return planner.check_plan({"steps": [step("setting", "pulled by a force", key="control", value="force"),
                                             with_derived("setting", "a mean stress of 100 MPa", derived("working", working), key="value"),
                                             step("run", "How far does it stretch?"), step("answer", "How far does it stretch?", question="How far does it stretch?")],
                                   "question": None, "unread": []}, sentence, COUPON)

    checked = pulled("=100 MPa * 25 mm * plies([0/45/-45/90]s) * 0.13 mm")
    assert checked.ok, checked.reasons
    assert checked.steps[1]["change"]["value"] == "2600" and checked.steps[1]["change"]["unit"] == "N"
    assert checked.steps[1]["derived"] == "Value: 100 MPa × 25 mm × 8 plies × 0.13 mm = 2600 N"
    assert not pulled("=100 MPa * 26 mm * 8 * 0.13 mm").ok  # a number the sentence does not write
    assert not pulled("=100 MPa / 0.13 mm").ok  # neither a force nor a length


BLANK = {"form": {"test": "unnotched tension", "units": "mm-MPa", "standard": "none", "element_size": "2"}, "plate": {"supports": [], "loads": [], "regions": []}}


def lines(sentence, *steps, content=BLANK):
    checked = planner.check_plan({"steps": list(steps), "question": None, "unread": []}, sentence, content)
    assert checked.ok, checked.reasons
    return {s["change"]["key"]: s for s in checked.steps if s.get("change") and s["change"].get("key")}


def test_a_size_no_answer_needs_is_set_in_plain_sight_and_never_asked_for():
    """ADR-0144 amendment 39: no tabs, or no length, where the words state none; a size an answer hangs on is still asked for."""
    say = "A strip 20 mm wide with 120 mm between the tabs is pulled with 3 kN. How far does it stretch?"
    wide, long = step("size", "20 mm wide", key="width", value="20", unit="mm"), step("size", "120 mm between the tabs", key="length", value="120", unit="mm")
    pull = (step("setting", "pulled with 3 kN", key="control", value="force"), step("setting", "with 3 kN", key="value", value="3", unit="kN"))
    ends = (step("run", "How far does it stretch"), step("answer", "How far does it stretch", question="How far does it stretch?"))
    rows = lines(say, wide, long, *pull, *ends)
    assert rows["tab_length"]["change"]["value"] == "0" and rows["tab_length"]["line"].endswith("(no tabs stated: held across its two ends)")
    unsaid = "A strip 20 mm wide is pulled with 3 kN. How far does it stretch?"
    assert not {"length", "tab_length"} & set(lines(unsaid, wide, *pull, *ends))  # the stretch hangs on the length
    stress = "A strip 20 mm wide is pulled with 3 kN. What is the stress in each ply?"
    asked = (step("run", "What is the stress in each ply"), step("answer", "What is the stress in each ply", question="What is the stress in each ply?"))
    rows = lines(stress, wide, *pull, *asked)
    assert rows["length"]["change"] == {"action": "row", "key": "length", "value": "160", "unit": "mm"} and rows["tab_length"]["change"]["value"] == "0"
    tabbed = "A strip 20 mm wide and 250 mm long with bonded tabs is pulled with 3 kN. What is the stress in each ply?"
    assert "tab_length" not in lines(tabbed, wide, step("size", "250 mm long", key="length", value="250", unit="mm"), *pull, *asked)  # tabs of its own, with no length: asked
    modulus = "What modulus should a glass strip show in tension?"
    rows = lines(modulus, step("run", "What modulus should a glass strip show"), step("answer", "What modulus should a glass strip show", question="What modulus should it show?"))
    assert (rows["width"]["change"]["value"], rows["length"]["change"]["value"]) == ("25", "200")


@pytest.mark.parametrize(("ask", "length"), [
    ("How much does it deform?", None), ("How much does its length change?", None), ("What is the change in length?", None), ("What is the deflection of the free end?", None),
    ("What is the total deformation?", None), ("What is its compliance?", None), ("How much strain energy does it store?", None), ("How much does it grow?", None),
    ("How much does it give under this load?", None), ("At what load does it buckle?", None), ("What force does it take to pull it out by 1 mm?", None),
    ("What stress is there beside a 4 mm hole in it?", "160"), ("What are the stress and the dilation at this load?", None), ("Which one stretches more, and by what factor?", None),
    ("What is the largest stress in the 90 plies?", "160"), ("What load cracks a ply first, and in which ply?", "160"), ("Will it break?", "160"), ("Report the ply stresses, in a table.", "160"),
    ("What average axial strain does it see?", "160"), ("It has 2 in between the grips. What is the stress in each ply?", None),
])
def test_a_length_is_made_up_only_where_every_result_asked_for_has_none_in_it(ask, length):
    """ADR-0144 amendment 41: the results asked for are read by kind, so a new word for a movement is asked about and not worked on a made-up length."""
    say = f"A strip 20 mm wide is pulled with 3 kN. {ask}"
    pull = (step("setting", "pulled with 3 kN", key="control", value="force"), step("setting", "with 3 kN", key="value", value="3", unit="kN"))
    rows = lines(say, step("size", "20 mm wide", key="width", value="20", unit="mm"), *pull, step("run", ask.rpartition(". ")[2].rstrip("?.")), step("answer", ask.rpartition(". ")[2].rstrip("?."), question="What does it come to?"))
    assert (rows["length"]["change"]["value"] if "length" in rows else None) == length


def test_a_width_is_made_up_only_for_a_stress_a_strain_or_a_modulus():
    """ADR-0144 amendment 41: the load a strip breaks at grows with its width, so the width is asked for, also where only the unit says it is a load."""
    for ask, set_here in (("What load breaks a glass strip in tension?", False), ("What strength does a glass strip have in tension?", True),
                          ("What is a glass strip's strength in kN in tension?", False), ("What strength does a glass strip have in tension, in newtons?", False), ("What strength in N/mm^2 does a glass strip have in tension?", True)):
        rows = lines(ask, step("run", ask.rstrip("?")), step("answer", ask.rstrip("?"), question="What does it come to?"))
        assert ("width" in rows, "length" in rows) == (set_here, set_here)


def test_a_working_may_carry_its_own_name():
    """ADR-0207 amendment 5: "F = 90 MPa * ..." is the same sum."""
    say = "A coupon 25 mm wide and 2 mm thick is pulled to a mean stress of 90 MPa. Run it."
    checked = planner.check_plan({"steps": [with_derived("setting", "mean stress of 90 MPa", derived("working", "F = 90 MPa * 25 mm * 2 mm"), key="value"), step("run", "Run it")],
                                  "question": None, "unread": []}, say, {**COUPON, "form": {**COUPON["form"], "control": "force", "value": ""}})
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"]["value"] == "4500"


@pytest.mark.parametrize("typed", ["left out", "before", "after"])
def test_a_pull_given_as_a_mean_stress_sets_its_own_loading_type(typed):
    """ADR-0144 amendment 40: the force worked out of the stress says the Loading type, in whatever order the two rows come, though the
    sentence names no force; the whole plan stands on a page with nothing set."""
    say = "A strip 20 mm wide and 1.04 mm thick is pulled to a mean stress of 90 MPa. Run it."
    blank = {**COUPON, "form": {**COUPON["form"], "control": "", "value": ""}}
    value = with_derived("setting", "mean stress of 90 MPa", derived("working", "= 90 MPa * 20 mm * 1.04 mm"), key="value")
    control = step("setting", "is pulled to a mean stress of 90 MPa", key="control", value="force")
    steps = {"left out": [value], "before": [control, value], "after": [value, control]}[typed]
    checked = planner.check_plan({"steps": [*steps, step("run", "Run it")], "question": None, "unread": []}, say, blank)
    assert checked.ok, checked.reasons
    changes = [s["change"] for s in checked.steps if s.get("change")]
    form = planner.setup_tools.change_setup(blank, changes).content["form"]
    assert (form["control"], form["value"]) == ("force", "1872")
    lines = [s["line"] for s in checked.steps if s.get("change")]
    assert ("a force, so the Loading type is force" in lines[0]) == (typed == "left out")
    wrong = step("setting", "is pulled to a mean stress of 90 MPa", key="control", value="displacement")
    assert not planner.check_plan({"steps": [wrong, value, step("run", "Run it")], "question": None, "unread": []}, say, blank).ok


# a new coupon's form as the page starts it (`blankForm`): its defaults, with no test, no size and no load
NEW = {"form": {**dict.fromkeys(COUPON["form"], ""), "units": "mm-MPa", "standard": "none", "overhang": "0", "material_kind": "plies", "criteria": "all",
                "element_size": "2", "grips": "coupling", "region": "tabs"}, "plate": COUPON["plate"]}


def test_a_strip_that_is_only_said_to_be_pulled_gets_its_test_and_then_its_sizes():
    """ADR-0144 amendment 40: a new coupon has no test; "pulled" gives it one in the plan's lines, and the tabs not spoken of follow from it."""
    say = "A strip of [0/90]s, 0.2 mm plies, is 20 mm wide with 120 mm between the tabs. It is pulled to a mean stress of 90 MPa. Run it and tell me how far it stretches."
    steps = [step("layup", "[0/90]s", value="[0/90]s"), step("stack", "0.2 mm plies", key="ply_thickness", value="0.2", unit="mm"),
             step("size", "20 mm wide", key="width", value="20", unit="mm"), step("size", "120 mm between the tabs", key="length", value="120", unit="mm"),
             with_derived("setting", "mean stress of 90 MPa", derived("working", "= 90 MPa * 20 mm * plies([0/90]s) * 0.2 mm"), key="value"),
             step("run", "Run it"), step("answer", "tell me how far it stretches", question="How far does it stretch?")]
    checked = planner.check_plan({"steps": steps, "question": None, "unread": []}, say, NEW)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["line"] == "Test: blank → unnotched tension (it is pulled, and no other test is named)"
    form = planner.setup_tools.change_setup(NEW, [s["change"] for s in checked.steps if s.get("change")]).content["form"]
    assert [form[key] for key in ("test", "control", "value", "length", "tab_length")] == ["unnotched tension", "force", "1440", "120", "0"]


@pytest.mark.parametrize(("sentence", "keys", "test"), [
    ("A strip 20 mm wide is pulled with 3 kN", ["width"], "unnotched tension"),
    ("A strip with E1 = 140 GPa, shear modulus 5 GPa and compressive strength 900 MPa, stretched 0.2 mm", ["width"], "unnotched tension"),
    ("A 36 mm wide laminate has a 6 mm hole in the middle and is pulled with 10 kN", ["width", "hole_diameter"], "open-hole tension"),
    ("A laminate with a hole is pulled with 10 kN", ["width"], None),  # the hole's size is not given
    ("A strip is pulled, then bent over a roller", ["width"], None),
    ("A plate is pulled on its top edge", ["width"], None),
    ("Tension and compression of a strip", ["width"], None),
    ("A strip 20 mm wide", ["width"], None),
])
def test_only_a_pull_with_nothing_else_said_implies_a_test(sentence, keys, test):
    found = planner.implied_test(keys, sentence, NEW)
    assert (found and found[0]) == test
    assert planner.implied_test(keys, sentence, COUPON) is None  # a coupon that has a test keeps it
