"""The reading of a whole repair message (ADR-0254) with no model: hand-written readings judged by code. A value the message does not write is refused,
the kind of repair follows from what the words say was done, everything missing is asked in one go, and each question has its answer or its reason."""

from __future__ import annotations

import copy

import pytest
from repair_readings import FLUSH, ON_TOP, PLY, SCARF, WHOLE, ask, flush, layup, member, on_top, ply, reading, said, scarf, value, whole
from schema_limits import assert_within_limits

from anisotropy_api import repair_reader, repair_setup, specialists
from anisotropy_engine.repair.repair_file import repair_from_dict, repair_report
from anisotropy_engine.scarf import Scarf, scarf_report


def read(raw: dict, message: str, choices: dict[str, str] | None = None, last: bool = False) -> dict:
    shown, reasons = repair_reader.judge(raw, message, choices, last)
    assert reasons == []
    return shown


def refused(raw: dict, message: str) -> str:
    return " ".join(repair_reader.judge(raw, message)[1])


def codes(shown: dict, field: str) -> list[str]:
    return [flag["code"] for flag in shown["fields"][field]["flags"]]


class Written:
    """A model that gives the readings listed, one a call."""

    def __init__(self, *readings: dict):
        self.readings, self.views = list(readings), []

    def read_statement(self, view, schema, system):
        from anisotropy_api.assistant import Reading
        self.views.append(view)
        return Reading(self.readings.pop(0), "claude", "a-model")


def test_the_form_is_a_call_of_the_one_reader_and_within_the_limits():
    assert "repair" in specialists.AGENT_CALLS["reader"] and repair_reader.SYSTEM != specialists.agent("reader").words["statement"]
    assert_within_limits(repair_reader.schema())
    assert repair_reader.digest() == repair_reader.digest()


def test_a_whole_message_is_read_once_and_a_refused_reading_gets_one_more_try():
    wrong = on_top()
    wrong["values"][1]["value"] = "31"
    model = Written(wrong, on_top())
    planned = repair_reader.make_reading(model, ON_TOP, [])
    assert planned.state == "proposed" and len(model.views) == 2 and "31" in " ".join(model.views[1]["refused"]["reasons"])
    assert planned.steps[0]["change"]["reading"]["kind"] == "external"


def test_the_card_holds_every_value_with_its_words_and_asks_for_what_is_missing_in_one_go():
    shown = read(on_top(), ON_TOP)
    values = shown["setup"]["said"]["values"]
    assert float(values["taper.step_length"][0]) == pytest.approx(0.00762) and values["load.force_per_width"] == ["240000"]
    assert all(line["quote"] for line in shown["fields"]["damage"]["lines"])
    assert "8 plies" in shown["fields"]["laminate"]["lines"][1]["text"]
    left = repair_reader.to_settle(shown)
    assert len(left) == 5 and [any(words in line for line in left) for words in ("the laminate's material", "the patch's layup", "shortest patch plies", "shear modulus", "shear strength")] == [True] * 5
    assert shown["setup"]["not_used"] == ["painted in 2019"]
    assert [len(one["cases"]) for one in shown["setup"]["asks"]] == [0, 1]
    assert repair_reader.worked(shown)["answers"] == []


def test_a_number_with_no_place_is_asked_for_once_and_then_shown_as_not_used():
    raw = on_top()
    raw["aside"] = []
    assert "painted in 2019" in refused(raw, ON_TOP)
    shown = read(raw, ON_TOP, last=True)
    assert "2019" in shown["setup"]["not_used"][0] and "not_found" not in codes(shown, "asks")


def test_a_value_its_quote_does_not_hold_or_the_message_does_not_write_is_refused():
    raw = whole()
    raw["values"][0]["quote"] = "eight plies"
    assert "does not hold the number 1.52" in refused(raw, WHOLE)
    raw = whole()
    raw["values"][1] |= {"value": "35", "quote": "35 mm hole"}
    assert "does not write" in refused(raw, WHOLE)


