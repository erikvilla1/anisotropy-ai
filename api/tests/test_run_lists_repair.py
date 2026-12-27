"""The two lists of a repair's plan (ADR-0251): what its runs take of the repair beside the message, and what the message says that they do not."""

import copy
import tomllib
from pathlib import Path

import pytest

from anisotropy_api import planner, planner_kinds as kinds, repair_run_lists
from anisotropy_api.example_repair import EXAMPLES
from test_planner_kinds import plan

FLUSH, ON_TOP = EXAMPLES
SOLVE = "solve it"


def step(tool: str, quote: str, **args) -> dict:
    return {"tool": tool, "quote": quote, "args": args}


def stated(path: str, value: str, unit: str | None = None) -> dict:
    return {"path": path, "value": value, "unit": unit}


def lists(ask: str, *steps, repair: dict = FLUSH) -> tuple[list[str], dict[str, list[str]]]:
    repair = copy.deepcopy(repair)
    checked = kinds.check_repair_plan(plan(*steps), ask, repair)
    assert checked.ok, checked.reasons
    held, before = copy.deepcopy(repair), copy.deepcopy(checked.steps)
    said = kinds.with_repair_lists(planner.Planned("proposed", steps=checked.steps, unread=checked.unread, cases=checked.cases, case=checked.case), ask, repair)
    assert (repair, said.steps) == (held, before)  # nothing of the repair or of the plan moves (VR-101)
    also: dict[str, list[str]] = {}
    for entry in said.also_uses:
        also.setdefault(entry["how"], []).append(entry["says"])
    return said.not_used, also


def test_the_examples_are_the_engines_files():
    folder = Path(__file__).parents[2] / "engine/examples"
    for held, name in zip(EXAMPLES, ("example-patch-repair", "example-external-patch-repair")):
        file = tomllib.loads((folder / f"{name}.toml").read_text())
        assert held == {key: value for key, value in file.items() if key not in ("title", "source")}


def test_a_new_shear_modulus_says_that_the_adhesives_strength_is_gone():
    ask = "Change the adhesive to a shear modulus of 800 MPa and a bondline of 0.1 mm"
    unused, also = lists(ask, step("describe", ask, stated=[stated("adhesive.shear_modulus", "800", "MPa"), stated("adhesive.thickness", "0.1", "mm")]))
    assert unused == []
    [gone] = also["stand-in"]
    assert gone.startswith("A new adhesive with no shear strength, Poisson's ratio, peel strength") and "no load is given for the adhesive's elastic limit" in gone
    assert "shear strength 30 MPa" in gone and "peel strength 40 MPa" in gone
    assert not any("The adhesive" in says for says in also["example"])  # every value it still has is the message's


def test_a_bondline_only_restated_is_still_the_repairs_own():
    ask = "Change the adhesive to a shear modulus of 800 MPa and a shear strength of 25 MPa"
    held = [stated("adhesive.shear_modulus", "800", "MPa"), stated("adhesive.shear_strength", "25", "MPa"), stated("adhesive.thickness", "0.1", "mm")]
    _, also = lists(ask, step("describe", ask, stated=held))
    assert "The adhesive: bondline 0.1 mm, the example's" in also["example"]
    assert "no load is given" not in also["stand-in"][0]


@pytest.mark.parametrize("ask, solve, unused", [
    ("Make each step 15 mm at 82 °C, then solve it with a safety factor of 1.5", "solve it with a safety factor of 1.5", ["82 °C", "safety factor of 1.5"]),
    ("Make each step 15 mm, then solve it with 0.5 mm elements", "solve it with 0.5 mm elements", ["0.5 mm elements"]),
    ("Make each step 15 mm and solve it", SOLVE, []),
    ("With the 25 mm damage and a load of 100 N/mm, make each step 15 mm and solve it", SOLVE, [])])  # what the repair already has is taken
def test_what_the_message_says_and_the_run_does_not_take(ask, solve, unused):
    said, also = lists(ask, step("set", ask[ask.lower().index("make each"):][:20], quantity="step_length", value="15", unit="mm"), step("solve", solve))
    assert said == unused
    shape = next(says for says in also["example"] if says.startswith("The repair's shape"))
    assert "damage 25 mm across" in shape and "long" not in shape  # the step length is the message's
    assert "The load: 100 N/mm, the example's" in also["example"]
    assert "The cut faces of the plies left open: only the bondline carries the load across" in also["standard"]


def test_a_repair_that_is_no_examples_says_kept_from_before():
    repair = copy.deepcopy(ON_TOP) | {"applied": {"load": 140.0}, "damage": {"diameter": 31.0}}
    _, also = lists(SOLVE, step("solve", SOLVE), repair=repair)
    assert "The load: 140 N/mm, kept from before" in also["kept"]
    assert any("a patch bonded on top over a hole, damage 31 mm across" in says for says in also["kept"])
    assert any(says.startswith("The patch: the laminate's own material, plies [0/45/−45/0/0/90]") for says in also["example"])


def test_each_run_lists_only_what_it_reads():
    _, solved = lists(SOLVE, step("solve", SOLVE))
    assert not any("fracture energ" in says for says in solved["example"])
    ask = "follow the bond until it lets go"
    _, bond = lists(ask, step("bond", ask))
    assert any("fracture energy in peel 0.5 N/mm" in says for says in bond["example"])
    assert "The load, for the hand calculation alone, as the run raises a pull of its own: 100 N/mm, the example's" in bond["example"]
    ask = "Compare step lengths of 8, 10 and 15 mm"
    unused, swept = lists(ask, step("sweep", ask, quantity="step_length", values=["8", "10", "15"], unit="mm"))
    assert unused == [] and not any(says.startswith("The panel") for says in swept["example"])  # the hand calculation reads no panel


def test_every_value_the_software_sets_on_a_repair_is_written_with_its_number():
    fea = Path(__file__).parents[2] / "fea/src/anisotropy_fea"
    for run, file in (("solve", "repair_model.py"), ("bond", "repair_bond.py")):
        assert f"\nFINE_PER_BONDLINE = {repair_run_lists.FINE_PER_BONDLINE[run]} " in (fea / file).read_text(encoding="utf-8")
    for ask, tool in ((SOLVE, "solve"), ("follow the bond until it lets go", "bond")):
        _, also = lists(ask, step(tool, ask))
        assert all(any(c.isdigit() for c in says) for says in also.get("library", []))
        assert any("lements about 0.0" in says and "which the software sets" in says for says in also["standard"])
