"""A layup as an engineer writes it, read into its plies: "[0/±45/90]2s", "0, 45, -45, 90", "[45_2/0₄]". One reader for the engine's
tables and the API's setups (ADR-0144 amendment 5; here since ADR-0184 amendment 29); the page's own is `parseLayup` (lib/studio-chat.ts).
"""

import re

# Plies between brackets, bottom ply first, split by slashes, commas or spaces, each an angle with its sign, + or -, and an optional count (45_2, 45₂), ± and ∓
# a pair, a repeat after the bracket and s for symmetric.
LAYUP_WRITTEN = re.compile(r"\[([^\]]+)\]\s*(\d*)\s*(s?)(?![a-z0-9])", re.IGNORECASE)
_LAYUP_PLY = re.compile(r"^(±|\+-|\+/-|-\+|∓)?\s*([+-]?\d+(?:\.\d+)?)(?:_?(\d+)|([₀-₉]+))?$")
MOST_LAYUP_PLIES = 500  # a layup read before its mirror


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
        count = int(token.group(3)) if token.group(3) else int("".join(str(ord(c) - 0x2080) for c in token.group(4))) if token.group(4) else 1
        group = [-angle, angle] if token.group(1) in ("-+", "∓") else [angle, -angle] if token.group(1) else [angle]
        for _ in range(count):
            plies.extend(0.0 if a == 0 else a for a in group)
        if len(plies) > MOST_LAYUP_PLIES:
            return None
    listed = plies * (int(match.group(2)) if match.group(2) else 1)
    return (listed, match.group(3).lower() == "s") if listed and len(listed) <= MOST_LAYUP_PLIES else None


def layup_angles(text: str) -> list[float] | None:
    """Every ply's angle of a layup as written, bottom ply first, its mirror written out; None when the text is not one whole layup."""
    parts = layup_parts(text)
    if parts is None:
        return None
    listed, symmetric = parts
    return listed + listed[::-1] if symmetric else listed
