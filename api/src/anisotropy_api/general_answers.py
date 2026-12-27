"""A question asked in the FEA section before anything is set up, answered in words (ADR-0124). There is no result to read: the sections
of our own theory pages that the question's words find (`theory.find`) go to a model with the question, and it answers in a fixed
schema: the answer, the ids of the sections it rests on, whether they cover the question, and the kind of work the question asks to set
up, from those the page offers, or none. The guard is the why answers' (ADR-0102): the answer stands only when every number in it is the
question's, since there is no fact sheet; a number of the theory pages is said in words. A ply named by its angle ("the 90-degree ply")
is the name of a kind of ply, not a value, and stands; so do the name of a material or
an airfoil shown, the temperature a material shown was tested at, what an airfoil's name says of its shape,
and the year and the document number that name a source shown (ADR-0242). The sections are named by the page from their
ids, and an id or a kind that was not offered is dropped. The page sets nothing up on the model's word: a kind named is offered as a
button.

With no model nothing is written: the page names the sections found.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .assistant import _sentences, number_guard
from .result_answers import MAX_ANSWER
from .theory import TESTED_AT, Section, material_key, material_names, material_sections
from .verdict_guard import verdict_guard

# The kinds of FEA work the page may offer to set up, with the words the model reads them by (ADR-0124); the wing is offered since it joined FEA (ADR-0118 amendment 1).
# A plate is set up on the coupon's page, as its Test (ADR-0088 amendment 9), so the coupon's words name it.
KIND_WORDS = {
    "coupon": ("a test coupon (tension, compression, shear or bending; open-hole or unnotched), or a laminated plate held and loaded where "
               "the engineer says, on its edges or its face (as a plate simply supported on its edges under a pressure), set up from its "
               "material and layup"),
    "wing": "a wing: its skins, spars and ribs under flight loads",
}
NONE = "none"
# A ply named by its angle, "the 90-degree ply", "the 0° and ±45° plies": the angles a layup is written in, with a degree sign or the
# word, are the names of kinds of ply and no value of a result, so the guard reads past them (ADR-0121 amendment 6). Any other number
# still needs the question.
PLY_ANGLE = re.compile(r"(?<![\w.])[±+\-−]?(?:0|15|30|45|60|75|90)(?:\s*°|\s*-?\s*degrees?\b)")


# The sections whose title is a name with figures in it: a material ("EA 9396", "IM7 / 8552") or an airfoil ("NACA 2412")
NAMED = {"materials", "airfoils"}
# What makes a number a value of something: a unit, a percent sign or an equals sign right after it
UNIT = r"(?!\s*(?:%|°|=|percent\b|[MGk]?Pa\b|[kM]?psi\b|ksi\b|Msi\b|[kM]?N\b|lbf?\b|mm\b|in\b|k?g\b|J\b|K\b|degrees?\b))"


def names_read_past(text: str, found: list[Section]) -> str:
    """The answer without the names of the materials and airfoils it was shown (ADR-0242): the figures of a name are no value, so the
    guard reads past them. A name is a section's title, a part of it between its strokes, or the name of a library material that a section
    shown says in its text ("AS4/3501-6 plies"), however it is spaced; and a figure of four digits or more in a title is a designation
    ("5052 aluminium", "7781 glass") unless a unit makes it a value."""
    titles = [s.title for s in found if s.subject in NAMED]
    said = {key for s in found for key in material_names(s.shown)}
    titles += [m.title for m in material_sections() if material_key(m.title) in said]
    names = {name for title in titles for name in (title, *title.split(" / ")) if re.search(r"[A-Za-z]", name) and re.search(r"\d", name)}
    for name in sorted(names, key=len, reverse=True):
        pieces = re.findall(r"[A-Za-z]+|\d+(?:\.\d+)?|[^\w\s]", name)
        text = re.sub(r"(?<!\w)" + r"\s*".join(re.escape(piece) for piece in pieces) + r"(?!\w)", " ", text, flags=re.I)
    for designation in {figure for title in titles for figure in re.findall(r"(?<![\d.])\d{4,}(?![\d.])", title)}:
        text = re.sub(rf"(?<![\w.,]){designation}(?![\w]|[.,]\d){UNIT}", " ", text)
    return text


def conditions_read_past(text: str, found: list[Section]) -> str:
    """The answer without the test temperatures of the materials it was shown and without what a shown airfoil's name says of its shape
    (ADR-0242): what a dataset is chosen by and what a name means are no values of a result. Only with its unit, and only as the section
    prints it: "250 °F" where a dataset was tested at 250 °F, "2 %" of NACA 2412."""
    for section in found:
        if section.subject == "materials":
            for degrees in set(TESTED_AT.findall(section.shown)):
                text = re.sub(rf"(?<![\w.]){re.escape(degrees).replace('\\-', '[-−]')}\s*(?:°\s*|degrees\s+)?F\b", " ", text)
        if section.subject == "airfoils":
            for share in set(re.findall(r"(\d+(?:\.\d+)?) %", section.shown.split("\n\n")[0])):
                text = re.sub(rf"(?<![\w.,]){re.escape(share)}\s*(?:%|percent\b)", " ", text)
    return text


# What a source is named by: its year, its document's number ("CR-159056", "NCP-RP-2009-028") and a numbered report ("Report 460")
YEAR = re.compile(r"(?<![\w./-])(?:19|20)\d\d(?![\w/-]|[.,]\d)")
DOCUMENT = re.compile(r"(?<![\w./-])[A-Za-z]\w*(?:-\w+)+(?![\w/-])|\bReport \d+\b")


def sources_read_past(text: str, found: list[Section]) -> str:
    """The answer without the years and document numbers that name the sources of the sections it was shown (ADR-0242): "the NCAMP 2019
    means" says which data they are. They are read from a section's source lines and from the line that names a material's dataset, never
    from a section's own text, and a year with a unit after it is a value."""
    for section in found:
        parts = section.shown.split("\n\n")
        said = "\n".join([part for part in parts if part.startswith("Source: ")]
                         + [part.split(";")[0].split(": ")[0] for part in parts if section.subject == "materials" and ", dataset " in part])
        for document in sorted({name for name in DOCUMENT.findall(said) if re.search(r"\d", name)}, key=len, reverse=True):
            text = re.sub(rf"(?<![\w-]){re.escape(document)}(?![\w-])", " ", text, flags=re.I)
        for year in set(YEAR.findall(said)):
            text = re.sub(rf"(?<![\w.,-]){year}(?![\w-]|[.,]\d){UNIT}", " ", text)
    return text


