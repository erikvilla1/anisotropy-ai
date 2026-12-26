"""Whether a statement asks for a part to be followed past its first ply failure (ADR-0206 amendment 40, ADR-0191 amendment 37).

It is read from what the statement gives and asks, not from a fixed name for the analysis: the plies' toughness, the damage followed to
where the part comes apart, what comes after the first crack, or the force against the move of an end with the largest force. The start
box reads a statement by the same rules in its own language (`pulledToFailure`, `lib/part-start.ts`); both are held to one list of
statements, `tests/fixtures/pulled-to-failure.json`."""

from __future__ import annotations

import re

_LENGTH = r"\d+(?:[.,]\d+)?\s*(?:mm|cm|m|in|inch|inches|millimet(?:er|re)s?|thou)\b(?!\s*\/)"
_APART = (r"(?:separat(?:es?|ed|ion)|ruptur(?:es?|ed)|part(?:s|ed)(?=\s*(?:$|[.,;:?!)]|and\b|or\b|in\s+two\b|company\b))|collaps(?:es?|ed)"
          r"|(?:break|breaks|broke|broken|snap|snaps|snapped|come|comes|tear|tears|torn|pull|pulls|pulled)\s+(?:apart|in\s+(?:two|half))"
          r"|let(?:s|ting)?\s+go|snap(?:s|ped)?|breaks?|broken|breakage|fails?\s+(?:completely|fully|altogether)|two\s+pieces"
          r"|(?:final|total|complete|ultimate|full|last[- ]ply)\s+(?:failure|fracture|break)|no\s+longer\s+carr(?:y|ies)|nothing\s+left)")
# the largest force a part carries, by any of its names; "maximum stress" and "largest deflection" are none
_LARGEST = (r"(?:\b(?:peak|max(?:imum)?|ultimate|largest|highest|greatest|breaking|failure|collapse)\s+(?:load|force|pull|reaction)s?\b"
            r"|\bultimate\b|\b(?:load|force)\s+(?:peaks|tops\s+out|maximum)\b|\bmost\s+(?:load|force)\b)")
_MOVE = r"(?:displacements?|deflections?|extensions?|elongations?|movements?|moves?|strokes?|travel|stretch)"

# the plies' toughness, by name or by the unit of an energy over an area
TOUGHNESS = re.compile(
    r"\bfracture\s+(?:energy|energies|toughness(?:es)?|work)\b|\benergy\s+release\s+rates?\b|\bkj\s*\/\s*m|(?<![a-z])j\s*\/\s*m(?:m)?\s*(?:²|\^?2)"
    r"|\btoughness(?:es)?\b(?=[^;]{0,60}\d)", re.IGNORECASE)
# what comes after the first crack, or the damage followed on by name
ONWARD = re.compile(
    r"\bprogressive(?:ly)?\b[^.;]{0,40}\b(?:damag\w*|fail\w*)|\b(?:damag\w*|fail\w*)\b[^.;]{0,40}\bprogressive(?:ly)?\b"
    r"|\b(?:past|beyond|after)\s+(?:the\s+|its\s+)?(?:first|initial)[\s-]+(?:ply|cracks?|cracking|damage|failure|matrix)\b"
    r"|\bdamage\s+(?:evolution|progress\w*|growth)\b|\bply[\s-]by[\s-]ply\s+fail\w*"
    rf"|\b(?:follow|carry|carries|track|trace|run|take|keep|continue|damag\w*|crack\w*)\b[^.;]{{0,60}}\b(?:to|until|till|through)\b[^.;]{{0,40}}\b{_APART}",
    re.IGNORECASE)
# the force against the move of an end, asked as a curve or a slope
_CURVE = re.compile(rf"\b(?:load|force|reaction)s?[\s-]*(?:-|–|\/|against|versus|vs\.?)?[\s-]*(?:the\s+|its\s+|grip\s+|end\s+|crosshead\s+)?{_MOVE}\b", re.IGNORECASE)
# an end that is moved by a length, said either way round, or a machine run by its stroke
_BY_A_MOVE = (r"(?:mov(?:es?|ed|ing|ements?)|displac\w*|pull(?:s|ed|ing)?|stretch\w*|elongat\w*|exten(?:d|s)\w*|draw(?:s|n|ing)?|travel\w*|separated"
              r"|driv(?:es?|en|ing)|strokes?|shift(?:s|ed)?|ris(?:es?|ing)|raised|ramp\w*|opened|motion|imposed"
              r"|haul(?:s|ed)?|yank(?:s|ed)?|creeps?|go(?:es|ing)?\s+(?:up|out|outward|away))")
