"""A wing's plan card (ADR-0251 amendment 2): what the plan changes with the value before it, the loads and conditions the run is worked at, and
everything else it is sent. Every number is read back by `wing_card_reader`, which shares nothing with the card, and held to the solver's records."""

import copy
import itertools
import json
import tomllib
from pathlib import Path

import pytest
from pydantic import BaseModel

import wing_card_reader as reader
from anisotropy_api import run_card, wing_run_card, wing_run_lists
from anisotropy_api.example_wing import EXAMPLE as HELD_EXAMPLE
from anisotropy_engine.wing import wing_from_dict
from anisotropy_engine.wing.changes import PlyChange, change_wing
from anisotropy_engine.wing.description import GustLoadFactors, Layup

ROOT = Path(__file__).parents[2]
EXAMPLE = tomllib.loads((ROOT / "engine/examples/example-wing.toml").read_text())
CAPPED = {**copy.deepcopy(EXAMPLE), "spar_caps": {"front_width": 0.04, "rear_width": 0.03, "half_stack": [0, 0, 45, -45]}}


def _wings() -> dict[str, dict]:
    """The example, one with values of its own, and one in US units with a typed ply."""
    ex = copy.deepcopy(EXAMPLE)
    ex["spar_caps"] = {"front_width": 0.04, "rear_width": 0.03, "half_stack": [0, 0, 0, 45, -45, 0]}
    kept = copy.deepcopy(CAPPED)
    kept["envelope"].update(gross_weight=3000.0, ultimate_factor=1.75, criterion="tsai_wu", f12_star=-0.5, strain_limits="from-strengths")
    kept["material"]["strengths"] = "mean"
    kept["envelope"].pop("gust")
    us = copy.deepcopy(kept)
    us["units"], us["skin"] = "US", {"half_stack": [0, 0, 45, -45, 0]}
    us["geometry"].update(half_span=80.0, chord=18.0, rib_spacing=20.0)
    us["spar_caps"].update(front_width=1.5, rear_width=1.2)
    us["envelope"].update(gross_weight=600.0, altitudes=[0.0, 10000.0], speed_unit="kt", speeds={"cruise": 100.0, "dive": 140.0})
    us["envelope"]["aileron"].update(span_start=48.0, span_end=76.0)
    us["material"] = {"name": "House ply", "E1": 20.0, "E2": 1.3, "G12": 0.7, "nu12": 0.3, "F1t": 300, "F1c": 200, "F2t": 8, "F2c": 30, "F6": 12, "ply_thickness": 0.0055, "density": 0.057}
    return {"ex": ex, "kept": kept, "us": us}


WINGS = _wings()
PLANS = json.loads((ROOT / "tests/fixtures/planner/wing-plans.json").read_text(encoding="utf-8"))


def change(part="skin", angle=0.0, count=2, start=0.0, end=1.0, action="add_plies", placement="beside") -> dict:
    return {"tool": action, "change": {"action": action, "part": part, "angle": angle, "count": count, "start": start, "end": end, "placement": placement}}


CHECK, BY_HAND = {"tool": "check"}, {"tool": "analyze"}


def sent(wing: dict, steps: list[dict]) -> dict:
    """The wing an approval sends the solver, worked here from the engine's own change and not from the card's module."""
    for step in steps:
        wing = change_wing(wing, PlyChange(**step["change"])) if step.get("change") else wing
    return wing


def held(wing: dict, steps: list[dict]) -> int:
    """The card of a plan, held value by value to the records of what its run is sent; how many values that was."""
    before = copy.deepcopy(wing)
    card, after = wing_run_card.of(wing, steps), sent(wing, steps)
    assert wing == before
    wrong, n = reader.wrong_in(card, *wing_from_dict(after))
    assert wrong == [], wrong
    moved = {reader.PARTS[part] for part in reader.PARTS if (was := wing.get(part)) != after.get(part) and was}
    assert {c["what"] for c in card["changes"]} == moved  # all that moved is said to move, and nothing else is
    old = wing_from_dict(wing)
    for c in card["changes"]:  # and the value before is the one the wing had
        part = next(p for p, what in reader.PARTS.items() if what == c["what"])
        stood = {"changes": [{"what": c["what"], "now": c["was"], "was": None}], "worked_at": [], "rest": [
            {"what": c["what"], "values": [v for r in card["rest"] if r["what"] == c["what"] for v in r["values"]] or ["no core"]}]}
        assert not [w for w in reader.wrong_in(stood, *old)[0] if w.split(" ")[0] == part], c
    return n


def test_every_value_on_the_card_of_every_recorded_plan_is_the_one_its_run_is_sent():
    tried = n = 0
    for plan in PLANS:
        if any(s["tool"] in ("check", "analyze") for s in plan["steps"]):
            tried, n = tried + 1, n + held(WINGS[plan["wing"]], plan["steps"])
    assert tried >= 35 and n > 60 * tried, (tried, n)


