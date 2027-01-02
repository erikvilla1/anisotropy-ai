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

The one shelf every agent searches (ADR-0211), `shelf_sections()`: every section above, of every subject, with two more kinds of section
that are not pages. The material library's materials, one section each, subject "materials" (`material_sections`): what a material is,
its form, the conditions and the use of each dataset and its source, in words only; every clause of the library's own sentences that
holds a quantity is left out, so a material's section never gives a number of it, and its values stay with the library's own route. And
our own worked examples, one section each, subject "examples" (`example_sections`): the solved checks of `engine/validation/` that are
ours (their source opens "Constructed" or "Synthetic"; a printed problem is its publisher's, held only to check our code against), each
its title and the source that states it, numbers and all, which are the example's and never a project's. Both are read from the files
in the checkout, with the standard library, as the pages are. And the supports and loads library (ADR-0216), subject "supports-loads"
(`support_load_sections`): one section per entry of `library/supports-loads/`, what a support or a load means, how a part's setup
states it, a worked example on a made-up part, what to check and the usual mistake, and one per thing a setup cannot state yet. And the
repair and joint knowledge (ADR-0217), subject "repairs-joints" (`repair_joint_sections`): one section per entry of `library/repairs-joints/`,
each kind of bonded repair and joint, damage, adhesive, check and term in words, how the load crosses it and how our repair or joint
states it, never its example's numbers, and one per thing our descriptions cannot state yet; the repair's chat searches the entries too.
And the published finite element examples (ADR-0211 amendment 1), subject "fe-examples" (`fe_example_sections`): one section per entry of
`library/fe-examples/`, what the example is, what it shows of stating a setup, its supports, loads and analysis and how to check an
answer; the result its source states and ours stay in the file, held by a test, and are never a section's.
And the worked repair examples (ADR-0242), subject "worked-repairs" (`worked_repair_sections`): one section per entry of
`library/worked-repairs/`, a repair or a bonded joint a public report works, tests or lays down step by step, told in our own words with
its source and page; the numbers the source prints stay in the file and are never a section's.
"""

from __future__ import annotations

import json
import math
import re
import tomllib
from dataclasses import dataclass
from functools import cached_property, lru_cache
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
REPAIR_SUBJECTS = ("repair", "repair-references", "repairs-joints")  # what the repair's chat searches (the knowledge entries: ADR-0217)
SCARF_SUBJECTS = ("scarf", *REPAIR_SUBJECTS)  # what a flush scarf's chat searches (ADR-0243 amendment 3)
PART_SUBJECTS = ("part", "our-shell", "part-references", "references", "repair-references")  # what the part's chat searches
HEADING = re.compile(r"^(#{2,3})\s+(.*?)\s*$")
MARKER = re.compile(r"^<!-- code: .*? -->\n?", re.MULTILINE)  # the line that pairs an equation with its function: the code's, not a reader's
ALSO = re.compile(r"^<!-- also: (.*?) -->\n?", re.MULTILINE)  # the other words a section is asked by: counted as its title's, never shown
WORD = re.compile(r"[a-z][a-z0-9]+|σ|τ|ε")
# What a question names besides its words (`named_words`): a designation written apart, letters then a number ("NACA 2412", "naca-4415"),
# as one word, the way it is written joined; and a share, "12 %" as "pct12". Only a section that carries such a word among the words it
# is also asked by (an airfoil of the shelf) is found by it, so no page's ranking changes.
DESIGNATION = re.compile(r"\b([a-z]{2,6})[ -]?(\d{3,6})\b")
PERCENT = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*(?:%|percent\b)")
# words that say nothing about the subject: the question's own grammar and the documents' most common words
STOP = frozenset("""a an and are as at be by can could do does for from had has have how if in into is it its may more most of on or our so than
that the their then there these this to under was we what when where which while why will with would you your not no each every all any
also only one two both here ply plies value values""".split())
# two spellings or forms of one word, so a question in one finds a page in the other
SAME = {"max": "maximum", "min": "minimum", "tied": "tie", "fiber": "fibre", "sigma": "σ", "tau": "τ", "epsilon": "ε", "meshe": "mesh"}
K1, B, TITLE_WEIGHT = 1.5, 0.75, 3
# the flush scarf's (`scarf.py`, ADR-0243) and a laminate stated in values' (`plies.py`, ADR-0247) are each a subject of its own: no chat works
# one yet, and the shelf every agent searches holds it
# a heading that names a file of the wing (`wing/`, `wing_model.py`), of the repair (`repair/`, `repair/step_lap.py`, `repair_model.py`) or of
# the part agent (`part_solve.py`) gives its subject; one that names our own shell for a part's walls (`facet_shell.py`, ADR-0182) gives
# "our-shell", which the part's chat searches since a part's answer comes from that shell (ADR-0182 amendment 4)
SUBJECT_FILES = (("wing", re.compile(r"\(`wing[/_][^`]*`\)\s*$")), ("repair", re.compile(r"\(`(?:repair[/_][^`]*|bolted\.py)`\)\s*$")), ("scarf", re.compile(r"\(`scarf\.py`(?:, `[^`]*`)*\)\s*$")),
                 ("plies", re.compile(r"\(`plies\.py`\)\s*$")),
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

    @cached_property  # a question is ranked over every section, so each one's words are cut once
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


def named_words(question: str) -> list[str]:
    """The designations and shares a question names, as words (`DESIGNATION`, `PERCENT`): "NACA 2412" is "naca2412", "15 %" is "pct15"."""
    lowered = question.lower()
    return ([letters + digits for letters, digits in DESIGNATION.findall(lowered)]
            + ["pct" + number.rstrip("0").rstrip(".") if "." in number else "pct" + number for number in PERCENT.findall(lowered)])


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


PART_THEORY = ("part", "our-shell")  # the part's own theory: where a question asked at the start is looked up before a gap is said
GAPS = "Not modeled yet"  # the title of a page's list of what it leaves out


def part_theory_sections() -> tuple[Section, ...]:
    """The part's own theory (ADR-0124 amendment 5): what a part's answer is computed by, without the reference pages."""
    return tuple(section for section in sections() if section.subject in PART_THEORY)


def wing_sections() -> tuple[Section, ...]:
    """What the wing's chat searches: the wing's theory and the three reference pages (ADR-0127)."""
    return tuple(section for section in sections() if section.subject in WING_SUBJECTS)


def repair_sections() -> tuple[Section, ...]:
    """What the repair's chat searches: the repair's theory, the page "Bonded repairs" (ADR-0136) and the repair and joint knowledge
    entries (ADR-0217)."""
    return tuple(section for section in sections() if section.subject in REPAIR_SUBJECTS) + repair_entry_sections()


def scarf_sections() -> tuple[Section, ...]:
    """What a flush scarf's chat searches: the scarf's own theory and all the repair's chat does (ADR-0243 amendment 3)."""
    return tuple(section for section in sections() if section.subject in SCARF_SUBJECTS) + repair_entry_sections()


def part_sections() -> tuple[Section, ...]:
    """What the part's chat searches: the part's theory, the page "Thin-walled parts", the wing's three reference pages and the page
    "Bonded repairs" (ADR-0127 amendment 1)."""
    return tuple(section for section in sections() if section.subject in PART_SUBJECTS)


# The one shelf (ADR-0211): the material library and our worked examples, as sections beside the pages'.
LIBRARY = REPO / "engine" / "src" / "anisotropy_engine" / "data" / "material-library.json"  # the engine's library (`library.load_library`)
EXAMPLES = REPO / "engine" / "validation"  # each folder of solved checks, by the words a section of it is also asked by
EXAMPLE_FOLDERS = {"cases": "laminate, laminate theory", "patch_repair_cases": "patch repair, stepped patch, bonded patch",
                   "repair_cases": "bonded repair, stepped lap, bondline, adhesive", "repair_solid_cases": "ply as a solid, three dimensional",
                   "wing_cases": "wing, spar, sandwich"}
OURS = re.compile(r"^(?:Constructed|Synthetic)\b")  # a solved check of ours; any other (a textbook's printed problem) is its publisher's
# The rights classes a dataset may be described under (ADR-0018, `lib/source-rights.ts`), by their labels; a user's own data never.
RIGHTS = {"public-domain": "Public domain", "open-publisher": "Open publisher data", "licensed-reference": "Licensed reference"}
# A number with a unit, a share, a decimal, a range or a section's number: a quantity, which a material's section never gives (ADR-0211).
UNIT = r"(?:°\s*[FC]?|%|‰|g/m²|gsm|in\s*Hg|inHg|in|inch|inches|mm|cm|m|ft|psi|ksi|Msi|MPa|GPa|Pa|min|minutes?|h|hours?|K|pcf|kg/m³|lb/ft³|lb|N)(?![\w-])"
QUANTITY = re.compile(rf"\d[\d.,]*\s*{UNIT}|\d+\.\d+|\d\s*(?:to|–|-)\s*\d|§\s*\d")
# A quantity at the very end of a clause, a range too, with the bracket of its other units: taken off when the words left stand alone
# ("Ambient 24 °C (75 °F)" is "Ambient"); a quantity anywhere else takes its clause with it.
END = re.compile(rf"\s*[+\-−]?\d[\d.,]*(?:\s*(?:to|–|-)\s*\d[\d.,]*)?\s*{UNIT}\s*(?:\([^()]*\))?\s*$")
DANGLING = re.compile(r"\b(?:at|to|of|on|in|with|by|from|for|and|or|the|a|an|is|are|was|were|be)$", re.IGNORECASE)
LEANS = re.compile(r"(?:as|which|and|or|but|so|with|while|where|that)\b")  # a clause that opens so goes on from the one before
SHELF_SUBJECTS = ("materials", "examples", "supports-loads", "repairs-joints", "airfoils", "fe-examples")


def cut(text: str, marks: str) -> list[tuple[str, str]]:
    """A text cut at each of the marks that is outside brackets and followed by a space: each piece with the mark and space before it."""
    found: list[tuple[str, str]] = []
    depth, start, before = 0, 0, ""
    for at, char in enumerate(text):
        depth += {"(": 1, ")": -1}.get(char, 0)
        if depth == 0 and char in marks and text[at + 1:at + 2] == " ":
            found.append((before, text[start:at]))
            before, start = char + " ", at + 2
    found.append((before, text[start:]))
    return found


def words_only(text: str) -> str:
    """The library's sentences in words only: a quantity at a clause's end is taken off when the words left stand alone, a clause that
    still holds one is left out whole, and a sentence left with none is dropped. Sentences and clauses are cut outside brackets; a
    clause that leans on one left out ("as the report states") goes with it."""
    kept: list[str] = []
    for _, sentence in cut(text.strip().rstrip("."), "."):
        said: list[str] = []
        for before, clause in cut(sentence, ",;:"):
            clause = END.sub("", clause.strip()).strip()
            if (clause and not QUANTITY.search(clause) and not re.search(r"\([^()]*\d[^()]*\)", clause) and not DANGLING.search(clause)
                    and not (before and not said and LEANS.match(clause))):
                said.append((before if said else "") + clause)
        if said:
            first = said[0]
            kept.append(first[0].upper() + first[1:] + "".join(said[1:]) + ".")
    return " ".join(kept)


def cited(source: dict) -> str:
    """A dataset's source as a customer's download names it (`lib/curated-materials.ts` `citedSource`): title, authors, publisher,
    revision, date, page, link and its rights class."""
    parts = [source.get("title"), source.get("authors"), source.get("publisher"), source.get("revision"), source.get("date"),
             f"page {source['page']}" if source.get("page") is not None else None, source.get("url"), RIGHTS[source["rights"]]]
    return "Source: " + ", ".join(str(part) for part in parts if part)


def environment_words(environment: dict) -> str:
    """A dataset's test environment in words, with the source's code and the temperature it was tested at: "hot and wet (ETW, 250 °F)".
    The temperature is what a dataset is chosen by, a condition and no value of the material (ADR-0242); no other number is here (ADR-0229)."""
    temperature = environment["temperatureF"]
    heat = "cold" if temperature < 32 else "at room temperature" if temperature <= 80 else "hot"
    moisture = {"dry": "dry", "wet": "wet, after moisture uptake", "ambient": "in ambient moisture"}[environment["moisture"]]
    joined = f"{heat}, {moisture}" if heat == "at room temperature" or environment["moisture"] == "ambient" else f"{heat} and {moisture}"
    return f"{joined} ({environment['code']}, {temperature:g} °F)"


# A dataset's test temperature as `environment_words` prints it, and nothing else of a material's text
TESTED_AT = re.compile(r"\([A-Z]{3}\d?, (-?\d+(?:\.\d+)?) °F\)")


def material_section(material_id: str, datasets: list[dict]) -> Section:
    """One material of the library as the shelf holds it: its family and form, each dataset's label, basis, conditions and use in words
    only, and each dataset's source. Nothing is read from a dataset's properties, so no value of it can be here."""
    first = datasets[0]
    lines = [f"{first['family']}, {first['architecture'].replace(' · ', ', ')}. In the library as {material_id}; its values, each with "
             "its source's page, come from the library by that id, never from this text."]
    for dataset in datasets:
        label = re.sub(r" · [A-Z]{3}\d? [−-]?\d+ °F \w+", "", dataset["dataset"])  # its test environment is said in words below
        said = [f"{label}, dataset {dataset['datasetId']}" + (", the one used when none is named" if dataset["primary"] else "")]
        if dataset.get("environment"):
            said.append(f"tested {environment_words(dataset['environment'])}")
        if dataset.get("strengthBasis"):
            said.append(f"strengths at {dataset['strengthBasis']}")
        words = " ".join(part for part in (words_only(dataset["conditions"]), words_only(dataset["application"])) if part)
        lines.append("; ".join(said) + (f": {words}" if words else "."))
        lines.append(cited(dataset["source"]))
    return Section(f"materials:{material_id}", "materials", "Material library", first["name"], "\n\n".join(lines), "materials",
                   f"{first['family']}, {first['architecture'].replace(' · ', ', ')}, material, {material_key(first['name'])}")


def material_key(name: str) -> str:
    """A material's whole name as one word its section alone is asked by, however the name is spaced or cut: "IM7 / 8552" is
    "nameim78552". A name's figures are no words to the search, so without it one adhesive of a maker's numbers is any other (ADR-0242)."""
    return "name" + re.sub(r"[^a-z0-9]", "", name.lower())


def material_names(question: str) -> set[str]:
    """The whole names of the library's materials a question says, as their sections' words; of a name inside a longer one said ("EA 9396"
    in "7781/EA 9396") the longer alone."""
    held = {material_key(section.title) for section in material_sections()}
    said = {"name" + joined for joined in joined_words(question)} & held
    return {name for name in said if not any(name[4:] in other[4:] for other in said - {name})}


@lru_cache(maxsize=1)
def material_sections() -> tuple[Section, ...]:
    """Every material of the library, in the library's order, one section each: datasets of a user's own (no rights class here) are
    never described."""
    by_material: dict[str, list[dict]] = {}
    for dataset in json.loads(LIBRARY.read_text(encoding="utf-8"))["datasets"]:
        if dataset["source"].get("rights") in RIGHTS:
            by_material.setdefault(dataset["materialId"], []).append(dataset)
    return tuple(material_section(material_id, datasets) for material_id, datasets in by_material.items())


# A clause that names our code (a file, a folder of the repository, a function or another check by its file's name): the code's, not a
# reader's, as a heading's file is (`split`)
CODE = re.compile(r"\.(?:py|toml|md)\b|\b(?:engine|fea|api|docs)/|\bconstructed-[a-z0-9-]+|\b[a-z]+(?:_[a-z0-9]+){2,}\b")


RECORD = re.compile(r"\s*\(ADR-\d+[^()]*\)")  # a bracket naming one of our decision records: ours, not a reader's


def without_code(text: str) -> str:
    """An example's source with every clause that names our code left out, cut as `words_only` cuts, and a sentence whose code a colon
    introduces ("Closed form: ...") or whose first clause is code left out whole; the rest word for word, but for a bracket naming one
    of our decision records."""
    kept: list[str] = []
    for _, sentence in cut(RECORD.sub("", text).strip().rstrip("."), "."):
        clauses = cut(sentence, ",;:")
        if CODE.search(clauses[0][1]) or any(before.startswith(":") and CODE.search(clause) for before, clause in clauses):
            continue
        said = [(before if said_any else "") + clause for said_any, (before, clause) in
                ((index > 0, pair) for index, pair in enumerate(clauses)) if not CODE.search(clause)]
        kept.append("".join(said) + ".")
    return " ".join(kept)


@lru_cache(maxsize=1)
def example_sections() -> tuple[Section, ...]:
    """Every worked example of ours, folder by folder and by name: its title, then the source that states it and how it is solved. A
    template (a name that starts with `_`) and a problem printed by another (a source that does not open "Constructed" or "Synthetic")
    are never here."""
    found: list[Section] = []
    for folder, also in EXAMPLE_FOLDERS.items():
        for path in sorted((EXAMPLES / folder).glob("*.toml")):
            if path.name.startswith("_"):
                continue
            case = tomllib.loads(path.read_text(encoding="utf-8"))
            source = str(case.get("source", "")).strip()
            if not OURS.match(source) or not case.get("title"):
                continue
            text = (f"{without_code(source)}\n\nSource: Anisotropy's own worked check, not a printed problem; our tests solve it on every change and hold "
                    "each answer it states to its tolerance. Its numbers are the example's, never a project's.")
            found.append(Section(f"examples:{path.stem}", "examples", "Worked examples", str(case["title"]), text, "examples",
                                 f"worked example, {also}"))
    return tuple(found)


# The supports and loads library (ADR-0216): one reviewed file an entry, what a support or a load means and how a part's setup states it
SUPPORTS_LOADS = REPO / "library" / "supports-loads"
GAPS_FILE = "not-yet.json"  # what a part's setup cannot state yet, beside the entries
SUPPORT_LOAD_SOURCE = ("Source: Anisotropy's own library of supports and loads, in our words; its instance is a made-up part, and our tests "
                       "check its setup with the part's own setup check on every change. Its numbers are that made-up part's, never a project's.")


def compact(value) -> str:
    """A setup's fragment as one line of JSON, as the engineer or the agent writes it."""
    return json.dumps(value, ensure_ascii=False, separators=(", ", ": "))


def support_load_section(entry: dict, names: dict[str, str]) -> Section:
    """One entry of the supports and loads library as the shelf holds it: what it means, what it holds, how a part's setup states it,
    when it is right and what to use instead, a worked example with its setup, what to check in the answer, the usual mistake, the
    words it is called by, the findings it rests on and its source."""
    lines = [entry["means"]]
    if entry.get("holds"):
        lines.append("Holds: " + ", ".join(entry["holds"]) + ".")
    lines += [f"Stated in a part's setup as: {compact(entry['states'])}", f"When it is right: {entry['when']}",
              "Instead: " + "; ".join(f"{names[other['entry']]} when {other['when']}" for other in entry["instead"]) + ".",
              f"For instance: {entry['example']['says']} Its setup: {compact(entry['example']['setup'])}",
              f"Check the answer: {entry['check']}", f"The usual mistake: {entry['mistake']}",
              "Also called: " + ", ".join(entry["words"]) + "."]
    lines += [f"Rests on: {finding}" for finding in entry.get("findings", [])]
    lines.append(SUPPORT_LOAD_SOURCE)
    return Section(f"supports-loads:{entry['id']}", "supports-loads", "Supports and loads", entry["name"], "\n\n".join(lines),
                   "supports-loads", ", ".join([entry["is"], *entry["words"]]))


def gap_section(gap: dict) -> Section:
    """What a part's setup cannot state yet, found by its words so an agent says so rather than promising it."""
    text = f"{gap['says']}\n\nWhat can be done instead: {gap['instead']}\n\nAlso called: {', '.join(gap['words'])}.\n\n{SUPPORT_LOAD_SOURCE}"
    return Section(f"supports-loads:{gap['id']}", "supports-loads", "Supports and loads", f"Not yet: {gap['name']}", text,
                   "supports-loads", ", ".join(["cannot be stated yet", *gap["words"]]))


@lru_cache(maxsize=1)
def support_load_sections() -> tuple[Section, ...]:
    """Every entry of the supports and loads library, by its file's name, then what cannot be stated yet (ADR-0216)."""
    entries = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(SUPPORTS_LOADS.glob("*.json")) if path.name != GAPS_FILE]
    names = {entry["id"]: entry["name"].lower() for entry in entries}
    gaps = json.loads((SUPPORTS_LOADS / GAPS_FILE).read_text(encoding="utf-8"))["gaps"]
    return tuple(support_load_section(entry, names) for entry in entries) + tuple(gap_section(gap) for gap in gaps)

