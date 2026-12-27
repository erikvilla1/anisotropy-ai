"""What a part leaves behind when its material is another (ADR-0236, ADR-0184 and ADR-0179).

A strength is a measurement of one material. A change that gives a part another material and only its stiffness used to leave the old strength
in place, and the failure load was then the old material's. The rule is one for bolted joints, bonded joints and repairs: what a change states of a
part is compared with what the part held, never with a list of materials, so it holds for a material nobody here has named."""

from __future__ import annotations

import math
import re

SAME = 5e-3  # the same stiffness written in another unit and rounded: 10 Msi is 68.95 GPa, written 69
_SIZE = re.compile(r"(?:[a-z\s]*\s)?(?:m\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?(?:\s*/\s*\d+)?\s*(?:mm|in|inch|inches|\")?)(?:\s+(?:bolts?|screws?|fasteners?))?", re.I)


def _plain(name: object) -> str:
    return " ".join(str(name or "").lower().replace("aluminum", "aluminium").split())


def renamed(held: object, stated: object) -> bool:
    """Whether a name stated is another material's: any other than the one held, but for one that says a size alone ("M10 bolts")."""
    return _plain(held) != _plain(stated) and not _SIZE.fullmatch(_plain(stated))


def stiffened(held: object, stated: object, lacked: bool) -> bool:
    """Whether a stiffness stated is another material's: any that is not the one held. Where none was held it is, unless the part still `lacked` it:
    then it completes what was stated before."""
    if held is None:
        return not lacked
    if not isinstance(held, (int, float)) or not isinstance(stated, (int, float)):
        return held != stated
    return not math.isclose(held, stated, rel_tol=SAME)


def left_behind(held: dict, now: dict, stated: set[str], belongs: tuple[str, ...], stiffness: tuple[str, ...] = ("modulus",), names: tuple[str, ...] = ("name",),
                kinds: tuple[str, ...] = (), stays: tuple[str, ...] = (), lacked: bool = False) -> list[str]:
    """The values a part held of the material it had, where what is `stated` of it makes it another. `held` is the part before the change and `now`
    after it, in the same units; `belongs` are the values that are a material's own. Another name (`names`), another kind of material (`kinds`,
    which only completes a part that had none) or another stiffness is another material. Another stiffness alone leaves `stays`, the constants
    a part cannot be worked without: whoever shows the change says that they stand. What is stated with the change is never left behind."""
    told = stated & set(now)
    other = any(renamed(held.get(key), now[key]) for key in told & set(names)) or any(key in held and held[key] != now[key] for key in told & set(kinds))
    if not other and not any(stiffened(held.get(key), now[key], lacked) for key in told & set(stiffness)):
        return []
    return [key for key in belongs if key in held and key not in stated and (other or key not in stays)]
