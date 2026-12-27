"""A repair carried at the low and the high it states for the values nobody measured (ADR-0141 amendment 14): which runs are made, what
the low and the high load are taken from, what a run cut by its time or refused may and may not say, and the words."""

from __future__ import annotations

import copy
import dataclasses
import json
import threading
import time

import pytest
from anisotropy_fea import repair_plies, repair_range
from anisotropy_fea.repair_plies import headline, main, plies_report
from anisotropy_fea.repair_range import Beside, carry, corners, ends_words, gives_of, is_open, range_of, range_words, run_words, tasks_of, together, typical_words, values_of
from test_repair_plies import SMALL, answer  # noqa: F401 - the small repair and its one run, made once

ENERGY, STRENGTH = "adhesive.shear_energy", "adhesive.shear_strength"


def ranged(**ends) -> dict:
    return {**copy.deepcopy(SMALL), "range": ends or {ENERGY: [1.0, 4.0]}}


TWO = {ENERGY: [1.0, 4.0], STRENGTH: [20.0, 40.0]}


def run(held: float, not_held: float | None = 0.0, **more) -> dict:
    """A run's words with round numbers: closed one above what it held, unless `not_held` is None (its time came)."""
    return {"held": held, "not_held": None if not_held is None else held + 1, "ended": "closed" if not_held is not None else "time",
            "why": "held", "gives": "bond", "onset": 50.0, "patch_off": None, "of_mesh": False, "middle_break": False, "elements": 10, "element_size": 1.0, "seconds": 1.0} | more


def beside(which: str, held: float | None = None, path: str | None = None, **more) -> dict:
    return {"which": which, "path": path, "ends": {path or ENERGY: which}, **({"refused": "the panel is too short"} if held is None else run(held, **more))}


def two(energy: tuple, strength: tuple, both: dict) -> list[dict]:
    """The runs of two ranged values: each one's loads at its low and its high (None: refused), and those of both moved, by their ends."""
    out = [beside(end, held, path) for path, pair in ((ENERGY, energy), (STRENGTH, strength)) for end, held in zip(("low", "high"), pair)]
    for ends, held in both.items():
        out.append({"which": "together", "path": None, "ends": dict(zip((ENERGY, STRENGTH), ends)), **({"refused": "no time was left for it"} if held is None else run(held))})
    return out


def words(case: dict, stated: dict, runs: list[dict]) -> str:
    return range_words({"units": {"force": "N/mm"}, "range": range_of(case, stated, runs)})


def test_each_value_is_moved_alone_first_which_finds_the_ends_that_hold_less() -> None:
    assert tasks_of(ranged()) == [((ENERGY, "low"),), ((ENERGY, "high"),)]
    case = ranged(**TWO)
    assert tasks_of(case) == [((path, end),) for path in (ENERGY, STRENGTH) for end in ("low", "high")]

    def after(energy, strength, less=True):
        return [tuple(end for _, end in task) for task in corners(case, dict(zip(tasks_of(case), two(energy, strength, {}))), less=less)]

    assert after((80, 120), (110, 90)) == [("low", "high")] and after((80, 120), (110, 90), less=False) == [("high", "low")]
    # ends that hold the same within what the runs tell apart, and an end not carried, do not say which holds less: both are tried
    assert after((80, 120), (100, 100.5)) == [("low", "low"), ("low", "high")]
    assert after((80, 120), (None, 90)) == [("low", "low"), ("low", "high")]
    many = ranged(**{f"adhesive.{key}": [0.1, 4.0] for key in ("shear_energy", "peel_energy", "shear_modulus", "thickness")}, **{"parent.F1t": [1.0, 9.0]})
    assert corners(many, {}, less=True) == []  # 32 runs are not made in any job's time, and no low load is then given
    assert together(many, {}) == []


