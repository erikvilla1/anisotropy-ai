"""Which kind of load a bond to be laid out is asked to carry (ADR-0184 amendment 60): one along the joint, or a shear in its plane. A bond's limit is of the load it was
worked under, and a load of the other kind says nothing against it, so the kind is read from the words round the number and never from the path the plan put it under. Where
the words leave it open and a shear in the plane is about, the engineer is asked. Pure words: no number is worked here."""

from __future__ import annotations

import re
from typing import Any, NamedTuple

from . import joint_words
from .bolted_words import Written, written_in

ALONG, SHEAR = "design.load", "design.shear"
_LOADS = r"(?:loads?|loading|forces?|flows?|pulls?|line\s+loads?)"
_STRESS = r"(?:[kMG]?Pa|[kM]?si)\b"
_GLUE = r"(?:adhesives?|glues?|epox(?:y|ies)|pastes?|films?|resins?|bond\s*-?lines?|glue\s*-?lines?)"
# a word of shear that is not the load's: a value of a material, a stress, a kind of joint or test, or the calculation itself
_NOT_A_LOAD = re.compile(r"\b(?:single|double|over|half)?[\s-]*lap[\s-]+shear\b|\bdouble[\s-]+shear\b|\btransverse\s+shear\b|\bshear[\s-]+(?:lag|laps?|joints?|connections?|bonds?|tests?|specimens?|coupons?|strengths?|stress(?:es)?|strains?|modul(?:us|i)|stiffness|allowables?|yield\w*|"
                         r"failures?|(?:elastic\s+)?limits?(?!\s+loads?))\b|\b(?:strengths?|stress(?:es)?|modul(?:us|i)|strains?)\s+in\s+shear\b|\b(?:fails?|failing|breaks?|yields?)\s+(?:first\s+)?(?:in|by)\s+shear\b"
                         rf"|\d[\d.,]*\s*{_STRESS}\s+(?:in\s+|of\s+)?(?:in-?plane\s+)?shear\b|\bshear\s*(?:of|is|=|at|:)?\s*\d[\d.,]*\s*{_STRESS}"
                         r"|\b(?:shears|sheared|shearing|(?:to|not|n['’]t|never|will|would)\s+shear)\s+(?:off|through|apart|at)\b", re.I)
# a shear of the adhesive itself, which a pull gives it too, and one that is said not to be there; neither where a load's own number is on it ("the glue carries a shear of 80 N/mm")
_IN_THE_GLUE = re.compile(rf"\b{_GLUE}\s+(?:\w+\s+){{0,2}}(?P<a>shear\w*)|\b{_GLUE}\s+(?:(?!in-?plane\b)[a-z-]+\s+){{1,6}}(?:in|by|through)\s+(?P<b>shear)\b|\b(?P<c>shear)\w*(?:\s+(?:flows?|forces?|loads?))?\s+(?:of|in|on|through)\s+(?:the\s+|its\s+)?{_GLUE}\b"
                          r"|\b(?:so|thus|hence|therefore)\s+(?:that\s+)?(?:the\s+)?bond\s+(?:[a-z-]+\s+){1,3}in\s+(?P<d>shear)\b"
                          rf"|\b(?P<e>shear)\s+(?:in|along)\s+the\s+(?:bond|overlap)\b|\b(?:peak|max(?:imum)?|largest|highest|greatest|average|mean)\s+(?P<f>shear)\b(?!\s+{_LOADS})"
                          r"|(?:^|\b(?:carr|transfer|transmit|pass|tak|held)\w*(?:\s+[a-z-]+){0,4})\s*\b(?:by|through|via)\s+(?P<g>shear)\b", re.I)