_MOVED = re.compile(rf"\b{_BY_A_MOVE}\b[^.;]{{0,40}}?(?<![\w.]){_LENGTH}|(?<![\w.]){_LENGTH}\s+(?:of\s+)?(?:\w+\s+){{0,2}}?{_BY_A_MOVE}\b"
                    r"|\b(?:stroke|displacement|position|cross-?head)[\s-]+control", re.IGNORECASE)
_ENDS = re.compile(rf"{_LARGEST}|\b{_APART}|\bto\s+failure\b|\b(?:to|until|past|after)\s+(?:the\s+|its\s+)?peak\b"
                   r"|\b(?:fail|break|crack|damag|fractur|ruptur|collaps|degrad|separat)\w*|\b(?:broke|broken|torn|apart)\b|\bcapacity\b|\bthe\s+peak\b(?!\s+(?:stress|strain|deflection))"
                   r"|\bgiv(?:e|es|ing)\s+(?:out|way)\b|\bfinish(?:es)?\s+(?:it\s+)?off\b|\b(?:load|force)\s+(?:falls|drops)\b|\bloss\s+of\s+load\b|\bstrength\s+of\b"
                   r"|\bhow\s+strong\b|\bcarry\b|\bdrops?\s+(?:off|in\s+(?:load|force))\b|\btops?\s+out\b", re.IGNORECASE)
# a question of the first ply failure alone, which the coupon's page and the plate's page answer
_FIRST_ONLY = re.compile(r"\bfirst[\s-]+ply(?:[\s-]+(?:to\s+)?(?:fail\w*|cracks?|damage))?\b(?:\s+fails?\b)?|\b(?:which|what)\s+ply\s+(?:fails?|cracks?|breaks?)\s+first\b"
                         r"|\bfirst\s+(?:failure|crack|damage)\b|\bfailure\s+(?:ind(?:ex|ices)|criteri(?:on|a))\b", re.IGNORECASE)
_BENT = re.compile(r"\b(?:three|four|3|4)[\s-]?(?:point|pt)\b|\bbend(?:ing|s)?\b|\bflex(?:ure|ural)\b|\bshort[\s-]+beam\b|\brollers?\b", re.IGNORECASE)


def speaks_of_breaking(words: str) -> bool:
    """Whether words ask about a part breaking, beyond the failure of its first ply alone."""
    return bool(_ENDS.search(_FIRST_ONLY.sub(" ", words)))


def past_first_ply(statement: str) -> bool:
    """Whether a statement asks for what comes after the first ply failure of a part that is pulled or pushed, not bent. An end that is moved
    with any word of breaking beside it is enough: a part's own page solves a pull that stops before failure too, so a statement sent
    there needlessly is still answered, and one kept from it is not."""
    if _BENT.search(statement):
        return False
    if TOUGHNESS.search(statement) or ONWARD.search(statement):
        return True
    return bool(_CURVE.search(statement) or _MOVED.search(statement)) and speaks_of_breaking(statement)


# A clause that says only how the part is loaded, which the step that moves its end does: "load it in stroke control", "pull it slowly"
HOW_LOADED = re.compile(
    r"^(?:run|load|pull|push|apply|test|do)\b(?:\s+(?:it|this|that|the\s+(?:\w+\s+){0,2}?\w+))??\s*(?:in|under|by|with|as|at|on)?\s*(?:a\s+)?"
    r"(?:quasi[\s-]?static(?:ally)?|slow(?:ly)?|(?:stroke|displacement|position|cross-?head|grip|machine)[\s-]+(?:control(?:led)?|driven))"
    r"(?:\s+(?:loading|load|test|pull|move|conditions?))?$", re.IGNORECASE)
