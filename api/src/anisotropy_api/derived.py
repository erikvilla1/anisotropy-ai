"""A value the statement does not write but fixes by a simple relation of values it does write (ADR-0207, proposed).

The model never does the arithmetic. It names the stated quantities by quotes of the statement and the relation between them; this
module, a small fixed set of relations, computes the value at full precision and writes the line the plan shows for approval,
"h = 100 mm / 10 = 10 mm". The relations are a ratio and a size ("a/h = 10" with "a = 100 mm"), a total over a count ("2 mm" over
"16 plies") and a percentage of a value ("15 %" of "8 kN"). Each input is one number the statement writes, quoted as written; a value
derived here feeds another only by the name of a line already shown (`known`). A ratio's direction is read from the names it writes and
the size's own name; when the words do not say which side a ratio divides, the engineer is asked, never guessed for."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext
from typing import Any

from .proposals import _NUMBER, MAX_QUOTE, _plain, unit_named

# The relations and the inputs each takes, by the name the model gives each quote.
INPUTS: dict[str, tuple[str, ...]] = {"ratio": ("ratio", "size"), "share": ("total", "count"), "percent": ("percent", "value")}
RELATION_WORDS = {
    "ratio": "a ratio of two named sizes and one of the sizes: the other size",
    "share": "a total over a count: one of the count's equal parts",
    "percent": "a percentage of a value",
}
PRECISION = 34  # digits the value is computed to
KEPT_DIGITS = 12  # significant digits the value keeps for the row it fills
SHOWN_DIGITS = 6  # significant digits a line shows of a value that does not end within KEPT_DIGITS
MAX_NAME = 40
KNOWN = "@"  # an input that is a line already shown, by its name: "@h"

SYMBOL = r"[A-Za-z][A-Za-z0-9_]*"
# A ratio's two names: "a/h", "L/D", "span-to-depth ratio", "the ratio of length to width"
RATIO_SYMBOLS = re.compile(rf"(?<![A-Za-z0-9_./])({SYMBOL})\s*/\s*({SYMBOL})(?![A-Za-z0-9_/])")
RATIO_WORDS = re.compile(r"\b([A-Za-z]+)[\s-]+to[\s-]+([A-Za-z]+)[\s-]+ratio\b", re.IGNORECASE)
RATIO_OF = re.compile(r"\bratio\s+of\s+(?:the\s+)?([A-Za-z]+)\s+to\s+(?:the\s+)?([A-Za-z]+)\b", re.IGNORECASE)
RATIO_PAIR = re.compile(r"^\s*:\s*")  # "20:1"
# A size's own name: written before its number ("a = 100 mm", "a = b = 100 mm", "span of 400 mm", "width 25 mm") or after its unit
# ("a 400 mm span").
NAMED_BEFORE = re.compile(rf"((?:{SYMBOL}\s*(?:=|:)\s*)+)$")
WORD_BEFORE = re.compile(r"\b([A-Za-z]+)\s+(?:(?:is|of|equals|equal\s+to)\s+)?$", re.IGNORECASE)
WORD_AFTER = re.compile(r"^\s+([A-Za-z]+)\b")
UNIT_AFTER = re.compile(r"\s*-?\s*([A-Za-zµμ°\"]+(?:\s*/\s*[A-Za-z]+)?)")
NOT_A_UNIT_IN = re.compile(r"^\s+(?:the|a|an|its|this|that|each|every|one|all)\b", re.IGNORECASE)
POWER_AFTER = re.compile(r"^(?:[²³]|\^)")
PERCENT_AFTER = re.compile(r"^\s*(?:%|percent\b|per\s*cent\b)", re.IGNORECASE)
COUNT_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20,
}
COUNT_WORD = re.compile(r"\b(" + "|".join(COUNT_WORDS) + r")\b", re.IGNORECASE)
NAME = re.compile(r"^[A-Za-z][A-Za-z0-9 _':*/-]*$")


@dataclass(frozen=True)
class Derived:
    """A value computed from the statement's words: its name, the value at full precision, its unit, the value as the row takes it,
    whether that is exact, the line the plan shows and the quotes it is computed from."""

    name: str
    value: Decimal
    unit: str
    text: str
    exact: bool
    line: str
    quotes: tuple[str, ...]


class NotDerived(ValueError):
    """Why the value cannot be computed. `ask` is true when the statement's own words leave it open (the engineer is asked which),
    false when the inputs were named wrong (the model is asked again)."""

    def __init__(self, why: str, ask: bool = False) -> None:
        super().__init__(why)
        self.why = why
        self.ask = ask


@dataclass(frozen=True)
class _Number:
    written: str
    value: Decimal
    start: int
    end: int


@dataclass(frozen=True)
class _Size:
    """A size the statement writes, or a line already shown: its number as written, value, unit and the names it is given."""

    written: str
    value: Decimal
    unit: str
    names: tuple[str, ...]
    quote: str


def _written(text: str) -> str:
    """The words with one kind of minus and space and no thousands separators; case kept, since "a" and "A" may be two names."""
    t = text.replace("−", "-").replace("–", "-").replace(" ", " ").replace(" ", " ")
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _numbers(text: str) -> list[_Number]:
    out = []
    for found in _NUMBER.finditer(text):
        try:
            out.append(_Number(found.group(0), Decimal(found.group(0)), found.start(), found.end()))
        except InvalidOperation:
            continue
    return out


def _unit_after(text: str, end: int) -> tuple[str | None, int]:
    """The unit written right after a number, by its canonical name, and where it ends; None when no unit follows."""
    found = UNIT_AFTER.match(text, end)
    if not found:
        return None, end
    word = found.group(1)
    if word.lower() == "in" and NOT_A_UNIT_IN.match(text[found.end():]):
        return None, end
    if POWER_AFTER.match(text[found.end():]):
        return None, end
    named = unit_named(word)  # "mm/s" names no unit of a size, so it is read as none
    return (named, found.end()) if named else (None, end)


def _same(one: str, other: str) -> bool:
    """Whether two names are the same name: a letter by its case ("a" is not "A"), a word by its letters."""
    if len(one) == 1 or len(other) == 1:
        return one == other
    return one.lower() == other.lower()


def _digits(value: Decimal, digits: int) -> Decimal:
    if value.is_zero():
        return Decimal(0)
    return value.quantize(Decimal(1).scaleb(value.adjusted() - digits + 1), rounding=ROUND_HALF_EVEN)


def _plain_number(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return "0" if text in ("-0", "0") else text


def shown(value: Decimal) -> tuple[str, bool]:
    """The value as a row takes it (exact, or `KEPT_DIGITS` significant digits) and whether that is exact."""
    kept = _digits(value, KEPT_DIGITS)
    return _plain_number(kept), kept == value


def _result(value: Decimal) -> tuple[str, bool, str]:
    """The row's text, whether it is exact, and the value as the line shows it: "= 10 mm", or "≈ 33.3333 mm" when it does not end."""
    text, exact = shown(value)
    return text, exact, (f"= {text}" if exact else f"≈ {_plain_number(_digits(value, SHOWN_DIGITS))}")


