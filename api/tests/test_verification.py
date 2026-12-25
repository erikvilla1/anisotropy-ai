"""The Verification agent's work in code (ADR-0221), on results made up here: the model's reading of a sentence is kept only when
every number in it is the engineer's own, the pass rule is fixed before anything is compared and cannot be changed after, a line is
compared in the unit it was stated in, the causes of a gap are checked in a fixed order by code, a round offers one thing, no step it
offers changes what was stated, and cannot match is an answer. api/tests/test_verification_exam.py holds the same code to solved
parts with a fault planted in each."""

from __future__ import annotations

import copy
import json

import pytest

from anisotropy_api import specialists, tool_list
from anisotropy_api import verification as v
from anisotropy_api.assistant import LimitedAssistant, Reading, TemplateAssistant
from anisotropy_api.schemas import PartVerificationRequest


def face(name: str, stress: list[float]) -> dict:
    return {"face": name, "height_mm": 0.1, "stress_MPa": stress, "stress_wall_MPa": [stress[1], stress[0], -stress[2]], "strength_ratio": 12.0}


def result(tip: float = -2.0, ratio: float | None = 4.0, **more) -> dict:
    """A made-up part-result: one wall, one point read with two plies, one support, one load, the solve's own checks and a standing in
    which everything holds."""
    made = {
        "schema": "anisotropy.part-result.v1", "state": "solved",
        "mesh": {"elements": 400, "nodes": 441, "element_size_mm": 5.0, "element": "MITC4"},
        "displacement": {"largest_mm": abs(tip), "at_mm": [10.0, 100.0, 0.0], "wall": "W1", "vector_mm": [0.0, 0.0, tip]},
        "walls": [{"id": "W1", "lowest_strength_ratio": ratio, "ply": 1}],
        "first_ply_failure": {"ratio": ratio, "value_known": ratio is not None},
        "supports": [{"id": "S1", "holds": "clamped", "force_N": [0.0, 0.0, 10.0], "moment_N_mm": [1000.0, 0.0, 0.0]}],
        "loads": [{"id": "L1", "force_N": [0.0, 0.0, -10.0]}],
        "probes": [{"id": "P1", "name": "Tip", "wall": "W1", "at_mm": [10.0, 100.0, 0.0], "off_mm": 0.0, "displacement_mm": [0.0, 0.3, tip],
                    "lowest_strength_ratio": 9.0,
                    "plies": [{"ply": 1, "angle_degrees": 0.0, "material": "im7-8552",
                               "faces": [face("toward side A", [120.0, 4.0, -2.0]), face("toward side B", [60.0, 2.0, -1.0])]},
                              {"ply": 2, "angle_degrees": 90.0, "material": "im7-8552",
                               "faces": [face("toward side A", [-30.0, 6.0, 1.0]), face("toward side B", [-80.0, 8.0, 2.0])]}]}],
        "checks": [{"name": "equilibrium", "passed": True, "says": "balanced"},
                   {"name": "displacement", "passed": True, "read": "the largest displacement read 2.01 mm, 2.00 mm, 2.00 mm",
                    "quantities": [{"what": "largest", "settled": True, "left": 0.0004}, {"what": "P1", "settled": True, "left": 0.0005}]}],
        "standing": {"schema": "anisotropy.part-standing.v1", "trusted": True, "governing": {"wall": "W1"}, "situations": [], "checks": [
            {"name": "balance", "verdict": "pass", "says": "the supports' reactions balance the loads in force and in moment", "walls": []},
            {"name": "held", "verdict": "pass", "says": "the supports hold the part against every rigid motion", "walls": []},
            {"name": "mesh at small features", "verdict": "pass", "says": "the mesh is fine enough at the part's small features", "walls": []},
            {"name": "mesh quality", "verdict": "pass", "says": "all 400 elements are well shaped", "walls": []},
            {"name": "second solver", "verdict": "not run", "says": "no second solver was run for this answer", "walls": []},
            {"name": "singular point", "verdict": "pass", "says": "no wall's lowest strength ratio lies at a singular point", "walls": []},
            {"name": "linear", "verdict": "pass", "says": "the largest displacement is small enough for a linear answer", "walls": []},
            {"name": "shell", "verdict": "pass", "says": "every wall is at least 10 times as wide as its laminate is thick", "walls": []}]},
    }
    made.update(more)
    return made


SETUP = {"schema": "anisotropy.part-setup.v1",
         "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [0.0, 1.0, 0.0],
                      "plies": [{"material": "im7-8552", "angle_degrees": 0.0, "thickness_mm": 0.2}, {"material": "im7-8552", "angle_degrees": 90.0, "thickness_mm": 0.2}]}],
         "supports": [{"id": "S1", "on": [{"edge": "E1", "wall": "W1"}], "holds": "clamped"}],
         "loads": [{"id": "L1", "is": "edge force", "on": [{"edge": "E3", "wall": "W1"}], "force_N": [0.0, 0.0, -10.0]}]}
