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

_GRADE = r"(?:\d{4}-[A-Z]\d+|[2-8]\d{3}(?=\s+(?:alumini?um|steel|alloy))|Ti-?6Al-?4V|\d{2}-\d{1,2}\s?PH|(?!M\d)[A-Z]{1,3}\d{1,4}[A-Z]?/[\w-]*\d[\w-]*|(?!M\d)[A-Z]{1,3}\d{2,4}(?:-\d+)?)"  # written with capitals: 5052-H32, 17-4PH, IM7/8552, A286
_NAMES = r"(?i:alumini?um|steel|stainless|titanium|magnesium|copper|brass|bronze|nickel|carbon|glass|fibreglass|fiberglass|graphite|boron|kevlar|aramid|inconel|monel|invar|cfrp|gfrp|epoxy|composite|laminate|nylon|plastic|wood|iron|zinc|beryllium)"
_ANY = re.compile(rf"(?<![\w-])(?:{_GRADE}|{_NAMES})(?:(?:[\s/-]+(?:(?i:alloy)\s+)?)(?:{_GRADE}|{_NAMES}))*(?:\s+[2-8]\d{{3}}(?![\w.]|\s*(?:N|lb|MPa|GPa|psi|ksi|mm|in)\b))?(?![\w])")
_NUMBER_ALONE = re.compile(r"\b(?:for|to|is|be|was|in|of|an?|now|use)\s+(?P<new>[2-8]\d{3})\b(?![.,]\d|\s*(?:%|N|k|lb|M|G|p|mm|in|m)\b|\s*(?:MPa|GPa|psi|ksi|kN|lbf|Msi|N/|lb/|mm|cycles|hours))")  # "swap the middle plate for 5052"
_AMOUNT = re.compile(r"\b(?:loads?|forces?|modul\w+|strengths?|strains?|carr\w+|takes?|pull\w*|cycles?|stress\w*)\b", re.I)
_SWAPPED = re.compile(r"\b(?:swap|exchang|replac|substitut)\w*\s+(?:out\s+)?(?:the|our|both|each|that)?\s*(?=\w)", re.I)
_WAS = re.compile(r"\b(?:instead\s+of|in\s+place\s+of|rather\s+than|not|replac\w+|swap\w*|exchang\w+|(?:switch|chang)\w*(?:\s+\w+){0,3}\s+from|from)\s+(?:an?\s+|the\s+|our\s+)?$", re.I)  # the one there was
_WHICH = re.compile(r"\b(?:the|our|its|both|these|those|this|that|same)\s+$", re.I)
_TAKES = re.compile(r"\b(?:use|try|take|want|need|go\s+for|switch\w*\s+to|chang\w+\s+to|new|other)\s+(?:the\s+|our\s+)?$|\binstead\b", re.I)
# the parts a joint's plates and bolts are called by, in the order a word is read
_PARTS = ((re.compile(r"\b(?:bolts?|fasteners?|screws?|pins?|rivets?)\b", re.I), ("bolt",)),
          (re.compile(r"\b(?:outer|outside|side|cover|splice)\s+(?:plates?|sheets?|members?|bars?)|\b(?:straps?|cheeks?|covers?|patch(?:es)?|doublers?|outer\s+ones?)\b", re.I), ("outer",)),
          (re.compile(r"\b(?:middle|inner|inside|cent(?:re|er)|main|central)\s+(?:plate|sheet|member|bar|one)\b|\bplates?\s+in\s+the\s+middle\b|\bskin\b", re.I), ("inner",)),
          (re.compile(r"\b(?:plates?|sheets?|members?|bars?)\b", re.I), ("inner", "outer")))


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


def _many(left: Left) -> bool:
    return len({(part, words) for part, words, _, _ in left}) > 1  # two parts called alike that held the same are said once


def _by_part(left: Left) -> str:
    parts: dict[str, list[str]] = {}
    for part, words in dict.fromkeys((part, words) for part, words, _, _ in left):
        parts.setdefault(part, []).append(words)
    return _listed([f"{part}'{'' if part.endswith('s') else 's'} {_listed(words)}" for part, words in parts.items()])


_OF_A_MATERIAL = re.compile(r"(?:strength|modulus|strain|expansion|stiffness|concentration|energy|\.[EFG]\d+[tc]?|\.nu\d+)$")


def _written(answer: str, entries: list[dict[str, Any]]) -> bool:
    numbers = {float(number.replace(",", "")) for number in re.findall(r"(?<![\w.-])\d[\d,]*(?:\.\d+)?(?![\w]*-)", answer)}
    return any(isinstance(entry["value"], (int, float)) and entry["value"] in numbers and _OF_A_MATERIAL.search(entry["path"]) for entry in entries)


def _answered(entries: list[dict[str, Any]]) -> str | None:
    """The answer to the question for a material's values: "kept", "gone", "given" where the plan states (`entries`) a value of a material that it writes, or
    "unread", as "it is 5052-H32" is; None where none was asked."""
    if not (answer := answer_text(told(_ASKED))):
        return None
    return "kept" if _KEPT.fullmatch(answer) else "gone" if _GONE.fullmatch(answer) else "given" if _written(answer, entries) else "unread"


