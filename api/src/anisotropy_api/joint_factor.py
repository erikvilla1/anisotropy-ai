"""Which factor of safety a bonded joint's message states, for the plan checks (ADR-0184 amendment 50). The number is read by the one reader of a stated factor
(`factor_words`): a range, two numbers or a factor shared out is counted nowhere, and the engineer is asked which one holds. The other names of a factor of safety a
joint takes ("a design factor of 1.6") are held to the same reading. A factor with no such name ("must take 1.6 times that load") is the bolted joint's reading,
except where its number is one of two. Pure: it reads words, and computes no load.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from . import bolted_words as words
from .bolted_words import Written, _alike, factor_written
from .factor_words import SAFETY_NAME, FactorPhrase, compiled, factor_phrases, read_run, readable, runs_of
from .joint_words import answer_text, told, told_all
from .safety_words import _ASKED, _NONE, _SENTENCES, bare_number

FACTOR_ASKED = "Which factor of safety? Write one number for the whole load."
UNSETTLED = "the sentence does not say which one factor of safety holds, so none is counted: ask which"

# the other names a joint's factor of safety goes by; an impact factor, a load factor and a knockdown are none of them
_OTHER_NAMES = r"\b(?:coefficients?|ratio|degree|level)\s+of\s+safety\b|\bsafety[\s-]+(?:coefficients?|ratio|allowance|multiplier|index)\b|\b(?:design|reserve|ultimate|proof)\s+factors?\b|\brf\b"
_BARE_NAME = r"(?<=\ba\s)factor(?=\s+of\s+(?!safety))|(?<=\bthe\s)factor(?=\s+of\s+(?!safety))"
_BY = r"\bby\s+(?:a|the)\s+\Z"  # "stronger by a factor of 2"
_FROM = r"\bfrom\s+([0-9]+(?:[.,][0-9]+)?|[a-z]+)\s+(?=to\s)"
_UNIT_AFTER = r"\s*-?\s*(?:k?n|mn|newtons?|lbf?s?|kips?|mm|cm|m|µm|um|in|inch(?:es)?|ft|mils?|[kmg]?pa|psi|ksi|pli|deg\w*)(?![a-z])|\s*[°º]"
_OF_THE_LOAD = r"\s*(?:times\s+)?(?:the|this|that|its|our)\s+(?:\w+\s+){0,2}loads?\b"
_NONE_SAID = re.compile(r"(?:no|none|without(?: one| any)?|no factor(?: of safety)?|no safety factor|without (?:a |any )?(?:factor of safety|safety factor))(?: please)?")
_BESIDE = re.compile(r"\s*(?:,|or|and|to|up\s+to|and\s+up\s+to|-|–|−|/|x|×|\*)\s*", re.I)


def _named(sentence: str, held: float | None, bare: bool) -> str:
    """The sentence at its own length, a joint's other names of the factor written as the reader's own, what only asks for a factor or says there is none left
    blank, and "from 1.5 to 2" as "to 2" where the joint is held to 1.5. `bare`: "a factor of 1.6" too."""
    text = re.sub("[\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff\t]", " ", sentence)
    blank = lambda m: " " * len(m[0])  # noqa: E731
    text = compiled(_OTHER_NAMES).sub(lambda m: "SF".ljust(len(m[0])), text)
    if bare:
        text = compiled(_BARE_NAME).sub(lambda m: m[0] if compiled(_BY).search(text[:m.start()]) else "SF".ljust(len(m[0])), text)
    text = compiled(_ASKED).sub(blank, compiled(_NONE).sub(blank, text))
    return compiled(_FROM).sub(lambda m: blank(m) if held and (was := read_run(m[1])) is not None and _alike(was, held) else m[0], text)


def _phrases(text: str) -> list[FactorPhrase]:
    """The places a text names the joint's factor of safety with a number that may be it: one with a unit, or of the load, is what the factor is asked at."""
    out = []
    for phrase in factor_phrases(text):
        if not compiled(SAFETY_NAME).fullmatch(phrase.name):
            continue
        after = text[phrase.end:]
        if phrase.value is None and (compiled(_UNIT_AFTER).match(after) or compiled(_OF_THE_LOAD).match(after)):
            continue
        out.append(phrase)
    return out


def named_factor(sentence: str, held: float | None = None, bare: bool = False) -> float | str | None:
    """The one factor of safety a message names; "unsettled" where which one holds is not known; None where it names none with a number. The same factor stated twice is
    one."""
    text = readable(_named(sentence, held, bare))
    found = _phrases(text)
    if not found:
        return None
    if any(phrase.value is None or not _alike(phrase.value, found[0].value) for phrase in found):
        return "unsettled"
    left = text
    for phrase in reversed(found):
        left = f"{left[:phrase.start]} {left[phrase.end:]}"
    return "unsettled" if any(bare_number(part) for part in compiled(_SENTENCES).split(left)) else found[0].value  # "of 2. I mean 3"