def test_a_patch_on_top_is_worked_by_the_repairs_own_tools_and_every_question_is_answered_in_order():
    shown = read(whole(), WHOLE)
    held = repair_setup.case(shown["setup"]["said"], shown["setup"]["asks"])
    repair, load = repair_from_dict(held.table)
    assert (repair.kind, repair.steps, repair.plies_per_step, repair.patch_angles) == ("external", 4, 1, (0.0, 45.0, -45.0, 0.0)) and load == pytest.approx(180e3)
    answer = repair_report(repair, "mm-MPa", load)["lap"]["answer"]
    got = repair_reader.worked(shown)
    assert [one["what"] for one in got["answers"]] == ["margin", "bond_shear", "share_of_undamaged", "margin"] and got["cases"] == 2
    assert got["answers"][0]["value"] == pytest.approx(answer["elastic_limit_load"] / 180 - 1)
    assert got["answers"][1]["value"] == pytest.approx(abs(answer["peak_shear"]["value"]))
    assert got["answers"][2]["value"] is None and "undamaged" in got["answers"][2]["words"]
    assert got["answers"][3]["words"].startswith("With 12 mm steps") and "Not the repair's strength" in got["caution"]


def test_a_scarf_with_a_factor_and_another_slope_is_worked_as_two_cases():
    shown = read(scarf(), SCARF)
    got = repair_reader.worked(shown)
    base = Scarf(repair_setup.case(shown["setup"]["said"], []).table)
    steeper = Scarf(repair_setup.case(repair_setup.changed(shown["setup"]["said"], shown["setup"]["asks"][2]["cases"][0]), []).table)
    loads = [scarf_report(one)["strength"]["load"] for one in (base, steeper)]
    assert got["answers"][0]["value"] == pytest.approx(loads[0] / 350 / 1.5 - 1) and "not stated" in got["answers"][0]["words"]
    assert [one["value"] for one in got["answers"][1:]] == pytest.approx(loads)


def test_a_stress_a_lowered_strength_and_a_cover_ply_of_a_flush_repair():
    shown = read(flush(), FLUSH)
    held = repair_setup.case(shown["setup"]["said"], shown["setup"]["asks"])
    assert held.table["units"] == "US" and held.table["applied"]["load"] == pytest.approx(720) and held.table["steps"] == {"count": 2, "plies": 2, "length": 0.6}
    assert held.table["adhesive"]["shear_strength"] == pytest.approx(4.4) and held.table["cover"]["overlap"] == pytest.approx(0.5)
    assert repair_reader.worked(shown)["answers"][1]["value"] == pytest.approx(1.5 + 2 * 0.6 + 2 * 0.5)


def test_steps_alone_do_not_say_which_repair_it_is_and_the_card_asks():
    message = "Bonded patch with steps of 12 mm and 5 plies over a 50 mm hole. What load can it carry?"
    raw = reading(cut=said("steps", "steps of 12 mm"), values=[value("taper", "step_length", "12", "mm"), value("patch", "plies", "5", "", "5 plies"), value("damage", "diameter", "50", "mm")],
                  asks=[ask("load_carried", "What load can it carry")])
    shown = read(raw, message)
    assert shown["kind"] is None and codes(shown, "kind") == ["kind"] and any("adhesive's shear modulus" in words for words in repair_reader.to_settle(shown))
    assert read(raw, message, {"kind": "flush"})["kind"] == "flush"
    cut = read(raw | {"place": said("on_top", "over a 50 mm hole")}, message)
    assert cut["kind"] == "external" and any("the patch's 5 plies" in words for words in repair_reader.to_settle(cut))


def test_only_the_hole_and_the_steps_are_needed_for_a_size():
    message = "Flush stepped repair, 3 steps of 10 mm around 40 mm of damage. How wide is it?"
    raw = reading(place=said("cut_in", "Flush"), cut=said("steps", "3 steps"), values=[value("taper", "steps", "3", "", "3 steps"), value("taper", "step_length", "10", "mm"),
                  value("damage", "diameter", "40", "mm")], asks=[ask("size", "How wide is it")])
    got = repair_reader.worked(read(raw, message))
    assert got["missing"] == [] and got["answers"][0]["value"] == pytest.approx(40 + 2 * 2 * 10)