_PLAIN = r"(?:(?:in-?\s?plane\s+)?shear(?:ing)?(?:[\s-]+(?:loads?|loading|flows?|forces?))?|N\s?_?xy)"
_CLOSES = r"(?=\s*(?:$|[.,;:!?()]|(?:acts?|is\s+(?:acting|applied|present|there)|on|at|here|and\s+no|or\s+(?:peel|bending)|anywhere)\b(?![^.,;:!?]*(?:\d|\b(?:except|but|beyond|above|over|other|apart|more)\b))))"
_NO_SHEAR = re.compile(rf"\b(?:no|without(?:\s+any)?|zero|nor)\s+{_PLAIN}{_CLOSES}|\b(?:ignor|neglect|disregard)(?:e|es|ing)?\s+(?:any\s+|the\s+|all\s+)?{_PLAIN}{_CLOSES}|\b{_PLAIN}\s+(?:is|=)\s*(?:zero|nil|none|absent|0(?![.,]?\d))", re.I)
_A_LOAD_FOLLOWS = re.compile(rf"\s*(?:{_LOADS}\s*)?(?:(?:of|is|=|:|by)\s*(?:about\s+|up\s+to\s+)?(?:$|\d)|\d)(?![\d.,]*\s*{_STRESS})", re.I)
_A_LOAD_LEADS = re.compile(r"(?:^|\d\s*[A-Za-z/]+)\s*of\s+(?:in-?plane\s+)?$|\bin-?\s?plane\s+$", re.I)
# a word of a direction that is not the load's: how a load is spread over the width, a value of a ply across its fibres, and a twist that is not there
_NOT_ITS_DIRECTION = re.compile(r"\b(?:uniform|constant|even|equal|spread|distributed|shared|smeared)(?:ly)?(?:\s+[a-z]+){0,2}\s+across\s+(?:the\s+|its\s+)?(?:joint|lap|width|bond)\b|^\s*(?:of\s+load\s+)?across\s+(?:the\s+|its\s+)?width\b"
                                rf"|\btransverse(?:ly)?\s+(?:isotropic|(?:(?:tensile|compressive|elastic|young['’]?s)\s+)?(?:modul(?:us|i)|strengths?|stiffness|plies|ply|cracks?|cracking|direction|value))\b|\d\s*{_STRESS}\s+(?:in\s+the\s+)?transverse(?:ly)?\b"
                                r"|\b(?:no|not|never|without(?:\s+any)?|n['’]t)\s+(?:twist\w*|torsion\w*|torque\w*|sideways|lateral|transverse)\b", re.I)
_IN_PLANE = re.compile(r"\bin[\s-]?plane\s+(?:shear|loads?\s+in\s+shear)\b|\bshear\w*\b|\bN\s?_?xy\b|\bracking\b", re.I)
_ALONG = re.compile(r"\bpull\w*|\bpush\w*|\btensi(?:on|le)\b|\bcompressi\w+|\bcompress\w*|\bsqueez\w+|\bstretch\w*|\baxial(?:ly)?\b|\blengthwise\b|\blongitudinal(?:ly)?\b|\btug\w*|\bN\s?_?xx?\b(?!y)|\balong\s+(?:the\s+|its\s+)?(?:joint|lap|length|plates?|overlap|bond|axis|it)\b"
                    r"|\bloads?\s+along\b|\bend\s+loads?\b", re.I)
_NEITHER = re.compile(r"\bsideways\b|\bsidelong\b|\blateral(?:ly)?\b|\btransverse(?:ly)?\b|\bcrosswise\b|\bacross\s+(?:the\s+|its\s+)?(?:joint|lap|width|bond)\b|\btorsion\w*|\btorque\w*|\btwist\w*|\bshearing\s+and\b", re.I)
# a shear that can only be a load, wherever in the message it stands
_A_SHEAR_LOAD = re.compile(r"\bin-?\s?plane\s+shear\b|\bshear(?:ing)?[\s-]+(?:flows?|loads?|forces?)\b|\bN\s?_?xy\b|\bracking\b|\bsheared\b|\bload(?:ed|ing|s)?\s+(?:it\s+)?(?:in|by)\s+shear\b|\bshears\s+it\b", re.I)
_BOUNDARY = re.compile(r"[;:()\n!?]|\.(?!\d)")
_NEXT = re.compile(r"[;:()\n!?,]|\.(?!\d)|\s(?:and|but|while|with|plus|beside|besides|on\s+top|together|as\s+well|when|where|if)\b", re.I)


