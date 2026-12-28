"""Which kind of load a bond to be laid out is asked to carry (ADR-0184 amendment 60): one along the joint, or a shear in its plane. A bond's limit is of the load it was
worked under, and a load of the other kind says nothing against it, so the kind is read from the words round the number and never from the path the plan put it under. Every
pull shears the glue: a shear said of the adhesive or the bond, or as the way the joint gives way, is no load in the plane. Only plain words for a load in the plane of the
sheets make one; a "shear load" with none of them is open, and the engineer is asked. Pure words: no number is worked here."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, NamedTuple

from . import joint_words
from .bolted_words import Written, written_in
from .message_text import ends_at, found_in, last_end, next_start

ALONG, SHEAR = "design.load", "design.shear"
OPEN, OTHER, GLUE = "open", "other", "glue"  # a shear whose words do not say of what, a load that is neither kind, and a shear that is the glue's own or the way the joint gives way
_THE = r"(?:the\s+|its\s+|their\s+|each\s+|an?\s+|this\s+|that\s+|both\s+)?"
_STRESS = r"(?:[kMG]?Pa|[kM]?si)\b"
_LOADS = r"(?:loads?|loading|forces?|flows?|pulls?|line\s+loads?)"
_GLUE = r"(?:adhesives?|glues?|epox(?:y|ies)|pastes?|films?|resins?|bonds?|bond\s*-?lines?|glue\s*-?lines?|(?:bond(?:ed|ing)?|glued?|overlap|lap|contact)\s+(?:areas?|surfaces?|regions?)|interfaces?|faying\s+surfaces?)"
_PANEL = r"(?:panels?|skins?|webs?|walls?|spars?|ribs?|fuselages?|bulkheads?|box(?:es)?)"
# words of shear that are never a load's: a value of a material, a stress, a kind of joint or test, or the calculation itself
_A_VALUE = re.compile(r"\b(?:single|double|over|half)?[\s-]*lap[\s-]+shear(?:\s+(?:loads?|forces?))?\b|\b(?:single|double)[\s-]+shear\b|\b(?:transverse|interlaminar|inter-laminar|out-of-plane|through[\s-]+(?:the[\s-]+)?thickness)\s+shear(?:\s+(?:loads?|forces?))?\b"
                      r"|\b(?:in-?\s?plane\s+)?shear[\s-]+(?:lag|laps?|joints?|connections?|bonds?|tests?|specimens?|coupons?|strengths?|stress(?:es)?|strains?|modul(?:us|i)|stiffness|deformations?|allowables?|yield\w*|failures?|(?:elastic\s+)?limits?(?!\s+loads?))\b"
                      r"|\b(?:strengths?|stress(?:es)?|modul(?:us|i)|strains?)\s+in\s+(?:in-?plane\s+)?shear\b"
                      rf"|(?<!\d)(?<!\d[.,])\d[\d.,]*+\s*{_STRESS}\s+(?:in\s+|of\s+)?(?:in-?plane\s+)?shear\b|\b(?:in-?plane\s+)?shear\s*(?:(?:of|is|=|at|:)\s*)?\d[\d.,]*\s*{_STRESS}"
                      rf"|\b(?:peak|max(?:imum)?|largest|highest|greatest|average|mean)\s+shear\b(?!\s+{_LOADS}|\s*(?:(?:of|is|=|:)\s*)?\d)", re.I)
_A_THING = re.compile(r"\brack(?:ing|ed)?\s+(?:systems?|frames?|units?|shel(?:f|ves|ving)|uprights?|beams?|structures?|makers?|suppliers?|bays?)\b|\b(?:storage|pallet|roof|bike|luggage|equipment)\s+racks?\b", re.I)  # racks are things too
# the way a joint gives way, not what loads it
_GIVES_WAY = re.compile(r"\b(?:fail\w*|break\w*|broke|giv\w+\s+way|let\w*\s+go|yield\w*|ruptur\w*|separat\w*|com\w+\s+(?:apart|off|undone|loose)|slid\w*|slip\w*|debond\w*)(?:\s+[a-z-]+){0,4}?\s+(?:in|by|through|under)\s+(?:pure\s+)?shear\b"
                        r"|\bshear(?:s|ed|ing)?\s+(?:off|through|apart|loose|away|out|free|past|over\s+each)\b|\b(?:it|that|which|adhesive|glue|epoxy|paste|film|resin|bond|bond\s*-?line|joint|lap|splice|sheet|plate|part|strap|strip|adherend|specimen|coupon|bolt|rivet|pin)\s+shears\s+at\b"
                        r"|\b(?:not|n['’]t|never|cannot|can|could|will|would|may|might|must|should|they|sheets|plates|parts|straps|adherends|(?:start\w*|begin\w*|tr(?:y|ies|ying)|tend\w*|going|likely|about|able|allowed|is|are)\s+to)\s+shear\b(?!\s+(?:the|it|a|an|this|that|them|its)\b|[\s-]+(?:loads?|loading|forces?|flows?|webs?|capacity)\b|\s+(?:of|is|=)\b|\s*\d)"
                        r"|\b(?:it|and|joint|lap|sheet|plate|part|strap|adherend|specimen|coupon)\s+shears\b(?!\s+(?:the|it|a|an|this|that|them|its)\b)"
                        r"|\b(?:from|without|against|stop\w*|prevent\w*|avoid\w*|keep\w*|start\w*|begin\w*)\s+(?:[a-z-]+\s+){0,3}shearing\b(?!\s+(?:loads?|forces?|flows?)\b)", re.I)
_PLAIN = r"(?:(?:in-?\s?plane\s+)?shear(?:ed|ing)?(?:[\s-]+(?:loads?|loading|flows?|forces?))?|N\s?_?xy|rack(?:ing|ed)(?:\s+loads?)?)"
# a shear that is denied is none however the sentence goes on ("in it", "runs through it"), unless a number or a word of an exception follows ("no shear beyond 95 N/mm")
_STANDS = (r"(?!\s*(?:loads?|loading|flows?|forces?)\b)(?:\s+(?:in|on|across|through)\s+(?:the\s+|its\s+|their\s+)?(?:own\s+)?(?:plane|joint|lap|sheets?|plates?|panels?|skins?)(?:\s+of\s+the\s+\w+)?)?(?!\w)(?!\s*(?:(?:of|is|=|at|:)\s*)?(?:about\s+|up\s+to\s+)?\d)"
           r"(?![^.,;:!?()]*\b(?:except|beyond|above|other|apart|aside|save|more|larger|greater|higher|bigger|over\s+(?:the\s+|a\s+)?\d|until|unless|but\s+for)\b)(?!\s+(?:but\s+)?(?:a|an|of)\s+(?:in-?plane\s+)?shear)(?!\s+but\s+(?:the\s+)?\d)")
_DENIES = (r"(?!n['’]t\s+shear\b(?!\s+(?:loads?|forces?|flows?)))(?!(?:not|never|n['’]t)\s+shear\s+(?:before|at|under|until|when|if|by|with|off|through|apart|loose|away|first|over|past|out|the|its|it|them)\b)(?:\b(?:no|not|never|without|zero|nor|neither|rather\s+than|instead\s+of)|n['’]t)\s+(?:(?:any|the|a|an|being|be|been|to|under|in|by|with|of|see|sees|seeing|carr(?:y|ies|ying)|take|takes|taking|feel|feels|get|gets|have|having|include|includes|involve|involves|count|loaded|put|working|acting|subject(?:ed)?|bending|peel|twist\w*|torsion|or|nor|and)\s+){0,4}?")
_NO_SHEAR = re.compile(rf"{_DENIES}{_PLAIN}{_STANDS}|(?<!not )(?<!n['’]t )(?<!never )(?<!cannot )(?<!not to )(?<!nor )\b(?:ignor|neglect|disregard)(?:e|es|ing)?\s+(?:any\s+|the\s+|all\s+)?{_PLAIN}{_STANDS}|\b{_PLAIN}\s+(?:(?:is|=)\s*(?:zero|nil|none|absent|0(?![.,]?\d))|(?:is|can\s+be|may\s+be)\s+(?:no|not\s+an?|ignored|neglected|negligible|left\s+out)\b)", re.I)
# a word of a direction that is not the load's: how a load is spread over the width, a value of a ply across its fibres, and a twist that is not there
_NOT_ITS_DIRECTION = re.compile(r"\b(?:uniform|constant|even|equal|spread|distributed|shared|smeared)(?:ly)?(?:\s+[a-z]+){0,2}\s+across\s+(?:the\s+|its\s+)?(?:joint|lap|width|bond)\b|^\s*(?:of\s+load\s+)?across\s+(?:the\s+|its\s+)?width\b|\d\s*[A-Za-z/]+\s+across\s+(?:the\s+|its\s+)?width\b"
                                rf"|\btransverse(?:ly)?\s+(?:isotropic|(?:(?:tensile|compressive|elastic|young['’]?s)\s+)?(?:modul(?:us|i)|strengths?|stiffness|plies|ply|cracks?|cracking|direction|value))\b|\d\s*{_STRESS}\s+(?:in\s+the\s+)?transverse(?:ly)?\b"
                                r"|\b(?:no|not|never|without(?:\s+any)?|n['’]t)\s+(?:twist\w*|torsion\w*|torque\w*|sideways|lateral|transverse)\b", re.I)
# a pull that is a value of the material, or that is said not to be there
_PULL = r"(?:pull\w*|push\w*|tensi(?:on|le)|compressi\w+|axial(?:ly)?|N\s?_?xx?\b(?!y))"
_NO_PULL = re.compile(rf"\b(?:tensile|compressive|tension|compression)\s+(?:strengths?|modul(?:us|i)|allowables?|stress(?:es)?|failures?|tests?)\b|(?<!\d)(?<!\d[.,])\d[\d.,]*+\s*{_STRESS}\s+(?:in\s+)?(?:tension|compression)\b|\b(?:fail|break|yield)\w*\s+in\s+(?:tension|compression)\b|\b(?:strengths?|modul(?:us|i)|stiffness|allowables?)\s+(?:in\s+(?:tension|compression)|along\s+(?:the\s+)?\w+)\b"
                      rf"|\b(?:no|not|nothing|nobody|never|without(?:\s+any)?|zero|nor|rather\s+than|instead\s+of)\s+(?!only|just)(?:(?:in|an?|any|being|under|along)\s+)?{_PULL}(?:\s+(?:loads?|forces?))?|n['’]t\s+(?:being\s+)?{_PULL}|\b{_PULL}(?:\s+loads?)?\s*(?:(?:is|=|:)\s*)?(?:none|nil|zero|absent|0(?![.,]?\d))\b", re.I)
# a load in the plane of the sheets, and nothing else
_IN_PLANE = re.compile(rf"\bin[\s-]?plane\s+(?:shear(?:ing|ed)?|loads?\s+in\s+shear)\b|\bshear(?:s|ed|ing)?\b(?:\s+(?:loads?|forces?))?(?:\s+of\s+\d[\d.,]*\s*[A-Za-z/]+)?\s+(?:it\s+|them\s+|{_THE}{_PANEL}\s+)?in\s+(?:the\s+|its\s+|their\s+)(?:own\s+)?plane\b|\bshear(?:ing)?[\s-]+flows?\b"
                       rf"|\bshear\s+(?:web|panel)s?(?:['’]s)?\s+flows?\b|\bN\s?_?xy\b|\brack(?:s|ed|ing)\b|\b{_PANEL}\s+racks?\b", re.I)
_SHEAR = re.compile(r"\bshear\w*\b", re.I)
# a shear said of a panel: of the panel itself, not of a strap or a joint named after it, and with no word that it is handed on, which a pulled lap does by its bond
_ITSELF = r"(?=['’]s?\s|\s+(?:is|are|was|were|gets?|being|has|have|sees?|carries|carry|takes?|feels?|must|shears?|sheared|in|under|at|with|by)\b|\s*[,.]|\s*$)"
_OF_A_PANEL = re.compile(rf"^\s*{_THE}(?:[a-z-]+\s+){{0,2}}(?:{_PANEL}\s+of\s+{_THE})?{_PANEL}{_ITSELF}", re.I)
_IN_A_PANEL = re.compile(rf"(?:\s+(?:loads?|forces?))?(?:\s+of\s+\d[\d.,]*\s*[A-Za-z/]+)?\s+(?:of|in)\s+{_THE}(?:[a-z]+\s+)?{_PANEL}{_ITSELF}", re.I)
_HANDED_ON = re.compile(r"(?<!has\s)(?<!have\s)\bto\b|\b(?:into|onto|off|apart|loose|between|over|through|across|from|other|another|away|out|giv\w+|hand\w*|pass\w*|transfer\w*|transmit\w*|shed\w*|spread\w*|straps?|doublers?|flanges?|stringers?|laps?|joints?|splices?|patch\w*|glued|bonded)\b", re.I)
_SHEET_TO_SHEET = re.compile(r"\b(?:in)?to\s+(?:the\s+)?(?:other|next|second|first|upper|lower|outer|inner)\b|\b(?:in)?to\s+(?:the\s+|its\s+)?(?:sheets?|plates?|straps?|strips?|adherends?|parts?|tabs?|patch\w*)\b|\bbetween\s+(?:the\s+)?(?:two\s+|both\s+)?(?:sheets?|plates?|straps?|strips?|adherends?|parts?|them)\b", re.I)  # what a pulled lap does by its bond
# the glue a shear goes through, told at once ("the paste shears", "shear in the bond", "by shear alone"), or somewhere in its clause
_TIED = re.compile(rf"\b{_GLUE}\s+(?:\w+\s+){{0,2}}(?P<a>shear\w*)|\b{_GLUE}\s+(?:(?!in-?plane\b)[a-z-]+\s+){{1,6}}(?:in|by|through)\s+(?P<b>shear)\b|\b(?P<c>shear)\w*(?:\s+(?:flows?|forces?|loads?))?(?:\s+of\s+\d[\d.,]*\s*[A-Za-z/]+)?\s+(?:of|in|on|through|along|over|across)\s+{_THE}(?:[a-z]+\s+)?(?:{_GLUE}|overlap)\b"
                   rf"|(?:^|\b(?:carr|transfer|transmit|pass|tak|held|hand)\w*(?:\s+[a-z0-9./-]+){{0,8}})\s*\b(?:by|through|via)\s+(?P<d>shear)\b|\bshear(?:s|ed|ing)\s+(?:the\s+|its\s+)?(?:[a-z]+\s+)?{_GLUE}\b", re.I)
_A_GLUE = re.compile(rf"\b{_GLUE}\b", re.I)
# a bond that is the thing to be sized, or a thickness of adhesive that the lap has, is no part a shear is said of
_NO_PART = re.compile(rf"\bbond(?:ed|ing)?\s+(?:lengths?|overlaps?|sizes?|widths?|joints?|laps?)\b|\bhow\s+(?:long|wide|big|large)\s+(?:a\s+|an\s+)?(?:[a-z]+\s+){{0,3}}?bonds?\b|\b(?:what|which)\s+(?:(?:length|size|width)\s+of\s+)?{_THE}bonds?\b|\d\s*(?:mm|in|mils?|µm|um|inch(?:es)?)\s+(?:thick\s+)?(?:of\s+)?{_THE}(?:[a-z]+\s+){{0,2}}{_GLUE}\b", re.I)
_ALONG = re.compile(r"\bpull\w*|\bpush\w*|\btensi(?:on|le)\b|\bcompressi\w+|\bcompress\w*|\bsqueez\w+|\bstretch\w*|\baxial(?:ly)?\b|\blengthwise\b|\blongitudinal(?:ly)?\b|\btug\w*|\bdrag(?:s|ged|ging)?\b|\bhaul\w*|\bN\s?_?xx?\b(?!y)|\balong\s+(?:the\s+|its\s+)?(?:joint|lap|length|plates?|sheets?|overlap|bond|axis|it)\b"
                    r"|\bloads?\s+along\b|\bend\s+loads?\b", re.I)
_NEITHER = re.compile(r"\b(?:along|parallel\s+to)\s+(?:the\s+|its\s+)?(?:seam|bond\s*-?line|edge)s?\b|\bsideways\b|\bsidelong\b|\blateral(?:ly)?\b|\btransverse(?:ly)?\b|\bcrosswise\b|\bacross\s+(?:the\s+|its\s+)?(?:joint|lap|width|bond)\b|\btorsion\w*|\btorque\w*|\btwist\w*", re.I)
_A_LOAD_FOLLOWS = re.compile(rf"\s*(?:{_LOADS}\s*)?(?:(?:of|is|=|:|by)\s*(?:about\s+|up\s+to\s+)?(?:$|\d)|\d)(?![\d.,]*\s*{_STRESS})", re.I)
_BOUNDARY = re.compile(r"[;:()\n!?]|\.(?!\d)")
_CLAUSE = re.compile(r"[;:()\n!?,]|\.(?!\d)|\b(?:and|but|so|which|while|when|as|because|if|before|until|after|where)\b", re.I)
_NEXT = re.compile(r"[;:()\n!?,]|\.(?!\d)|\s(?:and|but|while|with|plus|beside|besides|on\s+top|together|as\s+well|when|where|if)\b", re.I)
# a pull and a shear named as two things in one breath
_TOGETHER = re.compile(r"\b(?:both(?!\s+(?:of\s+)?(?:the\s+|its\s+)?(?:sheets|skins|plates|straps|strips|parts|adherends|panels|ends|sides|metals|materials)\b)|also|too|as\s+well|besides?|together|at\s+once|at\s+the\s+same\s+time|simultaneous\w*|on\s+top|plus|combin\w+|half|twice|another|more)\b", re.I)
_PAIRED = re.compile(r"(?:\s|,|/|&|\band\b|\bplus\b|\bin\b|\bof\b|\ba\b|\ban\b|\bor\b|\bthen\b)+", re.I)
_PAIRED_OF = re.compile(r"\s*(?:(?:loads?|forces?|flows?)\s*)?(?:,\s*)?(?:and|plus|&|as\s+well\s+as)\s+(?:also\s+)?(?:(?:in|of|by|under|for|as)\s+)?(?:(?:the|its|an?)\s+)?(?:[a-z-]+\s+)?|\s*(?:(?:loads?)\s*)?(?:,|and|,\s*and)\s*(?:the\s+|an)?(?:other|one|second|next)\s+(?:is\s+)?(?:in\s+)?(?:an?\s+|the\s+)?", re.I)
_PAIR_FOLLOWS = re.compile(r"\s*(?:,\s*)?(?:and|plus|with|as\s+well\s+as|&)\s+(?:also\s+)?(?:(?:in|of|by|under|as|for)\s+)?(?:the\s+)?(?:in-?plane\s+)?(?:shear|tension|compression|pull)\b(?![^,.;:?!]*\d)", re.I)
_PULLS = re.compile(r"\b(?:pull|push|tensi|compress|squeez|stretch|axial|tug|drag|haul|end\s+load|N\s?_?x)", re.I)  # a word of a pull itself, not of its direction alone
_TWISTS = re.compile(r"tor(?:sion|que)|twist|along|parallel", re.I)  # words that a shear flow may be told with
# a load said to come beside what is carried already: tied to the number, or somewhere in its clause
_SECOND_LEADS = re.compile(r"\b(?:another|additional|extra|further|a\s+second|the\s+second)\b(?:\s+[a-z-]+){0,3}\s*$", re.I)
_SECOND_FOLLOWS = re.compile(r"^\s*(?:of\s+[a-z-]+\s+)?(?:more|extra|further|besides|in\s+addition|on\s+top|additional(?:ly)?|beyond\s+(?:that|it|this))\b", re.I)
_BESIDE = re.compile(r"\b(?:another|additional\w*|extra|further|more|second|besides?|in\s+addition|on\s+top|as\s+well|also|too|both|other)\b", re.I)

_BOTH_OF = re.compile(r"\bboth(?:\s+(?:loads?|of\s+them))?\s*[?]", re.I)


# a second load told by its size alone: "a pull of 95 N/mm and an equal shear", "the shear has the same value", "as is the shear"
_AS_LARGE = re.compile(r"(?<!half )(?<!twice )(?<!times )(?<!third )(?<!quarter )\b(?:equal|same|identical|as\s+much|just\s+as\s+much|as\s+large|as\s+big|matching)\s+(?:(?:an?|in|of|for|by|as|the|amount|size|magnitude|value)\s+){0,3}$|\b(?:equals?|matches)\s+(?:the\s+|its\s+)?$|\b(?:as|so)\s+(?:is|does|has)\s+(?:(?:the|its|an?)\s+)?(?:[a-z-]+\s+)?$", re.I)
_IS_AS_LARGE = re.compile(r"\s*(?:(?:loads?|forces?|flows?)\s*)?(?:is|has|equals|matches|comes\s+to|amounts\s+to|reaches)\s+(?:(?:also|just|of|an?|the)\s+)*(?:equal|same|identical|as\s+(?:large|big|high|much|great)|likewise|no\s+less|it\b|that\b|(?:the\s+|its\s+)?(?:\d[\d.,]*\s*[A-Za-z/]+\s+)?(?:pull|tension|compression|push|axial|end\s+load)\b)|\s*(?:(?:loads?|forces?|flows?)\s*)?(?:just\s+)?as\s+(?:large|big|high|great|strong)\s+as\b|\s*(?:(?:loads?|forces?|flows?)\s*)?(?:of|with)\s+(?:that|this|the\s+same|equal|like|the)\s+(?:size|amount|magnitude|value|order)\b|\s*(?:(?:loads?|forces?|flows?)\s*)?(?:,\s*)?(?:too|also|as\s+well|likewise)\s*(?:$|[.;:?!])", re.I)


# a load across the thickness, told at the number itself
_THROUGH = r"(?:transverse|out[\s-]+of[\s-]+plane|through[\s-]+(?:the[\s-]+)?thickness)\s+shear(?:\s+(?:loads?|forces?))?"
_THROUGH_FOLLOWS, _THROUGH_LEADS = re.compile(rf"\s*\(?(?:of\s+|in\s+)?{_THROUGH}\b", re.I), re.compile(rf"\b{_THROUGH}\s*(?:(?:of|is|=|:)\s*)?(?:about\s+)?$", re.I)


class Doubt(NamedTuple):
    """Why the plan does not stand, and what is asked of the engineer (None where it is refused and nothing is open)."""

    reason: str
    question: str | None


class Said(NamedTuple):
    """One word of a load's kind: where it stands and which."""

    start: int
    stop: int
    kind: str


