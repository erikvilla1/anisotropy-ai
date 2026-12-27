"""A repair carried at the low and the high its file states for the values nobody measured (ADR-0141 amendment 14).

The repair as stated is carried as ever (`repair_plies.run_lower`). Beside it the same repair is carried with every ranged value
at its low, then with every one at its high, and, where two or more values have a range, with each alone at its low, which names
the one the load rests on. Each is a repair of its own, on elements no longer than the stated repair's, so a load does not move
because its mesh was coarser. The loads need not come in the order of the values: a weaker bond between plies can hold more
(ADR-0200 amendment 2), so the low load is the lowest any of the runs held.

Two runs go at a time, each in a process of its own, within the one time the job is given. A run cut by that time holds at least its
load. The low load counts the stated run and the one at the low values even when cut, since what they held is all that is known of
them; another run cut below the rest says nothing of the lowest, and is left out of it and named.
"""

from __future__ import annotations

import multiprocessing
import os
import threading
import time
from collections import deque
from collections.abc import Callable

from anisotropy_engine.repair.changes import FILE_KINDS
from anisotropy_engine.repair.description import RepairError
from anisotropy_engine.repair.ranges import at_ends, repair_ends
from anisotropy_engine.repair.repair_file import repair_from_dict
from anisotropy_engine.units import UNIT_SYSTEMS

from .bond_solver import BondError
from .repair_bond import BondRunError
from .repair_shape import ShapeError

MOVES = 0.05  # of the stated load: a spread of the loads past this is one the ranged values decide
BENDS = ("shear_yield", "shear_softening")  # a ply's shear yielding and softening (ADR-0203): no crack, and no failure
LEAST_SECONDS = 5.0  # a run given less than this is not started: it would not reach its first softening
ONE_THREAD = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")  # the solver has two cores, and two runs go at a time
Task = tuple[str, str | None]  # ("low", None), ("high", None) or ("alone", the path of the one value at its low)


def tasks_of(case: dict) -> list[Task]:
    """The runs beside the stated one, the one that matters most first: the time may not reach the last."""
    paths = [item["path"] for item in repair_ends(case)]
    return [("low", None), ("high", None)] + ([("alone", path) for path in paths] if len(paths) > 1 else [])


def values_of(case: dict) -> list[dict]:
    """The ranged values as the report lists them, each with its unit's label in the repair's own system."""
    system = UNIT_SYSTEMS[case["units"]]

    def unit(path: str) -> str:
        table, key = path.split(".", 1)
        return system[FILE_KINDS[table][key]][1]

    return [{**item, "unit": unit(item["path"])} for item in repair_ends(case)]


def gives_of(report: dict) -> str | None:
    """What a run's own counts at the largest load held say gives. `bond` where some of it has parted and no ply has begun to fail,
    `both` where one has. With none parted, `plies` where fibres are broken through, where the patch's plies have parted from each
    other, or where the bond is nowhere past its strength. Where the plies are only cracked and some of the bond is past its strength,
    a crack along the fibres is no proof that the plies let go, nor is a bond still holding proof that it does not: `unsettled`.
    None where nothing had begun to fail but the bond's softening; a ply's shear yielding or softening is not a failure."""
    at = report["at_held"]
    bond, split = at["bond"], at.get("delamination", {}).get("parted", 0) > 0
    begun = [row for row in at["plies"] if row["crack"] not in BENDS]
    if report["load"]["why"] == "panel":
        return "panel"
    if bond["parted"] > 1e-9 * bond["length"]:
        return "both" if begun or split else "bond"
    if not begun and not split:
        return None
    through = any(row["through"] > 0 for row in begun if row["crack"] not in ("matrix", "shear"))
    return "plies" if split or through or bond["softening"] <= 1e-9 * bond["length"] else "unsettled"


def run_words(answer, units: str) -> dict:
    """What a run says of its load, in the given units: the load held and the one not held, how the search ended, what gives, the first
    softening, where the patch starts to come off, and whether the load is only what its mesh gives."""
    from .repair_plies import plies_report

    report = plies_report(answer, units)
    load, found = report["load"], report["unsettled"]
    off = report["patch_off"] if "patch_off" in report else next((one for one in report["order"] if one["what"] == "bond_parts"), None)
    onset = report["onset"]
    softens = min([onset["load"]] + ([onset["beside"]["load"]] if "beside" in onset else []))
    return {"held": load["held"], "not_held": load["not_held"], "ended": report["ended"], "why": load["why"], "gives": gives_of(report),
            "onset": softens if onset["known"] else None, "patch_off": None if off is None else {"load": off["load"], "after": off["after"]},
            "of_mesh": bool(found.get("break_set") or found.get("crack_strength_share", 1.0) < 1), "elements": report["model"]["elements"],
            "element_size": report["model"]["element_size"], "seconds": report["model"]["seconds"]}


