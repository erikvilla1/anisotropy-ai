"""Runs one part of a test suite, so CI can run the parts side by side on several runners (ADR-0114 amendment 9).

A pytest plugin. The fea job loads it with PYTHONPATH=../scripts:

    uv run pytest -p ci_test_shard --shard 2/3 --shard-times times.json -n auto --dist loadfile tests ../engine/tests

pytest collects every test as it always does, and the plugin then keeps the tests of the files that belong to part 2 of 3. So the parts
are cut from pytest's own list: a test file pytest finds is in exactly one part, whatever its name or folder, and no second list of
files can fall behind. A file's tests stay together, as `--dist loadfile` keeps them together on one worker.

The parts are balanced by a record of the last run, ci-test-durations.json beside this file, in two passes:

1. The files that needed a gigabyte of memory or more go first, the largest first, each to the part holding the least memory so far.
   Three test files need 7 to 10 GB each for a moment; two of them at once on one 16 GB runner end its worker.
2. Every other file goes longest first to the part with the least time so far. A file the record does not name counts as a file of
   median length, so a new test file needs no entry.

The record only balances the parts; a wrong or missing entry makes one part slower or tighter on memory, never a test unrun.

`--shard-times FILE` writes the seconds each file took in this run and the memory of each that needed a gigabyte or more. To renew the
record from a CI run, download the three fea-test-times files of a green Tests run on main and join them:

    python3 scripts/ci_test_shard.py times-1.json times-2.json times-3.json
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORD = Path(__file__).with_name("ci-test-durations.json")
HEAVY_MB = 1024  # a file that needed this much memory is recorded, and spread over the parts by memory before anything else


def assign(files, seconds: dict[str, float], megabytes: dict[str, float], parts: int) -> dict[str, int]:
    """Which part (1 to `parts`) runs each test file. Ties go by name and by part number, so every runner works out the same answer
    from the same files in any order."""
    files = sorted(set(files))
    known = [seconds[name] for name in files if name in seconds]
    unknown = statistics.median(known) if known else 1.0
    cost = {name: float(seconds.get(name, unknown)) for name in files}
    heavy = [name for name in files if megabytes.get(name, 0) >= HEAVY_MB]
    load, memory, plan = [0.0] * parts, [0.0] * parts, {}
    for name in sorted(heavy, key=lambda name: (-megabytes[name], name)):
        part = min(range(parts), key=lambda index: (memory[index], load[index], index))
        plan[name] = part + 1
        memory[part] += megabytes[name]
        load[part] += cost[name]
    for name in sorted(set(files) - set(heavy), key=lambda name: (-cost[name], name)):
        part = min(range(parts), key=lambda index: (load[index], index))
        plan[name] = part + 1
        load[part] += cost[name]
    return plan


def parse(spec: str) -> tuple[int, int]:
    """'2/3' as (2, 3); anything else is refused, so a mistyped part cannot run as the whole suite or as nothing."""
    part, _, parts = spec.partition("/")
    if not (part.isdigit() and parts.isdigit() and 1 <= int(part) <= int(parts)):
        raise ValueError(f"--shard takes K/N with 1 <= K <= N, for part K of N; got {spec!r}")
    return int(part), int(parts)


def file_name(path: Path) -> str:
    """A test file as the record names it: from the repository's root, with forward slashes."""
    path = path.resolve()
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()


def read_record(path: Path = RECORD) -> tuple[dict[str, float], dict[str, float]]:
    """The seconds per file and, for the files that needed a gigabyte or more, their megabytes; both empty when there is no record."""
    if not path.exists():
        return {}, {}
    record = json.loads(path.read_text(encoding="utf-8"))
    return record["seconds"], record.get("megabytes", {})


def record_text(seconds: dict[str, float], megabytes: dict[str, float]) -> str:
    return json.dumps({"note": "What each test file took in one run of the fea job's tests, read by scripts/ci_test_shard.py to balance "
                               "the parts of the fea job (ADR-0114 amendment 9): its seconds, and its megabytes of memory when it needed "
                               f"{HEAVY_MB} or more. It only balances; a file not named here still runs.",
                       "seconds": {name: round(seconds[name], 1) for name in sorted(seconds)},
                       "megabytes": {name: round(megabytes[name]) for name in sorted(megabytes) if megabytes[name] >= HEAVY_MB}},
                      indent=1) + "\n"


# ------------------------------------------------------------------- the plugin: which tests run

def pytest_addoption(parser):
    group = parser.getgroup("shard", "one part of the suite (scripts/ci_test_shard.py)")
    group.addoption("--shard", metavar="K/N", default=None, help="run part K of N of the collected test files")
    group.addoption("--shard-times", metavar="FILE", default=None, help="write the seconds and the memory each test file took to FILE")


def pytest_configure(config):
    import pytest

    if config.getoption("--shard"):
        try:
            parse(config.getoption("--shard"))
        except ValueError as error:
            raise pytest.UsageError(str(error)) from None
    controller = config.getoption("dist", "no") != "no" and not hasattr(config, "workerinput")  # pytest-xdist's: it runs no test itself
    _MEASURE["on"] = bool(config.getoption("--shard-times")) and not controller
    if (config.getoption("--shard") or config.getoption("--shard-times")) and not hasattr(config, "workerinput"):
        config.pluginmanager.register(_Times(config), "ci-test-shard-times")


