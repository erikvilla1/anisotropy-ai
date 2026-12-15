"""The measure of memory at the start of a job (ADR-0222 amendment 6, the plan's gate 7: "No gain, no memory").

The problems of a bank folder are worked whole twice by the product's own agents, exactly as a practice run works them
(`practice-run.py`, ADR-0212): once as the site works them today, and once with the part's planner shown the closest of the remembered
jobs beside each sentence, as the site shows an engineer's own closed jobs where `ANISOTROPY_PAST_JOBS_AT_START` is on. Both ways are
graded the same way against the same keys. What is remembered is the keys of the problems of `--memory` (`practice_memory.py`): a
problem that is itself remembered is shown neither its own key nor a near twin's.

The two ways share the answer store, so the way with no past job replays a practice run's answers for free where the store holds
them, and so does everything of the other way up to the first plan that is shown a job. From there its requests are new and paid for.

    uv run --project api python scripts/memory-measure.py --bank tests/practice-problems --memory tests/practice-problems --store .local/practice --budget 1
    --dry-run        say which problems would be shown which jobs and what the requests not stored yet would cost; nothing is sent
    --name-as WORD   name each measured problem by WORD and a number, for a bank whose ids stay private (the held-back fifth)
    --merge A B ...  put measures of different problems worked at one commit together, and print the one measure

It prints the measure (`anisotropy.memory-measure.v1`) and what `memory_measure.stays_on` says of it, and keeps it in the store as
`memory-measure.json`. The repository's own measure, `library/memory-measure.json`, is a reviewed file: it is this output, put there
by a pull request. The log names each problem by its id alone, or by the word of `--name-as`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import practice_bank as bank  # noqa: E402
import practice_memory  # noqa: E402
from assistant_live_common import OverBudget, Spend, Store  # noqa: E402

from anisotropy_api import memory_measure  # noqa: E402

RUN: dict[str, Any] = {}


def runner() -> Any:
    """The practice runner, whose attempts these are (its file is named as a script, so it is loaded by its path)."""
    spec = importlib.util.spec_from_file_location("practice_run", ROOT / "scripts" / "practice-run.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["practice_run"] = module
    spec.loader.exec_module(module)
    return module


def remembered(problems: list[dict[str, Any]], tools: Any, key_model: Any) -> tuple[practice_memory.Memory, dict[str, str]]:
    """The memory of a bank's keys, each drawn or read as its problem's reference is (no solve), and the keys that could not be."""
    jobs, broken = [], {}
    for problem in problems:
        try:
            model = key_model(problem, tools)
        except bank.ProblemError as exc:
            broken[problem["id"]] = str(exc)
            continue
        jobs.append(practice_memory.job_of(problem, model["map"], model["setup"]))
    return practice_memory.Memory(jobs), broken


def commit() -> str:
    """The commit of this checkout, whose agents were measured: read from git, since a run started from another repository (the
    held-back problems') has that repository's commit in its environment."""
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def lines_of(measure: dict[str, Any], left: dict[str, list[str]]) -> list[str]:
    """The measure as a table for the log and the run's page, and what the rule says of it."""
    mark = {True: "passed", False: "failed"}
    lines = ["| Problem | Memory off | Memory on |", "| --- | --- | --- |"]
    for p in measure["problems"]:
        cells = [f"{mark[w['passed']]}, grade {w['grade']:.2f}" + (f", {w['rounds']} round{'' if w['rounds'] == 1 else 's'}" if w["passed"] else "") for w in (p["off"], p["on"])]
        lines.append(f"| {p['id']} | {cells[0]} | {cells[1]} |")
    stays, why = memory_measure.stays_on(measure)
    lines += ["", f"Memory at the start {'stays on' if stays else 'stays off'} by this measure: {why}."]
    lines += [f"Not measured, {why_left}: {', '.join(names)}." for why_left, names in left.items() if names]
    return lines


def main() -> int:
    try:
        return run()
    finally:
        spend, folder = RUN.get("spend"), RUN.get("store")
        if spend is not None and folder is not None and spend.calls:
            (folder / "spend.json").write_text(json.dumps(spend.calls, ensure_ascii=False), encoding="utf-8")


def run() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--bank", type=Path, default=bank.BANK, help="the folder of problems worked both ways (default: the public set)")
    parser.add_argument("--memory", type=Path, default=bank.BANK, help="the folder of problems whose keys are remembered (default: the public set)")
    parser.add_argument("--only", default="", help="problems to work, by id, comma separated; every problem when empty")
    parser.add_argument("--store", type=Path, default=ROOT / ".local" / "practice", help="where answers, drawings and solves are kept between runs")
    parser.add_argument("--budget", type=float, default=1.0, help="the most this run may spend, in dollars")
    parser.add_argument("--batch", action="store_true", help="ask each round in a half-price batch: rounds wait on the batch, so a run takes hours")
    parser.add_argument("--model", default=os.environ.get("ANISOTROPY_ASSISTANT_MODEL") or "", help="the model the agents are given (default: the site's)")
    parser.add_argument("--agents-plan", action="store_true", help="plan each working stage by its agents alone, as ANISOTROPY_AGENTS_PLAN=on does")
    parser.add_argument("--cost-cap", type=float, default=None,
                        help="the most one request's calls may cost (default: the live site's, as the practice run takes it)")
    parser.add_argument("--jobs", type=int, default=3, help="attempts worked at the same time")
    parser.add_argument("--dry-run", action="store_true", help="say what each problem would be shown and what is not stored yet would cost; nothing is sent")
    parser.add_argument("--name-as", default="", help="name each measured problem by this word and a number: for a bank whose ids stay private")
    parser.add_argument("--merge", type=Path, nargs="+", default=None, help="measure files of different problems worked at one commit: print them as one measure")
    args = parser.parse_args()

    if args.merge is not None:
        try:
            one = practice_memory.merged([json.loads(path.read_text(encoding="utf-8")) for path in args.merge])
        except (memory_measure.MeasureRefused, ValueError) as exc:
            print(f"Not put together: {exc}.", file=sys.stderr)
            return 2
        print(json.dumps(one, indent=1, ensure_ascii=False))
        print("\n".join(lines_of(one, {})), file=sys.stderr)
        return 0

    pr = runner()
    args.model = args.model or pr.SITE_MODEL
    only = {i.strip() for i in args.only.split(",") if i.strip()} or None
    problems = bank.problems(args.bank, only)
    args.store.mkdir(parents=True, exist_ok=True)
    store, spend = Store(args.store), Spend(args.budget)
    RUN.update(spend=spend, store=args.store)
    (args.store / "spend.json").unlink(missing_ok=True)
    tools = pr.Tools(args.store)
    names = {p["id"]: f"{args.name_as}-{n:02d}" if args.name_as else p["id"] for n, p in enumerate(sorted(problems, key=lambda p: p["id"]), 1)}

    memory, unread = remembered(bank.problems(args.memory), tools, pr.key_model)
    print(f"Remembered: {len(memory.jobs)} keys of {args.memory.name}" + (f" ({len(unread)} could not be drawn or read)" if unread else "") + ".", flush=True)
    models, references, broken = {}, {}, {}
    for p in problems:  # the references first, as a practice run: a key that cannot be solved is the bank's fault
        try:
            models[p["id"]] = pr.key_model(p, tools)
            if not args.dry_run:
                references[p["id"]] = pr.reference_of(p, models[p["id"]], tools)
        except bank.ProblemError as exc:
            broken[p["id"]] = str(exc)
    working = [p for p in problems if p["id"] not in broken]
    would = {p["id"]: memory.shown(p["id"], p["ask"], models[p["id"]]["map"]) for p in working}  # by the statement, on the key's part
    print(f"{len(working)} problems ({len(broken)} broken). By its statement on its key's part, {sum(1 for jobs in would.values() if jobs)} "
          "would be shown a past job.", flush=True)
    if args.dry_run:
        print("\n".join(f"  {names[i]}: {', '.join(job['job'] for job in jobs) or 'none close enough'}" for i, jobs in sorted(would.items())), flush=True)
    if not os.environ.get("ANTHROPIC_API_KEY") and not args.dry_run:
        print("ANTHROPIC_API_KEY is not set: the run asks the model with the key the workflow's secret holds.", file=sys.stderr)
        return 2
    import anthropic

    client = anthropic.Anthropic(max_retries=4) if not args.dry_run else None
    remembering = practice_memory.remembering(pr.Attempt, memory)
    try:
        sides = {}
        for side, attempt in (("off", pr.Attempt), ("on", remembering)):
            print(f"Memory {side}:", flush=True)
            tried, still = pr.attempts(working, store, spend, client, tools, args, attempt)
            if args.dry_run:
                dollars = sum(Spend.estimate(p, batch=args.batch) for p in still.values())
                print(f"Memory {side}: {len(still)} requests of this round are not stored yet, about ${dollars:.2f} on the high side; each "
                      "attempt asks one at a time, about four to eight in all. Nothing was sent.")
                continue
            ended = [p for p in working if not tried[p["id"]].get("ungraded")]
            try:
                judged = pr.judged(ended, tried, store, spend, client, args.batch, models, references)
            except OverBudget as exc:
                judged = {}
                print(f"The judge was not asked: {exc}.", file=sys.stderr)
            sides[side] = (tried, pr.grades_of(working, tried, models, references, judged))
        if args.dry_run:
            return 0
    except OverBudget as exc:
        print(f"Stopped before sending: {exc}.", file=sys.stderr)
        return 3
    measure, left = practice_memory.measure(working, sides["off"], sides["on"], git_commit=commit(), day=dt.datetime.now(dt.timezone.utc).date(),
                                            name_as=args.name_as or None)
    (args.store / "memory-measure.json").write_text(json.dumps(measure, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    shown = {names[i]: len({job for plan in t.get("past_jobs_shown") or [] for job in plan}) for i, t in sides["on"][0].items()}
    text = "\n".join([f"# Memory measured, {measure['measured_at']}", "",
                      f"Bank: {args.bank.name}, {len(problems)} problems; remembered: the keys of {args.memory.name}. Agents' model: {args.model}. "
                      f"Spent ${spend.dollars:.2f} of ${args.budget:.2f}: {len(store.sent)} requests sent.", "", *lines_of(measure, left), "",
                      "Past jobs shown, by problem: " + ", ".join(f"{name} {n}" for name, n in sorted(shown.items())) + "."])
    (args.store / "memory-report.md").write_text(text + "\n", encoding="utf-8")
    print("\n" + text + "\n\n" + json.dumps(measure, indent=1, ensure_ascii=False))
    return 3 if left["not ended"] else 0


if __name__ == "__main__":
    sys.exit(main())