class Doubt(NamedTuple):
    """Why the plan does not stand, and what is asked of the engineer (None where it is refused and nothing is open)."""

    reason: str
    question: str | None


def _loads_alone(text: str) -> str:
    """The text with every shear and every direction blanked out that is not a load's on the joint."""
    def blank(m: re.Match[str]) -> str:
        at = next(name for name in "abcdefg" if m[name])
        return m[0] if _A_LOAD_FOLLOWS.match(text, m.end()) or _A_LOAD_LEADS.search(text[:m.start(at)]) else " " * len(m[0])
    text = _NOT_A_LOAD.sub(lambda m: " " * len(m[0]), text)
    text = _NOT_ITS_DIRECTION.sub(lambda m: " " * len(m[0]), text)
    return _NO_SHEAR.sub(lambda m: " " * len(m[0]), _IN_THE_GLUE.sub(blank, text))


def _kinds(text: str) -> set[str]:
    """The kinds of load a stretch of text speaks of; "other" for one that is neither."""
    text = _loads_alone(text)
    return {kind for kind, of in ((SHEAR, _IN_PLANE), (ALONG, _ALONG), ("other", _NEITHER)) if of.search(text)}


def _anywhere(text: str) -> set[str]:
    """The kinds a longer stretch speaks of, where nothing ties them to a load: a shear that may be of something else is told as "other", so it is asked."""
    found = _kinds(text)
    return found if SHEAR not in found or _A_SHEAR_LOAD.search(_loads_alone(text)) else (found - {SHEAR}) | {"other"}


def _shear_about(sentence: str) -> bool:
    """Whether the message speaks of a shear load: by a word that is no other shear's, or by a load that is given as one."""
    written = written_in(sentence)
    return bool(_A_SHEAR_LOAD.search(_loads_alone(sentence))) or any(SHEAR in _kind_at(sentence, place, written) for place in written if _is_load(place))


def _is_load(place: Written) -> bool:
    return place.quantity in ("line", "force")


def _kind_at(sentence: str, place: Written, written: list[Written]) -> set[str]:
    """The kinds the words round one load give it: those that follow it at once ("130 N/mm of shear"), those that lead to it ("a pull of 130 N/mm"), and else the rest of its sentence."""
    opens = max((m.end() for m in _BOUNDARY.finditer(sentence, 0, place.start)), default=0)
    closes = m.start() if (m := _BOUNDARY.search(sentence, place.stop)) else len(sentence)
    others = [p for p in written if p is not place and _is_load(p)]
    before = sentence[max([opens, *(p.stop for p in others if p.stop <= place.start)]):place.start]
    after = sentence[place.stop:min([closes, *(p.start for p in others if p.start >= place.stop)])]
    follows = after[:m.start()] if (m := _NEXT.search(after)) else after
    follows = _kinds(follows) if re.match(rf"\s*,?\s*(?:{_LOADS}\s+)?(?:of|in|as|along|is|pull|push|shear|tension|compression|N\s?_?x|in-?plane|axial|sideways|lateral)", follows, re.I) else set()
    led = re.split(r"[,]|\s(?:and|but|while|with|plus|beside|besides)\s", before)[-1]
    leads = _kinds(led)
    if follows or leads:
        return follows | leads
    return _anywhere(before) | _anywhere(after)


def _written_as(entry: dict[str, Any], sentence: str) -> tuple[list[set[str]], list[set[str]]]:
    """The kinds a load is given each time the sentence writes it: in its questions, and elsewhere."""
    written, asked, told = written_in(sentence), [], []
    for place in written:
        if not isinstance(entry.get("value"), int | float) or abs(place.bare - abs(entry["value"])) > 1e-9 * max(1.0, abs(entry["value"])) or not (_is_load(place) or place.quantity == ""):
            continue
        end = _BOUNDARY.search(sentence, place.stop)
        (asked if end and sentence[end.start()] == "?" else told).append(_kind_at(sentence, place, written))
    return asked, told


