"""An adherend said to be of the other one's material ("straps of the same material as the middle plate", ADR-0184 amendment 49). Named so, it held the values it
had before, and nothing said so. Where the words say it plainly it gets the other adherend's values; where they may say it, the engineer is asked.

Nothing here computes a result (ADR-0001)."""

from __future__ import annotations

import re
from typing import Any

from anisotropy_engine.joint import joint_left_words

from . import material_words
from .joint_forms import STUFF, same_as_the_other
from .joint_materials import _PLATE, OF_THE_OTHER, SIDES, in_forms, spoken, told_apart
from .material_words import ONE, Doubt

_SURELY = re.compile(rf"\b(?:same|identical)\s+{STUFF}\b|\b{STUFF}\s+(?:of|as)\s+(?:the\s+)?$|^['’]s?\s+(?:own\s+)?{STUFF}\b", re.I)
_NOT = re.compile(r"(?:\b|\bcan)(?:not|never|no|un(?:like|matched)|other|another|different|than)\b|n['’]t\b", re.I)
_MAYBE = re.compile(r"\b(?:like|alike|same|match\w*|identical|similar|cop(?:y|ies)|cut\s+from|made\s+from|out\s+of)\b", re.I)
_BIG = r"(?:thick(?:ness)?|thin|long|length|wide|width|size|overlap|height|deep|depth)"
# a size or a place that one adherend is given by the other: no word of what it is made of
_SIZED = re.compile(rf"\b(?:the\s+)?same\s+(?:{STUFF}\s+)?{_BIG}(?:\s+as)?\b|\b(?:(?:as|twice|half|\w+\s+times|equally)\s+)+(?:as\s+)?{_BIG}(?:\s+as)?\b|\b(?:(?:half|twice|double)\s+)?(?:the\s+)?{_BIG}\s+of\b"
                    rf"|\b(?:thick|thinn?|long|short|wid|narrow)e?r\s+than\b|\b{_BIG}\b|(?<![\d.])[\d.]++\s*(?:mm|cm|in|inch(?:es)?|plies|ply)\b", re.I)
_PLACED = re.compile(r"\b(?:(?:bonded|glued|lapped|stepped|joined|laid)\s+)?(?:on|onto|over|under|beside|between|against)\b(?:\s+(?:each|both|one|either|top)\s+(?:(?:sides?|faces?)\s+)?of\b)?"
                     r"|\b(?:bonded|glued|lapped|stepped|joined)\s+(?:on)?to\b", re.I)
_BESIDE = re.compile(r"\b(?:adjacent|next|nearest|closest|facing|touching)\b(?:\s+(?:to|of))?(?:\s+(?:the|its)\b)?(?:\s+(?!(?:like|alike|same|match\w*|identical|similar|as|made)\b)[\w-]+)?\s*$", re.I)  # "adjacent to the cracked skin"
_A_PLY = re.compile(r"\b(?:\d+(?:st|nd|rd|th)|first|last|top|bottom|outer\w*|inner\w*)\s+(?:ply|plies|layers?)\b", re.I)
_HAS = frozenset("has have had do does".split())
_AS_IT_IS = re.compile(r"\bas\s+(?:it|they)\s+(?:is|are|was|were|stands?)\b|\bas\s+well(?:\s+as)?\b", re.I)
_ALL_ALIKE = re.compile(rf"\b(?:(?:all|both|each|the|two|three)\s+){{1,12}}{_PLATE}(?:e?s)?\s+(?:are\s+|be\s+)?(?:alike|identical|matching|(?:of\s+)?the\s+same\b(?!\s+(?:{STUFF}\s+)?{_BIG}))|\botherwise\s+(?:the\s+same|alike|identical)\b", re.I)
_EXCHANGED = re.compile(rf"\b(?:swap|exchange|interchange|switch|trade|reverse|flip)\b(?!\s+to\b)[^.?!;]*?\b(?:{STUFF}s?|{_PLATE}(?:e?s)?)\b", re.I)
_STIFF = re.compile(r"(?:modulus|\.E1|\.layup|\.library)$")
_NEXT = re.compile(r"[.?!;](?=\s|$)|(?:,|\band\b|\bor\b|\bversus\b|\bvs\b)\s*(?:and\s+)?(?=(?:with|for|as|what|which|how|where|is|does|do|then|compare|an?|the)\b)|\bcompare", re.I)
_JOINING = frozenset("a an the and or of is are were that which with to at in its it be being this these those each both all".split())