MAP = {"schema": "anisotropy.part-map.v1", "walls": [{"id": "W1"}]}


def target(quantity="displacement_size", at="P1", value="2 mm", tolerance="within 5 %", source="test", quote=None, ply=None, face=None) -> dict:
    return {"quantity": quantity, "at": at, "ply": ply, "face": face, "value": value, "tolerance": tolerance, "source": source,
            "quote": quote or f"gave {value}"}


def reading(*targets: dict, article=(), question=None) -> dict:
    return {"targets": list(targets), "article": [{"kind": k, "quote": q} for k, q in article], "question": question}


def rule_for(sentence: str, raw: dict, held: dict | None = None) -> dict:
    held = held or result()
    checked = v.check_targets(raw, sentence, v.offer_of(held))
    assert checked.ok, checked.reasons
    return v.rule_of(sentence, checked, held)


def worked(sentence: str, raw: dict, held: dict | None = None, earlier=None, setup=SETUP) -> dict:
    held = held or result()
    return v.work_round(rule_for(sentence, raw, held), held, setup, MAP, earlier)


def verdicts(round_: dict) -> dict[str, str]:
    return {c["name"]: c["verdict"] for c in round_["checks"]}


class Stored:
    """A model's stand-in: gives the readings it was made with, in order, and keeps what it was shown."""

    def __init__(self, *raws):
        self.raws, self.seen = list(raws), []

    def targets(self, view, schema, system):
        self.seen.append((view, schema, system))
        return Reading(self.raws.pop(0), "claude", "a-model")


# ------------------------------------------------------------------------------------------------- numbers come from the quotes

def test_a_quotes_numbers_are_read_with_the_units_written_and_a_word_that_is_no_unit_is_left_off():
    shown = [(str(s.number), s.unit) for s in v.stated_in("gave −13.1 mm, 0.52 in or 1,200 N, within 5 % (5 per cent), 85MPa, 2e3 psi, in 8 plies")]
    assert shown == [("-13.1", "mm"), ("0.52", "in"), ("1200", "n"), ("5", "%"), ("5", "%"), ("85", "mpa"), ("2E+3", "psi"), ("8", None)]
    assert v.stated_in("no number here") == []


def test_a_reading_is_kept_only_when_each_number_is_the_sentences_and_is_what_its_value_can_be():
    sentence = "The test gave 2 mm at the tip P1 and 120 MPa in ply 1, within 5 %."
    offer = v.offer_of(result())
    good = v.check_targets(reading(target(quote="The test gave 2 mm at the tip P1"),
                                   target("stress_along_fibres", value="120 MPa", quote="120 MPa in ply 1", ply=1, face="side_a")), sentence, offer)
    assert good.ok and [(t.value, t.unit, round(t.tolerance, 9), t.proposed) for t in good.targets] == [(2.0, "mm", 0.1, False), (120.0, "MPa", 6.0, False)]

    def why(entry: dict, said: str = sentence) -> str:
        found = v.check_targets(reading(entry), said, offer)
        assert not found.ok and found.targets == []
        return found.reasons[0]

    assert "not words of the sentence" in why(target(value="2.1 mm", quote="The test gave 2.1 mm"))  # a number of the model's own
    assert "does not hold its value" in why(target(value="120 MPa", quote="The test gave 2 mm"))
    assert "is a length" in why(target(value="2", quote="gave 2"), "The test gave 2 at the tip P1, within 5 %.")  # no unit: asked, never given one
    assert "no unit of a length" in why(target(value="120 MPa", quote="120 MPa in ply 1"))
    assert "names its ply, 1 to 2" in why(target("stress_along_fibres", value="120 MPa", quote="120 MPa in ply 1", ply=3, face="side_a"))
    assert "names the ply's face" in why(target("stress_along_fibres", value="120 MPa", quote="120 MPa in ply 1", ply=1))
    assert "has no ply and no face" in why(target(quote="The test gave 2 mm", ply=1))
    assert "is not one this result holds" in why(target(at="P9", quote="The test gave 2 mm"))
    assert "is read at a point read" in why(target(at="W1", quote="The test gave 2 mm"))
    assert "is a size, and the value is written with a minus sign" in why(target(value="-2 mm", quote="gave -2 mm"), "It gave -2 mm at P1, within 5 %.")
    assert "more than the value itself" in why(target(quote="gave 2 mm", tolerance="within 500 %"), "It gave 2 mm at P1, within 500 %.")
    assert "a strength ratio has no unit" in why(target("lowest_strength_ratio", at="part", value="4 mm", quote="ratio of 4 mm"), "A ratio of 4 mm, within 5 %.")
    twice = v.check_targets(reading(target(quote="The test gave 2 mm"), target(quote="The test gave 2 mm at the tip P1")), sentence, offer)
    assert twice.reasons == ["target 2 names a value an earlier target names: one line for each value"]
    many = v.check_targets(reading(*[target(quote="The test gave 2 mm")] * (v.MAX_TARGETS + 1)), sentence, offer)
    assert many.reasons == [f"the answer holds {v.MAX_TARGETS + 1} targets; a pass rule has {v.MAX_TARGETS} at most"]
    assert v.check_targets(reading(), sentence, offer).reasons == ["the answer holds no target and asks no question"]
    both = v.check_targets(reading(target(quote="The test gave 2 mm"), question="Which point is the tip?"), sentence, offer)
    assert "it does one or the other" in both.reasons[-1]
    asked = v.check_targets(reading(question="Which ply is the stress read in?"), sentence, offer)
    assert asked.ok and asked.question == "Which ply is the stress read in?" and asked.targets == []


