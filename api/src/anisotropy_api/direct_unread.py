"""The words of a message that nothing here counts (ADR-0248). A number that no solver takes is found by its value; "the rows are staggered" has none. So the list kept here is of what the two
solvers and the steps do count, and not of what they do not: a word outside it, a sentence without a number that says none of the things a setting holds, and a word that turns another round
("not", "only", "every second") are shown in the answer as not used. A way of saying a thing that nobody thought of is then named to the reader, and is never passed over."""

from __future__ import annotations

import re

from .worked_values import unit_of

_SMALL = r"""a|an|the|this|that|these|those|it|its|they|them|their|there|here|we|i|you|our|my|your|us|me|one|ones|each|every|both|all|any|some|either|which|what|who|whose|how|when|where|if|then|so|as|than|and|or|but|
of|in|on|at|to|for|from|by|with|into|through|between|across|along|over|under|per|within|up|onto|among|amongst|around|about|via|against|is|are|was|were|be|been|being|has|have|had|having|do|does|did|will|would|can|could|should|
must|may|might|shall|also|too|together|first|second|third|fourth|last|next|other|another|same|such|just|please|now|again|s|respectively|namely|given|because|since|while|whereas|still|yet|however|therefore|hence|thus|very|much|many|most|least|
let's|that's|it's|i'm|we're|i'd|we'd|what's|i've|we've|they're|there's|whats|yes|ok|okay|thanks|thank|hello|hi|dear|need|needs|needed|want|like|know|think|see|get|gets|got|go|let|us|say|says|said|put|puts|don't""".replace("\n", "")

# what the entries, the steps and the results of the two solvers are called; a line for each thing they count
_COUNTED = r"""plates?|sheets?|skins?|straps?|laminates?|members?|adherends?|bars?|panels?|parts?|pieces?|halves|half|sides?|layers?|cover(?:s|ed|ing)?|cheeks?|strips?|butt|splices?|spliced|lap(?:s|ped|ping)?|joints?|joined|joins?|joining|connect(?:s|ed|ing|ions?)?|assembly|specimen|coupon|
fasten(?:s|ed|ing)?|rows?|lines?|group|pattern|epoxy|overlap(?:s|ped|ping)?|end|ends|edges?|middle|cent(?:re|er)s?|cent(?:red|ered)|inner|outer|upper|lower|top|bottom|left|right|central|main|single|double|
metal|metals|metallic|composite|composites|alumini?um|steel|stainless|titanium|carbon|glass|fibres?|fibers?|cfrp|gfrp|alloy|brass|material|materials|quasi-isotropic|quasi|isotropic|
two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|sixteen|twenty|dozen|quarter|pair|fifth|sixth|held|lugs?|clevis|fork|brackets?|fittings?|doublers?|patch(?:es)?|webs?|flanges?|stringers?|ribs?|spars?|frames?|tongue|faces?|surfaces?|outside|inside|beside|abreast|
thicker|thinner|wider|weaker|stronger|stiffer|longer|shorter|symmetric(?:al)?|identical|aligned|straight|static|axial|uniaxial|in-plane|monotonic|quasi-static|steady|constant|
arranged|placed|consists?|contains?|fabricated|increased?|occurs?|larger|smaller|produces?d?|efficiency|survives?|adhesively|propert(?:y|ies)|equals|perpendicular|parallel|free|causes?|causing|modes?|remain(?:s)?|sees?|arrives?|reach(?:es)?|far|peel|transverse|lamina|fabric|tape|prepreg|resin|matrix|plies|ply|lay-?up|room|temperature|dry|typical|nominal|standard|grade|class|aerospace|aircraft|structural|structure|machined|rolled|thin|rigid|ductile|brittle|linear|linearly|
thick|thickness|thicknesses|wide|width|widths|long|length|lengths|deep|diameters?|diam|dia|size|sizes|sized|radius|spac(?:e|ed|es|ing|ings)|pitch|pitches|apart|distances?|away|centre-to-centre|gauge|dimensions?|direction|
load(?:s|ed|ing)?|forces?|pull(?:s|ed|ing)?|carr(?:y|ies|ied|ying)|tak(?:e|es|en|ing)|hold(?:s|ing)?|transfer(?:s|red|ring)?|transmit(?:s|ted|ting)?|pass(?:es|ed|ing)?|bear(?:s|ing)?|support(?:s|ed)?|resist(?:s|ed|ing)?|withstand(?:s)?|stand(?:s)?|appl(?:y|ies|ied)|act(?:s|ing)?|shar(?:e|es|ed|ing)|split|divided?|spread|equal|equally|evenly|alike|uniformly|total|whole|overall|altogether|units?|
strengths?|strong|stress(?:es|ed)?|strains?|shear(?:s|ed|ing)?|tension|tensile|allowables?|allowed|allow|ultimate|yields?|yielding|elastic|plastic|modul(?:us|i)|young['’]?s?|stiffness|stiff|poisson['’]?s?|ratios?|moduli|rigidity|
fail(?:s|ed|ure|ures|ing)?|break(?:s|ing)?|margins?|safety|factors?|reserve|limits?|limiting|design|service|working|capacity|weakest|critical|govern(?:s|ing)?|largest|smallest|highest|lowest|peak|max|maximum|min|minimum|mean|average|averaged|net|gross|section|area|concentrations?|percent|percentage|change|changes|difference|
number|numbers|count|values?|answers?|results?|questions?|problem|find|finds|calculate|compute|determine|work(?:s|ed|ing)?|give|gives|giving|show|tell|estimate|check|checks|checked|report|state(?:d)?|provide|list|compare|assum(?:e|ed|es|ing)|suppose|consider(?:ed)?|use(?:s|d)?|using|made|make|makes|
planes?|time|times|twice|times|thrice|way|ways|kind|case|safe|safely|enough|sufficient|required?|requires?|requirements?|least|excess|stays?|flat|before|after|until|at|goes?|come(?:s)?|leave(?:s)?|run(?:s)?|sit(?:s)?|lie(?:s)?|onto|call(?:ed)?|name(?:d)?|set|plus|minus|sum|by|full|fully|good|big|large|small|long|high|low""".replace("\n", "")
# the words of one of the two alone: a glued joint that is bolted as well is counted by neither
OF = {"bolted_joint": re.compile(r"bolt(?:s|ed|ing)?|fasteners?|rivet(?:s|ed|ing)?|pin(?:s|ned)?|screw(?:s|ed)?|holes?|shanks?|nuts?|washers?|drilled|reamed|clearance|fill(?:s|ed)?", re.I),
      "bonded_joint": re.compile(r"bond(?:s|ed|ing)?|bondlines?|adhesives?|glu(?:e|es|ed)|film|paste|peel|cured?|steps?|stepped", re.I)}