def _as_both(each: list[set[str]]) -> bool:
    """Whether the same number is written once as a load along the joint and once as a shear in its plane."""
    return {ALONG} in each and {SHEAR} in each


def _question(entry: dict[str, Any]) -> str:
    return f'Is the {entry["value"]:g} {entry.get("unit") or ""} asked of the bond a load along the joint or a shear load in its plane? Answer "along" or "shear".'.replace("  ", " ")


_ASKED = re.compile(r"asked of the bond a load along the joint or a shear load in its plane\?")


def _answered(entry: dict[str, Any]) -> str | None:
    """What the engineer, asked for the kind, answers: a path, "unread" where the text says neither or both, None where it was not asked."""
    if not (answer := joint_words.answer_text(joint_words.told(_question(entry)))):
        return None
    denied = {kind for part in re.findall(r"\b(?:not|no|rather than|instead of)\b[^,.;]*", answer) for kind in _said(part)}
    said = _said(re.sub(r"\b(?:not|no|rather than|instead of)\b[^,.;]*", " ", answer))
    said = said or ({ALONG, SHEAR} - denied if denied else set())
    return said.pop() if len(said) == 1 and not said & denied else "unread"


def _said(text: str) -> set[str]:
    return (_kinds(text) | ({ALONG} if re.search(r"\balong\b", text) else set())) - {"other"}


def _in_the_plane(sentence: str, table: dict[str, Any], stated: list[dict[str, Any]]) -> bool:
    """Whether a shear in the joint's plane is about: on the joint or held on it, its moduli alone stated, or spoken of in the message."""
    own, held = table.get("applied") or {}, table.get("held") or []
    paths = {str(entry.get("path")) for entry in stated if entry.get("value") != 0}  # a shear stated as zero is none
    moduli = [key for key in ("modulus", "shear_modulus") if any(path.startswith("adherends.") and path.rpartition(".")[2] == key for path in paths) or any(isinstance(side, dict) and key in side for side in (table.get("adherends") or {}).values())]
    return bool(own.get("shear") or any("shear" in key for one in held for key in one) or paths & {"applied.shear", "applied.shear_force"} or any(path.startswith("held.") and "shear" in path for path in paths)
                or moduli == ["shear_modulus"] or _shear_about(sentence))


def settled(limits: list[dict[str, Any]], sentence: str, table: dict[str, Any], stated: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], Doubt | None]:
    """What a bond is held to with each load asked of it under the path of its own kind; or why that can't be told. `table`: the joint as it stood before the message where it
    is not stated anew; `stated`: what the message states of the joint."""
    out, both = [], False
    for entry in limits:
        if entry["path"] not in (ALONG, SHEAR):
            out.append(entry)
            continue
        asked, told = _written_as(entry, sentence)
        said = _answered(entry)
        if said is None:
            found = set().union(*(asked or told))
            if not found and asked:
                found = set().union(*told)
            both = both or _as_both(asked + told)
            if not found and not asked and not told:
                found = ({SHEAR} if _shear_about(sentence) else set()) | (_kinds(sentence) & {ALONG})  # a load worked out of others: the message speaks of one kind, or it is asked
            said = found.pop() if len(found) == 1 else ALONG if not found and not _in_the_plane(sentence, table, stated) else "unread"
        if said not in (ALONG, SHEAR) and not both:
            return limits, Doubt(f"the message does not say whether the {entry['value']:g} {entry.get('unit') or ''} asked of the bond is a load along the joint or a shear load in its plane, and a bond is held against each apart: ask it", _question(entry))
        out.append({**entry, "path": said if said in (ALONG, SHEAR) else entry["path"]})
    for entry in stated:  # the same number written as both kinds, and the plan states it once: the other would go unsaid
        if entry.get("path") in ("applied.load", "applied.shear"):
            asked, told = _written_as(entry, sentence)
            both = both or _as_both(asked + told)
    return out, Doubt("", None) if both else None