def test_every_combination_of_the_ends_is_carried_the_likeliest_lowest_first() -> None:
    case = ranged(**TWO)
    done = dict(zip(tasks_of(case), two((80, 120), (110, 90), {})))
    assert [tuple(end for _, end in task) for task in together(case, done)] == [("low", "high"), ("high", "low"), ("low", "low"), ("high", "high")]
    three = ranged(**TWO, **{"parent.F1t": [1.0, 9.0]})
    assert len(together(three, {})) == 8 and together(ranged(), dict(zip(tasks_of(ranged()), [run(1.0), run(2.0)]))) == []
    # more than can be carried: only those at the ends found, and the others are counted as not carried
    five = ranged(**TWO, **{f"parent.{key}": [1.0, 9.0] for key in ("F1t", "F1c", "F6")})
    alone = {task: run(80.0 if task[0][1] == "low" else 120.0) for task in tasks_of(five)}
    assert [{end for _, end in task} for task in together(five, alone)] == [{"low"}, {"high"}]
    runs = [{"which": task[0][1], "path": task[0][0], "ends": dict(task), **words} for task, words in alone.items()]
    runs += [{"which": "together", "path": None, "ends": dict(task), **run(60.0)} for task in together(five, alone)]
    found = range_of(five, run(100.0), runs)
    assert (found["low"]["held"], found["missed"], found["high"]["open"]) == (60.0, 30, True)


GLUE = {STRENGTH: [8.0, 48.0], "parent.F1t": [200.0, 300.0]}


def test_the_end_that_holds_less_may_turn_with_the_other_value_so_no_end_found_alone_is_trusted() -> None:
    """The second review's strip: between fibres of 250 MPa a weak glue holds less (114.0 against 134.4 N/mm), between fibres of 200 MPa
    a strong one does (103.9 against 114.5). The ends found alone gave 114 as the load to go by, 9.7 % too high."""
    held = {("low", None): 113.97, ("high", None): 134.4, (None, "low"): 116.5, (None, "high"): 150.0,
            ("low", "low"): 114.5, ("high", "low"): 103.89, ("low", "high"): 114.0, ("high", "high"): 170.0}
    case = ranged(**GLUE)

    def one(task):
        ends = dict(task)
        return run(held[(ends.get(STRENGTH), ends.get("parent.F1t"))])

    beside_it = Beside(case, None, {"units": "mm-MPa"}, one)
    beside_it.start()
    runs = beside_it.finish()
    found = range_of(case, run(138.1), runs)
    assert (found["low"]["held"], found["low"]["ends"], found["missed"]) == (103.89, {STRENGTH: "high", "parent.F1t": "low"}, 0)
    said = words(case, run(138.1), runs)
    assert "4 of the 4 combinations of those ends were carried" in said and "go by the low load, 103.9 N/mm, the lowest of the runs made" in said
    # that run not made, or cut below the rest: the load is given, and is said not to be known as the lowest of the ends
    for ends in ({"refused": "no time was left for it"}, run(60.0, None)):
        short = [item if item["ends"] != {STRENGTH: "high", "parent.F1t": "low"} else {"which": "together", "path": None, "ends": item["ends"], **ends} for item in runs]
        found = range_of(case, run(138.1), short)
        assert (found["low"]["held"], found["missed"]) == (113.97, 1)
        assert "1 of the 4 combinations of the lows and the highs was not carried that far, and may hold less" in words(case, run(138.1), short)


def test_a_value_that_weakens_as_it_rises_beside_one_that_weakens_as_it_falls_is_carried_at_both_worse_ends() -> None:
    """The review's case: a load of 104 with either value moved, 94 with both at their worse ends, one low and one high."""
    case = ranged(**TWO)
    runs = two((104, 140), (140, 114), {("low", "high"): 94, ("high", "low"): 150})
    found = range_of(case, run(134.0), runs)
    assert (found["low"]["held"], found["low"]["ends"], found["high"]["held"]) == (94, {ENERGY: "low", STRENGTH: "high"}, 150)
    said = words(case, run(134.0), runs)
    assert "fracture energy in shear at its low, 1 N/mm, and the adhesive's shear strength at its high, 40 MPa, the slice carries 94 N/mm" in said
    assert "go by the low load, 94 N/mm" in said and "values between them were not, and may hold less" in said
    # without that run there is no low load, whatever the others held
    unmade = two((104, 140), (140, 114), {("low", "high"): None, ("high", "low"): 150})
    assert range_of(case, run(134.0), unmade)["low"] is None
    assert "no low load is given" in words(case, run(134.0), unmade) and "no time was left for it" in words(case, run(134.0), unmade)
    # and without the one at the better ends the high load is at least what was seen
    assert range_of(case, run(134.0), two((104, 140), (140, 114), {("low", "high"): 94, ("high", "low"): None}))["high"]["open"]


