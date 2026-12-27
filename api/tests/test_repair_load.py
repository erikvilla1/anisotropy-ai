"""The unit of a load on a repair is never dropped by a plan (ADR-0136 amendment 16): "set the load to 2 kN" was planned, and stood, as 2 N/mm."""
import json
from decimal import Decimal
from pathlib import Path

import pytest

from anisotropy_api import planner_kinds as pk
from anisotropy_api.repair_load import load_read

REPAIR = json.loads((Path(__file__).parents[2] / "tests/fixtures/repair/example-answer.json").read_text())["repair"]  # its load 100 N/mm


def checked(sentence: str, way: str, value: str, unit: str | None):
    """The plan that takes the sentence's load as a set, a described load or a sweep's load, then solves the slice."""
    args = {"set": {"quantity": "load", "value": value, "unit": unit}, "describe": {"stated": [{"path": "applied.load", "value": value, "unit": unit or ""}]},
            "sweep": {"quantity": "step_length", "start": "5", "end": "20", "unit": "mm", "load": value, "load_unit": unit}}[way]
    steps = [{"tool": tool, "quote": quote, "args": {**{k: None for k in pk.REPAIR_ARGS}, "angles": None, "values": None, "stated": [], **given}}
             for tool, quote, given in ((way, sentence, args), ("solve", "olve the slice", {}))]
    return pk.check_repair_plan({"steps": steps, "unread": [], "question": None}, sentence, REPAIR, None)


SAY = {"set": "Set the load to {} and solve the slice.", "describe": "The repair carries a load of {}. Solve the slice.",
       "sweep": "Sweep the step length from 5 to 20 mm at {} and solve the slice."}


@pytest.mark.parametrize("way", SAY)
def test_a_load_whose_unit_the_plan_drops_or_changes_is_refused(way):
    for written, value, units in (("2 kN/cm", "2", (None, "kN", "N/mm")), ("2 lb/ft", "2", (None, "lb", "N/mm")), ("2 N/mm per ply", "2", (None, "N/mm")), ("2 (kN/cm)", "2", (None,))):
        for unit in units:
            plan = checked(SAY[way].format(written), way, value, unit)
            assert plan.reasons and not plan.steps, (written, unit)


@pytest.mark.parametrize("way", SAY)
def test_a_unit_that_is_no_load_per_width_is_asked_about(way):
    for written in ("2 kN", "2 lb", "2k", "2 kg", "2 newtons"):
        for unit in (None, written[1:].strip()):
            plan = checked(SAY[way].format(written), way, "2", unit)
            assert not plan.steps and plan.ask_now and plan.asking.startswith(f"“{written}” is a whole force"), (written, unit)
    for written in ("2 kN/m2", "2 MPa", "2 kN per ply", "2 mN/mm"):
        plan = checked(SAY[way].format(written), way, "2", None)
        assert not plan.steps and plan.reasons and plan.asking.startswith(f"“{written}” is not read as a load"), written


@pytest.mark.parametrize("way", SAY)
def test_a_load_per_width_copied_as_written_is_converted_by_its_units_definitions(way):
    for written, value, unit in (("2 kN/cm", 200, "N/mm"), ("2 kN per metre", 2, "kN/m"), ("6 lb/ft", 0.5, "lb/in"), ("3 kip/ft", 250, "lb/in"), ("2 MN/m", 2, "kN/mm"), ("2 kgf/mm", 19.6133, "N/mm"),
                                 ("2 N/mm of width", 2, "N/mm"), ("120 N/mm", 120, "N/mm"), ("1500 lbf/in", 1500, "lb/in"), ("-3 kN/cm", -300, "N/mm")):
        if way == "sweep" and value < 0:  # a sweep is held at a pull (RepairSweep)
            continue
        plan = checked(SAY[way].format(written), way, written.split()[0], written.split(maxsplit=1)[1])
        change = plan.steps[0]["change"] if plan.steps else plan.reasons
        found = (change["stated"][0]["value"], change["stated"][0]["unit"]) if way == "describe" else (change["value"], change["unit"]) if way == "set" else (change["load"], change["load_unit"])
        assert found == (value, unit), written


def test_the_unit_is_the_one_beside_the_loads_own_number():
    def read(sentence: str, value: str, unit: str | None = None):
        found = load_read(Decimal(value), unit, sentence)
        return None if found.reason else (float(found.value), found.unit)

    assert read("The load is 120.", "120") == (120, None)
    assert read("Loads in N/mm. Set the load to 120.", "120", "N/mm") == (120, "N/mm")
    assert read("The load in kN/cm is 2.", "2") == (200, "N/mm")
    assert read("The load (kN) = 2.", "2") is None
    assert read("Set the load to 10 and the steps to 10 mm.", "10") == (10, None)
    assert read("Set the steps to 10 mm.", "10") is None
    assert read("The bolt carries 2 kN. Set the load to 2 N/mm.", "2", "N/mm") == (2, "N/mm")
    assert read("Set the load to 2 kN/m2 on step 2.", "2") is None
    assert read("The load is 3 kN/mm, then 5.", "5", "N/mm") is None  # "N/mm" stands only inside "kN/mm"
    assert read("The load is between 1 and 2 kN.", "1") is None
    assert read("Hold it at 100 and 200 N/mm.", "100", "N/mm") == (100, "N/mm")


def test_a_load_another_place_writes_per_width_is_not_asked_for_at_once():
    found = load_read(Decimal(2), None, "The bolt carries 2 kN and the load is 100 N/mm.").reason
    assert found is not None and not found.now


def test_a_factor_and_a_bare_number_are_read_as_before():
    for value, unit in (("1.5", "N/mm"), ("1.5", None), ("120", "N/mm")):
        assert checked("Set the load to 120 N/mm with a factor of safety of 1.5 and solve the slice.", "set", value, unit).steps
