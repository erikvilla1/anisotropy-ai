"""Whether a layup a plan states is the one the sentence writes (ADR-0184 amendment 29): the model copies it, and nothing of it is dropped or
added. Its plies are compared, not its spelling, so "[0/45/-45/90]s" is the sentence's "[0/45/-45/90] symmetric", and never its "[0/45/-45/90]2s"."""

from __future__ import annotations

import re

from anisotropy_engine.layup_text import LAYUP_WRITTEN, layup_angles, layup_parts

from .new_plies import one_angle_for_every_ply, one_angle_written

# angles written with no brackets: "0/45/-45/90", "0, 45, -45, 90", the stack of a sentence that writes none
_BARE = re.compile(r"(?<![\w.\[/])(?:±|\+/-|[-+])?\d{1,2}(?:\.\d+)?\s*°?(?:\s*[/,]\s*(?:±|\+/-|[-+])?\d{1,2}(?:\.\d+)?\s*°?){1,60}(?![\w/\]])")
_MIRRORED = re.compile(r"\s*,?\s*(?:\(?\s*)symmetric", re.I)


def _plain(text: str) -> str:
    return re.sub(r"[°º]", "", text.replace("−", "-").replace("–", "-"))


def layups_in(sentence: str) -> list[list[float]]:
    """Every layup the sentence writes, each as its plies' angles: in brackets, or a run of angles outside them; its mirror too where the
    word symmetric follows it."""
    text, out = _plain(sentence), []
    spans = []
    for pattern in (LAYUP_WRITTEN, _BARE):
        for found in pattern.finditer(text):
            if any(start < found.end() and found.start() < end for start, end in spans):
                continue
            angles = layup_angles(found.group(0))
            if not angles:
                continue
            spans.append(found.span())
            mirrored = _MIRRORED.match(text, found.end()) and not layup_parts(found.group(0))[1]
            out.append(angles + angles[::-1] if mirrored else angles)
    return out


def layup_written(value: str, sentence: str, path: str) -> str | None:
    """Why a layup is not the sentence's; None where it is one it writes, or one angle it gives every ply."""
    angles = layup_angles(_plain(value))
    if not angles:
        return f"{path} {value!r} is not a layup that can be read: its angles are written as [0/45/-45/90]s"
    if angles in layups_in(sentence):
        return None
    if len(angles) == 1 and (one_angle_for_every_ply(angles[0], sentence) or one_angle_written(angles[0], sentence)):
        return None
    return f"{path} {value!r} is not a layup the sentence writes: it is copied whole, with its brackets, its repeat and its s, or the one angle it gives every ply"


_ENDS = re.compile(r"\b(?:drop\w*|end(?:s|ed|ing)?|terminat\w*|taper\w*|cut|stop\w*|remov\w*|machin\w*|shorte\w*|longe\w*)\b", re.I)
_SIDE = re.compile(r"\b(?:bond(?:line|ed)?|adhesive|glue|interface|faying|inner(?:most)?|inside|outer(?:most)?|outside|exterior|free\s+(?:face|surface))\b", re.I)


def dropped_side_written(sentence: str) -> bool:
    """Whether the sentence says on which side an adherend's plies end: one clause that ends plies and names a side."""
    return any(re.search(r"\bpl(?:y|ies)\b|\blayers?\b", clause, re.I) and _ENDS.search(clause) and _SIDE.search(clause) for clause in re.split(r"[;!?\n]|\.(?!\d)", sentence))