def carry(case: dict, task: Task, until: float | None, options: dict) -> dict:
    """One of the runs: its words, or why it could not be carried. `until` is the clock time (`time.time`) it must end by."""
    from .repair_plies import run_lower

    which, path = task
    try:
        seconds = None if until is None else until - time.time()
        if seconds is not None and seconds < LEAST_SECONDS:
            return {"refused": "no time was left for it"}
        repair, _ = repair_from_dict(at_ends(case, 1 if which == "high" else 0, None if path is None else (path,)))
        return run_words(run_lower(repair, seconds=seconds, **options), options["units"])
    except (BondRunError, BondError, RepairError, ShapeError) as error:
        return {"refused": (str(error).splitlines() or [type(error).__name__])[0].rstrip(".")}


def _send(pipe, *args) -> None:
    pipe.send(carry(*args))
    pipe.close()


class Beside:
    """The runs beside the stated one: one at a time while that one is carried in this process (`start`), two at a time once it has
    ended (`finish`), and none left running when it is refused (`stop`)."""

    def __init__(self, case: dict, until: float | None, options: dict, one: Callable[[Task], dict] | None = None):
        self.case, self.until, self.options = case, until, options
        self.one = one or self._apart
        self.left, self.done, self.running = deque(tasks_of(case)), {}, set()
        self.lock, self.stopped = threading.Lock(), False
        self.threads: list[threading.Thread] = []

    def _apart(self, task: Task) -> dict:
        """`carry` in a process of its own, on one thread of the solver's libraries."""
        context = multiprocessing.get_context("spawn")  # a fork would copy the solver's threads half way through their work
        here, there = context.Pipe(duplex=False)
        process = context.Process(target=_send, args=(there, self.case, task, self.until, self.options), daemon=True)
        with self.lock:
            if self.stopped:
                return {"refused": "it was stopped"}
            before = {name: os.environ.get(name) for name in ONE_THREAD}
            os.environ.update(dict.fromkeys(ONE_THREAD, "1"))  # read as the new process loads its libraries, so set before it starts
            try:
                process.start()
            finally:
                for name, value in before.items():
                    os.environ.pop(name) if value is None else os.environ.__setitem__(name, value)
            self.running.add(process)
        there.close()
        try:
            return here.recv()
        except EOFError:
            return {"refused": "the run stopped before it answered"}
        finally:
            process.join()
            self.running.discard(process)

    def _work(self) -> None:
        while True:
            with self.lock:
                if self.stopped or not self.left:
                    return
                task = self.left.popleft()
            try:
                found = self.one(task)
            except Exception as error:  # a fault of ours in one of these runs does not lose the stated run's answer
                found = {"refused": f"the run stopped: {error}"}
            self.done[task] = found

    def start(self) -> None:
        thread = threading.Thread(target=self._work, daemon=True)
        self.threads.append(thread)
        thread.start()

    def finish(self) -> list[dict]:
        """Every run in the order of `tasks_of`, each {which, path} with its words or with why it was not carried."""
        self.start()
        for thread in self.threads:
            thread.join()
        return [{"which": which, "path": path, **self.done[(which, path)]} for which, path in tasks_of(self.case)]

    def stop(self) -> None:
        with self.lock:
            self.stopped = True
            for process in list(self.running):
                process.terminate()


def is_open(run: dict) -> bool:
    """Whether a run ended before the load it holds and the one it does not were brought near: what it held is then the least it carries."""
    return run["not_held"] is None or run["why"] == "solves" or run["ended"] != "closed"


def range_of(case: dict, stated: dict, runs: list[dict]) -> dict:
    """The report's `range`: the ranged `values`; the `runs`; the `low` and the `high` load with the run each is of; `moves`, their
    spread over the stated load; `decides`, the values whose own low moves the load by more than `MOVES`, the most first; the lowest load at which
    any run's bond first parts (`patch_off`) and at which any first softens (`onset`). `stated` is the stated run's words. With no
    `runs` (a finer mesh) it lists the values alone; without the run at the low values there is no `low`."""
    out = {"values": values_of(case), "runs": runs, "low": None, "high": None, "moves": None, "decides": [], "patch_off": None, "onset": None}
    carried = [{"which": "stated", "path": None, **stated}] + [run for run in runs if "refused" not in run]
    low_run = next((run for run in carried if run["which"] == "low"), None)
    if not runs:
        return out

    def of(run: dict) -> dict:
        return {"held": run["held"], "which": run["which"], "path": run["path"], "open": is_open(run), "of_mesh": run["of_mesh"]}

    high = max(carried, key=lambda run: run["held"])
    beyond = [run for run in carried if is_open(run) and (run["not_held"] is None or run["why"] == "solves" or run["not_held"] > high["held"])]
    out["high"] = {**of(high), "open": bool(beyond)}  # a run its time cut may hold more than the most any was seen to hold
    counted = [run for run in carried if run["which"] in ("stated", "low") or not is_open(run)]
    lowest = min(counted, key=lambda run: run["held"])
    if low_run is not None:
        out["low"] = of(lowest)
        out["moves"] = (high["held"] - lowest["held"]) / stated["held"]
    if len(out["values"]) == 1:
        out["decides"] = [out["values"][0]["path"]] if (out["moves"] or 0) > MOVES else []
    elif not is_open(stated):
        alone = [(abs(run["held"] - stated["held"]) / stated["held"], run["path"]) for run in carried if run["which"] == "alone" and not is_open(run)]
        out["decides"] = [path for moved, path in sorted(alone, key=lambda one: -one[0]) if moved > MOVES]
    parts = [run["patch_off"] for run in carried if run["patch_off"] is not None]
    if parts:
        load = min(one["load"] for one in parts)
        after = min(one["load"] if one["after"] is None else one["after"] for one in parts)
        out["patch_off"] = {"load": load, "after": after if after < load else None}
    softens = [run["onset"] for run in carried if run["onset"] is not None]
    out["onset"] = min(softens) if softens else None
    return out