# The repair and bonded-joint knowledge entries (ADR-0217): reviewed JSON of ours, one entry a file, each a kind of repair or joint, a
# damage, an adhesive, a check or a term, in words, with the fragment of a repair or joint table that states it.
REPAIRS_JOINTS = REPO / "library" / "repairs-joints"
ENTRY_KINDS = {"repair": "kind of repair", "joint": "kind of bonded joint", "damage": "damage", "adhesive": "adhesive", "check": "check",
               "term": "term"}
# how each table of a fragment is stated, in words: the repair description's (`repair/repair_file.py`) and the joint's (`joint.py`)
STATED = {"kind": "the repair's kind (flush unless said, or external)", "damage": "the damage's diameter (the deepest cut, or the hole)",
          "steps": "the steps (a repair's count, length and plies a step; a joint's list of steps, each its length and both adherends' "
                   "thicknesses)", "cover": "the cover plies (their angles and how far they reach past the widest cut)",
          "patch": "the patch (its angles, its overlap past the hole and its shape)", "pocket": "the pocket (what fills the deepest step)",
          "adhesive": "the adhesive (its shear modulus, the bondline's thickness, and its strengths, Poisson's ratio and fracture energies "
                      "when wanted)", "adherends": "the adherends (the modulus along the load of the one the load comes in through and "
                                                   "of the one it leaves through)", "middle": "the adherend in the middle of a double lap, with its whole thickness and the whole joint's load",
                                                   "doubler": "the adherend that is a doubler on one that runs on past both its ends",
          "applied": "the load per unit width",
          "parent": "the laminate (its material and its angles, bottom face first)"}