GLUE = "EA 9394 paste, 0.2 mm"
BY_NAME = ("Patch bonded on top of [0/90]s AS4/3501-6, 0.2 mm plies, patch the same, 25 mm hole, all the patch ends 10 mm past it. " f"{GLUE}. " "200 N/mm pulling. Margin?")


def by_name(**glue) -> dict:
    return reading(place=said("on_top", "bonded on top"), sense=said("tension", "pulling"),
                   members=[member("laminate", "AS4/3501-6", "name_only"), member("patch", quote="patch the same", same="all"), member("glue", "EA 9394", "name_only", form="paste", **glue)],
                   layups=[layup("laminate", "[0/90]s")],
                   values=[value("laminate", "ply_thickness", "0.2", "mm", "0.2 mm plies"), value("damage", "diameter", "25", "mm"), value("patch", "overlap", "10", "mm"),
                           value("glue", "thickness", "0.2", "mm", "paste, 0.2 mm"), value("load", "load_force_per_width", "200", "N/mm")], asks=[ask("margin", "Margin")])


def test_a_named_glues_published_values_are_offered_and_taken_only_with_a_yes_or_a_request():
    shown = read(by_name(), BY_NAME)
    assert codes(shown, "glue") == ["library"] and len(repair_reader.to_settle(shown)) == 1
    assert repair_reader.worked(read(by_name(), BY_NAME, {"glue_record": "ea-9394"}))["answers"][0]["value"] is not None
    message = BY_NAME + " Use library values for the glue."
    asked = read(by_name(typical="asked", typical_quote="Use library values"), message)
    line = asked["fields"]["glue"]["lines"][-1]["text"]
    assert repair_reader.to_settle(asked) == [] and "Typical published values, not design values" in line
    held = repair_setup.case(asked["setup"]["said"], asked["setup"]["asks"]).table["adhesive"]
    assert held["thickness"] == pytest.approx(0.2) and held["shear_modulus"] == pytest.approx(1208.7, rel=1e-3)


def test_which_plies_a_reach_is_of_is_asked_only_where_the_patch_is_stepped():
    assert "whose_overlap" not in codes(read(by_name(), BY_NAME, {"glue_record": "ea-9394"}), "patch")
    message = BY_NAME.replace("all the patch ends", "steps of 2 mm, the patch ends")
    raw = by_name()
    raw["values"].append(value("taper", "step_length", "2", "mm", "steps of 2 mm"))
    choices = {"glue_record": "ea-9394"}
    assert codes(read(raw, message, choices), "patch").count("whose_overlap") == 1
    for pick, overlap in (("shortest", 10), ("longest", 4)):
        shown = read(raw, message, choices | {"overlap": pick})
        assert repair_setup.case(shown["setup"]["said"], shown["setup"]["asks"]).table["patch"]["overlap"] == pytest.approx(overlap)


def test_a_total_force_needs_its_width_and_a_changed_hole_leaves_the_rest_as_it_was():
    message = WHOLE.replace("180 N/mm", "18 kN")
    raw = whole()
    raw["values"][-1] = value("load", "load_force", "18", "kN")
    assert any("How wide" in words for words in repair_reader.to_settle(read(raw, message)))
    base = read(whole(), WHOLE)["setup"]["said"]
    after = repair_setup.changed(base, [{"key": "damage.radius", "si": "0.02", "words": ""}])
    assert "damage.diameter" not in after["values"] and base["values"]["damage.diameter"] == ["0.030"]
    assert {k: v for k, v in after["values"].items() if k[:6] != "damage"} == {k: v for k, v in base["values"].items() if k[:6] != "damage"}


def test_the_plies_and_a_thickness_that_disagree_are_shown_and_two_values_of_one_thing_are_asked_about():
    message = WHOLE.replace("[0/45/-45/90]s,", "[0/45/-45/90]s, 0.25 mm a ply,")
    raw = whole()
    raw["values"].append(value("laminate", "ply_thickness", "0.25", "mm", "0.25 mm a ply"))
    assert "thickness_differs" in codes(read(raw, message), "laminate")
    message = WHOLE + " The hole measured 34 mm later."
    raw = whole()
    raw["values"].append(value("damage", "diameter", "34", "mm", "measured 34 mm"))
    shown = read(raw, message)
    assert "several" in codes(shown, "damage")
    assert float(read(raw, message, {"damage.diameter": "1"})["setup"]["said"]["values"]["damage.diameter"][0]) == pytest.approx(0.034)


