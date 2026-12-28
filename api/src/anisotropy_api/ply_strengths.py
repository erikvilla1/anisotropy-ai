"""An own ply of a coupon or a plate that becomes another ply while it holds the strengths of the one before (ADR-0144 amendment 45).

A strength is a measurement of one material. A change that gave an own ply another E1, E2, G12, nu12 or name and nothing more left its strengths
in place, and the failure load was then the old ply's. `left` compares what a change states with what the setup held, never with a list of
materials. The planner asks the engineer once (`question`) and reads the answer (`answered`): "the same" keeps the strengths, "not known" leaves
them blank, so the run gives no failure load. An approval and the setup-changes routes, which cannot ask, refuse such a change (`refusals`).
`lib/ply-strengths.ts` does the same on the page, held to this by `tests/fixtures/setup-tools/ply-strengths.json`.

Pure: it reads forms and words, and starts, changes and computes nothing.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from . import run_rows, setup_tools

PLY = ("own_name", "own_E1", "own_E2", "own_G12", "own_nu12")  # what says which ply an own ply is
STRENGTHS = ("own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6")
# How the question reads, which is how its answer is found again among the questions asked
ASKED = re.compile(r"\bgiven for the ply before\b")
_A_PLY = re.compile(r"\b(?:ply|lamina|material|pre-?preg|fib(?:re|er)s?|glass|carbon|graphite|kevlar|aramid|tape|fabric)\b", re.I)
# An answer is read whole: "the same" with more after it is not one, and the question is asked again. The forms are those of a joint's new material.
_IT = r"(?:(?:it|they|that|those)(?:'s| is| are|'re) )?"
_KEPT = re.compile(rf"yes(?:\W+(?:it is|they are))?|(?:yes\W+)?(?:{_IT}(?:all )?(?:still )?(?:right|correct|the same|same|unchanged|hold)|(?:they|it) (?:still )?holds?|"
                   r"(?:leave|keep) (?:it|them|the strengths?)(?: as (?:it|they) (?:was|is|were|are))?|no change)")
_GONE = re.compile(rf"no|not|nope|no\W+(?:it|they) (?:is not|isn't|are not|aren't|do not|don't)|(?:no\W+)?(?:{_IT}(?:not (?:still )?(?:right|known|correct)|no longer (?:known|right|correct)|unknown)"
                   r"(?: any ?more)?|(?:i )?(?:do not|don't) (?:know|have)(?: it| them)?|(?:drop|skip) (?:it|them)|leave (?:it|them) out)")


def _text(form: dict[str, Any], key: str) -> str:
    return str(form.get(key) or "").strip()


def left(before: dict[str, Any], after: dict[str, Any], stated: Iterable[str]) -> list[str]:
    """The strengths a setup still holds for the ply it had, where what is `stated` makes its own ply another: a constant or a name it held is
    changed or left blank. One that was blank completes the ply. None with a library material, whose own strengths the run takes."""
    told = set(stated)
    if _text(after, "library") or not any(key in told and _text(before, key) and not run_rows.same(_text(before, key), _text(after, key)) for key in PLY):
        return []
    return [key for key in STRENGTHS if key not in told and _text(after, key)]


def _listed(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _names(keys: list[str]) -> str:
    return _listed([key.removeprefix("own_") for key in keys])


def values_said(keys: list[str], form: dict[str, Any]) -> str:
    unit = setup_tools.unit_labels(form)["stress"]
    return _listed([f"{key.removeprefix('own_')} of {_text(form, key)} {unit}" for key in keys])


def question(keys: list[str], form: dict[str, Any]) -> str:
    many = len(keys) > 1
    return (f"Your own ply changes, and its {values_said(keys, form)} {'were' if many else 'was'} given for the ply before. What {'are they' if many else 'is it'} now? "
            f"Answer \"the same\" if {'they still hold' if many else 'it still holds'}, or \"not known\" to leave {'them' if many else 'it'} out; then no failure load is given.")


def names_another(quote: str) -> bool:
    """Whether words no step took may say that the ply is another one, such as "the ply is GLASS-7781 now": a name is no row a plan sets."""
    return _A_PLY.search(quote) is not None


def question_of_a_name(quote: str, keys: list[str], form: dict[str, Any]) -> str:
    return (f"You wrote “{quote}”, which may mean another ply, and your own ply still has the E1, E2, G12 and nu12 and the {values_said(keys, form)} given for the ply before. What are its "
            "E1, E2, G12 and nu12, and its five strengths? Answer \"the same\" if every value still holds.")


def reason(keys: list[str]) -> str:
    return f"the {_names(keys)} held {'were' if len(keys) > 1 else 'was'} given for the ply before: state the new {'ones' if len(keys) > 1 else 'one'} where the sentence writes {'them' if len(keys) > 1 else 'it'}"


def answered(answer: str) -> str | None:
    """What an answer to the question says of the strengths held: "kept", "gone", or None where it is neither, such as new values."""
    words = re.sub(r"\s+", " ", answer.lower().replace("’", "'").replace("−", "-").replace("–", "-")).strip(" .!,;")
    return "kept" if _KEPT.fullmatch(words) else "gone" if _GONE.fullmatch(words) else None


def told(sentence: str, asked: list[tuple[str, str]] | None) -> tuple[str, str | None]:
    """The sentence to plan and the last answer to the question among those the page asked of it (`records.questions_answered`), when there is one. An
    answer that only keeps or drops the strengths is code's to carry out, so it is taken out of the sentence and no model reads it."""
    answers = [answer for question_, answer in asked or [] if ASKED.search(question_)]
    if not answers:
        return sentence, None
    for answer in answers:
        if answered(answer) and (at := sentence.rfind(answer)) > 0:
            sentence = (sentence[:at].rstrip() + sentence[at + len(answer):].lstrip(" .")).strip()
    return sentence, answers[-1]


def refusals(before: dict[str, Any], after: dict[str, Any], changes: list[Any]) -> list[dict[str, Any]]:
    """The changes, by their place in the list from 1, that make an own ply another and leave it the strengths of the one before, as
    `change_setup` lists the changes it refuses. To keep one, or to leave it blank, is said by a change of its row."""
    place = {str(change.get("key")): index for index, change in enumerate(changes, start=1) if change.get("action") == "row"}
    held = left(before, after, place)
    if not held:
        return []
    why = (f"it makes the engineer's own ply another, and {values_said(held, after)} {'were' if len(held) > 1 else 'was'} given for the ply before: ask the engineer, then set "
           f"{_names(held)} with it, to the new {'values' if len(held) > 1 else 'value'}, to the same where the engineer says so, or blank where not known")
    return [{"change": place[key], "reason": why} for key in PLY if key in place and _text(before, key) and not run_rows.same(_text(before, key), _text(after, key))]