REPAIR_JOINT_SOURCE = "Source: Anisotropy's own repair and joint knowledge, in our words; a general rule, never a project's number."


def entry_section(entry: dict, names: dict[str, str]) -> Section:
    """One knowledge entry as the shelf holds it (ADR-0217): what it is, how the load crosses it, when it is right and what instead, the
    usual mistake, what to check and how our model states it. Its example (a sentence and a whole table of made-up values) is the entry's
    proof, never a section's: no number of it is handed to a reader, so the reader takes its numbers from the project."""
    lines = [entry["means"], f"How the load goes: {entry['carries']}", f"When it is right: {entry['when']}",
             "Instead: " + "; ".join(f"{names[other['entry']]} when {other['when']}" for other in entry["instead"]) + ".",
             f"The usual mistake: {entry['mistake']}", f"Check the answer: {entry['check']}",
             "Stated on our model by " + "; ".join(STATED[table] for table in entry["states"]) + ".", REPAIR_JOINT_SOURCE]
    return Section(f"repairs-joints:{entry['id']}", "repairs-joints", "Repair and joint knowledge", entry["name"], "\n\n".join(lines),
                   "repairs-joints", f"{ENTRY_KINDS[entry['is']]}, {', '.join(entry['words'])}")


def repair_joint_gap_section(gap: dict) -> Section:
    """What our repair and joint descriptions cannot state yet, found by its words so an agent says so rather than promising it."""
    text = f"{gap['says']}\n\nWhat can be done instead: {gap['instead']}\n\n{REPAIR_JOINT_SOURCE}"
    return Section(f"repairs-joints:{gap['id']}", "repairs-joints", "Repair and joint knowledge", f"Not yet: {gap['name']}", text,
                   "repairs-joints", ", ".join(["cannot be stated yet", *gap["words"]]))