def test_what_is_no_bonded_repair_ends_the_call_so_the_page_goes_on():
    for raw in (reading(about="bonded_joint"), reading(held=said("bolted", "bolted")), reading(held=said("both", "bolted"))):
        checked = repair_reader.check(raw, "Two straps bolted together.")
        assert checked.final and checked.reasons == [repair_reader.NOT_THIS]


def test_a_load_or_a_part_this_cannot_work_is_said_and_no_value_is_given():
    raw = whole()
    raw["sense"] = said("shear", "The pull")
    got = repair_reader.worked(read(raw, WHOLE))
    assert got["answers"] == [] and "in shear" in got["problem"]


def test_a_step_length_asked_for_is_looked_for_and_not_asked_back():
    raw = whole()
    raw["values"] = [one for one in raw["values"] if one["what"] != "step_length"]
    raw["asks"] = [ask("needed_size", "How long should the steps be", find="step_length")]
    message = WHOLE.replace("one ply dropped every 8 mm", "one ply dropped at each step").split("What is the margin")[0] + "How long should the steps be?"
    raw["cut"] = said("steps", "one ply dropped at each step")
    got = repair_reader.worked(read(raw, message))
    assert got["missing"] == [] and len(got["answers"]) == 1 and "step length" in got["answers"][0]["words"]


def test_a_choice_never_changes_what_the_model_read():
    raw = on_top()
    before = copy.deepcopy(raw)
    read(raw, ON_TOP, {"sense": "compression", "zero": "across"})
    assert raw == before


POCKET = (f"A pocket was ground into a 16-ply laminate [45/0/-45/90]2s, 0.18 mm a ply, on a slope of 1:20 and to 0.5 of its depth, its flat bottom 60 mm long. {PLY}. The film is 0.2 mm thick with a shear "
          "modulus of 0.6 GPa and a shear strength of 36 MPa. 350 N/mm in tension. What is the margin?")


def test_the_damages_length_is_its_size_along_the_load():
    raw = reading(place=said("cut_in", "ground into"), cut=said("slope", "a slope of 1:20"), held=said("bonded", "The film"), through=said("part", "0.5 of its depth"), sense=said("tension", "in tension"),
                  layups=[layup("laminate", "[45/0/-45/90]2s", "[45/0/-45/90]_2s", count="16", count_quote="16-ply")],
                  values=[value("laminate", "ply_thickness", "0.18", "mm"), value("taper", "slope", "20", "", "1:20"), value("damage", "length", "60", "mm", "flat bottom 60 mm long"), *ply(),
                          value("taper", "depth", "0.5", "", "0.5 of its depth", times_of="laminate_thickness"), value("glue", "thickness", "0.2", "mm"), value("glue", "shear_modulus", "0.6", "GPa"),
                          value("glue", "shear_strength", "36", "MPa"), value("load", "load_force_per_width", "350", "N/mm")], asks=[ask("margin", "What is the margin")])
    shown = read(raw, POCKET)
    assert repair_reader.to_settle(shown) == [] and "length_along" in codes(shown, "damage")
    assert repair_setup.case(shown["setup"]["said"], shown["setup"]["asks"]).table["damage"]["length"] == 60


WARM = ("Bonded scarf at 3 degrees through a 4 mm laminate of modulus 60 GPa; the patch has a modulus of 30 GPa. The paste is 0.25 mm thick, G = 1.1 GPa, shear strength 32 MPa. "
        "Cured at 120 °C, used at 20 °C. What tension does it carry?")


def warm(*more: dict) -> dict:
    return reading(place=said("cut_in", "scarf"), cut=said("slope", "scarf at 3 degrees"), held=said("bonded", "Bonded scarf"), through=said("through", "through a 4 mm laminate"), sense=said("tension", "tension"),
                   values=[value("taper", "angle", "3", "degrees"), value("laminate", "thickness", "4", "mm"), value("laminate", "E", "60", "GPa"), value("patch", "E", "30", "GPa"), value("glue", "thickness", "0.25", "mm"),
                           value("glue", "shear_modulus", "1.1", "GPa", "G = 1.1 GPa"), value("glue", "shear_strength", "32", "MPa"), value("other", "cure", "120", "°C"), value("other", "service", "20", "°C"), *more],
                   asks=[ask("load_carried", "What tension does it carry")])