def general_schema(ids: list[str], kinds: list[str]) -> dict[str, Any]:
    """The model's answer: its text, the sections it rests on from those shown, whether they cover the question, and a kind to set up."""
    properties: dict[str, Any] = {"answer": {"type": "string"}, "covered": {"type": "boolean"}}
    if ids:  # with no section found there is none to name
        properties["sections"] = {"type": "array", "items": {"type": "string", "enum": list(ids)}}
    if kinds:
        properties["start"] = {"type": "string", "enum": [*kinds, NONE]}
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def general_view(question: str, found: list[Section], kinds: list[str]) -> dict[str, Any]:
    """What the model may see: the question, the sections found, each with its id, where it is from and its text, and the kinds of work
    offered with what each is. Nothing of a model, a result or a person."""
    return {"question": question, "sections": [{"id": s.id, "from": s.cited(), "text": s.shown} for s in found],
            "kinds": [{"id": kind, "is": KIND_WORDS[kind]} for kind in kinds]}


@dataclass(frozen=True)
class KeptGeneral:
    prose: tuple[str, ...] = ()
    sources: tuple[Section, ...] = ()
    covered: bool = False
    withheld: bool = False
    reason: str | None = None
    start: str | None = None


def general_guard(raw: dict[str, Any], question: str, found: list[Section], kinds: list[str]) -> KeptGeneral:
    """What of the model's answer stands. The kind to set up stands when it is one offered, whatever becomes of the text; the text only
    when every number in it is the question's; the sections are those it named among the ones shown; `covered` needs one of them."""
    start = raw.get("start") if raw.get("start") in kinds else None
    text = raw.get("answer")
    if not isinstance(text, str) or not text.strip():
        return KeptGeneral(reason="the model's answer held no text", start=start)
    if len(text) > MAX_ANSWER:
        return KeptGeneral(withheld=True, reason="the model's answer was longer than an answer here may be", start=start)
    guard = number_guard(PLY_ANGLE.sub(" ", conditions_read_past(names_read_past(sources_read_past(text, found), found), found)), {"the question": question})
    if not guard.ok:
        return KeptGeneral(withheld=True, reason="the model's answer held numbers that are not in the question: " + ", ".join(guard.offending), start=start)
    words = verdict_guard(text, None)  # no result to hold it to: only that it decides nothing for the engineer (ADR-0139)
    if not words.ok:
        return KeptGeneral(withheld=True, reason=words.reason, start=start)
    named = raw.get("sections") if isinstance(raw.get("sections"), list) else []
    sources = tuple(s for s in found if s.id in named)
    covered = raw.get("covered") is True and bool(sources)
    return KeptGeneral(prose=_sentences(text), sources=sources if covered else (), covered=covered, start=start)
