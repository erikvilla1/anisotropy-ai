"""The reference library's free check (ADR-0242): finds what has gone old or wrong in what our agents search, with no AI call.

    uv run --project api python scripts/check-reference-library.py                      # the files alone; what the tests run
    uv run --project api python scripts/check-reference-library.py --links              # also opens every link we cite
    uv run --project api python scripts/check-reference-library.py --against <folder>   # also compares every value with our checked copies

It reads the sections as `theory.py` hands them to an agent, so what is checked is what is searched. It reports and never changes a file:
a person or the librarian (`docs/agents/subagents/librarian.md`) corrects the entry. What it looks for:

- a worked repair example with a part missing: its source, its printed pages, its terms of use, a value with no page or a page its source
  line does not name, a number in the words an agent is told;
- the same thing twice: two sections with one id or one title, two examples from the same place in one report, two sections that say nearly
  the same words;
- a source its publisher has withdrawn or replaced, and not said to be;
- with `--links`, a link that no longer opens (a site that refuses a program is listed as not checked, never as broken);
- with `--against`, a value, a unit or a page that is no longer our checked copy's. That folder is private and is named, never kept, here:
  `examples/<record>.yaml` holds a copy's rows and `sources.yaml` how a file's page is printed.

Exits 1 when anything is wrong.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from anisotropy_api import theory

NEEDED = ("schema", "id", "name", "kind", "means", "method", "came_out", "lesson", "words", "source", "values", "checked")
SOURCE_NEEDED = ("report", "title", "authors", "year", "where", "pages", "rights")
# The terms an entry may be told under; another goes through the checklist first (docs/agents/skills/reference-library/SKILL.md)
MAY_USE = {"Approved for public release, distribution unlimited", "Public report of the FAA, no copyright notice",
           "Public use permitted (NASA technical reports server)", "Work of the U.S. Government"}
# Reports their publisher has withdrawn or replaced, with what a reader must be told
WITHDRAWN = {"MIL-HDBK-17-3F": "cancelled in 2013", "FAA-H-8083-31A": "replaced by FAA-H-8083-31B"}
ALIKE = 0.8  # two sections sharing this much of their words say the same thing twice
ONE_PATTERN = {"materials", "airfoils", "examples"}  # described from their records in one pattern of words, so alike by design: held apart by id and title
LINK = re.compile(r"https?://[^\s\"'<>()\[\],]+")
BROKEN = {404, 410}


def told(entry: dict[str, Any]) -> str:
    """Every word of an example an agent is told, but its source's."""
    return " ".join([entry["name"], entry["means"], *entry["method"], entry["came_out"], entry["lesson"], *entry["words"]])


def example_faults(entry: dict[str, Any], name: str) -> list[str]:
    """What is missing or wrong in one worked repair example."""
    missing = [key for key in NEEDED if not entry.get(key)] + [f"source.{key}" for key in SOURCE_NEEDED if not entry.get("source", {}).get(key)]
    if missing:
        return [f"{name}: nothing in {', '.join(missing)}"]
    source, faults = entry["source"], []
    if entry["id"] != name:
        faults.append(f"{name}: its id is {entry['id']}, not its file's name")
    if entry["kind"] not in theory.WORKED_REPAIR_KINDS:
        faults.append(f"{name}: {entry['kind']!r} is not a kind of example")
    if source["rights"] not in MAY_USE:
        faults.append(f"{name}: may we use it? its terms are {source['rights']!r}")
    if found := re.findall(r"\S*\d\S*", told(entry)):
        faults.append(f"{name}: a number in its words, which an agent could copy: {', '.join(found)}")
    for row in entry["values"]:
        if not row.get("page"):
            faults.append(f"{name}: no page for {row.get('what')!r}")
        elif row["page"] not in source["pages"]:
            faults.append(f"{name}: page {row['page']} of {row['what']!r} is not among its source's pages")
        if row.get("is") not in ("given", "result"):
            faults.append(f"{name}: {row.get('what')!r} is neither given nor a result")
    withdrawn = next((said for report, said in WITHDRAWN.items() if report in source["report"]), None)
    if withdrawn and withdrawn not in str(source.get("label")):
        faults.append(f"{name}: {source['report']} is no longer in force and its label does not say {withdrawn!r}")
    return faults


