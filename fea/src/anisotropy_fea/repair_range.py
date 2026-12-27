"""A repair carried at the low and the high its file states for the values nobody measured (ADR-0141 amendment 14).

The repair as stated is carried as ever (`repair_plies.run_lower`). Beside it the same repair is carried with each ranged value alone at
its low and alone at its high, the others as stated, which finds the end at which it holds less: that end is found and never assumed,
since a thicker or a stiffer bond, or a stronger plane between plies (ADR-0200 amendment 2), can lower the load. Where two or more
values have a range, it is then carried at every combination of their ends: which end of one value holds less can change with the
others (a weak glue holds less between strong fibres, a strong one between weak fibres). The combination of the ends that held less
goes first, then that of the ends that held more, then the rest. Each run is a repair of its own, on elements no longer than the
stated repair's, so a load does not move because its mesh was coarser. The low load is the lowest of the runs made, and is called no
more than that: a value between its ends may hold less still. There is none unless every run at the ends found to hold less was
carried, and where another combination of the ends was not, the words say so.

Two runs go at a time, each in a process of its own, within the one time the job is given. A run cut by that time holds at least its
load. The low load counts the stated run and those at the ends that hold less even when cut, since what they held is all that is known
of them; another run cut below the rest says nothing of the lowest, and is left out of it and named.
"""

from __future__ import annotations

import itertools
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
MOST_CORNERS = 16  # combinations of the ends: more would not be made in any job's time
ENDS = ("low", "high")
Task = tuple[tuple[str, str], ...]  # the ranged values a run moves, each (path, "low" or "high"); the others are as stated


def tasks_of(case: dict) -> list[Task]:
    """The first runs beside the stated one: each ranged value alone at its low and at its high."""
    return [((item["path"], end),) for item in repair_ends(case) for end in ENDS]


def surely_less(one: dict, other: dict) -> bool:
    """Whether a run carries less than another: a load it was seen not to hold is one the other held."""
    return ("refused" not in one and "refused" not in other and one["not_held"] is not None and one["why"] != "solves"
            and one["not_held"] <= other["held"])


def corners(case: dict, done: dict[Task, dict], *, less: bool) -> list[Task]:
    """The runs with every ranged value at the end that held less (or more) when it was moved alone. A value whose ends held the same,
    within what the runs tell apart, or were not both carried, takes both ends, one run for each. None where that is too many."""
    refused = {"refused": ""}
    takes = []
    for item in repair_ends(case):
        low, high = (done.get(((item["path"], end),), refused) for end in ENDS)
        found = ENDS if surely_less(low, high) else ENDS[::-1] if surely_less(high, low) else None
        takes.append(ENDS if found is None else (found[0 if less else 1],))
        if 2 ** sum(len(one) == 2 for one in takes) > MOST_CORNERS:
            return []
    paths = [item["path"] for item in repair_ends(case)]
    return [tuple(zip(paths, chosen)) for chosen in itertools.product(*takes)]


def together(case: dict, done: dict[Task, dict]) -> list[Task]:
    """The runs with every ranged value moved at once, once each has been moved alone: the ends found to hold less, then those found to
    hold more, then every other combination of the ends where they are not more than `MOST_CORNERS`."""
    paths = [item["path"] for item in repair_ends(case)]
    every = [tuple(zip(paths, chosen)) for chosen in itertools.product(ENDS, repeat=len(paths))] if 2 ** len(paths) <= MOST_CORNERS else []
    ahead = corners(case, done, less=True) + corners(case, done, less=False) + every
    return [task for task in dict.fromkeys(ahead) if task not in done]


