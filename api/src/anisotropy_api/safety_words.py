"""The factor of safety a repair's message states, as code reads it (ADR-0136 amendment 14): the page's own reading (lib/repair-safety.ts,
`saidFactor` and `withoutFactor`) for a sweep the workspace plans, so that the model neither reads the factor nor multiplies a load by it. The
two readings are held to one list of phrases, tests/fixtures/repair/factor-phrases.json. `factor_words.py` holds the rule on the number; any
other factor or margin is named, and never counted.
"""

from __future__ import annotations

import re

from .factor_words import SAFETY_NAME, compiled, factor_phrases, readable, runs_of

_NAMED = (rf"\b{SAFETY_NAME}|\bmargins?\b|\bsafety\s+margins?\b|\b(?:reserve|design|load|knock-?down)\s+factors?\b|"
          r"\bfactors?\s+(?:of\s+)?(?:\d|one|two|three|four|five)|\bfactored\b")
# "with no safety factor", "without a factor of safety": none, said
_NONE = rf"\b(?:no|without(?:\s+(?:a|any|the))?)\s+(?:{SAFETY_NAME}|safety\s+margin|margin(?:\s+of\s+safety)?)(?!\s*(?:of|=|is|:)?\s*\d)"
# "what is the factor of safety?" asks for one and states none
_ASKED = (r"\b(?:what(?:'s|s)?|which|how\s+(?:much|big|large|high))\s+(?:(?:is|are|the|its|our|my|a|of)\s+)*"
          rf"(?:{SAFETY_NAME}|(?:safety\s+)?margins?(?:\s+of\s+safety)?|reserve\s+factor)")
_LEAD = r"(?:,\s*)?(?:\b(?:with|using|at|for|and|under|including|given)\s+)?(?:\b(?:an?|the|my|our)\s+)?\Z"
_SENTENCES = r"(?<=[.?!;])(?<!\bo\.s\.)(?<!\bos\.)\s+|\n+"
_BARE = (r"^\W*(?:(?:and|or|but|no|not|now|then|so|ok|okay|yes|sorry|actually|oh|wait|hm+|maybe|perhaps|better|rather|please|also|i\s+(?:mean|meant|want|need)|let['’]?s|(?:what|how)\s+about|what\s+if|try|use|using|take|make|keep|set|change|put|go|raise|lower|increase|decrease|reduce|bump|"
         r'''it|that|this|them|the|a|an|our|my|factors?|value|number|one|with|for|to|at|of|by|up|down|from|is|was|are|be|should|must|shall|would|could|can|say|only|just|about|least|same|again|instead|=|:|,|;|-|–|\.)(?!\w)\s*)*§\s*(?:(?:instead|then|now|please|rather|is|for|it|this|time|again|though|or\s+(?:more|so)|ok|okay|thanks)\b\s*|not\s+§\s*|[.,;:!?)"”]\s*)*\Z''')

# what may stand beside a factor in words that say only that it is to be kept ("use a factor of safety of 2 for all loads, please")
_ONLY = frozenset("a all always and any apply applied assume be count every everything for have hold i in include it its keep kept load loads must need on please should take the "
                  "there throughout to us use used using want we with".split())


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


def said_factor(message: str) -> float | str | None:
    """The factor of safety a message states, as a number; "named" where it names one, or more than one, that is not read; None where it
    names none, or only asks for one."""
    text = compiled(_ASKED).sub(" ", compiled(_NONE).sub(" ", readable(message)))
    if not compiled(_NAMED).search(text):
        return None
    counted = [phrase for phrase in factor_phrases(text) if phrase.value is not None]
    if len(counted) != 1:
        return "named"
    own = counted[0]
    beside = f"{text[:own.start]} {text[own.end:]}"
    if compiled(_NAMED).search(beside) or compiled(r"\b(?:factors?|knock-?downs?)\b").search(beside):
        return "named"
    return "named" if any(bare_number(sentence) for sentence in compiled(_SENTENCES).split(beside)) else own.value  # "of 2... I mean 3"


def without_factor(message: str) -> str:
    """The message without its factors and margins, so that no figure or word of theirs is read as a load, a size, a count or a multiple."""
    text = readable(message)
    for phrase in reversed(factor_phrases(text)):
        text = f"{compiled(_LEAD).sub(' ', text[:phrase.start], count=1)} {text[phrase.end:]}"
    text = compiled(r"\s{2,}").sub(" ", compiled(r"\s+([?.!,;])").sub(r"\1", text))
    return compiled(r"^[\s.,;]+(?![0-9])").sub("", text).strip()


def only_factor(words: str) -> bool:
    """Whether words copied from a message state its factor of safety and nothing else that a step could take."""
    left = without_factor(words).lower()
    return isinstance(said_factor(words), float) and not re.search(r"[0-9]", left) and all(word in _ONLY for word in re.findall(r"\w+", left, re.ASCII))
