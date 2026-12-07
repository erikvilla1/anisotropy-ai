"""Our own theory pages as sections that can be found by a question's words (ADR-0102, proposed). The two documents the manual prints,
`engine/docs/theory.md` (the laminate engine) and `fea/docs/theory.md` (the finite element kernel), and the page of reasons in words
that rests on them, `engine/docs/reasons.md`, are split at their headings; a question is matched to sections by the words they share,
each word weighted by how few sections hold it. Nothing here calls a language model, and nothing is computed about a result: the
sections are the documents' own text, cut and ranked. In the subjects `MEANING_SUBJECTS` the sections the words found are ranked again
with their meaning, read by a small embedding model in this process (`fused`, `meaning.py`, ADR-0178).

The ranking is BM25 over words (k1 = 1.5, b = 0.75), with a section's title counted three times. It is the same for the same question
and documents, so a test can pin which section a question finds.

The wing's sections (a `##` heading that names a file of the wing, as `wing/` or `wing_model.py`, and the sections under it) are read but
not searched by default (ADR-0102 amendment 4): no chat answers a question about a wing yet, and their words would change how every other
section ranks. The wing's chat will search them by its own subject (ADR-0125), with the three reference pages, design rules, test
methods and allowables, which are of the subject "references" (ADR-0127): `wing_sections()`. A section may name the other words it is
asked by in a line `<!-- also: taper, run-out, drop-off -->` under its heading; they count as its title's words and are not shown.

The repair's sections (a `##` heading that names a file of the repair, as `repair/` or `repair_model.py`) are kept out of the default
search the same way, as the subject "repair" (ADR-0102 amendments 5 and 6). The repair's chat searches them with the page "Bonded
repairs", which is of the subject "repair-references" (ADR-0136): `repair_sections()`.

The sections of any part read from a STEP file (a `##` heading that names a file of the part agent, as `part_solve.py`) are kept out of
the default search the same way, as the subject "part" (ADR-0102 amendment 7). The sections of our own shell for a part's walls (a
`##` heading that names `facet_shell.py` or `part_shell.py`, ADR-0182) are the subject "our-shell": a part's answer comes from that
shell since the switch (ADR-0182 amendment 4), so the part's chat searches them, and a coupon's does not. The part's chat searches
both with the page "Thin-walled parts", which is of the subject "part-references", and with the wing's and the repair's reference
pages, since a part's walls are laminates and a repair may be cut into one (ADR-0127 amendment 1): `part_sections()`.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

try:  # the meaning ranking (ADR-0178): absent when this file is loaded alone by its path, as the MCP server's tests load it
    from . import meaning
except ImportError:
    meaning = None

REPO = Path(__file__).resolve().parents[3]
SOURCES: dict[str, tuple[str, Path]] = {  # by id: the name an engineer reads, and the file
    "engine": ("Laminate theory", REPO / "engine" / "docs" / "theory.md"),
    "fea": ("Finite element theory", REPO / "fea" / "docs" / "theory.md"),
    "reasons": ("Reasons behind a result", REPO / "engine" / "docs" / "reasons.md"),  # reasons in words, each from the theory above
    # the wing's references in our own words, each section with its public sources (ADR-0127): searched only by their subject
    "rules": ("Design rules for laminates", REPO / "engine" / "docs" / "references" / "design-rules.md"),
    "tests": ("Test methods behind a strength", REPO / "engine" / "docs" / "references" / "test-methods.md"),
    "allowables": ("Allowables and design values", REPO / "engine" / "docs" / "references" / "allowables.md"),
    # the repair's reference in our own words (ADR-0136): searched only with the repair's theory, by the repair's chat
    "repairs": ("Bonded repairs", REPO / "engine" / "docs" / "references" / "bonded-repairs.md"),
    # the part's reference in our own words (ADR-0127 amendment 1): searched only with the part's theory and the other references
    "parts": ("Thin-walled parts", REPO / "engine" / "docs" / "references" / "thin-walled-parts.md"),
}
# a page whose every section is of one subject
SUBJECT_OF = {"rules": "references", "tests": "references", "allowables": "references", "repairs": "repair-references", "parts": "part-references"}
WING_SUBJECTS = ("wing", "references")  # what the wing's chat searches
REPAIR_SUBJECTS = ("repair", "repair-references")  # what the repair's chat searches
PART_SUBJECTS = ("part", "our-shell", "part-references", "references", "repair-references")  # what the part's chat searches
HEADING = re.compile(r"^(#{2,3})\s+(.*?)\s*$")
MARKER = re.compile(r"^<!-- code: .*? -->\n?", re.MULTILINE)  # the line that pairs an equation with its function: the code's, not a reader's
ALSO = re.compile(r"^<!-- also: (.*?) -->\n?", re.MULTILINE)  # the other words a section is asked by: counted as its title's, never shown
WORD = re.compile(r"[a-z][a-z0-9]+|σ|τ|ε")
# words that say nothing about the subject: the question's own grammar and the documents' most common words
STOP = frozenset("""a an and are as at be by can could do does for from had has have how if in into is it its may more most of on or our so than
that the their then there these this to under was we what when where which while why will with would you your not no each every all any
also only one two both here ply plies value values""".split())
# two spellings or forms of one word, so a question in one finds a page in the other
SAME = {"max": "maximum", "min": "minimum", "tied": "tie", "fiber": "fibre", "sigma": "σ", "tau": "τ", "epsilon": "ε", "meshe": "mesh"}
K1, B, TITLE_WEIGHT = 1.5, 0.75, 3
# a heading that names a file of the wing (`wing/`, `wing_model.py`), of the repair (`repair/`, `repair/step_lap.py`, `repair_model.py`) or of
# the part agent (`part_solve.py`) gives its subject; one that names our own shell for a part's walls (`facet_shell.py`, ADR-0182) gives
# "our-shell", which the part's chat searches since a part's answer comes from that shell (ADR-0182 amendment 4)
SUBJECT_FILES = (("wing", re.compile(r"\(`wing[/_][^`]*`\)\s*$")), ("repair", re.compile(r"\(`repair[/_][^`]*`\)\s*$")),
                 ("our-shell", re.compile(r"\(`(?:facet_shell|part_shell)\.py`\)\s*$")),
                 ("part", re.compile(r"\(`part[/_][^`]*`\)\s*$")))
MAX_SECTION_CHARS = 6000  # what one section may hand a model; a longer one is cut at a paragraph


@dataclass(frozen=True)
class Section:
    id: str  # "engine:5-failure"
    source: str  # "engine" or "fea"
    document: str  # "Laminate theory"
    title: str  # "5. Failure", without the file named in the heading
    text: str  # the section's own text, with its sub-headings' text apart (each is its own section)
    subject: str = ""  # "wing" or "references", found only when asked for by subject; "" for every other
    also: str = ""  # the other words it is asked by, from its `<!-- also: ... -->` line

    @property
    def words(self) -> list[str]:
        return words_of(self.text) + (words_of(self.title) + words_of(self.also)) * TITLE_WEIGHT

    def cited(self) -> str:
        """How an answer names it: the document and the section."""
        return f"{self.document}, {self.title}"

    @property
    def shown(self) -> str:
        """The text a reader or a model is handed: the section without the lines that pair its equations with functions."""
        return re.sub(r"\n{3,}", "\n\n", MARKER.sub("", self.text)).strip()


def words_of(text: str) -> list[str]:
    """The words a text is matched by: lower case, no stop word, a plural's s dropped so that "stresses" finds "stress", and one spelling
    for a word written two ways ("fiber" and "fibre", "max" and "maximum")."""
    found = []
    for word in WORD.findall(text.lower()):
        if word in STOP:
            continue
        if word.endswith("sses"):
            word = word[:-2]  # stresses
        elif len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        found.append(SAME.get(word, word))
    return found


def split(source: str, document: str, text: str, of: str = "") -> list[Section]:
    """A document's sections: one per `##` or `###` heading, holding the text up to the next heading of either level. A sub-section's
    title carries its parent's ("5. Failure: Fixed and variable loading"). Every section is of the subject `of` when one is given, else
    of the wing's when its `##` heading names a file of the wing."""
    sections: list[Section] = []
    parent, title, subject, lines = "", "", of, []

    def close() -> None:
        body = "\n".join(lines)
        also = ", ".join(found.group(1) for found in ALSO.finditer(body))
        body = ALSO.sub("", body).strip()
        if title and body:
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            cut = body[:MAX_SECTION_CHARS].rsplit("\n\n", 1)[0] if len(body) > MAX_SECTION_CHARS else body
            sections.append(Section(f"{source}:{slug}", source, document, title, cut, subject, also))

    for line in text.splitlines():
        heading = HEADING.match(line)
        if heading is None:
            lines.append(line)
            continue
        close()
        name = re.sub(r"\s*\(`[^`]*`\)\s*$", "", heading.group(2))  # the file a heading names is the code's, not the reader's
        if heading.group(1) == "##":
            parent, title = name, name
            subject = of or next((name for name, names_file in SUBJECT_FILES if names_file.search(heading.group(2))), "")
        else:
            title = f"{parent}: {name}" if parent else name
        lines = []
    close()
    return sections


