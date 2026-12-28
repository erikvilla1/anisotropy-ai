"""The factor of safety a repair's message states, as code reads it (ADR-0136 amendment 14): the page's own reading (lib/repair-safety.ts,
`saidFactor` and `withoutFactor`) for a sweep the workspace plans, so that the model neither reads the factor nor multiplies a load by it. The
two readings are held to one list of phrases, tests/fixtures/repair/factor-phrases.json. `factor_words.py` holds the rule on the number; any
other factor or margin is named, and never counted.
"""

from __future__ import annotations

import re

from .factor_words import _UNIT as UNIT, SAFETY_NAME, Run, compiled, factor_phrases, readable, runs_of
from .numbers_left import names_factor, numbers_left, said_without_figure

_NAMED = (rf"\b{SAFETY_NAME}|\bmargins?\b|\bsafety\s+margins?\b|\b(?:reserve|design|load|knock-?down)\s+factors?\b|"
          r"\bfactors?\s+(?:of\s+)?(?:\d|one|two|three|four|five)|\bfactors?\s+(?:is|are|=|:)\s*\d|\bfactored\b|\bknock-?downs?\b[^.;?!]*\d|\d\s*%?\s+knock-?downs?\b")
# "with no safety factor", "without a factor of safety": none, said
_NONE = rf"\b(?:no|without(?:\s+(?:a|any|the))?)\s+(?:{SAFETY_NAME}|safety\s+margin|margin(?:\s+of\s+safety)?)(?!\s*(?:of|=|is|:)?\s*\d)"
# "what is the factor of safety?" asks for one and states none
_ASKED = (r"\b(?:what(?:'s|s)?|which|how\s+(?:much|big|large|high))\s+(?:(?:is|are|the|its|our|my|a|of)\s+)*"
          rf"(?:{SAFETY_NAME}|(?:safety\s+)?margins?(?:\s+of\s+safety)?|reserve\s+factor)")
_LEAD = r"(?:,\s*)?(?:\b(?:with|using|at|for|and|under|including|given)\s+)?(?:\b(?:an?|the|my|our)\s+)?\Z"
_SENTENCES = r"(?<=[.?!;])(?<!\bo\.s\.)(?<!\bos\.)(?<!\b[fs]\.[fs]\.)\s+|\n+"
_BARE = (r"^(?:\W*(?=\w)(?:(?:and|or|but|no|not|now|then|so|ok|okay|yes|sorry|actually|oh|wait|hm+|maybe|perhaps|better|rather|please|also|i\s+(?:mean|meant|want|need)|let['’]?s|(?:what|how)\s+about|what\s+if|try|use|using|take|make|keep|set|change|put|go|raise|lower|increase|decrease|reduce|bump|"
         r'''it|that|this|them|the|a|an|our|my|factors?|value|number|one|with|for|to|at|of|by|up|down|from|is|was|are|be|should|must|shall|would|could|can|say|only|just|about|least|same|again|instead|=|:|,|;|-|–|\.)(?!\w)\s*)*§|\W*§)\s*(?:(?:instead|then|now|please|rather|is|for|it|this|time|again|though|or\s+(?:more|so)|ok|okay|thanks)\b\s*|not\s+§\s*|[.,;:!?)"”]\s*)*\Z''')

# the sentence that settles which factor counts, whatever the message names before it: the page writes it after the sentence it asked about,
# since a reply of "2" put behind "2 on the adhesive and 1.5 on the plies" would be one more number that is not read
_SETTLED = r"\bcount\s+(?:a\s+factor\s+of\s+safety\s+of\s+([0-9]+(?:\.[0-9]+)?)\s+and\s+no\s+other|no\s+factor\s+of\s+safety)\b(?!\.?[0-9])\.?"
WHICH_FACTOR = ("Which factor of safety? The factor or the margin you name is not read as one factor of safety. State it as one number, "
                "“a factor of safety of 2”, or write “no factor of safety”.")
# words of a load or a size: beside a factor they are a further part of the problem, never only what is said of the factor
_ELSE = r"\b(?:loads?|pull\w*|push\w*|forces?|twice|double[ds]?|triple[ds]?|hal(?:f|ve[ds]?)|steps?|overlaps?|pl(?:y|ies)\s+(?:more|less|extra)|longer|shorter|wider|thicker|thinner|deeper|bigger|smaller)\b"

