"""A repair carried at the low and the high it states for the values nobody measured (ADR-0141 amendment 14): which runs are made, what
the low and the high load are taken from, what a run cut by its time or refused may and may not say, and the words."""

from __future__ import annotations

import copy
import json
import threading
import time

import pytest
from anisotropy_fea import repair_plies, repair_range
from anisotropy_fea.repair_plies import main, plies_report
from anisotropy_fea.repair_range import Beside, carry, gives_of, is_open, range_of, range_words, run_words, tasks_of, typical_words, values_of
from test_repair_plies import SMALL, answer  # noqa: F401 - the small repair and its one run, made once

ENERGY, STRENGTH = "adhesive.shear_energy", "adhesive.shear_strength"


def ranged(**ends) -> dict:
    return {**copy.deepcopy(SMALL), "range": ends or {ENERGY: [1.0, 4.0]}}


TWO = {ENERGY: [1.0, 4.0], STRENGTH: [20.0, 40.0]}


def run(held: float, not_held: float | None = 0.0, **more) -> dict:
    """A run's words with round numbers: closed one above what it held, unless `not_held` is None (its time came)."""
    return {"held": held, "not_held": None if not_held is None else held + 1, "ended": "closed" if not_held is not None else "time",
            "why": "held", "gives": "bond", "onset": 50.0, "patch_off": None, "of_mesh": False, "elements": 10, "element_size": 1.0, "seconds": 1.0} | more


def beside(which: str, held: float | None = None, path: str | None = None, **more) -> dict:
    return {"which": which, "path": path, **({"refused": "the panel is too short"} if held is None else run(held, **more))}


def words(case: dict, stated: dict, runs: list[dict]) -> str:
    return range_words({"units": {"force": "N/mm"}, "range": range_of(case, stated, runs)})


def test_the_runs_are_the_low_the_high_and_each_value_alone_only_where_two_have_a_range() -> None:
    assert tasks_of(ranged()) == [("low", None), ("high", None)]
    assert tasks_of(ranged(**TWO)) == [("low", None), ("high", None), ("alone", ENERGY), ("alone", STRENGTH)]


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


def test_a_run_cut_by_its_time_is_the_low_load_only_where_it_is_the_low_values_own() -> None:
    cut = range_of(ranged(), run(100.0), [beside("low", 60.0, not_held=None), beside("high", 110.0)])
    assert cut["low"]["held"] == 60.0 and cut["low"]["open"]  # all that is known of the low values: never the stated load instead
    late = range_of(ranged(), run(100.0), [beside("low", 90.0), beside("high", 40.0, not_held=None)])
    assert late["low"]["held"] == 90.0  # a run hardly begun says nothing of the lowest
    assert "does not say whether its values would lower it" in words(ranged(), run(100.0), [beside("low", 90.0), beside("high", 40.0, not_held=None)])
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


def test_without_the_run_at_the_low_values_no_low_load_is_given() -> None:
    runs = [beside("low"), beside("high", 130.0)]
    found = range_of(ranged(), run(100.0), runs)
    assert found["low"] is None and found["moves"] is None and found["decides"] == []
    said = words(ranged(), run(100.0), runs)
    assert "was not carried (the panel is too short)" in said and "may carry less than the load above" in said


def test_of_several_values_the_one_that_moves_the_load_most_alone_is_named() -> None:
    runs = [beside("low", 60.0), beside("high", 120.0), beside("alone", 92.0, ENERGY), beside("alone", 70.0, STRENGTH)]
    assert range_of(ranged(**TWO), run(100.0), runs)["decides"] == [STRENGTH, ENERGY]
    assert "rests most on the adhesive's shear strength" in words(ranged(**TWO), run(100.0), runs)
    unseen = [beside("low", 60.0), beside("high", 120.0), beside("alone", 60.0, ENERGY, not_held=None), beside("alone", None, STRENGTH)]
    assert range_of(ranged(**TWO), run(100.0), unseen)["decides"] == []  # a run cut, or one not carried, names nothing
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
        if task == ("alone", ENERGY):
            raise ValueError("a fault")
        return run(100.0)

    runs = Beside(ranged(**TWO), None, {"units": "mm-MPa"}, one)
    runs.start()
    found = runs.finish()
    assert [(item["which"], item["path"]) for item in found] == tasks_of(ranged(**TWO)) and most[0] == 2
    assert found[2]["refused"] == "the run stopped: a fault" and found[3]["held"] == 100.0


def test_no_run_is_started_without_time_for_it_and_a_refusal_is_kept_in_words() -> None:
    options = {"units": "mm-MPa"}
    assert carry(ranged(), ("low", None), time.time() + 1, options) == {"refused": "no time was left for it"}
    assert "elements" in carry(ranged(), ("low", None), None, {**options, "most_elements": 20})["refused"]


def test_a_run_in_a_process_of_its_own_answers_and_one_stopped_leaves_none_going() -> None:
    case, options = ranged(), {"units": "mm-MPa", "most_elements": 20}
    runs = Beside(case, None, options)
    assert "elements" in runs._apart(("low", None))["refused"] and not runs.running
    runs.stop()
    assert runs._apart(("high", None)) == {"refused": "it was stopped"}


def test_the_command_carries_the_ends_beside_the_stated_repair_and_keeps_them(tmp_path, monkeypatch, answer) -> None:  # noqa: F811
    """The stated run is the small repair's own; the runs beside it are given, so what is checked is how `main` joins them."""
    held = plies_report(answer, "mm-MPa")["load"]["held"]
    given = {("low", None): run(0.5 * held), ("high", None): run(1.2 * held)}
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
    assert said.endswith("The earliest the patch starts to come off in any of these runs is between 55 and 60 N/mm.")
    said = words(ranged(), run(100.0, patch_off=early), [beside("low"), beside("high", 101.0)])  # the low refused
    assert "no low load is given" in said and "between 55 and 60 N/mm" in said
