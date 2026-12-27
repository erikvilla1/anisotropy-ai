"""The factor of safety a sentence about a scarf asks for (ADR-0243 amendment 5), read by the words a bolted joint's is (`bolted_words.py`, ADR-0236
amendment 7) and held to more of them: a scarf's sentence is full of bare numbers, a slope of 20 to 1, 16 plies, a strain of 0.4, and one of those taken for
a factor would be a wrong answer. So a number is a factor of safety only where the sentence calls it one, by its name, as a margin, as a share put on
the load or as so many times the load.

- `factor_stated`: the factor a step states, where the sentence calls that number one.
- `factor_unmet`: a factor the sentence asks for that the plan does not count, takes off, or counts though the load is said to have it already.
- `only_a_factor`: a part of a message that says no more than a factor, and so asks for no step.
- `factor_unsaid`: what is left of it once the plan stands, listed under the answer in the engineer's own words.
- `factor_again`: a factor given to a scarf that has one already, and whether it took its place or is on top of it.

It adds no value to a plan and changes none."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable, Sequence
from typing import Any

from .bolted_words import _ASKED, _FACTOR_WORDS, _MARGIN, _MARGIN_AFTER, _MENTION, _NAMED, _PARTS, _POSITIVE, _SPARE, NO_FACTOR, NOT_USED, Written, _alike, _as_factors, _numbers_said, _taken_off, factor_written, \
    named_factors, said_left

FACTOR_AGAIN = "factor_again"  # the server's own reason: a factor of safety given to a scarf that has one already

# a slope as engineers write it: "20 to 1", "20:1", "20-to-1", "20 in 1", "1:20", "1 in 20", "1/20", "20h:1v", "twenty to one", "20 times the depth"
SLOPE_TO = r"\s*(?:h(?:oriz(?:ontal)?)?\.?)?\s*(?:[-\s]*to[-\s]*|:|/|[-\s]+in[-\s]+)\s*"
SLOPE_ONE = r"(?:1(?:\.0+)?(?![\d.]*\d)|one\b)"
_A_NUMBER = rf"(?:\d+(?:\.\d+)?|\b(?:{'|'.join([*(w for w in _FACTOR_WORDS if ' ' not in w), 'twelve', 'fifteen', 'twenty(?:[-\\s]five)?', 'thirty', 'forty', 'fifty', 'sixty', 'eighty', 'hundred'])})\b)"
_OTHER = re.compile(rf"(?<![\d.]){_A_NUMBER}{SLOPE_TO}{SLOPE_ONE}|(?<![\d.]){SLOPE_ONE}{SLOPE_TO}{_A_NUMBER}(?![\d.]*\d)|{_A_NUMBER}\s*(?:times|x|×)\s+(?:the\s+|its\s+|as\s+)?(?:\w+\s+){{0,2}}?(?:thick|depth|deep)\w*"
                    rf"|{_A_NUMBER}\s*-?\s*(?:pl(?:y|ies)\b|layers?\b|deg\w*|°|º)", re.I)
_CALLS_IT = re.compile(rf"(?:{_NAMED.pattern})\s*(?:(?:of|is|=|:|at\s+least|about)\s*)*$")
_LOAD = r"(?:(?:the|that|this|its|our|design|limit|stated|working|service|applied|same|full)\s+){0,3}(?:loads?|forces?|pull|push|that|this|it)\b"
_TIMES = re.compile(rf"^\s*(?:(?:times|x|×)\s*)?(?:as\s+much\s+as\s+)?{_LOAD}", re.I)  # "1.5 times the load", "twice that"
_TIMES_NAMED = re.compile(r"^(?:twice|double[ds]?|triple[ds]?|thrice|half\s+again|\S+fold)$|\d\s*[x×]$", re.I)
_ON_THE_LOAD = re.compile(r"\b(?:loads?|forces?|carr(?:y|ies)|holds?|takes?|withstand|margin|reserve|spare|safety|hand)\b", re.I)
# a load with its unit, "700 N/mm", and a number put on one with nothing else said of it: "1.5 x 700 N/mm", "700 N/mm times 1.5", "factored by 1.5"
_A_LOAD = r"\d\s*(?:k?N|MN|lbf?s?|kips?|kgf|pli)\b(?:\s*(?:/|per)\s*(?:mm|cm|m|in|inch|ft)\b)?"
_TIMES_A_LOAD = re.compile(rf"^\s*(?:(?:times|x|×|\*)\s*)?(?:(?:the|that|a)\s+)?(?:\d[\d,.]*)?{_A_LOAD}", re.I)
_A_LOAD_TIMES = re.compile(rf"{_A_LOAD}\s*(?:times|x|×|\*)\s*$", re.I)
_PUT_ON_BY = re.compile(r"\b(?:factored|multiplied)\s+(?:up\s+)?by\s*$", re.I)

# Whether the load stated has the factor in it. Plainly: "the load, which already includes a factor". Asked for: "a repair that has a factor". Else it cannot be told.
_THE_LOAD = r"(?:\b(?:loads?|forces?|pull|push)\b|" + _A_LOAD + ")"
# What "factored by" or "multiplied by" may be said of that is no load: a knock-down on a strength, a length worked out from the thickness.
_NO_LOAD = re.compile(r"\b(?:strengths?|allowables?(?!\s+(?:loads?|forces?))|modul(?:us|i)|stiffness(?:es)?|thick(?:ness(?:es)?)?|lengths?|widths?|depths?|strains?|expansions?|slopes?|temperatures?)\b", re.I)
_MAY_BE_LOAD = re.compile(rf"{_THE_LOAD}|\b(?:carr(?:y|ies|ied)|holds?|takes?|withstands?|supports?|survives?|resists?|sees|appl(?:y|ied)|stress(?:es)?)\b", re.I)
_THING = r"(?:repairs?|joints?|scarfs?|patch(?:es)?|bonds?|plates?|panels?|laminates?|skins?|designs?|parts?|one|something)"
_HAS = r"(?:has|have|had|includes?|contains?)\b(?!\s+to\b)"
_IN_THE_LOAD = re.compile(rf"\balready\b|\b(?:is|was|are|were|been)\s+(?:included|built\s+in|in\s+(?:it|that|the\s+load))\b|\bbeen\s+(?:applied|multiplied|counted)\b"
                          rf"|\bincludes\b|\bcontains\b|{_THE_LOAD}[\s,(]*\b(?:which|that)\s+{_HAS}|^\s*(?:the|this|that|our|its|a)\s+(?:\w+\s+){{0,2}}?(?:loads?|forces?)\b.*\band\s+{_HAS}", re.I)
_THING_HAS = re.compile(rf"\b{_THING}\s+(?:(?:that|which|to|must|should|and)\s+)*(?:already\s+)?{_HAS}", re.I)  # the repair is to have it, not the load
_THING_SAID = re.compile(rf"\b{_THING}\b|\b(?:carry|hold|take|withstand|survive|support|resist)\b", re.I)
_UNTOLD = re.compile(rf"\b(?:which|that|this|it|and)\s+(?:(?:has|had)\b(?!\s+to\b)|includes\b|contains\b)|(?<!be )\b(?:included|includ(?:ing|sive)|inclusive|incl\b|built\s+in|baked\s+in|applied|factored\s+in)"
                     rf"|\bfactored\s+(?:design\s+)?(?:loads?|forces?|pull|push)\b|\bultimate\s+(?:loads?|forces?)?\s*(?:of|is|=|:|at)?\s*[\d.,]*{_A_LOAD}|{_A_LOAD}\s*[,(]?\s*(?:(?:is|as|at)\s+)?(?:(?:the|an|our)\s+)?(?:design\s+)?ultimate\b(?!\s+factor)"
                     rf"|\b(?:loads?|forces?)\s+(?:with|at|after)\s+(?:(?:the|a|its|our)\s+)?[^,;]*?(?:\bis|=|:)\s*[\d.,]*{_A_LOAD}", re.I)
_NOT_IN = re.compile(r"(?:\b(?:not|never|without)|n['’]t)\s+(?:\w+\s+){0,2}?(?:includ|contain|have\b|had\b|has\b|been\b|in\b|appl|count|multipl|factored)", re.I)
_AGAIN = re.compile(r"\b(?:again|twice|second\s+time|once\s+more)\b", re.I)


_MARGIN_ASKED = re.compile(r"\b(?:give|find|get|show|tell|report|calculate|compute|determine|work\s+out)\b.*\b(?:margin|reserve)", re.I)


def _scarf_blind(sentence: str) -> str:
    """The sentence with its slopes, counts of plies and angles blanked, each place kept: none of them is a factor, but for a "2 to 1" its own words call one."""
    return _OTHER.sub(lambda m: m[0] if _CALLS_IT.search(sentence[:m.start()]) else "~" * len(m[0]), sentence)


def _part(sentence: str, place: Written) -> str:
    return next((m[0] for m in _PARTS.finditer(sentence) if m.start() <= place.start < m.end()), "")


def _start(sentence: str, place: Written) -> int:
    return next((m.start() for m in _PARTS.finditer(sentence) if m.start() <= place.start < m.end()), 0)


def _put_on_the_load(sentence: str, place: Written) -> bool | None:
    """Whether "factored by" or "multiplied by" before a number above 1 puts it on the load, by what stands nearest before it in its own part of the sentence: a load, then it does;
    a strength, a modulus or a size with no word of a load before it, then it does not. None where it cannot be told: a plan may count it or leave it out, and it is named."""
    if place.quantity or not place.bare > 1 or not (by := _PUT_ON_BY.search(sentence[:place.start])):
        return False
    part = next(m for m in _PARTS.finditer(sentence) if m.start() <= place.start < m.end())
    before, after = sentence[part.start():by.start()], sentence[place.stop:part.end()]
    last = {of: max((m.end() for m in words.finditer(before)), default=-1) for of, words in (("load", re.compile(_THE_LOAD, re.I)), ("other", _NO_LOAD))}
    if last["load"] > last["other"]:
        return True
    if last["other"] >= 0:
        return None if _MAY_BE_LOAD.search(before) or re.match(rf"[\s,]*(?:(?:the|that|this|its|our)\s+)?{_THE_LOAD}", after, re.I) else False
    return True if re.search(_THE_LOAD, after, re.I) and not _NO_LOAD.search(after) else None


def _called(sentence: str) -> list[tuple[Written, bool]]:
    """The numbers a sentence calls a factor on the load, in order, and whether by its name or as a margin (true), or only as a share or a multiple of the
    load (false). Every number of a list is called what one of them is: "factors of safety of 1.5, 2 and 3"."""
    seen = _scarf_blind(sentence)
    said = [w for w in _numbers_said(seen) if w.quantity in ("", "share")]
    named = {w.start for w in named_factors(seen)} | {w.start for w in said if (_MARGIN.search(seen[:w.start]) or _MARGIN_AFTER.match(seen[w.stop:])) and any(f > 1 for f in _as_factors(w, seen))}
    for one, following in zip(said, said[1:], strict=False):
        if one.start in named and re.fullmatch(r"\s*(?:,\s*(?:and|or)?|and|or|to|vs\.?|versus|against|/)\s*(?:with\s+|of\s+)?", seen[one.stop:following.start], re.I):
            named.add(following.start)
    for one, following in reversed(list(zip(said, said[1:], strict=False))):
        if following.start in named and re.fullmatch(r"\s*(?:,\s*(?:and|or)?|and|or|to|vs\.?|versus)\s*", seen[one.stop:following.start], re.I):
            named.add(one.start)
    out = []
    for w in said:
        times = (_TIMES.match(seen[w.stop:]) or _TIMES_A_LOAD.match(seen[w.stop:])) and (re.match(r"\s*(?:times|x|×|\*)", seen[w.stop:], re.I) or _TIMES_NAMED.search(seen[w.start:w.stop])) \
            or w.quantity == "" and _A_LOAD_TIMES.search(seen[:w.start]) or _put_on_the_load(seen, w) is not False
        share = w.quantity == "share" and any(f > 1 for f in _as_factors(w, seen)) and _ON_THE_LOAD.search(_part(seen, w))
        if w.start in named or times or share:
            out.append((w, w.start in named))
    return out


def only_a_factor(sentence: str, start: int, stop: int) -> bool:
    """Whether a part of a message says no more than a factor on the load, "Apply an SF of 1.25 on the load": it asks for no step of its own."""
    text = sentence[start:stop]
    return len(text.split()) <= 14 and any(start <= w.start < stop for w, _ in _called(sentence)) and not re.search(r"\?|\b(?:what|which|how|then|also|compare|find)\b", text, re.I)


def _has_it_already(sentence: str, place: Written) -> bool | None:
    """Whether the sentence says that its load has the factor in it: "700 N/mm, which already includes a factor of safety of 1.5". None where its words can be read
    both ways, "the ultimate load is 700 N/mm, factor of safety 1.5": a plan may then count it, which errs safe, or leave it out, and it is named."""
    part = _part(sentence, place)
    if _NOT_IN.search(part) and not _AGAIN.search(part):
        return False
    of_the_thing = _THING_HAS.search(part)
    if _IN_THE_LOAD.search(part):
        relative = re.search(r"\bthat\s+(?:has|have|had|includes?|contains?)\b|\band\s+(?:already\s+)?(?:has|have|had|includes?|contains?)\b", part, re.I)
        return None if of_the_thing or relative and _THING_SAID.search(part[:relative.start()]) else True
    return None if not of_the_thing and _UNTOLD.search(part) else False


def factor_stated(written: str, unit: str | None, sentence: str, held: float | None = None) -> tuple[float | None, str | None]:
    """The factor of safety a step states as a number, or why it is not the sentence's. Beside a factor that stands (`held`) a short message may give the next
    one bare: "and with 2?"."""
    value = factor_written(written, unit, _scarf_blind(sentence))
    if value is None:
        return None, f"safety.factor is a number of 1 or more the sentence calls a factor of safety, copied as it writes it, not {written!r}"
    if value == 1:
        return 1.0, None
    called = [w for w, _ in _called(sentence) if any(_alike(value, f) for f in _as_factors(w, sentence))]
    if not called and not (held and value <= 10 and len(sentence.split()) <= 8):
        return None, f"the sentence does not call {written} a factor of safety: state it under what the sentence says it is, or leave it out"
    if called and all(_has_it_already(sentence, w) is True for w in called):
        return None, "the sentence says its load has the factor of safety in it already: leave safety.factor out"
    if value < 1:
        return None, f"safety.factor is 1 or more, not {written}"
    return value, None


# A second mention of the factor that is counted, "keep that factor of safety on the load", says no more than these words. Any other ("usual", "strengths", "fitting") may make it another one.
_SAME_AGAIN = frozenset("""a an the our your my this that it its of with to for and or at by on so then now still if is are be have must should shall can could would will may does do we i you us me
    please use using want need needs apply take keep hold holds carry carries give find show check load loads force repair scarf joint applied safely safe safety margin margins reserve reserves n kn mm m in inch ft lb lbf kip kips per one""".split())
# "a safety factor of 1.25 on the strengths", "off the laminate's strength", "the strengths are divided by a safety factor of 1.25"; "1.5 on strength" and "for the strength of the repair" are said of the whole.
_ON_A_STRENGTH = re.compile(rf"^\s*(?:on|for|to|off|over|in)\s+(?!strength\b)(?:(?!loads?\b|forces?\b|joints?\b|repairs?\b|scarfs?\b|its\b|overall\b|strength\s+of\s+the\s+(?:joint|repair|scarf)\b)[\w'’]+\s+){{0,4}}?"
                            rf"(?!strength\s+of\s+the\s+(?:joint|repair|scarf)\b){_NO_LOAD.pattern}", re.I)
_STRENGTH_BY = re.compile(rf"{_NO_LOAD.pattern}[^,;]*\bby\s+(?:an?\s+|the\s+|our\s+)?(?:\w+\s+)?(?:{_NAMED.pattern})\s*(?:of\s+)?$")


def _same_again(part: str) -> bool:
    return all(word in _SAME_AGAIN for word in re.findall(r"[a-z]+", _NAMED.sub(" ", part).lower()))


def _unmet(sentence: str, counted: Sequence[float], loads: Iterable[dict[str, Any]]) -> list[tuple[Written, bool | None]]:
    """The factors the sentence calls for that are not among those counted, and whether the load is said to have each already, None where that cannot be told. One it gives only as so
    many times the load is met by a load worked out as that."""
    worked = " ".join(str(entry.get("worked") or "").split("=")[0] for entry in loads)
    said = [w.bare for w in _numbers_said(worked)]
    seen = _scarf_blind(sentence)
    return [(w, None if (has := _has_it_already(sentence, w)) is False and not named and _put_on_the_load(seen, w) is None else has) for w, named in _called(sentence)
            if not any(_alike(f, n) for f in _as_factors(w, sentence) for n in (*counted, 1.0)) and not (not named and any(_alike(w.bare, n) for n in said))]


def factor_unmet(sentence: str, counted: Sequence[float], held: float | None, loads: Iterable[dict[str, Any]], worked: Collection[int] = ()) -> str | None:
    """Why a plan does not do what the sentence says of a factor of safety, for the model's one more try. `counted`: the factors its description, its
    comparisons and the scarf it stands on count; `held`: the one the scarf had before; `loads`: the loads it states;
    `worked`: where the numbers stand that are worked into a strength or a size, as "a safety factor of 1.25 on the strengths" is."""
    left = [w for w, already in _unmet(sentence, counted, loads) if already is False and w.start not in worked]
    if left:
        said = " and ".join(sentence[w.start:w.stop].strip() for w in left)
        return f"the sentence asks for a factor of safety ({said}) that no step counts: state it once as safety.factor, in the description or as what is compared, and the load as the sentence writes it"
    if held and held in counted and 1 not in counted and _taken_off(sentence):
        return "the sentence takes the factor of safety off: state safety.factor as 1"
    return None


def factor_unsaid(sentence: str, counted: Sequence[float], loads: Iterable[dict[str, Any]], unused: Callable[[Iterable[int]], list[tuple[Written, str]]] | None = None,
                  needs: Callable[[list[tuple[Written, str]]], list[dict[str, list[float]] | None]] | None = None, worked: Collection[int] = ()) -> list[dict[str, Any]]:
    """The factors of safety the sentence speaks of that the plan does not count, in its own words with the server's reason: one it gives a number for, one the load
    is said to have already, and one with no number ("with the usual safety factor"). One that is asked for ("what is the margin?") is no such. Beside them stands
    every other number no value of the plan uses (`unused`, `scarf_unused.py`), given where the numbers read here stand, with what
    the scarf's values have to be for it to be used (`needs`), where that can be told.

    What words put a factor on is not decided here: "Use a safety factor of 1.25. It is for the strengths." reads as one on the load, and a factor stated later would
    seem to replace it. So a factor left out is a number not used like any other, and stays said until its values have it in them, or the factor counted is that very
    number, or the engineer leaves it out. Beside a factor that is counted, or another one named, no factor on the load settles it. One the load is said to have
    already is alone listed as a factor (`NO_FACTOR`). `worked`: where the numbers stand that are in a strength or a size already."""
    left = [one for one in _unmet(sentence, counted, loads) if one[0].start not in worked]
    called = [w for w, _ in _called(sentence)]
    factored = any(n > 1 for n in counted)
    # one put on a strength is not in the values where the plan counts that number on the load: the next factor on the load would take its place
    left += [(w, False) for w, named in _called(sentence) if named and w.start not in worked and (_ON_A_STRENGTH.match(sentence[w.stop:]) or _STRENGTH_BY.search(_part(sentence, w)[:w.start - _start(sentence, w)]))
             and not any(w.start == one.start for one, _ in left)]
    # the number that is counted, called a factor a second time by more than "keep that factor of safety": one on the load is counted once
    again = [w for w in called if any(_alike(f, n) for f in _as_factors(w, sentence) for n in counted if n > 1) and w.start not in worked and not any(w.start == one.start for one, _ in left)]
    left += [(w, False) for k, w in enumerate(again) if any(_alike(w.bare, other.bare) for other in again[:k]) and not _same_again(_part(sentence, w))]
    # "with 50 % in hand" may be half more than the load or half of the strength: it is no factor here, and it is said
    called += (spare := [w for w in _numbers_said(sentence) if w.quantity == "share" and _SPARE.match(sentence[w.stop:]) and not any(w.start == other.start for other in called)])
    left += [(w, False) for w in spare]
    for part in _PARTS.finditer(sentence):
        # "a factor of 2 on the load and the usual safety factor on the strengths": the second has no number, and is none of the first
        left += [(Written(part.start() + m.start(), part.start() + m.end(), "", 0.0, 0.0), False) for m in _NAMED.finditer(part[0])
                 if _ON_A_STRENGTH.match(part[0][m.end():]) and any(part.start() <= w.start < part.end() for w in called) and not re.search(r"\d\s*$", part[0][:m.start()])]
        m = _MENTION.search(part[0])
        if not m or any(part.start() <= w.start < part.end() for w in called) or _ASKED.search(part[0]) or _MARGIN_ASKED.search(part[0]) or _taken_off(part[0]):
            continue
        if unused and re.match(r"factors?$|knock", m[0], re.I) and any(part.start() <= w.start < part.end() and w.quantity in ("", "share") for w in _numbers_said(sentence)):
            continue  # "a knock-down factor of 0.8": the number is found used or named by itself
        if re.match(r"margin|reserve", m[0], re.I) and (_POSITIVE.search(part[0]) or factored) or factored and re.search(rf"\bsafety\b|{_NAMED.pattern}", part[0]) and _same_again(part[0]):
            continue
        left.append((Written(part.start() + m.start(), part.start() + m.end(), "", 0.0, 0.0), False))
    stay = [w for w, already in left if already is not True] if unused else []
    has_it = {w.start for w, already in left if already is True}
    others = unused({w.start for w in called} - {w.start for w in stay}) if unused else []
    others = sorted([*((w, NOT_USED if reason == NO_FACTOR else reason) for w, reason in others if w.start not in has_it),
                     *((w, NOT_USED) for w in stay if not any(w.start == other.start for other, _ in others))], key=lambda one: one[0].start)
    left = [(w, already) for w, already in left if already is True or not unused]
    out: list[dict[str, Any]] = [*said_left(sentence, sorted([*((w, NO_FACTOR) for w, _ in left), *others], key=lambda one: one[0].start), [])]
    if needs and others:
        alone = not factored and len({w.bare for w in called if w.start not in has_it}) <= 1

        def settled_by(w: Written, need: dict[str, list[float]] | None) -> dict[str, list[float]] | None:
            if need is None and any(w is one for one in stay) and w.value and len(own := _as_factors(w, sentence)) == 1 and not _ON_A_STRENGTH.match(sentence[w.stop:]):
                need = {"safety.factor": [own[0]]}
            return need if alone or not need or "safety.factor" not in need else None

        told = [(said_left(sentence, [one], [])[0], settled_by(one[0], need)) for one, need in zip(others, needs(others), strict=True)]
        for part in out:  # the words shown may hold two numbers: what each needs, or nothing where one's cannot be told
            own = [need for said, need in told if said == part]
            if own and all(need is not None for need in own):
                part["needs"] = {path: do for need in own for path, do in need.items()}
    return out


def factor_again(sentence: str, held: float | None, stated: float | None, compared: Sequence[float], loads: Iterable[dict[str, Any]], elsewhere: Collection[int] = ()) -> dict[str, Any] | None:
    """What a message's factor of safety did to the one the scarf has (`held`): the server's note for the page, or None where the message gives none. One rule for every wording:
    a scarf holds one factor, so the one given (`stated`, by the plan, or an equal one the plan leaves out) is counted alone, and only one the load has in it already is on top of it.
    Whether the engineer means both is not read from the words here: the page says which it was and asks. `compared`: the factors a comparison works, each in its own row;
    `elsewhere`: where the numbers stand that are worked into a strength or a size, or named as left out already."""
    if not held or held <= 1:
        return None
    called = [(w, named) for w, named in _called(sentence) if w.start not in elsewhere]
    worked = [w.bare for w in _numbers_said(" ".join(str(entry.get("worked") or "").split("=")[0] for entry in loads))]
    for w, named in called:
        inside = any(_alike(f, held) for f in _as_factors(w, sentence)) and _has_it_already(sentence, w) is True  # one the load has that is not the held one is named as not counted
        if stated is None and (inside or not named and any(_alike(w.bare, n) for n in worked)):  # "1.5 times the load", worked into the load the plan states
            return {**said_left(sentence, [(w, FACTOR_AGAIN)], [])[0], "over": {"held": held, "said": max(_as_factors(w, sentence)), "both": True}}
    said = stated if stated is not None else held
    if said <= 1 or stated is None and any(_alike(said, n) for n in compared):
        return None
    places = [w for w, _ in called if any(_alike(f, said) for f in _as_factors(w, sentence))]
    if not places and stated is not None:
        places = [w for w in _numbers_said(sentence) if any(_alike(f, said) for f in _as_factors(w, sentence))]  # "and with 2?"
    if not places:
        return None
    return {**said_left(sentence, [(places[0], FACTOR_AGAIN)], [])[0], "over": {"held": held, "said": said, "both": False}}


__all__ = ["FACTOR_AGAIN", "SLOPE_ONE", "SLOPE_TO", "factor_again", "factor_stated", "factor_unmet", "factor_unsaid", "only_a_factor"]
