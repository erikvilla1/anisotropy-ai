"""The question back when walls are asked for thicker or thinner (ADR-0171 amendment 29). A model asks how much, though a thickness or a
count of plies says no layup, so its answer could not be planned: the question is the server's instead, wherever a model asks it, in the
list of a request's stages (`orchestrator.check_stages`) or in the part's plan (`part_planner`)."""

from __future__ import annotations

import re

from .proposals import _plain

LAYUP_BRACKET = re.compile(r"\[[^\]]*\d[^\]]*\]")
THICKER = re.compile(r"\b(?:thicker|thinner|thicken\w*|beef(?:ed|ing)?\s+up|thin(?:ned|ning)?\s+(?:down|out))\b")
HOW_THICK = re.compile(r"\bhow\s+(?:much|thick|thin|many\s+(?:more\s+|extra\s+)?(?:plies|layers))\b|\bthickness\b"
                       r"|\bplies\s+(?:to|should|must|would)\s+(?:\w+\s+)?(?:add|remove|take|come|go)\b")
ASKS_ELSE = re.compile(r"\blay[\s-]?ups?\b|\bwhich\s+(?:walls?|ones?|parts?|skins?)\b")


def thicker_question(sentence: str, question: str, designs: bool = True) -> str | None:
    """The question asked back, in the server's words, when the sentence asks for walls thicker or thinner with no layup written and the
    model's question is how much. None for a question that asks for the layup already, or asks something else, such as which wall.
    `designs`: whether a layup designed for the loads is on offer."""
    plain, asked = _plain(sentence), _plain(question)
    if not THICKER.search(plain) or LAYUP_BRACKET.search(plain) or not HOW_THICK.search(asked) or ASKS_ELSE.search(asked):
        return None
    designed = ", or should one be designed for the loads, to a strength ratio and a maximum number of plies you give" if designs else ""
    return f"Thicker or thinner alone does not say which plies change. What layup do you want there{designed}?"