def _blank(pattern: re.Pattern[str], text: str) -> str:
    return pattern.sub(lambda m: " " * len(m[0]), text)


def _clause(text: str, start: int, stop: int) -> tuple[int, int]:
    """Where the clause round a word begins and ends."""
    return last_end(_CLAUSE, text, start), next_start(_CLAUSE, text, stop)


def _read(text: str) -> list[Said]:
    """Every word of a load's kind in a text, in its order. A shear is one in the plane where its words are plain, none where it is the glue's or the way the joint gives way, and open else."""
    whole, text = text, _blank(_NO_SHEAR, _blank(_A_THING, _blank(_A_VALUE, text)))
    found, taken = [], []
    for m in _IN_PLANE.finditer(text):
        flow = re.search(r"flow", m[0], re.I) and not re.search(r"plane", m[0], re.I)
        tied = any(t.start() < m.end() and m.start() < t.end() for t in _TIED.finditer(text)) or bool(re.match(rf"\s*(?:of\s+\d[\d.,]*\s*[A-Za-z/]+\s+)?(?:of|in|on|through|along)\s+{_THE}{_GLUE}\b", text[m.end():], re.I))
        numbered = _A_LOAD_FOLLOWS.match(text, m.end()) or re.search(r"\d\s*[A-Za-z/]+\s*(?:of\s+|in\s+|as\s+)?$", text[:m.start()])
        taken.append(m.span())
        opens, closes = _clause(text, *m.span())
        panel = re.search(rf"\b{_PANEL}\b", text[opens:closes], re.I)
        if tied and not numbered and not panel:
            found.append(Said(*m.span(), GLUE))  # "the shear flow in the adhesive peaks at the ends"
            continue
        found.append(Said(*m.span(), OPEN if flow and (_part_in(whole[opens:closes]) and not panel or _SHEET_TO_SHEET.search(text, m.end(), closes)) else SHEAR))
    rest = "".join(" " if any(a <= i < b for a, b in taken) else c for i, c in enumerate(text))
    found += [Said(*m.span(), GLUE) for m in _GIVES_WAY.finditer(rest)]
    rest = _blank(_GIVES_WAY, rest)
    tied = [(m.start(), m.end(), m["d"] is None) for m in _TIED.finditer(rest)]
    for m in _SHEAR.finditer(rest):
        opens, closes = _clause(rest, *m.span())
        clause = rest[opens:closes]
        panel = re.search(rf"\b{_PANEL}\b", clause, re.I)
        at_once = [sure for a, b, sure in tied if a <= m.start() and m.end() <= b]
        if at_once or _part_in(whole[opens:closes]):
            found.append(Said(*m.span(), OPEN if panel and not any(at_once) else GLUE))
            continue
        whole_part = not re.search(r"\b(?:and|or|between[^,.;:]*)\s*$", rest[:opens], re.I)  # not the second of two parts: "the glue between skin and rib"
        of_it = (_OF_A_PANEL.search(clause) and whole_part or _IN_A_PANEL.match(rest, m.end())) and not _HANDED_ON.search(clause) and not re.match(r"\s+(?:web|panel)s?\b", rest[m.end():], re.I)
        found.append(Said(*m.span(), SHEAR if of_it and not (m[0].lower() == "shears" and re.match(r"\s+at\b", rest[m.end():], re.I)) else OPEN))  # "the skin shears at 95 N/mm" may be how it gives way
    aimed = _blank(_NOT_ITS_DIRECTION, _blank(_NO_PULL, whole))
    found += [Said(*m.span(), kind) for kind, of in ((ALONG, _ALONG), (OTHER, _NEITHER)) for m in of.finditer(_blank(_A_VALUE, aimed) if of is _NEITHER else aimed)]
    return sorted(found)


