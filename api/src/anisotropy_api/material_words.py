"""Another material in an engineer's sentence, for every planner whose engine drops what the material before was given
(`anisotropy_engine.another_material`; ADR-0236).

The engine decides what is left behind, by comparing what a change states with what the part held. Here the engineer is asked once for the new
values, the answer is read, and what is not used is said. A sentence that names a new material in words the plan does not carry is caught too: that
needs a list of words, and is a net under the engine's rule and never the rule itself.

Nothing here computes a result (ADR-0001)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .joint_words import answer_text, told

Left = list[tuple[str, str, str, Any]]  # for each value left behind: the part, the value in words, its path and the value in the table's units

_GRADE = r"(?:[2-8]\d{3}(?:-?T\d+)?|Ti-?6Al-?4V|\d{2}-\d{1,2}PH|[A-Z]{1,3}\d{2,4})"
_NAMES = r"alumini?um|steel|titanium|magnesium|copper|brass|nickel|carbon|glass|graphite|boron|kevlar|aramid|inconel|invar|cfrp|gfrp|epoxy"
_NAMED = rf"(?:{_GRADE}[\s-]+)?\b(?:{_NAMES})\b(?:[\s/-]+(?:{_NAMES})\b)?(?:\s+{_GRADE}\b(?!\s*[a-zA-Z/]))?|\b[2-8]\d{{3}}-T\d+\b"
_ANY = re.compile(_NAMED, re.I)
_DESCRIBES = r"(?!\s+(?:middle|inner|outer|cent(?:re|er)|main|plates?|bolts?|straps?|skins?|patch(?:es)?|sheets?|bars?)\b(?![^.;?!]*\binstead\b))"  # "the steel plates" says which, not what they become
_CHANGES = re.compile(r"\b(?:chang\w+|switch\w*|swap\w*|replac\w+|substitut\w+|make|made|now|instead|becomes?)\b", re.I)
_BECOMES = re.compile(rf"\b(?:to|into|with|by|now|of|in|is|are|be|becomes?)\s+(?:an?\s+|the\s+)?(?:new\s+|different\s+)?(?P<new>{_NAMED}){_DESCRIBES}", re.I)
_MADE = re.compile(rf"\b(?:make|made)\b[^.;?!]{{0,40}}?(?P<new>{_NAMED}){_DESCRIBES}|\b(?:use|try)\s+(?:an?\s+)?(?P<used>{_NAMED})|(?P<other>{_NAMED})[^.;?!]{{0,30}}\binstead\b(?!\s+of)", re.I)
_WAS = re.compile(r"\b(?:instead\s+of|in\s+place\s+of|rather\s+than|from)\s+(?:an?\s+|the\s+)?$", re.I)

_ASKED = re.compile(r"\bgiven for the material (?:it|they) had\b")
_IT = r"(?:(?:it|they|that|those)(?:'s| is| are|'re) )?"
_KEPT = re.compile(rf"yes(?:\W+(?:it is|they are))?|(?:yes\W+)?(?:{_IT}(?:all )?(?:still )?(?:right|correct|the same|same|unchanged|hold)|(?:they|it) (?:still )?holds?|(?:leave|keep) (?:it|them|the strengths?)(?: as (?:it|they) (?:was|is|were|are))?|no change)")
_GONE = re.compile(rf"no|not|nope|no\W+(?:it|they) (?:is not|isn't|are not|aren't|do not|don't)|(?:no\W+)?(?:{_IT}(?:not (?:still )?(?:right|known|correct)|no longer (?:known|right|correct)|unknown)(?: any ?more)?|(?:i )?(?:do not|don't) (?:know|have)(?: it| them)?|(?:drop|skip) (?:it|them)|leave (?:it|them) out)")


@dataclass(frozen=True)
class Doubt:
    """Why a plan waits for a material's values, the question that asks for them, and whether it is asked at once: not where the sentence speaks of
    a strength, which the model may have missed."""

    reason: str
    question: str
    at_once: bool


def _listed(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _by_part(left: Left) -> str:
    parts: dict[str, list[str]] = {}
    for part, words, _, _ in left:
        parts.setdefault(part, []).append(words)
    return _listed([f"{part}'{'' if part.endswith('s') else 's'} {_listed(words)}" for part, words in parts.items()])


def _answered() -> str | None:
    """The answer to the question for a material's values: "kept", "gone", "given" where it writes a number, or "unread"; None where none was asked."""
    if not (answer := answer_text(told(_ASKED))):
        return None
    return "kept" if _KEPT.fullmatch(answer) else "gone" if _GONE.fullmatch(answer) else "given" if re.search(r"\d", answer) else "unread"


def in_doubt(left: Left, sentence: str) -> Doubt | None:
    """The question for the values another material needs anew; None where nothing was left behind or the engineer has answered it."""
    if not left or _answered() in ("kept", "gone", "given"):
        return None
    many, said = len(left) > 1, _by_part(left)
    return Doubt(f"{said} {'were' if many else 'was'} given for the material before: state the new {'ones' if many else 'one'} where the sentence writes {'them' if many else 'it'}",
                 f"{said[0].upper()}{said[1:]} {'were' if many else 'was'} given for the material it had. What {'are they' if many else 'is it'} now? Answer \"the same\" if {'they still hold' if many else 'it still holds'}, "
                 f"or \"not known\" to leave {'them' if many else 'it'} out.", not re.search(r"\bstrength|\bstrong|\bmodul", sentence, re.I))


def kept(left: Left, sentence: str) -> list[dict[str, Any]]:
    """The old values stated again, where the engineer, asked, has said that they still hold."""
    return [{"path": path, "value": value, "unit": None} for _, _, path, value in left] if _answered() == "kept" else []


def said(left: Left, sentence: str) -> str:
    """What the step's line says of the values of the material before."""
    return "" if not left else f". You said that {_by_part(left)} still {'hold' if len(left) > 1 else 'holds'}" if _answered() == "kept" else f". Not used, as given for the material before: {_by_part(left)}"


def names_one(words: str) -> bool:
    return _ANY.search(words) is not None


def named_anew(sentence: str) -> list[str]:
    """The materials a sentence changes something to, as it writes them: "steel" of "make the outer plates steel", none of "make the steel plates thicker"."""
    if not _CHANGES.search(sentence) and not _MADE.search(sentence):
        return []
    found = [(match.start(name), match[name]) for pattern in (_BECOMES, _MADE) for match in pattern.finditer(sentence) for name in pattern.groupindex if match[name]]
    return list(dict.fromkeys(name.strip() for at, name in sorted(found) if not _WAS.search(sentence[:at])))


def is_named(new: str, held: object) -> bool:
    plain = lambda words: str(words or "").lower().replace("aluminum", "aluminium")  # noqa: E731
    return plain(new) in plain(held)


def which_part(new: str) -> str:
    return f"Which part is {new} now, and what are its modulus and its strengths?"
