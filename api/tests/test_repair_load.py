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


def test_a_load_beside_a_factor_of_safety_is_read_as_written():
    assert checked("Set the load to 120 N/mm with a factor of safety of 1.5 and solve the slice.", "set", "120", "N/mm").steps


@pytest.mark.parametrize(("load", "value", "unit", "right"), [("150N/mm", "150", "N/mm", 150), ("800lb/in", "800", "lb/in", 800), ("1.5kN/cm", "1.5", "kN/cm", 150), ("150 N/mm per the drawing", "150", "N/mm", 150),
                                                              ("150, in N/mm", "150", None, 150), ("**150** N/mm", "150", "N/mm", 150), ("150 N/mm on each side", "150", "N/mm", 150), ("150\tN/mm", "150", None, 150),
                                                              ("150\nN/mm", "150", "N/mm", 150), ("150 N/mm for each step length", "150", "N/mm", 150), ("150 N/mm\nEach ply is 0.2 mm", "150", "N/mm", 150)])
def test_a_load_reads_the_same_joined_to_its_unit_or_set_apart(load, value, unit, right):
    read = load_read(Decimal(value), unit, f"The load is {load}. Solve the slice.")
    assert read.reason is None
    assert float(read.value) == right


@pytest.mark.parametrize(("load", "value"), [("15 t", "15"), ("15t", "15"), ("15 metric tons", "15"), ("800 #/in", "800"), ("3 thousand lb/in", "3"), ("2 hundred N/mm", "2"), ("2, in kN", "2"), ("2 or so kN", "2"),
                                             ("2 kN/m^2", "2"), ("2 kN/m**2", "2"), ("1.5 kN/ply with a safety factor of 1.5", "1.5"), ("50 MPa and the ratio is 50", "50"),
                                             ("300 N/mm for each ply", "300"), ("2 kN/cm of width per ply", "2"), ("3 kN/cm x 25 mm", "3"), ("15 (tonnes)", "15"), ("15 (t)", "15"), ("15, tonnes", "15"),
                                             ("15\tt", "15"), ("50 N/mm (each ply)", "50"), ("50 N/mm, for each ply", "50"), ("50 N/mm a ply", "50"), ("50 N/mm\nper ply", "50")])
def test_a_unit_nobody_listed_a_share_and_a_number_said_twice_are_refused(load, value):
    for unit in (None, "N/mm", "lb/in", "kN/cm", "kN/m"):
        assert load_read(Decimal(value), unit, f"The load is {load}. Solve the slice.").reason is not None, unit


@pytest.mark.parametrize("words", ["150", "150 and solve it", "150 for the same patch", "150 or more", "150 uniaxial tension", "150 per the drawing", "150 (limit load)", "150, with steps of 150 mm", "150 at 80 C", "150\nThickness 0.2 mm", "150\tthickness 0.2 mm",
                                   "150 for each step length", "150 every time", "150 per design", "150, 10 mm steps"])
def test_a_bare_load_before_an_ordinary_word_is_read_as_written(words):
    read = load_read(Decimal(150), None, f"The load is {words}. Laminate of 8 plies.")
    assert (read.value, read.unit, read.reason) == (Decimal(150), None, None)


@pytest.mark.parametrize(("words", "unit"), [("150, t = 0.2 mm, G = 800 MPa", None), ("150, G = 800 MPa", None), ("150, k = 2", None), ("150, N = 8", None), ("150\nt = 0.2 mm", None), ("150\nN = 8 plies", None), ("150\n0.2 mm glue", None), ("150\nT is 23 C", None),
                                             ("150 N/mm. Each ply is 0.2 mm thick.", "N/mm"), ("150 N/mm. Every step is 12 mm.", "N/mm"), ("150 N/mm. A patch of 8 plies.", "N/mm"),
                                             ("150 N/mm, a patch of 8 plies", "N/mm"), ("150 N/mm, a step of 12 mm", "N/mm"), ("150 N/mm; each ply 0.2 mm", "N/mm"), ("150 N/mm, every ply is 0.2 mm thick", "N/mm"), ("150, 2 plies per step, 4 steps", None),
                                             ("150 N/mm, thickness 0.2 mm per ply", "N/mm"), ("150 N/mm\nPer ply: 0.2 mm", "N/mm"), ("150 - t 0.2 mm", None)])
def test_the_next_item_of_a_statement_is_never_the_loads_unit_or_share(words, unit):
    read = load_read(Decimal(150), unit, f"Load {words}")
    assert (read.value, read.unit, read.reason) == (Decimal(150), unit, None)


@pytest.mark.parametrize("words", ["150, units: kN", "150\nUnit: kN", "150. Units: kN.", "150, the unit of the load is kN", "150, kN is the unit", "150, kN are meant", "150, N total", "150, units: tonnes", "150, step 12 mm, units: kN",
                                  "150 N/mm, each ply", "150 N/mm\neach ply", "150 N/mm, for each ply of 0.2 mm"])
def test_a_unit_or_a_share_in_words_of_its_own_is_asked_about(words):
    assert load_read(Decimal(150), "N/mm" if "N/mm" in words else None, f"Load {words}").reason is not None


@pytest.mark.parametrize("words", ["150, units: N, mm, MPa", "150, units as before", "150 per unit width", "150, strength 40, units: MPa", "150, 8 plies in total", "150 N/mm, each ply is 0.2 mm thick", "150 N/mm, each step of 12 mm",
                                  "150 N/mm, every ply 0.2 mm", "150, units: N/mm"])
def test_a_system_of_units_and_the_next_items_total_leave_the_load(words):
    read = load_read(Decimal(150), "N/mm" if "N/mm" in words else None, f"Load {words}")
    assert (read.value, read.reason) == (Decimal(150), None)


def test_a_load_per_width_named_apart_from_its_number_is_converted():
    for words in ("3, units: kN/cm", "3, kN/cm is the unit", "3. The unit of the load is kN per cm."):
        read = load_read(Decimal(3), None, f"Load {words}")
        assert (read.value, read.unit, read.reason) == (Decimal(300), "N/mm", None), words


@pytest.mark.parametrize("words", ["150, peel strength 4, unit: N/cm", "150. Peel strength in units of N/cm.", "150, stiffness units: kN/cm", "150, toughness 5, units: lbf/in", "150, bolt load 4, unit: kN", "150, patch weighs 2 kg in total", "150, G = 5, units: kN/mm²",
                                  "150, units: N, MPa, mm", "150, units: newtons and millimetres", "150, units: N; MPa; mm", "150, units: N (per mm of width)", "150, units: tonne, mm, s, N, MPa"])
def test_the_unit_of_another_quantity_and_a_system_of_units_leave_the_load(words):
    assert load_read(Decimal(150), None, f"Load {words}")[:] == (Decimal(150), None, None)


def test_a_unit_that_may_be_anothers_is_asked_about_and_never_converts():
    for words in ("Load 150, step 12, units: kN/cm", "Units: kN/cm. Load 150", "Load 150, 8 plies, units: kN"):
        assert load_read(Decimal(150), None, words).reason is not None, words
    read = load_read(Decimal(150), None, "Load 100, 150 and 200, units: N/cm")
    assert (read.value, read.unit) == (Decimal(15), "N/mm")