class _Reader:
    def __init__(self, sentence: str, known: Mapping[str, Derived], quoted: Callable[[str, str], bool]) -> None:
        self.sentence = sentence
        self.known = known
        self.quoted = quoted

    def quote(self, role: str, quote: Any) -> str:
        if not isinstance(quote, str) or not quote.strip():
            raise NotDerived(f"the {role} quotes no words of the sentence")
        if len(quote) > MAX_QUOTE or not self.quoted(quote, self.sentence):
            raise NotDerived(f"the {role}'s quote is not words of the sentence: each input is the words that write it, copied as written")
        return _written(quote)

    def one_number(self, role: str, text: str) -> _Number:
        found = _numbers(text)
        if len(found) != 1:
            raise NotDerived(f"the {role}'s quote writes {len(found)} numbers: quote the words of one number and what it is")
        return found[0]

    def size(self, role: str, quote: Any) -> _Size:
        """A size the sentence writes with its unit, or a line already shown ("@h")."""
        if isinstance(quote, str) and quote.strip().startswith(KNOWN):
            key = quote.strip()[len(KNOWN):].strip()
            line = next((d for k, d in self.known.items() if _same(k, key)), None)
            if line is None:
                raise NotDerived(f"the {role} names {quote.strip()}, and no line of that name is shown before it: a derived value "
                                 "feeds another only once it is shown as its own line")
            return _Size(line.text, line.value, line.unit, (line.name,), quote.strip())
        text = self.quote(role, quote)
        number = self.one_number(role, text)
        unit, unit_end = _unit_after(text, number.end)
        if unit is None:
            raise NotDerived(f"{number.written} in \"{text}\" is written with no unit the sizes take: say its unit", ask=True)
        names: list[str] = []
        chain = NAMED_BEFORE.search(text[:number.start])
        if chain:
            names += [n.strip() for n in re.split(r"\s*(?:=|:)\s*", chain.group(1)) if n.strip()]
        else:
            word = WORD_BEFORE.search(text[:number.start])
            if word:
                names.append(word.group(1))
        after = WORD_AFTER.match(text[unit_end:])
        if after:
            names.append(after.group(1))
        return _Size(number.written, number.value, unit, tuple(names), text)

    def ratio(self, quote: Any) -> tuple[str, str, Decimal, str]:
        """The ratio's top and bottom names, its value and how the line writes it."""
        text = self.quote("ratio", quote)
        found = _numbers(text)
        pair = len(found) == 2 and RATIO_PAIR.match(text[found[0].end:found[1].start] + " ")
        if not found or (len(found) > 1 and not pair):
            raise NotDerived(f"the ratio's quote writes {len(found)} numbers: quote the words of the ratio and its one value")
        number = found[-1] if pair else found[0]
        unit, _ = _unit_after(text, number.end)
        if unit is not None and not pair:
            raise NotDerived(f"the ratio's quote writes {number.written} {unit}: a ratio of two sizes has no unit")
        names = (RATIO_SYMBOLS.search(text[:found[0].start]) or RATIO_WORDS.search(text) or RATIO_OF.search(text)
                 or RATIO_SYMBOLS.search(text))
        if names is None:
            raise NotDerived(f"\"{text}\" does not say which size it divides by which: say it as top over bottom (a/h = 10)", ask=True)
        top, bottom = names.group(1), names.group(2)
        if _same(top, bottom):
            raise NotDerived(f"\"{text}\" divides {top} by itself")
        if pair:
            if found[1].value == 0:
                raise NotDerived(f"\"{text}\" divides by zero")
            with localcontext() as ctx:
                ctx.prec = PRECISION
                value = found[0].value / found[1].value
            written = f"({found[0].written}/{found[1].written})"
        else:
            value, written = number.value, number.written
        if value <= 0:
            raise NotDerived(f"the ratio {written} of two sizes is not positive")
        return top, bottom, value, written

    def count(self, quote: Any) -> tuple[int, str]:
        text = self.quote("count", quote)
        found = _numbers(text)
        words = COUNT_WORD.findall(text)
        if len(found) + len(words) != 1:
            raise NotDerived(f"the count's quote writes {len(found) + len(words)} numbers: quote the words of one count and what it counts")
        if words:
            return COUNT_WORDS[words[0].lower()], words[0]
        number = found[0]
        unit, _ = _unit_after(text, number.end)
        if unit is not None:
            raise NotDerived(f"{number.written} {unit} is a size, not a count")
        if number.value != number.value.to_integral_value() or number.value <= 0:
            raise NotDerived(f"{number.written} is not a whole count of parts")
        return int(number.value), number.written

    def percent(self, quote: Any) -> tuple[Decimal, str]:
        text = self.quote("percentage", quote)
        number = self.one_number("percentage", text)
        if not PERCENT_AFTER.match(text[number.end:]):
            raise NotDerived(f"the percentage's quote writes {number.written} with no % after it")
        return number.value, number.written