@lru_cache(maxsize=256)
def _without_parts(clause: str) -> str:
    return _blank(_NO_PART, clause)


def _part_in(clause: str) -> bool:
    """Whether a clause names the glue or the bond as a part, not as the thing to be sized or a thickness of the lap."""
    return found_in(_A_GLUE, _without_parts(clause)) is not None


def _is_load(place: Written) -> bool:
    return place.quantity in ("line", "force")


def _reach(sentence: str, place: Written, written: list[Written]) -> tuple[int, int]:
    """The part of its sentence a load has to itself: up to the loads written before and after it. "Shear flow: 95 N/mm" is one sentence."""
    opens = max((m.end() for m in _BOUNDARY.finditer(sentence, 0, place.start) if m[0] != ":" or sentence[m.end():place.start].strip()), default=0)
    closes = next_start(_BOUNDARY, sentence, place.stop)
    others = [p for p in written if p is not place and _is_load(p)]
    return max([opens, *(p.stop for p in others if p.stop <= place.start)]), min([closes, *(p.start for p in others if p.start >= place.stop)])


def _near(sentence: str, place: Written, written: list[Written], said: list[Said]) -> list[Said]:
    """The words that give one load its kind at once: those that follow it ("130 N/mm of shear") and those that lead to it ("a pull of 130 N/mm")."""
    opens, closes = _reach(sentence, place, written)
    after, end = sentence[place.stop:closes], place.stop
    if re.match(rf"\s*(?:,\s*)?(?:{_LOADS}\s+)?(?:of|in|as|for|along|is|pull|push|stretch|squeez|tug|from|shear|tension|compression|N\s?_?x|in-?plane|axial|sideways|lateral)", after, re.I):
        end += m.start() if (m := _NEXT.search(after)) else len(after)
        if m := _PAIR_FOLLOWS.match(sentence, end, closes):  # "95 N/mm in tension and in shear" is one number for two loads
            end = m.end()
    if m := re.match(r"\s*\([^()]{1,40}\)", sentence[place.stop:]):  # "95 N/mm (in-plane shear)"
        end = place.stop + m.end()
    if re.match(r"\s*(?:for\s+)?(?:each|apiece)\b", after):  # "a pull and a shear of 95 N/mm each"
        return [one for one in said if opens <= one.start < closes]
    if m := re.match(r"\s*(?:,\s*)?(?:when|if)\s+(?:it\s+is\s+|being\s+)?(?=pull|push|shear|stretch|compress|squeez)(?![^.,;:?!]*\d)", after, re.I):  # "95 N/mm when sheared"
        end = place.stop + (n.start() if (n := _NEXT.search(after, m.end())) else len(after))
    elif re.match(r"\s*,\s*[a-z-]+(?:\s+(?:loads?|flows?))?\s*(?:(?:is|=|:)\s*)?(?:none|nil|zero|no\b|\d)", after, re.I):  # "shear 95 N/mm, compression none": the next load's word
        end = place.stop
    leads = [(opens + m.end(), m[0].strip().lower()) for m in re.finditer(r"[,]|\s(?:and|but|while|with|plus|beside|besides)(?=\s)", sentence[opens:place.start])]
    if leads and leads[-1][1] == "," and any(re.fullmatch(r"\s*(?:(?:loads?|forces?|flows?)\s*)?,\s*", sentence[one.stop:place.start]) for one in said if one.stop <= place.start) and (len(leads) > 1 or not any(p.stop == opens for p in written)):
        leads.pop()  # "shear, 95 N/mm, and tension, 95 N/mm"
    follow = [one for one in said if place.stop <= one.start < end]
    if leads and leads[-1][1] == "with" and not follow and not any(leads[-1][0] <= one.start < place.start for one in said):
        leads.pop()  # "pulled with 130 N/mm"
    return [one for one in said if (leads[-1][0] if leads else opens) <= one.start < place.start] + follow