def _ranged(sentence: str, held: float | None) -> bool:
    """Whether a factor is named as a range or a product, which no list of joints side by side settles."""
    text = readable(_named(sentence, held, True))
    return any(phrase.value is None and (compiled(r"\bbetween\b").search(said := text[phrase.start:phrase.end])
                                         or any(run.value is None or run.value < 1 for run in runs_of(said))) for phrase in _phrases(text))


_CAUSE_AFTER = re.compile(r"^\W*(?:and\s+)?(?:for|on|against|due|because|when|if|in\s+case|per|over)\b(?!\s+(?:possible|needed|required|necessary|need\s+be)\b)(?!\s+(?:the\s+|its\s+|that\s+|this\s+|our\s+)?(?:whole\s+|total\s+|applied\s+|given\s+)?(?:load|joint|safety)\b)", re.I)

_SAID = rf"(?:(?:(?:the|our|my|its|this|that)\s+)?{SAFETY_NAME}|\b(?:the|our|my|its|this|that)\s+factor)"
_OF_ONE = rf"(?:an?|the|our)\s+{SAFETY_NAME}\s+of"
# the few whole sentences that put a factor in the place of the one held, its number written as §: any other asks, so that no list of causes has to be complete
_REPLACES = (r"\s*(?:(?:please|now|ok|okay|so|then|(?:can|could)\s+you|let['’]s)\b,?\s*)*(?:"
             rf"(?:change|set|make|raise|lower|increase|decrease|reduce|switch|update|bring|put)\s+{_SAID}\s+(?:(?:back|up|down)\s+){{0,2}}to\s+§"
             rf"|(?:set|put)\s+{_SAID}\s+at\s+§|make\s+{_SAID}\s+§|(?:change|switch|go)\s+(?:(?:back|up|down)\s+){{0,2}}to\s+{_OF_ONE}\s+§"
             rf"|{_SAID}\s*(?:\bis\b(?:\s+now\b)?|=|:)\s*§(?![^?]*\?\s*\Z)|(?:use|take|apply)\s+{_OF_ONE}\s+§,?\s+instead\b|instead,?\s+(?:use|take|apply)\s+{_OF_ONE}\s+§)"
             r"(?:,?\s+(?:for|on)\s+the\s+(?:whole\s+)?(?:joint|load)\b)?(?:,?\s+(?:now|instead|please|thanks|thank\s+you))*"
             r"(?:(?:\s*[,:]|\s+-|\s+and|\s+then)*\s+(?:does|do|will|would|is|are|what|how|can|which)\b(?!.*\b(?:for|when|if|due|because|against|per|over)\b)[^§?]*\?)?\s*[.;!?]?\s*")
_FILLER = r"\W*(?:(?:ok|okay|thanks|thank\s+you|please|yes|right|great|good|sorry|hi|hello|now|then|so)\b\W*)+"


def _sentences(sentence: str) -> tuple[list[str], str]:
    """The sentences of a message, those of an answer after it on their own, and the answers in one text."""
    answers = [answer.strip() for _, answer in told_all() if answer.strip()]
    for answer in answers:
        if (at := sentence.rfind(answer)) > 0:
            sentence = f"{sentence[:at].rstrip()}\n{sentence[at:]}"
    return [part.strip() for part in compiled(_SENTENCES).split(sentence) if part.strip()], "\n".join(answers)