@lru_cache(maxsize=1)
def repair_entry_sections() -> tuple[Section, ...]:
    """Every repair and joint knowledge entry, by its file's name, one section each (ADR-0217): what the repair's chat searches beside
    its pages."""
    entries = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(REPAIRS_JOINTS.glob("*.json")) if path.name != GAPS_FILE]
    names = {entry["id"]: entry["name"].lower() for entry in entries}
    return tuple(entry_section(entry, names) for entry in entries)


def repair_joint_sections() -> tuple[Section, ...]:
    """The entries, then what our repair and joint descriptions cannot state yet: what the one shelf holds of them (ADR-0217)."""
    gaps = json.loads((REPAIRS_JOINTS / GAPS_FILE).read_text(encoding="utf-8"))["gaps"]
    return repair_entry_sections() + tuple(repair_joint_gap_section(gap) for gap in gaps)


# Published finite element examples (ADR-0211 amendment 1): reviewed JSON of ours, one example a file, set up in our form on its own
# part with the result its source states and ours beside it, both held by a test (`fea/tests/test_fe_examples.py`). The shelf holds what
# the example is, what it shows of stating a setup and how to check an answer: never a result, which stays in the file as its proof.
FE_EXAMPLES = REPO / "library" / "fe-examples"
FE_EXAMPLE_STATED = ("supports", "loads", "analysis", "modes")  # what of an example's setup its section shows
FE_EXAMPLE_SOURCE = ("Source: a published finite element example, credited in its file and set up in our form on its own part; our tests "
                     "solve it with the part job on every change and hold the answer to the result its source states. Its setup names its "
                     "own part's walls and edges, and its numbers are the example's, never a project's.")


