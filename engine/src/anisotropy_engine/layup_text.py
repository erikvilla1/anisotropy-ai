"""A layup as an engineer writes it, read into its plies: "[0/±45/90]2s", "0, 45, -45, 90", "[45_2/0₄]". One reader for the engine's
tables and the API's setups (ADR-0144 amendment 5; here since ADR-0184 amendment 29); the page's own is `parseLayup` (lib/studio-chat.ts).
"""

import re

# Plies between brackets, bottom ply first, split by slashes, commas or spaces, each an angle with its sign, + or -, and an optional count (45_2,
# 45₂), ± and ∓ a pair, a repeat after the bracket and s for symmetric, both on the line or below it (2s, _2s, ₂s, _s). The page's is the same
# (lib/layup-notation.ts).
# A number apart from the bracket is a repeat only on its own line and where an s or nothing more of the phrase follows it ("[0/90] 2s"); before one of these it is
# a size or a load ("[0/90] 2 mm thick").
_MEASURES = r"(?:mm|cm|m|µm|um|in|inch(?:es)?|ft|mils?|n|kn|lbs?|lbf|kips?|mpa|gpa|ksi|psi|deg(?:rees?)?|(?:x|by)(?=\s*\d))(?![a-z])"
# What makes an s apart from the bracket the start of a name or a value: "S-2 glass", "S/epoxy", "S = 80". A hyphen or a slash
# with a blank beside it, or before a size, only parts the layup from what follows: "s - 0.125 mm plies", "s/0.125 mm".
_NAMED = r"(?:[-‐‑–−/](?!\d*\.\d|\d+\s*(?:mm|cm|µm)(?![a-z]))\w|[-‐‑–−\s]+(?:\d[-‐‑–−\s]*)?glass|[^\S\r\n]*=)"
_REPEAT = rf"(?:[^\S\r\n]*(?:_(?=[\d₀-₉])|(?<=\])|(?=[₀-₉]|\d+(?:_?[sₛ](?![a-z0-9])|[^\S\r\n]*[sₛ](?![a-z0-9]|{_NAMED})|[^\S\r\n]*$|[^\S\r\n]*[\r\n]|[^\S\r\n]*[,;?!](?!\d)|[^\S\r\n]*[.:)][^\S\r\n]*(?:$|[\r\n]))))([₀-₉]+|\d+)(?![\d₀-₉]|\.\d))?"
# An s that starts a word ("[0/90] skin"), names a material or a shape ("[0/90] S-2 glass", "[0/90] S/epoxy") or a value ("S = 80") is no
# mirror.
_MIRROR = rf"(?:[^\S\r\n]*(?:_(?=[sₛ]))?([sₛ])(?![a-z0-9]|(?<=\s[sₛ]){_NAMED}))?"
# What is behind a layup that is not read, so that none is read without its repeat or its mirror: another mark (²s, ^2, _{2s}), a letter on the
# bracket, a number apart from it that may be a repeat or not ("[0/90] 2 panels", "[0] 8 plies").
_UNREAD = rf"(?![^\S\r\n]*(?:_(?=[\w⁰¹²³⁴-⁹₀-₉ₛ{{(])|[\^{{⁰¹²³⁴-⁹₀-₉ₛ])|[a-z0-9]|(?<=\])[^\S\r\n]+\d+(?:[^\S\r\n]+(?!{_MEASURES})[a-z0-9]|[.:)][^\S\r\n]+\w|[:)]\w))"
LAYUP_WRITTEN = re.compile(rf"\[([^\]]+)\]{_REPEAT}{_MIRROR}{_UNREAD}", re.IGNORECASE)
_LAYUP_PLY = re.compile(r"^(±|\+-|\+/-|-\+|∓)?\s*([+-]?\d+(?:\.\d+)?)(?:_?(\d+)|([₀-₉]+))?$")
MOST_LAYUP_PLIES = 500  # a layup read before its mirror

_BELOW = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def _counted(written: str | None) -> int:
    """A count on the line or below it ("2", "₂"); 1 where none is written."""
    return int(written.translate(_BELOW)) if written else 1


def layup_parts(text: str) -> tuple[list[float], bool] | None:
    """A layup as written: the plies it lists, bottom ply first, with its counts, pairs and repeat, and whether it is mirrored about
    the mid-plane (the s); or None when the text is not one whole layup."""
    written = text.strip().replace("−", "-")
    if not written.startswith("["):
        written = f"[{written}]"
    match = LAYUP_WRITTEN.fullmatch(written)
    if not match:
        return None
    plies: list[float] = []
    for raw in (part for part in re.split(r"[/,\s]+", match.group(1)) if part):
        token = _LAYUP_PLY.match(raw.strip())
        if not token:
            return None
        angle = float(token.group(2))
        count = _counted(token.group(3) or token.group(4))
        group = [-angle, angle] if token.group(1) in ("-+", "∓") else [angle, -angle] if token.group(1) else [angle]
        for _ in range(count):
            plies.extend(0.0 if a == 0 else a for a in group)
        if len(plies) > MOST_LAYUP_PLIES:
            return None
    listed = plies * _counted(match.group(2))
    return (listed, match.group(3) is not None) if listed and len(listed) <= MOST_LAYUP_PLIES else None


def layup_angles(text: str) -> list[float] | None:
    """Every ply's angle of a layup as written, bottom ply first, its mirror written out; None when the text is not one whole layup."""
    parts = layup_parts(text)
    if parts is None:
        return None
    listed, symmetric = parts
    return listed + listed[::-1] if symmetric else listed