def _surely(words: str) -> bool:
    words = _SIZED.sub(" ", words)
    return _SURELY.search(words) is not None and not _NOT.search(re.sub(r"\bthe\s+other\b", " ", words, flags=re.I))


def _between(words: str, start: int, stop: int, after: str) -> str | None:
    """What the words between two adherends say of the material: "sure" where one is of the other's, "ask" where they may say it, None where they give a size or a place."""
    said = words[start:stop]
    if _surely(said) or not _NOT.search(said) and _surely(after):
        return "sure"
    own = re.match(r"['’]s?\s+(?:own\s+)?(\w+)", after)
    rest = _AS_IT_IS.sub(" ", _PLACED.sub(" ", _SIZED.sub(" ", _A_PLY.sub(" ", _BESIDE.sub(" ", said)))))
    if own:
        return None if re.fullmatch(_BIG, own.group(1), re.I) else "ask"
    left = [token for token in re.findall(r"[A-Za-z][\w'’-]*", rest) if token.lower() not in _JOINING and token.lower() not in _HAS and material_words.names_one(token) is False]
    return "ask" if left or re.search(r"\bas\b", rest, re.I) else None


def _read(words: str, touched: set[str], table: dict[str, Any], close: bool, likened: frozenset[str]) -> tuple[str, str] | None:
    """Which adherend the words give the other's material to, and how surely. `touched` are the ones whose own values are stated beside the words. In a whole
    sentence (`close`) only words that liken one to the other count; in a name given to one joint, whatever is no size and no place does.
    `likened` are the ones that a message made of the written forms alone says are of the other's material: no other is sure."""
    found = spoken(words, table)
    own = next(iter(touched)) if len(touched) == 1 else None
    pairs = list(zip(found, found[1:], strict=False)) or ([((0, 0, (own,)), found[0])] if found and own and found[0][2] != (own,) else [])
    for one, other in pairs:
        said = words[one[1]:other[0]]
        if re.search(r"[.?!;]\s", said) or one[2] == other[2] and one[2] != (ONE,):
            continue
        how = _between(words, one[1], other[0], words[other[1]:])
        if how == "sure" and one[2][0] in likened and len(one[2]) == 1:
            return one[2][0], "sure"
        if how == "sure":
            how = "but"
        elif how == "ask" and (close or one[:2] == (0, 0) and ONE in other[2] or _BESIDE.search(said) or re.search(r"[,;()]", said)) and not _MAYBE.search(_SIZED.sub(" ", said)) and not re.search(r"\bas\b|\bmade\b", _AS_IT_IS.sub(" ", _SIZED.sub(" ", said)), re.I):
            how = None
        if how:
            first, second = (next((part for part in parts if part in SIDES), None) if len(parts) == 1 else None for parts in (one[2], other[2]))
            side = own or first or (next(side for side in SIDES if side != second) if second else None)
            if side:
                return side, how
    if (match := _ALL_ALIKE.search(words)) and not _NOT.search(words[max(0, match.start() - 20):match.end()]):
        return own or SIDES[1], "ask"
    return None


def _held(table: dict[str, Any], side: str) -> dict[str, Any]:
    return {key: value for key, value in ((table.get("adherends") or {}).get(side) or {}).items() if value is not None}


