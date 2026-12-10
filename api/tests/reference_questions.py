"""The scored reference questions (ADR-0178): every file `fixtures/*-reference-questions.json`, each a JSON list of
`{"question", "subject", "section"}`: a question as an engineer types it, the subject of the sections it is asked about, as `theory.py`
names subjects, and the id of the section it should find first. A question is searched among what the chat of its subject searches:
"" a coupon's sections, "wing" and "references" the wing's (`wing_sections`), "repair" and "repair-references" the repair's
(`repair_sections`), any other subject `part_sections()` holds, "part" and "part-references", the part's, and "materials" and
"examples" the one shelf's (`shelf_sections`, ADR-0211). Every question is also asked in the one shelf, which holds every section of
every subject, and scored there by the search it was written for (`shelf_score`): what one search for every agent finds of them.

Each question is ranked twice, by words alone and by words and meaning together (`theory.fused`), and each search scores the share of
questions whose section is found first and among the first three, the three a model is shown. Run as a script it prints the table
ADR-0178 quotes:

    cd api && uv run python tests/reference_questions.py
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from anisotropy_api import theory

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PATTERN = "*-reference-questions.json"
KEYS = {"question", "subject", "section"}


def files() -> list[Path]:
    return sorted(FIXTURES.glob(PATTERN))


def entries() -> list[dict]:
    found = []
    for path in files():
        for entry in json.loads(path.read_text(encoding="utf-8")):
            if not isinstance(entry, dict) or set(entry) != KEYS or not all(isinstance(entry[key], str) for key in KEYS):
                raise ValueError(f"{path.name}: {entry!r} is not {{question, subject, section}}, three strings")
            found.append({**entry, "file": path.name})
    return found


def search(subject: str) -> tuple[str, tuple[theory.Section, ...]]:
    """The search a question of this subject is asked in: its name and the sections it holds."""
    if subject == "":
        return "coupon", theory.of_subject("")
    if subject in theory.WING_SUBJECTS:
        return "wing", theory.wing_sections()
    if subject in theory.REPAIR_SUBJECTS:
        return "repair", theory.repair_sections()
    if subject in {section.subject for section in theory.part_sections()}:
        return "part", theory.part_sections()
    if subject in theory.SHELF_SUBJECTS:  # a material or a worked example is found only by the one shelf (ADR-0211)
        return "shelf", theory.shelf_sections()
    raise ValueError(f"no search holds the subject {subject!r}")


@contextmanager
def meaning_in(subjects) -> Iterator[None]:
    """Rank by meaning in these subjects, for the time of the block."""
    before = theory.MEANING_SUBJECTS
    theory.MEANING_SUBJECTS = frozenset(subjects)
    try:
        yield
    finally:
        theory.MEANING_SUBJECTS = before


def ranking(question: str, among: tuple[theory.Section, ...], fuse: bool) -> list[str]:
    with meaning_in({section.subject for section in among} if fuse else ()):
        return [section.id for section, _ in theory.find(question, among=among, limit=len(among))]


@dataclass
class Score:
    asked: int = 0
    words_first: int = 0
    words_three: int = 0
    fused_first: int = 0
    fused_three: int = 0

    def add(self, section: str, words: list[str], fused: list[str]) -> None:
        self.asked += 1
        self.words_first += words[:1] == [section]
        self.words_three += section in words[:3]
        self.fused_first += fused[:1] == [section]
        self.fused_three += section in fused[:3]


@dataclass
class Scores:
    searches: dict[str, Score]  # by search: "coupon", "wing", "repair", "part"
    subjects: dict[tuple[str, str], Score]  # by search and subject
    lost: dict[str, list[str]]  # by search: the questions whose section is among the words' first three and not among the fused
    gained: dict[str, list[str]]  # the other way round
    changed: dict[str, list[tuple[str, str, str]]]  # by search: a question whose first section the fusion changes, from and to
    searched: dict[str, frozenset[str]]  # by search: the subjects of the sections it holds

    def rule_holds(self, name: str) -> bool:
        """ADR-0178's rule for a search to rank by meaning: found first at least as often, and no question out of the first three."""
        score = self.searches[name]
        return score.fused_first >= score.words_first and not self.lost[name]


