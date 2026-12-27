"""What an older run's stored files say wrongly, put right as they are read; the stored files are never rewritten.

A coupon solved without a failure criterion before its fact sheet named the place of its largest ply stresses (`ext_basis`) says "in the
whole model" over the gauge section's (ADR-0085): it reads low wherever a stress is higher at a grip. The run's fields keep the place the
stresses were read over (`summary.ply_extremes.basis`), so the page's explanation, a why answer and a report are given that place, and
the engineer is told to solve again, since the older run does not say where else a stress is higher."""

from typing import Any, Callable

GAUGE, WHOLE = "the gauge section", "the whole model"
SOLVE_AGAIN = "A ply stress read in the gauge section can be higher elsewhere in the model; solve again to see it."
PLACE_LOST = "Where these largest ply stresses were read cannot be told for this older run; solve again to see it."
SAID_WHOLE, SAID = "In the whole model, each ply in its own fibre axes", "each ply in its own fibre axes"


def place_untold(facts: Any) -> bool:
    """Whether a fact sheet holds the largest ply stresses with no criterion and does not name their place apart, as every later one does."""
    return (isinstance(facts, dict) and facts.get("criteria") == [] and "ext_basis" not in facts
            and any(key.startswith("ext_") for key in facts))


def explanation_as_read(explanation: dict[str, Any], fields: Callable[[], Any]) -> dict[str, Any]:
    """A run's explanation with the place of its largest ply stresses put right: the explanation itself when nothing is wrong with it, else
    a corrected copy. `fields` reads the run's fields, asked for only when the place is in doubt; None when they cannot be read."""
    facts = explanation.get("facts")
    if not place_untold(facts):
        return explanation
    try:
        basis = fields()["summary"]["ply_extremes"]["basis"]
    except (KeyError, TypeError):
        basis = None
    if basis == "whole":
        return explanation
    note = SOLVE_AGAIN if basis == "gauge" else PLACE_LOST
    facts = {**facts, "ext_note": note}
    if basis == "gauge":
        facts.update(ext_basis=GAUGE, max_basis=WHOLE)
    if not facts.get("isotropic"):  # an isotropic coupon's sentence quotes the whole model's stresses, so its place is right
        facts["basis"] = GAUGE if basis == "gauge" else None
    said = [*explanation.get("sentences", [])]
    at = next((n for n, sentence in enumerate(said) if sentence.startswith(SAID_WHOLE)), None)
    if at is not None:
        said[at] = (f"In {GAUGE}, {SAID}" if basis == "gauge" else SAID.capitalize()) + said[at][len(SAID_WHOLE):]
        said.insert(at + 1, note)
    elif not facts.get("isotropic"):
        said.append(note)
    return {**explanation, "facts": facts, "sentences": said}
