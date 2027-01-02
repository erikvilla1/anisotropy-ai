"""A repair's plan card (ADR-0251): what the plan changes with the value before it, the loads and conditions its runs are worked at, and everything else they
are sent, with what none of them uses said so. Every number is read back by `repair_card_reader`, which shares nothing with the card, and held to the
record the runs are given; which run uses which value is held to `run-reads.json`, which the solvers' own test writes."""

import copy
import dataclasses
import itertools
import json
import tomllib
from pathlib import Path

import pytest
from pydantic import BaseModel

import repair_card_reader as reader
from anisotropy_api import repair_run_card, run_card
from anisotropy_engine.repair import RepairChange, RepairError, RepairSweep, repair_from_dict, repair_report, sweep_repair
from anisotropy_engine.repair.changes import change_repair, in_units

ROOT = Path(__file__).parents[2]
KEPT = json.loads((ROOT / "tests/fixtures/repair/run-reads.json").read_text(encoding="utf-8"))
EXAMPLE, EXTERNAL = (tomllib.loads((ROOT / f"engine/examples/{name}.toml").read_text(encoding="utf-8")) for name in ("example-patch-repair", "example-external-patch-repair"))
RUNS = ("sweep", "solve", "bond", "plies")


def _repairs() -> dict[str, dict]:
    """The two examples, the two repairs the solvers were tried on, a woven one, one with a length for each step and a resin, and one in US units."""
    flat, ends = copy.deepcopy(KEPT["repairs"]["flat"]), copy.deepcopy(KEPT["repairs"]["ends"])
    flat["range"] = {"adhesive.shear_energy": [1.0, 3.0], "patch.F1t": [2000.0, 2600.0]}
    woven = copy.deepcopy(flat)
    woven.pop("range")
    for table in ("parent", "patch", "cover"):
        woven[table].update(weave="woven", E3=9000.0, G13=4000.0, G23=3000.0, nu13=0.3, nu23=0.4, weft_tension_energy=60.0, weft_compression_energy=50.0)
        woven[table].pop("matrix_tension_energy")
    uneven = copy.deepcopy(ends)
    uneven["steps"]["length"] = [12.5, 10.0, 15.0]
    uneven["applied"]["load"] = -80.0
    return {"example": copy.deepcopy(EXAMPLE), "external": copy.deepcopy(EXTERNAL), "flat": flat, "ends": ends, "woven": woven, "uneven": uneven, "us": in_units(flat, "US")}


REPAIRS = _repairs()


def step(tool: str, **change) -> dict:
    return {"tool": tool, "change": change or None}


def put(quantity: str, value: float, unit: str | None = None) -> dict:
    return step("set", action="set", quantity=quantity, value=value, unit=unit)


def sent(repair: dict, steps: list[dict]) -> dict:
    """The repair an approval sends its runs, worked here from the engine's own changes."""
    for s in steps:
        if s["tool"] not in (*RUNS, "answer"):
            repair = change_repair(repair, RepairChange(**s["change"]))
    return repair


def held(repair: dict, steps: list[dict]) -> int:
    """The card of a plan, held value by value to the record its runs are sent; how many values that was."""
    before = copy.deepcopy(repair)
    card = repair_run_card.of(repair, steps)
    assert repair == before and card["stops"] is None, card["stops"]
    wrong, n = reader.wrong_in(card, *repair_from_dict(sent(repair, steps)))
    assert wrong == [], wrong
    return n


PLANS = [[step(tool)] for tool in RUNS[1:]] + [[step("solve", cut_faces="bonded"), step("bond"), step("plies")], [step("answer")]]
PLANS[0] = [step("solve", cut_faces="open")]
SETS = [put("step_length", 14.0, "mm"), put("bondline", 0.15, "mm"), put("load", 250.0, "N/mm"), put("damage", 20.0, "mm"), put("cover_overlap", 10.0, "mm"), put("patch_overlap", 18.0, "mm"),
        step("add_steps", action="add_steps", count=1), step("remove_steps", action="remove_steps", count=1), step("set_steps", action="set_steps", count=2)]