def _kind_at(sentence: str, place: Written, written: list[Written], said: list[Said]) -> set[str]:
    """The kinds the words round one load give it: those near it, and else the rest of its sentence that is no other load's. An open shear in a sentence that says the lap is
    pulled is that pull, unless the two are named as two."""
    if re.match(r"\s*\)", sentence[place.stop:]) and (m := re.search(r"\s*(?:(?:loads?|forces?|flows?)\s*)?\(\s*$", sentence[:place.start], re.I)) and (named := [one.kind for one in said if m.start() <= one.stop <= m.end()]):
        return {named[-1]}  # "tension (95 N/mm) and shear (95 N/mm)"
    opens, closes = _reach(sentence, place, written)
    theirs = [one for p in written if p is not place and _is_load(p) for one in _near(sentence, p, written, said)]
    near = _near(sentence, place, written, said)
    near = [one for one in near if not (one.start < place.start and one in theirs)] or near  # "95 N/mm of shear flow on top of 45 N/mm of end load"
    every = [one for one in said if opens <= one.start < closes and (one in near or one not in theirs)]
    near = [one for one in near if one.kind != GLUE] or [one for one in every if one.kind != GLUE] or near or every
    kinds = {one.kind for one in near}
    if len(kinds & {ALONG, OPEN, SHEAR}) == 1 and any(_paired(sentence[opens:closes], list(pair), opens) and re.search(r"\b(?:and|plus|as\s+well\s+as)\b|&", sentence[pair[0].stop:pair[1].start], re.I) and (pair[0] in near) != (pair[1] in near) for pair in zip(every, every[1:], strict=False)):
        return {ALONG, SHEAR}  # "shear and tension are 95 N/mm"
    if OPEN in kinds and any(one.kind == ALONG for one in every):
        pulled = any(one.kind == ALONG and _PULLS.match(sentence, one.start) for one in every)
        if pulled and _paired(sentence[opens:closes], every, opens):
            return {ALONG, SHEAR}
        if re.match(r"\s*(?:for\s+)?(?:each|apiece)\b", sentence[place.stop:], re.I):
            return {ALONG, SHEAR}
        return {ALONG} if pulled and not _TOGETHER.search(sentence[opens:closes]) else {ALONG, OPEN}
    if SHEAR in kinds and all(_TWISTS.match(sentence, one.start) for one in near if one.kind == OTHER):
        kinds.discard(OTHER)  # a shear flow that a torque gives is a shear flow
    if SHEAR in kinds and not any(one.kind == ALONG and _PULLS.match(sentence, one.start) for one in near):
        kinds.discard(ALONG)  # and so is one that runs along the joint
    return kinds


