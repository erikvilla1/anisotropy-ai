"""A wing's plan card (ADR-0251 amendment 2): the message whole with the words its run took, and every value the run is sent."""

import copy
import tomllib
from pathlib import Path

import pytest
from pydantic import BaseModel

from anisotropy_api import planner, planner_kinds as kinds, run_card, wing_run_card, wing_run_lists
from anisotropy_api.example_wing import EXAMPLE as HELD_EXAMPLE
from anisotropy_engine.layup_rules import RuleLimits
from anisotropy_engine.wing import wing_from_dict
from anisotropy_engine.wing.description import GustLoadFactors, Layup
from test_planner_kinds import plan, wing_step

EXAMPLE = tomllib.loads((Path(__file__).parents[2] / "engine/examples/example-wing.toml").read_text())
CAPPED = {**copy.deepcopy(EXAMPLE), "spar_caps": {"front_width": 0.04, "rear_width": 0.03, "half_stack": [0, 0, 45, -45]}}


def change(quote: str, tool: str = "add_plies", part: str = "skin", angle: str = "0", count: str = "2", **given) -> dict:
    return wing_step(tool, planner.decimal_points(quote), part=part, angle=angle, count=count, **given)


def carded(ask: str, *steps, wing: dict = CAPPED) -> dict:
    said, wing = planner.decimal_points(ask), copy.deepcopy(wing)
    checked = kinds.check_wing_plan(plan(*steps), said, wing)
    assert checked.ok, checked.reasons
    made = planner.Planned("proposed", steps=checked.steps, unread=checked.unread)
    held, before = copy.deepcopy(wing), copy.deepcopy(checked.steps)
    out = kinds.with_wing_card(made, ask, wing)
    assert (wing, out.steps) == (held, before)  # nothing of the wing or of the plan moves
    assert "".join(p["text"] for p in out.run_card["message"]) == ask
    return out.run_card


def marked(card: dict, kind: str = "used") -> list[str]:
    return [p["text"] for p in card["message"] if p["kind"] == kind]


def said(card: dict, how: str) -> str:
    return " | ".join(r["value"] for r in card["uses"] if r["how"] == how)


def test_a_place_in_words_beside_a_change_of_the_whole_span_is_not_marked_and_the_stretch_is_the_plans():
    card = carded("Add 4 plies at 45° to the upper skin near the root and check it hot and wet at 82 °C with a 1.5 ultimate factor.",
                  change("Add 4 plies at 45° to the upper skin near the root", angle="45", count="4"), wing_step("check", "check it hot and wet"))
    assert marked(card) == ["Add", "4 plies", "45°", "skin", "check"]
    assert marked(card, "noted") == ["upper", "near the root", "hot", "wet", "82 °C", "1.5"]
    assert said(card, "differs") == "“upper” and “near the root” changed nothing: this plan adds the plies in the upper and lower skins, from the root to the tip"
    assert said(card, "plan").startswith("Put beside the plies of the same angle")
    assert "4 plies in the whole laminate, 2 on each side of its middle, at 45°, in the upper and lower skins" in said(card, "message")
    # what the run has in place of words it did not take stays open; what the message does not name is folded with the example's
    assert "Ultimate factor 1.5" in said(card, "before") and "dry as fabricated" in said(card, "before") and "Gross weight" in said(card, "example")


@pytest.mark.parametrize("words,given,marks", [
    ("from the root to 40% span", {"from": "root", "to": "40"}, ["root", "40%"]), ("over the outer 30%", {"from": "30", "to": "tip"}, ["outer 30%"]),
    ("over the inner 30%", {"from": "root", "to": "30"}, ["inner 30%"]), ("from 500 mm to the tip", {"from": "500", "to": "tip"}, ["500 mm", "tip"]),
    ("from 1,000 mm to the tip", {"from": "1000", "to": "tip"}, ["1,000 mm", "tip"]), ("from 0,5 m to 1,5 m", {"from": "0.5", "to": "1.5"}, ["0,5 m", "1,5 m"]),
    ("from the root to 0.5 m from the tip", {"from": "root", "to": "0.5"}, ["root", "0.5 m from the tip"]), ("along the whole span", {}, ["whole span"]),
    ("from 20 to 60", {"from": "20", "to": "60"}, ["20", "60"])])
def test_a_stretch_is_marked_however_it_is_written(words, given, marks):
    card = carded(f"add 2 0-degree plies to the skin {words} and run the check", change(f"add 2 0-degree plies to the skin {words}", **given),
                  wing_step("check", "run the check"))
    assert marked(card) == ["add", "2", "0-degree", "skin", *marks, "check"]
    assert "the root" not in said(card, "plan") and "the tip" not in said(card, "plan")