def test_each_ranged_value_is_listed_in_its_own_unit_in_every_system() -> None:
    case = ranged(**{ENERGY: [1.0, 4.0], STRENGTH: [20.0, 40.0], "adhesive.thickness": [0.05, 0.2]})
    assert [item["unit"] for item in values_of(case)] == ["N/mm", "MPa", "mm"]
    # the adhesive's modulus is written in the unit of a stress, which in this system is not the plies' modulus unit
    assert [item["unit"] for item in values_of({**ranged(**{"adhesive.shear_modulus": [500.0, 1500.0]}), "units": "US"})] == ["ksi"]


def test_one_value_that_moves_the_load_is_named_and_the_low_load_is_the_one_to_go_by() -> None:
    runs = [beside("low", 70.0, patch_off={"load": 60.0, "after": 55.0}, onset=30.0), beside("high", 130.0)]
    found = range_of(ranged(), run(100.0, patch_off={"load": 80.0, "after": None}), runs)
    assert (found["low"]["held"], found["high"]["held"], found["decides"]) == (70.0, 130.0, [ENERGY])
    assert found["moves"] == pytest.approx(0.6)
    assert found["patch_off"] == {"load": 60.0, "after": 55.0} and found["onset"] == 30.0  # the earliest of every run, not the stated one's
    said = words(ranged(), run(100.0), runs)
    assert "at its low value, 1 N/mm, the slice carries 70 N/mm, and at its high value, 4 N/mm, the slice carries 130 N/mm" in said
    assert "until it is measured, go by the low load, 70 N/mm" in said and "between 55 and 60 N/mm" in said


def test_a_value_that_does_not_move_the_load_is_said_not_to_decide_it() -> None:
    said = words(ranged(), run(100.0), [beside("low", 99.0), beside("high", 101.0)])
    assert "does not decide it" in said and "go by" not in said
    # not when the run at the high values never found the load it cannot hold: it may be far above
    assert "decide" not in words(ranged(), run(100.0), [beside("low", 99.0), beside("high", 101.0, not_held=None)])


def test_the_low_load_is_the_lowest_of_the_runs_whichever_values_gave_it() -> None:
    """A weaker value can hold more (ADR-0200 amendment 2), so the run at the low values is not always the lowest."""
    found = range_of(ranged(), run(100.0), [beside("low", 120.0), beside("high", 90.0)])
    assert (found["low"]["held"], found["low"]["which"], found["high"]["which"]) == (90.0, "high", "low")
    said = words(ranged(), run(80.0), [beside("low", 120.0), beside("high", 90.0)])
    assert "from 80 to 120 N/mm, the lowest with the values as stated" in said and "go by the low load, 80 N/mm" in said


def test_a_run_cut_by_its_time_is_the_low_load_where_its_end_may_be_the_one_that_holds_less() -> None:
    cut = range_of(ranged(), run(100.0), [beside("low", 60.0, not_held=None), beside("high", 110.0)])
    assert cut["low"]["held"] == 60.0 and cut["low"]["open"]  # all that is known of that end: never the stated load instead
    late = range_of(ranged(), run(100.0), [beside("low", 90.0), beside("high", 40.0, not_held=None)])
    assert late["low"]["held"] == 40.0 and late["low"]["open"]  # the high may hold less than the low: at least 40 is all that is known
    more = range_of(ranged(), run(100.0), [beside("low", 90.0), beside("high", 95.0, not_held=None)])
    assert more["low"]["held"] == 90.0 and not more["low"]["open"]  # cut, but past what the low holds
    # of several values, one cut alone is tried at both its ends with the others, and is itself left out and named
    runs = two((80, 120), (100, None), {("low", "low"): 79, ("low", "high"): 78, ("high", "low"): 121, ("high", "high"): 122})
    runs[3] = beside("high", 40.0, STRENGTH, not_held=None)
    assert range_of(ranged(**TWO), run(100.0), runs)["low"]["held"] == 78
    assert "does not say whether its values would lower it" in words(ranged(**TWO), run(100.0), runs)
    assert is_open(run(1.0, why="solves")) and not is_open(run(1.0))