@lru_cache(maxsize=1)
def sections() -> tuple[Section, ...]:
    """Every section of the theory pages, in the documents' order. Read once per process: the pages change only with a deploy."""
    found: list[Section] = []
    for source, (document, path) in SOURCES.items():
        found.extend(split(source, document, path.read_text(encoding="utf-8"), SUBJECT_OF.get(source, "")))
    return tuple(found)


def of_subject(subject: str = "") -> tuple[Section, ...]:
    """The sections of one subject: by default every section but the wing's and the references', which only the wing's chat will search
    (ADR-0102 amendment 4, ADR-0127)."""
    return tuple(section for section in sections() if section.subject == subject)


def wing_sections() -> tuple[Section, ...]:
    """What the wing's chat searches: the wing's theory and the three reference pages (ADR-0127)."""
    return tuple(section for section in sections() if section.subject in WING_SUBJECTS)


def repair_sections() -> tuple[Section, ...]:
    """What the repair's chat searches: the repair's theory and the page "Bonded repairs" (ADR-0136)."""
    return tuple(section for section in sections() if section.subject in REPAIR_SUBJECTS)


def part_sections() -> tuple[Section, ...]:
    """What the part's chat searches: the part's theory, the page "Thin-walled parts", the wing's three reference pages and the page
    "Bonded repairs" (ADR-0127 amendment 1)."""
    return tuple(section for section in sections() if section.subject in PART_SUBJECTS)