def test_a_tolerance_the_sentence_does_not_state_is_proposed_by_the_kind_of_source_and_said_to_be():
    for source, percent in (("test", "5"), ("hand_calculation", "2"), ("reference", "1"), ("another_solver", "1"), ("not_said", "5")):
        rule = rule_for("It gave 2 mm at P1.", reading(target(tolerance=None, source=source)))
        line = rule["lines"][0]
        assert f"within {percent} % (a tolerance proposed for {v.SOURCES[source]}: you stated none) of 2 mm" in line, line
    stated = rule_for("It gave 2 mm at P1, give or take 0.05 mm.", reading(target(tolerance="give or take 0.05 mm")))["lines"][0]
    assert stated == "The movement of P1 (at (10, 100, 0) mm on W1) reads within 0.05 mm of 2 mm, a test's value: between 1.95 and 2.05 mm."
    zero = v.check_targets(reading(target("displacement_x", value="0 mm", quote="gave 0 mm", tolerance=None)), "It gave 0 mm along x at P1.", v.offer_of(result()))
    assert "a per cent of a target of zero is zero" in zero.reasons[0]


def test_what_the_sentence_says_of_the_article_is_kept_as_quotes_and_a_loads_amount_is_read_from_its_quote():
    sentence = "Clamped at one end and propped at the other, under a tip load of 2 lbf, it gave 2 mm at P1."
    said = [("support", "Clamped at one end"), ("support", "propped at the other"), ("load", "a tip load of 2 lbf")]
    rule = rule_for(sentence, reading(target(tolerance=None), article=said))
    assert rule["article"] == [{"kind": k, "quote": q} for k, q in said]
    assert rule["article_lines"] == ["The article's load, as you state it: 2 lbf, which is 8.896 N.",
                                     'How the article was held, as you state it: "Clamped at one end"; "propped at the other".']
    assert rule["not_read"] == [], "every number of the sentence is in a line or in what is said of the article"
    offer = v.offer_of(result())
    one = target(tolerance=None)
    assert "holds none" in v.check_targets(reading(one, article=[("load", "Clamped at one end")]), sentence, offer).reasons[0]
    assert "not words of the sentence" in v.check_targets(reading(one, article=[("support", "bolted")]), sentence, offer).reasons[0]
    assert "its kind is one of" in v.check_targets({**reading(one), "article": [{"kind": "material", "quote": "it"}]}, sentence, offer).reasons[0]


# ------------------------------------------------------------------------------------------------- the rule is fixed before the numbers

def test_a_rule_holds_only_the_engineers_words_and_one_changed_after_it_was_proposed_is_refused():
    held = result()
    sentence = "The test gave 2 mm at the tip P1, within 5 %, with 30 MPa left out."
    rule = rule_for(sentence, reading(target(quote="The test gave 2 mm at the tip P1")), held)
    assert set(rule) == {"schema", "ask", "targets", "article", "lines", "article_lines", "passes_when", "not_read", "digest"}
    assert rule["not_read"] == ["30 MPa"] and rule["passes_when"] == "the line holds"
    assert "1.9 and 2.1 mm" in rule["lines"][0] and str(held["probes"][0]["displacement_mm"][2]) not in json.dumps(rule), "no value of the result"
    assert [t.raw for t in v.read_rule(rule, held).targets] == rule["targets"]
    wider = copy.deepcopy(rule)
    wider["targets"][0]["tolerance"] = None  # the proposed 5 % happens to be the same band: still another rule
    with pytest.raises(v.RuleRefused, match="changed after it was proposed"):
        v.read_rule(wider, held)
    moved = copy.deepcopy(rule)
    moved["targets"][0]["value"] = "2.4 mm"
    with pytest.raises(v.RuleRefused, match="not words of the sentence"):
        v.read_rule(moved, held)
    lines = copy.deepcopy(rule)
    lines["lines"] = ["Anything at all."]  # a line is derived again from the quotes, never read back
    assert v.work_round(lines, held, SETUP, MAP)["compared"][0]["within"] == "5 %"
    other = result()
    other["probes"][0]["id"] = "P2"
    with pytest.raises(v.RuleRefused, match="does not fit this result"):
        v.read_rule(rule, other)
    with pytest.raises(v.RuleRefused, match="not stated as"):
        v.read_rule({**rule, "schema": "something.else"}, held)