def test_a_run_cut_before_its_two_loads_were_brought_near_carries_at_least_what_it_held() -> None:
    """The flush example's own run: its high values held 1,112 N/mm and not 1,279 when the time came, the stated values 1,159."""
    cut = {**beside("high", 1112.0, ended="time"), "not_held": 1279.0}
    found = range_of(ranged(), run(1159.0), [beside("low", 998.5), cut])
    assert is_open(cut) and (found["high"]["held"], found["high"]["which"], found["high"]["open"]) == (1159.0, "stated", True)
    assert "the slice carries at least 1112 N/mm" in words(ranged(), run(1159.0), [beside("low", 998.5), cut])
    near = range_of(ranged(), run(1159.0), [beside("low", 998.5), {**beside("high", 1112.0, ended="time"), "not_held": 1150.0}])
    assert not near["high"]["open"]  # it cannot hold more than the most that was held
    low = words(ranged(), run(100.0), [{**beside("low", 60.0, ended="time"), "not_held": 69.0}, beside("high", 110.0)])
    assert "go by the low load, at least 60 N/mm" in low


def test_without_both_ends_carried_no_low_load_is_given() -> None:
    assert range_of(ranged(), run(100.0), [beside("low", 70.0), beside("high")])["low"] is None  # the high may hold less
    runs = [beside("low"), beside("high", 130.0)]
    found = range_of(ranged(), run(100.0), runs)
    assert found["low"] is None and found["moves"] is None and found["decides"] == []
    said = words(ranged(), run(100.0), runs)
    assert "was not carried (the panel is too short)" in said and "may carry less than the load above" in said


def test_of_several_values_the_one_that_moves_the_load_most_alone_is_named() -> None:
    runs = two((92.0, 104.0), (70.0, 104.0), {("low", "low"): 60.0, ("high", "high"): 120.0})
    assert range_of(ranged(**TWO), run(100.0), runs)["decides"] == [STRENGTH, ENERGY]
    assert "rests most on the adhesive's shear strength" in words(ranged(**TWO), run(100.0), runs)
    unseen = two((98.0, 102.0), (97.0, 101.0), {("low", "low"): 60.0, ("high", "high"): 120.0})
    assert range_of(ranged(**TWO), run(100.0), unseen)["decides"] == []
    assert "No one of them was seen to decide it alone" in words(ranged(**TWO), run(100.0), unseen)


def test_a_finer_mesh_says_its_load_is_of_the_values_as_stated() -> None:
    assert "of the value as stated alone" in range_words({"units": {"force": "N/mm"}, "range": range_of(ranged(), {}, [])})
    assert range_words({"units": {"force": "N/mm"}}) == ""


def test_typical_values_with_no_range_ask_for_one() -> None:
    assert "typical ones published for Film A" in typical_words({"typical": ["Film A"]}) and typical_words({}) == ""


def test_a_run_gives_the_reports_own_numbers_in_words(answer) -> None:  # noqa: F811
    said, report = run_words(answer, "mm-MPa"), plies_report(answer, "mm-MPa")
    assert (said["held"], said["not_held"]) == (report["load"]["held"], report["load"]["not_held"])
    assert said["onset"] == (report["onset"]["load"] if report["onset"]["known"] else None) and said["gives"] in ("bond", "plies", "both", "unsettled", None)


@pytest.mark.parametrize(("softening", "parted", "rows", "split", "why", "gives"), [
    (25.3, 0, [("matrix", 0)], 0, "parted", "unsettled"),  # the plies only cracked beside a bond past its strength
    (15.1, 0, [("matrix", 39), ("fibre_tension", 0)], 0, "parted", "unsettled"),  # a crack along the fibres through its ply is no break of it
    (15.1, 0, [("shear", 4)], 0, "parted", "unsettled"),
    (15.1, 0, [("fibre_tension", 2)], 0, "parted", "plies"),
    (15.1, 0, [], 4.9, "parted", "plies"),
    (0, 0, [("matrix", 0)], 0, "parted", "plies"),
    (15.1, 2.5, [("matrix", 0)], 0, "parted", "both"),
    (15.1, 2.5, [("shear_yield", 0)], 0, "parted", "bond"),
    (15.1, 0, [("shear_softening", 0)], 0, "parted", None),
    (15.1, 2.5, [("matrix", 0)], 0, "panel", "panel"),
])
def test_what_gives_is_said_only_where_the_counts_settle_it(softening, parted, rows, split, why, gives) -> None:
    at = {"bond": {"softening": softening, "parted": parted, "length": 40.0}, "plies": [{"crack": crack, "through": through} for crack, through in rows],
          "delamination": {"softening": 0, "parted": split, "length": 100.0}}
    assert gives_of({"load": {"why": why}, "at_held": at}) == gives