@pytest.mark.parametrize("ask,quote,given,never", [
    ("Don't check the webs. Add 2 0° plies to the skin and check", "check", {}, "Don't check"),
    ("Do not add 4 plies, add 2 plies at 0° to the skin and check", "check", {}, "not add"),
    ("add 2 instead of 4 0° plies to the skin and check", "check", {"count": "4"}, "of 4"),
])
def test_words_turned_round_are_never_marked(ask, quote, given, never):
    body = ask[ask.lower().index("add"):].rsplit(" and check", 1)[0] if ask.startswith("Don't") else ask.rsplit(" and check", 1)[0]
    card = carded(ask, change(body, **given), wing_step("check", quote))
    shown = "".join(f"[{p['text']}]" if p["kind"] == "used" else p["text"] for p in card["message"])
    assert never in shown, shown


def test_a_zero_of_a_ply_angle_is_no_place_along_the_span():
    card = carded("add 2 0° plies to the skin and check", change("add 2 0° plies to the skin"), wing_step("check", "check"))
    assert said(card, "plan").startswith("From the root to the tip")


# each value of a change made another, with the message left as it is: the message no longer says it, so it must move to the plan's own values
ASK = "Add 4 plies at 45° to the skin from 20% to 60% and 2 plies at 0° to the spar webs at the middle of the laminate over the whole span, then check"
FIRST, SECOND = "Add 4 plies at 45° to the skin from 20% to 60%", "2 plies at 0° to the spar webs at the middle of the laminate over the whole span"
MOVED = [(0, "count", 6), (0, "angle", 90.0), (0, "angle", -45.0), (0, "part", "spar"), (0, "start", 0.3), (0, "start", 0.0), (0, "end", 0.7), (0, "end", 1.0),
         (0, "placement", "middle"), (0, "action", "remove_plies"), (1, "count", 4), (1, "angle", 45.0), (1, "part", "skin"), (1, "start", 0.2), (1, "end", 0.6),
         (1, "placement", "beside"), (1, "action", "remove_plies")]


@pytest.mark.parametrize("which,key,value", MOVED)
def test_a_value_the_message_does_not_say_is_never_marked_as_read_from_it(which, key, value):
    steps = [{"n": 1, "tool": "add_plies", "quote": FIRST, "change": {"action": "add_plies", "part": "skin", "angle": 45.0, "count": 4, "start": 0.2, "end": 0.6, "placement": "beside"}},
             {"n": 2, "tool": "add_plies", "quote": SECOND, "change": {"action": "add_plies", "part": "spar", "angle": 0.0, "count": 2, "start": 0.0, "end": 1.0, "placement": "middle"}}]
    message = run_card.Message(ASK)
    quote = message.where(steps[which]["quote"])[0]
    whole = wing_run_card._step_places(message, quote, steps[which], CAPPED)
    assert [k for k, spans in whole.items() if not spans] == ([] if which else ["placement"])
    steps[which]["change"][key] = value
    assert not wing_run_card._step_places(message, quote, steps[which], CAPPED)[key]


@pytest.mark.parametrize("words,wrong,key", [
    ("add 2 0° plies to the skin over the outer 30%", {"start": 0.0, "end": 0.7}, "end"), ("add 2 0° plies to the skin over the inner 30%", {"start": 0.3, "end": 1.0}, "start"),
    ("add 2 0° plies to the skin from 40% out", {"start": 0.0, "end": 0.4}, "end"), ("add 2 0° plies to the skin up to 40%", {"start": 0.4, "end": 1.0}, "start"),
    ("add 0° plies to the skin for a total of 8 plies", {"count": 8}, "count"), ("take the skin from 4 to 6 0° plies", {"count": 6}, "count"),
    ("add 2 plies at 45° next to the 0° plies of the skin", {"angle": 0.0}, "angle"), ("add 2 0° plies to the spar caps, leave the skin alone", {"part": "skin"}, "part"),
    ("add 2 0° plies to the caps to lower the skin stress", {"part": "skin"}, "part"), ("add 2 0° plies to the skin near the root", {"start": 0.0, "end": 1.0}, "start"),
    ("add 2 0° plies to the skin in the middle of the span", {"placement": "middle"}, "placement"), ("add 2 0° plies to the skin, 2 m from root to tip", {"count": 4}, "count")])
def test_a_plan_that_misread_the_message_has_no_mark_for_the_value_it_misread(words, wrong, key):
    """The one unsafe fault of a mark: words shown as taken where the run does something else."""
    step = {"quote": words, "change": {"action": "add_plies", "part": "skin", "angle": 0.0, "count": 2, "start": 0.0, "end": 1.0, "placement": "beside", **wrong}}
    message = run_card.Message(words)
    assert wing_run_card._step_places(message, (0, len(words)), step, CAPPED)[key] == []