# what may stand beside a factor in words that say only that it is to be kept ("use a factor of safety of 2 for all loads, please")
_ONLY = frozenset("a all always and any apply applied assume be count every everything for have hold i in include it its keep kept load loads must need on please should take the "
                  "there throughout to us use used using want we with".split())

# what makes a number of a message a load, as the page has it (lib/repair-load.ts): a word that speaks of a factor by whatever name, the word load
# beside the number, another unit after it, and a bare number put on something ("allow 1.5 for heat")
_SPEAKS = r"\bfactor(?:s|ed|ing)?\b|\bsafety\b|\bmargins?\b|\bknock-?downs?\b|\breserves?\b|\ballowances?\b|\bin hand\b|\bf\.?\s?o\.?\s?s\b|\b[fs]\.?\s?[fs]\b"
_LOAD = r"(?:loads?|loading|pull|tension)"
_LOAD_BEFORE = (rf"\b{_LOAD}(?:'s)?(?:\s+(?:per|unit|width|on|in|across|along|the|this|that|its|it|our|my|a|an|plate|panel|repair|laminate|patch|part|slice|is|was|be|should|must|would|will|were|"
                r"to|at|of|now|up|down|back|about|around|only|just|equals?|value|stated|applied|instead|as))*\s*[=:]?\s*\Z")
_LOAD_AFTER = rf"\s*(?:(?:as|for|is|of)\s+)?(?:(?:the|a|its|my|our|this)\s+)?(?:(?:applied|stated|new)\s+)?{_LOAD}\b"
_OTHER_UNIT = (r"\s*-?(?:(?:(?:da|[kmµμ])?n(?:[·.*]?m{1,2})?|(?:kilo|mega|deca)?newtons?|lbf?s?|pounds?|kips?|k|kgf?|kilos?|kilograms?|tons?|tonnes?|tf|g|grams?|dyn|dynes?|ozf?|ounces?|pa|kpa|bar)(?![\wµμ])|"
               r"[a-zµμ·.*]+[²³\d]*\s*(?:\/|⁻|\^)|(?:°|deg|degrees|[cf]\b))")
_PUT_ON = (r"\b(?:use|using|take|allow|put|apply|hold|keep|assume|with|add|include)\s+(\d+(?:\.\d+)?)\s+(?:each\s+|more\s+|extra\s+)?(?:on|for)\s+"
           r"(?!(?:each|every|all|the)?\s*(?:steps?|ledges?|overlaps?|loads?|bond ?lines?|damage|hole|diameter)\b)")


def may_state_factor(message: str) -> bool:
    """Whether a message speaks of a factor, by whatever name or as a bare number put on something: a number in it may be one, and no load."""
    text = readable(message)
    return bool(compiled(_SPEAKS).search(text)) or any(1 <= float(put[1]) <= 20 for put in compiled(_PUT_ON).finditer(text))  # above 20 is no factor


def sentences_of(message: str) -> list[str]:
    return compiled(_SENTENCES).split(readable(message))


def said_as_load(sentence: str, at: int, end: int) -> bool:
    """Whether the bare number from `at` to `end` of a sentence is said to be a load, by the word beside it (`saidAsLoad` on the page)."""
    before, after = sentence[:at], sentence[end:]
    return (not compiled(_SPEAKS).search(sentence) and not compiled(_OTHER_UNIT).match(after)
            and bool(compiled(_LOAD_BEFORE).search(before) or compiled(_LOAD_AFTER).match(after)))


def bare_number(message: str) -> str | None:
    """The number of a message, or a sentence, that is a number with no unit and nothing that says what it numbers ("make it 3"): after a factor
    of safety it may be another factor, or a load. A number above 20 is no factor."""
    text = readable(message).strip().replace("§", "~")
    runs = [run for run in runs_of(text) if run.text.lower() != "one"]
    for run in reversed(runs):  # each number as one sign, so that a long one is never tried in parts
        text = f"{text[:run.start]}§{text[run.end:]}"
    if not runs or not compiled(_BARE).search(text) or (runs[0].value is not None and not 1 <= runs[0].value <= 20):
        return None
    return runs[0].text.strip()


def _settled(text: str) -> tuple[float | None] | None:
    """The factor the last settling sentence of a readable text says is counted, None in it where it says none is; None without one."""
    found = list(compiled(_SETTLED).finditer(text))
    if not found or (found[-1][1] and float(found[-1][1]) < 1):
        return None
    return (float(found[-1][1]) if found[-1][1] else None,)