KNOWN = re.compile(rf"(?:{_SMALL}|{_COUNTED})", re.I)

_WORD = re.compile(r"[^\W\d_](?:[\w'’]|(?<=\w)\.(?=[^\W\d_]\.))*")
_SYMBOL = re.compile(r"(?:[A-Z](?:\w{0,3}|_\w{1,6})|[a-zµνυτσεγ]\w?)$")  # E, Ftu, t, nu
_NAME = re.compile(r"[\w./-]*\d[\w./-]*")  # 7075-T6, M12, 0.2, IM7/8552
_SENTENCE = re.compile(r"(?:[^.;?!\n]|\.(?=[\w])|(?<=\be\.g)\.|(?<=\bi\.e)\.)+[.;?!\n]*")
_BREAK = re.compile(r"[,;:()]|\b(?:and|but|with|while|whereas|which|that|where|because|joined|when|if)\b", re.I)
_NUMBER = re.compile(r"\d|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|twelve|dozen|half|third|quarter)\b", re.I)
_ASKS = re.compile(r"^\W*(?:(?:and|so|then|now|also|please|if\s+so)\s*,?\s+)*(?:what|which|how|find|give|calculate|compute|determine|does|do|did|is|are|will|would|can|could|should|check|tell|show|estimate|work\s+out|i\s+(?:need|want)|we\s+(?:need|want)|let)\b|\?\s*$", re.I)
_LEFT_OUT = re.compile(r"\b(?:neglect(?:s|ed|ing)?|ignor(?:e|es|ed|ing)|disregard(?:s|ed|ing)?|leav(?:e|ing)\s+out)\b[^.;?!,]*", re.I)  # what the message itself leaves out is not counted here either
_TURNS = re.compile(r"\b(?:not|never|no|nor|neither|without|only|except|every\s+(?:second|other|third)|all\s+but|alternat\w+|instead)\b|n['’]t\b", re.I)
_HARMLESS = re.compile(r"\b(?:not\s+(?:known|given|stated|sure)|do(?:es)?\s+not\s+(?:know|fail|break)|do(?:es)?n['’]t\s+(?:know|fail|break)|(?:if|whether)\s+(?:or\s+)?not|no\s+(?:factor|safety)|without\s+(?:fail\w+|break\w+|an?\s+factor|any\s+factor)|not\s+(?:fail|break|exceed))\b", re.I)
_THING = r"(?:joint|splice|lap|connection|plates?|sheets?|straps?|skins?|laminates?|parts?|members?|adherends?|bars?|they|it|both)"
_BOLT = r"(?:bolts?|fasteners?|rivets?|pins?|screws?)"
# what a sentence without a number may say, each held by a setting, by the kind of joint or by what every answer takes: the rest is shown
_SAYS = re.compile(rf"\b(?:single|double)[\s-]+(?:shear|lap|strap|cover)|\b(?:lap|butt|splice|strap|bonded|bolted|riveted|pinned|glued)\s+(?:joint|splice|connection|lap)|\b(?:joined|bonded|bolted|riveted|glued|connected|pinned|lapped|overlap\w*|spliced|fastened)\b|\b(?:shar\w+|carr\w+|takes?|split\w*|divided?|spread|loaded)\b.*\b(?:equal\w*|evenly|alike|uniformly|same|stiffness)\b|\b(?:per|each|every)\s+{_BOLT}\b"
                    rf"|\b{_THING}\b.*\b(?:pulled|(?:in|under)\s+tension|tensile\s+load|pull)\b|\b(?:load|force|pull)\b.*\b(?:through|along|across|tension|tensile|parallel|perpendicular)\b|\b{_THING}\b.*\b(?:metal\w*|composites?|laminates?|alumini?um|steel|titanium|carbon|glass|alike|same|equal|identical|elastic|flat|parallel|perpendicular)\b|\b{_BOLT}\b.*\b(?:in\s+(?:a|one)\s+(?:single\s+)?row|side\s+by\s+side|steel|titanium|alumini?um|alloy|same|alike)\b|\badhesive\b.*\b(?:epoxy|film|paste|elastic|yields?)\b", re.I)