def _paired(text: str, said: list[Said], at: int) -> bool:
    """Whether a sentence names a pull and a shear as two loads in one breath: "in tension and in shear", "pulled, and sheared"."""
    return any({a.kind, b.kind} in ({ALONG, OPEN}, {ALONG, SHEAR}) and (_PAIRED_OF.fullmatch(text[a.stop - at:b.start - at]) or _PAIRED.fullmatch(text[a.stop - at:b.start - at])) and re.search(r"and|plus|&|/|,|or|then", text[a.stop - at:b.start - at], re.I) for a, b in zip(said, said[1:], strict=False))


# from a shear said of the bond to a pull said of the same bond, word by word: a word that joins the two, a word that adds a load, the bond itself, the whole joint, and the words that name no part. Read as a
# list of words and not by one pattern, so that the time to read it grows with its length and no faster.
_WORDS = re.compile(rf"\b(?:(?P<pull>{_PULL}|stretch\w*)|(?P<adds>also|too|plus|besides?|moreover|additionally|in\s+addition(?:\s+to\s+(?:that|this|it))?|on\s+top(?:\s+of\s+(?:that|this|it))?|as\s+well(?:\s+as)?)|(?P<cause>because|so|since|that\s+is)|(?P<bond>{_GLUE})|(?P<part>joints?|laps?|splices?|sheets?|plates?|panels?|skins?|str(?:ap|ip)s?|adherends?|parts?|laminates?)|(?P<it>it)|(?P<join>and|then)|(?P<and_with>with)"
                    r"|(?P<plain>there|from|must|has|have|to|is|are|can|should|by|in|on|of|under|for|at|an?|the|its|this|up|equal|same|another|further|more|second|end|applied|tak(?:es?|ing)|carr(?:y|ies|ying)|holds?|holding|sees?|seeing|resists?|pass(?:es)?|bears?|gets?|feels?|loads?|forces?|along|together))\b|(?P<other>[^\W_]+)|(?P<equals>=)", re.I)
