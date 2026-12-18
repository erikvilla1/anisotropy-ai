"""A question asked in the FEA section before anything is set up, answered in words (ADR-0124). There is no result to read: the sections
of our own theory pages that the question's words find (`theory.find`) go to a model with the question, and it answers in a fixed
schema: the answer, the ids of the sections it rests on, whether they cover the question, and the kind of work the question asks to set
up, from those the page offers, or none. The guard is the why answers' (ADR-0102): the answer stands only when every number in it is the
question's, since there is no fact sheet; a number of the theory pages is said in words. A ply named by its angle ("the 90-degree ply")
is the name of a kind of ply, not a value, and stands. The sections are named by the page from their
ids, and an id or a kind that was not offered is dropped. The page sets nothing up on the model's word: a kind named is offered as a
button.

With no model nothing is written: the page names the sections found.

The design library is shown too (ADR-0214 amendment 7): the designs `design_find.find_designs` finds for the question's words, each by
its id, name, what it is and its named sizes, under a rule; none found is shown as none, so "do we have a design for X" is answered from
the library and not from the theory pages. A design's own sizes may be said back, so the guard reads them as numbers the answer may hold,
and a design the answer rests on is named by its id in 'designs'; one not shown is dropped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .assistant import _sentences, number_guard
from .result_answers import MAX_ANSWER
from .theory import Section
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


# The rule the model reads the library's designs by (ADR-0214 amendment 7), shown with them whenever the library was read; an empty list
# is shown too, so "do you have a design for a drone motor arm?" is answered that the library has none.
LIBRARY_DESIGNS_RULE = ("These are the designs the product's design library holds that are close to the question's words, each a whole "
                        "part drawn at named sizes that the engineer can start a part from on the Part analysis page, by asking for it "
                        "with their own sizes. When the question asks whether the library has a design, which design is closest, or for "
                        "a starting design or a part like one, answer from these and not from the sections: name the closest one first by "
                        "its name and say plainly what it is; its named sizes may be given with their values and units as listed, and a "
                        "size the question gives is the engineer's to set on it. List in 'designs' the ids of those the answer names and "
                        "set 'covered' to true. When none of them is the part asked about, or none is listed, say plainly that the "
                        "library has no design for it yet and that the part can still be described in words to be drawn; never invent a "
                        "design. A question of theory is answered from the sections, as before, and names no design.")


def general_schema(ids: list[str], kinds: list[str], designs: list[str] | None = None) -> dict[str, Any]:
    """The model's answer: its text, the sections it rests on from those shown, whether they cover the question, a kind to set up, and,
    with designs shown, those it names."""
    properties: dict[str, Any] = {"answer": {"type": "string"}, "covered": {"type": "boolean"}}
    if ids:  # with no section found there is none to name
        properties["sections"] = {"type": "array", "items": {"type": "string", "enum": list(ids)}}
    if designs:
        properties["designs"] = {"type": "array", "items": {"type": "string", "enum": list(designs)}}
    if kinds:
        properties["start"] = {"type": "string", "enum": [*kinds, NONE]}
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def general_view(question: str, found: list[Section], kinds: list[str], designs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """What the model may see: the question, the sections found, each with its id, where it is from and its text, and the kinds of work
    offered with what each is. With `designs` (`part_start.shown_designs`, an empty list when the library holds none close), the library's
    designs under their rule; None when the library could not be read, and then nothing of it. Nothing of a model, a result or a person."""
    view: dict[str, Any] = {"question": question, "sections": [{"id": s.id, "from": s.cited(), "text": s.shown} for s in found],
                            "kinds": [{"id": kind, "is": KIND_WORDS[kind]} for kind in kinds]}
    if designs is not None:
        view["library_designs"] = {"rule": LIBRARY_DESIGNS_RULE, "designs": [
            {"id": d["design"], "name": d["name"], "is": d["is"], "sizes": [dict(size) for size in d["sizes"]]} for d in designs]}
    return view


def design_sizes(designs: list[dict[str, Any]] | None) -> list[float]:
    """The named sizes' values of the designs shown: numbers an answer may say back as the design's own."""
    return [float(size["value"]) for d in designs or [] for size in d["sizes"]
            if isinstance(size.get("value"), (int, float)) and not isinstance(size.get("value"), bool)]


@dataclass(frozen=True)
class KeptGeneral:
    prose: tuple[str, ...] = ()
    sources: tuple[Section, ...] = ()
    covered: bool = False
    withheld: bool = False
    reason: str | None = None
    start: str | None = None
    designs: tuple[str, ...] = ()


def general_guard(raw: dict[str, Any], question: str, found: list[Section], kinds: list[str],
                  designs: list[dict[str, Any]] | None = None) -> KeptGeneral:
    """What of the model's answer stands. The kind to set up stands when it is one offered, whatever becomes of the text; the text only
    when every number in it is the question's or a named size of a design shown; the sections and designs are those it named among the
    ones shown; `covered` needs one of them."""
    start = raw.get("start") if raw.get("start") in kinds else None
    text = raw.get("answer")
    if not isinstance(text, str) or not text.strip():
        return KeptGeneral(reason="the model's answer held no text", start=start)
    if len(text) > MAX_ANSWER:
        return KeptGeneral(withheld=True, reason="the model's answer was longer than an answer here may be", start=start)
    guard = number_guard(PLY_ANGLE.sub(" ", text), {"the question": question, "the designs' sizes": design_sizes(designs)})
    if not guard.ok:
        return KeptGeneral(withheld=True, reason=("the model's answer held numbers that are not in the question"
                                                  + (" or the designs' sizes" if designs else "") + ": " + ", ".join(guard.offending)), start=start)
    words = verdict_guard(text, None)  # no result to hold it to: only that it decides nothing for the engineer (ADR-0139)
    if not words.ok:
        return KeptGeneral(withheld=True, reason=words.reason, start=start)
    named = raw.get("sections") if isinstance(raw.get("sections"), list) else []
    sources = tuple(s for s in found if s.id in named)
    said = raw.get("designs") if isinstance(raw.get("designs"), list) else []
    shown = tuple(d["design"] for d in designs or [] if d["design"] in said)
    covered = raw.get("covered") is True and bool(sources or shown)
    return KeptGeneral(prose=_sentences(text), sources=sources if covered else (), covered=covered, start=start,
                       designs=shown if covered else ())