def decides(report: dict) -> bool:
    """Whether the ranged values decide the load: its low load was worked, and the loads spread by more than `MOVES`."""
    found = report.get("range") or {}
    return found.get("low") is not None and found["moves"] > MOVES


def listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def range_words(report: dict) -> str:
    """The low and the high load in words, after the stated run's: what each is of, and, where they differ by more than `MOVES`, the
    low one as the load to go by until the value it rests on is measured. Empty for a repair that states no range."""
    found = report.get("range")
    if not found:
        return typical_words(report)
    values, force = found["values"], report["units"]["force"]
    names = [item["name"] for item in values]
    one = len(values) == 1
    if not found["runs"]:
        return (f"The repair states a low and a high for {listed(names)}; this run did not carry them, so its load is of the "
                f"value{'' if one else 's'} as stated alone.")
    runs = {(run["which"], run["path"]): run for run in found["runs"]}

    def said(which: str) -> str:
        run, value = runs[(which, None)], values[0]
        at = (f"at its {which} value, {value[which]:.4g} {value['unit']}," if one else f"at their {which} values")
        if "refused" in run:
            return f"{at} it was not carried ({run['refused']})"
        return f"{at} the slice carries {'at least ' if is_open(run) else ''}{run['held']:.4g} {force}"

    line = f"With {names[0] if one else listed(names) + ' all'} {said('low')}, and {said('high')}."
    off, early = found["patch_off"], ""
    if off is not None:  # said however little the loads move: the patch may start to come off earlier than with the values as stated
        when = f"at {off['load']:.4g}" if off["after"] is None else f"between {off['after']:.4g} and {off['load']:.4g}"
        early = f" The earliest the patch starts to come off in any of these runs is {when} {force}."
    if found["low"] is None:
        return (f"{line} The load as stated therefore rests on {'a value' if one else 'values'} whose low was not worked: "
                f"no low load is given, and the repair may carry less than the load above.{early}")
    low, moves = found["low"], found["moves"]
    cut = [run for run in found["runs"] if "refused" not in run and is_open(run) and run["held"] < low["held"]]
    if cut:
        line += " A run whose time came below that load does not say whether its values would lower it."
    if moves <= MOVES:
        sure = "refused" not in runs[("high", None)] and not is_open(runs[("high", None)])
        return (f"{line} The highest load of these runs is {moves:.1%} of the load above the lowest"
                + (f", so {'that value does' if one else 'those values do'} not decide it." if sure else ".") + early)
    least = "at least " if low["open"] else ""
    line += (f" The loads run from {least}{low['held']:.4g} to {'at least ' if found['high']['open'] else ''}{found['high']['held']:.4g} {force}"
             + (", the lowest with the values as stated" if low["which"] == "stated" else "") + ".")
    by_path = {item["path"]: item["name"] for item in values}
    if one:
        line += f" The load rests on {names[0]}: until it is measured, go by the low load, {least}{low['held']:.4g} {force}."
    elif found["decides"]:
        line += (f" It rests most on {by_path[found['decides'][0]]}: until that is measured, go by the low load, {least}{low['held']:.4g} {force}.")
    else:
        line += f" No one of them was seen to decide it alone: until they are measured, go by the low load, {least}{low['held']:.4g} {force}."
    return line + early


def typical_words(report: dict) -> str:
    """Said where a repair worked with the library's typical values of its adhesive (ADR-0240) states no range for them."""
    names = report.get("typical")
    return "" if not names else (f"The adhesive's values are the typical ones published for {listed(names)}, not measured on this repair: state a low and a high "
                                 "beside them to see how far the load moves.")
