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


# ---------------------------------------------------------------------------------------- the sizes bolts are named by (ADR-0236 amendment 7)

_BOLT = r"(?:bolts?|fasteners?|rivets?|pins?|screws?|studs?|holes?|hi-?loks?)"
# an inch thread, by its size and its threads to the inch ("1/4-20 UNC"): only the pairs the unified series has, so that "1/4-20" is never a range
_THREADS = {"1/4": "20|28|32", "5/16": "18|24|32", "3/8": "16|24|32", "7/16": "14|20", "1/2": "13|20", "9/16": "12|18", "5/8": "11|18", "3/4": "10|16", "7/8": "9|14"}
_INCH_THREAD = re.compile("|".join(rf"(?<![\w./-]){size}\s?[-–]\s?(?:{per})(?![\w./]|-\d)" for size, per in _THREADS.items()))
# a numbered thread ("#10-32"), whose diameter is 0.060 in and 0.013 in more for each number; a rivet's number counts otherwise
_NUMBERED_THREAD = re.compile(r"(?:#|\b[Nn]o\.?\s?)(\d{1,2})(?:\s?[-–]\s?(?:24|28|32|36|40)\b|(?=\s+(?:\w+\s+)?screws\b))")
# a fraction right before what it sizes, with no unit ("3/16 rivets"): inches, as such a size always is
_BARE_FRACTION = re.compile(rf"(?<![\w./-])(?<!\d\s)([1357]|9|11|13|15)/(4|8|16|32)(?=[\s-]+(?:(?:dia(?:meter|\.)?|steel|titanium|alumin(?:i?um)|solid|blind|countersunk)\s+)?{_BOLT}\b)")
_PARTS = {"half": 2, "third": 3, "quarter": 4, "eighth": 8, "sixteenth": 16, "thirty-second": 32}
_TOPS = {"one": 1, "three": 3, "five": 5, "seven": 7, "nine": 9, "eleven": 11, "thirteen": 13, "fifteen": 15}
_INCH = r"(?:\s*-\s*|\s+)(?:of\s+an?\s+|an\s+)?inch(?:es)?\b"
# "three-eighths inch", "three quarters of an inch"; "three quarter inch bolts" may be three bolts, and is left as it stands
_WORD_FRACTION = re.compile(rf"(?<!\band\s)(?<!\band\sa\s)\b(?:({'|'.join(_TOPS)})(?:-(half|quarter|eighth|sixteenth|thirty-second)s?|\s+(quarter|eighth|sixteenth|thirty-second)s))({_INCH})", re.I)
_ONE_PART = re.compile(rf"(\ban?\s+)?(?<!\band\s)(?<!\band\sa\s)(?<!\band\san\s)(?<!-)\b(?<!\bthree\s)(?<!\bfive\s)(?<!\bseven\s)(half|quarter|eighth|sixteenth)({_INCH})", re.I)
_MIXED = re.compile(r"\b(?:(?P<n>one|two|three|four|five|six)\s+and\s+(?:(?:an?|one)[\s-]+(?P<of>half|quarter|eighth)|(?P<top>three|five|seven)[\s-]+(?P<ofs>quarter|eighth)s)(?:\s*-\s*|\s+)inch(?:es)?\b"
                    r"|an?\s+inch\s+and\s+(?:an?\s+(?P<of1>half|quarter|eighth)|(?P<top1>three|five|seven)[\s-]+(?P<ofs1>quarter|eighth)s))\b", re.I)
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_SOME_DIAMETERS = re.compile(rf"(?<!s of )\b({'|'.join(_WORDS)})(\s+and\s+a\s+half)?(?=\s+(?:(?:bolt|fastener|rivet|pin|hole)\s+)?diameters?\b)", re.I)
_DOUBLE_PRIME = re.compile(r"(?<=\d)\s?[\"″”](?![A-Za-z0-9])")


def fastener_sizes(sentence: str) -> str:
    """The sentence with every size a bolt goes by in words or by its inch thread written as a length: "1/4-20 bolts" and "quarter inch bolts" as
    "0.25 in bolts", "#10-32" as "0.19 in" and "three diameters" as "3 diameters". A size that could be read two ways ("three
    quarter inch bolts") stays as written. What a bolted joint's model is shown and its checks read; reading it twice changes nothing."""

    def inches(value: Decimal) -> str:
        return f"{_plain_digits(value)} in"

    out = _INCH_THREAD.sub(lambda m: inches(Decimal(m[0].split("/")[0]) / Decimal(re.match(r"\d+", m[0].split("/")[1])[0])), sentence)
    out = _NUMBERED_THREAD.sub(lambda m: inches(Decimal("0.060") + Decimal("0.013") * int(m[1])) if int(m[1]) <= 12 else m[0], out)
    out = _BARE_FRACTION.sub(lambda m: inches(Decimal(m[1]) / Decimal(m[2])) if int(m[1]) < int(m[2]) else m[0], out)
    out = _worded(out)
    return _SOME_DIAMETERS.sub(lambda m: f"{_WORDS[m[1].lower()]}{'.5' if m[2] else ''}", out)


def _worded(sentence: str) -> str:
    """The sentence with each fraction of an inch written in words as a length: "a quarter inch" as "0.25 in"."""

    def inches(value: Decimal) -> str:
        return f"{_plain_digits(value)} in"

    def part(top: str, of: str) -> str | None:
        value = _divided(Decimal(_TOPS[top.lower()]), Decimal(_PARTS[of.lower()]))
        return None if value is None else f"{value} in"

    out = _MIXED.sub(lambda m: inches(_WORDS[(m["n"] or "one").lower()] + Decimal(_TOPS[(m["top"] or m["top1"] or "one").lower()]) / _PARTS[(m["of"] or m["ofs"] or m["of1"] or m["ofs1"]).lower()]), sentence)
    out = _WORD_FRACTION.sub(lambda m: part(m[1], m[2] or m[3]) or m[0], out)
    return _ONE_PART.sub(lambda m: f"{'' if re.search(r'an?\s+inch', m[3], re.I) else m[1] or ''}{_divided(Decimal(1), Decimal(_PARTS[m[2].lower()]))} in", out)


def worded_inches(sentence: str) -> str:
    """The sentence with a length in words or with an inch mark written in figures ("a quarter inch long", 0.25"), as a bonded joint's is read. A
    fraction of an inch that could be a count of things ("three quarter inch plates") stays as written."""
    return inch_marks(_worded(sentence))


def inch_marks(sentence: str) -> str:
    """The sentence with each inch mark after a number written as its unit (0.25" as 0.25 in); one that opens a quotation is left as it stands."""
    return sentence if re.search(r"(?:^|[\s(])[\"“]\S", sentence) else _DOUBLE_PRIME.sub(" in", sentence)


# a metric thread, whatever is written after its size: M8, M8x1.25, M8 x 1.25 x 30, M8-1.25, M8s. "M20 MPa" is none.
_METRIC = re.compile(r"\bM(\d{1,2}(?:\.\d)?)(?![\d.]*\d)(?=\s*[x×*-]\s*\d|s?\b)(?!\s*(?:k|M|G)?(?:Pa|N)\b)")


def metric_threads(sentence: str) -> list[float]:
    """The diameters of the metric threads a sentence names, in millimetres, once each."""
    return list(dict.fromkeys(float(found[1]) for found in _METRIC.finditer(sentence)))