_BOLT_PULLED = re.compile(rf"\b{_BOLT}\b(?!\s+(?:joint|splice|holes?|connection))[^,;.]*\b(?:in|under|by)\s+(?:both\s+)?(?:shear\s+and\s+)?(?:tension|pull)\b|\b(?:tension|pull)\s+(?:in|on|along)\s+(?:the|each|every|one)\s+{_BOLT}\b", re.I)  # a load along a bolt, in words that are each counted elsewhere


def _known(word: str, kinds: frozenset[str]) -> bool:
    word = re.sub(r"['’]s?$", "", word)
    return bool(KNOWN.fullmatch(word) or any(OF[kind].fullmatch(word) for kind in kinds or OF) or _SYMBOL.fullmatch(word) or unit_of(word))


def _phrase(sentence: str, start: int, stop: int) -> str:
    """The words round one that is not counted, from the break before it to the one after; all of a short sentence."""
    if len(sentence.split()) <= 9:
        return sentence.strip(" .;?!\n,")
    before = max((m.start() if m[0][0].isalpha() else m.end() for m in _BREAK.finditer(sentence, 0, start)), default=0)
    after = next((m.start() for m in _BREAK.finditer(sentence, stop)), len(sentence))
    left, right = sentence[before:start].split(), sentence[stop:after].split()
    if len(left) < 1 and len(right) < 1 and before:  # a word alone says too little
        left = sentence[:start].split()[-4:]
    return " ".join([*left[-9:], sentence[start:stop], *right[:7]]).strip(" .;?!\n,")


def unread(text: str, kinds: frozenset[str] = frozenset()) -> list[str]:
    """The message's words that no value, no setting and no step counts, in its own words, once each. `kinds`: the solvers behind the answer."""
    out: list[str] = []
    for found in _SENTENCE.finditer(text):
        sentence = found[0]
        bare = _LEFT_OUT.sub(lambda m: " " * len(m[0]), sentence)
        names = [m.span() for m in _NAME.finditer(bare)]
        words = [m for m in _WORD.finditer(bare) if not any(a <= m.start() < b for a, b in names)]
        spans = [m.span() for m in words if not _known(m[0], kinds)]
        spared = [m.span() for m in _HARMLESS.finditer(bare)]
        spans += [m.span() for m in _TURNS.finditer(bare) if not any(a <= m.start() < b for a, b in spared)]
        spans += [m.span() for m in _BOLT_PULLED.finditer(bare)]
        if not spans and len(words) > 2 and not _NUMBER.search(sentence) and not _ASKS.search(sentence) and not _SAYS.search(bare) and bare == sentence:
            spans = [(0, len(sentence))]
        for start, stop in sorted(spans):
            quote = _phrase(sentence, start, stop)
            if quote and not any(quote in one for one in out):
                out = [one for one in out if one not in quote] + [quote]
    return out


__all__ = ["KNOWN", "unread"]