def fe_example_section(entry: dict) -> Section:
    """One published finite element example as the shelf holds it: what it is, what it shows of stating a setup, its supports, loads and
    analysis as a part's setup states them, how to check an answer and the words it is called by. Never its source's result or ours."""
    stated = {key: entry["setup"][key] for key in FE_EXAMPLE_STATED if key in entry["setup"]}
    lines = [entry["means"], "What it shows: " + " ".join(entry["teaches"]), f"Stated in a part's setup as: {compact(stated)}",
             f"Check the answer: {entry['check']}", "Also called: " + ", ".join(entry["words"]) + ".", FE_EXAMPLE_SOURCE]
    return Section(f"fe-examples:{entry['id']}", "fe-examples", "Finite element examples", entry["name"], "\n\n".join(lines),
                   "fe-examples", ", ".join(["finite element example", *entry["words"]]))


@lru_cache(maxsize=1)
def fe_example_sections() -> tuple[Section, ...]:
    """Every published finite element example, by its file's name, one section each (ADR-0211 amendment 1)."""
    return tuple(fe_example_section(json.loads(path.read_text(encoding="utf-8"))) for path in sorted(FE_EXAMPLES.glob("*.json")))


# Worked repair examples (ADR-0242): reviewed JSON of ours, one example a file, a repair or a bonded joint that a public report works out,
# tests or lays down step by step. The words are ours and hold no number; the numbers the source prints, each with its page, stay in the
# file for a person to read (`worked_repair`), and are never handed to a model, which could take one for the project's.
WORKED_REPAIRS = REPO / "library" / "worked-repairs"
WORKED_REPAIR_KINDS = {"calculation": "worked calculation", "tested repair": "repair with its test result", "procedure": "repair procedure"}
WORKED_REPAIR_RULE = ("A worked example explains a method: its numbers are printed at its source and are never a project's, whose own come from "
                      "its own calculation. The aircraft's structural repair manual governs a real repair.")


