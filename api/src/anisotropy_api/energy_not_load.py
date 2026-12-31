"""A fracture energy that a plan states as the load of a joint or a scarf (ADR-0243 amendments 11 and 13, ADR-0184 amendment 63, ADR-0236 amendment 22).

0.3 N/mm is a load on each millimetre of a strip and is also 0.3 kJ/m² of a crack. `fracture_energy` reads which of the two a message says. Here is what a planner does with that,
the same on the pages of the scarf, the bonded and the bolted joint:

- `asked_of`: the reasons a plan goes back for, and the question for the engineer where the message leaves it open. Looked at before anything else of a joint's plan, or another
  question comes first ("which unit is the load (268) in?") whose answer keeps the energy as the load.
- `with_energies`: the energies of the message among the words that were not used, each once.
- `answer`: what is said where a message comes to nothing else than its fracture energy.
- `held_to`: a joint's check with these three round it.

Pure: nothing is worked here, and no value is changed."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from .bolted_words import NOT_USED, Written, said_left
from .fracture_energy import Figure, energies_said, energy_figures, figures, taken_for_a_load, without_energies
from .planner import Checked
from .worked_values import is_working

FRACTURE_ENERGY = "fracture_energy"  # the server's own reason: a figure the message gives to a fracture energy, which nothing worked here takes
# Every place a plan writes a load in: on the joint, held beside another, on one bolt, or asked of a design.
_LOAD = re.compile(r"(?:applied|design|held\.\w+)\.(?:load|shear|force|shear_force|stress)|rows\.\w+\.bolt_load")


def asked_of(entries: Any, sentence: str) -> tuple[list[str], str | None]:
    """Why a load that a plan states, or loads it compares, are not the sentence's: its words give the number to a fracture energy, whose unit may be a load's, or they do not say
    which of the two it is, which is then the question for the engineer."""
    given = [(str(entry.get("value") or "").strip(), str(entry.get("unit") or "")) for entry in entries if isinstance(entry, dict) and _LOAD.fullmatch(str(entry.get("path")))] if isinstance(entries, list) else []
    if not given:
        return [], None
    energies, unsettled = taken_for_a_load([(written, is_working(written), unit) for written, unit in given], sentence)
    if energies:
        return [f"the sentence gives {_and(energies)} to a fracture energy, which is no load and is not used here: leave it out, state a load only where the sentence gives one, "
                "plan the rest of the sentence, and list those words as not read"], None
    return ([f"the sentence does not say whether {_and(unsettled)} is a load or a fracture energy"], _which(unsettled)) if unsettled else ([], None)


def _which(unsettled: list[Figure]) -> str:
    many = len(unsettled) > 1
    return f"{'Are' if many else 'Is'} {_and(unsettled)} the load{'s' if many else ''}, or {'fracture energies' if many else 'a fracture energy'}?"


def _and(figures: list[Figure]) -> str:
    said = [figure.said for figure in figures]
    return " and ".join([", ".join(said[:-1]), said[-1]] if len(said) > 1 else said)


def energies_left(sentence: str, energies: list[Figure]) -> list[dict[str, Any]]:
    """The figures of fracture energies as the page lists them, in the engineer's own words, each words once."""
    left = said_left(sentence, [(Written(f.start, f.stop, "", f.value, f.value), NOT_USED) for f in energies], [])
    return [{"quote": part["quote"], "reason": FRACTURE_ENERGY} for part in left]


def with_energies(unread: list[dict[str, Any]], sentence: str, energies: list[Figure]) -> list[dict[str, Any]]:
    left = energies_left(sentence, energies)
    return [part for part in unread if not any(part["quote"] in one["quote"] or one["quote"] in part["quote"] for one in left)] + left


def answer(sentence: str, energies: list[Figure], load: Any) -> str:
    """What is said where a message comes to nothing else than its fracture energy. `load`: the one that stands, as it is written on the page."""
    quotes = " and ".join(f"“{part['quote'].strip().rstrip('.')}”" for part in energies_left(sentence, energies))
    return f"No fracture energy or toughness is used in this calculation, so {quotes} changes nothing.{f' The load is still {load}.' if load else ''}"