def test_a_run_with_no_way_of_working_named_says_the_plan_chose_the_hand_calculation():
    card = carded("What are the margins of this wing?", wing_step("analyze", "What are the margins of this wing?"),
                  wing_step("answer", "What are the margins of this wing?", question="What are the margins of this wing?"))
    assert marked(card) == ["margins"] and said(card, "plan") == "By the hand calculation, without the finite element check"


def _moved(value):
    """Another value of the same kind."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return type(value)(value * 1.5 + 1)
    if isinstance(value, str):
        return value + " other"
    return (*value, value[-1] + 1) if value and isinstance(value[-1], (int, float)) else None


def _every(record: BaseModel, made=lambda r: r):
    """Every field of a record and of the records in it, with the whole record made again with another value there."""
    for name in type(record).model_fields:
        value = getattr(record, name)
        remake = lambda new, name=name: made(record.model_copy(update={name: new}))  # noqa: E731
        if isinstance(value, BaseModel):
            yield from ((f"{name}.{path}", other) for path, other in _every(value, remake))
        elif (other := _moved(value)) is not None:
            yield name, remake(other)


def _full() -> dict:
    wing = copy.deepcopy(CAPPED)
    wing["skin"]["zones"] = [{"start": 0.0, "end": 0.5, "half_stack": [0, 0, 45, -45, 0]}]
    wing["design_rules"] = {"min_percent": 8, "max_in_a_row": 3, "drop_ratio": 30, "max_dropped": 4}
    wing["envelope"].update(criterion="tsai_wu", f12_star=-0.5, strain_limits="from-strengths")
    return wing


def test_no_value_of_the_solvers_input_can_change_without_the_card_changing():
    """Every field of the records the two runs are given, each made another in turn. What the card leaves out by name moves no number of a run."""
    wing = _full()
    stated, envelope = wing_from_dict(wing)
    rows = lambda w, e: wing_run_card.rows_of(w, e, wing, wing)  # noqa: E731
    held, silent, tried = rows(stated, envelope), [], 0
    for path, other in _every(stated):
        if ".material." in f".{path}":
            continue  # one ply for the whole wing: tried below on every part at once
        tried += 1
        silent += [path] if rows(other, envelope) == held else []
    for path, other in _every(envelope):
        tried += 1
        silent += [f"envelope.{path}"] if rows(stated, other) == held else []
    for path, ply in _every(stated.skin.material):
        parts = {p: getattr(stated, p).model_copy(update={"material": ply}) for p in ("skin", "spar", "rib")}
        caps = stated.spar_caps.model_copy(update={"layup": stated.spar_caps.layup.model_copy(update={"material": ply})})
        tried += 1
        silent += [f"material.{path}"] if rows(stated.model_copy(update={**parts, "spar_caps": caps}), envelope) == held else []
    # the wing's title, the page a strength was printed on, and the name the engine gives a core typed in values
    assert set(silent) <= {"name", "material.strength_citation", "skin.core.name"}, silent
    assert tried > 60


def test_every_field_the_records_have_is_written_and_one_nobody_wrote_words_for_still_prints(monkeypatch):
    wing = _full()
    stated, envelope = wing_from_dict(wing)
    paths = [("material", *p) for p, _ in run_card.fields_of(stated.skin.material)] + [("envelope", *p) for p, _ in run_card.fields_of(envelope)]
    paths += [p for p, _ in run_card.fields_of(stated) if p[0] not in ("skin", "spar", "rib") and p[:2] != ("spar_caps", "layup")]
    paths += [("envelope", "gust", name) for name in GustLoadFactors.model_fields]
    assert [p for p in paths if p not in wing_run_card.WORDS and p not in wing_run_card.NAMES_ONLY] == []
    monkeypatch.delitem(wing_run_card.WORDS, ("envelope", "gross_weight_N"))
    assert any("gross weight n: 2700" in r["value"].lower() for r in wing_run_card.rows_of(stated, envelope, wing, wing))


def test_a_layups_and_a_cores_own_fields_are_the_ones_written():
    """`_part_rows` writes a part by hand, so a field added to a layup or a core must be added there."""
    assert set(Layup.model_fields) == {"material", "half_stack_deg", "core_thickness_m", "core_density_kg_m3", "core", "zones"}
    core = wing_from_dict(EXAMPLE)[0].skin.core
    assert set(type(core).model_fields) == {"name", "modulus_Pa", "shear_modulus_Pa", "shear_strength_Pa"}


def test_the_source_of_a_value_is_the_wings_the_librarys_or_the_softwares():
    card = carded("run the check", wing_step("check", "run the check"), wing=EXAMPLE)
    assert not said(card, "plan") and not said(card, "change")
    assert "E1 158.51 GPa" in said(card, "library") and "Gross weight 2700 N" in said(card, "example") and not said(card, "before")
    assert f"At least {100 * RuleLimits().min_share:g} % of each angle" in said(card, "software") and "element size of 40 mm" in said(card, "software")
    typed = copy.deepcopy(EXAMPLE)
    typed["design_rules"], typed["material"]["ply_thickness"] = {"max_in_a_row": 3}, 0.2
    card = carded("work it by hand", wing_step("analyze", "work it by hand"), wing=typed)
    assert "t most 3 plies of one angle in a row" in said(card, "before") and "Ply thickness 0.2 mm" in said(card, "before")
    assert "puts no load on them" in said(card, "software") and "element size" not in said(card, "software")


def test_a_plan_that_runs_nothing_lists_its_steps_and_what_they_change():
    card = carded("add 2 0-degree plies to the skin", change("add 2 0-degree plies to the skin"))
    assert {r["how"] for r in card["uses"]} == {"plan", "message", "change"}


def test_the_hand_calculation_is_the_plans_choice_where_the_words_ask_for_elements():
    card = carded("run the finite element margins", wing_step("analyze", "run the finite element margins"))
    assert marked(card) == [] and "The hand calculation" in said(card, "plan")


@pytest.mark.parametrize("words,given,noted,does", [
    ("to the lower skin only", {}, ["lower", "only"], "“lower” changed nothing: this plan adds the plies in the upper and lower skins"),
    ("to the front spar web", {"part": "spar"}, ["front"], "“front” changed nothing: this plan adds the plies in the front and rear spar webs"),
    ("to the outer half of the skin", {}, ["outer half"], "“outer half” changed nothing: this plan adds the plies from the root to the tip"),
    ("on each face of the skin", {}, ["on each face"], "“on each face” changed nothing: this plan adds 2 plies in the whole laminate, 1 on each side of its middle"),
    ("to the skin near the tip", {}, ["near the tip"], "“near the tip” changed nothing: this plan adds the plies from the root to the tip"),
    ("to the skin outermost", {}, ["outermost"], "“outermost” changed nothing: this plan adds the plies put beside the plies of the same angle, or at the middle where there are none"),
])
def test_a_word_that_limits_a_change_is_underlined_and_what_the_plan_does_is_said(words, given, noted, does):
    card = carded(f"add 2 0° plies {words} and check", change(f"add 2 0° plies {words}", **given), wing_step("check", "check"))
    assert marked(card, "noted") == noted and said(card, "differs") == does


@pytest.mark.parametrize("words,given", [
    ("to the upper and lower skins", {}), ("to both skins", {}), ("to the front and rear spar webs", {"part": "spar"}), ("to the skin near the root, from the root to 20%", {"from": "root", "to": "20"}),
    ("to the skin to lower the stress", {}), ("to the skin from the root to 40% of the half span", {"from": "root", "to": "40"}), ("over the outer 30% of the skin", {"from": "30", "to": "tip"})])
def test_a_word_the_plan_follows_is_no_difference(words, given):
    card = carded(f"add 2 0° plies {words} and check", change(f"add 2 0° plies {words}", **given), wing_step("check", "check"))
    assert said(card, "differs") == "" and marked(card, "noted") == []


def test_what_a_wing_shares_with_the_example_is_told_from_what_it_does_not():
    wing = copy.deepcopy(EXAMPLE)
    wing["envelope"]["gross_weight"] = 3000.0
    card = carded("run the check", wing_step("check", "run the check"), wing=wing)
    assert said(card, "before") == "Gross weight 3000 N" and "oad factor up 3.8" in said(card, "example")


def test_a_part_the_example_has_not_is_never_said_to_be_the_same_as_its():
    card = carded("run the check", wing_step("check", "run the check"))
    assert [r["how"] for r in card["uses"] if r["what"] == "Spar caps"] == ["before"]


def test_the_example_and_the_element_size_are_the_engines_and_the_models():
    assert HELD_EXAMPLE == {k: v for k, v in EXAMPLE.items() if k not in ("title", "source")}
    source = (Path(__file__).parents[2] / "fea/src/anisotropy_fea/wing_check.py").read_text(encoding="utf-8")
    assert f"ELEMENT_SIZE_MM = {wing_run_lists.ELEMENT_SIZE_MM}" in source