def find(question: str, among: tuple[Section, ...] | None = None, limit: int = 2) -> list[tuple[Section, float]]:
    """The sections a question's words find, best first, each with its score; none when no word of the question is in any section. The
    sections searched are `among`, by default every section but the wing's and the references'. Where the subjects searched take it,
    the order and the score are the words' and the meaning's together (`fused`)."""
    among = of_subject() if among is None else among
    asked = set(words_of(question))
    if not asked or not among:
        return []
    bags = [section.words for section in among]
    average = sum(len(bag) for bag in bags) / len(bags)
    holding = {word: sum(word in bag for bag in map(set, bags)) for word in asked}
    scored: list[tuple[Section, float]] = []
    for section, bag in zip(among, bags):
        score = 0.0
        for word in asked:
            count = bag.count(word)
            if not count:
                continue
            rarity = math.log(1 + (len(among) - holding[word] + 0.5) / (holding[word] + 0.5))
            score += rarity * count * (K1 + 1) / (count + K1 * (1 - B + B * len(bag) / average))
        if score > 0:
            scored.append((section, round(score, 6)))
    scored.sort(key=lambda pair: (-pair[1], pair[0].id))
    return fused(question, scored, among)[:limit]


# Words and meaning together (ADR-0178, proposed). Where every section searched is of these subjects (the wing's search and the part's),
# the sections the words found are ranked again by a weighted reciprocal rank fusion: each scores WORDS_WEIGHT / (FUSION_K + its rank by
# words) + 1 / (FUSION_K + its rank by meaning among every section searched), ties by its rank by words. Both constants were fixed before
# the scored questions were ranked with them. A section the words did not find is never added, so a section found still shares a word
# with the question. The coupon's search stays words alone, as by meaning two of its questions left the first three, and so does the
# repair's, as by meaning a question its test pins to the theory found the repair's page first (ADR-0178). Without the model, words
# alone everywhere.
MEANING_SUBJECTS = frozenset({"wing", "references", "part", "part-references", "repair-references"})
FUSION_K = 60
WORDS_WEIGHT = 2


def fused(question: str, scored: list[tuple[Section, float]], among: tuple[Section, ...]) -> list[tuple[Section, float]]:
    """The words' ranking, ranked again with the sections' meaning where the subjects searched take it; else as it was."""
    if not scored or meaning is None or not {section.subject for section in among} <= MEANING_SUBJECTS:
        return scored
    by_meaning = meaning.ranked(question, among)
    if by_meaning is None:
        return scored
    meant = {section.id: rank for rank, section in enumerate(by_meaning, 1)}
    worded = {section.id: rank for rank, (section, _) in enumerate(scored, 1)}
    score = {id_: round(WORDS_WEIGHT / (FUSION_K + rank) + 1 / (FUSION_K + meant[id_]), 9) for id_, rank in worded.items()}
    return sorted(((section, score[section.id]) for section, _ in scored), key=lambda pair: (-pair[1], worded[pair[0].id]))