def test_the_model_is_asked_once_more_with_the_reasons_and_with_no_model_the_rule_is_unavailable():
    sentence = "The test gave 2 mm at the tip P1, within 5 %."
    wrong, right = reading(target(value="2.0 mm", quote="The test gave 2 mm")), reading(target(quote="The test gave 2 mm at the tip P1"))
    model, calls = Stored(wrong, right), []
    found = v.propose(model, sentence, result(), calls)
    assert found.state == "proposed" and found.writer == "claude" and found.model == "a-model" and len(model.seen) == 2
    first, second = model.seen
    assert first[0]["sentence"] == sentence and "refused" not in first[0] and first[2] == v.words()
    assert second[0]["refused"] == {"answer": wrong, "reasons": ["target 1: its value is not words of the sentence"]}
    shown = json.dumps(first[0])
    assert "P1" in shown and '"displacement_mm"' not in shown and "-2.0" not in shown, "ids and places, never a value of the result"
    assert first[1]["properties"]["targets"]["items"]["properties"]["at"]["enum"] == ["part", "W1", "P1", "S1"]
    assert v.propose(Stored(wrong, wrong), sentence, result(), []).state == "refused"
    asked = v.propose(Stored(reading(question="Which point is the tip?")), "Match the test at the tip.", result(), [])
    assert (asked.state, asked.question, asked.rule) == ("question", "Which point is the tip?", None)
    for nobody in (TemplateAssistant(), LimitedAssistant(3)):
        assert v.propose(nobody, sentence, result(), []).state == "unavailable"


def test_words_asked_back_that_do_not_end_as_a_question_are_asked_again_and_then_asked_as_they_stand_never_refused_for_a_mark():
    sentence = "Is the bracket good?"
    after = "Which value should the result be held against? State it with its unit and where it comes from."
    told = "A value to hold the result against is needed, and where it comes from."
    # a question that says after it what is wanted is one, and is asked at once (ADR-0144 amendment 37)
    asked = v.propose(Stored(reading(question=after)), sentence, result(), [])
    assert (asked.state, asked.question) == ("question", after)
    # so is a request for it (ADR-0139 amendment 11)
    request = "State the value the result should be held against and where it comes from."
    asked = v.propose(Stored(reading(question=request)), sentence, result(), [])
    assert (asked.state, asked.question) == ("question", request)
    # the one fault is the ending: the model is asked once more with that reason, and a question it then gives is the one asked
    model, calls = Stored(reading(question=told), reading(question="Which value should the result be held against?")), []
    asked = v.propose(model, sentence, result(), calls)
    assert (asked.state, asked.question) == ("question", "Which value should the result be held against?")
    assert len(model.seen) == 2 and model.seen[1][0]["refused"]["reasons"] == [v.NOT_A_QUESTION]
    # given the same way twice, the words are asked as they stand: the engineer is asked, not told the sentence was refused
    kept = v.propose(Stored(reading(question=told), reading(question=told)), sentence, result(), [])
    assert (kept.state, kept.question, kept.rule, kept.reason) == ("question", told, None, None)
    # and when the second call gives nothing, the first answer's words are asked
    class Once(Stored):
        def targets(self, view, schema, system):
            return super().targets(view, schema, system) if self.raws else Reading(None, None, None, reason="no model")
    assert v.propose(Once(reading(question=told)), sentence, result(), []).question == told
    # every other rule of a question asked back still refuses: a number the sentence does not write, words that decide, a target beside it
    for words, why in (("State the value, for example 5 mm, the result should be held against.", "which the sentence does not"),
                       ("The part passes as it is. State a value to hold it against.", "not a question"),):
        refused = v.propose(Stored(reading(question=words), reading(question=words)), sentence, result(), [])
        assert refused.state == "refused" and why in refused.reason, refused
        assert refused.answer == reading(question=words), "a refused answer is kept in the model's own words, for a report"
    both = reading(target(quote="The test gave 2 mm"), question=told)
    mixed = v.propose(Stored(both, both), "The test gave 2 mm at the tip P1, within 5 %.", result(), [])
    assert mixed.state == "refused" and "one or the other" in mixed.reason
    found = v.check_targets(reading(question=told), sentence, v.offer_of(result()))
    assert (found.ok, found.question, found.said, found.reasons) == (False, None, told, [v.NOT_A_QUESTION])


# ------------------------------------------------------------------------------------------------- the comparison