@lru_cache(maxsize=1)
def worked_repairs() -> dict[str, dict]:
    """Every worked repair example's file, by its id, in the order of the ids."""
    entries = (json.loads(path.read_text(encoding="utf-8")) for path in sorted(WORKED_REPAIRS.glob("*.json")))
    return {entry["id"]: entry for entry in entries}


def pages_said(pages: list[str]) -> str:
    """The printed pages an example rests on: "printed page 14" or "printed pages 14, 62"."""
    return f"printed page{'s' if len(pages) > 1 else ''} {', '.join(pages)}"


def worked_repair_source(source: dict) -> str:
    """Where an example is from, as a reader finds it: the report, its year and title, who wrote it, where in it, its pages, its link and
    its terms; a handbook no longer in force says so."""
    report = f"{source['report']} ({source['year']}{', ' + source['label'] if source.get('label') else ''})"
    parts = [report, source["title"], source["authors"], source["where"], pages_said(source["pages"]), source.get("url"), source["rights"]]
    return "Source: " + ". ".join(str(part).rstrip(".") for part in parts if part) + "."


def worked_repair_section(entry: dict) -> Section:
    """One worked repair example as the shelf holds it (ADR-0242): the case, how it is worked or made, what came out and what to take
    from it, in words with no number, then its source. The numbers the source prints are never here."""
    lines = [entry["means"], "How it is done: " + " ".join(entry["method"]), f"What came out: {entry['came_out']}",
             f"What to take from it: {entry['lesson']}", WORKED_REPAIR_RULE, worked_repair_source(entry["source"])]
    return Section(f"worked-repairs:{entry['id']}", "worked-repairs", "Worked repair examples", entry["name"], "\n\n".join(lines),
                   "worked-repairs", ", ".join([WORKED_REPAIR_KINDS[entry["kind"]], *entry["words"]]))


@lru_cache(maxsize=1)
def worked_repair_sections() -> tuple[Section, ...]:
    """Every worked repair example, by its id, one section each (ADR-0242)."""
    return tuple(worked_repair_section(entry) for entry in worked_repairs().values())


# The airfoil shelf (ADR-0218): named outlines, one reviewed file an entry, proved by `airfoil_library.proof` in our tests
AIRFOILS = REPO / "library" / "airfoils"
AIRFOIL_FAMILIES = {"naca4": "NACA four-digit", "naca5": "NACA five-digit", "naca6": "NACA 6-series", "other": "other"}
AIRFOIL_WORDS = "airfoil, aerofoil, wing section, section shape, profile, naca, outline"
# names an engineer often asks for that the shelf does not hold yet, written joined as the search reads a designation: the 230-series and
# the 6-series' common members, and well-known sections of other designers
NOT_HELD = ("naca23012", "naca23015", "naca23018", "naca23021", "naca23024", "naca63215", "naca63412", "naca64215", "naca64415",
            "naca65215", "naca65415", "naca66215", "s1223", "s1210", "e387", "e423", "sd7062", "sd7037", "fx63", "clarky", "ag35",
            "mh32", "rg15")


def percent(ratio: float) -> str:
    """A fraction of the chord as a percentage, as an airfoil's name says it: 0.12 is "12", 0.00253 is "0.253"."""
    return f"{ratio * 100:.3f}".rstrip("0").rstrip(".")


def airfoil_section(entry: dict) -> Section:
    """One airfoil of the shelf as the one search holds it: what its name says, how it is drawn, its open trailing edge, how to use it,
    the names it is called by and its source."""
    family, source = AIRFOIL_FAMILIES[entry["family"]], entry["source"]
    public = entry["rights"] == "Public domain"
    if entry["naca"] is not None:
        drawn = (f"Drawn from its digits by Anisotropy's own code from the {family} series' formulas, so a part drawn with it is exact to "
                 "the formula.")
    elif public:
        drawn = f"Its points are those of {source['table']}, page {source['page']}, as printed."
    else:  # the private store (ADR-0218 amendment 1): the publisher's file, held for our agents and never republished
        drawn = f"Its points are those of the published file {source['table']}, held for our agents alone and never republished."
    checked = ("Our tests check this entry against its name on every change" if public else
               "The store checks this entry when it is loaded and again when it is read")
    shape = "symmetric" if not entry["camber"]["ratio"] else "cambered"
    text = "\n\n".join([
        entry["means"],
        f"A {shape} {family} airfoil. {drawn} Its trailing edge is open, {percent(entry['trailing_edge'])} % of the chord thick.",
        f"To use it: name it as the airfoil of a rib's outline or a wing by its name, {entry['name']}, at the chord the part has; its "
        "outline is in fractions of the chord, so the chord scales it.",
        "Also called: " + ", ".join(entry["words"]) + ".",
        f"Source: {source['report']} ({entry['rights'].lower()}). {checked}: x increasing on both surfaces, no crossing, its "
        "thickness and camber within 0.1 % of the chord."])
    shares = [f"pct{percent(entry['thickness']['ratio'])} thick"] + ([f"pct{percent(entry['camber']['ratio'])} camber"] if entry["camber"]["ratio"] else [])
    return Section(f"airfoils:{entry['id']}", "airfoils", "Airfoils", entry["name"], text, "airfoils",
                   ", ".join([AIRFOIL_WORDS, shape, family.lower(), *entry["words"], *shares]))