def _put_in_its_place(factor: float, steps: list[Any], sentence: str, held: float) -> bool:
    """Whether a message says in one of a few whole sentences that this number is the joint's factor of safety, and nothing beside it says what else it is for. The sentence
    on each side of it has to be a question, one that a step answers, or one of a value the plan states; and no other sentence may name the number as something else."""
    parts, answers = _sentences(sentence)
    values = {number for step in steps if isinstance(step, dict) and step.get("tool") == "describe" for entry in _entries(step) if entry.get("path") != "safety.factor"
              for number in re.findall(r"\d+(?:\.\d+)?", str(entry.get("value") or ""))}
    quotes = [quote for step in steps if isinstance(step, dict) and step.get("tool") != "describe" and (quote := str(step.get("quote") or "").strip())]

    def replaces(part: str) -> bool:
        text = readable(_named(part, held, True)).strip()
        runs = runs_of(text)
        return len(runs) == 1 and runs[0].value is not None and _alike(runs[0].value, factor) and bool(compiled(_REPLACES).fullmatch(f"{text[:runs[0].start]}§{text[runs[0].end:]}"))

    def names_it(part: str) -> bool:
        text = readable(_named(part, held, True))
        return bool(compiled(rf"{SAFETY_NAME}|\bfactors?\b|\bmargins?\b").search(text)) and any(run.value is not None and _alike(run.value, factor) for run in runs_of(text))

    def accounted(part: str) -> bool:
        return (part.endswith("?") or bool(compiled(_FILLER).fullmatch(part)) or part in answers or any(part in quote or quote in part for quote in quotes)
                or bool(values & set(re.findall(r"\d+(?:\.\d+)?", part))))

    plain = [n for n, part in enumerate(parts) if replaces(part)]
    return bool(plain) and all(n in plain or part.endswith("?") or not names_it(part) for n, part in enumerate(parts)) and all(
        n in plain or accounted(parts[n]) for at in plain for n in (at - 1, at + 1) if 0 <= n < len(parts))


def _one_of_two(value: float, sentence: str) -> bool:
    """Whether a number of the sentence that comes to this factor stands beside another one: "1.5 to 2 times that load"."""
    said = sorted(words._numbers_said(sentence), key=lambda w: w.start)
    may = [w for w in said if not w.quantity or w.quantity == "share"]

    def beside(one: Written, other: Written) -> bool:
        first, last = sorted((one, other), key=lambda w: w.start)
        return bool(_BESIDE.fullmatch(sentence[first.stop:last.start])) and not (1 in (first.bare, last.bare) or words._COUNTED.match(sentence[last.stop:]))

    places = [w for w in may if any(_alike(value, f) for f in words._as_factors(w, sentence))]
    return any(beside(w, other) for w in places for other in may if other is not w)


def answered() -> float | str | None:
    """The engineer's answer to `FACTOR_ASKED`: the one factor, 1 for none, "unsettled" where its words are not one number; None where it was not asked."""
    if not (answer := told(FACTOR_ASKED)):
        return None
    if _NONE_SAID.fullmatch(answer_text(answer)):
        return 1.0
    alone = bare_number(answer)
    value = read_run(alone) if alone else named_factor(answer, bare=True)
    return value if isinstance(value, float) and value >= 1 else "unsettled"


def _entries(step: dict[str, Any]) -> list[dict[str, Any]]:
    """The values a step states itself."""
    stated = (step["args"] if isinstance(step.get("args"), dict) else step).get("stated")
    return [entry for entry in stated if isinstance(entry, dict)] if isinstance(stated, list) else []


def _kept_from(steps: list[Any], sentence: str, held: float | None) -> bool:
    """Whether a message on a joint held to a factor of safety may put another in its place and does not plainly say so: it is never replaced without a word, as a second
    number may be for one cause, or on top of the first (amendment 50). A joint stated anew holds its own factor, and a comparison that tries one replaces none."""
    if not held or held <= 1 or answered() is not None or any(isinstance(step, dict) and (step["args"] if isinstance(step.get("args"), dict) else step).get("whole") is True for step in steps):
        return False
    tried = [f for step in steps if isinstance(step, dict) and step.get("tool") == "compare" for e in _entries(step) if e.get("path") == "safety.factor" and (f := factor_written(str(e.get("value") or ""), None, sentence))]
    own, cases = factors_of([step for step in steps if not (isinstance(step, dict) and step.get("tool") == "compare")])
    found: list[float] = []
    for value in own if several(steps) else [*own, *cases]:
        if (factor := factor_written(value, None, sentence)) is not None:
            found += [] if factor == 1 and words._taken_off(sentence) else [factor]
        elif not (re.fullmatch(r"\d+(?:\.\d+)?", value) and _alike(float(value), held)) and compiled(rf"{SAFETY_NAME}|\bfactors?\b").search(_named(sentence, None, True)):
            return True  # "raise it by 20 percent": no number of the message is the new factor
    if not several(steps) and isinstance(named := named_factor(sentence, held, bare=True), float) and not any(_alike(named, t) for t in tried):
        found.append(named)
    return any(not _alike(f, held) and not _put_in_its_place(f, steps, sentence, held) for f in found)