def test_a_line_is_compared_in_the_unit_it_was_stated_in_and_a_match_is_every_line():
    sentence = "The test gave 0.0787 in at the tip P1 and a reaction of 2.25 lbf at S1, both within 2 %."
    raw = reading(target(value="0.0787 in", tolerance="within 2 %", quote="The test gave 0.0787 in at the tip P1"),
                  target("reaction_force", at="S1", value="2.25 lbf", tolerance="within 2 %", quote="a reaction of 2.25 lbf at S1"))
    round_ = worked(sentence, raw)
    first, second = round_["compared"]
    assert (first["ours"], first["inside"]) == ("0.07962 in", True) and first["says"].endswith("the target 0.0787 in, +1.2 %: inside 2 %.")
    assert (second["ours"], second["inside"], second["percent"]) == ("2.248 lbf", True, -0.085)
    assert round_["state"] == "matched" and round_["fix"] is None and round_["situations"] == ["matched"]
    assert round_["answer"][0] == "Matched: every line of the pass rule holds."
    one_out = worked(sentence.replace("2.25 lbf", "3.25 lbf"), json.loads(json.dumps(raw).replace("2.25 lbf", "3.25 lbf")))
    assert one_out["state"] != "matched" and one_out["answer"][0].startswith("Not matched yet: 1 of 2 lines hold")


def test_a_value_the_result_does_not_hold_as_known_cannot_be_compared_and_is_never_inside():
    unknown = result(ratio=None)
    rule = rule_for("A reference gives a lowest strength ratio of 4 for the part.", reading(
        target("lowest_strength_ratio", at="part", value="4", tolerance=None, source="reference", quote="a lowest strength ratio of 4")), unknown)
    round_ = v.work_round(rule, unknown, SETUP, MAP)
    assert round_["state"] == "cannot compare" and round_["fix"] is None
    assert round_["compared"][0]["known"] is False and round_["compared"][0]["inside"] is False
    assert "the lowest strength ratio is not known from this model, so it cannot be held against 4" in round_["answer"][1]


def test_each_value_on_offer_is_read_from_the_result_where_its_target_names_it():
    held = result()

    def read(quantity, at, **more):
        return v.read_value(held, {"quantity": quantity, "at": at, "ply": None, "face": None, **more})[0]

    assert read("largest_displacement", "part") == 2.0 and read("displacement_z", "P1") == -2.0 and read("displacement_y", "P1") == 0.3
    assert read("displacement_size", "P1") == pytest.approx((0.3 ** 2 + 4) ** 0.5)
    assert read("lowest_strength_ratio", "part") == 4.0 and read("lowest_strength_ratio", "W1") == 4.0 and read("lowest_strength_ratio", "P1") == 9.0
    assert read("stress_along_fibres", "P1", ply=2, face="side_b") == -80.0 and read("stress_across_fibres", "P1", ply=1, face="side_a") == 4.0
    assert read("stress_along_0", "P1", ply=1, face="side_a") == 4.0 and read("shear_stress_in_wall_axes", "P1", ply=1, face="side_a") == 2.0
    assert read("reaction_force", "S1") == 10.0 and read("reaction_z", "S1") == 10.0
    assert set(v.QUANTITIES) == {q["name"] for q in v.view("s", v.offer_of(held))["values_on_offer"]}


# ------------------------------------------------------------------------------------------------- the checks of a gap, in order

def test_the_checks_run_in_one_fixed_order_cheapest_first():
    assert [name for name, _ in v.CHECKS] == ["units", "direction", "reading", "material", "layup", "supports", "loads", "mesh", "element",
                                              "second solver"]
    round_ = worked("The test gave 2 mm at P1, within 5 %.", reading(target()))
    assert [c["name"] for c in round_["checks"]] == [name for name, _ in v.CHECKS]
    assert all(c["verdict"] in v.VERDICTS and set(c) == {"name", "verdict", "says", "explains", "fix"} for c in round_["checks"])


@pytest.mark.parametrize("stated, factor_words", [("50.8 mm", "an inch to a millimetre"), ("0.0787 mm", "an inch to a millimetre"),
                                                  ("8.9 mm", "a pound-force to a newton"), ("2000 mm", "a metre to a millimetre")])
def test_a_gap_the_size_of_a_units_factor_is_asked_about_never_converted(stated, factor_words):
    round_ = worked(f"The test gave {stated} at P1, within 5 %.", reading(target(value=stated)))
    assert round_["state"] == "ask" and round_["fix"]["key"] == "units" and round_["fix"]["kind"] == "ask" and round_["fix"]["tool"] is None
    assert verdicts(round_)["units"] == "suspect" and "unit-factor" in round_["situations"]
    assert factor_words in next(c["says"] for c in round_["checks"] if c["name"] == "units")
    assert round_["answer"][-1].startswith("One question: Is the target, or a size, a thickness or a load of the model, stated in another unit")


def test_an_opposite_sign_or_a_whole_movement_named_along_one_axis_is_a_question_of_direction():
    signed = worked("The gauge read 2 mm along z at P1, within 5 %.", reading(target("displacement_z", quote="read 2 mm")))
    assert (signed["state"], signed["fix"]["key"], verdicts(signed)["direction"]) == ("ask", "direction", "suspect")
    assert "opposite-sign" in signed["situations"] and verdicts(signed)["units"] == "clear"
    whole = worked("The gauge read 2.02 mm along y at P1, within 1 %.", reading(target("displacement_y", value="2.02 mm", tolerance="within 1 %", quote="read 2.02 mm")))
    assert whole["fix"]["key"] == "direction.size" and "moves 2.022 mm in all" in next(c["says"] for c in whole["checks"] if c["name"] == "direction")


