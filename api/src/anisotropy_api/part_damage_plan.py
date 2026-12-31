"""A damaged part's step of the part's plan (ADR-0237): the sentence's words for where a wall is damaged, how wide and how deep, and for
any size of the step patch the engineer states, read into what `POST /v1/part-damages` takes. `part_planner.check_part_plan` calls this
module for a `damage` step; nothing here computes a result (ADR-0001) or calls the model.

- The damage: its wall; its middle, as a point ("x = 508 mm, y = 305 mm", the third coordinate the wall's plane's), the wall's middle, a
  hole of the wall, or distances from ends or edges of the part the step names; how wide it is; how deep: right through, a number of
  plies, a length or a share of the thickness, counted from the side it is on. A value the sentence writes is read only in words that
  say what it is, the step's copy of it and the server's reading the same; one it does not write is asked back once, except what a hole
  says of itself (a hole goes right through).
- The patch: each value the sentence states (the steps, their length or how wide the patch is, the plies a step, the adhesive, the
  cover plies, the side it is cut from). Every other value is left to the software, which suggests it from the load at the damage and
  says why in the answer; the line says which are left.
- What the page holds: with the damage and patch of the run before (`Offer.damaged`), a sentence that changes one value ("use 12 steps",
  "make the hole 100 mm") keeps the others. Of two values that fix each other (a step's length and how wide the patch is; the steps and
  the plies a step) the one just stated stands.

The line says every value as it was read, with what was chosen for the engineer, and the page draws the damage on the model, so what was
read is confirmed before anything is solved.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import named_plies, size_changes, whole_message
from . import part_planner as pp
from .planner import change_words, decimal_points, shown
from .planner_kinds import _count
from .proposals import _plain, _squash, _written
from .setup_tools import LAYUP_WRITTEN
from .setup_tools import measures as _measures

TOOL = "damage"
QUANTITIES = ("damage", "at", "depth", "steps", "step_length", "plies_per_step", "patch_width", "adhesive_name", "shear_modulus",
              "adhesive_thickness", "shear_strength", "cover_layup", "cover_overlap")
WORDS = {**pp.REPAIR_WORDS, "damage": "how wide the damage is", "depth": "how deep the damage is", "patch_width": "how wide the patch is",
         "adhesive_name": "the adhesive's name"}
NEAR = 30  # a value's own words stand within this many characters of it, where its copy does not hold them
_N = r"(?<![\w.])(\d+(?:\.\d+)?|\.\d+)"
_U = r"\s*(mm|cm|m|inch(?:es)?|in|millimet(?:re|er)s?)\.?(?![a-z])"
# The words that say what a value is, looked for in its copy or beside it in the sentence.
SAYS = {"damage": re.compile(r"\b(?:holes?|damag\w*|dents?|cracks?|impact\w*|delaminat\w*|disbond\w*|punctur\w*|cut[\s-]?outs?|goug\w*|scratch\w*|"
                             r"burn\w*|lightning|across|wide|width|widen\w*|enlarg\w*|diam(?:eter)?|dia|round|circular)\b"),
        "patch_width": re.compile(r"\b(?:patch\w*|repair\w*|across|wide|width|widen\w*|enlarg\w*|diam(?:eter)?)\b"),
        "step_length": re.compile(r"\b(?:steps?|long|length|overlap\w*)\b"),
        "shear_modulus": re.compile(r"\bmodul\w*|(?<![a-z0-9])g\s*="), "shear_strength": re.compile(r"\bstrength\w*|\ballowable\w*|τ|\btau\b"),
        "adhesive_thickness": re.compile(r"\bthick\w*|\bof\s+(?:glue|adhesive|film)\b|\b(?:bond|glue)[\s-]?lines?\b"), "cover_overlap": re.compile(r"\boverlap\w*|\bpast\b|\bbeyond\b")}
TABLES = {**{what: pp.LENGTH_UNITS for what in ("damage", "patch_width", "step_length", "adhesive_thickness", "cover_overlap")},
          "shear_modulus": pp.STRESS_UNITS, "shear_strength": pp.STRESS_UNITS}
# Sizes of the patch written so that no word in them can mean another: read by the server itself, whether or not the step copied them.
WIDTH_SAID = (re.compile(rf"\b(?:patch|repair)\s+(?:(?:is|of|that\s+is|at|to|be|should\s+be|only|about)\s+)*{_N}{_U}\s*(?:across|wide|in\s+diameter|diameter)"),
              re.compile(rf"\b(?:patch|repair)(?:'s)?\s+(?:width|diameter|size)\s+(?:(?:is|of|to|at|=|be)\s*)*{_N}{_U}"),
              re.compile(rf"{_N}{_U}[\s-]+(?:(?:wide|across|diameter|round)[\s-]+)*(?:step(?:ped)?[\s-]+)?patch\b"))
LENGTH_SAID = (re.compile(rf"\bsteps?,\s+(?:each|all)\s+(?:(?:of|is|are|being)\s+)?{_N}{_U}"), re.compile(rf"\bsteps?,\s+{_N}{_U}\s*(?:long|each|apiece)\b"),
               re.compile(rf"{_N}{_U}[\s-]+(?:long[\s-]+)?steps?\b"), re.compile(rf"\bsteps?\s+(?:(?:is|are|of|each|at)\s+)*{_N}{_U}\s*(?:long|each|apiece)?"),
               re.compile(rf"\bstep\s+length\s+(?:(?:is|of|to|at|=)\s*)*{_N}{_U}"))
_COUNT = r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
# A value the words say is replaced: "6 steps instead of 8", "10 mm steps, not 6 mm", "from 8 steps to 6 steps"; and "from 8 steps to 6" is 6 steps.
REPLACED = re.compile(rf"\b(?:instead\s+of|rather\s+than)\s+(?:the\s+)?{_N}[^,;]*?(?=\s*(?:[,;]|\.(?!\d)|\band\b|$))|\bnot\s+(?:the\s+)?{_N}(?:\s+[a-z]+){{0,3}}(?=\s*(?:[,;]|\.(?!\d)|\bbut\b|$))"
                      rf"|\bfrom\s+{_N}(?:\s+[a-z]+){{0,3}}\s+(?=to\s+\d)")
FROM_TO = re.compile(rf"\bfrom\s+{_N}((?:\s+[a-z]+){{1,3}}?)\s+to\s+{_N}(?=\s*(?:[,;]|\.(?!\d)|\band\b|$))")
PLIES_DEEP = (re.compile(rf"(?<![\w.]){_COUNT}\s+(?:of\s+(?:the|its)\s+(?:\w+\s+)?)?(?:outer\s+|top\s+|bottom\s+|upper\s+|lower\s+|first\s+)?(?:plies|ply|layers?)\s+"
                         r"(?:deep|down|into|damaged|gone|broken|cut|lost|missing|are\s+(?:damaged|gone|broken|cut|lost|missing))\b"),
              re.compile(rf"\b(?:through|into|damag\w+|lost|broke|cuts?|took\s+out|takes\s+out|removed?)\s+(?:the\s+)?(?:top\s+|outer\s+|first\s+|bottom\s+|upper\s+|"
                         rf"lower\s+|only\s+)*{_COUNT}\s+(?:of\s+(?:the|its)\s+(?:\w+\s+)?)?(?:plies|ply|layers?)\b"),
              re.compile(rf"\bdepth\s+(?:(?:is|of|=)\s*)*{_COUNT}\s+(?:plies|ply|layers?)\b"))
LENGTH_DEEP = (re.compile(rf"{_N}{_U}\s*(?:deep|in\s+depth)\b"), re.compile(rf"\b(?:depth|deep)\s+(?:(?:is|of|=|about)\s*)*{_N}{_U}"))
SHARE_DEEP = re.compile(r"\b(half|a\s+third|a\s+quarter|two\s+thirds|three\s+quarters)\s*(?:way|of\s+the\s+way|the\s+way)?\s*"
                        r"(?:through|of\s+(?:the|its)\s+(?:wall|skin|laminate|panel|part)?'?s?\s*(?:thickness|plies|depth)|(?:the|its)\s+thickness)")
SHARES = {"half": Decimal("0.5"), "a third": Decimal(1) / 3, "a quarter": Decimal("0.25"), "two thirds": Decimal(2) / 3, "three quarters": Decimal("0.75")}
NOT_THROUGH = re.compile(r"\b(?:not|n't|never|without)\s+(?:\w+\s+){0,3}through\b|\bpart(?:ly|ial(?:ly)?)?[\s-]+(?:of\s+the\s+way\s+)?(?:through|depth|thickness)\b|\bnon[\s-]?penetrat\w*")
THROUGH = re.compile(r"\bthrough\b|\bfull[\s-]+(?:depth|thickness)\b|\ball\s+(?:the\s+|of\s+the\s+|its\s+)?(?:\d+\s+)?plies\b|\bpunctur\w*|\bpenetrat\w*|\bcut[\s-]?outs?\b")
# How deep, told by what is left sound: "all but the last 4 plies", "5 plies are still good", "leaving 1 mm of sound laminate", "a third of the
# thickness is intact". The depth is the wall's own less that, once its plies are known (`_plies_deep`); a side beside it is the sound plies'.
_LEFT = r"(?:(?<!the )left(?!\s+(?:side|edge|end|hand|half|of|it|a|an)\b)|remain\w*|intact|sound|good|undamaged|untouched|unbroken|unharmed|surviv\w*|healthy|spared|ok(?:ay)?|fine)"
_STAY = (r"(?:(?:are|is|was|were|be|being|been|have|has|should|will|still|stays?|stayed|just|only|now|all|that|which|look\w*|seem\w*|came\s+out|under\w*|beneath|below|behind|it|"
         r"on|at|by|near(?:est)?|next\s+to|the|this|side\s+[ab]|top|bottom|side|face|damage|hole)\s+)")
_OUTER = r"(?:(?:the|its|only|just|last|final|other|top|bottom|upper|lower|outer(?:most)?|inner(?:most)?|far|back|about|some)\s+){0,5}"
_OF_ALL = r"(?:of\s+(?:the|its|all)\s+(?:\w+\s+)?)?"
_BUT = (r"(?:leav\w+|spar(?:es|ed|ing)|(?:all|everything|anything|every\s+ply|each\s+ply|the\s+whole\s+(?:thickness|wall|laminate|stack))\s+(?:but|bar|save|except(?:\s+for)?|apart\s+from)"
        r"|except(?:\s+for)?|apart\s+from|stop(?:s|ped|ping)?(?:\s+short\s+(?:of|by))?|(?:falls?\s+)?short\s+(?:of|by)|(?:to\s+)?within)")
_ON = r"(?:\s+(?:\w+\s+){0,3}?(?:on|at|by|towards?|next\s+to|near(?:est)?|under|from|of)\s+(?:the\s+)?(?:side\s+[ab]\b|(?:top|bottom|upper|lower)(?:\s+(?:side|face|surface))?\b))?"
_MORE_DEEP = r"(?!\s+(?:deep|down|into|damaged|gone|broken|cut|lost|missing|are\s+(?:damaged|gone|broken|cut|lost|missing)))"
LEFT_PLIES = (re.compile(rf"(?<![\w.])(?:the\s+)?{_OUTER}(?:{_COUNT}\s+)?{_OF_ALL}{_OUTER}(?:\w+\s+)?(?:plies|ply|layers?)\s+{_STAY}{{0,6}}?{_LEFT}\b{_ON}"),
              re.compile(rf"(?<![\w.])(?:the\s+)?{_OUTER}(?:{_COUNT}\s+)?(?:more\s+)?{_LEFT}\s+(?:plies|ply|layers?)\b{_ON}"),
              re.compile(rf"\b{_BUT}\s+{_OUTER}(?:{_COUNT}\s+)?{_OF_ALL}{_OUTER}(?:{_LEFT}\s+)?(?:plies|ply|layers?)\b{_MORE_DEEP}{_ON}"),
              re.compile(rf"(?<![\w.]){_COUNT}\s+(?:plies|ply|layers?)\s+(?:short\s+(?:of|from)|(?:before|from)\s+(?:the\s+)?(?:far|other|back|opposite))\b(?:\s+(?:the\s+)?(?:far|other|back|opposite)?\s*(?:side\s+[ab]|side|face|surface))?"))
_SOUND_OF = r"(?:laminate|material|skin|wall|panel|thickness|plies|part|it)"
LEFT_LENGTH = (re.compile(rf"\b{_BUT}\s+{_OUTER}{_N}{_U}(?!\s*(?:deep|across|wide|from))(?:\s+(?:of\s+)?(?:the\s+)?(?:{_LEFT}\s+)?{_SOUND_OF})?(?:\s+{_LEFT})?\b{_ON}"),
               re.compile(rf"{_N}{_U}\s+(?:of\s+)?(?:the\s+)?(?:{_LEFT}\s+)?{_SOUND_OF}\s+{_STAY}{{0,4}}?{_LEFT}\b{_ON}"),
               re.compile(rf"{_N}{_U}\s+(?:of\s+)?(?:the\s+)?{_LEFT}\s+{_SOUND_OF}\b{_ON}"))
_SHARE = r"(half|a\s+third|a\s+quarter|two\s+thirds|three\s+quarters)"
LEFT_SHARE = (re.compile(rf"\b{_SHARE}\s+(?:of\s+)?(?:the|its)\s+(?:\w+\s+)?(?:thickness|plies|depth|laminate|wall)\s+{_STAY}{{0,4}}?{_LEFT}\b{_ON}"),
              re.compile(rf"\b{_BUT}\s+{_OUTER}{_SHARE}\s+(?:of\s+)?(?:the|its)\s+(?:\w+\s+)?(?:thickness|plies|depth|laminate|wall)\b{_ON}"))
# Words that keep the damage from going right through, or name sound plies, with no amount the server reads: the depth is asked.
NOT_ALL = re.compile(rf"\b(?:all|everything|every\s+ply|the\s+whole\s+\w+)\s+(?:but|bar|save|except|apart\s+from)\b|\b(?:almost|nearly|mostly|not\s+quite|most\s+of\s+the\s+way)\s+(?:\w+\s+){{0,2}}through\b"
                     rf"|\bmost\s+of\s+(?:the|its)\s+(?:plies|thickness|depth)\b|\b(?:plies|ply|layers?|thickness)\s+{_STAY}{{0,4}}?{_LEFT}\b|\b{_LEFT}\s+(?:plies|ply|layers?|thickness)\b")
# How wide, told from the middle of the damage or of the patch to its edge: half of how wide it is. "50 mm from the middle of the panel" is a place.
_MID = r"(?:middle|cent(?:re|er))"
_OWN_MID = rf"(?:its|the)\s+(?:own\s+)?(?:(?:damage|hole|patch|repair)(?:'s)?\s+)?{_MID}(?!\s*(?:line|of\s+(?:the\s+)?(?:panel|wall|part|plate|skin|sheet|laminate)))"
_ALL_ROUND = (r"(?:(?:out\s+)?in\s+(?:every|each|all)\s+directions?|(?:out\s+)?(?:each|either|every)\s+way|(?:out\s+)?all\s+(?:a)?round|(?:out\s+)?(?:on|to)\s+(?:each|either|every|both)\s+sides?"
              r"|(?:out\s+)?(?:each|either)\s+side)")
HALF_SAID = (re.compile(rf"{_N}{_U}[\s-]+(?:in\s+)?radius\b"), re.compile(rf"(?<!corner )(?<!fillet )(?<!bend )(?<!nose )\bradius\s+(?:(?:is|of|to|now|at|=|about|only)\s*)*{_N}{_U}"),
             re.compile(rf"\b(?:reach\w*|extend\w*|spread\w*|goes|gone|went|runs?|stretch\w*|grown|grew|measures?|is)\s+(?:(?:now|only|about|just|out|up|to|as|far|a)\s+)*{_N}{_U}\s+"
                        rf"(?:{_ALL_ROUND}(?:\s+(?:from|of)\s+{_OWN_MID})?|(?:(?:out|away|outwards?)\s+)*from\s+{_OWN_MID}(?:\s+{_ALL_ROUND}|\s+to\s+(?:its|the)\s+(?:edge|rim))?)"),
             re.compile(rf"{_N}{_U}\s+{_ALL_ROUND}\s+(?:from|of)\s+{_OWN_MID}"), re.compile(rf"{_N}{_U}\s+(?:out\s+)?from\s+{_OWN_MID}\s+(?:out\s+)?to\s+(?:its|the)\s+(?:edge|rim)"),
             re.compile(rf"\bfrom\s+{_OWN_MID}\s+(?:out\s+)?to\s+(?:its|the)\s+(?:outer\s+)?(?:edge|rim)\s+(?:(?!\d)[\w']+\s+){{0,5}}{_N}{_U}"),
             re.compile(rf"\b(?:edge|rim)\s+(?:(?!\d)[\w']+\s+){{0,4}}{_N}{_U}\s+(?:(?:out|away)\s+)*from\s+{_OWN_MID}"))
HALF = re.compile(rf"\bradi(?:us|i)\b|\bfrom\s+(?:its|the)\s+(?:own\s+)?(?:\w+(?:'s)?\s+)?{_MID}\b|\b{_ALL_ROUND}(?![a-z])")  # beside a width copied, with no half read: asked
# A value told by how much it changes ("10 mm wider", "2 plies deeper", "twice as wide"), never read as the value itself: worked out from
# the damage and the patch held (`size_changes`), else the new value is asked.
_MORE = r"(?:wider|larger|bigger|broader|greater)"
_LESS = r"(?:narrower|smaller|tighter)"
_GREW = r"(?:grow\w*|grew|widen\w*|spread\w*|increas\w*|enlarg\w*|expand\w*|extend\w*|open(?:s|ed|ing)?)"
_SHRANK = r"(?:shr[aiu]nk\w*|reduc\w*|decreas\w*|narrow\w*|clos(?:e|ed|es|ing))"
DEEPER_BY = (re.compile(rf"(?<![\w.]){_COUNT}\s+(?:more\s+)?(?:plies|ply|layers?)\s+(?:(?P<more>deeper|further(?:\s+(?:in|down|deep))?|more)|(?P<less>shallower|less(?:\s+deep)?))\b"),
             re.compile(rf"(?<![\w.])(?:(?P<more>another)\s+)?{_COUNT}\s+(?:(?:more|extra|further|additional)\s+)?(?:plies|ply|layers?)\s+(?:are|is|was|were)\s+(?:also\s+)(?:damaged|gone|broken|cut|lost)\b"),
             re.compile(rf"(?<![\w.]){_COUNT}\s+(?P<more>more|extra|further|additional)\s+(?:plies|ply|layers?)\s+(?:(?:are|is|was|were|also)\s+)*(?:damaged|gone|broken|cut|lost|deep)\b"),
             re.compile(rf"\b(?P<more>deeper)\s+by\s+{_COUNT}\s+(?:plies|ply|layers?)\b"), re.compile(rf"\b(?P<less>shallower)\s+by\s+{_COUNT}\s+(?:plies|ply|layers?)\b"))
# Any other change told without the new value; the first for the damage's width, the second its depth, the third a size of the patch.
_TIMES = r"(?:twice|double|half|(?:two|three|four|2|3|4)\s+times)"
CHANGED_WIDTH = re.compile(rf"\b(?:{_MORE}|{_LESS}|doubl(?:e[ds]?|ing)|halv\w*|{_GREW}\s+(?:[\w']+\s+){{0,5}}?by|{_SHRANK}\s+(?:[\w']+\s+){{0,5}}?by|further\s+out|{_TIMES}\s+(?:as|the|its)\s+(?:wide|large|big|width|diameter|size))\b")
CHANGED_DEPTH = re.compile(rf"\b(?:deeper|shallower|{_TIMES}\s+(?:as|the|its)\s+(?:deep|depth))\b|\b(?:more|extra|another|additional)\s+(?:\w+\s+)?(?:plies|ply|layers?)\s+(?:(?:are|is|was|were|also)\s+)*(?:damaged|gone|broken|cut|lost|deep)\b")
CHANGED_PATCH = re.compile(rf"(?:{_N}{_U}\s+(?:{_MORE}|{_LESS}|longer|shorter)|\b(?:{_GREW}|{_SHRANK}|lengthen\w*|shorten\w*|longer|shorter|{_MORE}|{_LESS})\s+(?:[\w']+\s+){{0,5}}?by\s+\d"
                           rf"|(?<![\w.]){_COUNT}\s+(?:more|fewer|less|extra|additional)\s+(?:\w+\s+)?steps?|\badd\s+{_COUNT}\s+steps?|\banother\s+(?:{_COUNT}\s+)?steps?"
                           rf"|(?<![\w.]){_COUNT}\s+(?:more|fewer|extra|additional)\s+(?:plies|ply)\s+(?:a|per|to\s+(?:a|each)|each)\s+step)\b")
HOLE = re.compile(r"\bholes?\b")
THE_HOLE = re.compile(r"\b(?:the|same|this|that|its)\s+(?:[\w.]+\s+){0,3}?hole\b")  # the damage held, said as a hole: as deep as it is
MIDDLE = re.compile(r"\b(?:middle|cent(?:re|er|red|ered)|mid[\s-]*(?:span|point|panel|dle))\b")
FROM = re.compile(rf"{_N}{_U}\s*(?:in\s+)?(?:(?:away|up|down|along|across|inboard|over)\s+)*(?:from|off|to)\b")
# The damage held moved by so much from where it is ("shift it 20 mm towards the loaded end", "2 in further from the clamped end"), never
# read as its distance from that end: which way, by an end or an edge the step names, or by an axis of the file with its sign.
SHIFT = re.compile(rf"{_N}{_U}\s*(?:(?:over|up|down|along|across|back|out|in)\s+)?(?:(?P<to>towards?|closer(?:\s+to)?|nearer(?:\s+to)?)|(?P<off>(?:further|farther)(?:\s+away)?(?:\s+from)?)"
                   r"|(?:(?:in|along)\s+)?(?:the\s+)?(?P<sign>[-+])\s*(?P<axis>[xyz])\b)")
SHIFT_AWAY = re.compile(rf"\b(?:move|moved|shift|shifted|slide|slid)\b(?:(?!\bto\b|\d)[^.;])*?{_N}{_U}\s*(?P<off>away\s+from)\b")
# Words that say the damage is not where it was, however they say where: with no new place read, it is asked and the old one never kept.
OTHER_MOVED = re.compile(r"\b(?:move|shift|slide)\s+(?:the\s+)?(?:patch|repair|load|force|support|clamp)\w*[^.;]*")  # another thing moved
MOVED = re.compile(r"\b(?:mov(?:e|ed|ing)|shift(?:ed|ing)?|slid(?:e|ing)?|relocat\w*|nearer|closer|further|farther|towards?|off[\s-]?cent(?:re|er)|elsewhere)\b"
                   r"|\b(?:wrong|different|another|other)\s+(?:place|spot|position|location)\b|\bnot\s+where\b")
NEW_PLACE = re.compile(r"\b(?:is|it's|sits|lies|found|located|now)\s+(?:(?!not\b)\w+\s+){0,2}?(?:next\s+to|beside|near|close\s+to|alongside|by|under|behind|above|below|between)\s+(?:the|a|an|two)\b"
                       r"|\b(?:in|on|at|to|into)\s+(?:the|its)\s+(?:\w+\s+)?(?:left|right|clamped|pulled|loaded|fixed|free)(?:\s+\w+)?\s+(?:side|half|end|edge|corner|third|quarter)\b|\b(?:in|at)\s+(?:the|a)\s+(?:\w+\s+){0,2}corner\b")
TWO = {axis: re.compile(rf"(?<![a-z0-9]){axis}\s*=\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+)){_U}") for axis in "xyz"}
TOP = re.compile(r"\b(?:top|upper)\s+(?:side|face|surface|skin|plies|ply|\w+\s+plies)\b|\bfrom\s+(?:the\s+top|above)\b|\bon\s+(?:the\s+)?top\b")
BOTTOM = re.compile(r"\b(?:bottom|lower|under)\s*(?:side|face|surface|skin|plies|ply|\w+\s+plies)\b|\bfrom\s+(?:the\s+bottom|below|underneath)\b")
LISTED_FROM = re.compile(r"\b(?:listed|written|read|given|stacked|counted|laid\s+up|starting|layup|stack)\s+(?:\w+\s+)?from\s+(?:the\s+)?(?:top|bottom)(?:\s+(?:down|up|ply|to\s+(?:the\s+)?(?:top|bottom)))?")
NO_PATCH = re.compile(r"\b(?:no|without\s+(?:a|any|the)?|not|don't|do\s+not)\s*(?:\w+\s+){0,2}(?:patch|repair)\w*\b|\bunrepaired\b|\bas\s+(?:it\s+)?is\b")
AREA = re.compile(r"\d\s*(?:mm|cm|m|in|inch(?:es)?)\s*(?:\^?\s*2|\u00b2)(?!\d)|\d\s*(?:sq(?:uare)?\.?)\s*(?:mm|cm|m|in|inch(?:es)?|millimet\w+)\b")
# A side said by where it is seen from, which only the damage held can make A or B: "the other side" is the one across from it; the back or the front is asked.
_ON_THE = r"\b(?:(?<!to )(?<!through )on|(?<!away )from|in|is|it's|was|damages?|affects?)\s+(?:the|its)\s+"
OTHER_SIDE = re.compile(_ON_THE + r"(?:other|opposite|reverse|far)\s+(?:side|face|surface|skin)\b")
SOME_SIDE = re.compile(_ON_THE + r"(?:back|front|rear|inner|outer|outside|inside|near|hidden|visible)\s+(?:side|face|surface|skin)\b")
OF_ALL = re.compile(r"(?<![\w.])(\d+)\s+of\s+(?:the|its|all)\s+(?:\w+\s+)?(\d+)\s+(?=(?:plies|layers)\b)")
AS_IS = re.compile(r"\bas\s+(?:it\s+)?is\b")
KEPT_AS_IS = re.compile(r"\b(?:else|rest|others?|keep\w*|leave|leaving|stays?)\b[^.;]*?\bas\s+(?:it\s+)?is\b")
THE_DAMAGE = re.compile(r"\b(?:holes?|damag\w*|dents?|cracks?|impact\w*|delaminat\w*|disbond\w*|punctur\w*|cut[\s-]?outs?|goug\w*|scratch\w*|burn\w*|lightning|dropp?ed|hit|struck|strike)\b")
THE_PATCH = re.compile(r"\b(?:patch\w*|repair\w*|scarf\w*|steps?|stepped|cover\s+pl(?:y|ies))\b")
A_PATCH = re.compile(r"\b(?:patch|repair)\w*\b")
AGAIN = re.compile(r"\b(?:your|the\s+software'?s|the\s+suggested)\s+(?:own\s+)?(?:suggest\w*|choice|values?|patch|sizes?)\b|\bsuggest\w*\s+(?:it|them|the\s+(?:patch|steps?|sizes?))\b|"
                   r"\b(?:you|the\s+software)\s+(?:choose|pick|decide|suggest)\b")
NO_COVER = re.compile(r"\b(?:no|without(?:\s+(?:any|the))?|drop|remove|leave\s+(?:out|off))\s+(?:the\s+)?(?:cover|cap)\s+(?:ply|plies|layers?)\b")
# The words beside a size of the patch that add nothing to it ("make it", "can you try", "instead"): `patch_alone`.
BESIDE = frozenset("a about again all also an and are at be but can change could cut do each every for from give go have how i if in instead is it its just let "
                   "like long make me now number of ok on only patch please rather repair s same set should step stepped steps switch take than that the then there "
                   "this to try us use want was we were what wide with work would yes you".split())
# "The hole" of a sentence that gives it a size or a place anew, on a part with a worked damage and drawn holes: `which_hole`. Not "a hole",
# which is a new one, and not a hole said by its number or by what else tells it from the others.
_LENGTH = rf"{_N}{_U}"
_NO_NUMBER = rf"(?!\s+(?:h\d|(?!{_LENGTH})\d))"  # not "hole H1" nor "hole 2"; "the hole 5 mm" goes on to a length
HOLE_ANEW = (re.compile(rf"\b(?:the|this|that|its)\s+hole(?:'s)?\b{_NO_NUMBER}(?:(?!\d)[^.;?!]){{0,60}}?{_LENGTH}"),
             re.compile(rf"\b(?:move|shift|enlarge|widen|open\s+up|shrink|resize)\s+(?:the|this|that)\s+hole\b{_NO_NUMBER}"),
             re.compile(rf"\bthe\s+{_LENGTH}\s+(?:round\s+)?hole\b"))
TOLD_APART = re.compile(r"\b(?:damag\w*|dents?|cracks?|impact\w*|burn\w*|punctur\w*|patched|repaired|drawn|drilled|bolt\w*|rivet\w*|fastener\w*|original|existing)\b|"
                        r"\b(?:left|right|upper|lower|top|bottom|first|second|smaller|larger|bigger|other|middle|central?|centre)\s+(?:\w+\s+)?holes?\b")
# What the run answers on its own card, so no answer step asks it: the loads side by side, what fails first, and the patch.
ANSWERED = re.compile(r"\b(?:carr\w*|loads?|strengths?|strong\w*|hold\w*|take|withstand|bear|fail\w*|break\w*|safe\w*|margins?|patch\w*|repair\w*|steps?|plies|"
                      r"adhesive\w*|bond\w*|damag\w*|undamaged|holes?|lost|loses?|left|drop\w*|knock\w*|reduc\w*|compar\w*|before\s+and\s+after|elastic|yield\w*|"
                      r"size|big|wide|long|thick\w*|deep|depth)\b|\bhow\s+much\b")
# The load a damaged part still carries, asked with no size of the load: found on a reference load (`part_planner._reference`).
CARRIES_ASKED = re.compile(r"\bhow\s+much\b[^.?!;]*\b(?:carr\w*|take|hold|withstand|bear|support|left|lost|loses?)\b|\bwhat\s+(?:\w+\s+){0,3}(?:load|force|pull|tension|compression|pressure)\b|"
                           r"\b(?:load|strength|capacity)\s+(?:it|the\s+\w+|this(?:\s+\w+)?)\s+(?:can\s+)?(?:still\s+)?(?:carr\w*|has|take\w*|hold\w*)\b|\bstill\s+(?:carr\w*|take|hold)\b|"
                           r"\b(?:remaining|residual)\s+(?:strength|load|capacity)\b")
ASKS = {"wall": "the wall the damage is in", "damage": "how wide the damage is (with its unit)",
        "at": "where its middle is (a point x and y with its unit, the wall's middle, or how far it is from two edges)",
        "depth": "how deep it goes (right through, or how many plies from which side)", "side": "which side it is on"}
BASIS = ("The load each carries is where its first fibres break or it buckles, worked from the part's own finite element model. "
         "Not the repair's strength: the adhesive yields before it fails.")


class DamagedHeldRefused(pp.PartPlanRefused):
    """What the page holds of a damaged part is not a run the planner can change, in a plain sentence (the route answers 422)."""


@lru_cache(maxsize=1)
def films() -> dict[str, str]:
    """The film adhesives held with a shear modulus and strength (DOT/FAA/AR-02/97, `lib/adhesive-shear-data.json`), each id's name."""
    data = json.loads((Path(__file__).resolve().parents[3] / "lib" / "adhesive-shear-data.json").read_text(encoding="utf-8"))
    return {row["id"]: row["name"] for row in data if row.get("form") == "film"}