@pytest.mark.parametrize("name", REPAIRS)
def test_every_value_on_the_card_is_the_one_the_runs_are_sent_for_every_change_and_every_run(name):
    tried = n = 0
    for first, second, runs in itertools.product([None, *SETS], [None, *SETS], PLANS):
        steps = [s for s in (first, second) if s] + runs
        try:
            repair_from_dict(sent(REPAIRS[name], steps))
        except ValueError:
            continue  # the engine makes no such change, and the plan is refused before it has a card
        tried, n = tried + 1, n + held(REPAIRS[name], steps)
    assert tried >= 60 and n > 30 * tried, (tried, n)


def test_what_a_plan_changes_is_said_with_the_value_before_it_and_nothing_else_is():
    card = repair_run_card.of(EXAMPLE, [put("bondline", 0.15, "mm"), put("load", 250.0, "N/mm"), step("answer")])
    assert card["changes"] == [{"what": "Load", "now": "250 N/mm of width, pulling", "was": "100 N/mm of width, pulling"},
                               {"what": "Adhesive", "now": "Bondline thickness 0.15 mm", "was": "Bondline thickness 0.1 mm"}]
    same = repair_run_card.of(EXAMPLE, [put("bondline", 0.1, "mm"), step("solve", cut_faces="open")])
    assert same["changes"] == [], "a value set to what it was is no change"
    alone = repair_run_card.of(EXAMPLE, [put("bondline", 0.15, "mm")])
    assert len(alone["changes"]) == 1 and alone["worked_at"] == alone["rest"] == [], "a plan that runs nothing says only what it changes"


def test_a_new_ply_or_adhesive_says_which_old_values_it_leaves_behind():
    """Strengths and fracture energies of the material before go with it: the card gives each beside its "none", so an answer without them is no surprise."""
    ply = step("describe", action="describe", stated=[{"path": "parent.name", "text": "house ply"}, *({"path": f"parent.{k}", "value": v, "unit": u} for k, v, u in (
        ("E1", 140.0, "GPa"), ("E2", 10.0, "GPa"), ("G12", 5.0, "GPa"), ("nu12", 0.3, None), ("ply_thickness", 0.183, "mm")))])
    card = repair_run_card.of(EXAMPLE, [ply, step("answer")])
    rows = {c["what"]: c for c in card["changes"]}
    assert rows["Laminate ply"]["now"].startswith("House ply") and rows["Laminate ply"]["was"].startswith("IM7 / 8552")
    old = rows["Laminate ply, not used by this run"]
    assert old["now"] is None and "F1t 2500.66 MPa" in old["was"] and "fracture energy of the fibres pulled 80 N/mm" in old["was"]
    glue = step("describe", action="describe", stated=[{"path": "adhesive.shear_modulus", "value": 800.0, "unit": "MPa"}, {"path": "adhesive.thickness", "value": 0.12, "unit": "mm"}])
    [changed] = [c for c in repair_run_card.of(EXAMPLE, [glue, step("answer")])["changes"] if c["what"] == "Adhesive"]
    assert changed == {"what": "Adhesive", "now": "Shear modulus 800 MPa, bondline thickness 0.12 mm, no shear strength set",
                       "was": "Shear modulus 1000 MPa, bondline thickness 0.1 mm, shear strength 30 MPa"}


@pytest.mark.parametrize("begun", [{"units": "mm-MPa"}, {}], ids=["units-alone", "nothing"])
def test_a_repair_begun_by_the_plan_says_each_value_it_states_as_a_change_and_its_defaults_as_what_the_run_takes(begun):
    stated = [{"path": "units", "text": "mm-MPa"}, {"path": "parent.library", "text": "im7-8552"}, *({"path": "parent.layup", "value": a} for a in (0, 45, -45, 90)), {"path": "damage.diameter", "value": 25.0},
              {"path": "steps.count", "value": 2}, {"path": "steps.length", "value": 10.0}, {"path": "steps.plies", "value": 1}, {"path": "kind", "text": "flush"}, {"path": "adhesive.shear_modulus", "value": 900.0}, {"path": "adhesive.thickness", "value": 0.1},
              {"path": "adhesive.shear_strength", "value": 30.0}]
    card = repair_run_card.of(begun, [step("describe", action="describe", stated=stated), step("answer")])
    rows = {c["what"]: c for c in card["changes"]}
    assert all(c["was"] is None for c in rows.values())
    assert "damage diameter 25 mm" in rows["Repair"]["now"] and "Shear modulus 900 MPa" in rows["Adhesive"]["now"]
    rest = {r["what"]: r["values"] for r in card["rest"]}
    assert rest["Repair"] == ["Round"] and "The same as the laminate's" in str(card), "what the message leaves to the repair's own defaults"
    assert {"what": "Load", "values": ["None set"]} in card["worked_at"]