def test_a_load_or_a_support_the_sentence_states_and_the_model_does_not_hold_is_asked_about():
    load = worked("Under 12 N it gave 2.4 mm at P1, within 5 %.", reading(target(value="2.4 mm"), article=[("load", "Under 12 N")]))
    assert (load["state"], load["fix"]["key"], verdicts(load)["loads"]) == ("ask", "loads.stated", "suspect")
    assert "Your sentence states a load of 12 N, and the model's forces are L1 10 N." in [c["says"] for c in load["checks"]]
    same = worked("Under 10 N it gave 2.4 mm at P1, within 5 %.", reading(target(value="2.4 mm"), article=[("load", "Under 10 N")]))
    assert verdicts(same)["loads"] == "clear" and same["state"] == "cannot match"
    held = worked("Clamped at the root and propped at the tip, it gave 0.4 mm at P1, within 5 %.",
                  reading(target(value="0.4 mm"), article=[("support", "Clamped at the root"), ("support", "propped at the tip")]))
    assert (held["state"], held["fix"]["key"], verdicts(held)["supports"]) == ("ask", "supports.named", "suspect")
    assert "names 2 places the article was held" in next(c["says"] for c in held["checks"] if c["name"] == "supports")
    assert held["situations"] == ["support-not-in-model"]
    matched = worked("Clamped at the root and propped at the tip, it gave 2.02 mm at P1, within 5 %.",
                     reading(target(value="2.02 mm"), article=[("support", "Clamped at the root"), ("support", "propped at the tip")]))
    assert matched["state"] == "matched" and verdicts(matched)["supports"] == "clear", "what the sentence says is held against the model only for a gap"


def standing_with(held: dict, name: str, verdict: str, says: str, walls=()) -> dict:
    made = copy.deepcopy(held)
    checks = made["standing"]["checks"]
    checks[:] = [c for c in checks if c["name"] != name] + [{"name": name, "verdict": verdict, "says": says, "walls": list(walls)}]
    return made


def test_the_results_own_checks_are_read_as_causes_supports_mesh_the_kind_of_model_and_a_second_solver():
    sentence, raw = "The test gave 2.6 mm at P1, within 5 %.", reading(target(value="2.6 mm"))
    free = worked(sentence, raw, standing_with(result(), "held", "warn", "the supports may leave the part free to turn about E1"))
    assert (free["state"], free["fix"]["key"], verdicts(free)["supports"], free["situations"]) == ("ask", "supports", "suspect", ["not-held"])
    thick = worked(sentence, raw, standing_with(result(), "shell", "warn", "W1 is less than 10 times as wide as thick", ["W1"]))
    assert verdicts(thick)["element"] == "suspect" and thick["state"] == "cannot match" and thick["fix"] is None
    assert thick["answer"][0].startswith("Cannot match on this result: the line does not hold, and what stands in the way is named below")
    twin = worked(sentence, raw, standing_with(result(), "second solver", "warn", "a second solver differs on some values", ["W1"]))
    assert verdicts(twin)["second solver"] == "suspect" and "our-solvers-differ" in twin["situations"]
    agreed = worked(sentence, raw, standing_with(result(), "second solver", "pass", "a second solver gives the same displacements and stresses"))
    assert verdicts(agreed)["second solver"] == "clear"
    coarse = worked(sentence, raw, standing_with(result(), "mesh at small features", "warn", "at 5 mm the hole H1 has 6 elements round it", ["W1"]))
    assert (coarse["state"], coarse["fix"]["key"], verdicts(coarse)["mesh"]) == ("fix", "mesh.study", "suspect")