def of_the_other(words: str, stated: list[dict[str, Any]], table: dict[str, Any], sentence: str, close: bool = False,
                 described: list[dict[str, Any]] | None = None, region: str = "") -> tuple[list[dict[str, Any]], Doubt | None]:
    """The entries that give an adherend the other one's material, where `words` say it is of it and `stated` gives it no stiffness, or the question.
    `described` are a description's entries, each with its unit, where the joint is only sketched by them and is no table yet, and `region` is all that its sentence
    says after one joint's name."""
    touched = {side for entry in stated for side in SIDES if side in str(entry["path"])}
    form = in_forms(sentence, table) if described is None else None  # a joint stated in the same message is told in more words than the forms have
    found = _read(words, touched, table, close, form[0] if form else frozenset())
    if not found and region and OF_THE_OTHER.search(region) and len(touched) == 1:  # "2 mm straps of the same alloy as the ribs"
        found = next(iter(touched)), "but"
    if not found:
        return [], None
    side, how = found
    other = next(one for one in SIDES if one != side)
    paths, mine, theirs = {entry["path"] for entry in stated}, _held(table, side), _held(table, other)
    alike = lambda held: {key: value for key, value in held.items() if key != "name"}  # noqa: E731
    given = {entry["path"].rpartition(".")[2]: entry for entry in stated if f"adherends.{other}." in entry["path"]}
    if any(_STIFF.search(entry["path"]) or key in ("name", "library") for key, entry in given.items()):  # the other one is of another material itself: what it had is no longer its own
        theirs = {}
    if not mine or not given and how != "but" and alike(mine) == alike(theirs) or any(_STIFF.search(path) for path in paths if side in path):
        return [], None
    reply = material_words.answered_parts()
    plain = all(isinstance(value, (int, float, str)) for value in theirs.values()) and all("[" not in key for key in given)
    stiff = theirs.get("modulus") is not None or "modulus" in given
    if (how == "sure" or same_as_the_other(reply, spoken(reply, table), side)) and plain and stiff:
        name = str(given["name"]["value"]) if "name" in given else theirs.get("name") or "the other adherend's material"
        if described is not None:
            base = {entry["path"].rpartition(".")[2]: entry for entry in described if f"adherends.{other}." in entry["path"]} if theirs else {}
        else:
            base = {key: {"path": key, "value": value, "unit": None} for key, value in theirs.items()}
        its = [{**entry, "path": f"adherends.{side}.{key}"} for key, entry in {**base, **given}.items() if key != "name" and f"adherends.{side}.{key}" not in paths]
        return [*its, {"path": f"adherends.{side}.name", "value": name, "unit": None}], None
    answer = material_words.answered(stated)
    if answer in ("kept", "given"):
        return [], None
    if answer == "gone":
        return [{"path": f"adherends.{side}.name", "value": words[:60], "unit": None}] if f"adherends.{side}.name" not in paths else [], None
    if described is None:
        left = joint_left_words(table, {f"adherends.{side}.{key}": value for key, value in alike(mine).items()})
    else:
        left = [("the adherend described", f"{entry['path'].rpartition('.')[2].replace('_', ' ')} of {entry['value']} {entry.get('unit') or ''}".strip(), entry["path"], entry["value"])
                for entry in described if f"adherends.{side}." in entry["path"] and not entry["path"].endswith(".name")]
    doubt = material_words.in_doubt(left, sentence, stated, words[:80])
    if doubt is None:
        return [], None
    its = {f"adherends.{other}.{key}": value for key, value in alike(theirs).items() if key == "modulus" or key.endswith("strength")} if described is None else {}
    has = f", which has {', '.join(words for _, words, _, _ in joint_left_words(table, its))}" if its else ""
    question = doubt.question.replace("which may mean another material", "which may mean the other adherend's material", 1) + f" If it is the other adherend's{has}, write \"the same material as the other adherend\"."
    return [], Doubt(doubt.reason, question, True)