def _name(name: Any, relation: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise NotDerived(f"a {relation} names what the value is (the row's label)")
    text = re.sub(r"\s+", " ", name.strip())
    if len(text) > MAX_NAME or not NAME.match(text):
        raise NotDerived(f"\"{text}\" is not a name for the value: a few words, no numbers first")
    return text


def inputs_of(relation: Any, listed: Any) -> dict[str, Any]:
    """A relation's inputs given as a list, in the relation's order (a ratio's words, then the size's; a total's, then the count's; a
    percentage's, then the value's), by the name each takes."""
    if relation not in INPUTS:
        raise NotDerived(f"{relation!r} is not a relation the values are derived by; the relations are " +
                         "; ".join(f"{k} ({v})" for k, v in RELATION_WORDS.items()))
    wanted = INPUTS[relation]
    if not isinstance(listed, (list, tuple)) or len(listed) != len(wanted):
        raise NotDerived(f"a {relation} takes {len(wanted)} quotes, in this order: " + ", then ".join(wanted))
    return dict(zip(wanted, listed, strict=True))


def derive(relation: str, inputs: Mapping[str, Any], sentence: str, *, name: str | None = None,
           known: Mapping[str, Derived] | None = None, quoted: Callable[[str, str], bool] | None = None) -> Derived:
    """The value the relation of the quoted inputs fixes, at full precision, with the line the plan shows. `name` is what the value is
    (a ratio's value is named by the ratio's own other name); `known` holds the lines already shown, which an input names as "@name";
    `quoted` says whether a quote is words of the sentence (the planner's own check; by default the guard's comparison of text).
    Raises `NotDerived` with the reason, `ask` set when the engineer must say which."""
    if relation not in INPUTS:
        raise NotDerived(f"{relation!r} is not a relation the values are derived by; the relations are " +
                         "; ".join(f"{k} ({v})" for k, v in RELATION_WORDS.items()))
    if not isinstance(inputs, Mapping):
        raise NotDerived(f"a {relation} names its inputs: " + ", ".join(INPUTS[relation]))
    wanted = INPUTS[relation]
    missing = [key for key in wanted if key not in inputs]
    extra = [str(key) for key in inputs if key not in wanted]
    if missing or extra:
        raise NotDerived(f"a {relation} takes the inputs " + ", ".join(wanted) +
                         (f"; missing {', '.join(missing)}" if missing else "") + (f"; not taken {', '.join(extra)}" if extra else ""))
    reader = _Reader(sentence, known or {}, quoted or (lambda quote, text: _plain(quote) in _plain(text)))
    with localcontext() as ctx:
        ctx.prec = PRECISION
        if relation == "ratio":
            top, bottom, ratio, ratio_written = reader.ratio(inputs["ratio"])
            size = reader.size("size", inputs["size"])
            on_top = any(_same(n, top) for n in size.names)
            on_bottom = any(_same(n, bottom) for n in size.names)
            if on_top == on_bottom:
                said = f"{size.written} {size.unit}"
                raise NotDerived(f"the words do not say whether {said} is {top} or {bottom} of {top}/{bottom} = {ratio_written}: "
                                 "say which", ask=True)
            if on_top:
                value, result_name = size.value / ratio, bottom
                working = f"{size.written} {size.unit} / {ratio_written}"
            else:
                value, result_name = ratio * size.value, top
                working = f"{ratio_written} × {size.written} {size.unit}"
            quotes = (_written(str(inputs["ratio"])), size.quote)
        elif relation == "share":
            result_name = _name(name, relation)
            size = reader.size("total", inputs["total"])
            count, count_written = reader.count(inputs["count"])
            value = size.value / Decimal(count)
            working = f"{size.written} {size.unit} / {count_written}"
            quotes = (size.quote, _written(str(inputs["count"])))
        else:
            result_name = _name(name, relation)
            percent, percent_written = reader.percent(inputs["percent"])
            size = reader.size("value", inputs["value"])
            value = percent * size.value / Decimal(100)
            working = f"{percent_written} % of {size.written} {size.unit}"
            quotes = (_written(str(inputs["percent"])), size.quote)
    text, exact, result = _result(value)
    line = f"{result_name} = {working} {result} {size.unit}"
    return Derived(result_name, value, size.unit, text, exact, line, quotes)
