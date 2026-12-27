"""The few short written forms in which a strength is copied from one adherend to the other, or kept beside a new stiffness, without asking (ADR-0184 amendment 49).

The rule is one and it is in one place: the whole message has to be made of these forms, with every word, number and sign of it used up. Anything left over ("at 70 %",
"with a lower strength", "except the strength", "Their yield is 200 MPa.") may weaken what is copied or kept, so the engineer is asked. A new form is added here only where
none of its words can say anything of a strength. Nothing here computes a result (ADR-0001)."""

from __future__ import annotations

import re

_PLACES = {"load_in": "@i", "load_out": "@o"}
STUFF = r"(?:material|metal|alloy|laminate|composite|stock|grade)"
_NUMBER = r"\d+(?:\.\d+)?"
_LENGTH = rf"{_NUMBER}\s*-?\s*(?:mm|cm|in|inch(?:es)?)\b"
_SIZE = rf"{_LENGTH}(?:\s+(?:thick|long|wide))?"
_STIFF = rf"(?:(?:to|at|with)\s+)?{_NUMBER}\s*(?:gpa|msi)"
_PLIES = rf"(?:laid\s+)?(?:from|of|in)\s+{_LENGTH}\s+plies"
_THE = r"(?:(?:the|a|an|both|each|two)\s+)*+"  # possessive, as every loop here is: a long message is read once, and never over again
_AND = r"\s*(?:,\s*(?:and|but)|,|\band|\bbut)\s+"
_VERB = r"(?:(?:please|now|then|and|instead)\s+)*+(?:make|change|set|use|switch|put|try|take)\s+"
_BE = r"(?:\s+(?:to|is|are|to\s+be))?"

_ITS = r"(?:the|its|their|all|all\s+the|both)"
_STAYS = (r"(?:(?:is|are|stays?|remains?)\s+(?:the\s+same|unchanged|as\s+(?:it\s+(?:is|was)|they\s+(?:are|were)|is|before|given))|the\s+same|unchanged"
          r"|as\s+(?:it\s+(?:is|was)|they\s+(?:are|were)|is|before|given)|stays?|holds?|still\s+holds?)")
_ELSE = r"(?:everything\s+else|all\s+else|the\s+rest|the\s+others)"
_STRENGTHS = (rf"(?:(?:please\s+)?(?:leave|keep)\s+(?:{_ITS}\s+)?(?:same\s+)?strengths?(?:\s+{_STAYS})?|(?:do\s+not|don't)\s+drop\s+{_ITS}\s+strengths?"
              rf"|(?:{_ITS}\s+)?strengths?\s+{_STAYS}|(?:at\s+)?(?:the\s+)?same\s+strengths?|no\s+new\s+strengths?)")
_REST = rf"(?:(?:please\s+)?(?:leave|keep)\s+{_ELSE}(?:\s+{_STAYS})?|{_ELSE}\s+{_STAYS}|nothing\s+else\s+(?:changes|is\s+changed)|no\s+other\s+changes?|(?:do\s+not|don't)\s+change\s+anything\s+else)"

# a question of what the joint carries: no word of it speaks of a material, and a number in it is a load
_ASKING = (rf"(?:{_NUMBER}\s*(?:n/mm|kn/m|kn|n|lbf?/in|kips?/in)|as\s+it\s+(?:is|was|stands)|as\s+described"
           r"|(?:what|which|how|much|high|long|an?|overlap|load|loads|force|does|do|will|would|can|is|it|the|joint|fails?|failure|breaks?|first|at|carry|carries|take|takes|hold|holds|now|then|and|where|when))\b")


def _like(other: str) -> str:
    return rf"(?:(?:made|cut|laid)\s+)?(?:(?:of|in|from|is|are)\s+)*+(?:the\s+same\s+{STUFF}\s+(?:as|of)\s+(?:the\s+)?{other}(?:'s?)?|(?:the\s+)?{other}'s?\s+(?:own\s+)?{STUFF})"


def _said_of(part: str, other: str | None) -> str:
    """A part with its size, its stiffness or its likeness to the other one."""
    item = rf"(?:{_SIZE}|{_PLIES}|{_STIFF}{rf'|{_like(other)}' if other else ''}|{_STRENGTHS}|{_REST})"
    return rf"{_THE}(?:{_LENGTH}\s+)?{part}(?:{_BE}(?:\s*,)?\s+{item}(?:{_AND}{item})*+)?"


_SAID = "|".join([_said_of("@i", "@o"), _said_of("@o", "@i"), _said_of("@s", None), _said_of("(?:overlap|lap)", None)])
_FORMS = re.compile(rf"(?:{_VERB})?(?:{_SAID})|(?:{_STRENGTHS}|{_REST})(?:{_AND}(?:{_STRENGTHS}|{_REST}))*+|{_ASKING}(?:\s+{_ASKING})*+(?:(?:\s*,)?(?:\s+(?:and|or))?\s+(?:with|if|for)\s+(?:{_SAID}))*+")
_LIKENED = {side: re.compile(rf"{place}\b(?:(?!@)[^.?!;])*?{_like(_PLACES[other])}") for (side, place), other in zip(_PLACES.items(), reversed(_PLACES), strict=True)}
_LONGEST = 600  # letters: these are short messages
_KEPT, _REST_KEPT = re.compile(_STRENGTHS), re.compile(_REST)


def _marked(message: str, spoken: list[tuple[int, int, tuple[str, ...]]]) -> str:
    """The message in small letters with its adherends as marks: "@i" and "@o" for one of them, "@s" for both, "@p" for one that is not said which."""
    for start, stop, parts in sorted(spoken, reverse=True):
        mark = _PLACES[parts[0]] if len(parts) == 1 and parts[0] in _PLACES else "@s" if set(_PLACES) <= set(parts) else "@p"
        message = f"{message[:start]}{mark}{message[stop:]}"
    return re.sub(r"\s+", " ", message.lower().replace("’", "'")).strip()


def fits(message: str, spoken: list[tuple[int, int, tuple[str, ...]]]) -> tuple[frozenset[str], frozenset[str]] | None:
    """What a message made of the forms alone says: the adherends that are of the other one's material, and what is kept, "strengths" and "rest". None where any of
    it is left over. `spoken` is where it speaks of an adherend, and of which."""
    marked = _marked(message, spoken)
    if not marked or len(marked) > _LONGEST or not all(_FORMS.fullmatch(sentence.rstrip(".?!;").strip()) for sentence in re.split(r"(?<=[.?!;])\s+", marked)):
        return None
    return (frozenset(side for side, pattern in _LIKENED.items() if pattern.search(marked)),
            frozenset(name for name, pattern in (("strengths", _KEPT), ("rest", _REST_KEPT)) if pattern.search(marked)))


def same_as_the_other(reply: str, spoken: list[tuple[int, int, tuple[str, ...]]], side: str) -> bool:
    """Whether the whole of a reply says that `side` is of the other adherend's material."""
    other = next(one for one in _PLACES if one != side)
    one = rf"(?:{_PLACES[other]}|other(?:\s+(?:one|adherend|@[ps]))?)"
    return re.fullmatch(rf"(?:yes\s*,?\s*)?(?:(?:it|they|{_THE}{_PLACES[side]})(?:\s+is|\s+are|'s|'re)\s+)?{_like(one)}\s*[.!]?", _marked(reply, spoken)) is not None
