"""What a part leaves behind when its material is another (ADR-0236, ADR-0184 and ADR-0179).

A strength is a measurement of one material. A change that gives a part another material and only its stiffness used to leave the old strength
in place, and the failure load was then the old material's. The rule is one for bolted joints, bonded joints and repairs: what a change states of a
part is compared with what the part held, never with a list of materials, so it holds for a material nobody here has named."""

from __future__ import annotations

import re

_FASTENER = r"(?:bolts?|screws?|fasteners?|pins?|rivets?|holes?|size|diameter|thread(?:ed)?|metric)"
_SIZE = re.compile(rf"(?:{_FASTENER}\s+)*(?:m\s?\d+(?:\.\d+)?(?:\s*x\s*\d+(?:\.\d+)?)?|\d+(?:\.\d+)?(?:\s*/\s*\d+)?[\s-]*(?:mm|in|inch|inches|\"))(?:\s+{_FASTENER})*", re.I)  # with its unit or its M, and no other word: "7075" and "titanium M8 bolts" are materials


_WHICH_PART = frozenset("the a an of our left right inner outer upper lower top bottom middle centre center main load in out first second plate plates sheet sheets skin strap straps patch parent part adherend member "
                        "panel doubler splice lap bolt bolts adhesive glue bond bondline layer".split())


def _made_of(name: object) -> str:
    """A name without the words that say only which part it is: "titanium" of "the titanium plate", nothing of "middle plate"."""
    return " ".join(word for word in str(name or "").lower().replace("aluminum", "aluminium").split() if word not in _WHICH_PART)


def says_which(name: object) -> bool:
    """Whether a name says only which part it is ("outer plates"), which it still is when its material is another."""
    return not _made_of(name)


def renamed(held: object, stated: object, sized: bool = True) -> bool:
    """Whether a name stated is another material's: any other than the one held, but for one that is a size and nothing else ("M10 bolts") or only
    says which part it is ("middle plate"). `sized` false: a joint with no bolt has no name that is a size, and "M50" is a steel."""
    return bool(_made_of(stated)) and _made_of(held) != _made_of(stated) and not (sized and any(_SIZE.fullmatch(words) for words in (_made_of(stated), " ".join(str(stated).lower().split()))))


def left_behind(held: dict, now: dict, stated: set[str], belongs: tuple[str, ...], stiffness: tuple[str, ...] = ("modulus",), names: tuple[str, ...] = ("name",),
                kinds: tuple[str, ...] = (), stays: tuple[str, ...] = (), lacked: bool = False, sized: bool = True) -> list[str]:
    """The values a part held of the material it had, where what is `stated` of it makes it another. `held` is the part before the change and `now`
    after it, in the same units; `belongs` are the values that are a material's own. Another name (`names`), another kind of material (`kinds`,
    which only completes a part that had none) or a stiffness is another material: also a stiffness equal to the one held, since nobody states again
    what stays, and alloys of one metal are equally stiff. A stiffness where none was held completes a part that still `lacked` it. A stiffness alone leaves `stays`, the constants
    a part cannot be worked without: whoever shows the change says that they stand. What is stated with the change is never left behind."""
    told = stated & set(now)
    other = any(renamed(held.get(key), now[key], sized) for key in told & set(names)) or any(key in held and held[key] != now[key] for key in told & set(kinds))
    if not other and not any(key in held or not lacked for key in told & set(stiffness)):
        return []
    return [key for key in belongs if key in held and key not in stated and (other or key not in stays)]
