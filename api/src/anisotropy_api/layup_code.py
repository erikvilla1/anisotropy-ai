"""A laminate's code read by its structure (ADR-0232): brackets, groups with a count, a ± pair, a count on the whole bracket, the
mirror, a letter beside an angle that names its ply's material, and a mark that is no ply (an insert between two plies). `expanded` gives every ply in the order the code lists them, or says
why the text is no code. Nothing is mended here: a sign or a bracket lost in copying stays as printed, and the reader's checks flag
what it leads to.

`setup_tools.layup_parts` reads the one flat bracket the plate's form takes; this one reads what a statement may print.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MOST_PLIES = 400
_PLY = re.compile(r"([±∓+-]?)(\d+(?:\.\d+)?)(?:_(\d+))?")
_COUNT = re.compile(r"_?(\d+)")
_LETTERED = re.compile(r"_?(?![sStT](?:[/)\]]|$))(?:([A-Za-z])(\d{1,2})(?!\d)|([A-Za-z]+\d*))(?:_(\d+))?")  # "c", "c2" twice, "AS4", "g_2" twice
_COUNTING = frozenset("nmkijpqrxN")  # a letter that stands for a count; any other names what the ply is made of
_TAIL = re.compile(r"_?(\d+|n)?_?([sSTt])?(?:_?(\d+))?")
_MARK = re.compile(r"[A-Za-z][A-Za-z0-9]*")
_USUAL = ("90", "75", "60", "45", "30", "15", "0")  # what an angle is when digits follow it with no mark


@dataclass(frozen=True)
class Stack:
    """Every ply in the order listed, whether the code states the mirror, each mark that is no ply with the plies before it, and the letter
    or name of each ply's material, all empty when the code gives none."""

    plies: tuple[float, ...]
    mirrored: bool
    marks: tuple[tuple[str, int], ...] = ()
    of: tuple[str, ...] = ()

    @property
    def symmetric(self) -> bool:
        return self.plies == self.plies[::-1] and self.of == self.of[::-1]

    @property
    def balanced(self) -> bool:
        """Every angle that is neither 0 nor 90 has as many plies at its opposite."""
        return all(self.plies.count(a) == self.plies.count(-a) for a in set(self.plies) if a % 90)


class NotACode(ValueError):
    """Why a text is no laminate code, in words the engineer can read."""


def one_way(text: str) -> str:
    """The code with one spelling of each mark: subscripts as _n, one minus, one ±, a slash between plies, no degree signs."""
    t = re.sub(r"[₀-₉]+", lambda m: "_" + "".join(str(ord(c) - ord("₀")) for c in m.group()), text)
    t = t.replace("−", "-").replace("–", "-").replace("°", "").replace("º", "").replace("{", "").replace("}", "").replace("^", "_")
    t = re.sub(r"\+\s*/\s*-|\+-", "±", t)
    t = re.sub(r"-\+", "∓", t)
    t = re.sub(r"\s*([/,;|()\[\]_±∓])\s*", r"\1", t.strip())
    t = re.sub(r"[,;|]", "/", t)
    t = re.sub(r"(?<=[+-])\s+(?=\d)", "", t)
    return re.sub(r"\s+", "/", t)


def same_code(written: str, code: str) -> bool:
    """Whether `code` is `written` with nothing but its counts marked: the same angles, signs, brackets and digits."""
    def bare(text: str) -> str:
        return re.sub(r"[_^\s]", "", one_way(text)).lower()
    return bare(written) == bare(code)


def _glued(number: str) -> tuple[float, int]:
    """An angle and the count glued to it: "902" is 90 twice, "010" is 0 ten times. An angle to 90 degrees stands as it is."""
    if "." in number or (float(number) <= 90 and not (len(number) > 1 and number[0] == "0")):
        return float(number), 1
    for angle in _USUAL:
        if number.startswith(angle) and number[len(angle):].isdigit() and 0 < int(number[len(angle):]) <= MOST_PLIES:
            return float(angle), int(number[len(angle):])
    raise NotACode(f"{number} is no angle between -90 and 90 degrees")


