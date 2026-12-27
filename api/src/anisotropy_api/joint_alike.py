"""An adherend said to be of the other one's material ("straps of the same material as the middle plate", ADR-0184 amendment 49). Named so, it held the values it
had before, and nothing said so. Where the words say it plainly it gets the other adherend's values; where they may say it, the engineer is asked.

Nothing here computes a result (ADR-0001)."""

from __future__ import annotations

import re
from typing import Any

from anisotropy_engine.joint import joint_left_words

from . import material_words
from .joint_materials import SIDES, told_apart, vocabulary
from .material_words import ONE, Doubt

_STUFF = r"(?:material|metal|alloy|laminate|composite|stock|grade)"
_SURELY = re.compile(rf"\b(?:same|identical)\s+{_STUFF}\b|\b{_STUFF}\s+(?:of|as)\s+(?:the\s+)?$|^['’]s?\s+(?:own\s+)?{_STUFF}\b", re.I)
_NOT = re.compile(r"\b(?:not|never|no|un(?:like|matched)|other|another|different|than)\b|n['’]t\b", re.I)
_MAYBE = re.compile(r"\b(?:like|alike|same|match\w*|identical|similar|cop(?:y|ies)|cut\s+from|made\s+from|out\s+of)\b", re.I)
_BIG = r"(?:thick(?:ness)?|thin|long|length|wide|width|size|overlap|height|deep|depth)"
# a size or a place that one adherend is given by the other: no word of what it is made of
_SIZED = re.compile(rf"\b(?:the\s+)?same\s+{_BIG}(?:\s+as)?\b|\b(?:(?:as|twice|half|\w+\s+times|equally)\s+)+(?:as\s+)?{_BIG}(?:\s+as)?\b|\b(?:(?:half|twice|double)\s+)?(?:the\s+)?{_BIG}\s+of\b"
                    rf"|\b(?:thick|thinn?|long|short|wid|narrow)e?r\s+than\b|\b{_BIG}\b|[\d.]+\s*(?:mm|cm|in|inch(?:es)?|plies|ply)\b", re.I)
_PLACED = re.compile(r"\b(?:(?:bonded|glued|lapped|stepped|joined|laid)\s+)?(?:on|onto|over|under|beside|between|against)\b(?:\s+(?:each|both|one|either|top)\s+(?:(?:sides?|faces?)\s+)?of\b)?"
                     r"|\b(?:bonded|glued|lapped|stepped|joined)\s+(?:on)?to\b", re.I)
_JOINING = frozenset("a an the and or of is are was were that which with to at in its it be being this these those each both all".split())


def _spoken(words: str, table: dict[str, Any]) -> list[tuple[int, int, tuple[str, ...]]]:
    """Where words speak of an adherend, in their order."""
    out, left = [], words
    for pattern, parts in vocabulary(table).parts:
        for match in list(pattern.finditer(left)):
            if "adhesive" not in parts:
                out.append((match.start(), match.end(), parts))
            left = left[:match.start()] + " " * len(match.group()) + left[match.end():]
    return sorted(out)


def _surely(words: str) -> bool:
    return _SURELY.search(words) is not None and not _NOT.search(re.sub(r"\bthe\s+other\b", " ", words, flags=re.I))


def _between(words: str, start: int, stop: int, after: str) -> str | None:
    """What the words between two adherends say of the material: "sure" where one is of the other's, "ask" where they may say it, None where they give a size or a place."""
    said = words[start:stop]
    if _surely(said) or not _NOT.search(said) and _SURELY.search(after):
        return "sure"
    own = re.match(r"['’]s?\s+(?:own\s+)?(\w+)", after)
    rest = _PLACED.sub(" ", _SIZED.sub(" ", said))
    if own:
        return None if re.fullmatch(_BIG, own.group(1), re.I) else "ask"
    left = [token for token in re.findall(r"[A-Za-z][\w'’-]*", rest) if token.lower() not in _JOINING and material_words.names_one(token) is False]
    return "ask" if left else None


def _read(words: str, touched: set[str], table: dict[str, Any], close: bool) -> tuple[str, str] | None:
    """Which adherend the words give the other's material to, and how surely. `touched` are the ones whose own values are stated beside the words. In a whole
    sentence (`close`) only words that liken one to the other count; in a name given to one joint, whatever is no size and no place does."""
    spoken = _spoken(words, table)
    own = next(iter(touched)) if len(touched) == 1 else None
    pairs = list(zip(spoken, spoken[1:], strict=False)) or ([((0, 0, (own,)), spoken[0])] if spoken and own and spoken[0][2] != (own,) else [])
    for one, other in pairs:
        said = words[one[1]:other[0]]
        if re.search(r"[.?!;]\s", said) or one[2] == other[2] and one[2] != (ONE,):
            continue
        how = _between(words, one[1], other[0], words[other[1]:])
        if how == "ask" and (close or one[:2] == (0, 0) and ONE in other[2]) and not _MAYBE.search(said):
            how = None
        if how:
            first, second = (next((part for part in parts if part in SIDES), None) if len(parts) == 1 else None for parts in (one[2], other[2]))
            side = own or first or (next(side for side in SIDES if side != second) if second else None)
            if side:
                return side, how
    return None