def told_of_the_other(sentence: str, entries: list[dict[str, Any]], joint: dict[str, Any], steps: list[Any]) -> tuple[list[dict[str, Any]], Doubt | None]:
    """The same for a change of the joint as it stands, read from the sentence without its questions and without the words of a comparison, of joints side by side
    and of a design, whose joints are read by their own names."""
    for step in steps:
        if isinstance(step, dict) and step.get("tool") in ("compare", "cases", "design") and step.get("quote"):
            sentence = sentence.replace(str(step["quote"]), " . ")
    says = told_apart(sentence)
    if (match := _EXCHANGED.search(says)) and not any(str(entry["path"]).startswith("adherends.") for entry in entries):
        left = joint_left_words(joint, {f"adherends.{side}.{key}": value for side in SIDES for key, value in _held(joint, side).items() if key != "name"})
        if doubt := material_words.in_doubt(left, sentence, entries, match.group()):
            return [], doubt
    return of_the_other(says, entries, joint, sentence, close=True)


def _whole(name: str, names: list[str], sentence: str) -> str:
    """A case's name with the words that the sentence writes on it and the plan left out: "annealed", "of almost", ", lower strength"."""
    at = sentence.lower().find(name.lower())
    if at < 0:
        return name
    stop = at + len(name)
    ends = [match.start() for match in _NEXT.finditer(sentence, stop)] + [found for other in names if other != name and (found := sentence.lower().find(other.lower(), stop)) >= 0]
    before = re.split(r"[.?!,;](?=\s|$)|\b(?:an?|the|with|for|and|or|of|to|between|if|versus|vs)\b", sentence[:at], flags=re.I)[-1]
    return f"{before.strip()} {sentence[at:min(ends, default=len(sentence))]}".strip()


def _after(name: str, names: list[str], sentence: str) -> str:
    """A case's name with all that its sentence says after it, up to the next case's."""
    at = sentence.lower().find(name.lower())
    rest = re.split(r"(?<=[.?!;])\s", sentence[at + len(name):], maxsplit=1)[0] if at >= 0 else ""
    return name + rest[:min((found for other in names if other != name and (found := rest.lower().find(other.lower())) >= 0), default=len(rest))]


def with_the_others(cases: list[dict[str, Any]], table: dict[str, Any], sentence: str, described: list[dict[str, Any]] | None = None) -> tuple[list[dict[str, Any]], Doubt | None]:
    """The cases, or a design's options, with the other adherend's values where a name says so, or the first question."""
    out, names = [], [str(case.get("name") or "") for case in cases if case.get("name")]
    for case in cases:
        more, doubt = of_the_other(_whole(str(case["name"]), names, sentence), case["stated"], table, sentence, described=described, region=_after(str(case["name"]), names, sentence)) if case.get("name") and case["stated"] is not None else ([], None)
        if doubt:
            return cases, doubt
        paths = {entry["path"] for entry in more}
        out.append({**case, "stated": [*(entry for entry in case["stated"] if entry["path"] not in paths), *more]} if more else case)
    return out, None


def without(sentence: str, steps: list[Any], found: bool) -> str:
    """The sentence without the words that this module reads, so that "material" or "stock" is not asked about as a material's name: those of each joint's own
    name, and all of them where a change was read (`found`). Said anywhere else they stay, and are asked about."""
    names = [str(case.get("name") or "") for step in steps if isinstance(step, dict) and step.get("tool") in ("cases", "design") and isinstance(step.get("args"), dict)
             for case in step["args"].get("cases") or [] if isinstance(case, dict)]
    for name in names:
        whole = _whole(name, [name for name in names if name], sentence) if name and OF_THE_OTHER.search(name) else ""
        if whole:  # read with every word beside it by `with_the_others`
            sentence = re.sub(r"\s+".join(map(re.escape, whole.split())), " ", sentence, flags=re.I)
    return OF_THE_OTHER.sub(" ", sentence) if found else sentence