def test_a_value_not_shown_settled_is_the_meshs_to_answer_first_and_the_mesh_study_is_the_one_step():
    # a displacement the solve's own refinement followed and settled needs no study: the mesh is clear
    settled = worked("The test gave 2.6 mm at P1, within 5 %.", reading(target(value="2.6 mm")))
    assert verdicts(settled)["mesh"] == "clear" and settled["state"] == "cannot match"
    # a ply's stress is followed by nothing until a study runs: the study is offered, as a typed step of the FEA agent's
    sentence = "The gauge gives 150 MPa along the fibres in ply 1 on its side A face at P1, within 5 %."
    raw = reading(target("stress_along_fibres", value="150 MPa", quote="150 MPa along the fibres in ply 1", ply=1, face="side_a"))
    first = worked(sentence, raw)
    assert (first["state"], verdicts(first)["mesh"], first["situations"]) == ("fix", "not run", ["study-not-run"])
    assert first["fix"] == {"key": "mesh.study", "kind": "change", "says": v.FIXES["mesh.study"].says, "agent": "fea", "tool": "study",
                            "words": "Run a mesh study of the part."}
    assert first["answer"][-1].startswith("One step to take, on your approval: Solve the part on three meshes")
    # the study ran and does not follow that value: nothing more is offered, and the answer says what was not checked
    studied = result(mesh_study={"schema": "anisotropy.part-mesh-study.v1", "numbers": [], "read": [], "settled": True})
    second = v.work_round(rule_for(sentence, raw), studied, SETUP, MAP, [first])
    assert (second["n"], second["state"], second["fix"], verdicts(second)["mesh"]) == (2, "cannot match", None, "not run")
    assert second["compared"][0]["moved"] == "same" and "Not checked here: mesh, second solver." in second["answer"]
    # a value the study followed and did not settle is the mesh's: suspect, with the error estimated left beside the gap
    unsettled = result(mesh_study={"schema": "anisotropy.part-mesh-study.v1", "settled": False, "read": [], "numbers": [
        {"name": "largest displacement", "where": None, "unit": "mm", "settled": False, "left": 0.31,
         "says": "The largest displacement read 1.2, 1.6, 2 mm and has not settled: the error left in the last is estimated at 31 %."}]})
    open_ = worked("The test gave 2.6 mm as the largest deflection, within 5 %.", reading(target("largest_displacement", at="part", value="2.6 mm")), unsettled)
    mesh = next(c for c in open_["checks"] if c["name"] == "mesh")
    assert mesh["verdict"] == "suspect" and mesh["fix"] is None and open_["state"] == "cannot match" and "not-settled" in open_["situations"]
    assert mesh["explains"] == "all of the gap: the error estimated left in it, 31 %, against the gap of 23.1 %"


def test_a_lowest_ratio_on_a_singular_point_is_not_the_parts_value():
    singular = standing_with(result(), "singular point", "warn", "the lowest strength ratio of W1 lies at the end of the held edge E1", ["W1"])
    round_ = worked("A reference gives a lowest strength ratio of 6 on W1, within 5 %.", reading(
        target("lowest_strength_ratio", at="W1", value="6", source="reference", quote="a lowest strength ratio of 6 on W1")), singular)
    assert (round_["state"], round_["fix"]["key"], verdicts(round_)["reading"]) == ("ask", "reading.singular", "suspect")
    assert "at-a-singular-point" in round_["situations"]


# ------------------------------------------------------------------------------------------------- rounds

def test_a_round_offers_one_thing_never_the_same_twice_and_three_rounds_are_the_most():
    sentence, raw = "The test gave 50.8 mm along z at P1, within 5 %.", reading(target("displacement_z", value="50.8 mm"))
    held = standing_with(result(), "held", "warn", "the supports may leave the part free to turn about E1")
    rule = rule_for(sentence, raw, held)
    first = v.work_round(rule, held, SETUP, MAP)
    assert first["fix"]["key"] == "units" and [n for n, verdict in verdicts(first).items() if verdict == "suspect"] == ["units", "supports"]
    second = v.work_round(rule, held, SETUP, MAP, [first])
    assert (second["n"], second["state"], second["fix"]["key"]) == (2, "ask", "supports"), "the next suspect's, not the units' again"
    third = v.work_round(rule, held, SETUP, MAP, [first, second])
    assert (third["n"], third["state"], third["fix"]) == (3, "round limit", None) and third["situations"][-1] == "round-limit"
    assert third["answer"][0] == "Not matched after 3 rounds, the most one verification takes."
    with pytest.raises(v.RuleRefused, match="ended at round 3: round limit"):
        v.work_round(rule, held, SETUP, MAP, [first, second, third])
    with pytest.raises(v.RuleRefused, match="in order"):
        v.work_round(rule, held, SETUP, MAP, [second])
    with pytest.raises(v.RuleRefused, match="not one"):
        v.work_round(rule, {"schema": "anisotropy.wing-result.v1"}, SETUP, MAP)


def test_a_line_that_moved_away_is_said_and_a_match_beside_a_caution_says_the_caution():
    sentence = "The test gave 2.6 mm at P1 and 150 MPa along the fibres in ply 1 on side A, within 5 %."
    raw = reading(target(value="2.6 mm", quote="The test gave 2.6 mm at P1"),
                  target("stress_along_fibres", value="150 MPa", quote="150 MPa along the fibres in ply 1", ply=1, face="side_a"))
    first = worked(sentence, raw)
    after = result(tip=-2.55)
    after["probes"][0]["plies"][0]["faces"][0]["stress_MPa"] = [100.0, 4.0, -2.0]
    after["mesh_study"] = {"schema": "anisotropy.part-mesh-study.v1", "numbers": [], "read": [], "settled": True}
    second = v.work_round(rule_for(sentence, raw), after, SETUP, MAP, [first])
    assert [c["moved"] for c in second["compared"]] == ["closer", "further"] and [c["inside"] for c in second["compared"]] == [True, False]
    assert second["state"] != "matched" and "moved-away" in second["situations"]
    assert any("further from its target: a line that holds beside one that moved away is not a match" in s for s in second["answer"])
    large = standing_with(result(), "linear", "warn", "the largest displacement is past half the laminate's thickness", ["W1"])
    caution = worked("The test gave 2 mm at P1, within 5 %.", reading(target()), large)
    assert caution["state"] == "matched" and caution["situations"] == ["matched-with-cautions"]
    assert caution["answer"][-1].startswith("Read it with care, since the model's own checks do not all hold:")