def _letters(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def held(raw: Any) -> dict[str, Any] | None:
    """What the page holds of a damaged part, {"damage", "patch"?, "repaired"?}, as `POST /v1/part-damages` took it, with nothing else in
    it; None for none. Every value is read again by the fea package's own reader before anything runs, so only its shape is held here."""
    if raw is None:
        return None
    damage = raw.get("damage") if isinstance(raw, dict) else None
    patch = raw.get("patch") if isinstance(raw, dict) else None
    at = damage.get("at_mm") if isinstance(damage, dict) else None
    if (not isinstance(damage, dict) or set(damage) != {"wall", "at_mm", "diameter_mm", "depth"} or not isinstance(damage["wall"], str)
            or not isinstance(at, list) or len(at) != 3 or any(pp._finite(v) is None for v in at) or pp._finite(damage["diameter_mm"]) is None
            or not (damage["depth"] == "through" or isinstance(damage["depth"], dict)) or not (patch is None or isinstance(patch, dict))):
        raise DamagedHeldRefused("The damage sent with the sentence is not the damage of a run on this part")
    return {"damage": damage, "patch": dict(patch or {}), "repaired": raw.get("repaired", True) is not False}


@dataclass
class DamageRead:
    """A damage step as read: what goes to the run (`damage`, `patch`, `repaired`), the words its line gives each value, which values of
    the patch the software is left to suggest, what is asked back, and why it is not the sentence's (`reasons`)."""

    wall: str | None = None
    fits: list[str] = field(default_factory=list)
    at: list[float] | None = None
    at_words: str = ""
    diameter: Decimal | None = None
    diameter_words: str = ""
    depth: str | dict[str, Any] | None = None  # "through", or {"plies", "from"}; {"mm"} or {"share"} until the wall's plies are known
    depth_words: str = ""
    side: str | None = None  # the side a partial damage is on, or a patch is cut from, when the sentence says it
    side_words: str = ""
    patch_new: dict[str, tuple[Any, str]] = field(default_factory=dict)  # a size of the patch told against the one it had: the new one, and its words
    patch_half: tuple[Decimal, str] | None = None  # how wide the patch is, when its words give it from its middle to its edge
    patch: dict[str, Any] = field(default_factory=dict)
    patch_words: dict[str, str] = field(default_factory=dict)
    repaired: bool = True
    kept: bool = False  # some of it was kept from the run before
    held_side: str | None = None  # the side the partial damage of the run before is on
    at_from: str = ""  # what the words measure the damage's place from, where it is no end or edge of the part
    no_unit: tuple[str, str] | None = None  # a number written with no unit, and what it is of
    used: list[Decimal] = field(default_factory=list)  # the numbers a change of a size was worked out with (`whole_message.unused`)
    last_ply: str = ""  # the ply the damage goes "down to", which may be cut or not: asked
    whose: tuple[str, str, str] | None = None  # a width that may be the damage's or the patch's, and how wide each is now
    asks: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


def _copies(raw: Any, sentence: str) -> tuple[dict[str, str], list[str]]:
    """The values the step copies, by what each is: each one a damage step takes, given once, in words of the sentence."""
    given: dict[str, str] = {}
    reasons: list[str] = []
    for item in raw if isinstance(raw, list) else []:
        what, text = (item.get("what"), item.get("text")) if isinstance(item, dict) else (None, None)
        if what not in QUANTITIES:
            reasons.append(f"{shown(what, 'a value given')} is not a value a damage step takes; they are {', '.join(QUANTITIES)}")
        elif not isinstance(text, str) or not text.strip():
            continue
        elif what in given:
            reasons.append(f"it gives {WORDS[what]} twice")
        elif _squash(text) not in _squash(sentence):
            reasons.append(f"its copy of {WORDS[what]} is not words of the sentence: a value is copied as the sentence writes it")
        else:
            given[what] = text.strip()
    return given, reasons


def _said(patterns: tuple[re.Pattern, ...], text: str) -> list[tuple[Decimal, str]]:
    """The lengths the patterns read in the text, each once, as (number, unit)."""
    found: list[tuple[Decimal, str]] = []
    for pattern in patterns:
        for match in pattern.finditer(text):
            value = (Decimal(match.group(1)), pp.unit_named(match.group(2)))
            if value[1] in pp.LENGTH_UNITS and value not in found:
                found.append(value)
    return found


def standing(sentence: str) -> str:
    """The sentence without the values it says are replaced ("not 3.5 in", "from 8 steps to 6")."""
    return REPLACED.sub(" ", FROM_TO.sub(r"\3\2", _plain(decimal_points(sentence))))


def _now(read, text: str) -> list:
    """What the words say as they now stand: an engineer's change of a waiting plan before the words it was planned from, and a value
    they say is replaced ("instead of 8 steps", "from 8 steps to 6") left out."""
    return _changed(read) or read(REPLACED.sub(" ", FROM_TO.sub(r"\3\2", text)))


def _changed(read) -> list:
    """What an engineer's change of a waiting plan says, or nothing where the plan is made for the first time."""
    return read(REPLACED.sub(" ", FROM_TO.sub(r"\3\2", _plain(change_words()))))


def _value(what: str, given: dict[str, str], text: str, out: DamageRead, said: list[tuple[Decimal, str]] | None = None) -> tuple[Decimal | None, str]:
    """One measured value held to the sentence: the step's copy, one number with its unit in words that say what it is (in the copy, or
    within `NEAR` characters of it in the sentence); where the server reads the same value itself (`said`), the two must agree, and what
    it reads stands though the step left it out. In the table's first unit, with its words."""
    table = TABLES[what]
    copied = given.get(what)
    if copied is not None and what in ("damage", "patch_width") and (AREA.search(_plain(copied)) or AREA.search(text[max(0, text.find(_plain(copied))):][:len(copied) + 6])):
        out.asks.append(what)  # so much area is no width
        return None, ""
    if copied is not None:
        plain = _plain(copied)
        measured = _measures(plain, table)
        if len(measured) == 2 and re.search(rf"\bfrom\s+(?:about\s+)?{re.escape(plain[measured[0][0]:measured[0][1]].strip())}\s+(?:up\s+|down\s+)?to\s", plain):  # "from 24 mm to 30 mm": the one it is now
            out.used.append(measured[0][2])
            measured = measured[1:]
        if len(measured) > 1 and " by " in plain or len(measured) > 1 and " x " in plain:  # "28 mm by 28 mm" is as wide as it is long; "28 mm by 20 mm" is no one width
            if len({number * table[unit] for _, _, number, unit in measured}) > 1:
                out.asks.append(what if what in ("damage", "patch_width") else "change")
                return None, ""
            measured = measured[:1]
        if not measured and (bare := re.findall(_N, plain)) and len(bare) == 1:  # no unit in the copy: the one beside it in the sentence, else asked
            beside = [m for m in re.finditer(rf"(?<![\w.]){re.escape(bare[0])}{_U}", text)]
            if beside and len({m.group(1) for m in beside}) == 1:
                unit = pp.unit_named(beside[0].group(1))
                measured = [(0, 0, Decimal(bare[0]), unit)] if unit in table else []
            elif re.search(rf"(?<![\w.]){re.escape(bare[0])}(?![\w.]*\d)(?!\s*(?:[a-z]*pa|psi|[km]si|%|°|deg))", text):
                out.no_unit = (bare[0], WORDS[what])
                out.asks.append("unit")
                return None, ""
        if len(measured) != 1:
            out.reasons.append(f"its copy of {WORDS[what]} is not one number with its unit ({', '.join(table)})")
            return None, ""
        number, unit = measured[0][2], measured[0][3]
        if said and (number, unit) not in said:
            out.reasons.append(f"the sentence gives {WORDS[what]} as {_written(said[0][0])} {said[0][1]}, not {_written(number)} {unit}")
            return None, ""
        at = text.find(plain)
        beside = plain if at < 0 else text[max(0, at - NEAR): at + len(plain) + NEAR]
        if not said and not SAYS[what].search(plain) and not SAYS[what].search(beside):
            out.reasons.append(f"nothing beside {_written(number)} {unit} in the sentence says it is {WORDS[what]}")
            return None, ""
    elif said:
        if len(said) > 1:
            listed = [f"{_written(n)} {u}" for n, u in said]
            out.reasons.append(f"the sentence gives {WORDS[what]} more than once: {pp._listed(listed)}")
            return None, ""
        number, unit = said[0]
    else:
        return None, ""
    if number <= 0:
        out.reasons.append(f"{WORDS[what]} is more than 0, and the sentence gives {_written(number)} {unit}")
        return None, ""
    return number * table[unit], pp._measure_words(number, unit, table)


def _wall(args: dict[str, Any], text: str, offer: pp.Offer, before: dict[str, Any] | None, out: DamageRead) -> None:
    """The wall: the one the sentence names, a part's only wall, or the wall of the damage the page holds."""
    read = pp.RepairRead()
    named = args.get("walls")
    if before is not None and before["damage"]["wall"] in offer.walls and named in (None, [], [before["damage"]["wall"]]):
        out.wall = before["damage"]["wall"]
        return
    pp._repair_wall(args, text, offer, read)
    out.wall, out.fits = read.wall, read.fits
    out.asks += read.asks
    out.reasons += [r.replace("a repair is worked on", "damage is worked in").replace("a repair is on", "damage is in").replace("the repair step", "the damage step")
                    for r in read.reasons]


def middle_of(wall: dict[str, Any]) -> tuple[list[float] | None, str]:
    """A flat wall's middle and its words: a rectangle's, where its diagonals cross, a hole there or not; any other outline's centre of
    area as the map gives it."""
    outline = next((loop for loop in wall.get("loops") or [] if isinstance(loop, dict) and loop.get("is") == "outline"), None)
    pieces = (outline or {}).get("pieces") or []
    if len(pieces) == 4 and all(isinstance(p, dict) and p.get("is") == "line" for p in pieces):
        corners = [pp._vec(p.get("from_mm")) for p in pieces]
        if all(c is not None for c in corners):
            a, b, c, d = corners
            middle = [(a[k] + c[k]) / 2 for k in range(3)]
            if math.dist(middle, [(b[k] + d[k]) / 2 for k in range(3)]) <= 1e-6 * math.dist(a, c):
                return middle, "the middle of the wall"
    centre = pp._vec(wall.get("centre_mm"))
    return (None if centre is None else list(centre)), "the wall's centre of area"


def _point_words(at: list[float]) -> str:
    return ", ".join(f"{axis} = {pp._mm(value)}" for axis, value in zip("xyz", at, strict=True)) + " mm"


def _on_plane(at: dict[int, float], wall: pp.Wall) -> list[float] | None:
    """The point of a flat wall's plane at two coordinates: the third from the plane; None where the plane stands along the missing axis."""
    missing = next(k for k in range(3) if k not in at)
    normal, centre = pp._unit(wall.normal), wall.centre_mm
    if normal is None or centre is None or abs(normal[missing]) < 0.2:
        return None
    third = centre[missing] - sum(normal[k] * (value - centre[k]) for k, value in at.items()) / normal[missing]
    return [at.get(k, third) for k in range(3)]


def _by_distances(args: dict[str, Any], text: str, copied: str, offer: pp.Offer, wall: pp.Wall, out: DamageRead) -> bool:
    """Where the damage is by how far it is from ends or edges of the part ("254 mm from the clamped end and 305 mm from the side"): each
    distance in the order written, with the edge group the step names for it, in the same order; a direction no distance is given along
    lies midway across the wall, said so. False where the words give no distance."""
    found = [(Decimal(m.group(1)), pp.unit_named(m.group(2))) for m in FROM.finditer(_plain(copied))]
    if not found:
        return False
    groups = args.get("edges") or []
    if len(groups) != len(found) or len(found) > 2:
        out.reasons.append(f"the sentence gives {len(found)} distance{'s' if len(found) != 1 else ''} to the damage, and the step names {len(groups)} edge groups: "
                           "it names, in the same order, the end or the edge each one is measured from")
        return True
    middle, _ = middle_of(next(w for w in offer.part_map["walls"] if w.get("id") == wall.id))
    at: dict[int, float] = {}
    words = []
    for (number, unit), ident in zip(found, groups, strict=True):
        group = offer.groups.get(ident)
        across = _across(ident, offer, wall)
        if across is None:
            out.asks.append("at")
            return True
        k, sense, coordinate = across
        if k in at:
            out.reasons.append("both distances to the damage are measured from edges facing each other: the second is measured across the first")
            return True
        at[k] = coordinate + sense * float(number * pp.LENGTH_UNITS[unit])
        words.append(f"{pp._measure_words(number, unit, pp.LENGTH_UNITS)} from {group.words}")
    normal = pp._unit(wall.normal)
    if len(at) == 1 and middle is not None and normal is not None:
        out_of = max(range(3), key=lambda k: abs(normal[k]))
        other = next(k for k in range(3) if k not in at and k != out_of)
        at[other] = middle[other]
        words.append("midway across")
    point = _on_plane(at, wall) if len(at) == 2 else None
    if point is None:
        out.asks.append("at")
        return True
    out.at, out.at_words = point, f"{pp._listed(words)} ({_point_words(point)})"
    return True


def _by_shift(args: dict[str, Any], words: str, text: str, offer: pp.Offer, wall: pp.Wall, here: list[float], out: DamageRead) -> bool:
    """Where the damage held is once the words move it by a length from where it is: along the axis across the end or the straight edge the
    step names, or along an axis of the file said with its sign. `words` are the step's copy of the place, `text` the sentence. False where the words give no such move, or its way is not known."""
    found = SHIFT_AWAY.search(text) or SHIFT.search(words)
    if found is None or len(SHIFT.findall(words)) > 1:
        return False
    number, unit = Decimal(found.group(1)), pp.unit_named(found.group(2))
    named = found.groupdict()
    if named.get("axis"):
        k, way, whither = "xyz".index(named["axis"]), 1 if named["sign"] == "+" else -1, f"along {named['sign']}{named['axis']}"
    else:
        groups = args.get("edges") or []
        across = _across(groups[0], offer, wall) if len(groups) == 1 else None
        if across is None:
            return False
        k, inward, _ = across
        way = inward if named.get("off") else -inward
        whither = f"{'away from' if named.get('off') else 'towards'} {offer.groups[groups[0]].words}"
    normal = pp._unit(wall.normal)
    if normal is None or abs(normal[k]) > 0.8:
        return False
    out_of = max((i for i in range(3) if i != k), key=lambda i: abs(normal[i]))
    point = _on_plane({i: here[i] + (way * float(number * pp.LENGTH_UNITS[unit]) if i == k else 0.0) for i in range(3) if i != out_of}, wall)
    if point is None:
        return False
    out.at, out.at_words = point, f"moved {pp._measure_words(number, unit, pp.LENGTH_UNITS)} {whither}, at {_point_words(point)}"
    return True


def _across(ident: str, offer: pp.Offer, wall: pp.Wall) -> tuple[int, int, float] | None:
    """The axis across an end, or across a wall's one straight edge of a group, the way into the part along it, and where it stands."""
    group = offer.groups.get(ident)
    if group is None:
        return None
    if group.end is not None:
        return group.end[0], 1 if ident.endswith("-low") else -1, group.end[2]
    edges = [e for e in group.edges if e.wall == wall.id and not e.hole and e.centre_mm is not None]
    sides = {pp._side_of(edge, wall) for edge in edges}
    if len(sides) != 1 or None in sides or len(edges) != 1:
        return None
    side = sides.pop()
    k = "xyz".index(side[1])
    return k, -1 if side[0] == "+" else 1, edges[0].centre_mm[k]


def _not_an_edge(words: str, text: str, args: dict[str, Any], offer: pp.Offer) -> str | None:
    """What a distance of the copied words is measured from, where it is no end or edge of the part, or is not the one the step names for it: a rivet row, or
    "the clamped end" for one that no support holds. Read from the sentence, which may go on after the copy. None where every distance is told from an edge."""
    whole = whole_message.measured_from(text)
    groups = args.get("edges") or []
    copied = whole_message.measured_from(words)
    for n, (number, unit, phrase) in enumerate(copied):
        phrase = next((p for a, u, p in whole if (a, u) == (number, unit) and p.startswith(phrase)), phrase)
        if not whole_message.an_edge(phrase):
            return phrase
        group = offer.groups.get(groups[n]) if len(groups) == len(copied) else None
        if group is None:
            continue
        for said, key in ((r"clamp\w*|fixed|held|built[\s-]?in|gripped|support\w*", "supports"), (r"load\w*|pulled", "loads")):
            on = {(edge.get("wall"), edge.get("edge")) for one in offer.setup.get(key) or [] for edge in one.get("on") or [] if isinstance(edge, dict)}
            on = {pair for pair in on if pair[1]}
            if on and re.search(rf"\b(?:{said})\b", phrase) and not re.search(r"\b(?:un|not)", phrase) and not on & {edge.key for edge in group.edges}:
                return f"{phrase}, and the edge planned for it is {group.words}"
        at = re.search(r"\b([xyz])\s*=\s*(-?\d+(?:\.\d+)?)\s*(mm|cm|m|in)?\b", phrase)
        if at is not None and group.end is not None and ("xyz".index(at[1]) != group.end[0] or abs(float(at[2]) * float(pp.LENGTH_UNITS[at[3] or "mm"]) - group.end[2]) > 0.5):
            return f"{phrase}, and the edge planned for it is {group.words}"
    return None


def _place(args: dict[str, Any], given: dict[str, str], text: str, offer: pp.Offer, before: dict[str, Any] | None, out: DamageRead) -> None:
    """Where the damage is on its wall (see the module)."""
    wall = offer.walls[out.wall]
    if wall.normal is None:  # the run's own reader refuses a curved wall in its words, whatever its place
        out.at, out.at_words = list(wall.centre_mm or (0.0, 0.0, 0.0)), "on it"
        return
    copied = given.get("at")
    words = _plain(copied) if copied is not None else ""
    holes = [g for g in args.get("edges") or [] if g.startswith("hole-")]
    if holes and whole_message.measured_from(words):  # so far from a hole, not at it
        out.at_from = whole_message.measured_from(words)[0][2]
        out.asks.append("at")
        return
    if holes:
        hole = next((h for h in wall.holes if f"hole-{wall.id}-{h.id}" == holes[0]), None)
        if hole is None or len(holes) > 1 or hole.centre_mm is None:
            out.reasons.append(f"{holes[0]} is no hole of {wall.id} with a centre: the damage is at one hole of its own wall")
            return
        out.at, out.at_words = list(hole.centre_mm), f"at hole {hole.id} ({_point_words(list(hole.centre_mm))})"
        if out.diameter is None and "damage" not in given and hole.shape == "round" and hole.length_mm > 0:  # as wide as the hole it is
            across = hole.length_mm / math.pi
            out.diameter, out.diameter_words = Decimal(repr(round(across, 6))), f"{pp._mm(across)} mm"
        return
    point = pp.read_point(words or text)
    if point.mm is not None:
        out.at, out.at_words = [float(v) for v in point.mm], f"at {point.words}"
        return
    two = {k: m for k, axis in enumerate("xyz") if (m := TWO[axis].search(words or text)) is not None}
    if len(two) == 2:
        numbers = {k: (Decimal(m.group(1)), pp.unit_named(m.group(2))) for k, m in two.items()}
        found = _on_plane({k: float(number * pp.LENGTH_UNITS[unit]) for k, (number, unit) in numbers.items()}, wall)
        if found is None:
            out.asks.append("at")
            return
        named = ", ".join(f"{'xyz'[k]} = {_written(number)} {unit}" for k, (number, unit) in numbers.items())
        out.at, out.at_words = found, f"at {named}" + ("" if all(unit == "mm" for _, unit in numbers.values()) else f" ({_point_words(found)})")
        return
    stray = _not_an_edge(words, text, args, offer)
    if stray is not None:
        out.at_from = stray
        out.asks.append("at")
        return
    held_here = before is not None and before["damage"]["wall"] == out.wall
    others_moved = OTHER_MOVED.sub(" ", text)
    if held_here and _by_shift(args, words or others_moved, others_moved, offer, wall, [float(v) for v in before["damage"]["at_mm"]], out):
        return
    if held_here and SHIFT.search(words or others_moved):  # moved from where it is, the way not known: never a distance from an edge
        out.asks.append("at")
        return
    if copied is not None and _by_distances(args, text, copied, offer, wall, out):
        return
    whole = text[text.find(words):] if words and words in text else words  # "the middle" of what, where the sentence goes on after the copy
    if copied is not None and MIDDLE.search(words) and whole_message.a_middle(re.split(r"[,;:?!]|\.(?!\d)|\b(?:and|is|was|with|what|how)\b", whole[len(words):], maxsplit=1)[0].join([words, ""])):
        middle, said = middle_of(next(w for w in offer.part_map["walls"] if w.get("id") == wall.id))
        if middle is not None:
            out.at, out.at_words = middle, f"at {said} ({_point_words(middle)})"
            return
    if copied is None and held_here and not NEW_PLACE.search(others_moved) and not (MOVED.search(others_moved) and SAYS["damage"].search(text)):
        out.at = [float(v) for v in before["damage"]["at_mm"]]
        out.at_words, out.kept = f"at {_point_words(out.at)}", True
        return
    out.asks.append("at")


def _sides(text: str, wall: pp.Wall) -> set[str]:
    """Every side of the wall the words name."""
    sides = {f"side_{m.group(1)}" for m in pp.SIDE_LETTER.finditer(text)}
    if wall.normal is not None and abs(wall.normal[2]) > 0.5:
        up = "side_a" if wall.normal[2] > 0 else "side_b"
        down = "side_b" if up == "side_a" else "side_a"
        words = LISTED_FROM.sub(" ", text)  # "listed from the top down" says a layup's order, not a side
        sides |= ({up} if TOP.search(words) else set()) | ({down} if BOTTOM.search(words) else set())
    return sides


def _side(args: dict[str, Any], text: str, offer: pp.Offer, before: dict[str, Any] | None, out: DamageRead) -> None:
    """The side the damage is on, or the patch is cut from, when the sentence says it: side A or B, the outer or inner side of a curved
    wall, or the top or bottom of a wall that lies across the part's up axis. The side of the plies left sound is the other one: "all but
    the bottom 4 plies" is damage from the top. None when it says none."""
    wall = offer.walls[out.wall]
    text = whole_message.without_distances(text)
    sound = [m.group(0) for pattern in (*LEFT_PLIES, *LEFT_LENGTH, *LEFT_SHARE) for m in pattern.finditer(text)]
    beside = set().union(*(_sides(words, wall) for words in sound)) if sound else set()
    for pattern in (*LEFT_PLIES, *LEFT_LENGTH, *LEFT_SHARE):
        text = pattern.sub(" ", text)
    now = before["damage"]["depth"].get("from") if before is not None and isinstance(before["damage"]["depth"], dict) else None
    if not beside and not _sides(text, wall):
        if OTHER_SIDE.search(text) and now is not None and out.depth is None and _about(text, *OTHER_SIDE.search(text).span()) != "patch":
            out.side = "side_a" if now == "side_b" else "side_b"
            return
        if OTHER_SIDE.search(text) and (now is not None or before is None) or SOME_SIDE.search(text):
            out.asks.append("side")
            return
    sides = _sides(text, wall) | {"side_b" if side == "side_a" else "side_a" for side in beside}
    given = args.get("side") if not beside else None
    if len(sides) > 1:
        out.asks.append("side")
        return
    if sides:
        out.side = sides.pop()
        if given is not None and given != out.side:
            out.reasons.append(f"the sentence says {pp._side_name(out.side)}, and the step gives {pp._side_name(str(given))}")
    elif given is not None and given != "side_a":
        out.reasons.append("the sentence does not say which side the damage is on: the side is null, and side A is said so")


def _face(side: str, out: DamageRead, offer: pp.Offer) -> str:
    face = pp._side_words([out.wall], side, offer)
    return pp._side_name(side) + (f" ({face})" if face else "")


def _left_sound(text: str) -> tuple[dict[str, Any], str] | None:
    """How much of the wall the words say is left sound, and its words; None where they give no amount, or two."""
    found: dict[str, tuple[dict[str, Any], str]] = {}
    for pattern in LEFT_PLIES:
        for m in pattern.finditer(text):
            number = m.group(1)
            if number is None and not re.search(r"\b(?:ply|layer)\b", m.group(0)):
                continue  # "the plies left": no count
            count = 1 if number is None else int(number) if number.isdigit() else pp.COUNT_WORDS[number]
            found[f"{count} plies"] = ({"plies": count}, f"{count} {'ply' if count == 1 else 'plies'} left sound")
    for number, unit in _said(LEFT_LENGTH, text):
        found[f"{number * pp.LENGTH_UNITS[unit]} mm"] = ({"mm": number * pp.LENGTH_UNITS[unit]}, f"{pp._measure_words(number, unit, pp.LENGTH_UNITS)} left sound")
    for pattern in LEFT_SHARE:
        for m in pattern.finditer(text):
            share = re.sub(r"\s+", " ", m.group(1))
            found[share] = ({"share": SHARES[share]}, f"{share} the thickness left sound")
    return next(iter(found.values())) if len(found) == 1 else None


def _depth(given: dict[str, str], text: str, before: dict[str, Any] | None, out: DamageRead) -> None:
    """How deep the damage goes: so many plies, a length, a share of the thickness, or right through, as the sentence says it; a hole
    goes right through unless its depth is said; else as the page holds it, or asked back."""
    copied = _plain(given["depth"]) if "depth" in given else None
    change = _plain(change_words())  # a depth the change states stands for the one the plan was made from
    if (copied is None or copied not in change) and (_said(LENGTH_DEEP, change) or any(p.search(change) for p in (*PLIES_DEEP, SHARE_DEEP, THROUGH))):
        copied, text = None, change
    words = copied if copied is not None else text
    if out.depth is not None or "depth" in out.asks:  # told by how much it changes (`_changes`)
        return
    before_side = before["damage"]["depth"].get("from") if before is not None and isinstance(before["damage"]["depth"], dict) else None
    out.held_side = before_side
    scope = change if re.search(NOT_ALL, change) or _left_sound(change) else text
    named = named_plies.read(change) or named_plies.read(text)
    left = _left_sound(scope) if named is None else None
    if named is not None:
        out.used += [Decimal(n) for words in (change, text) for n in re.findall(r"\d+", words[slice(*named.span)])] if named.span[1] else []
    if named is not None:  # told by which plies are cut: settled against the wall's own plies (`_plies_deep`)
        if named.ask is None:
            out.depth, out.depth_words = {"named": named, "counted": named_plies.counted_from(text)}, named.words
        else:
            out.asks.append(named.ask)
            out.last_ply = named.words
        return
    if left is None and NOT_ALL.search(scope) and not any(p.search(scope) for p in PLIES_DEEP) and not _said(LENGTH_DEEP, scope):
        out.asks.append("depth")
        return
    if left is not None:  # what is left sound says the depth, and one said beside it must agree (`_plies_deep`)
        rest = scope
        for pattern in (*LEFT_PLIES, *LEFT_LENGTH, *LEFT_SHARE):
            rest = pattern.sub(" ; ", rest)
        deep = next((m.group(1) for p in PLIES_DEEP if (m := p.search(rest))), None)
        out.depth, out.depth_words = {"left": left[0]}, left[1]
        if deep is not None:
            out.depth["deep"] = int(deep) if deep.isdigit() else pp.COUNT_WORDS[deep]
        elif _said(LENGTH_DEEP, rest):
            out.asks.append("depth")
        return
    for pattern in PLIES_DEEP:
        found = pattern.search(words)
        if found:
            number = found.group(1)
            count = int(number) if number.isdigit() else pp.COUNT_WORDS[number]
            out.depth, out.depth_words = {"plies": count}, f"{count} {'ply' if count == 1 else 'plies'} deep"
            return
    if copied is not None:  # the copy may hold the count alone ("the outer 4 plies")
        counted = re.search(rf"(?<![\w.]){_COUNT}\s+(?:\w+\s+)?(?:plies|ply|layers?)\b", copied)
        if counted:
            number = counted.group(1)
            count = int(number) if number.isdigit() else pp.COUNT_WORDS[number]
            out.depth, out.depth_words = {"plies": count}, f"{count} {'ply' if count == 1 else 'plies'} deep"
            return
    lengths = _said(LENGTH_DEEP, text)
    if len(lengths) == 1:
        number, unit = lengths[0]
        out.depth, out.depth_words = {"mm": number * pp.LENGTH_UNITS[unit]}, f"{pp._measure_words(number, unit, pp.LENGTH_UNITS)} deep"
        return
    share = SHARE_DEEP.search(words)
    if share:
        out.depth, out.depth_words = {"share": SHARES[re.sub(r"\s+", " ", share.group(1))]}, f"{share.group(1)} the thickness deep"
        return
    if NOT_THROUGH.search(words):
        out.asks.append("depth")
        return
    named_again = before is not None and (THE_HOLE.search(text) is not None or out.diameter_words.endswith(" before)"))  # "the hole is 30 mm now": the damage held, no deeper than it was
    if THROUGH.search(words) if copied is not None else (THROUGH.search(text) or (HOLE.search(text) and not named_again)):
        out.depth, out.depth_words = "through", "right through the wall"
        return
    if copied is not None and HOLE.search(copied):
        out.depth, out.depth_words = "through", "right through the wall"
        return
    if before is not None and copied is not None and not (named_again and HOLE.search(copied)):
        bare = re.findall(_N, copied)  # words for a depth that nothing here reads: never the old depth without a word
        if len(bare) == 1 and not re.search(rf"{re.escape(bare[0])}{_U}", text):
            out.no_unit = (bare[0], WORDS["depth"])
            out.asks.append("unit")
        else:
            out.asks.append("depth")
        return
    if before is not None:
        out.depth = before["damage"]["depth"]
        out.depth_words = ("right through the wall" if out.depth == "through" else
                           f"{out.depth.get('plies')} {'ply' if out.depth.get('plies') == 1 else 'plies'} deep")
        out.kept = True
        return
    if out.at_words.startswith("at hole ") or HOLE.search(text):
        out.depth, out.depth_words = "through", "right through the wall"
        return
    out.asks.append("depth")


def _counted(what: str, pattern: re.Pattern, given: dict[str, str], text: str, sentence: str, out: DamageRead) -> int | None:
    """A whole number of the patch as the words write it ("12 steps", "two plies a step"), the step's copy the same."""
    said = _now(lambda words: pp._counts_said(words, pattern), text)
    if len(said) > 1:
        out.reasons.append(f"the sentence gives {WORDS[what]} more than once: {pp._listed([str(s) for s in said])}")
        return None
    copied = given.get(what)
    if copied is not None and not said:
        words = _plain(copied)
        if not re.search(r"\bsteps?\b", words) or (re.search(r"\b(?:ply|plies|layers?)\b", words) is None) != (what == "steps"):
            out.reasons.append(f"nothing in the sentence says {shown(copied, 'that')} is {WORDS[what]}")
            return None
        count, reason = _count(copied, sentence, WORDS[what].removeprefix("the "))
        if reason:
            out.reasons.append(reason)
            return None
        return count
    if copied is not None:
        count, reason = _count(copied, sentence, WORDS[what].removeprefix("the "))
        if reason or count not in said:
            out.reasons.append(f"the sentence gives {WORDS[what]} as {said[0]}, not {shown(copied, 'that')}")
            return None
    return said[0] if said else None


def _patch(given: dict[str, str], text: str, sentence: str, before: dict[str, Any] | None, out: DamageRead) -> None:
    """What the sentence states of the patch, over what the page holds of it."""
    held_patch = {} if before is None or AGAIN.search(text) else dict(before["patch"])
    stated: dict[str, Any] = {}
    steps = _counted("steps", pp.STEPS_SAID, given, text, sentence, out)
    per = _counted("plies_per_step", pp.PLIES_PER_STEP, given, text, sentence, out)
    width, width_words = _value("patch_width", given, text, out, [out.patch_half] if out.patch_half else _now(lambda words: _said(WIDTH_SAID, words), text))
    length, length_words = _value("step_length", given, text, out, _now(lambda words: _said(LENGTH_SAID, words), text))
    if "across_mm" in out.patch_new:
        width, width_words = out.patch_new["across_mm"]
    if "step_length_mm" in out.patch_new:
        length, length_words = out.patch_new["step_length_mm"]
    steps, per = (out.patch_new[key][0] if key in out.patch_new else value for key, value in (("steps", steps), ("plies_per_step", per)))
    # Of two values that fix each other, the one an engineer's change of the plan states stands (see the module).
    now = {"steps": _changed(lambda words: pp._counts_said(words, pp.STEPS_SAID)), "per": _changed(lambda words: pp._counts_said(words, pp.PLIES_PER_STEP)),
           "width": _changed(lambda words: _said(WIDTH_SAID, words)), "length": _changed(lambda words: _said(LENGTH_SAID, words))}
    if now["steps"] and not now["per"]:
        per = None
    elif now["per"] and not now["steps"]:
        steps = None
    if now["width"] and not now["length"]:
        length = None
    elif now["length"] and not now["width"]:
        width = None
    if steps is not None:
        stated["steps"], out.patch_words["steps"] = steps, f"{steps} {'step' if steps == 1 else 'steps'}"
        held_patch.pop("plies_per_step", None)
    if per is not None:
        stated["plies_per_step"], out.patch_words["plies_per_step"] = per, f"{per} {'ply' if per == 1 else 'plies'} a step"
        if steps is None:
            held_patch.pop("steps", None)
    if width is not None:
        stated["across_mm"], out.patch_words["across_mm"] = float(width), f"{width_words} across at its widest cut"
        held_patch.pop("step_length_mm", None)
    if length is not None:
        stated["step_length_mm"], out.patch_words["step_length_mm"] = float(length), f"steps {length_words} long"
        if width is None:
            held_patch.pop("across_mm", None)
    adhesive = _adhesive(given, text, sentence, held_patch.get("adhesive"), out)
    if adhesive:
        stated["adhesive"] = adhesive
    layups = [m.group(0) for m in LAYUP_WRITTEN.finditer(text)]
    if NO_COVER.search(text):
        held_patch.pop("cover", None)
    elif "cover_layup" in given or "cover_overlap" in given or (pp.COVER.search(text) and before is None):
        read = pp.RepairRead()
        angles, words = pp._repair_layup("cover_layup", given, layups, read)
        overlap, overlap_words = _value("cover_overlap", given, text, out)
        out.reasons += read.reasons
        if angles is None and not read.reasons:
            out.asks.append("cover_layup")
        elif overlap is None and not out.reasons:
            out.asks.append("cover_overlap")
        elif angles is not None and overlap is not None:
            stated["cover"] = {"angles_degrees": angles, "overlap_mm": float(overlap)}
            out.patch_words["cover"] = f"cover plies {words} reaching {overlap_words} past the widest cut"
    if out.side is not None:
        stated["cut_from"] = out.side
        held_patch.pop("cut_from", None)
    if held_patch:
        out.kept = True
    out.patch = {**held_patch, **stated}


def _adhesive(given: dict[str, str], text: str, sentence: str, kept: dict[str, Any] | None, out: DamageRead) -> dict[str, Any]:
    """The adhesive the sentence states: a film held here by its name, or its shear modulus and strength, and its thickness; nothing
    where it states none. A name not held here comes with both values, or they are asked back."""
    found: dict[str, Any] = {}
    said = []
    for what, key, words in (("shear_modulus", "shear_modulus_MPa", "shear modulus"), ("shear_strength", "shear_strength_MPa", "shear strength"),
                             ("adhesive_thickness", "thickness_mm", "")):
        value, value_words = _value(what, given, text, out)
        if value is not None:
            found[key] = float(value)
            said.append(f"{words} {value_words}" if words else f"{value_words} thick")
    name = given.get("adhesive_name")
    known = None
    if name is not None:
        if len(name) > pp.MOST_NAME:
            out.reasons.append("its copy of the adhesive's name holds more than its name")
            return {}
        copied = _letters(re.sub(r"\b(?:film|adhesives?|epoxy|the|an?|with|using)\b", " ", name, flags=re.IGNORECASE))
        known = next((full for ident, full in films().items() if copied == _letters(full)), None)
        found["name"] = known or name
        both = {"shear_modulus_MPa", "shear_strength_MPa"} <= set(found)
        if known is None and not both:
            out.asks.append("adhesive")
            out.patch_words["adhesive_asked"] = name
            return {}
    elif not found:
        return {}
    else:
        one = {"shear_modulus_MPa", "shear_strength_MPa"} & set(found)
        if len(one) == 1 and not kept:
            out.asks.append("adhesive")
            return {}
        if kept:
            found = {**kept, **found}
    head = f"{known} film" if known else found.get("name") or "an adhesive"
    out.patch_words["adhesive"] = f"bonded with {head}" + (f" ({', '.join(said)})" if said else "")
    return found


def _halves(given: dict[str, str], text: str, out: DamageRead) -> str:
    """A width told by its half, from the middle of the damage or of the patch to its edge ("reaches 15 mm from its middle in every
    direction", "a 2 in radius"): twice that, for whichever of the two its clause names, the damage where it names none. The words read so
    are taken out of the text returned, since "its middle" is no place on the wall. A half that is not read whole is asked."""
    spans: dict[tuple[int, int], tuple[Decimal, str]] = {}
    for pattern in HALF_SAID:
        for m in pattern.finditer(text):
            if not any(start < m.end() and m.start() < end for start, end in spans):
                spans[m.span()] = (Decimal(m.group(1)), pp.unit_named(m.group(2)))
    halves: dict[str, set[tuple[Decimal, str]]] = {"damage": set(), "patch_width": set()}
    for (start, end), half in spans.items():
        clause = re.split(r"[;,!?]|\.(?!\d)", text[:start])[-1] + text[start:end]
        named = sorted([(m.start(), "damage") for m in THE_DAMAGE.finditer(clause)] + [(m.start(), "patch_width") for m in THE_PATCH.finditer(clause)])
        halves[named[-1][1] if named else "damage"].add(half)
        if "at" in given and _plain(given["at"]) in text[start:end]:
            given.pop("at")
    for what, found in halves.items():
        copied = given.get(what)
        measured = _measures(_plain(copied), pp.LENGTH_UNITS) if copied is not None else []
        if not found:
            at = text.find(_plain(copied)) if copied is not None else -1
            if at >= 0 and HALF.search(re.split(r"[;,!?]|\.(?!\d)", text[at:])[0] + " " + re.split(r"[;,!?]|\.(?!\d)", text[:at])[-1][-NEAR:]) and not FROM.search(_plain(given.get("at", ""))):
                out.asks.append("damage" if what == "damage" else "patch_width")
                given.pop(what)
            continue
        (number, unit), *others = found
        across = number * 2 * pp.LENGTH_UNITS[unit]
        if others or number <= 0 or any(value * pp.LENGTH_UNITS[u] not in (across, across / 2) for _, _, value, u in measured):
            out.asks.append("damage" if what == "damage" else "patch_width")
            given.pop(what, None)
            continue
        words = pp._measure_words(number * 2, unit, pp.LENGTH_UNITS)
        if what == "damage":
            given.pop(what, None)
            out.diameter, out.diameter_words = across, f"{words} ({_written(number)} {unit} from its middle to its edge)"
        else:
            out.patch_half = (number * 2, unit)
            given.pop(what, None)
    out.used += [number for number, _ in spans.values()]
    for start, end in sorted(spans, reverse=True):
        text = f"{text[:start]} {text[end:]}"
    return re.sub(r"\s+", " ", text).strip()


def _about(text: str, start: int, end: int) -> str | None:
    """Which of the two the words from `start` to `end` are of: the last of the damage and the patch their clause names up to them, else the first
    after them in it; None where it names neither."""
    before = re.split(r"[;,!?]|\.(?!\d)", text[:start])[-1] + text[start:end]
    after = re.split(r"[;,!?]|\.(?!\d)", text[end:], maxsplit=1)[0]
    for words, last in ((before, -1), (after, 0)):
        named = sorted([(m.start(), "damage") for m in THE_DAMAGE.finditer(words)] + [(m.start(), "patch") for m in THE_PATCH.finditer(words)])
        if named:
            return named[last][1]
    return None


def _changes(given: dict[str, str], text: str, before: dict[str, Any] | None, offer: pp.Offer, out: DamageRead) -> str:
    """A size told by how much it changes: "10 mm wider", "half again as wide", "2 plies deeper" and "two more steps" are worked out from the damage
    and the patch held, and any other such words ask for the new value. None of them is read as the value itself, and the damage is not worked
    again as it was. The words read are taken out of the text returned."""
    if before is None:
        return text
    was, depth = Decimal(repr(float(before["damage"]["diameter_mm"]))), before["damage"]["depth"]
    plies = depth.get("plies") if isinstance(depth, dict) else None
    told: list[tuple[tuple[int, int], str, size_changes.Change]] = []
    for one in size_changes.changes(text):
        about = _about(text, *one.span)
        if one.what in ("steps", "plies a step") or one.what == "long" and THE_PATCH.search(text):
            about = "patch"
        elif about is None and (not before["repaired"] or one.what == "deep"):
            about = "damage"
        if about is None:
            given.pop("damage", None)
            given.pop("patch_width", None)
            out.whose = ("", *_widths(before))
            out.asks.append("whose")
            return text
        both = re.search(r"\bboth\b", text) and THE_DAMAGE.search(text) and THE_PATCH.search(text) and one.what == "across" and before["repaired"]
        told += [(one.span, about, one)] if not both else [(one.span, "damage", one), (one.span, "patch", one)]  # "the damage and the patch both 10 mm wider"
    spans = []

    def new(old: Decimal, one: size_changes.Change) -> Decimal | None:
        size = old * one.times if one.times is not None else old + one.by * (pp.LENGTH_UNITS[pp.unit_named(one.unit)] if one.unit else 1)
        return size if size > 0 else None

    across = [t for t in told if t[1] == "damage" and t[2].what in ("across", "long")]
    if len(across) == 1:
        size = new(was, across[0][2])
        if size is not None:
            out.diameter, out.diameter_words = size, f"{pp._mm(float(size))} mm ({pp._mm(float(was))} mm before)"
            spans.append(across[0][0])
    if out.diameter is not None or len(across) > 1:
        given.pop("damage", None)
        if len(across) > 1:
            out.asks.append("damage")
    if any(t[2].what == "size" and t[1] == "damage" for t in told):
        given.pop("damage", None)
        out.asks.append("damage")
    counted = [m for pattern in DEEPER_BY for m in pattern.finditer(text) if _about(text, *m.span()) != "patch"]
    deep = [t for t in told if t[1] == "damage" and t[2].what == "deep"]
    if len({m.start() for m in counted}) == 1 and plies and not deep:
        m = counted[0]
        number = next(g for g in m.groups() if g and (g.isdigit() or g in pp.COUNT_WORDS))
        count = int(number) if number.isdigit() else pp.COUNT_WORDS[number]
        now = plies + (-count if m.groupdict().get("less") else count)
        if now > 0:
            out.depth, out.depth_words = {"plies": now}, f"{now} {'ply' if now == 1 else 'plies'} deep ({plies} before)"
            out.held_side = depth.get("from")
            spans.append(m.span())
    elif len(deep) == 1 and plies and not counted:
        span, _, one = deep[0]
        sizes = [float(p.get("thickness_mm") or 0) for p in _region(before["damage"]["wall"], offer.setup)]
        sizes = sizes[::-1] if depth.get("from") == "side_b" else sizes
        if one.times is not None and (now := plies * one.times) == int(now) and now > 0:
            out.depth, out.depth_words = {"plies": int(now)}, f"{int(now)} {'ply' if now == 1 else 'plies'} deep ({plies} before)"
        elif one.unit and len(sizes) >= plies and (size := new(Decimal(repr(round(sum(sizes[:plies]), 6))), one)) is not None and size < Decimal(repr(sum(sizes))):
            out.depth, out.depth_words = {"mm": size}, f"{pp._mm(float(size))} mm deep ({plies} plies before)"
        if out.depth is not None:
            out.held_side = depth.get("from")
            spans.append(span)
    if out.depth is not None:
        given.pop("depth", None)
    for span, about, one in told:
        if about != "patch":
            continue
        key, what = {"across": ("across_mm", "patch_width"), "long": ("step_length_mm", "step_length"), "steps": ("steps", "steps"),
                     "plies a step": ("plies_per_step", "plies_per_step")}.get(one.what, ("", ""))
        old = before["patch"].get(key)
        size = new(Decimal(repr(old)), one) if old is not None and key not in out.patch_new else None
        if size is None or not one.unit and one.times is not None and key in ("steps", "plies_per_step") and size != int(size):
            out.asks.append("change")
            continue
        count = key in ("steps", "plies_per_step")
        out.patch_new[key] = (int(size) if count else size, f"{int(size)} {{}} ({old} before)" if count else f"{pp._mm(float(size))} mm ({pp._mm(float(old))} mm before)")
        given.pop(what, None)
        spans.append(span)
    for start, end in sorted(set(spans), reverse=True):
        out.used += [Decimal(n) for n in re.findall(_N, text[start:end])]
        text = f"{text[:start]} ; {text[end:]}"
    text = re.sub(r"\s+", " ", text).strip()
    if any(_about(text, *m.span()) == "patch" for m in CHANGED_PATCH.finditer(text)):
        out.asks.append("change")
    measured = "damage" in given and re.search(rf"\bto\s+{re.escape(_plain(given['damage']))}|{_N}{_U}\s*(?:across|wide|(?:in\s+)?diam)", text)
    if out.diameter is None and not measured and not any(p.search(text) for p in HALF_SAID) and any(_about(text, *m.span()) != "patch" and not re.match(r"\s+(?:patch|repair|steps?)\b", text[m.end():])
                                                                                                    for m in CHANGED_WIDTH.finditer(text)):
        if "damage" in given or not THE_PATCH.search(text) or THE_DAMAGE.search(text):
            out.asks.append("damage")
    if (out.depth is None and CHANGED_DEPTH.search(text) and _left_sound(text) is None and named_plies.read(text) is None and not _said(LENGTH_DEEP, text) and not THROUGH.search(text)
            and not any(p.search(CHANGED_DEPTH.sub(" ; ", text)) for p in PLIES_DEEP)):
        out.asks.append("depth")
    return text


def _widths(before: dict[str, Any] | None) -> tuple[str, str]:
    """How wide the damage and the patch are now, as a question says it; nothing for one the page holds no width of."""
    sizes = (None, None) if before is None else (before["damage"]["diameter_mm"], before["patch"].get("across_mm"))
    damage, patch = (f", {pp._mm(float(size))} mm now" if size else "" for size in sizes)
    return damage, patch


def _whose(given: dict[str, str], text: str, before: dict[str, Any] | None, out: DamageRead) -> None:
    """A new width whose words name neither the damage nor the patch ("make it 5 in across"), or only the other one of the two, where the part has both:
    asked, never taken for the one the step gives it to. Not where the words write how wide one of them is now, which says it."""
    change = _plain(change_words())
    for what, own, value in (("damage", THE_DAMAGE, out.diameter), ("patch_width", THE_PATCH, out.patch.get("across_mm"))):
        copied = _plain(given.get(what, ""))
        if not copied or value is None or what == "damage" and ({"at", "depth"} & set(given)):  # said beside where or how deep the damage is
            continue
        changed = bool(change) and copied in change
        if before is None and not changed or before is not None and not before["repaired"] and not changed:
            continue
        words = change if changed else text
        sizes = {} if before is None else {"damage": before["damage"]["diameter_mm"], "patch_width": before["patch"].get("across_mm")}
        rest = words.replace(copied, " ", 1)
        written = [float(number * pp.LENGTH_UNITS[unit]) for _, _, number, unit in _measures(rest, pp.LENGTH_UNITS)]
        if own.search(words) or sizes.get(what) and any(abs(size - float(sizes[what])) <= 0.005 * float(sizes[what]) for size in written):
            continue
        out.whose = (copied, *_widths(before))
        out.asks.append("whose")
        return


_IN_DIGITS = frozenset(TABLES) | {"at", "depth"}  # a count and a name are held to the sentence as written


def read_step(args: dict[str, Any], sentence: str, offer: pp.Offer, quote: str, others: list[str]) -> DamageRead:
    """A damage step's values held to the sentence, over the damage and patch the page holds."""
    out = DamageRead()
    text = size_changes.in_digits(pp.repair_text(sentence, quote, others))
    before = offer.damaged
    given, out.reasons = _copies(args.get("quantities"), sentence)
    given = {what: size_changes.in_digits(_plain(copied)) if what in _IN_DIGITS else copied for what, copied in given.items()}
    text, given = OF_ALL.sub(r"\1 ", text), {what: OF_ALL.sub(r"\1 ", copied) if what == "depth" else copied for what, copied in given.items()}  # "5 of the 16 plies" is 5
    _wall(args, text, offer, before, out)
    text = _changes(given, text, before, offer, out)
    text = _halves(given, text, out)
    if out.diameter is None and "damage" not in out.asks:
        out.diameter, out.diameter_words = _value("damage", given, text, out)
    if out.wall is not None:
        _side(args, text, offer, before, out)
        _place(args, given, text, offer, before, out)
    if out.diameter is None and "damage" not in given and "damage" not in out.asks:
        if before is not None:
            out.diameter = Decimal(repr(float(before["damage"]["diameter_mm"])))
            out.diameter_words, out.kept = f"{pp._mm(float(out.diameter))} mm", True
        else:
            out.asks.append("damage")
    _depth(given, text, before, out)
    if whole_message.keeps(text) or KEPT_AS_IS.search(text):  # "keep the patch as it is", "everything else as is": what stays, not a part left with no patch
        text = AS_IS.sub(" ", text)
    out.repaired = not (NO_PATCH.search(text) and len(A_PATCH.findall(text)) <= len(NO_PATCH.findall(text)))
    if out.repaired and not {"change", "whose"} & set(out.asks):
        _patch(given, text, sentence, before, out)
        _whose(given, text, before, out)
    return out


def _region(wall: str, setup: dict[str, Any]) -> list[dict[str, Any]]:
    region = next((r for r in setup.get("regions") or [] if isinstance(r, dict) and wall in (r.get("walls") or [])), None)
    return [p for p in (region or {}).get("plies") or [] if isinstance(p, dict)]


def _plies_deep(read: DamageRead, setup: dict[str, Any], offer: pp.Offer) -> None:
    """A depth given as a length or a share of the thickness, in the wall's own plies from the side it is on: every ply it reaches into
    is damaged. Then the side of a partial damage: the one said, or side A, said so."""
    plies = _region(read.wall, setup)
    side = read.side or (read.depth.get("from") if isinstance(read.depth, dict) else None) or read.held_side
    if isinstance(read.depth, dict) and "named" in read.depth:
        found = named_plies.depth(read.depth["named"], len(plies), side, read.side is not None, read.held_side)
        if isinstance(found, str):
            read.asks.append(found)
            return
        count, side = found
        if read.held_side is not None and side != read.held_side and read.side is None:
            read.asks.append("side")
            return
        read.side = read.side or (side if read.held_side is None and read.depth["named"].first not in (None, 1) else None)
        words = "" if read.depth_words == f"{count} {'ply' if count == 1 else 'plies'}" else f" ({read.depth_words} of the wall's {len(plies)})"
        read.depth, read.depth_words = {"plies": count}, f"{count} {'ply' if count == 1 else 'plies'} deep{words}"
    if isinstance(read.depth, dict) and "left" in read.depth:
        sound, total = read.depth["left"], len(plies)
        if "plies" in sound:
            kept = sound["plies"]
        else:  # a ply only partly sound is damaged
            sizes = [float(p.get("thickness_mm") or 0) for p in (plies if side == "side_b" else plies[::-1])]
            most = float(sound["mm"]) if "mm" in sound else float(sound["share"]) * sum(sizes)
            kept = next((n for n in range(total, -1, -1) if sum(sizes[:n]) <= most + 1e-6), 0)
        if not 0 < kept < total or read.depth.get("deep") not in (None, total - kept):
            read.asks.append("depth")
            return
        read.depth = {"plies": total - kept}
        read.depth_words = f"{total - kept} of the wall's {total} plies deep ({read.depth_words})"
    if isinstance(read.depth, dict) and plies:
        through = [float(p.get("thickness_mm") or 0) for p in (plies if side != "side_b" else plies[::-1])]
        if "share" in read.depth or "mm" in read.depth:
            deep = float(read.depth["mm"]) if "mm" in read.depth else float(read.depth["share"]) * sum(through)
            count, reached = 0, 0.0
            while count < len(through) and reached < deep - 1e-6:
                reached += through[count]
                count += 1
            read.depth = {"plies": count}
            read.depth_words += f", which reaches into {count} of the wall's {len(plies)} plies"
        if read.depth.get("plies", 1) < 1:
            read.asks.append("depth")
            return
        if read.depth.get("plies") == len(plies):
            read.depth, read.depth_words = "through", f"through all {len(plies)} plies"
        else:
            read.depth = {"plies": read.depth["plies"], "from": side or "side_a"}
            chosen = (", the side it was on" if side and read.side is None else "") if side else ", the software's choice as the sentence names no side"
            read.side_words = f" from {_face(side or 'side_a', read, offer)}{chosen}"
            read.patch.pop("cut_from", None)  # a partial damage is cut from its own side
            for key in ("steps", "plies_per_step"):  # kept from a deeper damage: suggested again, as no step is cut in plies that are sound
                if key not in read.patch_words and read.patch.get(key, 0) > read.depth["plies"]:
                    read.patch.pop(key)


def patch_alone(sentence: str, offer: pp.Offer) -> str | None:
    """The sizes of the patch a sentence states when it says nothing else, in its own words ("2 steps"), while the page holds a damaged
    part they can be of: "use 2 steps" is then a change of that part's patch, and a question back of what the steps are asks for what
    the page shows. None with no damaged part held, or where any other word or number stands beside them, so what else it may say is
    left to the planner."""
    if offer.damaged is None or TOOL not in pp.tools_on_offer(offer):
        return None
    text = REPLACED.sub(" ", FROM_TO.sub(r"\3\2", _plain(sentence)))
    sizes: list[list[int]] = []  # where the sizes stand, those that share words ("3 steps, each 10 mm") as one
    for start, end in sorted(match.span() for pattern in (pp.STEPS_SAID, pp.PLIES_PER_STEP, *WIDTH_SAID, *LENGTH_SAID) for match in pattern.finditer(text)):
        if sizes and start < sizes[-1][1]:
            sizes[-1][1] = max(sizes[-1][1], end)
        else:
            sizes.append([start, end])
    left = "".join(" " if any(start <= at < end for start, end in sizes) else letter for at, letter in enumerate(text))
    if not sizes or any(word not in BESIDE for word in re.findall(r"[^\W_]+", left)):
        return None
    return pp._listed([text[start:end].strip() for start, end in sizes])


def which_hole(sentence: str, offer: pp.Offer) -> str | None:
    """The question asked back where "the hole" given a new size or place may be the damage worked or a hole drawn in the part (ADR-0237
    amendment 9), each named by its size: neither is guessed. None with no damage held or no other hole, and where the words tell them
    apart: they say damage, name the hole by its number or its side, or write the damage's size as it is ("4 in now, not 3.5 in") and no
    drawn hole has it."""
    if offer.damaged is None:
        return None
    text = _plain(decimal_points(sentence))
    if TOLD_APART.search(text) or not any(pattern.search(text) for pattern in HOLE_ANEW):
        return None
    damage = offer.damaged["damage"]
    here = [float(v) for v in damage["at_mm"]]
    drawn = [hole.length_mm / math.pi for wall in offer.walls.values() for hole in wall.holes
             if not (hole.centre_mm is not None and math.dist(hole.centre_mm, here) <= 1e-3 * float(damage["diameter_mm"]))]
    if not drawn:
        return None
    across = float(damage["diameter_mm"])
    sizes = [float(Decimal(m.group(1)) * pp.LENGTH_UNITS[pp.unit_named(m.group(2))]) for m in re.finditer(_LENGTH, text)]

    def written(size: float) -> bool:
        return any(abs(value - size) <= 0.005 * size for value in sizes)

    round_ones = sorted({round(size, 3) for size in drawn if size > 0})  # one that is not round is held with no size
    if written(across) and not any(written(size) for size in round_ones):
        return None
    others = f" ({pp._listed([f'{pp._mm(size)} mm' for size in round_ones[:4]])} across)" if round_ones else ""
    return f"Which hole is it: the damage, {pp._mm(across)} mm across, or a hole drawn in the part{others}?"


def stages_known(sentence: str, offer: pp.Offer, answered: bool = False) -> Any | None:
    """What code lists for a sentence on the damaged part the page holds, with no call to the model that lists a request's stages: the one
    stage of a sentence that says only a size of the patch (`patch_alone`), for the repair service to plan; that model is told that the
    part has a damage and a patch and not what they are, and asked back what "2 steps" are of. Or the question which hole is meant
    (`which_hole`), unless the sentence already carries the answer to a question (`answered`). None for any other sentence."""
    from . import orchestrator
    asked = None if answered else which_hole(sentence, offer)
    if asked is not None:
        return orchestrator.Staged("question", question=asked)
    if patch_alone(decimal_points(sentence), offer) is None:
        return None
    return orchestrator.one_stage(["repair"], "Change the step patch of the damaged part", sentence, "part")


def question(read: DamageRead, offer: pp.Offer) -> str | None:
    """The question asked back for what the run needs and the sentence does not give, once, in the server's words."""
    asks = list(dict.fromkeys(read.asks))
    if not asks:
        return None
    if "change" in asks:
        return "Those words say how much the patch changes. What is the new size itself: how many steps, how long each one is, or how wide the whole patch is?"
    if "whose" in asks and read.whose is not None:
        size, damage, patch = read.whose
        if not size:
            return f"Is it the damage{damage}, or the patch{patch}, whose width changes by that much?"
        return f"Is {size} the new width of the damage{damage}, or of the patch{patch}?"
    if "unit" in asks and read.no_unit is not None:
        return f"What is the {read.no_unit[0]} the words give for {read.no_unit[1]}: which unit is it in, or is it a count of plies?" if read.no_unit[1] == WORDS["depth"] else (
            f"Which unit is the {read.no_unit[0]} in that the words give for {read.no_unit[1]}?")
    if asks == ["last ply"]:
        return f"Does the damage cut ply {read.last_ply} as well, or stop above it?"
    if asks == ["patch_width"]:
        return "How wide is the whole patch, from edge to edge, with its unit?"
    if asks == ["wall"] and read.fits:
        return f"Damage is worked in one wall, and the sentence's words fit {pp._id_words(read.fits)}: which one is it in?"
    if asks == ["adhesive"]:
        name = read.patch_words.get("adhesive_asked")
        return (f"{name} is not one of the film adhesives held here ({', '.join(films().values())}): what are its shear modulus and its shear strength?"
                if name else "The patch's adhesive needs both its shear modulus and its shear strength: what is the other one, or which adhesive is it?")
    if asks == ["cover_layup"] or asks == ["cover_overlap"] or set(asks) == {"cover_layup", "cover_overlap"}:
        return "What are the cover plies' layup, and how far do they reach past the widest cut?"
    items = [ASKS[ask] if ask != "wall" or not read.fits else f"which of {pp._id_words(read.fits)} the damage is in"
             for ask in ("wall", "damage", "at", "depth", "side") if ask in [("depth" if a == "last ply" else a) for a in asks]]
    if not items:
        return "What are the patch's values that are missing: its adhesive's shear modulus and shear strength, or its cover plies' layup and overlap?"
    lead = f"The words measure the damage's place from \"{read.at_from}\", which I can't take as an edge of the part. " if read.at_from and "at" in asks else ""
    return f"{lead}To work the load the part still carries I need {pp._listed(items)}: {'what is it' if len(items) == 1 else 'what are they'}?"


def settle(read: DamageRead, setup: dict[str, Any], offer: pp.Offer) -> dict[str, Any]:
    """What the page sends to `POST /v1/part-damages`, on the setup the plan leaves."""
    _plies_deep(read, setup, offer)
    damage = {"wall": read.wall, "at_mm": [round(float(v), 6) for v in read.at], "diameter_mm": round(float(read.diameter), 6), "depth": read.depth}
    return {"damage": damage, **({"patch": read.patch} if read.repaired and read.patch else {}), "repaired": read.repaired}


def line(read: DamageRead, sentence: str, offer: pp.Offer) -> str:
    """The step's line, short first: the damage as read, then what is worked, the patch's stated values and the ones left to the
    software, and what the run rests on."""
    wall = pp._walls_words([read.wall], sentence, offer)
    lead = f"Damage in {wall}: {read.diameter_words} across, {read.depth_words}{read.side_words}, centred {read.at_words}."
    if not read.repaired:
        return f"{lead} Work the load the part carries undamaged and with the damage, with no patch. {BASIS.split(' Not the ')[0]}"
    words, patch = read.patch_words, read.patch
    said = [words[key] for key in ("steps", "plies_per_step", "step_length_mm", "across_mm", "adhesive", "cover") if key in words]
    said += [f"cut from {_face(patch['cut_from'], read, offer)}"] if read.side is not None and "cut_from" in patch else []
    kept = []
    if "steps" in patch and "steps" not in words:
        kept.append(f"{patch['steps']} steps")
    if "plies_per_step" in patch and "plies_per_step" not in words:
        kept.append(f"{patch['plies_per_step']} plies a step")
    if "step_length_mm" in patch and "step_length_mm" not in words:
        kept.append(f"steps {pp._mm(patch['step_length_mm'])} mm long")
    if "across_mm" in patch and "across_mm" not in words:
        kept.append(f"{pp._mm(patch['across_mm'])} mm across at its widest cut")
    if "adhesive" in patch and "adhesive" not in words:
        kept.append(f"its adhesive{' ' + str(patch['adhesive']['name']) if isinstance(patch['adhesive'], dict) and patch['adhesive'].get('name') else ''}")
    if "cover" in patch and "cover" not in words:
        kept.append("its cover plies")
    if "cut_from" in patch and read.side is None:
        kept.append(f"cut from {_face(patch['cut_from'], read, offer)}")
    left = [name for name, there in (("the number of steps", "steps" in patch or "plies_per_step" in patch),
                                     ("their length", "step_length_mm" in patch or "across_mm" in patch),
                                     ("the adhesive", "adhesive" in patch)) if not there]
    inside = "; ".join([", ".join(said)] * bool(said) + [f"kept from before: {', '.join(kept)}"] * bool(kept))
    stated = f" ({inside})" if inside else ""
    suggested = f" The software suggests {pp._listed(left)} from the load at the damage and says why." if left else ""
    return (f"{lead} Work the load the part carries undamaged, with the damage, and with a step patch{stated}.{suggested} {BASIS}")