def airfoil_gap_section(entries: list[dict], stored: tuple[dict, ...] = ()) -> Section:
    """What the shelf does not hold, found by the names an engineer may use, so an agent asks for the coordinates rather than guess them.
    With the private store (ADR-0218 amendment 1) it says how many of each family the store adds, and a name the store holds is no
    longer one of the names this section is found by."""
    held = ", ".join(entry["name"] for entry in entries)
    if stored:
        counts: dict[str, int] = {}
        for entry in stored:
            counts[AIRFOIL_FAMILIES[entry["family"]]] = counts.get(AIRFOIL_FAMILIES[entry["family"]], 0) + 1
        eppler = sum(entry["name"].lower().startswith("eppler") for entry in stored)
        families = ", ".join(f"{n} {label}" + (f" ({eppler} of them Eppler)" if label == "other" and eppler else "")
                             for label, n in counts.items())
        holds = (f"The airfoil shelf holds {held}, drawn from their digits, and {len(stored)} more sections of the UIUC Airfoil "
                 f"Coordinates Database ({families}), each found by its name. An airfoil that no name finds (a Selig, Wortmann or "
                 "Clark section, or any other)")
        names = {name.replace(" ", "").replace("-", "") for entry in stored for name in (entry["id"], *entry["words"])}
        not_held = [name for name in NOT_HELD if name not in names]
    else:
        holds = (f"The airfoil shelf holds these airfoils alone: {held}. An airfoil it does not hold (a NACA five-digit such as 23012, a "
                 "6-series, an Eppler, Selig, Wortmann or Clark section, or any other)")
        not_held = list(NOT_HELD)
    text = (f"{holds} is never drawn from a guess or from a near name: say that the shelf does not hold its coordinates and ask for "
            "them, pasted or as a .dat file, which stay with that model alone; offer a held airfoil as a stand-in only as a question."
            "\n\nSource: Anisotropy's own airfoil shelf.")
    return Section("airfoils:not-held", "airfoils", "Airfoils", "An airfoil the shelf does not hold", text, "airfoils",
                   f"{AIRFOIL_WORDS}, not held, coordinates, dat file, five-digit, 6-series, eppler, selig, wortmann, clark y, custom airfoil, "
                   + ", ".join(not_held))


# the private store's entries (ADR-0218 amendment 1), already proved, handed here by `airfoil_library.keep_level`: this module reads no
# database, so the MCP server's tests can load it alone
_stored_airfoils: tuple[dict, ...] = ()
# their sections' ids, which `find` leaves out of its word counts, each with the words of its names that hold a digit (e387, 23012,
# naca23012), one of which a question must hold for `find` to score that section
_stored_ids: dict[str, frozenset[str]] = {}


_stored_keys: frozenset[str] = frozenset()


def joined_words(question: str) -> set[str]:
    """Up to five neighbouring pieces of letters and digits of a question, joined: "NACA 64-008A" gives "naca64008a"."""
    pieces = re.findall(r"[a-z0-9]+", question.lower())
    return {"".join(pieces[i:j]) for i in range(len(pieces)) for j in range(i + 1, min(i + 5, len(pieces)) + 1)}


def _name_keys(entry: dict) -> frozenset[str]:
    names = [entry["id"], entry["name"], *entry["words"]]
    found = {word for name in names for word in words_of(name)} | {word for name in names for word in named_words(name)}
    found |= {re.sub(r"[^a-z0-9]", "", name.lower()) for name in names}
    return frozenset(word for word in found if len(word) >= 3 and any(c.isdigit() for c in word) and not word.startswith("pct"))


def hold_stored_airfoils(entries: tuple[dict, ...]) -> None:
    """The one search holds the private store's entries from now on; the shelf's sections are made again only when they changed."""
    global _stored_airfoils, _stored_ids, _stored_keys
    if entries is not _stored_airfoils and entries != _stored_airfoils:
        _stored_airfoils = entries
        _stored_ids = {f"airfoils:{entry['id']}": _name_keys(entry) for entry in entries}
        _stored_keys = frozenset(key for keys in _stored_ids.values() for key in keys)
        airfoil_sections.cache_clear()


@lru_cache(maxsize=1)
def airfoil_sections() -> tuple[Section, ...]:
    """Every airfoil of the shelf, by its file's name, then the private store's by id, then what neither holds (ADR-0218)."""
    entries = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(AIRFOILS.glob("*.json"))]
    stored = _stored_airfoils
    return (tuple(airfoil_section(entry) for entry in (*entries, *stored))
            + ((airfoil_gap_section(entries, stored),) if entries else ()))


def shelf_sections() -> tuple[Section, ...]:
    """What the one search every agent calls holds (ADR-0211): every page's sections of every subject, the library's materials, our
    worked examples, the supports and loads library (ADR-0216), the repair and joint knowledge entries (ADR-0217), the airfoil
    shelf (ADR-0218) and the published finite element examples (ADR-0211 amendment 1). The worked repair examples have places of
    their own beside it (`find_on_shelf`, ADR-0242)."""
    return (sections() + material_sections() + example_sections() + support_load_sections() + repair_joint_sections() + airfoil_sections()
            + fe_example_sections())


def find(question: str, among: tuple[Section, ...] | None = None, limit: int = 2) -> list[tuple[Section, float]]:
    """The sections a question's words find, best first, each with its score; none when no word of the question is in any section. The
    sections searched are `among`, by default every section but the wing's and the references'. Where the subjects searched take it,
    the order and the score are the words' and the meaning's together (`fused`)."""
    among = of_subject() if among is None else among
    return fused(question, by_words(question, among), among)[:limit]


MANY_WORDS = 60  # a question of more different words than this is held to those the sections hold before it is scored