_SHEARED = re.compile(r"shear(?:ed|ing)?|loads?|forces?|flows?|along|together|combined")
_LISTED = re.compile(r"\s*(?:of\s+|in\s+)?(?:in-?plane\s+)?shear(?:\s+(?:loads?|flows?|forces?))?\s*,\s*", re.I)  # "95 N/mm of shear, 95 N/mm of tension"
_IT_IS_THE = re.compile(r"\b(?:it|this|that)\s+(?:is|equals)\s+the\b", re.I)
_ADDED_AFTER = re.compile(r"[^.,;:?!]*?\b(?:too|also|as\s+well|besides)\b", re.I)
_IT_IS = re.compile(r"\b(?:it|which)\s+(?:is|comes\s+to|reaches|amounts\s+to)\s+(?:about\s+|up\s+to\s+)?$", re.I)


def _of_the_bond_too(between: str, after: str) -> bool:
    """Whether a pull is said of the same bond as the shear before it: "the bond carries 95 N/mm of shear and 95 N/mm of tension". A pull said of the lap, the joint or the sheets is
    the one that shears the bond, and so the same load, unless a word adds it ("the lap is also pulled with 95 N/mm", "... too"), whose words may also stand `after` its number."""
    clauses = re.split(r"[.;:?!]", between)
    if len(clauses) > 2 or _LISTED.fullmatch(between):
        return len(clauses) == 1
    words = [(m.lastgroup, m[0].lower()) for m in _WORDS.finditer(clauses[-1])]
    kinds = [kind for kind, _ in words]
    if "cause" in kinds or _IT_IS_THE.search(clauses[-1]):  # "and it is the pull of 95 N/mm"
        return False
    adds = "adds" in kinds or bool(_ADDED_AFTER.match(after))
    if len(clauses) == 1:  # one sentence: what follows the last word that joins the two
        joins = [n for n, (kind, _) in enumerate(words) if kind in ("join", "adds") or kind == "and_with" and (not n or _SHEARED.fullmatch(words[n - 1][1]))]
        if not joins:
            return False
        kinds = kinds[joins[-1] + 1:]
    elif not adds and (not {"it", "bond"} & set(kinds) or "it" in kinds and "bond" not in kinds and any(kind == "pull" and word.endswith("ed") for kind, word in words)):
        return False  # "The pull is 95 N/mm", and "It is pulled with 95 N/mm", which is said of the lap
    return "other" not in kinds and (adds or "part" not in kinds)


class Mention(NamedTuple):
    """One place where a sentence writes a load: the kinds its words give it, whether they give it as the glue's own shear, whether it is in a question, whether it is said to come beside another ("tied" to the number, or "near" it), whether it is named as two loads in one breath, and whether it
    is a load of no kind of its own, not one named before ("the 95 N/mm") or asked after: "it carries 95 N/mm and a shear of 95 N/mm", and whether the words at the number itself say a shear and no pull."""

    kinds: set[str]
    glue: bool
    asked: bool
    beside: str
    paired: bool
    loose: bool
    opened: bool = False