def run_of(case: dict, task: Task, words: dict) -> dict:
    """A run as the report keeps it: `which` is "low" or "high" for one value moved alone, with its `path` where others have a range too,
    or "together" for all of them moved, and `ends` the end of each value moved."""
    if len(task) > 1:
        return {"which": "together", "path": None, "ends": dict(task), **words}
    path, end = task[0]
    return {"which": end, "path": path if len(repair_ends(case)) > 1 else None, "ends": dict(task), **words}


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
    softening, where the patch starts to come off, whether the load is only what its mesh gives, and whether it may read high for a break
    over the middle of the hole (ADR-0141 amendment 15)."""
    from .repair_plies import plies_report

    report = plies_report(answer, units)
    load, found = report["load"], report["unsettled"]
    off = report["patch_off"] if "patch_off" in report else next((one for one in report["order"] if one["what"] == "bond_parts"), None)
    onset = report["onset"]
    softens = min([onset["load"]] + ([onset["beside"]["load"]] if "beside" in onset else []))
    return {"held": load["held"], "not_held": load["not_held"], "ended": report["ended"], "why": load["why"], "gives": gives_of(report),
            "onset": softens if onset["known"] else None, "patch_off": None if off is None else {"load": off["load"], "after": off["after"]},
            "of_mesh": bool(found.get("break_set") or found.get("crack_strength_share", 1.0) < 1), "middle_break": load["middle_break"], "elements": report["model"]["elements"],
            "element_size": report["model"]["element_size"], "seconds": report["model"]["seconds"]}


def carry(case: dict, task: Task, until: float | None, options: dict) -> dict:
    """One of the runs: its words, or why it could not be carried. `until` is the clock time (`time.time`) it must end by."""
    from .repair_plies import run_lower

    try:
        seconds = None if until is None else until - time.time()
        if seconds is not None and seconds < LEAST_SECONDS:
            return {"refused": "no time was left for it"}
        repair, _ = repair_from_dict(at_ends(case, {path: ENDS.index(end) for path, end in task}))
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
        self.busy, self.planned = 0, False  # the runs going, and whether those at the ends together have been added
        self.lock, self.stopped = threading.Condition(), False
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
                while not self.stopped and not self.left and self.busy and not self.planned:
                    self.lock.wait()  # which end holds less is known once every value has been moved alone
                if not self.stopped and not self.left and not self.planned:
                    self.planned = True
                    self.left.extend(together(self.case, self.done))
                    self.lock.notify_all()
                if self.stopped or not self.left:
                    return
                task = self.left.popleft()
                self.busy += 1
            try:
                found = self.one(task)
            except Exception as error:  # a fault of ours in one of these runs does not lose the stated run's answer
                found = {"refused": f"the run stopped: {error}"}
            with self.lock:
                self.done[task] = found
                self.busy -= 1
                self.lock.notify_all()

    def start(self) -> None:
        thread = threading.Thread(target=self._work, daemon=True)
        self.threads.append(thread)
        thread.start()

    def finish(self) -> list[dict]:
        """Every run (`run_of`), each value's own first, with its words or with why it was not carried."""
        self.start()
        for thread in self.threads:
            thread.join()
        first = tasks_of(self.case)
        return [run_of(self.case, task, self.done[task]) for task in first + [task for task in self.done if task not in first]]

    def stop(self) -> None:
        with self.lock:
            self.stopped = True
            self.lock.notify_all()
            for process in list(self.running):
                process.terminate()


def is_open(run: dict) -> bool:
    """Whether a run ended before the load it holds and the one it does not were brought near: what it held is then the least it carries."""
    return run["not_held"] is None or run["why"] == "solves" or run["ended"] != "closed"


