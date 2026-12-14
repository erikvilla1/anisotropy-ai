"""A step's value the sentence fixes by a relation of values it writes: the model names the relation and quotes, the server works the value
out and the plan shows the working (ADR-0207). Every statement here is made up for the test."""

from __future__ import annotations

from anisotropy_api import planner
from test_planner import COUPON, PLATE, step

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
    assert worked["properties"]["relation"]["enum"] == ["ratio", "share", "percent"]
    assert worked["properties"]["inputs"] == {"type": "array", "items": {"type": "string"}}