def _held(table: dict[str, Any], side: str) -> dict[str, Any]:
    return {key: value for key, value in ((table.get("adherends") or {}).get(side) or {}).items() if value is not None}


def of_the_other(words: str, stated: list[dict[str, Any]], table: dict[str, Any], sentence: str, close: bool = False,
                 described: list[dict[str, Any]] | None = None) -> tuple[list[dict[str, Any]], Doubt | None]:
    """The entries that give an adherend the other one's material, where `words` say it is of it and `stated` gives it no stiffness, or the question.
    `described` are a description's entries, each with its unit, where the joint is only sketched by them and is no table yet."""
    touched = {side for entry in stated for side in SIDES if side in str(entry["path"])}
    if not (found := _read(words, touched, table, close)):
        return [], None
    side, how = found
    other = next(one for one in SIDES if one != side)
    paths, mine, theirs = {entry["path"] for entry in stated}, _held(table, side), _held(table, other)
    alike = lambda held: {key: value for key, value in held.items() if key != "name"}  # noqa: E731
    if not mine or alike(mine) == alike(theirs) or any(re.search(r"(?:modulus|\.E1|\.layup|\.library)$", path) for path in paths if side in path) or any(f"adherends.{other}." in path for path in paths):
        return [], None
    plain = all(isinstance(value, (int, float, str)) for value in theirs.values())
    if (how == "sure" or _surely(material_words.answered_parts())) and plain and theirs.get("modulus") is not None:
        name = theirs.get("name") or "the other adherend's material"
        if described is not None:
            theirs = {entry["path"].rpartition(".")[2]: entry for entry in described if f"adherends.{other}." in entry["path"]}
            return [*({**entry, "path": f"adherends.{side}.{key}"} for key, entry in theirs.items() if key != "name" and f"adherends.{side}.{key}" not in paths), {"path": f"adherends.{side}.name", "value": name, "unit": None}], None
        return [{"path": f"adherends.{side}.{key}", "value": value, "unit": None} for key, value in {**theirs, "name": name}.items() if f"adherends.{side}.{key}" not in paths or key == "name"], None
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
    question = doubt.question.replace("which may mean another material", "which may mean the other adherend's material", 1) + " If it is the other adherend's, write \"the same material as the other adherend\"."
    return [], Doubt(doubt.reason, question, True)


def told_of_the_other(sentence: str, entries: list[dict[str, Any]], joint: dict[str, Any], steps: list[Any]) -> tuple[list[dict[str, Any]], Doubt | None]:
    """The same for a change of the joint as it stands, read from the sentence without its questions and without the words of a comparison, of joints side by side
    and of a design, whose joints are read by their own names."""
    for step in steps:
        if isinstance(step, dict) and step.get("tool") in ("compare", "cases", "design") and step.get("quote"):
            sentence = sentence.replace(str(step["quote"]), " . ")
    return of_the_other(told_apart(sentence), entries, joint, sentence, close=True)


def with_the_others(cases: list[dict[str, Any]], table: dict[str, Any], sentence: str, described: list[dict[str, Any]] | None = None) -> tuple[list[dict[str, Any]], Doubt | None]:
    """The cases, or a design's options, with the other adherend's values where a name says so, or the first question."""
    out = []
    for case in cases:
        more, doubt = of_the_other(str(case["name"]), case["stated"], table, sentence, described=described) if case.get("name") and case["stated"] is not None else ([], None)
        if doubt:
            return cases, doubt
        paths = {entry["path"] for entry in more}
        out.append({**case, "stated": [*(entry for entry in case["stated"] if entry["path"] not in paths), *more]} if more else case)
    return out, None


_PHRASE = re.compile(rf"\b(?:same|identical)\s+{_STUFF}\b(?:\s+(?:as|to))?|\b{_STUFF}\s+(?:of|as)\s+(?=the\s)|(?<=['’]s)\s+(?:own\s+)?{_STUFF}\b", re.I)


def without(sentence: str, steps: list[Any], found: bool) -> str:
    """The sentence without the words that this module reads, so that "material" or "stock" is not asked about as a material's name: those of each joint's own
    name, and all of them where a change was read (`found`). Said anywhere else they stay, and are asked about."""
    names = [str(case.get("name") or "") for step in steps if isinstance(step, dict) and step.get("tool") in ("cases", "design") and isinstance(step.get("args"), dict)
             for case in step["args"].get("cases") or [] if isinstance(case, dict)]
    for phrase in {match.group() for name in names for match in _PHRASE.finditer(name)}:
        sentence = sentence.replace(phrase, " ")
    return _PHRASE.sub(" ", sentence) if found else sentence