def twice(entries: list[dict[str, Any]], sections: tuple[theory.Section, ...]) -> list[str]:
    """What the library holds twice."""
    faults = []
    for what, keys in (("id", [s.id for s in sections]), ("title", [f"{s.document}, {s.title}".casefold() for s in sections]),
                       ("place in a report", [f"{e['source']['report']}, {e['source']['where']}" for e in entries])):
        faults += [f"the same {what} twice: {key}" for key in sorted({key for key in keys if keys.count(key) > 1})]
    bags = [(section.id, frozenset(theory.words_of(section.text))) for section in sections if section.subject not in ONE_PATTERN]
    bags = sorted((pair for pair in bags if len(pair[1]) >= 20), key=lambda pair: len(pair[1]))
    for i, (one, words) in enumerate(bags):
        for other, others in bags[i + 1:]:
            if len(words) < ALIKE * len(others):
                break  # sorted by size: every later one is larger still
            if len(words & others) >= ALIKE * len(words | others):
                faults.append(f"nearly the same words twice: {one} and {other}")
    return faults


def opens(url: str) -> str:
    """"" where the link opens, "broken: ..." where it is gone, "not checked: ..." where the site or the network would not say."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (link check)"}), timeout=20):
            return ""
    except urllib.error.HTTPError as error:
        return f"{'broken' if error.code in BROKEN else 'not checked'}: {error.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return f"not checked: {getattr(error, 'reason', error)}"


def links(sections: tuple[theory.Section, ...], entries: list[dict[str, Any]], ask: Callable[[str], str] = opens) -> tuple[list[str], list[str]]:
    """Every link cited, opened once: what is broken, and what could not be checked."""
    cited: dict[str, str] = {}
    for name, text in [(s.id, s.text) for s in sections] + [(e["id"], str(e["source"].get("url") or "")) for e in entries]:
        for url in LINK.findall(text):
            cited.setdefault(url.rstrip(".;:"), name)
    with ThreadPoolExecutor(8) as pool:
        said = [(url, name, answer) for (url, name), answer in zip(cited.items(), pool.map(ask, cited)) if answer]
    lines = {True: [], False: []}
    for url, name, answer in said:
        lines[answer.startswith("broken")].append(f"{name}: {url} ({answer})")
    return lines[True], lines[False]


def printed_page(source: dict[str, Any], page: int) -> str:
    """The page as the report prints it, from the page of its file."""
    for run in source["pages"]:
        if run["from"] <= page <= run["to"]:
            return f"{run['prefix']}{page - run['offset']}"
    return f"file page {page}"


def against(entries: list[dict[str, Any]], folder: Path) -> list[str]:
    """Every value that is not our checked copy's: its number, its unit, its page, or whether the source gives it or finds it."""
    import yaml

    sources = yaml.safe_load((folder / "sources.yaml").read_text(encoding="utf-8"))
    faults = []
    for entry in entries:
        path = folder / "examples" / f"{entry['checked']['record']}.yaml"
        if not path.exists():
            faults.append(f"{entry['id']}: no checked copy {path.name}")
            continue
        copy = yaml.safe_load(path.read_text(encoding="utf-8"))
        source = sources[copy["source"]["key"]]
        want = [(row["q"], str(row["v"]), "" if row["unit"] == "-" else str(row["unit"]), printed_page(source, row["pdf"]), said)
                for said, rows in (("given", copy["given"]), ("result", copy["results"])) for row in rows]
        have = [(row["what"], row["value"], row["unit"], row["page"], row["is"]) for row in entry["values"]]
        faults += [f"{entry['id']}: {row} is not in its checked copy" for row in have if row not in want]
        faults += [f"{entry['id']}: its checked copy's {row} is not here" for row in want if row not in have]
        if entry["source"]["report"] != source["report"]:
            faults.append(f"{entry['id']}: {entry['source']['report']} is not its checked copy's report, {source['report']}")
    return faults


def check() -> list[str]:
    """What the files alone show to be wrong."""
    named = [(path.stem, json.loads(path.read_text(encoding="utf-8"))) for path in sorted(theory.WORKED_REPAIRS.glob("*.json"))]
    faults = [fault for name, entry in named for fault in example_faults(entry, name)]
    if faults:
        return faults  # a file with a part missing cannot be compared with the others
    return twice([entry for _, entry in named], theory.shelf_sections() + theory.worked_repair_sections())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Finds what has gone old or wrong in the reference library. Reports, never changes.")
    parser.add_argument("--links", action="store_true", help="also open every link cited")
    parser.add_argument("--against", type=Path, metavar="FOLDER", help="also compare every value with our checked copies in this folder")
    args = parser.parse_args(argv)
    faults, unsure = check(), []
    entries = list(theory.worked_repairs().values())
    sections = theory.shelf_sections() + theory.worked_repair_sections()
    if args.against:
        faults += against(entries, args.against)
    if args.links:
        broken, unsure = links(sections, entries)
        faults += broken
    for line in faults:
        print(f"WRONG  {line}")
    for line in unsure:
        print(f"UNSURE {line}")
    print(f"{len(sections)} sections and {len(entries)} worked repair examples read: {len(faults)} wrong, {len(unsure)} not checked.")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