def test_the_runs_go_two_at_a_time_once_the_stated_one_has_ended_and_a_fault_loses_only_its_own() -> None:
    now, most, lock = [0], [0], threading.Lock()

    def one(task):
        with lock:
            now[0] += 1
            most[0] = max(most[0], now[0])
        time.sleep(0.05)
        with lock:
            now[0] -= 1
        if task == ((STRENGTH, "low"),):
            raise ValueError("a fault")
        return run(100.0)

    runs = Beside(ranged(**TWO), None, {"units": "mm-MPa"}, one)
    runs.start()
    found = runs.finish()
    first = tasks_of(ranged(**TWO))
    assert [tuple(item["ends"].items()) for item in found[:4]] == first and most[0] == 2
    assert found[2]["refused"] == "the run stopped: a fault" and found[3]["held"] == 100.0
    assert len(found) == 8 and {item["which"] for item in found[4:]} == {"together"}  # no end was told from the other: every pairing is carried


def test_the_ends_together_are_known_only_once_every_value_has_been_moved_alone() -> None:
    held = {((ENERGY, "low"),): 80.0, ((ENERGY, "high"),): 120.0, ((STRENGTH, "low"),): 110.0, ((STRENGTH, "high"),): 90.0}

    def one(task):
        time.sleep(0.1 if task == ((STRENGTH, "high"),) else 0.0)
        return run(held.get(task, 70.0))

    runs = Beside(ranged(**TWO), None, {"units": "mm-MPa"}, one)
    runs.start()
    assert {tuple(item["ends"].values()) for item in runs.finish()[4:]} == {(one, other) for one in ("low", "high") for other in ("low", "high")}
    alone = Beside(ranged(), None, {"units": "mm-MPa"}, lambda task: run(100.0))
    assert len(alone.finish()) == 2  # one value: its two ends are all there is


def test_no_run_is_started_without_time_for_it_and_a_refusal_is_kept_in_words() -> None:
    options = {"units": "mm-MPa"}
    assert carry(ranged(), ((ENERGY, "low"),), time.time() + 1, options) == {"refused": "no time was left for it"}
    assert "elements" in carry(ranged(), ((ENERGY, "low"),), None, {**options, "most_elements": 20})["refused"]


def test_a_run_in_a_process_of_its_own_answers_and_one_stopped_leaves_none_going() -> None:
    case, options = ranged(), {"units": "mm-MPa", "most_elements": 20}
    runs = Beside(case, None, options)
    assert "elements" in runs._apart(((ENERGY, "low"),))["refused"] and not runs.running
    runs.stop()
    assert runs._apart(((ENERGY, "high"),)) == {"refused": "it was stopped"}


def test_the_command_carries_the_ends_beside_the_stated_repair_and_keeps_them(tmp_path, monkeypatch, answer) -> None:  # noqa: F811
    """The stated run is the small repair's own; the runs beside it are given, so what is checked is how `main` joins them."""
    held = plies_report(answer, "mm-MPa")["load"]["held"]
    given = {((ENERGY, "low"),): run(0.5 * held), ((ENERGY, "high"),): run(1.2 * held)}
    monkeypatch.setattr(repair_plies, "run_lower", lambda repair, **options: answer)
    monkeypatch.setattr(repair_range.Beside, "_apart", lambda self, task: given[task])
    path, progress = tmp_path / "repair.json", tmp_path / "progress.json"
    path.write_text(json.dumps(ranged()), encoding="utf-8")
    assert main([str(path), "--out", str(tmp_path), "--progress", str(progress), "--seconds", "600"]) == 0
    report = json.loads((tmp_path / "repair-plies.json").read_text(encoding="utf-8"))
    assert report["load"]["held"] == held and report["range"]["low"]["held"] == 0.5 * held
    assert f"go by the low load, {0.5 * held:.4g} N/mm" in report["headline"]
    assert report["headline"].startswith("With the adhesive's fracture energy in shear at its low value")  # the stated load comes after the one to go by
    assert "With its values as stated: " in report["headline"]
    assert json.loads(progress.read_text(encoding="utf-8"))["done"][-1] == "ends"
    assert main([str(path), "--out", str(tmp_path / "finer"), "--finer", "1"]) == 0
    finer = json.loads((tmp_path / "finer" / "repair-plies.json").read_text(encoding="utf-8"))
    assert finer["range"]["runs"] == [] and "did not carry them" in finer["headline"]