def _written_as(entry: dict[str, Any], sentence: str, said: list[Said]) -> list[Mention]:
    """Every place the sentence writes a load."""
    written, out, last = written_in(sentence), [], 0
    for place in written:
        if not isinstance(entry.get("value"), int | float) or abs(place.bare - abs(entry["value"])) > 1e-9 * max(1.0, abs(entry["value"])) or not (_is_load(place) or place.quantity == ""):
            continue
        end = _BOUNDARY.search(sentence, place.stop)
        opens, closes = last_end(_BOUNDARY, sentence, place.start), end.start() if end else len(sentence)
        tied = _SECOND_LEADS.search(sentence[opens:place.start]) or _SECOND_FOLLOWS.search(sentence[place.stop:closes])
        kinds = _kind_at(sentence, place, written, said)
        near = _BESIDE.search(sentence[opens:closes]) or _BOTH_OF.search(sentence)
        if not kinds and (_THROUGH_FOLLOWS.match(sentence, place.stop) or ends_at(_THROUGH_LEADS, sentence, place.start)):
            kinds = {OTHER}
        if not kinds and ends_at(_IT_IS, sentence, place.start) and (named := [one for one in said if one.stop <= place.start]):
            kinds = {named[-1].kind}  # "the shear cannot be ignored; it is 95 N/mm"
        if out and out[-1].glue and kinds == {ALONG} and _of_the_bond_too(sentence[last:place.start], sentence[place.stop:place.stop + 60]):
            out[-1] = out[-1]._replace(kinds={OPEN}, glue=False)
        last = place.stop
        reach = _reach(sentence, place, written)
        ours = [one for one in said if reach[0] <= one.start < reach[1]]
        paired = kinds >= {ALONG, SHEAR} and (_paired(sentence[slice(*reach)], ours, reach[0]) or bool(re.match(r"\s*(?:for\s+)?(?:each|apiece)\b", sentence[place.stop:], re.I)))
        named_before = re.search(r"\b(?:the|that|this|these|those|same|its)\s*$", sentence[:place.start], re.I)
        asked = bool(end and sentence[end.start()] == "?")
        out.append(Mention(kinds - {GLUE}, kinds == {GLUE}, asked, "tied" if tied else "near" if near else "", paired, not kinds and not tied and not named_before and bool(near or not asked), {one.kind for one in _near(sentence, place, written, said)} & {ALONG, OPEN, SHEAR} == {OPEN}))
        if kinds == {ALONG} and any(one.kind in (OPEN, SHEAR) and (ends_at(_AS_LARGE, sentence, one.start) or _IS_AS_LARGE.match(sentence, one.stop)) for one in said):
            out.append(Mention({OPEN}, False, False, "near", False, False))  # the same number again, in a word
    return out


def _as_both(each: list[Mention]) -> bool:
    """Whether the same number is written once as a load along the joint and once as a shear in its plane."""
    kinds = [one.kinds for one in each]
    return {ALONG} in kinds and {SHEAR} in kinds


def _twice(each: list[Mention]) -> bool:
    """Whether the same number is written once as a pull, or as a load of no kind beside it, and once as a shear or across the joint: one load said twice, or two at once."""
    sheared = [one for one in each if one.kinds and (ALONG not in one.kinds or one.opened)]
    return bool(sheared) and any((ALONG in one.kinds and not one.opened) or one.loose for one in each)


def _unsure(each: list[Mention]) -> bool:
    """Whether one number has words of a pull and of a shear about it, and none that say it is two loads."""
    return _twice(each) or any(ALONG in one.kinds and one.kinds & {OPEN, SHEAR} for one in each)


def _number(entry: dict[str, Any]) -> str:
    return f'{entry["value"]:g} {entry.get("unit") or ""}'.strip()


def _question(entry: dict[str, Any], each: list[Mention] | None = None) -> str:
    if each and _twice(each):
        return f'Is the {_number(entry)} said twice one load along the joint or a shear load in its plane, or are they two loads at once? Answer "along", "shear" or "both".'
    return f'Is the {_number(entry)} asked of the bond a load along the joint or a shear load in its plane? Answer "along" or "shear".'


def _whole_question(entry: dict[str, Any]) -> str:
    return f'Does the {_number(entry)} asked of the bond come on top of the load it carries already? Answer "it is the whole load", or give the whole load.'


def _answered(entry: dict[str, Any], each: list[Mention]) -> str | None:
    """What the engineer, asked for the kind, answers: a path, "both", "unread" where the text says neither, None where it was not asked."""
    if not (answer := joint_words.answer_text(joint_words.told(_question(entry, each)))):
        return None
    if re.search(r"\bboth\b|(?<!not )(?<!not as )\btwo\b|\bat once\b", answer):
        return "both"
    if _twice(each) and any(ALONG in one.kinds for one in each) and re.fullmatch(r"(?:(?:it|they|that|this)(?:['’]s|\s+is|\s+are)\s+)?(?:all\s+|just\s+|only\s+)*(?:one|the\s+same|a\s+single)(?:\s+and\s+the\s+same)?(?:\s+load)?\W*(?:not\s+two\W*)?", answer):
        return ALONG  # one load, and it is called a pull
    denied = {kind for part in re.findall(r"\b(?:not|no|rather than|instead of)\b[^,.;]*", answer) for kind in _said(part)}
    said = _said(re.sub(r"\b(?:not|no|rather than|instead of)\b[^,.;]*", " ", answer))
    if said == {ALONG, SHEAR} and re.search(r"\band\b|\bplus\b|&|\+", answer):
        return "both"
    said = said or ({ALONG, SHEAR} - denied if denied else set())
    return said.pop() if len(said) == 1 and not said & denied else "unread"


def _said(text: str) -> set[str]:
    """The kinds an answer names: a shear in it is the one asked for, unless it is the glue's own."""
    kinds = {ALONG if one.kind == ALONG else SHEAR for one in _read(text) if one.kind not in (OTHER, GLUE)} | ({ALONG} if re.search(r"\balong\b", text) else set())
    return kinds or ({ALONG} if _SHEAR.search(text) and _part_in(text) else {SHEAR} if _SHEAR.search(text) else set())


def _whole(entry: dict[str, Any]) -> bool:
    """Whether the engineer, asked, says that the load asked of the bond is all of it."""
    answer = joint_words.answer_text(joint_words.told(_whole_question(entry)))
    return bool(re.match(r"no\b", answer) or re.search(r"\b(?:whole|total|all\s+of\s+it|only\s+load|entire)\b", answer)) and not re.search(r"\bnot\s+(?:the\s+)?(?:whole|total|all|entire)\b|\bon\s+top\s+of\b|\byes\b", answer)