def test_a_plan_that_puts_the_repair_in_other_units_moves_no_value():
    card = repair_run_card.of(EXAMPLE, [step("describe", action="describe", stated=[{"path": "units", "text": "US"}]), step("answer")])
    assert card["changes"] == []
    assert "Shear strength 4.35113 ksi" in str(card["worked_at"])
    solved = repair_run_card.of(REPAIRS["flat"], [step("describe", action="describe", stated=[{"path": "units", "text": "US"}]), step("solve")])
    size, = [v for r in solved["rest"] if r["what"] == "Finite element model" for v in r["values"] if "elements at most" in v.lower()]
    assert " in long" in size and " mm " not in size, "the run's own sizes are in the units the plan leaves"


def test_the_load_a_run_to_failure_does_not_use_says_so():
    """The load on the panel is for the hand calculation and the solve; the bond's and the plies' runs raise a pull of their own."""
    loads = lambda *steps: next(r["values"] for r in repair_run_card.of(EXAMPLE, list(steps))["worked_at"] if r["what"] == "Load")  # noqa: E731
    assert loads(step("answer")) == loads(step("solve", cut_faces="open")) == ["100 N/mm of width, pulling"]
    assert loads(step("bond")) == ["100 N/mm of width, pulling, which this run does not use", "the run that follows the bond raises a pull of its own from nothing until it lets go"]
    assert loads(step("plies"))[1].endswith("until they and the bond cannot hold it")
    assert loads(step("solve", cut_faces="open"), step("bond"))[0] == "100 N/mm of width, pulling"


def test_a_sweep_says_its_range_and_the_load_it_picks_at_and_the_solve_is_held_to():
    sweep = {"quantity": "step_length", "load": 200.0, "load_unit": "N/mm", "factor": 1.25}
    strong = copy.deepcopy(EXAMPLE)
    strong["adhesive"].update(thickness=0.12, shear_strength=40.0)
    found = sweep_repair(strong, RepairSweep(**sweep))
    pick = put("step_length", found["rows"][found["pick"]]["value"])
    card = repair_run_card.of(strong, [step("sweep", **sweep), {**pick, "tool": "use_pick"}, step("solve", cut_faces="open")])
    worked = {r["what"]: r["values"] for r in card["worked_at"]}
    assert all(2.5 <= row["value"] <= 25 for row in found["rows"]) and found["rows"][-1]["value"] == 25
    assert worked["Sweep"] == ["The step length at round values from 2.5 to 25 mm, a fifth to twice what it is, as the software sets", "picks at 250 N/mm, which is 200 N/mm times the factor of safety 1.25"]
    assert found["target"] == 250.0 and "the sweep's pick held to 250 N/mm, which is 200 N/mm times the factor of safety 1.25" in worked["Solve of the slice"]
    assert card["changes"][0]["was"] == "Step length 12.5 mm" and repair_from_dict(found["picked"])[0].step_length_m == pytest.approx(float(card["changes"][0]["now"].split()[2]) / 1000)
    words = lambda **change: repair_run_card.of(strong, [step("sweep", **change)])["worked_at"][1:]  # noqa: E731
    assert "The bondline's thickness from 0.1 to 0.3 mm" in str(words(quantity="bondline", start=0.1, end=0.3))
    assert "The step length at 8, 10, 25.4 mm" in str(words(quantity="step_length", values=(8.0, 10.0, 25.4)))
    assert "Every way the same plies group into equal steps" in str(words(quantity="steps"))


