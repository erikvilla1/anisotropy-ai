"""One change to a repair and one quantity swept (ADR-0136): the repair file a change writes, set against one edited by hand
here; a preview and a sweep's rows against the hand calculation called on those files directly; what is refused, in whose
words; the pick and the flat stretch against rows written out here; and the example's numbers the decision record quotes."""

import re
import copy
import dataclasses
import math
import tomllib
from pathlib import Path

import pytest
from pydantic import ValidationError

from anisotropy_engine.repair import at_ends, repair_ends, RepairChange, RepairError, RepairSweep, change_repair, pick_check, preview_change, repair_from_dict, repair_report, sweep_repair
from anisotropy_engine.repair.changes import shown, tidy
from anisotropy_engine.repair.sweeps import _flat_from, round_increment, round_values
from anisotropy_engine.units import INCH, LBF

ENGINE = Path(__file__).parents[1]
EXAMPLE = tomllib.loads((ENGINE / "examples" / "example-patch-repair.toml").read_text(encoding="utf-8"))
EXTERNAL = tomllib.loads((ENGINE / "examples" / "example-external-patch-repair.toml").read_text(encoding="utf-8"))


def worked(data: dict) -> dict:
    """The hand calculation of a repair file, called directly."""
    repair, load = repair_from_dict(data)
    return repair_report(repair, data["units"], load)


def edited(data: dict, table: str, key: str, value) -> dict:
    """A repair file edited by hand: one value of one table."""
    changed = copy.deepcopy(data)
    changed.setdefault(table, {})[key] = value
    return changed


def limit(data: dict) -> float:
    return worked(data)["lap"]["answer"]["elastic_limit_load"]


# ------------------------------------------------------------------------------------------------------------------- a change

def test_a_change_never_changes_the_repair_it_is_given():
    before = copy.deepcopy(EXAMPLE)
    change_repair(EXAMPLE, RepairChange(action="set", quantity="step_length", value=15))
    change_repair(EXAMPLE, RepairChange(action="add_steps", count=1))
    preview_change(EXAMPLE, RepairChange(action="regroup", count=2))
    assert EXAMPLE == before


@pytest.mark.parametrize("quantity, table, key, value", [
    ("step_length", "steps", "length", 15.0), ("bondline", "adhesive", "thickness", 0.15), ("load", "applied", "load", 120.0),
    ("damage", "damage", "diameter", 30.0), ("cover_overlap", "cover", "overlap", 20.0),
])
def test_a_value_set_writes_the_file_a_hand_edit_writes(quantity, table, key, value):
    assert change_repair(EXAMPLE, RepairChange(action="set", quantity=quantity, value=value)) == edited(EXAMPLE, table, key, value)


def test_a_value_in_another_unit_is_converted_into_the_files_unit():
    changed = change_repair(EXAMPLE, RepairChange(action="set", quantity="step_length", value=0.5, unit="in"))
    assert changed["steps"]["length"] == 12.7  # 0.5 in is 12.7 mm exactly, and the file says so without the conversion's last bits
    changed = change_repair(EXAMPLE, RepairChange(action="set", quantity="load", value=685, unit="lb/in"))
    assert changed["applied"]["load"] == pytest.approx(685 * LBF / INCH / 1e3, rel=1e-11)  # N/mm
    inches = {**copy.deepcopy(EXAMPLE), "units": "US"}  # the same table read in inches: only the conversion is looked at
    assert change_repair(inches, RepairChange(action="set", quantity="step_length", value=12.7, unit="mm"))["steps"]["length"] == 0.5
    assert tidy(0.1 + 0.2) == 0.3 and 0.1 + 0.2 != 0.3  # what tidy is for: the last bits of a conversion


def test_a_load_is_set_on_a_repair_that_states_none():
    bare = {key: value for key, value in copy.deepcopy(EXAMPLE).items() if key != "applied"}
    changed = change_repair(bare, RepairChange(action="set", quantity="load", value=80))
    assert changed["applied"] == {"load": 80} and "applied" not in bare
    assert "is set to 80 N/mm" in preview_change(bare, RepairChange(action="set", quantity="load", value=80))["words"]


def test_a_unit_of_the_wrong_kind_and_a_value_of_nothing_are_refused():
    with pytest.raises(RepairError, match="psi is not a length unit"):
        change_repair(EXAMPLE, RepairChange(action="set", quantity="step_length", value=5, unit="psi"))
    with pytest.raises(RepairError, match="unknown unit 'furlong'"):
        change_repair(EXAMPLE, RepairChange(action="set", quantity="step_length", value=5, unit="furlong"))
    with pytest.raises(RepairError, match="must be more than zero"):
        change_repair(EXAMPLE, RepairChange(action="set", quantity="bondline", value=0))
    with pytest.raises(RepairError, match="belongs to a patch bonded on top"):
        change_repair(EXAMPLE, RepairChange(action="set", quantity="patch_overlap", value=3))
    with pytest.raises(RepairError, match="no cover plies: a patch bonded on top has none"):
        change_repair(EXTERNAL, RepairChange(action="set", quantity="cover_overlap", value=3))


def test_a_change_states_one_thing():
    for wrong in (dict(action="set", quantity="load"), dict(action="set", value=3.0), dict(action="set", quantity="load", value=1.0, count=2),
                  dict(action="add_steps"), dict(action="add_steps", count=0), dict(action="add_steps", count=1, value=2.0),
                  dict(action="remove_steps", count=1, angles=(0,)), dict(action="add_steps", count=1, angles=(200,)),
                  dict(action="set", quantity="width", value=3.0), dict(action="set", quantity="load", value=float("nan"))):
        with pytest.raises(ValidationError):
            RepairChange(**wrong)


def test_steps_of_a_flush_repair_that_takes_the_angles_removed():
    more = change_repair(EXAMPLE, RepairChange(action="add_steps", count=1))
    assert more == edited(EXAMPLE, "steps", "count", 5) and "patch" not in more
    assert worked(more)["patch_layup"] == [90, 90, -45, 0, 45]  # the fifth ply from the top face is the second 90
    assert change_repair(EXAMPLE, RepairChange(action="remove_steps", count=1)) == edited(EXAMPLE, "steps", "count", 3)
    assert change_repair(EXAMPLE, RepairChange(action="set_steps", count=2)) == edited(EXAMPLE, "steps", "count", 2)
    with pytest.raises(RepairError, match="takes the angles of the plies its steps remove"):
        change_repair(EXAMPLE, RepairChange(action="add_steps", count=1, angles=(0,)))
    with pytest.raises(RepairError, match="at least one must stay"):
        change_repair(EXAMPLE, RepairChange(action="remove_steps", count=4))
    with pytest.raises(RepairError, match="remove 9 plies, and the laminate has 8"):  # the reader's words, not this module's
        preview_change(EXAMPLE, RepairChange(action="add_steps", count=5))


def test_steps_of_a_flush_patch_with_its_own_plies_need_their_angles_and_go_deepest():
    own = edited(EXAMPLE, "patch", "layup", [0, 0, 0, 0])
    with pytest.raises(RepairError, match="One new step needs the angle of its ply"):
        change_repair(own, RepairChange(action="add_steps", count=1))
    more = change_repair(own, RepairChange(action="add_steps", count=1, angles=(45,)))
    assert more["patch"]["layup"] == [45, 0, 0, 0, 0] and more["steps"]["count"] == 5  # deepest ply first
    assert worked(more)["patch_layup"] == [45, 0, 0, 0, 0]
    fewer = change_repair(edited(EXAMPLE, "patch", "layup", [90, 30, 0, 45]), RepairChange(action="remove_steps", count=2))
    assert fewer["patch"]["layup"] == [0, 45] and fewer["steps"]["count"] == 2  # the two deepest go