def factors_of(steps: Iterable[Any]) -> tuple[list[str], list[str]]:
    """The factors a plan states, as the model wrote them: the joint's, and those of the joints side by side."""
    def of(stated: Any) -> list[str]:
        return [str(entry.get("value") or "").strip() for entry in stated if isinstance(entry, dict) and entry.get("path") == "safety.factor"] if isinstance(stated, list) else []

    args = [step["args"] if isinstance(step.get("args"), dict) else step for step in steps if isinstance(step, dict)]
    return [v for each in args for v in of(each.get("stated"))], [v for each in args for case in each.get("cases") or [] if isinstance(case, dict) for v in of(case.get("stated"))]


def several(steps: Iterable[Any]) -> bool:
    """Whether a plan sets joints side by side that are held to factors of their own."""
    own, cases = factors_of(steps)
    return bool(cases) and len({*own, *cases}) > 1


def unsettled(steps: list[Any], sentence: str, held: float | None) -> tuple[str, bool] | None:
    """Why a plan cannot be worked for the factor its message names, and whether the engineer is asked which it is: the message names no one factor, or the one answered
    is not the one the plan states."""
    own, cases = factors_of(steps)
    if (told_one := answered()) is not None:
        if told_one == "unsettled":
            return f"the engineer's words after the question are not one number: {FACTOR_ASKED}", True
        if told_one != 1 and not any(_alike(told_one, f) for v in (*own, *cases) if (f := factor_written(v, None, sentence)) is not None):
            return f"asked, the engineer says that the factor of safety is {told_one:g}: a describe step states it, as safety.factor", False
        return None
    if _kept_from(steps, sentence, held):
        return UNSETTLED, True
    if several(steps):
        return (UNSETTLED, True) if _ranged(sentence, held) else None
    return (UNSETTLED, True) if named_factor(sentence, held) == "unsettled" else None


def stated_factor(written: str, unit: str | None, sentence: str, held: float | None, apart: bool) -> tuple[float | None, bool]:
    """The factor of safety a step states, or None where the message states none like it, and whether the engineer has to be asked which it is. `apart`: the plan's joints
    side by side each hold their own."""
    factor = factor_written(written, unit, sentence)
    if (told_one := answered()) is not None:
        if told_one == 1 and written.strip() == "1" and unit is None:
            return 1.0, False
        return (factor if factor is not None and not isinstance(told_one, str) and _alike(factor, told_one) else None), told_one == "unsettled"
    if factor is None or factor == 1 and words._taken_off(sentence):
        return factor, False
    if apart:
        return (None, True) if _ranged(sentence, held) else (factor, False)
    named = named_factor(sentence, held, bare=True)
    if isinstance(named, float):
        return (factor if _alike(factor, named) else None), False
    return (None, True) if named == "unsettled" or _one_of_two(factor, sentence) else (factor, False)


_GOES_ON = re.compile(r"[\s,(–-]*(?:(?:up|to|at|the|most|or|and|even|as|high|low|maybe|perhaps|if|needed|possible|preferably|possibly|max|maximum|min|minimum|around|about|through|until|till|better|rather|ideally|down|than|more|less|no|say|not|over|above|beyond|under|below|between|from|of)\b[\s,(–-]*)*", re.I)


def _range_end(text: str, end: int, before: int) -> int:
    """Where the phrase the engineer was asked about ends: "from 1.6 up to 2.2" goes on to its second number, whatever small words stand between."""
    for place in words._numbers_said(text):
        if end <= place.start and place.stop <= before and place.quantity in ("", "share") and place.bare >= 1 and _GOES_ON.fullmatch(text[end:place.start]) and not _CAUSE_AFTER.match(text[place.stop:]):
            end = place.stop
    return end


def settled_by_answer(sentence: str, left: list[tuple[Written, str]], factor: float | None, held: float | None) -> list[tuple[Written, str]]:
    """What is left over without what the engineer settled: the numbers beside a factor's name before the answer to which one holds, and the answer's own, where the
    joint is held to that answer; and the factor a joint had in "from 1.5 to 2". What lowers a strength is settled by neither."""
    told_one, text = answered(), _named(sentence, None, True)
    before = sentence.rfind(told(FACTOR_ASKED)) if isinstance(told_one, float) and (_alike(told_one, factor) if factor else told_one == 1) else 0
    spans = [(phrase.start, _range_end(text, phrase.end, before)) for phrase in factor_phrases(text) if phrase.end <= before]
    spans += [(place.start, place.stop) for place, _ in left if before and place.start >= before and any(_alike(told_one, f) for f in words._as_factors(place, sentence))]  # the answer itself
    was = [m.span(1) for m in compiled(_FROM).finditer(text) if held and factor and (value := read_run(m[1])) is not None and _alike(value, held)]
    return [(place, reason) for place, reason in left if reason != words.NO_FACTOR or not any(a <= place.start < b for a, b in (*spans, *was))]