def test_temperatures_with_no_expansion_are_told_as_left_out_and_never_asked_about():
    shown = read(warm(), WARM)
    assert repair_reader.to_settle(shown) == [] and "temperature_left_out" in codes(shown, "loads")
    assert "Cure temperature: 120 °C" in [line["text"] for line in shown["fields"]["loads"]["lines"]]
    got = repair_reader.worked(shown)
    assert "no thermal expansion is stated" in got["answers"][0]["words"]
    assert any("from curing: no thermal expansion is stated" in words for words in got["limits"]) and not any("no temperature is stated" in words for words in got["limits"])


def test_a_limit_is_said_once_however_many_cases_are_worked():
    raw = scarf()
    raw["asks"][2]["changed"] = [value("taper", "slope", "40", "", "40:1")]
    starts = [words.partition(":")[0] for words in repair_reader.worked(read(raw, SCARF))["limits"]]
    assert len(starts) == len(set(starts)) and "Not checked" in starts


def test_expansions_that_are_stated_are_worked_with_and_one_alone_asks_for_the_other():
    message = WARM + " Thermal expansion is 3e-6 /°C for the laminate and 12 ppm/°C for the patch."
    both = [value("laminate", "alpha", "3e-6", "/°C"), value("patch", "alpha", "12", "ppm/°C")]
    shown = read(warm(*both), message)
    table = repair_setup.case(shown["setup"]["said"], shown["setup"]["asks"]).table
    assert table["laminate"]["thermal_expansion"] == pytest.approx(3e-6) and table["patch"]["thermal_expansion"] == pytest.approx(12e-6)
    got = repair_reader.worked(shown)["answers"][0]
    assert got["value"] != pytest.approx(repair_reader.worked(read(warm(), WARM))["answers"][0]["value"]) and "no thermal expansion" not in got["words"]
    assert "The strain left by cooling 100 °C from the cure is in it." in got["words"]
    alone = read(warm(both[0]), WARM + " Thermal expansion is 3e-6 /°C for the laminate.")
    assert [words for words in repair_reader.to_settle(alone) if "expansion" in words] == ["Still needed: the patch's thermal expansion along the load."]


@pytest.mark.parametrize(("size", "unit", "wanted"), [("23e-6", "1/K", 23e-6), ("23", "x 10^-6 /°C", 23e-6), ("23", "µm/m·°C", 23e-6), ("13", "ppm/°F", 23.4e-6), ("-0.5", "10⁻⁶/K", -0.5e-6),
                                                      ("13", "µin/in/°F", 23.4e-6), ("2.3", "e-6 per degree C", 2.3e-6), ("23", "/°C", None), ("23e-6", "", None)])
def test_an_expansion_is_taken_for_each_kelvin_or_not_at_all(size, unit, wanted):
    got = repair_reader.per_degree(repair_reader.number(size), unit)
    assert got is None if wanted is None else float(got) == pytest.approx(wanted)


def test_where_the_kind_is_open_the_card_asks_for_what_each_kind_needs_in_the_same_go():
    message = "Tapered patch on a 3 mm thick quasi-isotropic skin, hole 1 in. Bondline 0.2 mm. 150 kN/m. Is it OK?"
    raw = reading(layups=[layup("laminate", "quasi-isotropic", form="class")], asks=[ask("holds", "Is it OK")],
                  values=[value("laminate", "thickness", "3", "mm"), value("damage", "diameter", "1", "in"), value("glue", "thickness", "0.2", "mm"), value("load", "load_force_per_width", "150", "kN/m")])
    settle = repair_reader.to_settle(read(raw, message))
    assert "the laminate's material" in " ".join(settle) and not any("laminate's layup" in words or "laminate's ply thickness" in words for words in settle)
    kinds = next(words for words in settle if words.startswith("Then, by which repair it is"))
    assert "on top of the laminate, the laminate's material" in kinds and "the patch's layup" in kinds and "the scarf's slope" in kinds
    assert "the adhesive's shear modulus" not in kinds.partition("for a flush patch set in a sloped cut")[2]  # the average shear of a scarf needs none