STRETCHES = [(0.0, 1.0), (0.0, 0.4), (0.3, 1.0), (0.2, 0.6)]


@pytest.mark.parametrize("wing", WINGS)
def test_every_value_is_the_one_sent_for_every_kind_of_change_on_every_part(wing):
    """The two parts, or the three with caps, each angle the part has or has not, added and taken out, over each kind of stretch."""
    tried = 0
    for part, angle, count, (start, end), action, placement in itertools.product(("skin", "spar", "spar_caps"), (0.0, 45.0, 90.0), (2, 4), STRETCHES, ("add_plies", "remove_plies"), ("beside", "middle")):
        steps = [change(part, angle, count, start, end, action, placement), CHECK if tried % 2 else BY_HAND]
        try:
            sent(WINGS[wing], steps)
        except ValueError:
            continue  # the engine makes no such change, and the plan is refused before it has a card
        tried += 1
        held(WINGS[wing], steps)
    assert tried > 70


def test_the_reader_sees_a_wrong_number_a_missing_one_and_a_wrong_stretch():
    """What holds the card must itself fail when the card is wrong."""
    steps = [change(count=4, angle=45.0), CHECK]
    card, records = wing_run_card.of(WINGS["ex"], steps), wing_from_dict(sent(WINGS["ex"], steps))
    assert reader.wrong_in(card, *records)[0] == []
    text = json.dumps(card, ensure_ascii=False)
    for now, other in (("Gross weight 2700 N", "Gross weight 2800 N"), ("ltimate factor 1.5", "ltimate factor 1.4"), (', "chord 0.45 m"', ""), ('"now": "[0/', '"now": "[90/'),
                       ("along the whole half span", "from 0 % to 40 % of the half span"), ("E1 158.51 GPa", "E1 158.51 MPa"), ("12 plies (6 on", "8 plies (4 on")):
        assert now in text, now
        worse = json.loads(text.replace(now, other))
        assert reader.wrong_in(worse, *records)[0], now


def test_a_change_wider_than_was_meant_shows_in_the_value_the_run_is_sent():
    """The case the marks of words missed: "4 plies to the upper skin near the root" where the plan changes both skins along the whole span."""
    card = wing_run_card.of(WINGS["ex"], [change(count=4, angle=45.0), CHECK])
    assert card["changes"] == [{"what": "Skins, upper and lower", "now": "[0/45/45/45/−45/0]s, 12 plies (6 on each side of the middle), along the whole half span",
                                "was": "[0/45/−45/0]s, 8 plies (4 on each side of the middle), along the whole half span"}]
    assert [r["what"] for r in card["worked_at"]] == ["Flight loads", "Strength check", "Ply material"]
    worked = " | ".join(v for r in card["worked_at"] for v in r["values"])
    # a load, a factor or a state of the ply the message gives and the run does not take is seen beside what the run has in its place
    assert all(words in worked for words in ("Gross weight 2700 N", "ltimate factor 1.5", "dry as fabricated"))


def test_a_run_of_the_wing_as_it_stands_changes_nothing_and_says_so():
    card = wing_run_card.of(WINGS["ex"], [CHECK])
    assert card["changes"] == [] and card["stops"] is None and card["rest"]


def test_a_plan_that_runs_nothing_says_only_what_it_changes():
    card = wing_run_card.of(WINGS["ex"], [change()])
    assert len(card["changes"]) == 1 and card["worked_at"] == card["rest"] == []


def test_a_wing_no_run_takes_says_why():
    wing = copy.deepcopy(EXAMPLE)
    wing["envelope"]["gross_weight"] = -1
    card = wing_run_card.of(wing, [CHECK])
    assert card["stops"].startswith("This wing cannot be run as it is: ") and card["changes"] == card["rest"] == []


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
    rows = lambda w, e: wing_run_card.said_of(w, e, wing)  # noqa: E731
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
    assert any("gross weight n: 2700" in v.words.lower() for v in wing_run_card.said_of(stated, envelope, wing))


def test_a_layups_and_a_cores_own_fields_are_the_ones_written():
    """`_part_rows` writes a part by hand, so a field added to a layup or a core must be added there."""
    assert set(Layup.model_fields) == {"material", "half_stack_deg", "core_thickness_m", "core_density_kg_m3", "core", "zones"}
    core = wing_from_dict(EXAMPLE)[0].skin.core
    assert set(type(core).model_fields) == {"name", "modulus_Pa", "shear_modulus_Pa", "shear_strength_Pa"}


def test_the_example_and_the_element_size_are_the_engines_and_the_models():
    assert HELD_EXAMPLE == {k: v for k, v in EXAMPLE.items() if k not in ("title", "source")}
    source = (Path(__file__).parents[2] / "fea/src/anisotropy_fea/wing_check.py").read_text(encoding="utf-8")
    assert f"ELEMENT_SIZE_MM = {wing_run_lists.ELEMENT_SIZE_MM}" in source