def test_an_earlier_parting_is_said_even_where_the_loads_hardly_move() -> None:
    early = {"load": 60.0, "after": 55.0}
    said = words(ranged(), run(100.0), [beside("low", 99.0, patch_off=early), beside("high", 101.0)])
    assert "do not decide it" in said or "does not decide it" in said
    assert "a value between them was not, and may hold less" in said and said.endswith("The earliest the patch starts to come off in any of these runs is between 55 and 60 N/mm.")
    said = words(ranged(), run(100.0, patch_off=early), [beside("low"), beside("high", 101.0)])  # the low refused
    assert "no low load is given" in said and "between 55 and 60 N/mm" in said


def test_the_ends_of_three_values_are_said_in_one_clean_list() -> None:
    case = ranged(**TWO, **{"adhesive.thickness": [0.05, 0.2]})
    said = ends_words(values_of(case), {ENERGY: "low", STRENGTH: "high", "adhesive.thickness": "high"})
    assert said == ("the adhesive's fracture energy in shear at its low, 1 N/mm, the adhesive's shear strength at its high, 40 MPa, "
                    "and the adhesive's thickness at its high, 0.2 mm,")


def test_a_low_load_that_is_only_what_its_mesh_gives_is_said_to_be() -> None:
    runs = [beside("low", 70.0, of_mesh=True), beside("high", 130.0)]
    assert "The low load is what its mesh gives, not a settled value" in words(ranged(), run(100.0), runs)
    assert "its mesh gives" not in words(ranged(), run(100.0, of_mesh=True), [beside("low", 70.0), beside("high", 130.0)])


def test_the_warning_over_the_middle_of_the_hole_gives_one_figure() -> None:
    """A run's own words and the range's are read in one answer: two worst cases in it would leave the lower one standing."""
    for said in (repair_plies.MIDDLE_BREAK_WORDS, repair_range.RANGE_MIDDLE_WORDS):
        assert "may be too high, by about 11 % in the worst case found so far and possibly by more: " in said


@pytest.mark.parametrize(("stated", "low", "high"), [(True, False, False), (False, True, False), (False, False, True)])
def test_a_range_warns_beside_its_loads_whichever_run_breaks_over_the_middle_of_the_hole(stated, low, high) -> None:
    """Any of the runs read high may hold less than the lowest one, so the warning is of both loads (ADR-0141 amendment 15)."""
    warned = "The low and the high load may be too high, by about 11 %"
    case = ranged()
    for loads in ((700.0, 1100.0), (990.0, 1010.0)):  # the value decides the load, then it does not
        runs = [beside("low", loads[0], middle_break=low), beside("high", loads[1], middle_break=high)]
        said = words(case, run(1000.0, middle_break=stated), runs)
        assert said.count(warned) == 1 and "not decide it" not in said
        assert warned not in words(case, run(1000.0), [beside("low", loads[0]), beside("high", loads[1])])
    assert words(case, run(1000.0, middle_break=stated), [beside("low", 700.0, middle_break=low), beside("high")]).count(warned) == (0 if high else 1)


def test_the_run_in_one_line_warns_once_where_the_range_gives_the_load(answer) -> None:  # noqa: F811
    """Of a stored range: a run of today never has the warning (ADR-0141 amendment 16)."""
    assert run_words(answer, "mm-MPa")["middle_break"] is False
    broken, report = {**run_words(answer, "mm-MPa"), "middle_break": True}, plies_report(answer, "mm-MPa")
    report["load"]["middle_break"] = True
    held = report["load"]["held"]
    for low in (0.7 * held, 0.99 * held):  # the range's loads come first, then the stated load alone with the range after it
        found = range_of(ranged(), broken, [beside("low", low), beside("high", 1.01 * held)])
        line = headline({**report, "range": found})
        assert line.count("The low and the high load may be too high") == 1
        assert line.count("This load may be too high") == (0 if low < 0.9 * held else 1)