class _Reader:
    def __init__(self, text: str):
        self.text, self.at = text, 0
        self.marks: list[tuple[str, int]] = []

    def _peek(self) -> str:
        return self.text[self.at] if self.at < len(self.text) else ""

    def _take(self, pattern: re.Pattern[str]) -> re.Match[str] | None:
        found = pattern.match(self.text, self.at)
        if found and found.end() > self.at:
            self.at = found.end()
            return found
        return None

    def _count(self, text: str) -> int:
        if not text.isdigit():
            raise NotACode(f"the count {text} is a letter, so the code stands for several laminates")
        if not 0 < int(text) <= MOST_PLIES:
            raise NotACode(f"a count of {text} is not one")
        return int(text)

    def _lettered(self) -> tuple[str, int]:
        """The letters beside an angle or a group: the material they name, and a count after them."""
        found = self._take(_LETTERED)
        if found is None:
            return "", 1
        single, twice, name, after = found.groups()
        if twice and single.isupper():  # "90_S2": two plies of S, or S2 glass
            raise NotACode(f"{single}{twice} may name a material or count {twice} plies of {single}")
        if (single or name) in _COUNTING:
            raise NotACode(f"the count {single or name} is a letter, so the code stands for several laminates")
        return single or name, (self._count(twice) if twice else 1) * (self._count(after) if after else 1)

    def items(self, close: str) -> list[tuple[float, str]]:
        plies: list[tuple[float, str]] = []
        while True:
            c = self._peek()
            if c == "/":
                self.at += 1
                continue
            if c == close:
                self.at += 1
                return plies
            if not c:
                raise NotACode("a bracket is not closed")
            if c in "([":
                self.at += 1
                inner_marks = len(self.marks)
                group = self.items(")" if c == "(" else "]")
                count = self._take(_COUNT)
                n = self._count(count.group(1)) if count else 1
                name, more = self._lettered()
                group, n = [(a, of or name) for a, of in group], n * more
                if n > 1 and len(self.marks) > inner_marks:
                    raise NotACode("a mark that is no ply stands inside a repeated group")
                self.marks[inner_marks:] = [(m, k + len(plies)) for m, k in self.marks[inner_marks:]]
                plies += group * n
            elif ply := self._take(_PLY):
                sign, number, count = ply.groups()
                angle, n = (float(number), self._count(count)) if count else _glued(number)
                if angle > 90:
                    raise NotACode(f"{number} is no angle between -90 and 90 degrees")
                pair = [angle, -angle] if sign == "±" else [-angle, angle] if sign == "∓" else [-angle if sign == "-" else angle]
                name, more = self._lettered()
                plies += [(a or 0.0, name) for a in pair] * (n * more)
            elif mark := self._take(_MARK):
                self.marks.append((mark.group(), len(plies)))
            else:
                raise NotACode(f"{c} is not read in a laminate code")
            if len(plies) > MOST_PLIES:
                raise NotACode(f"it lists more than {MOST_PLIES} plies")


def expanded(text: str) -> Stack:
    """Every ply of a code, in the order it lists them; `NotACode` when the text is none."""
    written = one_way(text)
    if not written:
        raise NotACode("it is empty")
    opens = written[0]
    reader = _Reader(written)
    if opens not in "([":
        reader = _Reader(f"[{written}]")
    # a bracket that closes before the end holds the first group only: "(0/90)/45" is a list with a group in it
    depth, end = 0, len(reader.text) - 1
    for k, c in enumerate(reader.text):
        depth += (c in "([") - (c in ")]")
        if depth == 0:
            end = k
            break
    if "/" in reader.text[end + 1:]:
        reader = _Reader(f"[{reader.text}]")
    first = reader.text[0]
    reader.at = 1
    plies = reader.items("]" if first == "[" else ")")
    tail = _TAIL.fullmatch(reader.text, reader.at)
    if tail is None:
        raise NotACode(f"{reader.text[reader.at:]} after the bracket is not read")
    before, letter, after = tail.groups()
    if before and after:
        raise NotACode(f"{reader.text[reader.at:]} after the bracket is not read")
    count = reader._count(before or after) if before or after else 1
    mirrored = (letter or "").lower() == "s"
    marks = list(reader.marks)
    if marks and (count > 1 or mirrored):
        raise NotACode("a mark that is no ply stands inside a repeated or mirrored bracket")
    plies = plies * count
    if mirrored:
        plies = plies + plies[::-1]
    if not plies:
        raise NotACode("it lists no ply")
    if len(plies) > MOST_PLIES:
        raise NotACode(f"it lists more than {MOST_PLIES} plies")
    of = tuple(name for _, name in plies)
    return Stack(tuple(a for a, _ in plies), mirrored, tuple(marks), of if any(of) else ())