def test_a_smallest_size_says_why_none_smaller_was_worked():
    said_ = {"kind": "external", "units": "mm-MPa", "values": {"both.ply_thickness": ["0.0002"], "taper.plies_per_step": ["1"], "damage.diameter": ["0.025"], "patch.first_overlap": ["0.01"],
             "glue.thickness": ["0.0002"], "glue.shear_modulus": ["4e8"], "glue.shear_strength": ["4.5e7"], "load.force_per_width": ["1e5"]}, "layups": {"laminate": [0, 90, 90, 0]},
             "library": {"laminate": "as4-3501"}, "names": {}, "same": {"patch": {"material": True, "layup": True}}, "lowered": [], "choices": {}, "sense": "tension", "cut": "steps"}
    words = repair_setup.answers(said_, [{"what": "needed_size", "find": "step_length", "quote": "", "cases": []}])["answers"][0]["words"]
    assert "At 0.2 mm: The bondline must be thinner than a step" in words and "was not tried" not in words


def test_a_load_past_the_glues_first_yield_is_said_with_it_and_a_hole_that_changes_nothing_says_why():
    raw, message = whole(), WHOLE.replace("180 N/mm", "480 N/mm").replace("What if the steps were 12 mm?", "What if the hole were 60 mm?")
    raw["values"][-1] |= {"value": "480", "quote": "480 N/mm"}
    raw["asks"] = [ask("elastic_limit_load", "What is the margin"), ask("elastic_limit_load", "What if the hole were 60 mm", value("damage", "diameter", "60", "mm", "60 mm")),
                   ask("bond_shear", "the highest shear in the glue"), ask("share_of_undamaged", "How much of the undamaged strength do we get back")]
    first, second = repair_reader.worked(read(raw, message))["answers"][:2]
    assert first["value"] < 480 and "The 480 N/mm stated is past that" in first["words"]
    assert second["value"] == first["value"] and "the hole's size is not in it" in second["words"]
    raw["values"][-1] |= {"value": "180", "quote": "180 N/mm"}
    assert "past that" not in repair_reader.worked(read(raw, message.replace("480", "180")))["answers"][0]["words"]


def test_the_card_says_what_it_takes_for_the_glues_thickness_the_steps_and_the_direction_of_a_load():
    raw = flush()
    shown = read(raw, FLUSH)
    flags = {flag["code"]: flag["words"] for flag in shown["fields"]["taper"]["flags"]}
    assert "2 steps make 1 ledge on each side" in flags["floor_is_a_step"] and flags["floor_is_a_step"].startswith("The deepest step is the floor of the cut") and "past the cut's edge" in shown["fields"]["cover"]["lines"][0]["text"]
    through = shown["setup"]["said"] | {"values": shown["setup"]["said"]["values"] | {"taper.plies_removed": ["8"], "taper.steps": ["4"]}}
    assert any(note.words.startswith("The deepest step is the opening") for note in repair_setup.case(through, shown["setup"]["asks"]).notes)
    message = "Bonded patch, 5 plies in steps of 12 mm, over a 50 mm hole. What load can it carry?"
    raw = reading(place=said("on_top", "over a 50 mm hole"), values=[value("taper", "step_length", "12", "mm"), value("patch", "plies", "5", "", "5 plies"), value("damage", "diameter", "50", "mm")],
                  asks=[ask("load_carried", "What load can it carry")])
    assert codes(read(raw, message), "loads") == ["sense_assumed"]
    said_ = read(whole(), WHOLE)["setup"]["said"]
    said_ = said_ | {"values": {k: v for k, v in said_["values"].items() if not k.startswith("glue.")}, "library": {"glue": "fm-300"}}
    notes = {note.code: note.words for note in repair_setup.case(said_, [{"what": "margin", "find": "none", "quote": "", "cases": []}]).notes}
    assert "the bond line of the published test" in notes["bondline_as_tested"]