def range_of(case: dict, stated: dict, runs: list[dict]) -> dict:
    """The report's `range`: the ranged `values`; the `runs`; the `low` and the `high` load with the run each is of; `moves`, their
    spread over the stated load; `missed`, how many combinations of the ends are not known to hold the low load, their run not made or cut
    below it; `decides`, the values that on their own move the load by more than `MOVES`, the most first; the lowest load at which
    any run's bond first parts (`patch_off`) and at which any first softens (`onset`); and
    `middle_break`, whether any run carried breaks over the middle of the hole, so that each load may read high. `stated` is the stated run's words. With no
    `runs` (a finer mesh) it lists the values alone; unless every run at the ends that hold less was carried there is no `low`."""
    out = {"values": values_of(case), "runs": runs, "low": None, "high": None, "moves": None, "missed": 0, "decides": [], "patch_off": None, "onset": None, "middle_break": False}
    if not runs:
        return out
    done = {tuple(run["ends"].items()): run for run in runs}
    worst = corners(case, done, less=True)
    at_ends_all = [run for run in runs if len(run["ends"]) == len(out["values"]) and "refused" not in run]
    combinations = 2 ** len(out["values"])
    carried = [{"which": "stated", "path": None, "ends": {}, **stated}] + [run for run in runs if "refused" not in run]

    def of(run: dict) -> dict:
        return {"held": run["held"], "which": run["which"], "path": run["path"], "ends": run["ends"], "open": is_open(run), "of_mesh": run["of_mesh"]}

    out["middle_break"] = any(run["middle_break"] for run in carried)
    high = max(carried, key=lambda run: run["held"])
    beyond = [run for run in carried if is_open(run) and (run["not_held"] is None or run["why"] == "solves" or run["not_held"] > high["held"])]
    out["high"] = {**of(high), "open": bool(beyond) or len(at_ends_all) < combinations}  # a run cut, or not made, may hold more than the most any was seen to
    if worst and all("refused" not in done.get(task, {"refused": ""}) for task in worst):
        lowest = min((run for run in carried if run["which"] == "stated" or tuple(run["ends"].items()) in worst or not is_open(run)), key=lambda run: run["held"])
        out["low"] = of(lowest)
        out["moves"] = (high["held"] - lowest["held"]) / stated["held"]
        out["missed"] = combinations - sum(run["held"] >= lowest["held"] for run in at_ends_all)
    if len(out["values"]) == 1:
        out["decides"] = [out["values"][0]["path"]] if (out["moves"] or 0) > MOVES else []
    elif not is_open(stated):
        spread = []
        for path in (item["path"] for item in out["values"]):
            loads = [stated["held"]] + [run["held"] for run in carried if run["path"] == path and not is_open(run)]
            spread.append(((max(loads) - min(loads)) / stated["held"], path))
        out["decides"] = [path for moved, path in sorted(spread, key=lambda one: -one[0]) if moved > MOVES]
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


def ends_words(values: list[dict], ends: dict[str, str]) -> str:
    """The ends a run took, in words: "the adhesive's thickness at its high, 0.8 mm, and the laminate's ... at its low, 200 MPa,"."""
    said = [f"{item['name']} at its {ends[item['path']]}, {item[ends[item['path']]]:.4g} {item['unit']}" for item in values if item["path"] in ends]
    return ", and ".join(([", ".join(said[:-1])] if len(said) > 1 else []) + said[-1:]) + ","


# said of a range's loads where any of its runs breaks over the middle of the hole (`MIDDLE_BREAK_WORDS` of the run itself, ADR-0141 amendment 15):
# a run read high may hold less than the one called the lowest, so neither load is free of it. A stored range's only: a run of today is carried
# on in the whole slice (amendment 16)
RANGE_MIDDLE_WORDS = ("The low and the high load may be too high, by about 11 % in the worst case found so far and possibly by more: in at least one of these "
                      "runs the repair breaks over the middle of the hole, where the model these runs used gave a break more energy than it has. Carry the repair again for corrected loads.")


def missed_words(found: dict) -> str:
    """Said wherever a load to go by is, when some combination of the ends is not known to hold it: `missed`."""
    count, of = found["missed"], 2 ** len(found["values"])
    return "" if not count else f" {count} of the {of} combinations of the lows and the highs {'was' if count == 1 else 'were'} not carried that far, and may hold less."