def score(questions: list[dict] | None = None) -> Scores:
    """Every question ranked by words alone and by words and meaning; needs the model (`meaning.model()`)."""
    scores = Scores({}, {}, {}, {}, {}, {})
    for entry in entries() if questions is None else questions:
        name, among = search(entry["subject"])
        if entry["section"] not in {section.id for section in among}:
            raise ValueError(f"{entry['file']}: {entry['section']} is not in the {name} search")
        words, fused = ranking(entry["question"], among, False), ranking(entry["question"], among, True)
        for table, key in ((scores.searches, name), (scores.subjects, (name, entry["subject"]))):
            table.setdefault(key, Score()).add(entry["section"], words, fused)
        scores.lost.setdefault(name, [])
        scores.gained.setdefault(name, [])
        scores.changed.setdefault(name, [])
        scores.searched[name] = frozenset(section.subject for section in among)
        if entry["section"] in words[:3] and entry["section"] not in fused[:3]:
            scores.lost[name].append(entry["question"])
        if entry["section"] not in words[:3] and entry["section"] in fused[:3]:
            scores.gained[name].append(entry["question"])
        if words[:1] != fused[:1]:
            scores.changed[name].append((entry["question"], words[0] if words else "", fused[0] if fused else ""))
    return scores


def shelf_score(questions: list[dict] | None = None) -> Scores:
    """Every question asked in the one shelf (ADR-0211), by words alone and by words and meaning over every subject it holds, scored by
    the search the question was written for; needs the model (`meaning.model()`)."""
    among = theory.shelf_sections()
    scores = Scores({}, {}, {}, {}, {}, {})
    for entry in entries() if questions is None else questions:
        name = search(entry["subject"])[0]
        words, fused = ranking(entry["question"], among, False), ranking(entry["question"], among, True)
        for table, key in ((scores.searches, name), (scores.subjects, (name, entry["subject"]))):
            table.setdefault(key, Score()).add(entry["section"], words, fused)
        for table in (scores.lost, scores.gained, scores.changed):
            table.setdefault(name, [])
        scores.searched[name] = frozenset(section.subject for section in among)
        if entry["section"] in words[:3] and entry["section"] not in fused[:3]:
            scores.lost[name].append(entry["question"])
        if entry["section"] not in words[:3] and entry["section"] in fused[:3]:
            scores.gained[name].append(entry["question"])
        if words[:1] != fused[:1]:
            scores.changed[name].append((entry["question"], words[0] if words else "", fused[0] if fused else ""))
    total = Score()
    for value in scores.searches.values():
        for key in ("asked", "words_first", "words_three", "fused_first", "fused_three"):
            setattr(total, key, getattr(total, key) + getattr(value, key))
    scores.searches["every question"] = total
    scores.lost["every question"] = [q for name, lost in scores.lost.items() if name != "every question" for q in lost]
    return scores


def share(count: int, of: int) -> str:
    return f"{count}/{of} ({100 * count / of:.0f} %)"


def main() -> int:
    from anisotropy_api import meaning

    if meaning.model() is None:
        print("the embedding model is not there: fetch it with scripts/fetch-embedding-model.py")
        return 1
    scores = score()
    print(f"files: {', '.join(path.name for path in files())}; meaning in: {', '.join(sorted(theory.MEANING_SUBJECTS))}")
    print("| Search | Subject | Questions | First, words | First, fused | First three, words | First three, fused | Rule |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for name, total in scores.searches.items():
        rows = [(subject, value) for (search_name, subject), value in scores.subjects.items() if search_name == name]
        for subject, value in [*rows, ("all", total)]:
            rule = ("holds" if scores.rule_holds(name) else "fails") if subject == "all" else ""
            rule += ", ranked by both" if rule and scores.searched[name] <= theory.MEANING_SUBJECTS else ""
            print(f"| {name} | {subject or '(coupon)'} | {value.asked} | {share(value.words_first, value.asked)} | {share(value.fused_first, value.asked)} "
                  f"| {share(value.words_three, value.asked)} | {share(value.fused_three, value.asked)} | {rule} |")
    shelf = shelf_score()
    print("\nAsked in the one shelf (ADR-0211), scored by the search each question was written for:")
    print("| Written for | Questions | First, words | First, fused | First three, words | First three, fused |")
    print("| --- | --- | --- | --- | --- | --- |")
    for name, value in shelf.searches.items():
        print(f"| {name} | {value.asked} | {share(value.words_first, value.asked)} | {share(value.fused_first, value.asked)} "
              f"| {share(value.words_three, value.asked)} | {share(value.fused_three, value.asked)} |")
    print(f"shelf rule: {'holds' if shelf.rule_holds('every question') else 'fails'}")
    for name in scores.searches:
        for question in scores.lost[name]:
            print(f"{name}: out of the first three when fused: {question}")
        for question in scores.gained[name]:
            print(f"{name}: into the first three when fused: {question}")
        for question, before, after in scores.changed[name]:
            print(f"{name}: first changed: {question}: {before} -> {after}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