def by_words(question: str, among: tuple[Section, ...], counted_in: tuple[Section, ...] | None = None) -> list[tuple[Section, float]]:
    """Every section of `among` that shares a word with the question, best first, by the words alone (BM25). How rare a word is and how
    long a section is on average are counted over `counted_in`, by default the sections searched, so the scores of two sets counted over
    one of them can be laid side by side."""
    asked = set(words_of(question)) | set(named_words(question)) | material_names(question)
    if _stored_keys:  # a stored airfoil's name written in pieces ("NACA 64-008A", "64(2)-215"), joined as its section holds it
        asked |= joined_words(question) & _stored_keys
    if not asked or not among:
        return []
    bags = [section.words for section in among]
    others = among if counted_in is None else counted_in
    # how rare a word is and how long a section is on average are counted without the private airfoil store's sections (ADR-0218
    # amendment 1), so holding them moves no other section's rank: they are scored by the same counts as every other
    counted = [section.words for section in others if section.id not in _stored_ids] or bags
    average = sum(len(bag) for bag in counted) / len(counted)
    sought = asked & set().union(*bags) if len(asked) > MANY_WORDS else asked  # a word that no section holds adds nothing to any
    holding = {word: sum(word in bag for bag in map(set, counted)) for word in sought}
    found: list[tuple[Section, float]] = []
    for section, bag in zip(among, bags):
        if section.id in _stored_ids and not asked & _stored_ids[section.id]:
            continue  # a stored airfoil is found by its name alone, never by the words every airfoil shares
        score = 0.0
        for word in sought:
            count = bag.count(word)
            if not count:
                continue
            rarity = math.log(1 + (len(counted) - holding[word] + 0.5) / (holding[word] + 0.5))
            score += rarity * count * (K1 + 1) / (count + K1 * (1 - B + B * len(bag) / average))
        if score > 0:
            found.append((section, round(score, 6)))
    found.sort(key=lambda pair: (-pair[1], pair[0].id))
    return found


# The worked repair examples' own places in the one search (ADR-0242). Ranked among the shelf's sections they put older questions' right
# sections out of the first three; so the shelf is ranked as it was, without them, and up to EXAMPLES_SHOWN of them follow. An example is
# shown only where it answers about as well as the pages do: its score, by the shelf's own word counts, is at least EXAMPLE_SHARE of the
# best section's, and it shares two words with the question, since a long case holds most single words. All three were fixed before the
# independent questions were ranked with them.
EXAMPLES_SHOWN, EXAMPLE_SHARE, EXAMPLE_WORDS = 3, 0.6, 2


def find_worked_repairs(question: str, limit: int = EXAMPLES_SHOWN) -> list[tuple[Section, float]]:
    """The worked repair examples a question finds, best first, each scored as a section of the shelf would be; none where the shelf's
    pages answer it better."""
    shelf = shelf_sections()
    asked = set(words_of(question)) | set(named_words(question))
    best = next((score for _, score in by_words(question, shelf)), 0.0)
    return [(section, score) for section, score in by_words(question, worked_repair_sections(), shelf)
            if score >= EXAMPLE_SHARE * best and len(asked & set(section.words)) >= EXAMPLE_WORDS][:limit]


def find_on_shelf(question: str, limit: int = 4) -> list[tuple[Section, float]]:
    """The one search (ADR-0211): the shelf's sections as `find` ranks them, `limit` of them at most, then the worked repair examples the
    question finds in places of their own, so an example never takes a page's place (ADR-0242)."""
    return find(question, among=shelf_sections(), limit=limit) + find_worked_repairs(question)


def worked_repair_cited(section_id: str) -> tuple[str, str | None] | None:
    """Where a worked repair example is from, short enough to stand beside its name, and its link: "NASA CR-159056 (1979), printed page
    14". None for any other section, whose document and title are its source."""
    entry = worked_repairs().get(section_id.removeprefix("worked-repairs:")) if section_id.startswith("worked-repairs:") else None
    if entry is None:
        return None
    source = entry["source"]
    return f"{source['report']} ({source['year']}{', ' + source['label'] if source.get('label') else ''}), {pages_said(source['pages'])}", source.get("url")


PART_BESIDE = 2  # how many sections of the part's theory are placed ahead of what the plain pages found


def find_at_start(question: str, limit: int = 2) -> list[tuple[Section, float]]:
    """What a question asked before anything is set up finds (ADR-0124 amendment 5): the pages of no one subject, as `find` reads
    them. Where their best match is a page's list of what is not modeled yet, or there is none, the part's own theory is searched
    as well and its best sections are placed ahead of everything the plain pages found, which all stays: a gap is said only after
    the part's pages were looked in, since what the coupon's pages leave out a part's may hold, and a question of what is not
    modeled still reads every list it found."""
    plain = find(question, limit=limit)
    if plain and plain[0][0].title != GAPS:
        return plain
    return find(question, among=part_theory_sections(), limit=PART_BESIDE) + plain


CHAT_BESIDE = 2  # how many of the shelf's sections stand beside what the pages of the chat's own subject found


def find_for_chat(question: str, limit: int = 2, first: list[tuple[Section, float]] | None = None) -> list[tuple[Section, float]]:
    """What a question asked in the site's chat finds (ADR-0242): what its own pages found, `first` or as `find_at_start` reads them, all
    of it and in its order; then up to CHAT_BESIDE sections of the one shelf that match the question better than the best of those, by
    the shelf's own word counts, so a material, a worked example or another subject's page is found where the pages have less to say; then
    the published repairs the question finds (`find_worked_repairs`)."""
    pages = first or find_at_start(question, limit=limit)
    ranked = by_words(question, shelf_sections())
    held = {section.id for section, _ in pages}
    best = max((score for section, score in ranked if section.id in held), default=0.0)
    beside = [(section, score) for section, score in ranked if section.id not in held and score > best][:CHAT_BESIDE]
    return pages + beside + find_worked_repairs(question)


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