def range_words(report: dict) -> str:
    """The low and the high load in words, before the stated run's: what each is of, and, where they differ by more than `MOVES`, the
    low one as the load to go by until the value it rests on is measured. The typical values' words for a repair that states no range."""
    found = report.get("range")
    if not found:
        return typical_words(report)
    values, force = found["values"], report["units"]["force"]
    names = [item["name"] for item in values]
    one = len(values) == 1
    if not found["runs"]:
        return (f"The repair states a low and a high for {listed(names)}; this run did not carry them, so its load is of the "
                f"value{'' if one else 's'} as stated alone.")
    low, high = found["low"], found["high"]

    def carries(run: dict) -> str:
        if "refused" in run:
            return f"it was not carried ({run['refused']})"
        return f"the slice carries {'at least ' if is_open(run) else ''}{run['held']:.4g} {force}"

    if one:
        value, runs = values[0], {run["which"]: run for run in found["runs"]}
        line = f"With {names[0]} " + ", and ".join(f"at its {end} value, {value[end]:.4g} {value['unit']}, {carries(runs[end])}" for end in ENDS) + "."
    else:
        moved = [run for run in found["runs"] if run["which"] == "together"]
        kept = sorted((run for run in moved if "refused" not in run), key=lambda run: run["held"])
        line = f"{listed(names)} were each moved to their low and their high alone, then all together: "
        line += f"{len(kept)} of the {2 ** len(values)} combinations of those ends {'was' if len(kept) == 1 else 'were'} carried."
        line = line[0].upper() + line[1:]
        said = ([next(run for run in moved if "refused" in run)] if low is None and len(kept) < len(moved) else []) + kept[:1] + kept[1:][-1:]
        line += "".join(f" With {ends_words(values, run['ends'])} {carries(run)}." for run in said)
        if not moved:
            line += " Too many of them did not show which of their ends holds less, so they were not carried together."
    off, early = found["patch_off"], ""
    if off is not None:  # said however little the loads move: the patch may start to come off earlier than with the values as stated
        when = f"at {off['load']:.4g}" if off["after"] is None else f"between {off['after']:.4g} and {off['load']:.4g}"
        early = f" The earliest the patch starts to come off in any of these runs is {when} {force}."
    middle = f" {RANGE_MIDDLE_WORDS}" if found["middle_break"] else ""
    if low is None:
        return f"{line} Not every run the low load needs was made: no low load is given, and the repair may carry less than the load above.{middle}{early}"
    moves = found["moves"]
    if any("refused" not in run and is_open(run) and run["held"] < low["held"] for run in found["runs"]):
        line += " A run whose time came below that load does not say whether its values would lower it."
    only = " Only the low and the high were" if one else " Only the lows and the highs were"
    only += f" carried: {'a value' if one else 'values'} between them {'was' if one else 'were'} not, and may hold less." + missed_words(found)
    if low["of_mesh"]:
        only = " The low load is what its mesh gives, not a settled value, and may read high." + only
    only = middle + only
    if moves <= MOVES:  # and with every combination of the ends carried: said of these runs, which are all that is known
        return (f"{line} The highest load of these runs is {moves:.1%} of the load above the lowest"
                + (f", so in them {'that value does' if one else 'those values do'} not decide it." if not high["open"] and not found["missed"] and not middle else ".") + only + early)
    least = "at least " if low["open"] else ""
    of = ", the lowest with the values as stated" if low["which"] == "stated" else ""
    if low["path"] is not None:
        of = f", the lowest with {ends_words(values, low['ends'])} the rest as stated"
    line += f" The loads run from {least}{low['held']:.4g} to {'at least ' if high['open'] else ''}{high['held']:.4g} {force}{of}."
    by_path = {item["path"]: item["name"] for item in values}
    if one:
        line += f" The load rests on {names[0]}: until it is measured, go by the low load, {least}{low['held']:.4g} {force}, the lowest of the runs made."
    elif found["decides"]:
        line += f" It rests most on {by_path[found['decides'][0]]}: until that is measured, go by the low load, {least}{low['held']:.4g} {force}, the lowest of the runs made."
    else:
        line += f" No one of them was seen to decide it alone: until they are measured, go by the low load, {least}{low['held']:.4g} {force}, the lowest of the runs made."
    return line + only + early


def typical_words(report: dict) -> str:
    """Said where a repair worked with the library's typical values of its adhesive (ADR-0240) states no range for them."""
    names = report.get("typical")
    return "" if not names else (f"The adhesive's values are the typical ones published for {listed(names)}, not measured on this repair: state a low and a high "
                                 "beside them to see how far the load moves.")