def test_steps_of_a_patch_bonded_on_top_need_their_angles_and_go_on_top():
    assert EXTERNAL["steps"] == {"count": 3, "length": 12.5, "plies": 2}
    with pytest.raises(RepairError, match="One new step needs the angles of 2 plies"):
        change_repair(EXTERNAL, RepairChange(action="add_steps", count=1))
    with pytest.raises(RepairError, match="needs the angles of 2 plies"):
        change_repair(EXTERNAL, RepairChange(action="add_steps", count=1, angles=(0,)))
    more = change_repair(EXTERNAL, RepairChange(action="add_steps", count=1, angles=(0, 90)))
    assert more["patch"]["layup"] == [*EXTERNAL["patch"]["layup"], 0, 90] and more["steps"]["count"] == 4
    fewer = change_repair(EXTERNAL, RepairChange(action="remove_steps", count=1))
    assert fewer["patch"]["layup"] == EXTERNAL["patch"]["layup"][:4] and fewer["steps"]["count"] == 2
    preview = preview_change(EXTERNAL, RepairChange(action="add_steps", count=1, angles=(0, 0)))
    assert preview["words"] == "Four steps in place of three: the patch has eight plies, the new plies [0/0] its shortest, on top."
    assert preview["after"]["patch_plies"] == 8 and preview["after"]["patch_diameter"] == pytest.approx(preview["before"]["patch_diameter"] + 2 * 12.5)


def test_the_same_plies_regrouped():
    two = change_repair(EXAMPLE, RepairChange(action="regroup", count=2))
    assert two["steps"] == {"count": 2, "length": 12.5, "plies": 2}
    assert change_repair(two, RepairChange(action="regroup", count=1))["steps"] == {"count": 4, "length": 12.5, "plies": 1}
    assert change_repair(EXTERNAL, RepairChange(action="regroup", count=3))["steps"] == {"count": 2, "length": 12.5, "plies": 3}
    with pytest.raises(RepairError, match="4 plies cannot be grouped in steps of 3: steps of 1, 2, 4 divide them"):
        change_repair(EXAMPLE, RepairChange(action="regroup", count=3))
    preview = preview_change(EXAMPLE, RepairChange(action="regroup", count=2))
    assert preview["words"] == "The same four plies in two steps of two plies each, in place of four steps of one ply."
    assert preview["after"]["plies_removed"] == preview["before"]["plies_removed"] == 4


def test_a_preview_is_the_hand_calculation_of_both_files():
    preview = preview_change(EXAMPLE, RepairChange(action="set", quantity="step_length", value=15))
    before, after = worked(EXAMPLE), worked(edited(EXAMPLE, "steps", "length", 15.0))
    assert preview["repair"] == edited(EXAMPLE, "steps", "length", 15.0)
    for summary, report in ((preview["before"], before), (preview["after"], after)):
        answer = report["lap"]["answer"]
        assert summary["elastic_limit_load"] == answer["elastic_limit_load"]
        assert summary["peak_shear"]["value"] == abs(answer["peak_shear"]["value"])
        assert summary["peak_shear"]["name"] == report["lap"]["steps"][answer["peak_shear"]["step"] - 1]["name"]
        assert summary["repair_diameter"] == report["sizes"]["repair_diameter"] and summary["load"] == 100.0
    assert preview["words"] == "The step length goes from 12.5 mm to 15 mm."
    assert preview["units"] == after["units"] and preview["change"]["quantity"] == "step_length"
    assert preview["after"]["repair_diameter"] == pytest.approx(preview["before"]["repair_diameter"] + 2 * 3 * 2.5)  # three ledges, each 2.5 mm longer, both sides


def test_a_preview_says_the_unit_as_written_and_refuses_in_the_readers_words():
    assert preview_change(EXAMPLE, RepairChange(action="set", quantity="step_length", value=0.5, unit="in"))["words"] == \
        "The step length goes from 12.5 mm to 12.7 mm (0.5 in as written)."
    with pytest.raises(RepairError, match="must be thinner than the plies of one step"):
        preview_change(EXAMPLE, RepairChange(action="set", quantity="bondline", value=0.2))
    words = preview_change(EXAMPLE, RepairChange(action="add_steps", count=1))["words"]
    assert words == ("Five steps in place of four: the cut goes five plies deep, and three plies of the laminate's eight are left under the patch; "
                     "the patch takes the angles of the plies removed.")
    through = preview_change(EXAMPLE, RepairChange(action="set_steps", count=6))["words"]
    assert "six plies deep, and two plies of the laminate's eight are left" in through


def test_the_model_is_linear_in_the_load():
    """Not the engine's own number set against itself: a linear model's stress grows with the load and its limit load does not move."""
    preview = preview_change(EXAMPLE, RepairChange(action="set", quantity="load", value=150))
    assert preview["after"]["peak_shear"]["value"] == pytest.approx(1.5 * preview["before"]["peak_shear"]["value"], rel=1e-12)
    assert preview["after"]["elastic_limit_load"] == pytest.approx(preview["before"]["elastic_limit_load"], rel=1e-12)
    assert preview["before"]["elastic_limit_load"] == pytest.approx(100 * 30 / preview["before"]["peak_shear"]["value"], rel=1e-12)  # load x strength / peak


# -------------------------------------------------------------------------------------------------------------------- a sweep

def test_round_increments_and_values():
    assert round_increment(22.5) == 1.0 and round_increment(0.18) == 0.01 and round_increment(26.0) == 2.0 and round_increment(240.0) == 10.0
    assert round_increment(0.9) == 0.05 and round_increment(55.0) == 2.5
    assert round_values(2.5, 25.0) == [float(n) for n in range(3, 26)]
    assert round_values(0.02, 0.2) == [round(0.01 * n, 2) for n in range(2, 21)]
    assert round_values(4.0, 30.0) == [float(n) for n in range(4, 31, 2)]
    for span in (0.0137, 0.9, 7.0, 22.5, 480.0, 12345.0):
        assert span / round_increment(span) <= 24 * (1 + 1e-9) and span / round_increment(span) > 9.5


def test_a_sweeps_rows_are_the_hand_calculation_at_each_value():
    sweep = sweep_repair(EXAMPLE, RepairSweep(quantity="step_length", start=2, end=20))
    values = [row["value"] for row in sweep["rows"]]
    assert values == [2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 12.5, 13.0, 14.0, 15.0, 16.0, 17.0, 18.0, 19.0, 20.0]
    assert [row["value"] for row in sweep["rows"] if row["current"]] == [12.5]
    for row in sweep["rows"]:
        report = worked(edited(EXAMPLE, "steps", "length", row["value"]))
        assert row["refused"] is None and row["elastic"] is None
        assert row["elastic_limit_load"] == report["lap"]["answer"]["elastic_limit_load"]
        assert row["peak_shear"]["value"] == abs(report["lap"]["answer"]["peak_shear"]["value"])
        assert row["repair_diameter"] == report["sizes"]["repair_diameter"]
    assert sweep["pick"] is None and sweep["picked"] is None and sweep["target"] is None and sweep["load"] == 100.0
    assert sweep["quantity"] == {"name": "step_length", "words": "the step length", "unit": "mm"}


