"""A size the engineer writes as a fraction, given back as a fraction (ADR-0248). The solvers' checks read a message with "5/16 in" as "0.3125 in" (`as_read`); an AI that
copies the engineer's own "5/16" was then told that the message holds no such number. Only a fraction that the message itself writes, and that was read as inches there, is read
here, the whole of a mixed number or none of it, and only where the value that holds it is in inches."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable

_VULGAR = re.compile(r"(\d?)([¼-¾⅐-⅞])")
_FRACTION = re.compile(r"(?<![\d./,])(?:(?P<whole>\d+)(?:\s+|\s?-\s?))?(?P<top>\d+)\s?/\s?(?P<bottom>\d+)(?![\d.]|\s?/)")
_INCHES = r"(?:in(?:ch(?:es)?)?\b\.?|[\"″”])"
_READ = re.compile(rf"(?:(?P<count>\d+)\s+)?(?P<value>\d*\.\d+|\d+)[\s-]*{_INCHES}", re.I)
_ALONE = re.compile(rf"=\s*(\d*\.\d+\s*{_INCHES}?)\s*", re.I)
Key = tuple[int, int, int]


def _plain(text: str) -> str:
    """The text with "½" as "1/2" and one sign for the stroke."""
    return _VULGAR.sub(lambda m: f"{m[1]}{' ' if m[1] else ''}{unicodedata.normalize('NFKC', m[2])}", text).replace("⁄", "/")


def _key(found: re.Match[str], whole: bool = True) -> Key:
    return int(found["whole"] or 0) if whole else 0, int(found["top"]), int(found["bottom"])


def inch_fractions(message: str, as_read: Callable[[str], str]) -> dict[Key, str]:
    """Each fraction the message writes in inches, by its parts, with the decimal it is read as. "1 1/8 in" is one number; the 4 of "4 1/4 in bolts" is a count and no part of it."""
    message, out = _plain(message), {}
    for found in _FRACTION.finditer(message):
        read = _READ.match(as_read(message[found.start():]))
        if read is None or "." not in read["value"]:
            continue
        counted = read["count"] is not None
        if counted and found["whole"] is None:
            continue
        key = _key(found, whole=not counted)
        if abs(float(read["value"]) - (key[0] + key[1] / key[2])) < 1e-9:
            out[key] = read["value"]
    return out


def in_decimals(value: str, unit: str | None, fractions: dict[Key, str]) -> str:
    """A value with each of the message's fractions of an inch as the decimal it is read as, and every other fraction as it stands. A working left with one number is that number."""
    if not fractions or "/" not in (plain := _plain(value)):
        return value
    bare = re.search(r"[A-Za-zµμ%°]", plain) is None and bool(re.fullmatch(_INCHES, (unit or "").strip(), re.I))

    def read(found: re.Match[str]) -> str:
        inches = bare or re.match(rf"[\s-]*{_INCHES}", plain[found.end():], re.I)
        return fractions.get(_key(found), found[0]) if inches else found[0]

    out = _FRACTION.sub(read, plain)
    if out == plain:
        return value
    alone = _ALONE.fullmatch(out)
    return alone[1].strip() if alone else out
