"""What an engineer types or pastes, as it arrives (ADR-0144 amendment 48): a long run of spaces or of empty lines is shortened, before any reader and
before the model, so a quote of the model's is still the message's own words. Pure: it reads and changes text, and no number, word or sign of it, but for a row of digits too long
to be a number."""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterable
from functools import lru_cache

# A gap this wide or narrower stays as typed, so a pasted table keeps its columns, and one with an empty cell still shows it. A longer one is no
# column's gap: it comes down to this width, still the widest of the message.
WIDEST_GAP = 40
EMPTY_LINES = 2  # the most empty lines kept in a longer run: the message's parts stay apart
MOST_DIGITS = 60  # a longer row of digits is no number anyone means, and is cut to so many: still far past every value a page takes
_LONG_DIGITS = re.compile(rf"([0-9]{{{MOST_DIGITS}}})[0-9]+")
_LONG_RUN = re.compile(rf"\s{{{WIDEST_GAP + 1},}}")


def _short(run: re.Match[str]) -> str:
    *ended, last = run[0].replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if len(last) > WIDEST_GAP:  # a table's tabs are its cells, and spaces beside them are not
        last = ("\t" * last.count("\t") or " " * WIDEST_GAP)[:WIDEST_GAP]
    return "\n" * min(len(ended), EMPTY_LINES + 1) + last


def gaps_shortened(text: str) -> str:
    """The message with each run of spaces, tabs and line ends longer than `WIDEST_GAP` shortened: a gap inside a line to that width, its tabs kept,
    and a run of empty lines to `EMPTY_LINES`, with the next line's own indent. A row of more than
    `MOST_DIGITS` digits is cut to that many. Any other message comes back as it is."""
    return _LONG_DIGITS.sub(r"\1", _LONG_RUN.sub(_short, text))


# ------------------------------------------------------------------- reading a long message in a time that grows no faster than it does

REACH = 240  # characters: the words that lead to a number stand right before it, and none of the patterns that end there is longer


LIST_REACH = 1200  # the same where a list may stand between: "plies 1, 2, 3 and 4"


def ends_at(pattern: re.Pattern[str], text: str, at: int, reach: int = REACH) -> re.Match[str] | None:
    """What `pattern.search(text[:at])` finds of a pattern that ends in `$`: looked for in the last `reach` characters before `at` and not from the start
    of the message, which for each number of a long table reads the message once more."""
    return pattern.search(text, max(0, at - reach), at)


@lru_cache(maxsize=256)
def _marks(pattern: re.Pattern[str], text: str) -> tuple[list[int], list[int]]:
    found = [m.span() for m in pattern.finditer(text)]
    return [start for start, _ in found], [end for _, end in found]


def last_end(pattern: re.Pattern[str], text: str, at: int) -> int:
    """Where the last match of a short pattern (a comma, a full stop, an "and") before `at` ends, 0 where there is none: what
    `max(m.end() for m in pattern.finditer(text, 0, at))` gives, with the message gone through once for all its numbers."""
    ends = _marks(pattern, text)[1]
    known = bisect_right(ends, at - REACH // 4)  # a match nearer than that may read on past `at`, so it is looked for again below
    base = ends[known - 1] if known else 0
    return max((m.end() for m in pattern.finditer(text, max(base, at - REACH), at)), default=base)


def next_start(pattern: re.Pattern[str], text: str, at: int) -> int:
    """Where the first match from `at` on starts, the text's end where there is none: what `pattern.search(text, at)` finds, with the message gone
    through once for all its numbers."""
    starts, ends = _marks(pattern, text)
    known = bisect_left(starts, at)
    if known and ends[known - 1] > at:  # `at` stands inside a match, which hides from the list what starts there
        found = pattern.search(text, at)
        return found.start() if found else len(text)
    return starts[known] if known < len(starts) else len(text)


def last_span(pattern: re.Pattern[str], text: str, begin: int, at: int) -> tuple[int, int] | None:
    """The last match that starts from `begin` on and ends by `at`, for a pattern of words: the last of `pattern.finditer(text, begin, at)`, with the message
    gone through once for all that ask."""
    window = max(begin, at - REACH)
    near = [m.span() for m in pattern.finditer(text, window, at)]
    if window == begin or near and near[-1][0] >= window + REACH // 4:
        return near[-1] if near else None
    starts, ends = _marks(pattern, text)
    known = bisect_right(ends, at - REACH // 4) - 1
    return (starts[known], ends[known]) if known >= 0 and starts[known] >= begin else None


def said_between(pattern: re.Pattern[str], text: str, start: int, stop: int) -> bool:
    """Whether the words from `start` to `stop` hold what a pattern of words looks for: what `pattern.search(text[start:stop])` tells. A long stretch is told
    from the message gone through once, unless one of its ends cuts a word or a match, where the words themselves are read."""
    if stop - start > REACH and not _cuts(text, start) and not _cuts(text, stop):
        starts, ends = _marks(pattern, text)
        known = bisect_left(starts, start)
        if not (known and ends[known - 1] > start) and not (known < len(starts) and starts[known] < stop < ends[known]):
            return known < len(starts) and starts[known] < stop
    return pattern.search(text[start:stop]) is not None


def _cuts(text: str, at: int) -> bool:
    return 0 < at < len(text) and (text[at - 1].isalnum() or text[at - 1] == "_") and (text[at].isalnum() or text[at] == "_")


class Taken:
    """The stretches of a message already read as something, asked of for each number whether it is free."""

    def __init__(self, text: str, spans: Iterable[tuple[int, int]] = ()) -> None:
        self._held = bytearray(len(text) + 1)
        for start, stop in spans:
            self.add(start, stop)

    def add(self, start: int, stop: int) -> None:
        self._held[start:stop] = b"\x01" * (min(stop, len(self._held)) - start)

    def free(self, start: int, stop: int) -> bool:
        return self._held.find(1, start, stop) < 0


@lru_cache(maxsize=256)
def found_in(pattern: re.Pattern[str], text: str) -> re.Match[str] | None:
    """`pattern.search(text)`, looked for once however many numbers of a sentence ask it of the same words."""
    return pattern.search(text)


def span_at(pattern: re.Pattern[str], text: str, at: int) -> tuple[int, int] | None:
    """The match a place of the text stands in, as where it starts and ends: the part of a sentence round a number."""
    starts, ends = _marks(pattern, text)
    known = bisect_right(starts, at) - 1
    return (starts[known], ends[known]) if known >= 0 and at < ends[known] else None