def test_the_examples_limit_load_goes_flat_in_the_step_length():
    """The numbers ADR-0136 quotes, by the hand calculation called directly on files edited here. Since ADR-0164 the example's IM7/8552 is
    NCAMP's normalized means, so each is a little lower than the record quotes (238.6 N/mm there, 237.1 here); the shape is the same."""
    at = {length: limit(edited(EXAMPLE, "steps", "length", length)) for length in (0.5, 2.0, 4.0, 8.0, 10.0, 20.0)}
    assert [shown(at[length]) for length in (0.5, 2.0, 4.0, 8.0, 10.0, 20.0)] == ["171.2", "215.6", "232.2", "236.8", "237", "237.1"]
    assert all(shown(limit(edited(EXTERNAL, "steps", "length", length))) == "140.7" for length in (5.0, 12.5, 25.0))
    assert shown(limit(edited(EXTERNAL, "steps", "length", 2.0))) == "140.6"
    grouped = [limit({**copy.deepcopy(EXAMPLE), "steps": {"count": 4 // plies, "length": 12.5, "plies": plies}}) for plies in (4, 2, 1)]
    assert [shown(value) for value in grouped] == ["142.9", "177.6", "237.1"]
    assert shown(limit(edited(EXAMPLE, "adhesive", "thickness", 0.15))) == "290.3"
    sweep = sweep_repair(EXAMPLE, RepairSweep(quantity="step_length"))
    assert sweep["flat_from"]["value"] == 6.0 and not sweep["flat_from"]["every_row"]
    assert sweep["words"][-1] == "From 6 mm up the elastic limit load stays within 1 % of 237.1 N/mm: past it, the step length no longer changes it."
    assert sweep["answer"] == sweep["words"][-1:], "with no load named, where the curve goes flat is the sweep's answer"
    assert sweep_repair(EXAMPLE, RepairSweep(quantity="bondline"))["answer"] == []
    assert sweep_repair(EXTERNAL, RepairSweep(quantity="step_length"))["flat_from"] == {"value": 3.0, "elastic_limit_load": pytest.approx(140.6621, abs=1e-3), "every_row": True}
    assert sweep_repair(EXAMPLE, RepairSweep(quantity="bondline"))["flat_from"] is None  # still rising at the end of its range


def test_the_pick_is_the_smallest_repair_whose_adhesive_is_still_elastic():
    sweep = sweep_repair(EXAMPLE, RepairSweep(quantity="step_length", load=230))
    rows = sweep["rows"]
    assert sweep["target"] == 230 and rows[sweep["pick"]]["value"] == 4.0
    assert [row["value"] for row in rows if row["elastic"] is False] == [3.0] and rows[-1]["refused"] and rows[-1]["elastic"] is None
    assert all(row["elastic"] == (row["elastic_limit_load"] >= 230) for row in rows if row["refused"] is None)
    assert sweep["picked"] == edited(EXAMPLE, "steps", "length", 4.0)
    assert rows[sweep["pick"]]["repair_diameter"] == min(row["repair_diameter"] for row in rows if row["elastic"])
    assert ("The smallest of these whose adhesive is still elastic at 230 N/mm: a step length of 4 mm, the repair 74 mm across. "
            "Its adhesive reaches its elastic limit at 232.2 N/mm.") in sweep["words"]
    assert "1 of them could not be worked. At 25 mm: The repair is 200 mm across" in sweep["words"][1]
    # the answer is the pick's sentence alone; the basis, the value not worked and the flat stretch stay in the words under it
    assert sweep["answer"] == [sweep["words"][2]] and sweep["answer"][0].startswith("The smallest of these") and len(sweep["words"]) == 4


def test_a_load_nothing_reaches_names_the_most_and_no_pick():
    sweep = sweep_repair(EXAMPLE, RepairSweep(quantity="step_length", load=300))
    assert sweep["pick"] is None and sweep["picked"] is None and not any(row["elastic"] for row in sweep["rows"])
    assert sweep["words"][2].startswith("None of these keeps the adhesive elastic at 300 N/mm. The most is 237.1 N/mm")
    assert sweep["answer"] == [sweep["words"][2]]
    assert sweep["most"]["elastic_limit_load"] == max(row["elastic_limit_load"] for row in sweep["rows"] if row["refused"] is None)


def test_a_load_in_its_own_unit_and_a_range_in_its_own():
    sweep = sweep_repair(EXAMPLE, RepairSweep(quantity="step_length", start=0.1, end=1, unit="in", load=1300, load_unit="lb/in"))
    assert sweep["target"] == pytest.approx(1300 * LBF / INCH / 1e3, rel=1e-11) and sweep["rows"][0]["value"] == 2.54 and sweep["rows"][-1]["value"] == 25.4
    assert sweep["rows"][sweep["pick"]]["value"] == 4.0  # 227.7 N/mm asked; 3 mm gives 226.9, 4 mm 232.2


def test_a_pick_at_the_start_of_the_range_says_a_smaller_value_was_not_tried():
    sweep = sweep_repair(EXTERNAL, RepairSweep(quantity="step_length", load=140))
    assert sweep["pick"] == 0 and "It is the first value of the range: a smaller one was not tried." in sweep["words"]
    assert len(sweep["answer"]) == 2 and sweep["answer"][1] == "It is the first value of the range: a smaller one was not tried."
    assert "over this whole range, the step length no longer changes it" in sweep["words"][-1]


def test_a_quantity_that_leaves_the_size_picks_the_nearest_to_the_repair_as_it_stands():
    sweep = sweep_repair(EXAMPLE, RepairSweep(quantity="bondline", load=260))
    assert sweep["rows"][sweep["pick"]]["value"] == 0.13  # thicker than it stands, and the thinnest that is (0.12 mm gives 259.7)
    assert sweep["words"][2].startswith("The nearest of these to the repair as it stands whose adhesive is still elastic at 260 N/mm: a bondline of 0.13 mm.")
    assert [row["value"] for row in sweep["rows"] if row["refused"]] == [0.19, 0.2]  # thicker than a ply: the reader refuses them
    already = sweep_repair(EXAMPLE, RepairSweep(quantity="bondline", load=200))
    assert already["rows"][already["pick"]]["current"]  # elastic at 200 N/mm as it stands: the pick is the repair itself


def test_the_number_of_steps_is_swept_over_every_grouping_of_the_same_plies():
    sweep = sweep_repair(EXAMPLE, RepairSweep(quantity="steps", load=170))
    assert [(row["value"], row["plies_per_step"], row["current"]) for row in sweep["rows"]] == [(1, 4, False), (2, 2, False), (4, 1, True)]
    assert sweep["rows"][sweep["pick"]]["value"] == 2 and sweep["picked"]["steps"] == {"count": 2, "length": 12.5, "plies": 2}
    assert sweep["words"][0] == "The same 4 plies grouped in 1, 2 and 4 steps, each worked by hand under 100 N/mm."
    assert "2 steps of 2 plies, the repair 75 mm across" in sweep["words"][1] and sweep["flat_from"] is None
    for row in sweep["rows"]:
        assert row["elastic_limit_load"] == limit({**copy.deepcopy(EXAMPLE), "steps": {"count": row["value"], "length": 12.5, "plies": row["plies_per_step"]}})
    assert [row["value"] for row in sweep_repair(EXTERNAL, RepairSweep(quantity="steps"))["rows"]] == [1, 2, 3, 6]


def test_values_an_engineer_lists_are_worked_as_listed_beside_the_repair_as_it_stands():
    sweep = sweep_repair(EXAMPLE, RepairSweep(quantity="step_length", values=(15, 8, 1), unit="mm"))
    assert [row["value"] for row in sweep["rows"]] == [1, 8, 12.5, 15] and [row["current"] for row in sweep["rows"]] == [False, False, True, False]
    for row in sweep["rows"]:
        assert row["elastic_limit_load"] == worked(edited(EXAMPLE, "steps", "length", row["value"]))["lap"]["answer"]["elastic_limit_load"]
    assert sweep["words"][0] == "The step length at 1, 8, 12.5 and 15 mm, each worked by hand under 100 N/mm."
    inches = sweep_repair(EXAMPLE, RepairSweep(quantity="step_length", values=(0.5, 1), unit="in"))
    assert [row["value"] for row in inches["rows"]] == [12.5, 12.7, 25.4]


def test_what_a_sweep_refuses():
    bare = {key: value for key, value in copy.deepcopy(EXAMPLE).items() if key != "applied"}
    no_strength = copy.deepcopy(EXAMPLE)
    del no_strength["adhesive"]["shear_strength"]
    with pytest.raises(RepairError, match="A sweep needs a load per unit width.*or the adhesive's shear strength"):
        sweep_repair({key: value for key, value in no_strength.items() if key != "applied"}, RepairSweep(quantity="step_length"))
    unloaded = sweep_repair(bare, RepairSweep(quantity="step_length", values=(8, 20)))  # with no load: its elastic limit load alone (amendment 11)
    loaded = sweep_repair(EXAMPLE, RepairSweep(quantity="step_length", values=(8, 20)))
    assert unloaded["load"] is None and [row["peak_shear"] for row in unloaded["rows"]] == [None] * 3
    assert [row["elastic_limit_load"] for row in unloaded["rows"]] == pytest.approx([row["elastic_limit_load"] for row in loaded["rows"]], rel=1e-9)
    with pytest.raises(RepairError, match="needs the adhesive's shear strength"):
        sweep_repair(no_strength, RepairSweep(quantity="step_length", load=200))
    assert sweep_repair(no_strength, RepairSweep(quantity="step_length"))["rows"][0]["elastic_limit_load"] is None  # a table without limit loads
    with pytest.raises(RepairError, match="a flush patch fills its cut"):
        sweep_repair(EXAMPLE, RepairSweep(quantity="patch_overlap"))
    with pytest.raises(RepairError, match="it has no cover plies"):
        sweep_repair(EXTERNAL, RepairSweep(quantity="cover_overlap"))
    with pytest.raises(RepairError, match="No value of the range could be worked"):
        sweep_repair(EXAMPLE, RepairSweep(quantity="bondline", start=0.5, end=1))
    for wrong in (dict(quantity="step_length", start=5), dict(quantity="step_length", start=9, end=3), dict(quantity="steps", start=1, end=4),
                  dict(quantity="step_length", unit="mm"), dict(quantity="step_length", start=3, end=9, values=(4,)), dict(quantity="steps", values=(2,)),
                  dict(quantity="step_length", values=()), dict(quantity="step_length", values=(0,)), dict(quantity="step_length", load_unit="N/mm"), dict(quantity="load"),
                  dict(quantity="step_length", load=0), dict(quantity="step_length", start=-1, end=3)):
        with pytest.raises(ValidationError):
            RepairSweep(**wrong)


def test_where_the_limit_load_goes_flat_on_rows_written_out_here():
    def rows(limits, values=None):
        values = values or list(range(1, len(limits) + 1))
        return [{"value": float(v), "refused": None, "elastic_limit_load": load} for v, load in zip(values, limits)]

    assert _flat_from(rows([50, 80, 95, 99.5, 100, 100])) == {"value": 4.0, "elastic_limit_load": 100, "every_row": False}
    assert _flat_from(rows([99.2, 99.9, 100, 100])) == {"value": 1.0, "elastic_limit_load": 100, "every_row": True}
    assert _flat_from(rows([10, 20, 30, 40, 50])) is None  # rising to the end
    assert _flat_from(rows([10, 50, 90, 99.5, 100], [1, 2, 3, 9.9, 10])) is None  # near only because the last two values are close
    assert _flat_from(rows([100, 100])) is None  # too few rows to say
    mixed = rows([50, 99.5, 100]) + [{"value": 4.0, "refused": "does not fit", "elastic_limit_load": None}]
    assert _flat_from(mixed) == {"value": 2.0, "elastic_limit_load": 100, "every_row": False}
    assert _flat_from(rows([50, 98.9, 100])) is None  # 1.1 % off: not within 1 %


def test_numbers_in_a_sentence_have_four_figures_and_no_exponent():
    assert [shown(value) for value in (238.53884, 12.5766, 0.12, 74.0, 12345.6, 0.000123456, -3.14159, 0)] == \
        ["238.5", "12.58", "0.12", "74", "12,350", "0.0001235", "−3.142", "0"]
    assert math.isclose(float(shown(1 / 3)), 1 / 3, rel_tol=1e-3)


# ---- the pick held to a solved slice: the slice's report is the fea package's, written out here in what the check reads

def solved_slice(**changes) -> dict:
    report = {"units": {"length": "mm", "stress": "MPa", "force": "N/mm"}, "load": 100.0, "elastic_limit_load": 260.8, "peel_limit_load": None,
              "bond": {"peak_shear": {"value": -11.5, "r": 37.3, "part": "Adhesive on the ledge of step 2"}, "peak_peel": {"value": 4.112, "r": 62.4, "part": "Adhesive under the cover plies"}},
              "first": {"what": "adhesive", "load": 260.8}, "first_ply": {"name": "Laminate ply 6 (-45°)", "load": 466.1, "kind": "parent"}}
    return report | changes


def test_a_pick_is_held_by_its_slice_when_what_comes_first_there_is_at_or_above_the_load_named():
    held = pick_check(230.0, solved_slice())
    assert held["state"] == "solved" and held["holds"] is True and held["first"] == {"what": "adhesive", "load": 260.8}
    assert held["peak_shear"]["value"] == -11.5 and held["first_ply"] == {"name": "Laminate ply 6 (-45°)", "load": 466.1}
    assert held["words"] == ["The pick solved as a slice under 100 N/mm: largest bondline shear 11.5 MPa, largest peel stress 4.112 MPa.",
                             "As the load grows, the adhesive reaches its elastic limit in shear first, at 260.8 N/mm.",
                             "That is at or above the 230 N/mm named: the slice holds the pick."]
    assert held["close"] is False
    below = pick_check(270.0, solved_slice())
    assert below["holds"] is False and below["close"] is False and below["words"][-1] == "That is below the 270 N/mm named: the slice does not hold the pick."


def test_a_first_limit_within_what_a_finer_mesh_may_move_it_is_neither_held_nor_not():
    # ADR-0132's own mark: a finer mesh moves a slice's largest stresses by 2 % at most. 260.8 is within 2 % of 256 to 266.
    for target in (256.0, 260.8, 261.0, 266.0):
        near = pick_check(target, solved_slice())
        assert near["holds"] is None and near["close"] is True and near["state"] == "solved", target
        assert near["words"][-1] == (f"That is within 2 % of the {target:g} N/mm named, as far as a finer mesh may move a slice's number: "
                                     "too close to say whether the slice holds the pick."), target
    assert pick_check(255.0, solved_slice())["holds"] is True and pick_check(267.0, solved_slice())["holds"] is False


def test_what_the_hand_calculation_does_not_hold_can_come_first_in_the_slice():
    peel = pick_check(230.0, solved_slice(peel_limit_load=180.0, first={"what": "peel", "load": 180.0}))
    assert peel["holds"] is False and peel["peel_limit_load"] == 180.0
    assert peel["words"][1] == "As the load grows, the bondline's peel stress reaches the peel strength first, at 180 N/mm."
    ply = pick_check(230.0, solved_slice(first={"what": "ply", "load": 150.0}))
    assert ply["words"][1] == "As the load grows, a ply reaches a strength (Laminate ply 6 (-45°)) first, at 150 N/mm."
    none = pick_check(230.0, solved_slice(first=None, first_ply=None, elastic_limit_load=None))
    assert none["holds"] is None and none["first_ply"] is None and "not checked" in none["words"][-1]
    for words in (peel["words"], ply["words"], none["words"]):
        assert not re.search(r"strength of the repair|repair's strength|carr|margin|design", " ".join(words))


def test_the_same_plies_cut_in_a_number_of_steps_and_what_a_sweep_says_it_is_not():
    two = change_repair(EXAMPLE, RepairChange(action="regroup_steps", count=2))
    assert two == change_repair(EXAMPLE, RepairChange(action="regroup", count=2)) and two["steps"]["count"] == 2 and two["steps"]["plies"] == 2
    assert change_repair(EXTERNAL, RepairChange(action="regroup_steps", count=3))["steps"] == {"count": 3, "length": 12.5, "plies": 2}
    assert preview_change(EXAMPLE, RepairChange(action="regroup_steps", count=1))["words"] == "The same four plies in one step of four plies each, in place of four steps of one ply."
    with pytest.raises(RepairError, match="4 plies cannot be cut in 3 equal steps: 1, 2, 4 steps divide them"):
        change_repair(EXAMPLE, RepairChange(action="regroup_steps", count=3))
    with pytest.raises(ValidationError):
        RepairChange(action="regroup_steps", count=2, angles=(0,))
    not_a_strength = "Not the repair's strength: the adhesive yields before it fails, and the hand calculation has no peel stress."
    step_rule = "A short step that keeps the adhesive elastic in this model is not a rule for choosing a step length."
    assert sweep_repair(EXAMPLE, RepairSweep(quantity="step_length", load=230))["cautions"] == [not_a_strength, step_rule]
    assert sweep_repair(EXAMPLE, RepairSweep(quantity="bondline", load=230))["cautions"] == [not_a_strength]
    assert sweep_repair(EXAMPLE, RepairSweep(quantity="steps"))["cautions"] == [not_a_strength]
    no_strength = copy.deepcopy(EXAMPLE)
    no_strength["adhesive"].pop("shear_strength")
    assert sweep_repair(no_strength, RepairSweep(quantity="step_length"))["cautions"] == [], "with no limit load there is nothing to mistake for a strength"


def test_a_unit_of_the_wrong_kind_is_refused_in_words_that_name_the_kind():
    with pytest.raises(RepairError, match="mm is not a unit of load per unit width; one of N/m, N/mm"):
        change_repair(EXAMPLE, RepairChange(action="set", quantity="load", value=5, unit="mm"))
    with pytest.raises(RepairError, match="unknown unit 'tons' for a load per unit width; one of"):
        change_repair(EXAMPLE, RepairChange(action="set", quantity="load", value=5, unit="tons"))
    with pytest.raises(RepairError, match="unknown unit 'ft' for length; one of m, cm, mm, in"):
        change_repair(EXAMPLE, RepairChange(action="set", quantity="step_length", value=1, unit="ft"))


def test_a_number_in_a_sentence_is_printed_as_the_page_prints_it():
    # lib/wing.ts `shown`: four significant figures, thousands apart by a comma; the page and the engine's sentences then agree
    assert [shown(v) for v in (1657.4, 12345.6, 3089.0, 238.539, 0.1, 12.7, -4.11249, 1234567.0)] == \
        ["1,657", "12,350", "3,089", "238.5", "0.1", "12.7", "−4.112", "1,235,000"]


def test_the_place_of_the_largest_shear_is_named_one_way_over_a_sweep():
    # the peak sits where two ledges meet: the inner end of one is the outer end of the next, and a row must not name it now one way, now the other
    for quantity in ("step_length", "cover_overlap", "bondline"):
        rows = [row for row in sweep_repair(EXAMPLE, RepairSweep(quantity=quantity))["rows"] if row["refused"] is None]
        places = {(row["peak_shear"]["name"], row["peak_shear"]["end"]) for row in rows if row["value"] >= 6 or quantity != "step_length"}
        assert places == {("Ledge of step 1", "end")}, (quantity, places)
    before, after = (preview_change(EXAMPLE, RepairChange(action="set", quantity="step_length", value=0.5, unit="in"))[key]["peak_shear"] for key in ("before", "after"))
    assert (before["name"], before["end"]) == (after["name"], after["end"]) == ("Ledge of step 1", "end")


def test_steps_of_their_own_lengths_take_one_length_set_and_no_change_in_their_number():
    count = EXAMPLE["steps"]["count"]
    own = edited(EXAMPLE, "steps", "length", [EXAMPLE["steps"]["length"] + k for k in range(count - 1)])
    assert worked(own)["lap"]["answer"]["elastic_limit_load"] > 0  # a list of ledges is a repair the hand calculation works (ADR-0131 amendment 3)
    assert change_repair(own, RepairChange(action="set", quantity="step_length", value=15))["steps"]["length"] == 15  # one length for every step
    for change in (RepairChange(action="add_steps", count=1), RepairChange(action="remove_steps", count=1), RepairChange(action="set_steps", count=2),
                   RepairChange(action="regroup", count=1)):
        with pytest.raises(RepairError, match="The steps have lengths of their own, one for each ledge"):
            change_repair(own, change)
    for sweep in (RepairSweep(quantity="step_length"), RepairSweep(quantity="steps")):
        with pytest.raises(RepairError, match="The steps have lengths of their own, one for each ledge"):
            sweep_repair(own, sweep)
    assert sweep_repair(own, RepairSweep(quantity="bondline"))["rows"]  # the rest is swept as before


# ----------------------------------------------------------------------------------------- a repair described (ADR-0136 amendment 2)

from anisotropy_engine.repair.changes import STATED_PATHS, Stated, in_units  # noqa: E402
from anisotropy_engine.repair.repair_file import DELAMINATION_LAW, EVERY_ENERGY, SHEAR_LAW, STRENGTHS, THROUGH, TYPED_MATERIAL  # noqa: E402
from anisotropy_engine.units import PSI  # noqa: E402


def said(path: str, value=None, unit=None, text=None) -> Stated:
    return Stated(path=path, value=value, unit=unit, text=text)


def described(*stated: Stated, data: dict = EXAMPLE) -> dict:
    return change_repair(data, RepairChange(action="describe", stated=stated))


def test_a_typed_isotropic_laminate_its_plies_a_patch_and_an_adhesive_are_the_file_written_by_hand():
    out = described(said("parent.name", text="glass-epoxy"), said("parent.E", 20.0, "GPa"), said("parent.nu", 0.25),
                    said("parent.ply_thickness", 0.2, "mm"), said("parent.plies", 6),
                    said("patch.E", 70.0, "GPa"), said("patch.nu", 0.33), said("patch.isotropic", text="in every direction"),
                    said("patch.ply_thickness", 0.2, "mm"), said("steps.count", 3), said("steps.length", 10.0, "mm"),
                    said("steps.length", 12.0, "mm"), said("adhesive.shear_modulus", 700.0, "MPa"), said("adhesive.thickness", 0.15, "mm"),
                    said("adhesive.shear_strength", 30.0, "MPa"))
    g = tidy(20000.0 / 2.5)
    assert out["parent"] == {"layup": [0.0] * 6, "E1": 20000.0, "E2": 20000.0, "G12": g, "nu12": 0.25, "ply_thickness": 0.2, "name": "glass-epoxy"}
    shear = tidy(70000.0 / 2.66)
    assert out["patch"] == {"E1": 70000.0, "E2": 70000.0, "G12": shear, "nu12": 0.33, "E3": 70000.0, "G13": shear, "G23": shear, "nu13": 0.33,
                            "nu23": 0.33, "ply_thickness": 0.2, "name": "The patch ply as described"}
    assert out["steps"] == {"count": 3, "length": [10.0, 12.0]}
    assert out["adhesive"] == {"shear_modulus": 700.0, "thickness": 0.15, "shear_strength": 30.0}, "a new adhesive: the old one's values go"
    for table in ("damage", "panel", "applied"):
        assert out[table] == EXAMPLE[table], "what the description leaves out is kept"
    assert out["cover"]["layup"] == EXAMPLE["cover"]["layup"] and "E1" not in out["cover"], "the cover keeps the patch's material"
    by_hand = {**copy.deepcopy(EXAMPLE), "parent": out["parent"], "patch": out["patch"], "steps": out["steps"], "adhesive": out["adhesive"]}
    assert worked(out) == worked(by_hand)
    words = preview_change(EXAMPLE, RepairChange(action="describe", stated=(said("parent.E", 20.0, "GPa"), said("parent.nu", 0.25),
                                                                            said("parent.ply_thickness", 0.2, "mm"), said("parent.plies", 8))))["words"]
    assert words == ("The laminate: a typed ply, isotropic in its plane: E 20 GPa (20,000 MPa), ν 0.25, G12 8,000 MPa worked as "
                     "E / 2 (1 + ν), 0.2 mm thick; eight plies at 0°, an isotropic ply's angle changing nothing. Not used, as given for the material before: the laminate, nu23 0.45, "
                     "fibre tension energy 80 N/mm, fibre compression energy 80 N/mm, matrix tension energy 0.3 N/mm, matrix shear energy 0.8 N/mm."), "a value written in another unit first"
    words = preview_change(EXAMPLE, RepairChange(action="describe", stated=(said("adhesive.shear_strength", 4500.0, "psi"),
                                                                            said("adhesive.thickness", 0.12, "mm"), said("damage.diameter", 1.0, "in"))))["words"]
    assert words == ("The deepest cut 1 in (25.4 mm). The adhesive: shear modulus 1,000 MPa, bondline 0.12 mm, shear strength 4,500 psi (31.03 MPa), "
                     "Poisson's ratio 0.35, peel strength 40 MPa."), "a value in the file's unit once"
    with pytest.raises(RepairError, match=re.escape("[patch] is missing: ply_thickness")):
        repair_from_dict(described(said("patch.E", 70.0, "GPa"), said("patch.nu", 0.33)))  # nothing filled in: the reader names the ply thickness


def test_units_stated_convert_every_value_kept_so_the_repair_and_its_answer_stay_the_same():
    us = in_units(EXAMPLE, "US")
    assert us["units"] == "US" and us["damage"]["diameter"] == tidy(25.0 / 25.4) and us["adhesive"]["shear_modulus"] == tidy(1000e6 / (1e3 * PSI))
    assert us["adhesive"]["poisson"] == EXAMPLE["adhesive"]["poisson"] and us["parent"]["layup"] == EXAMPLE["parent"]["layup"]
    assert math.isclose(limit(us) * LBF / INCH, limit(EXAMPLE) * 1e3, rel_tol=1e-9), "the same repair, its limit in lb/in"
    out = described(said("units", text="US"), said("cover.overlap", 0.5, "in"))
    assert out["cover"]["overlap"] == 0.5 and out["steps"]["length"] == tidy(12.5 / 25.4)
    assert described(said("units", text="US"), said("cover.overlap", 12.5, "mm"))["cover"]["overlap"] == tidy(12.5 / 25.4)


def every_value_stated() -> dict:
    """A made-up repair that states every number a repair file can hold, in mm-MPa, each unlike the others of its kind."""
    ply = {"E1": 140000.0, "E2": 9500.0, "G12": 5100.0, "nu12": 0.31, "ply_thickness": 0.19, "E3": 9400.0, "G13": 5000.0, "G23": 3300.0,
           "nu13": 0.32, "nu23": 0.44, "F1t": 2100.0, "F1c": 1300.0, "F2t": 61.0, "F2c": 210.0, "F6": 93.0, "matrix_shear_energy": 0.81,
           "shear_yield": 41.0, "shear_hardening": 710.0, "shear_hardening_power": 0.42, "shear_damage_onset": 52.0, "shear_damage_rate": 0.21,
           "shear_damage_most": 0.83}
    tape = {**ply, "fibre_tension_energy": 82.0, "fibre_compression_energy": 79.0, "matrix_tension_energy": 0.24}
    cloth = {**ply, "weave": "woven", "fibre_tension_energy": 45.0, "fibre_compression_energy": 41.0, "weft_tension_energy": 43.0, "weft_compression_energy": 39.0}
    return {
        "units": "mm-MPa", "damage": {"diameter": 26.0}, "steps": {"count": 4, "length": [11.0, 12.0, 13.0]},
        "parent": {**tape, "name": "A tape", "layup": [45.0, 0.0, 90.0, 0.0, 90.0, 0.0, 45.0]}, "patch": {**cloth, "name": "A cloth", "shape": "strip"},
        "cover": {**tape, "name": "Another tape", "layup": [0.0], "overlap": 14.0},
        "adhesive": {"shear_modulus": 900.0, "thickness": 0.13, "shear_strength": 38.0, "poisson": 0.36, "peel_strength": 47.0, "peel_energy": 0.31,
                     "shear_energy": 1.2},
        "pocket": {"fill": "resin", "E": 3400.0, "nu": 0.37},
        "delamination": {"between": "plies", "peel_stiffness": 1.1e6, "shear_stiffness": 1.3e6, "peel_strength": 26.0, "shear_strength": 55.0,
                         "peel_energy": 0.27, "shear_energy": 0.92},
        "panel": {"length": 300.0, "width": 100.0, "held": "ends", "gauge": 50.0}, "applied": {"load": 210.0},
    }


def test_a_sweep_holds_its_pick_to_the_load_named_times_the_factor_of_safety():
    plain, double = (sweep_repair(EXAMPLE, RepairSweep(quantity="step_length", **stated)) for stated in ({"load": 230}, {"load": 115, "factor": 2}))
    assert "factor" not in plain["sweep"] and double["sweep"]["factor"] == 2
    assert (double["target"], double["pick"]) == (230, plain["pick"])  # 115 N/mm with a factor of 2 is held to 230 N/mm
    assert "still elastic at 230 N/mm, the 115 N/mm named times the factor of safety of 2: " in double["answer"][0]
    for row, same in zip(double["rows"], plain["rows"], strict=True):
        assert row == same if same["refused"] else math.isclose(row["allows"], same["elastic_limit_load"] / 2)
    assert "at 460 N/mm, the 230 N/mm named times the factor of safety of 2. The most is" in " ".join(sweep_repair(EXAMPLE, RepairSweep(quantity="step_length", load=230, factor=2))["answer"])
    alone = sweep_repair(EXAMPLE, RepairSweep(quantity="step_length", factor=2))  # no load named: what the factor allows is said all the same
    assert alone["target"] is None and alone["answer"][-1].startswith("With the factor of safety of 2 the most these allow is ")
    assert math.isclose(alone["most"]["elastic_limit_load"] / 2, max(row["allows"] for row in alone["rows"] if not row["refused"]))
    for factor in (0.5, 150):
        with pytest.raises(ValidationError, match="factor of safety"):
            RepairSweep(quantity="step_length", load=230, factor=factor)


def _numbers(value) -> list[float]:
    """Every number a repair holds as the engine reads it, in SI, in order."""
    if dataclasses.is_dataclass(value):
        return [n for field in dataclasses.fields(value) for n in _numbers(getattr(value, field.name))]
    if isinstance(value, (list, tuple)):
        return [n for item in value for n in _numbers(item)]
    return [float(value)] if isinstance(value, (int, float)) and not isinstance(value, bool) else []


@pytest.mark.parametrize("units", ["SI", "US", "psi"])
def test_no_number_of_a_repair_keeps_its_old_figure_in_new_units(units):
    """Every value the reader takes is stated, so a key added to it and not to the conversion fails here (ADR-0136 amendment 12)."""
    data = every_value_stated()
    ply = {*TYPED_MATERIAL, *THROUGH, *STRENGTHS, *EVERY_ENERGY, *SHEAR_LAW}
    assert set(data["parent"]) | set(data["patch"]) >= ply and set(data["delamination"]) == {"between", *DELAMINATION_LAW}
    (repair, load), (again, load_again) = repair_from_dict(data), repair_from_dict(in_units(data, units))
    assert math.isclose(load, load_again, rel_tol=1e-9)
    before, after = _numbers(repair), _numbers(again)
    assert len(before) == len(after) > 60
    assert all(math.isclose(a, b, rel_tol=1e-9) for a, b in zip(before, after))


def test_the_strengths_between_the_plies_a_pockets_resin_and_a_plys_yield_are_converted_and_an_unknown_number_is_refused():
    data = every_value_stated()
    us = described(said("units", text="psi"), data=data)
    assert us["delamination"]["shear_strength"] == tidy(55e6 / PSI) and us["pocket"]["E"] == tidy(3400e6 / PSI)
    assert us["delamination"]["peel_stiffness"] == tidy(1.1e6 * 1e9 / (PSI / INCH)) and us["parent"]["shear_yield"] == tidy(41e6 / PSI)
    assert us["pocket"]["nu"] == 0.37 and us["parent"]["shear_damage_rate"] == 0.21, "a number with no unit stays"
    data["pocket"]["toughness"] = 3.0
    with pytest.raises(RepairError, match=re.escape("[pocket]: toughness cannot be put in other units")):
        in_units(data, "US")


# ------------------------------------------------------------------------- values stated with a low and a high (ADR-0141 amendment 14)

RANGES = {"adhesive.shear_energy": [0.8, 2.0], "patch.F1t": [1900.0, 2300.0], "delamination.shear_strength": [40.0, 70.0]}


def ranged(ranges=RANGES) -> dict:
    return {**every_value_stated(), "range": copy.deepcopy(ranges)}


def test_a_repair_with_ranges_is_the_repair_as_stated_and_each_end_is_a_repair_of_its_own():
    data = ranged()
    assert repair_from_dict(data) == repair_from_dict(every_value_stated()), "a range moves nothing of the repair as stated"
    low, high, one = at_ends(data, 0), at_ends(data, 1), at_ends(data, {"patch.F1t": 0})
    assert "range" not in low and low["adhesive"]["shear_energy"] == 0.8 and high["adhesive"]["shear_energy"] == 2.0
    assert one["patch"]["F1t"] == 1900.0 and one["adhesive"]["shear_energy"] == 1.2 and data["patch"]["F1t"] == 2100.0
    assert repair_ends(data)[0] == {"path": "adhesive.shear_energy", "name": "the adhesive's fracture energy in shear", "low": 0.8, "stated": 1.2, "high": 2.0}


@pytest.mark.parametrize("ranges, words", [
    ({"adhesive.poisson": [0.3, 0.4]}, "adhesive.poisson takes no range"), ({"adhesive.shear_energy": [2.0, 0.8]}, "a low and a high"),
    ({"adhesive.shear_energy": [0.8]}, "a low and a high"), ({"adhesive.shear_energy": [1.5, 2.0]}, "outside its own low and high"),
    ({"delamination.shear_energy": [0.0001, 2.0]}, "with its low values the repair cannot be read"), ([1, 2], "table of values")])
def test_a_range_the_run_could_not_carry_is_refused_in_words(ranges, words):
    with pytest.raises(RepairError, match=re.escape(words)):
        repair_from_dict(ranged(ranges))


def test_a_range_is_converted_with_its_value_and_goes_when_a_change_leaves_it_behind():
    us = in_units(ranged(), "psi")
    assert us["range"]["delamination.shear_strength"] == [tidy(40e6 / PSI), tidy(70e6 / PSI)]
    assert us["range"]["adhesive.shear_energy"] == [tidy(800.0 / (LBF / INCH)), tidy(2000.0 / (LBF / INCH))]
    repair_from_dict(us)
    assert set(described(said("patch.library", text="im7-8552"), data=ranged())["range"]) == set(RANGES) - {"patch.F1t", "delamination.shear_strength"}, "a new ply, and the law between two of them"
    thin = {**ranged({"adhesive.thickness": [0.1, 0.2]})}
    assert "range" not in described(said("adhesive.thickness", 0.3, "mm"), data=thin) and "range" in described(said("adhesive.thickness", 0.15, "mm"), data=thin)
    assert "range" in thin, "the repair changed is a copy"


def test_a_range_of_one_adhesive_is_not_kept_for_another_though_its_value_falls_inside():
    film = described(said("adhesive.library", text="af-126"), data=every_value_stated())
    held = film["adhesive"]["shear_strength"]
    film["range"] = {"adhesive.shear_strength": [0.1 * held, 10 * held]}
    assert "range" in described(said("adhesive.shear_strength", 1.1 * held, "MPa"), data=film), "the same adhesive, its value measured"
    other = described(said("adhesive.library", text="ea-9628"), data=film)
    assert 0.1 * held < other["adhesive"]["shear_strength"] < 10 * held and "range" not in other


def test_a_new_ply_does_not_keep_the_old_plys_yield_in_shear():
    out = described(said("parent.library", text="im7-8552"), data=every_value_stated())
    assert out["parent"] == {"layup": [45.0, 0.0, 90.0, 0.0, 90.0, 0.0, 45.0], "library": "im7-8552"}


def test_a_library_material_a_layup_a_listed_cover_and_one_adhesive_value_set_in_place():
    out = described(said("parent.library", text="im7-8552"), said("parent.layup", 0.0), said("parent.layup", 90.0), said("parent.layup", 90.0),
                    said("parent.layup", 0.0), said("steps.count", 2), said("cover.layup", 45.0), said("cover.overlap", 15.0, "mm"),
                    said("adhesive.thickness", 0.12, "mm"))
    assert out["parent"] == {"layup": [0.0, 90.0, 90.0, 0.0], "library": "im7-8552"}, "the example's nu23 and energies were its material's"
    assert out["cover"] == {"layup": [45.0], "overlap": 15.0}
    assert out["adhesive"] == {**EXAMPLE["adhesive"], "thickness": 0.12}, "a value of the adhesive set in it; no new adhesive"
    worked(out)
    one = described(said("patch.ply_thickness", 0.3, "mm"), data=described(said("patch.E1", 150.0, "GPa"), said("patch.E2", 9.0, "GPa"),
                                                                          said("patch.G12", 5.0, "GPa"), said("patch.nu12", 0.3),
                                                                          said("patch.ply_thickness", 0.18, "mm")))
    assert one["patch"]["E1"] == 150000.0 and one["patch"]["ply_thickness"] == 0.3, "a constant of a typed material set alone keeps the rest"


@pytest.mark.parametrize("stated, words", [
    ((said("parent.library", text="im7-8552"), said("parent.E1", 150.0, "GPa")), "never half of each"),
    ((said("parent.E", 20.0, "GPa"),), "needs E and its Poisson's ratio"),
    ((said("parent.E", 20.0, "GPa"), said("parent.nu", 0.25), said("parent.E2", 9.0, "GPa")), "or typed by E1, E2"),
    ((said("parent.plies", 4),), "only a ply isotropic in its plane is stated by a number of plies"),
    ((said("parent.E", 20.0, "GPa"), said("parent.nu", 0.6), said("parent.ply_thickness", 0.2, "mm")), "between -1 and 0.5"),
    ((said("cover.overlap", 0.0, "mm"),), "must be more than zero"),
    ((said("parent.E", 20.0, "GPa"), said("parent.nu", 0.25), said("parent.ply_thickness", 0.2, "mm"), said("parent.plies", 4),
      said("parent.layup", 0.0)), "not both"),
])
def test_a_description_that_cannot_be_written_is_refused_in_words(stated, words):
    with pytest.raises(RepairError, match=re.escape(words)):
        described(*stated)


def test_new_steps_on_listed_lengths_need_their_lengths_and_the_reader_refuses_what_is_missing():
    listed = described(said("steps.length", 14.0, "mm"), said("steps.length", 10.0, "mm"), said("steps.length", 8.0, "mm"))
    with pytest.raises(RepairError, match="state the new lengths with it"):
        described(said("steps.count", 3), data=listed)
    typed = described(said("parent.E1", 150.0, "GPa"), said("parent.E2", 9.0, "GPa"), said("parent.G12", 5.0, "GPa"))
    with pytest.raises(RepairError, match="nu12"):
        repair_from_dict(typed)  # no constant is filled in: the reader says what is missing


def test_a_stated_value_is_a_path_on_offer_once_with_a_number_or_words_as_its_kind():
    assert len(STATED_PATHS) == 75 and "patch.weave" in STATED_PATHS and "steps.length" in STATED_PATHS and "panel.held" in STATED_PATHS and "panel.gauge_face" in STATED_PATHS and "applied.load" in STATED_PATHS
    with pytest.raises(ValidationError, match="once"):
        RepairChange(action="describe", stated=(said("damage.diameter", 10.0), said("damage.diameter", 12.0)))
    for bad in (dict(path="kind", text="scarf"), dict(path="units", value=1.0), dict(path="steps.count", value=2.5), dict(path="parent.nu", value=0.3, unit="MPa"),
                dict(path="parent.layup", value=200.0), dict(path="damage.diameter", text="ten")):
        with pytest.raises(ValidationError):
            Stated(**bad)
    with pytest.raises(ValidationError, match="only a description"):
        RepairChange(action="set", quantity="damage", value=10.0, stated=(said("damage.diameter", 10.0),))
    assert "stated" not in RepairChange(action="set", quantity="damage", value=10.0).model_dump(), "a change dumps as before"


def test_a_flush_repair_described_as_a_strip_on_a_coupon_is_cut_straight_across_the_coupons_width():
    """ADR-0131 amendment 4: a strip and a narrow panel stated together give a flush strip as wide as the coupon; the sentence
    names the cut across the panel, and a strip made flush stays a strip."""
    out = described(said("patch.shape", text="strip"), said("panel.width", 26.0, "mm"))
    assert out["patch"] == {"shape": "strip"} and out["panel"]["width"] == 26.0
    made, _ = repair_from_dict(out)
    assert made.kind == "flush" and made.patch_shape == "strip" and made.panel_width_m == pytest.approx(26e-3)
    words = preview_change(EXAMPLE, RepairChange(action="describe", stated=(said("patch.shape", text="strip"), said("panel.width", 26.0, "mm"))))["words"]
    assert "The repair a strip cut straight across the panel" in words
    flush = described(said("kind", text="flush"), said("patch.layup", 0.0), said("patch.layup", 45.0), said("patch.layup", 0.0),
                      said("patch.layup", 45.0), data=EXTERNAL)
    assert flush["patch"].get("shape") == EXTERNAL["patch"]["shape"] and "overlap" not in flush["patch"]


def test_a_coupon_described_as_gripped_at_its_ends_is_held_so_and_said_so():
    """ADR-0195: the panel's hold is a choice the engineer states, as the patch's shape is."""
    stated = (said("patch.shape", text="strip"), said("panel.width", 26.0, "mm"), said("panel.held", text="ends"))
    out = described(*stated)
    assert out["panel"]["held"] == "ends" and repair_from_dict(out)[0].panel_held == "ends"
    words = preview_change(EXAMPLE, RepairChange(action="describe", stated=stated))["words"]
    assert "The panel gripped at its ends, free to bend between them" in words
    with pytest.raises(ValidationError):
        Stated(path="panel.held", text="clamped")


def test_a_gauge_described_on_a_gripped_coupon_is_kept_in_the_panels_table_and_said_so():
    """ADR-0196: a gauge's length and face are values the engineer states, as the hold is."""
    stated = (said("patch.shape", text="strip"), said("panel.width", 26.0, "mm"), said("panel.held", text="ends"),
              said("panel.gauge", 5.0, "cm"), said("panel.gauge_face", text="front"))
    out = described(*stated)
    assert out["panel"]["gauge"] == pytest.approx(50.0) and out["panel"]["gauge_face"] == "front"
    repair = repair_from_dict(out)[0]
    assert repair.gauge_length_m == pytest.approx(0.05) and repair.gauge_face == "front"
    words = preview_change(EXAMPLE, RepairChange(action="describe", stated=stated))["words"]
    assert "A gauge 5 cm (50 mm) long on the front face, centred on the repair" in words
    with pytest.raises(ValidationError):
        Stated(path="panel.gauge_face", text="side")


def test_a_held_flat_panel_loses_its_gauge_as_on_the_page_unless_the_same_description_states_one():
    """ADR-0219: a gauge reads a gripped strip only, so a description that holds the panel flat again takes the gauge with it."""
    gripped = described(said("patch.shape", text="strip"), said("panel.width", 26.0, "mm"), said("panel.held", text="ends"),
                        said("panel.gauge", 30.0, "mm"), said("panel.gauge_face", text="front"))
    flat = described(said("panel.held", text="flat"), data=gripped)
    assert flat["panel"]["held"] == "flat" and "gauge" not in flat["panel"] and "gauge_face" not in flat["panel"]
    assert repair_from_dict(flat)[0].gauge_length_m is None
    with pytest.raises(RepairError, match="gauge"):  # a gauge stated with the flat hold is the reader's to refuse, never dropped
        repair_from_dict(described(said("panel.held", text="flat"), said("panel.gauge", 30.0, "mm"), data=gripped))


def test_a_typed_plys_weave_is_stated_apart_from_its_material_and_takes_the_other_weaves_energies_away():
    """ADR-0219 (ADR-0197): "woven" is written and a tape leaves the key out, as the page's `withWeave`; the energies only the other
    weave has leave the table, those both share stay."""
    typed = {"name": "glass-epoxy", "E1": 25000.0, "E2": 24000.0, "G12": 4000.0, "nu12": 0.12, "ply_thickness": 0.2,
             "E3": 9000.0, "G13": 3500.0, "G23": 3500.0, "nu13": 0.3, "nu23": 0.3, "layup": [0.0, 90.0, 0.0, 90.0, 90.0, 0.0, 90.0, 0.0], "fibre_tension_energy": 60.0, "fibre_compression_energy": 60.0,
             "matrix_tension_energy": 0.3, "matrix_shear_energy": 0.9}
    data = {**copy.deepcopy(EXAMPLE), "parent": typed}
    woven = described(said("parent.weave", text="woven"), data=data)["parent"]
    assert woven["weave"] == "woven" and "matrix_tension_energy" not in woven
    assert woven["fibre_tension_energy"] == 60.0 and woven["matrix_shear_energy"] == 0.9 and woven["E1"] == 25000.0
    assert repair_from_dict({**data, "parent": {k: v for k, v in woven.items() if "energy" not in k}})[0].parent_material.weave == "woven"
    tape = described(said("parent.weave", text="tape"), data={**data, "parent": {**woven, "weft_tension_energy": 50.0}})["parent"]
    assert "weave" not in tape and "weft_tension_energy" not in tape and tape["fibre_tension_energy"] == 60.0
    plain = {**data, "parent": {k: v for k, v in typed.items() if "energy" not in k}}  # a woven ply's energies are all five or none
    words = preview_change(plain, RepairChange(action="describe", stated=(said("parent.weave", text="woven"),)))["words"]
    assert "The laminate: a woven fabric, its fibres running both ways" in words
    with pytest.raises(ValidationError):
        Stated(path="patch.weave", text="braided")


def test_a_weave_belongs_to_a_material_so_a_library_record_of_the_other_weave_or_anothers_ply_is_refused_in_plain_words():
    """ADR-0219: a library material's record says how its fibres run, and plies made of another table's ply have that ply's weave; a
    weave stated against either is another material, refused in words that say so, never written as a relabel."""
    with pytest.raises(RepairError, match=r"The laminate is the library's .*, a unidirectional tape by its record: a woven fabric is another material"):
        described(said("parent.weave", text="woven"))
    with pytest.raises(RepairError, match=r"The patch's plies are the laminate's ply, so their weave is that ply's"):
        described(said("patch.weave", text="woven"))
    out = described(said("parent.weave", text="tape"))
    assert "weave" not in out["parent"] and repair_from_dict(out)[0].parent_material.weave == "tape"


def test_an_adhesive_of_the_library_fills_what_is_not_stated_and_the_answer_says_whose_values_they_are():
    """ADR-0240: the record's published values, each in the file's unit; a value stated beside it wins, and is no longer said to be the library's."""
    from anisotropy_engine.repair import from_library

    out = described(said("adhesive.library", text="ea-9695"), said("adhesive.thickness", 0.15, "mm"))
    assert out["adhesive"]["library"] == "ea-9695" and out["adhesive"]["thickness"] == 0.15
    assert out["adhesive"]["shear_modulus"] == pytest.approx(0.1416e6 * PSI / 1e6, rel=1e-6) and out["adhesive"]["shear_strength"] == pytest.approx(6481.6 * PSI / 1e6, rel=1e-6)
    said_of = from_library(out)
    assert [item["name"] for item in said_of][0] == "EA 9695" and [value["value"] for value in said_of[0]["values"]] == [0.1416, 6.4816]
    assert "AR-02/97" in said_of[0]["citation"] and said_of[0]["page"] == 14
    repair_from_dict(out)  # the file is read as any other
    assert from_library(EXAMPLE) == [] and "library" not in described(said("adhesive.shear_modulus", 800.0, "MPa"), said("adhesive.thickness", 0.15, "mm"))["adhesive"]
    with pytest.raises((RepairError, ValueError)):
        described(said("adhesive.library", text="im7-8552"))