def _in_the_plane(table: dict[str, Any], stated: list[dict[str, Any]], said: list[Said]) -> bool:
    """Whether a shear in the joint's plane is about: on the joint or held on it, its moduli alone stated, or spoken of in the message, openly or not."""
    own, held = table.get("applied") or {}, table.get("held") or []
    paths = {str(entry.get("path")) for entry in stated if entry.get("value") != 0}  # a shear stated as zero is none
    moduli = [key for key in ("modulus", "shear_modulus") if any(path.startswith("adherends.") and path.rpartition(".")[2] == key for path in paths) or any(isinstance(side, dict) and key in side for side in (table.get("adherends") or {}).values())]
    return bool(own.get("shear") or any("shear" in key for one in held for key in one) or paths & {"applied.shear", "applied.shear_force"} or any(path.startswith("held.") and "shear" in path for path in paths)
                or moduli == ["shear_modulus"] or any(one.kind in (SHEAR, OPEN) for one in said))


def _one_of(entry: dict[str, Any], each: list[Mention], limits: list[dict[str, Any]], sentence: str, table: dict[str, Any], stated: list[dict[str, Any]], said: list[Said]) -> str | None:
    """The one kind a load asked of the bond is written as, or None where the words leave it open."""
    asked, told = [one for one in each if one.asked], [one for one in each if not one.asked]
    found = set().union(*(one.kinds for one in asked or told))
    if found <= {OPEN} and asked:  # the question says no more than "shear": what the number is called before it counts
        found |= set().union(*(one.kinds for one in told))
    if len(each) > 1 and SHEAR in found and any(one.beside and SHEAR not in one.kinds for one in each):  # "the second load is 95 N/mm" beside a shear of 95
        return None
    if not each:  # a load worked out of others: the message speaks of one kind, or it is asked
        found = {one.kind for one in said} - {OTHER, GLUE}
    if SHEAR in found:
        found.discard(OPEN)  # "the shear" of what is called a shear in the plane elsewhere
    if found == {OPEN} and any(other is not entry and other["path"] in (ALONG, SHEAR) and {ALONG} in [one.kinds for one in _written_as(other, sentence, said)] for other in limits):
        return SHEAR  # asked beside a pull of its own number: the second load
    if not found:
        return None if _in_the_plane(table, stated, said) else ALONG
    return next(iter(found)) if len(found) == 1 and found <= {ALONG, SHEAR} else None


def _on_top(entry: dict[str, Any], kind: str, each: list[Mention], table: dict[str, Any], stated: list[dict[str, Any]], said: list[Said]) -> bool:
    """Whether a load asked of the bond is said to come on top of one of its own kind, which it is not laid out for."""
    path = "applied.shear" if kind == SHEAR else "applied.load"
    already = any(one.get("path") == path and one.get("value") for one in stated) or bool((table.get("applied") or {}).get(path.rpartition(".")[2])) or any(kind in one.kinds for one in each if one.beside != "tied")
    return already and any(one.beside == "tied" or (one.beside and one.asked and kind == SHEAR and len(each) > 1) for one in each)


def settled(limits: list[dict[str, Any]], sentence: str, table: dict[str, Any], stated: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], Doubt | None]:
    """What a bond is held to with each load asked of it under the path of its own kind; or why that can't be told. `table`: the joint as it stood before the message where it
    is not stated anew; `stated`: what the message states of the joint."""
    out, both, said = [], False, _read(sentence)
    for entry in limits:
        if entry["path"] not in (ALONG, SHEAR):
            out.append(entry)
            continue
        each = _written_as(entry, sentence, said)
        answer = _answered(entry, each)
        kind = answer if answer is not None else None if _twice(each) else _one_of(entry, each, limits, sentence, table, stated, said)
        both = both or answer == "both" or (answer is None and _as_both(each)) or any(one.kinds == {other} for one in each for other in (ALONG, SHEAR) if answer in (ALONG, SHEAR) and other != answer)
        if kind not in (ALONG, SHEAR) and not both:
            return limits, Doubt(f"the message does not say whether the {_number(entry)} asked of the bond is a load along the joint or a shear load in its plane, and a bond is held against each apart: ask it", _question(entry, each))
        if not both and _on_top(entry, kind, each, table, stated, said) and not _whole(entry):
            return limits, Doubt(f"the {_number(entry)} asked of the bond is said to come on top of a load it carries already, and a bond laid out for it alone would be too short: ask for the whole load", _whole_question(entry))
        out.append({**entry, "path": kind if kind in (ALONG, SHEAR) else entry["path"]})
    pulled = any(one["path"] == ALONG for one in out) or any(one.get("path") == "applied.load" and one.get("value") for one in stated)
    own = [entry for entry in stated if entry.get("path") in ("applied.load", "applied.shear") and entry.get("value")]
    if len({entry["path"] for entry in own}) == 2:
        return out, Doubt("", None)  # the plan states both, and a bond is not laid out for both at once
    for entry in own:
        each = _written_as(entry, sentence, said)
        answer, here = _answered(entry, each), any(one.get("value") == entry["value"] for one in limits)
        both = both or answer == "both" or _as_both(each) or (answer is None and any(one.paired for one in each)) or (answer in (ALONG, SHEAR) and any(one.kinds == {other} for one in each for other in (ALONG, SHEAR) if other != answer))
        if both:
            continue
        if answer not in (ALONG, SHEAR) and _twice(each):
            return limits, Doubt(f"the message says the {_number(entry)} twice, of a pull and of a shear, and not whether it is one load or two at once: ask it", _question(entry, each))
        kinds = [one.kinds for one in each]
        if entry["path"] == "applied.shear" and each and (answer == ALONG or all(one.glue or one.kinds == {ALONG} for one in each)):
            return limits, Doubt(f"the {_number(entry)} is a pull or the bond's own shear in the message, not a shear in the joint's plane: state it as applied.load", None)
        if entry["path"] == "applied.load" and each and not here and (answer == SHEAR or all(kind == {SHEAR} for kind in kinds)):
            return limits, Doubt(f"the {_number(entry)} is a shear in the joint's plane in the message, not a load along it: state it as applied.shear", None)
        if answer not in (ALONG, SHEAR) and (_unsure(each) or entry["path"] == "applied.shear" and each and not pulled and not any(one["path"] == SHEAR for one in out) and set().union(*kinds) == {OPEN}):
            return limits, Doubt(f"the message does not say whether the {_number(entry)} is a load along the joint or a shear load in its plane, and a bond is laid out for each apart: ask it", _question(entry, each))
        if len(each) > 1 and any(one.beside == "tied" for one in each) and not _whole(entry):
            return limits, Doubt(f"the {_number(entry)} is written twice, once as a load on top of the other, and a bond laid out for it alone would be too short: ask for the whole load", _whole_question(entry))
    return out, Doubt("", None) if both else None