def held_to(raw: dict[str, Any], sentence: str, load: Any, check: Callable[[dict[str, Any]], Checked]) -> Checked:
    """A joint's plan judged by `check`, with every load any of its steps states, compares, puts in a case, asks of a design or names in its question looked at first."""
    energies = energies_said(sentence)
    steps = raw.get("steps") if isinstance(raw.get("steps"), list) and not str(raw.get("question") or "").strip() else []
    reasons, question = asked_of(entries_of(steps), sentence)
    if not reasons and (named := _named_in_questions(steps, sentence)):
        given, unsettled = named
        if unsettled:
            reasons, question = [f"the sentence does not say whether {_and(unsettled)} is a load or a fracture energy"], _which(unsettled)
        elif given:
            raw = raw | {"steps": [_asked_without(step) for step in steps]}
    if reasons:
        return Checked(reasons=reasons, asking=question, ask_now=question is not None, said=_nothing_else(sentence, energies, load) if energies else None, unread=with_energies([], sentence, energies))
    out = check(raw)
    if energies and not steps and out.reasons and not out.said:
        out.said = _nothing_else(sentence, energies, load)
    if energies and (out.said or out.ok and out.question is None):
        out.unread = with_energies(out.unread, sentence, energies)
    return out


def _nothing_else(sentence: str, energies: list[Figure], load: Any) -> str:
    """What the engineer reads where no plan of a message with an energy stands. One that holds more than the energy was not worked, and is not said to change nothing."""
    if not re.search(r"\d|\?", without_energies(sentence)):
        return answer(sentence, energies, load)
    quotes = " and ".join(f"“{part['quote'].strip().rstrip('.')}”" for part in energies_left(sentence, energies))
    return f"No fracture energy or toughness is used in this calculation, and the rest of the message could not be read beside {quotes}. Send it again without {'those figures' if len(energies) > 1 else 'that figure'}."


def _named_in_questions(steps: list[Any], sentence: str) -> tuple[list[Figure], list[Figure]] | None:
    """The figures per width in the questions of the steps that are an energy, or may be. The page answers a question at the load it names ("does it hold at 90 N/mm?"), and knows an
    energy there only by the forms of `energy_figures`."""
    named, written = [], {f.value for f in figures(sentence)}
    for step in steps:
        asks = step.get("question") or (step.get("args") or {}).get("question") if isinstance(step, dict) and isinstance(step.get("args") or {}, dict) else None
        if isinstance(asks, str):
            known = energy_figures(asks)
            named += [(f"{f.value:.12g}", False, f.unit) for f in figures(asks) if f.unit and f.value in written and f.stop > f.start and not any(a <= f.start < b for a, b in known) and re.search(r"/|\bper\b", f.unit) and "J" not in f.unit]
    return taken_for_a_load(named, sentence) if named else None


def _asked_without(step: Any) -> Any:
    """A step whose question no longer writes the energy: "The skin's toughness is 0.4 N/mm. Does it hold?" asks "Does it hold?"."""
    if not isinstance(step, dict):
        return step
    at = step["args"] if isinstance(step.get("args"), dict) else step
    if not isinstance(at.get("question"), str):
        return step
    asks = re.sub(r"\s+", " ", without_energies(at["question"])).strip(" ,.;:")
    asks = asks[:1].upper() + asks[1:]
    return step if not re.search(r"[a-z]{2}", asks) else step | {"args": at | {"question": asks}} if at is not step else step | {"question": asks}


def entries_of(steps: list[Any]) -> list[dict[str, Any]]:
    """Every value steps state, as the model wrote them, those of their cases too."""
    args = [step["args"] if isinstance(step.get("args"), dict) else step for step in steps if isinstance(step, dict)]
    return [entry for each in args for stated in (each.get("stated"), *(case.get("stated") for case in each.get("cases") or [] if isinstance(case, dict))) if isinstance(stated, list) for entry in stated if isinstance(entry, dict)]
