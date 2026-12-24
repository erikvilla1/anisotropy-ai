"""A number read whole from an engineer's sentence, before any model or check reads it (ADR-0139 amendment 9)."""

from __future__ import annotations

import re
from decimal import Decimal

# a number written with a gap in its thousands ("1 500 Pa") or as a fraction ("1 1/2 kN", "3/4 in"), and the unit after it (ADR-0139
# amendment 9). Only a unit makes it one: "0/90" is a layup, "h/4" a height, "ply 2 150 mm" two numbers.
_GAP = "[ \\u00a0\\u2009\\u202f]"
_MEASURED = (r"(?=\s*-?\s*(?:k?N|MN|[kMG]?Pa|[kM]si|psi|lbf?s?|kips?|kgf|kg|m?bar|atm|mm|cm|m|in|inch(?:es)?|ft|mils?|g|pounds?|newtons?"
             r"|(?:milli|centi)?met(?:re|er)s?|\")(?![A-Za-z])(?!\s+the\b))")
_COUNTED = r"(?!\s*-?\s*[A-Za-z\"/²^0-9]+\s+(?:deep\s+)?(?:loads|forces|pulls|pushes|weights|moments|holes|steps|plies|layers|bolts|pads|strips)\b)"
# a figure that numbers a thing is no part of the number after it ("step 2 1/2 in"), unless every one is meant ("each step 1 1/2 in")
_NUMBERED = (r"(?:(?<=\beach step )|(?<=\bevery step )|(?<=\bper step )|(?<!\b[Ss]tep )(?<!\b[Pp]ly )(?<!\b[Ll]ayer )(?<!\b[Cc]ase )(?<!\b[Hh]ole )"
             r"(?<!\b[Ww]all )(?<!\b[Ee]dge )(?<!\b[Pp]lies )(?<!\b[Pp]lies \d and )(?<!\b[Ss]teps \d and ))")
_SPACED = re.compile(rf"(?<![\w.,/:^+-]){_NUMBERED}([1-9]\d{{0,2}}(?:{_GAP}\d{{3}})+)(?![\d/]|{_GAP}\d)(?=(?:\.\d+)?{_MEASURED[3:-1]}){_COUNTED}")
_FRACTION = re.compile(rf"(?<![\w.,/^]){_NUMBERED}(?:(?P<whole>\d+)(?:{_GAP}+|{_GAP}?-{_GAP}?))?(?P<top>\d+){_GAP}?[/⁄]{_GAP}?(?P<bottom>2|3|4|5|6|8|10|12|16|32|64)(?![\d/.]){_MEASURED}")
_VULGAR = {"½": "1/2", "¼": "1/4", "¾": "3/4", "⅛": "1/8", "⅜": "3/8", "⅝": "5/8", "⅞": "7/8", "⅓": "1/3", "⅔": "2/3"}
# a length divided in words ("x = 20 in / 2"): the place it says. Never a load shared, nor a share of things counted ("100 mm / 4 plies").
_DIVIDED = re.compile(rf"(?<![\w.,/^])(\d+(?:\.\d+)?)({_GAP}?(?:mm|cm|m|in)){_GAP}?/{_GAP}?([2-9]|10)(?![\w./]|{_GAP}*(?:mm|cm|m|in|plies|ply|holes?|steps?|edges?|sides?|layers?|parts?)\b)")


def _plain_digits(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _divided(top: Decimal, bottom: Decimal) -> str | None:
    """A quotient in plain digits where it ends within six decimals; None where it does not (1/3), so nothing is rounded unsaid."""
    if not bottom:
        return None
    value = top / bottom
    return _plain_digits(value) if value == round(value, 6) else None


# a power of ten in raised figures ("5×10⁻⁶", "10⁷"), and one whose raised figures came down to the line when it was pasted ("5x10-6 in/in/°F"), read
# only before a strain or a "per", where "10-6" is no range
_RAISED = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")
_RAISED_POWER = re.compile(r"((?<=\d)\s*[x×*·]\s*10|(?<![\w.,])10)([⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]{1,2})")
_FALLEN_POWER = re.compile(r"(?<=\d)(\s*[x×*·]\s*10)\s?([-−]\d{1,2})(?=\s*(?:/\s*(?:°|º|deg|[CFK]\b)|per\s|(?:in|mm|cm|m)\.?\s*/\s*(?:in|mm|cm|m)\b|strain|1\s*/))")


def powers_of_ten(sentence: str) -> str:
    """The sentence with every power of ten written one way, "5x10^-6", which `number_of` reads as one number with what it multiplies."""
    out = _RAISED_POWER.sub(lambda m: f"{m[1]}^{m[2].translate(_RAISED)}", sentence)
    return _FALLEN_POWER.sub(lambda m: f"{m[1]}^{m[2].replace('−', '-')}", out)


def whole_numbers(sentence: str, fractions: bool = True) -> str:
    """The sentence with a power of ten written one way (`powers_of_ten`), a number's thousands closed up ("1 500 Pa" as "1500 Pa") and, with `fractions`, a fraction of a unit or a length
    divided by a count worked out where it ends ("1 1/2 kN" as "1.5 kN", "20 in / 2" as "10 in"): what every planner's model is shown and
    what its checks read, so a value is read whole or not at all (ADR-0139 amendment 9). A fraction that does not end stays as written."""
    out = _SPACED.sub(lambda m: re.sub(_GAP, "", m.group(1)), powers_of_ten(sentence))
    if not fractions:
        return out

    def worked(found: re.Match[str]) -> str:
        whole, top, bottom = int(found["whole"] or 0), int(found["top"]), int(found["bottom"])
        # "2 1/4 in holes" may be two holes of 1/4 in: the count is left beside the fraction
        counted = found["whole"] and re.match(_COUNTED, sentence_now[found.end():]) is None
        value = _divided(Decimal(top if counted else whole * bottom + top), Decimal(bottom))
        if value is None or not 0 < top < bottom:  # "90/45" and "0/90" are plies' angles
            return found.group()
        return f"{found['whole']} {value}" if counted else value

    sentence_now = re.sub(rf"(\d?)([{''.join(_VULGAR)}])", lambda m: f"{m[1]} {_VULGAR[m[2]]}" if m[1] else _VULGAR[m[2]], out)
    if re.search(_FRACTION, sentence_now) is None:
        sentence_now = out
    out = _FRACTION.sub(worked, sentence_now)
    return _DIVIDED.sub(lambda m: f"{v}{m[2]}" if (v := _divided(Decimal(m[1]), Decimal(m[3]))) else m.group(), out)