def test_cannot_match_says_the_gap_what_was_checked_and_what_only_the_engineer_can_hold_against_the_article():
    round_ = worked("The test gave 2.6 mm at P1, within 5 %.", reading(target(value="2.6 mm")))
    assert round_["state"] == "cannot match" and round_["fix"] is None and round_["situations"] == ["cannot-match"]
    said = round_["answer"]
    assert said[0] == "Cannot match: the line does not hold, and no check of this model points to a change that can be defended."
    assert "ours 2.022 mm, the target 2.6 mm, -22.2 %: outside 5 %." in said[1]
    assert "Checked, with nothing found: units, direction, reading, material, supports, loads, mesh, element." in said
    assert "Not checked here: second solver." in said
    assert any("[0/90] from side A, 0 degrees along (0, 1, 0)" in s for s in said), "the stack as the model holds it"
    assert any(s.startswith("Supports, for you to hold against the article:") and "S1 clamped" in s for s in said)
    assert any(s.startswith("Loads, for you to hold against the article:") and "(0, 0, -10) N" in s for s in said)
    own = copy.deepcopy(SETUP)
    own["materials"] = [{"id": "my-tape", "E1_MPa": 150000.0}]
    own["regions"][0]["plies"][0]["material"] = "my-tape"
    stated = worked("The test gave 2.6 mm at P1, within 5 %.", reading(target(value="2.6 mm")), setup=own)
    assert verdicts(stated)["material"] == "to confirm" and any("my-tape is stated by its own constants" in s for s in stated["answer"])


# ------------------------------------------------------------------------------------------------- what a round may offer, and the agent

def test_no_step_a_round_may_offer_changes_what_was_stated_and_each_is_a_tool_its_agent_owns():
    assert v.NEVER >= {"material", "layup", "force", "point_force", "pressure", "hold", "move", "free", "unload", "criterion", "design"}
    by_id = {tool.id: tool for tool in tool_list.every()}
    for key, fix in v.FIXES.items():
        assert fix.key == key and fix.kind == "change" and fix.tool not in v.NEVER and fix.words
        assert f"part.{fix.tool}" in specialists.agent(fix.agent).tools and by_id[f"part.{fix.tool}"].kind == "starts_run", key
    assert all(by_id[f"part.{name}"].kind in ("changes", "starts_run") for name in v.NEVER), "what is never offered is every tool that changes the model"
    changing = {t.name for t in tool_list.every() if t.group == "part" and t.kind == "changes"}
    assert changing - v.NEVER <= {"probe", "bond_walls", "coupon"}, f"a new tool that changes a part's model is never a fix until it is ruled on: {changing - v.NEVER}"


def test_the_agent_is_a_file_its_call_is_its_own_and_its_skills_load_on_the_rounds_situations():
    agent = specialists.agent(v.AGENT)
    assert specialists.AGENT_CALLS[v.AGENT] == (v.CALL,) and list(agent.words) == [v.CALL]
    assert agent.tools == ("verification.propose_rule", "verification.check_round") and (agent.model, agent.effort) == ("site", "low")
    assert v.words() == " ".join([agent.words[v.CALL], specialists.rule("voice"), specialists.rule("decides")])
    tools = {t.id: t for t in tool_list.every() if t.group == "verification"}
    assert set(tools) == set(agent.tools) and all(t.kind == "reads" and t.doors == () and t.fits == ("part",) for t in tools.values())
    assert tools["verification.propose_rule"].route.path == "/v1/part-verifications"
    assert tools["verification.check_round"].route.path == "/v1/part-verifications/rounds"
    skills = [specialists.skill(v.AGENT, name) for name in agent.skills]
    assert {s for skill in skills for s in skill.on} == set(v.SITUATIONS), "every situation a round names loads a skill, and no skill another"
    assert all("Say:" in skill.says for skill in skills)
    assert [s["name"] for s in specialists.skills_for(v.AGENT, ["unit-factor", "cannot-match"])] == ["unit-slip", "cannot-match-is-an-answer"]
    assert PartVerificationRequest.model_fields["ask"].metadata[1].max_length == v.MAX_ASK
    for name in v.SOURCES:
        assert name in agent.words[v.CALL], f"the agent's words name the source {name}"
    assert all(kind in agent.words[v.CALL] for kind in v.ARTICLE)