READS = {run: {path for case in KEPT["reads"].values() for path, moved in case.get(run, {}).items() if moved} for run in RUNS[1:]}
SILENT = {run: {path for case in KEPT["reads"].values() for path, moved in case.get(run, {}).items() if not moved} - READS[run] for run in RUNS[1:]}


@pytest.mark.parametrize("run", RUNS[1:])
def test_the_card_says_a_value_is_not_used_only_where_the_run_was_seen_not_to_use_it(run):
    """`run-reads.json` holds what each run was seen to read, value by value (fea/tests/test_repair_run_reads.py)."""
    repair, _ = repair_from_dict(REPAIRS["flat"])
    unused = reader.unused_in(repair_run_card.of(REPAIRS["flat"], [step(run, **({"cut_faces": "open"} if run == "solve" else {}))]), repair)
    assert not unused & READS[run], "a value the run reads is never said to be unused"
    missed = {path for path in SILENT[run] - unused if path.startswith(("parent", "adhesive", "panel", "delamination"))}
    # crushed along the fibres is a strength the solve checks, and no ply of the strip that was solved is near it
    assert missed <= {"parent_material.lamina.strengths.F1c", "panel_width_m"}, missed
    strip, _ = repair_from_dict(REPAIRS["ends"])
    assert "panel_width_m" in reader.unused_in(repair_run_card.of(REPAIRS["ends"], [step(run, **({"cut_faces": "open"} if run == "solve" else {}))]), strip)


def _every(record, made=lambda r: r):
    """Every number of a record and of the records in it, with the whole repair made again with another number there."""
    for name in type(record).model_fields if isinstance(record, BaseModel) else [f.name for f in dataclasses.fields(record)]:
        value = getattr(record, name)
        remake = lambda new, name=name: made(record.model_copy(update={name: new}) if isinstance(record, BaseModel) else dataclasses.replace(record, **{name: new}))  # noqa: E731
        if run_card.is_record(value):
            yield from ((f"{name}.{path}", other) for path, other in _every(value, remake))
        elif isinstance(value, float) and value:
            try:
                yield name, remake(value * 1.01)
            except RepairError:
                continue  # one thickness for the laminate's plies and the patch's


def test_the_card_says_what_the_hand_calculation_does_not_use_and_that_moves_none_of_its_numbers():
    file = REPAIRS["flat"]
    repair, load = repair_from_dict(file)
    by_hand = lambda r: {k: v for k, v in repair_report(r, "mm-MPa", load).items() if k in ("lap", "peak_shear", "elastic_limit_load", "steps")}  # noqa: E731
    base, unused = by_hand(repair), reader.unused_in(repair_run_card.of(file, [step("answer")]), repair)
    assert base["lap"] and len(unused) > 60
    moved = {path for path, other in _every(repair) if by_hand(other) != base}
    assert not moved & unused, moved & unused
    assert {path for path in moved if path not in unused} >= {"adhesive.shear_modulus_pa", "adhesive.thickness_m", "parent_material.lamina.E1", "step_length_m"}
    flat, ends = (repair_from_dict({**REPAIRS["ends"], "panel": {"length": 300.0, "width": 60.0, "held": held}})[0] for held in ("flat", "ends"))
    assert by_hand(flat) == by_hand(ends)


def test_no_number_of_the_record_can_change_without_the_card_changing():
    for name in ("flat", "ends", "woven"):
        file = REPAIRS[name]
        repair, load = repair_from_dict(file)
        for run in ({"plies"}, {"hand"}):
            rows = repair_run_card.said_of(repair, load, file, run)
            silent = [path for path, other in _every(repair) if repair_run_card.said_of(other, load, file, run) == rows]
            assert silent == [], silent
            assert repair_run_card.said_of(repair, load * 1.01, file, run) != rows


