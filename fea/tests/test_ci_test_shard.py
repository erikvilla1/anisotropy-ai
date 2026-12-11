"""The split of the test files over CI's runners (scripts/ci_test_shard.py, ADR-0114 amendment 9): every file is in exactly one part,
every runner works out the same parts, the files that need the most memory are in different parts, and a file the record does not
name still runs."""

from __future__ import annotations

import importlib.util
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"

spec = importlib.util.spec_from_file_location("ci_test_shard", SCRIPTS / "ci_test_shard.py")
shard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shard)


def test_every_file_is_in_exactly_one_part_whatever_order_the_files_come_in():
    files = [f"fea/tests/test_{index}.py" for index in range(40)]
    seconds = {name: float(index * index) for index, name in enumerate(files[:30])}  # ten files the record does not name
    megabytes = {files[3]: 9000, files[17]: 2000, files[35]: 4000}
    plan = shard.assign(files, seconds, megabytes, 3)
    assert set(plan) == set(files) and set(plan.values()) == {1, 2, 3}
    assert shard.assign(reversed(files), seconds, megabytes, 3) == plan
    assert shard.assign(files + files, seconds, megabytes, 3) == plan


def test_the_parts_carry_about_the_same_time_and_a_file_without_a_time_counts_as_a_median_one():
    files = [f"t/test_{index}.py" for index in range(60)]
    seconds = {name: 1.0 + (index * 37) % 50 for index, name in enumerate(files)}
    plan = shard.assign(files, seconds, {}, 3)
    load = [sum(seconds[name] for name in files if plan[name] == part) for part in (1, 2, 3)]
    assert max(load) - min(load) <= max(seconds.values())  # longest first to the lightest part: no part leads by more than one file
    new = shard.assign([*files, "t/test_new.py"], seconds, {}, 3)
    longer = [name for name in files if seconds[name] > statistics.median(seconds.values())]  # placed before the new file, so as before
    assert new["t/test_new.py"] in (1, 2, 3) and longer and all(new[name] == plan[name] for name in longer)


def test_with_no_record_at_all_the_files_are_dealt_out_evenly():
    plan = shard.assign([f"t/test_{index}.py" for index in range(9)], {}, {}, 3)
    assert sorted(plan.values()) == [1, 1, 1, 2, 2, 2, 3, 3, 3]


def test_the_files_that_need_the_most_memory_go_to_different_parts_before_time_is_balanced():
    """Two files of 8 GB or so at once end a worker on a 16 GB runner, so memory is spread first: the largest files apart, each next one
    to the part holding the least memory, whatever their seconds; the parts' times are then levelled with the other files."""
    files = [f"t/test_{index}.py" for index in range(30)]
    seconds = {name: 100.0 if index < 3 else 20.0 for index, name in enumerate(files)}  # the three longest are also the three largest
    megabytes = {files[0]: 10000, files[1]: 9500, files[2]: 7000, files[3]: 3000, files[4]: 2500, files[5]: 500}
    plan = shard.assign(files, seconds, megabytes, 3)
    assert {plan[files[0]], plan[files[1]], plan[files[2]]} == {1, 2, 3}
    assert plan[files[3]] == plan[files[2]] and plan[files[4]] == plan[files[1]]  # each to the part with the least memory so far
    held = [sum(megabytes[name] for name in files[:5] if plan[name] == part) for part in (1, 2, 3)]
    assert max(held) <= 12000
    load = [sum(seconds[name] for name in files if plan[name] == part) for part in (1, 2, 3)]
    assert max(load) - min(load) <= 20.0


def test_the_record_keeps_only_the_files_that_needed_a_gigabyte_and_joins_back_as_written(tmp_path):
    text = shard.record_text({"fea/tests/test_a.py": 12.345, "fea/tests/test_b.py": 0.04}, {"fea/tests/test_a.py": 2047.6, "fea/tests/test_b.py": 300})
    (tmp_path / "times.json").write_text(text, encoding="utf-8")
    assert shard.read_record(tmp_path / "times.json") == ({"fea/tests/test_a.py": 12.3, "fea/tests/test_b.py": 0.0}, {"fea/tests/test_a.py": 2048})
    assert shard.read_record(tmp_path / "none.json") == ({}, {})


@pytest.mark.parametrize("spec", ["0/3", "4/3", "2", "a/b", "1/0", "-1/3", ""])
def test_a_part_that_does_not_exist_is_refused(spec):
    with pytest.raises(ValueError):
        shard.parse(spec)


def test_the_record_names_test_files_from_the_repositorys_root_and_most_of_todays_files():
    """A stale record still runs every test, only less evenly: a file gone from the repository is ignored and a new one counts as a
    median file. So this asks only that the record is the right shape and has not drifted far from the files there are."""
    record, megabytes = shard.read_record()
    assert record and all(re.fullmatch(r"(fea|engine)/tests/[\w/]+\.py", name) and seconds >= 0 for name, seconds in record.items())
    assert set(megabytes) <= set(record) and all(value >= shard.HEAVY_MB for value in megabytes.values())
    today = {path.relative_to(ROOT).as_posix() for folder in ("fea/tests", "engine/tests") for path in (ROOT / folder).rglob("test_*.py")}
    assert len(today & set(record)) >= 0.5 * len(today), "renew scripts/ci-test-durations.json from a Tests run (scripts/ci_test_shard.py)"


def test_three_runs_of_pytest_each_with_its_part_run_every_test_once(tmp_path):
    """The plugin as CI runs it: pytest collects everything, the plugin keeps one part's files, and a times file is written."""
    for index in range(7):
        (tmp_path / f"test_file_{index}.py").write_text("def test_a():\n    pass\n\n\ndef test_b():\n    pass\n", encoding="utf-8")
    environment = {**os.environ, "PYTHONPATH": str(SCRIPTS)}
    ran = []
    for part in (1, 2, 3):
        times = tmp_path / f"times-{part}.json"
        run = subprocess.run([sys.executable, "-m", "pytest", "-p", "ci_test_shard", "-p", "no:cacheprovider", "--shard", f"{part}/3",
                              "--shard-times", str(times), "-q", str(tmp_path)], capture_output=True, text=True, env=environment, cwd=tmp_path)
        assert run.returncode == 0, run.stdout + run.stderr
        ran.append(set(shard.read_record(times)[0]))
        assert f"{2 * len(ran[-1])} passed" in run.stdout
    assert all(ran) and sum(len(files) for files in ran) == 7 and len(set.union(*ran)) == 7
    refused = subprocess.run([sys.executable, "-m", "pytest", "-p", "ci_test_shard", "--shard", "4/3", str(tmp_path)],
                             capture_output=True, text=True, env=environment, cwd=tmp_path)
    assert refused.returncode == 4 and "--shard takes K/N" in refused.stderr