def pytest_collection_modifyitems(config, items):
    """Runs wherever tests are collected: in this process, or in each pytest-xdist worker, which all cut the same list the same way."""
    if not config.getoption("--shard"):
        return
    part, parts = parse(config.getoption("--shard"))
    plan = assign((file_name(item.path) for item in items), *read_record(), parts)
    kept = [item for item in items if plan[file_name(item.path)] == part]
    dropped = [item for item in items if plan[file_name(item.path)] != part]
    if dropped:
        config.hook.pytest_deselected(items=dropped)
        items[:] = kept


def pytest_report_header(config):
    if config.getoption("--shard"):
        part, parts = parse(config.getoption("--shard"))
        return f"shard: part {part} of {parts} of the test files, balanced by {RECORD.relative_to(ROOT).as_posix()}"
    return None


# ------------------------------------------------------------------- the plugin: what each file took

_MEASURE = {"on": False, "file": None, "resident": 0.0, "children": 0.0}
MEMORY_PROPERTY = "ci_test_shard_megabytes"


def _status_megabytes(field: str) -> float | None:
    """This process's VmRSS (memory held now) or VmHWM (the most held since the mark was last reset), on Linux; None elsewhere."""
    try:
        for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
            if line.startswith(field + ":"):
                return int(line.split()[1]) / 1024
    except (OSError, ValueError):
        pass
    return None


def _children_megabytes() -> float:
    """The most memory any program this process started and waited for has held (CalculiX, for one), on Linux; 0 elsewhere."""
    try:
        import resource

        return resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
    except (ImportError, OSError):
        return 0.0


def pytest_runtest_logstart(nodeid, location):
    """Where the tests run (this process or a pytest-xdist worker): when a new file's tests begin, the process's high-water mark of
    memory is reset, so the mark read after each test is that file's own."""
    if not _MEASURE["on"] or location[0] == _MEASURE["file"]:
        return
    try:
        Path("/proc/self/clear_refs").write_text("5", encoding="ascii")  # Linux: resets VmHWM to the memory held now
    except OSError:
        pass
    _MEASURE.update(file=location[0], resident=_status_megabytes("VmRSS") or 0.0, children=_children_megabytes())


def pytest_runtest_teardown(item):
    """What the file's tests have added so far to the memory the process held when the file began, or, when larger, the memory of a
    program a test started if it is the largest this process has started. It travels to pytest-xdist's controller on the test's
    report. A reading, not an account: memory an earlier file left behind is not counted again."""
    peak = _status_megabytes("VmHWM") if _MEASURE["on"] else None
    if peak is None:
        return
    children = _children_megabytes()
    own = peak - _MEASURE["resident"]
    item.user_properties.append((MEMORY_PROPERTY, round(max(own, children if children > _MEASURE["children"] else 0.0))))


class _Times:
    """Each file's seconds (set-up, the test and tear-down) and memory, gathered where the reports arrive: in this process, or in
    pytest-xdist's controller, which is handed every worker's reports."""

    def __init__(self, config):
        self.config = config
        self.seconds = defaultdict(float)
        self.megabytes = defaultdict(float)

    def pytest_runtest_logreport(self, report):
        name = file_name(self.config.rootpath / report.location[0])
        self.seconds[name] += report.duration
        for key, value in report.user_properties:
            if key == MEMORY_PROPERTY:
                self.megabytes[name] = max(self.megabytes[name], value)

    def pytest_terminal_summary(self, terminalreporter):
        if not self.seconds:
            return
        slowest = sorted(self.seconds.items(), key=lambda entry: -entry[1])[:5]
        largest = sorted(((megabytes, name) for name, megabytes in self.megabytes.items() if megabytes >= HEAVY_MB), reverse=True)[:5]
        terminalreporter.write_line(f"shard: {len(self.seconds)} test files, {sum(self.seconds.values()):.0f} s of tests; the longest: "
                                    + ", ".join(f"{name} {seconds:.0f} s" for name, seconds in slowest))
        if largest:
            terminalreporter.write_line("shard: the most memory: " + ", ".join(f"{name} {megabytes / 1024:.1f} GB" for megabytes, name in largest))

    def pytest_sessionfinish(self, session):
        target = self.config.getoption("--shard-times")
        if target:
            Path(target).write_text(record_text(self.seconds, self.megabytes), encoding="utf-8")


# ------------------------------------------------------------------- renewing the record

def main(arguments: list[str]) -> None:
    """Join the times files of one run's parts into the record. A file is in one part of a run; were it in two, the larger value stays."""
    if not arguments:
        raise SystemExit(__doc__)
    seconds: dict[str, float] = {}
    megabytes: dict[str, float] = {}
    for argument in arguments:
        part_seconds, part_megabytes = read_record(Path(argument))
        if not part_seconds:
            raise SystemExit(f"{argument}: no times in it")
        for joined, part in ((seconds, part_seconds), (megabytes, part_megabytes)):
            for name, value in part.items():
                joined[name] = max(value, joined.get(name, 0.0))
    gone = [name for name in seconds if not (ROOT / name).exists()]
    for name in gone:
        seconds.pop(name)
        megabytes.pop(name, None)
    RECORD.write_text(record_text(seconds, megabytes), encoding="utf-8")
    print(f"{RECORD.relative_to(ROOT).as_posix()}: {len(seconds)} test files, {sum(seconds.values()):.0f} s, "
          f"{len([name for name in megabytes if megabytes[name] >= HEAVY_MB])} of them of {HEAVY_MB} MB or more"
          + (f"; left out {len(gone)} no longer in the repository" if gone else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