# words beside a number that is the factor's own again, which put it on once more or change it
_AGAIN = r"\b(?:multipl\w+|times|again|another|also|too|each|more|extra|plus|add|both|top|well|then)\b|[x×*+]"


# a sentence of the load, whose multiple or percentage is the load's and not the factor's
_OF_LOAD = r"\b(?:loads?|pull|tension)\b"


def _changes(run: Run) -> bool:
    """Whether a run is a percentage or a word that scales, and no plain number."""
    share = bool(compiled(r"%|per\s?cent").search(run.text))
    return share or (run.value is None and not re.search("[0-9]", run.text))


def _left_in(message: str, counts: float) -> bool:
    """Whether a number, or a word that scales, stands unread from the sentence that states the factor `counts` to the end of the message, or a
    factor, a reduction or a share named with no figure anywhere in it."""
    counting = False
    for sentence in sentences_of(message):
        phrases = [phrase for phrase in factor_phrases(sentence) if phrase.value is not None]
        counting = counting or any(phrase.value == counts for phrase in phrases)
        beside = sentence
        for phrase in reversed(phrases):
            beside = f"{beside[:phrase.start]} {beside[phrase.end:]}"
        left = [run for run in numbers_left(sentence, [(p.start, p.end) for p in phrases])
                if counting or said_without_figure(run) or (not compiled(_OF_LOAD).search(sentence) and _changes(run))]
        if any(run.value != counts or compiled(_AGAIN).search(beside) for run in left):
            return True
    return False


def said_factor(message: str) -> float | str | None:
    """The factor of safety a message states, as a number; "named" where it names one, or more than one, that is not read; None where it
    names none, or only asks for one. A sentence that settles it (`_SETTLED`) decides over every other. A number after the one counted that
    nothing reads may be a second factor ("for the bond 3"), so it leaves the factor "named" too."""
    settled = _settled(readable(message))
    if settled:
        return settled[0]
    text = compiled(_ASKED).sub(" ~ ", compiled(_NONE).sub(" ", readable(message)))
    if not compiled(_NAMED).search(text):
        return None
    counted = [phrase for phrase in factor_phrases(text) if phrase.value is not None]
    if len(counted) != 1:
        return "named"
    own = counted[0]
    beside = f"{text[:own.start]} {text[own.end:]}"
    if compiled(_NAMED).search(beside) or any(names_factor(sentence) for sentence in compiled(_SENTENCES).split(beside)):
        return "named"
    if any(bare_number(sentence) for sentence in compiled(_SENTENCES).split(beside)):  # "of 2... I mean 3"
        return "named"
    return "named" if _left_in(message, own.value) else own.value


def without_factor(message: str) -> str:
    """The message without its factors and margins, so that no figure or word of theirs is read as a load, a size, a count or a multiple."""
    text = compiled(_SETTLED).sub(" ", readable(message))
    for phrase in reversed(factor_phrases(text)):
        text = f"{compiled(_LEAD).sub(' ', text[:phrase.start], count=1)} {text[phrase.end:]}"
    text = compiled(r"\s{2,}").sub(" ", compiled(r"\s+([?.!,;])").sub(r"\1", text))
    return compiled(r"^[\s.,;]+(?![0-9])").sub("", text).strip()


def only_factor(words: str) -> bool:
    """Whether words copied from a message state its factor of safety and nothing else that a step could take."""
    left = without_factor(words).lower()
    return isinstance(said_factor(words), float) and not re.search(r"[0-9]", left) and all(word in _ONLY for word in re.findall(r"\w+", left, re.ASCII))


def beside_settled(words: str, message: str, asks: re.Pattern[str]) -> bool:
    """Whether words copied from a message that settles its factor speak of that factor, or of another it names, and of nothing a step could
    take: "with a safety factor of 2 on the adhesive and 1.5 on the plies". A word that asks for work (`asks`), a load, a size or a number
    with a unit is a further part of the problem, and is not."""
    text = readable(words)
    if not _settled(readable(message)):
        return False
    left, names = without_factor(text), bool(compiled(_NAMED).search(text))
    if any(not names or found[0].lower() not in _ONLY for found in asks.finditer(left)) or compiled(_ELSE).search(left) or re.search(rf"[0-9]\s*(?:{UNIT})", left, re.IGNORECASE):
        return False
    return bool(names or compiled(_SETTLED).search(text) or re.search(r"[0-9]", left))