def test_every_field_of_the_record_has_words_and_one_with_none_still_prints(monkeypatch):
    for name in REPAIRS:
        repair, load = repair_from_dict(REPAIRS[name])
        rows = {v.what.split(",")[0] for v in repair_run_card.said_of(repair, load, REPAIRS[name], {"plies"})}
        assert rows <= set(repair_run_card.ORDER), rows - set(repair_run_card.ORDER)
    monkeypatch.setattr(repair_run_card, "WORDS", {path: words for path, words in repair_run_card.WORDS.items() if path != ("damage_diameter_m",)})  # never taken out and put back: its order is the card's
    repair, load = repair_from_dict(EXAMPLE)
    assert any("0.025" in v.words for v in repair_run_card.said_of(repair, load, EXAMPLE, {"solve"}))


def test_the_reader_sees_a_wrong_number_a_missing_one_and_another_stack():
    """What holds the card must itself fail when the card is wrong."""
    steps = [step("plies")]
    card, record = repair_run_card.of(REPAIRS["flat"], steps), repair_from_dict(REPAIRS["flat"])
    assert reader.wrong_in(card, *record)[0] == []
    text = json.dumps(card, ensure_ascii=False)
    for now, other in (("100 N/mm of width", "110 N/mm of width"), ("pulling", "pushing"), ("Shear strength 30 MPa", "Shear strength 30 GPa"), (', "step length 12.5 mm"', ""),
                       ("[90/−45/0/45], 4 plies", "[90/45/0/45], 4 plies"), ("4 steps", "5 steps"), ("E2 9000 MPa", "E2 9001 MPa"), ("held flat", "gripped at its two ends")):
        assert now.lower() in text.lower(), now
        worse = json.loads(text.replace(now, other).replace(now[:1].upper() + now[1:], other))
        assert reader.wrong_in(worse, *record)[0], now


def test_the_conditions_and_the_librarys_values_stand_open():
    worked = lambda repair, *steps: " | ".join(f"{r['what']}: {', '.join(r['values'])}" for r in repair_run_card.of(repair, list(steps))["worked_at"])  # noqa: E731
    words = worked(EXAMPLE, step("solve", cut_faces="open"))
    assert "test condition: 70 °F" in words and "dry as fabricated" in words and "held flat on its back face" in words.lower() and "F1t 2500.66 MPa" in words
    assert "left open" in words and "carries nothing there" in words and "checked by maximum stress" in words
    typed = copy.deepcopy(KEPT["repairs"]["flat"])
    for table in ("parent", "patch", "cover"):
        typed[table] = {k: v for k, v in typed[table].items() if not k.startswith("F")}
    assert "No strengths set" in worked(typed, step("solve", cut_faces="bonded")) or "no strengths set" in worked(typed, step("solve", cut_faces="bonded"))
    assert "plies not checked, as no ply states its strengths" in worked(typed, step("solve", cut_faces="bonded"))
    glued = worked(EXTERNAL, step("describe", action="describe", stated=[{"path": "adhesive.library", "text": "af-126"}]), step("answer"))
    assert "alues published for AF 126, which are not design values, test condition: Room temperature, dry" in glued
    assert "low and a high" in worked(REPAIRS["flat"], step("plies")) and "1 and 3 N/mm" in worked(REPAIRS["flat"], step("plies"))
    assert "Carried again" not in worked(REPAIRS["flat"], step("bond"))


def test_the_elements_are_the_size_the_software_gives_the_runs():
    assert repair_run_card.FINE_PER_BONDLINE == {**KEPT["fine_per_bondline"], "plies": KEPT["fine_per_bondline"]["bond"]}


def test_a_repair_no_run_takes_says_why():
    broken = copy.deepcopy(EXAMPLE)
    broken["adhesive"]["thickness"] = -1
    card = repair_run_card.of(broken, [step("solve", cut_faces="open")])
    assert card["stops"].startswith("This repair cannot be run as it is: ") and card["changes"] == card["rest"] == []
    mended = repair_run_card.of(broken, [put("bondline", 0.1, "mm"), step("answer")])
    assert mended["stops"] is None and mended["rest"] and reader.wrong_in(mended, *repair_from_dict(EXAMPLE))[0] == []