def in_doubt(left: Left, sentence: str, entries: list[dict[str, Any]]) -> Doubt | None:
    """The question for the values another material needs anew; None where nothing was left behind or the engineer has answered it."""
    if not left or _answered(entries) in ("kept", "gone", "given"):
        return None
    many, said = _many(left), _by_part(left)
    return Doubt(f"{said} {'were' if many else 'was'} given for the material before: state the new {'ones' if many else 'one'} where the sentence writes {'them' if many else 'it'}",
                 f"{said[0].upper()}{said[1:]} {'were' if many else 'was'} given for the material it had. What {'are they' if many else 'is it'} now? Answer \"the same\" if {'they still hold' if many else 'it still holds'}, "
                 f"or \"not known\" to leave {'them' if many else 'it'} out.", not re.search(r"\bstrength|\bstrong|\bmodul", sentence, re.I))


def kept(left: Left) -> list[dict[str, Any]]:
    """The old values stated again, where the engineer, asked, has said that they still hold."""
    return [{"path": path, "value": value, "unit": None} for _, _, path, value in left] if _answered([]) == "kept" else []


def said(left: Left) -> str:
    """What the step's line says of the values of the material before."""
    return "" if not left else f". You said that {_by_part(left)} still {'hold' if _many(left) else 'holds'}" if _answered([]) == "kept" else f". Not used, as given for the material before: {_by_part(left)}"


def names_one(words: str) -> bool:
    return _ANY.search(words) is not None


@dataclass(frozen=True)
class Named:
    """A material a sentence names: its words, the parts it is said of (none where no part is near), and whether the words only say which part is
    meant ("the steel plates"), which is no change where what that part is made of is not known."""

    name: str
    parts: tuple[str, ...]
    which: bool


def _parts_near(sentence: str, start: int, stop: int) -> tuple[tuple[str, ...], bool]:
    """The parts a name at `start` to `stop` is said of, and whether the part's own word comes right after it ("steel bolts")."""
    after = re.split(r"[.;?!,]|\b(?:and|with|for)\b", sentence[stop:], maxsplit=1)[0]
    found = [(match.start(), -match.end(), parts) for pattern, parts in _PARTS if (match := pattern.search(after))]
    before = re.split(r"[.;?!]", sentence[:start])[-1]
    if found and min(found)[0] <= 12:
        parts = min(found)[2]
        own = [match for pattern, one in _PARTS[:3] if set(one) < set(parts) for match in pattern.finditer(re.split(r",|\band\b", before)[-1])] if len(parts) > 1 else []
        return (next(one for pattern, one in _PARTS[:3] if pattern.search(own[-1].group())), False) if own else (parts, True)  # "the middle plate is a brass sheet now"
    found = [(-match.end(), -(match.end() - match.start()), parts) for pattern, parts in _PARTS for match in pattern.finditer(before)]
    if found:
        return min(found)[2], False
    clause = re.split(r"[.;?!]", sentence[stop:], maxsplit=1)[0]
    found = [(match.start(), -match.end(), parts) for pattern, parts in _PARTS if (match := pattern.search(clause))]
    return (min(found)[2], False) if found else ((), False)


def named(sentence: str) -> list[Named]:
    """Every material a sentence names, but for the one it says something was before."""
    out = []
    alone = [(match.start("new"), match.end("new")) for match in _NUMBER_ALONE.finditer(sentence) if not _AMOUNT.search(re.split(r"[.;?!,]", sentence[:match.start()])[-1])]
    spans = [(match.start(), match.end()) for match in _ANY.finditer(sentence)]
    for start, stop in sorted({*spans, *(span for span in alone if not any(a <= span[0] < b for a, b in spans))}):
        before = sentence[:start]
        if _WAS.search(before):
            continue
        parts, attached = _parts_near(sentence, start, stop)
        which = attached and _WHICH.search(before) is not None and not _TAKES.search(before) and not re.search(r"\binstead\b(?!\s+of)", sentence)
        out.append(Named(sentence[start:stop].strip(), parts, which))
    for match in _SWAPPED.finditer(sentence) if not out else ():  # "swap the middle plate for one with a bearing strength of 400 MPa"
        out += [Named("new plate", parts, False) for pattern, parts in _PARTS[1:] if pattern.match(sentence, match.end())][:1]
    return out


def is_named(new: str, held: object) -> bool:
    """Whether the name a part holds says that material: every word of the new one is in it."""
    plain = lambda words: re.findall(r"[a-z0-9]+", str(words or "").lower().replace("aluminum", "aluminium"))  # noqa: E731
    return bool(plain(new)) and set(plain(new)) <= set(plain(held))


def which_part(new: str) -> str:
    return f"Which part is {new} now, and what are its modulus and its strengths?"
