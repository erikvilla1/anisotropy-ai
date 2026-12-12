"""What a part is and what each of its walls does, read from its part map alone (ADR-0167 amendment 2).

The part map (`part_map.py`) says what the file holds: walls, their sizes, directions and holes, and how they meet. This module reads
that map the way an engineer reads a drawing and adds two things to it:

- each wall's role: a skin, a spar, a rib or a stiffener; a web or a flange of a beam; a leg of an angle, a bend, a wall of a box;
  a plate, a panel, a tube's wall or a shell. The role comes from the shape: which way the wall runs against the part's own length, what it stands on, what
  stands on it, and how it meets the rest. A name the file gives the wall is then checked against it (`name_agrees`): a name says
  what someone called a part, the shape says what it does, and where they disagree the map says so instead of choosing;
- the part's kind: a plate, a tube, an angle, a bent strip (a channel, a Z or a hat said by which way it turns, amendment 15), a
  stiffened panel, a box beam or a closed box, a wing, an I beam or a
  bent tube (amendment 10), a pinned joint, parts that touch, or walls joined some other way. Each kind says in a sentence what was found (`says`), the facts that decided it
  (`why`), and what the shape cannot tell and someone must be asked (`open`): which end of a wing is its root, for example.

Nothing here reads the file again or guesses a number: every size is the map's. A part no rule fits is still described, as walls
joined so, and each wall's role is then "wall".
"""

from __future__ import annotations

import math
import re

import numpy as np

PARALLEL_DEGREES = 20.0  # two directions within this angle run the same way; a direction within it of a plane's normal crosses it
LONG = 1.5  # a part is long, and its first axis its length, when it is at least this many times longer than it is wide
TURNED_BACK_DEGREES = 30.0  # a strip whose two ends' walls face within this angle of each other is turned back on itself (a U or a J)
SHARP_DEGREES = 120.0  # two skins meeting at a corner turned past this are a sharp edge: a wing's trailing edge

# The words a name may use for a role, and the roles they agree with. A name with none of them is not checked.
_NAME_WORDS = {
    "skin": {"skin", "panel", "plate"}, "panel": {"skin", "panel", "plate"}, "plate": {"skin", "panel", "plate", "lug"},
    "spar": {"spar", "web"}, "web": {"spar", "stiffener", "web"}, "rib": {"rib", "end wall"}, "bulkhead": {"rib", "end wall"},
    "frame": {"rib", "end wall"}, "stiffener": {"stiffener"}, "stringer": {"stiffener"}, "tube": {"tube wall", "bend"},
    "pipe": {"tube wall", "bend"}, "elbow": {"bend"}, "leg": {"leg"}, "flange": {"leg", "stiffener", "box wall", "flange"},
    "lug": {"lug", "plate"}, "crown": {"crown"},
}
H_FLANGE = 0.9  # an I beam whose flanges are at least this share of its depth wide is an H beam (a wide-flange I beam)
WHOLE_LENGTH = 0.01  # a beam's walls are as long as each other to within this share of the part's length (amendment 14)


def describe(mapped: dict) -> None:
    """Adds each wall's `role` and the part's `kind` to a part map, in place."""
    walls = {wall["id"]: wall for wall in mapped["walls"]}
    reading = _Reading(mapped, walls)
    kind = (_nothing(reading) or _single(reading) or _wing(reading) or _beam(reading) or _stiffened(reading) or _box(reading)
            or _bent_tube(reading) or _strip(reading) or _pinned(reading) or _touching(reading) or _stepped(reading)
            or _joined(reading))
    for wall in mapped["walls"]:
        role = reading.roles.get(wall["id"], ("wall", "no rule of what a wall does fits it"))
        agrees = _name_agrees(wall["name"], role[0])
        wall["role"] = {"is": role[0], "why": role[1], "name_agrees": agrees}
        if agrees is False:
            kind["open"].append(f"{wall['id']} is named \"{wall['name']}\" but its shape reads as a {role[0]}: {role[1]}; which is it?")
    mapped["kind"] = kind


class _Reading:
    """The facts the rules ask of a map: the part's length, and for each wall what it stands on, crosses and meets."""

    def __init__(self, mapped: dict, walls: dict[str, dict]):
        self.mapped = mapped
        self.walls = walls
        self.roles: dict[str, tuple[str, str]] = {}
        axes = mapped.get("axes") or []
        long = len(axes) >= 2 and axes[0]["size_mm"] >= LONG * axes[1]["size_mm"]
        self.length = np.asarray(axes[0]["direction"], dtype=float) if long else None
        self.length_mm = axes[0]["size_mm"] if long else None
        self.stands_on: dict[str, set[str]] = {w: set() for w in walls}
        self.crosses: dict[str, set[str]] = {w: set() for w in walls}
        self.corners: dict[str, set[str]] = {w: set() for w in walls}
        self.smooth: dict[str, set[str]] = {w: set() for w in walls}
        self.steps: dict[str, set[str]] = {w: set() for w in walls}
        for join in mapped["wall_joins"]:
            one, two = join["wall"], join["with"]
            if join["is"] == "tee":
                base = two if join["stem"] == one else one
                self.stands_on[join["stem"]].add(base)
            elif join["is"] == "crossing":
                self.crosses[one].add(two)
                self.crosses[two].add(one)
            elif join["is"] == "corner" and "length_mm" not in join and self._on(one, two) != self._on(two, one):
                stem, base = (one, two) if self._on(one, two) else (two, one)  # a solid wall standing inside another's outline
                self.stands_on[stem].add(base)
            else:
                getattr(self, {"corner": "corners", "smooth": "smooth", "step": "steps"}[join["is"]])[one].add(two)
                getattr(self, {"corner": "corners", "smooth": "smooth", "step": "steps"}[join["is"]])[two].add(one)
        self.bases = {w: {stem for stem, bases in self.stands_on.items() if w in bases} for w in walls}

    def _on(self, stem: str, base: str) -> bool:
        """Whether a solid wall meeting another at a corner stands inside the other's outline, as a web on a plate, rather than at its
        edge, as the second leg of an angle: its middle, seen square to the other's plane, lies inside the other's rectangle by more
        than its own thickness."""
        x, y = self.walls[stem], self.walls[base]
        if y["normal"] is None:
            return False
        normal, along = np.asarray(y["normal"]), np.asarray(y["along"])
        across = np.cross(normal, along)
        offset = np.asarray(x["centre_mm"]) - np.asarray(y["centre_mm"])
        margin = max(_thickness(x) or 0.0, 0.02 * y["size_mm"][1])
        return abs(offset @ along) < y["size_mm"][0] / 2 - margin and abs(offset @ across) < y["size_mm"][1] / 2 - margin

    def runs_along(self, wall: dict) -> bool:
        return self.length is not None and _angle(wall["along"], self.length) <= PARALLEL_DEGREES

    def faces_along(self, wall: dict) -> bool:
        """Whether a flat wall stands across the part's length: its normal along it, as a rib's."""
        return self.length is not None and wall["normal"] is not None and _angle(wall["normal"], self.length) <= PARALLEL_DEGREES

    def joined(self, wall: str) -> set[str]:
        return (self.stands_on[wall] | self.bases[wall] | self.crosses[wall] | self.corners[wall] | self.smooth[wall]
                | self.steps[wall])

    def free_edges(self, wall: dict) -> int | None:
        """How many of a surface wall's edges meet no other wall; None for a solid wall, whose edges are faces of its own."""
        if wall["drawn_as"] != "mid-surface":
            return None
        return sum(1 for edge in wall["edges"] if not edge.get("meets"))

    def where(self, wall: dict) -> float:
        """How far along the part's length a wall's middle lies."""
        return float(np.asarray(wall["centre_mm"]) @ self.length)


def _kind(name: str, says: str, why: list[str], open_: list[str] | None = None, **more) -> dict:
    return {"is": name, "says": says, "why": why, "open": list(open_ or []), **more}


def _nothing(reading: _Reading) -> dict | None:
    """No wall at all: solid blocks, or nothing the map could read as a wall."""
    if reading.walls:
        return None
    blocks = sum(1 for body in reading.mapped["bodies"] if body["is"] == "block")
    says = "a solid block with no thin walls" if blocks == 1 else f"{blocks} solid blocks with no thin walls"
    return _kind("block", says, ["no two faces of it face each other across a thin wall"],
                 ["a block is not read as walls yet: what does it carry, and how is it held?"])


def _single(reading: _Reading) -> dict | None:
    """One wall and nothing else of note: a plate or panel, a curved panel, a tube, a shell."""
    if len(reading.walls) != 1 or len(reading.mapped["bodies"]) != 1:
        return None
    (wall,) = reading.walls.values()
    shape = wall["shape"]["is"]
    size = f"{_n(wall['size_mm'][0])} x {_n(wall['size_mm'][1])} mm"
    holes = _holes(wall)
    if shape == "flat":
        role = "panel" if wall["drawn_as"] == "mid-surface" else "plate"
        reading.roles[wall["id"]] = (role, "one flat wall")
        says = f"a flat {role} {size}{_thick(wall)}{holes}"
        return _kind("plate", says, ["one flat wall, joined to nothing"], _layup_open(wall))
    if shape == "curved one way" and len(wall["edges"]) == 2:
        reading.roles[wall["id"]] = ("tube wall", "curved one way and closed round on itself, with two ends")
        diameter = 2 * wall["shape"]["radius_mm"][0]
        return _kind("tube", f"a tube {_n(wall['size_mm'][0])} mm long, {_n(diameter)} mm across{_thick(wall)}",
                     ["one wall curved one way that closes round on itself"], _layup_open(wall))
    if shape == "curved one way":
        reading.roles[wall["id"]] = ("panel", "one wall curved one way")
        return _kind("curved panel", f"a panel curved one way, {size}{_thick(wall)}{holes}", ["one wall curved one way"],
                     _layup_open(wall))
    reading.roles[wall["id"]] = ("shell", "one wall curved both ways")
    return _kind("shell", f"a shell curved both ways (a dome or a blade), {size}{_thick(wall)}{holes}",
                 ["one wall curved both ways"], _layup_open(wall))


def _wing(reading: _Reading) -> dict | None:
    """Skins: curved walls running along the part's length and meeting each other round its section. Spars: flat walls along the
    length standing on (or closing against) two skins. Ribs: flat walls across the length, against the skins."""
    if reading.length is None:
        return None
    walls = reading.walls
    skins = {w for w, wall in walls.items() if wall["shape"]["is"] != "flat" and reading.runs_along(wall)}
    skins = {w for w in skins if (reading.smooth[w] | reading.corners[w]) & skins}
    if len(skins) < 2:
        return None
    spars = {w for w, wall in walls.items() if w not in skins and wall["shape"]["is"] == "flat" and reading.runs_along(wall)
             and len((reading.stands_on[w] | reading.corners[w]) & skins) >= 2}
    ribs = {w for w, wall in walls.items() if w not in skins | spars and reading.faces_along(wall)
            and len((reading.stands_on[w] | reading.corners[w]) & skins) >= 2}
    if not spars and not ribs:
        return None
    for w in skins:
        reading.roles[w] = ("skin", "curved, along the span, meeting the other skins round the section")
    for w in spars:
        reading.roles[w] = ("spar", "flat, along the span, standing between the skins")
    for w in ribs:
        reading.roles[w] = ("rib", "flat, across the span, closing the section between the skins")
    edges = []
    for one in skins:
        for join in reading.mapped["wall_joins"]:
            if join["wall"] == one and join["with"] in skins:
                edges.append("a rounded edge" if join["is"] == "smooth" else
                             f"a sharp edge ({_n(join['angle_degrees'])} degrees)" if join["angle_degrees"] >= SHARP_DEGREES else
                             f"a corner ({_n(join['angle_degrees'])} degrees)")
    span = reading.length_mm
    axis = _axis_name(reading.length)
    says = (f"a wing {_n(span)} mm long along {axis}: {_count(len(skins), 'skin')} meeting at {_and(sorted(edges))}, "
            + (f"{_count(len(spars), 'spar')} along the span" if spars else "no spar")
            + (f" and {_count(len(ribs), 'rib')} across it" if ribs else " and no rib"))
    why = [f"{_ids(skins)} curved and running along the length", f"{_ids(spars)} flat along the length between two skins" if spars
           else "no spar drawn", f"{_ids(ribs)} flat across the length against the skins" if ribs else "no rib drawn"]
    open_ = []
    ends = sorted(ribs, key=lambda w: reading.where(walls[w]))
    if ribs:
        first, last = walls[ends[0]], walls[ends[-1]]
        open_.append(f"which end is the root is not in the shape: {_label(first)} at one end or {_label(last)} at the other?")
    else:
        open_.append("which end of the span is the root is not in the shape")
    others = set(walls) - skins - spars - ribs
    if others:
        open_.append(f"{_ids(others)} {'is' if len(others) == 1 else 'are'} not a skin, a spar or a rib: what {'does it' if len(others) == 1 else 'do they'} do?")
    open_ += _layup_open(*walls.values())
    return _kind("wing", says, why, open_, span_mm=span, span_axis=_direction(reading.length))


def _beam(reading: _Reading) -> dict | None:
    """A web standing between two flanges, every wall flat and along the part's length: an I or H beam (ADR-0167 amendment 10). Each
    flange is one wall the web stands on, or two pieces in one plane either side of the web, joined smoothly, each at a corner with
    the web, as a surface model drawn for meshing draws it. The web runs its flanges' whole length (amendment 14): a web stopping
    short of a wall it stands on is a stiffener running out on a skin, not a beam."""
    walls = reading.walls
    if reading.length is None or len(walls) < 3 or any(w["shape"]["is"] != "flat" or w["normal"] is None or not reading.runs_along(w)
                                                       for w in walls.values()):
        return None
    groups: list[set[str]] = []  # walls joined smoothly into one plane: each a flange, or the web
    for w in sorted(walls, key=lambda w: int(w[1:])):
        if not any(w in group for group in groups):
            group, queue = set(), [w]
            while queue:
                one = queue.pop()
                if one not in group:
                    group.add(one)
                    queue.extend(reading.smooth[one])
            groups.append(group)
    if len(groups) != 3:
        return None
    for web in (next(iter(g)) for g in groups if len(g) == 1):
        flanges = [g for g in groups if web not in g]
        normal = np.asarray(walls[web]["normal"], dtype=float)
        centre = np.asarray(walls[web]["centre_mm"], dtype=float)
        if reading.joined(web) != flanges[0] | flanges[1] or any(reading.joined(p) - g != {web} for g in flanges for p in g):
            continue
        if any(abs(walls[p]["size_mm"][0] - walls[web]["size_mm"][0]) > WHOLE_LENGTH * reading.length_mm for g in flanges for p in g):
            continue  # the web stops short of a flange's ends, or a flange of the web's (amendment 14)
        sides = [sorted(np.sign(round(float((np.asarray(walls[p]["centre_mm"]) - centre) @ normal), 6)) for p in g) for g in flanges]
        whole = [len(g) == 1 and g <= reading.stands_on[web] for g in flanges]
        split = [len(g) == 2 and g <= reading.corners[web] and side == [-1.0, 1.0] for g, side in zip(flanges, sides, strict=True)]
        planes = [np.asarray(walls[next(iter(g))]["normal"], dtype=float) for g in flanges]
        if not all(a or b for a, b in zip(whole, split, strict=True)) or _angle(*planes) > PARALLEL_DEGREES or any(
                _angle(plane, normal) < 90 - PARALLEL_DEGREES for plane in planes):
            continue
        depth = abs(float((np.asarray(walls[next(iter(flanges[0]))]["centre_mm"]) - np.asarray(walls[next(iter(flanges[1]))]["centre_mm"]))
                          @ planes[0]))
        widths = sorted(sum(walls[p]["size_mm"][1] for p in g) for g in flanges)
        reading.roles[web] = ("web", "flat, along the length, standing between the two flanges")
        for g, cut in zip(flanges, split, strict=True):
            for p in g:
                reading.roles[p] = ("flange", "flat, along the length, one of two pieces of a flange either side of the web" if cut
                                    else "flat, along the length, the web standing on it")
        wide = widths[0] >= H_FLANGE * depth
        name = "an H beam" if wide else "an I beam"
        flanged = (f"two flanges {_n(widths[0])} mm wide" if _n(widths[0]) == _n(widths[1])
                   else f"two flanges {_n(widths[0])} and {_n(widths[1])} mm wide")
        says = f"{name} {_n(reading.length_mm)} mm long along {_axis_name(reading.length)}: a web {_n(depth)} mm deep between {flanged}"
        if any(split):
            says += ", " + ("each" if all(split) else "one") + " drawn in two pieces either side of the web"
        why = [f"{web} flat along the length, standing between {_ids(flanges[0] | flanges[1])}"]
        why += [f"{_ids(g)} one flange in two pieces in one plane either side of {web}" for g, cut in zip(flanges, split, strict=True) if cut]
        why += ["its flanges about as wide as it is deep: an H beam, an I beam with wide flanges"] if wide else []
        return _kind("I beam", says, why, _layup_open(*walls.values()), depth_mm=depth)
    return None


def _stiffened(reading: _Reading) -> dict | None:
    """Flat walls standing on another wall, each with a free edge or nothing standing on it: stiffeners on a skin."""
    stems = {w for w, bases in reading.stands_on.items() if len(bases) == 1 and not reading.bases[w]
             and (reading.free_edges(reading.walls[w]) or reading.walls[w]["drawn_as"] == "solid")}
    if not stems:
        return None
    skins = set().union(*(reading.stands_on[w] for w in stems))
    if (skins | stems) != set(reading.walls) or skins & stems:
        return None
    for w in skins:
        reading.roles[w] = ("skin", f"{_count(len(reading.bases[w]), 'stiffener')} standing on it")
    for w in stems:
        reading.roles[w] = ("stiffener", "standing on the skin with its other edge free")
    lengths = {_axis_name(np.asarray(reading.walls[w]["along"])) for w in stems}
    runs = f" along {lengths.pop()}" if len(lengths) == 1 else ""
    says = f"a stiffened panel: {'a skin' if len(skins) == 1 else _count(len(skins), 'skin')} with {_count(len(stems), 'stiffener')}{runs}"
    return _kind("stiffened panel", says, [f"{_ids(stems)} standing on {_ids(skins)}"], _layup_open(*reading.walls.values()))


def _box(reading: _Reading) -> dict | None:
    """Flat walls along the part's length joined edge to edge into a ring: a box beam; with walls across it at both ends, closed.
    Walls closing round more than one cell, or skins running past the webs standing on them, are a box of skins and webs
    (`_skins_and_webs`, ADR-0167 amendment 11)."""
    if reading.length is None or not all(wall["shape"]["is"] == "flat" for wall in reading.walls.values()):
        return None
    ring = {w for w, wall in reading.walls.items() if reading.runs_along(wall) and not reading.faces_along(wall)}
    ends = set(reading.walls) - ring
    if not all(reading.faces_along(reading.walls[w]) for w in ends):
        return None
    if len(ring) < 3 or not all(len(reading.corners[w] & ring) == 2 for w in ring) or not _connected(
            ring, lambda w: reading.corners[w] & ring) or _in_one_plane(reading, ring):
        return _skins_and_webs(reading, ring, ends)
    for w in ring:
        reading.roles[w] = ("box wall", "flat, along the length, joined to two others edge to edge round the section")
    for w in ends:
        reading.roles[w] = ("end wall", "flat, across the length, closing an end")
    closed = len(ends) >= 2
    says = (f"a {'closed box' if closed else 'box beam'} {_n(reading.length_mm)} mm long along {_axis_name(reading.length)}: "
            f"{_count(len(ring), 'wall')} round its section" + (f" and {_count(len(ends), 'end wall')}" if ends else ", its ends open"))
    return _kind("closed box" if closed else "box beam", says, [f"{_ids(ring)} joined into a ring round the length"],
                 _layup_open(*reading.walls.values()))


def _in_one_plane(reading: _Reading, ring: set[str]) -> bool:
    """Whether two walls of a ring lie in one plane (ADR-0167 amendment 13): a ring round a cell has each wall in a plane of its own,
    while four walls meeting at one line (a cross, a skin with a blade standing on each side of it at one place) are joined each
    to two others and close round nothing."""
    walls = sorted(ring, key=lambda w: int(w[1:]))
    for k, one in enumerate(walls):
        normal = np.asarray(reading.walls[one]["normal"], dtype=float)
        centre = np.asarray(reading.walls[one]["centre_mm"], dtype=float)
        for two in walls[k + 1:]:
            other = np.asarray(reading.walls[two]["normal"], dtype=float)
            apart = float((np.asarray(reading.walls[two]["centre_mm"], dtype=float) - centre) @ normal)
            thick = max(float(reading.walls[w].get("thickness_mm") or 0.0) for w in (one, two))
            if abs(abs(float(normal @ other)) - 1.0) < 1e-6 and abs(apart) <= thick / 2 + 1e-6:
                return True
    return False


def _skins_and_webs(reading: _Reading, along: set[str], ends: set[str]) -> dict | None:
    """Skins, parallel, with webs standing between them, square to them, closing round at least one cell: a box beam of more
    than one cell, or one whose skins run past its webs, as a wing box's covers run past its spars (ADR-0167 amendment 11). A wall
    drawn in pieces in one plane (joined smoothly, as a model drawn for meshing draws a skin cut where a web stands) is one wall
    here. A wall standing on a skin with nothing else on it is a stiffener. Which walls are the skins: the walls the webs stand on
    (where a web stands on a skin, a tee), else the fewer."""
    walls = reading.walls
    if any(reading.joined(w) - along - ends for w in along) or any(reading.crosses[w] | reading.steps[w] for w in along):
        return None
    group_of: dict[str, int] = {}
    groups: list[set[str]] = []
    for w in sorted(along, key=lambda w: int(w[1:])):
        if w not in group_of:
            group, queue = set(), [w]
            while queue:
                one = queue.pop()
                if one not in group:
                    group.add(one)
                    queue.extend(reading.smooth[one] & along)
            for one in group:
                group_of[one] = len(groups)
            groups.append(group)
    near = {n: set() for n in range(len(groups))}
    stands = {n: set() for n in range(len(groups))}  # each group, the groups it stands on
    for w in along:
        for other in (reading.corners[w] | reading.stands_on[w] | reading.bases[w]) & along:
            if group_of[other] != group_of[w]:
                near[group_of[w]].add(group_of[other])
        stands[group_of[w]] |= {group_of[b] for b in reading.stands_on[w] & along}
    pairs = sum(len(n) for n in near.values()) // 2
    if not _connected(set(near), lambda n: near[n]) or pairs - len(groups) + 1 < 1:
        return None  # not one part, or no cell closed
    normal = {n: np.asarray(walls[next(iter(g))]["normal"], dtype=float) for n, g in enumerate(groups)}
    centre = {n: np.mean([np.asarray(walls[w]["centre_mm"], dtype=float) for w in g], axis=0) for n, g in enumerate(groups)}
    family = [{0}]
    for n in range(1, len(groups)):
        for f in family:
            if _angle(normal[n], normal[next(iter(f))]) <= PARALLEL_DEGREES:
                f.add(n)
                break
        else:
            family.append({n})
    if len(family) != 2 or abs(90 - _angle(normal[next(iter(family[0]))], normal[next(iter(family[1]))])) > PARALLEL_DEGREES:
        return None

    def read_as(skins: set[int], webs: set[int]) -> tuple[set[int], set[int]] | None:
        """The webs and stiffeners, where `skins` are the skins: each web joined to two skins either side of it along their normal,
        each stiffener to one skin only; each skin joined to two webs or more and to no skin."""
        up = normal[next(iter(skins))]
        between, stiffeners = set(), set()
        for n in webs:
            on = near[n] & skins
            heights = sorted(float((centre[k] - centre[n]) @ up) for k in on)
            if near[n] - skins:
                return None
            if len(on) == 2 and heights[0] < 0 < heights[1]:
                between.add(n)
            elif len(on) == 1 and stands[n] == on:
                stiffeners.add(n)
            else:
                return None
        if len(between) < 2 or any(near[k] & skins or len(near[k] & between) < 2 for k in skins):
            return None
        return between, stiffeners

    found = []
    for skins, webs in ((family[0], family[1]), (family[1], family[0])):
        read = read_as(skins, webs)
        if read is not None:
            standing = sum(1 for n in read[0] | read[1] if stands[n] & skins)
            found.append((-standing, len(skins), sorted(min(int(w[1:]) for w in groups[k]) for k in skins), skins, *read))
    if not found:
        return None
    *_, skins, webs, stiffeners = min(found, key=lambda f: f[:3])
    run_past = all(stands[n] == near[n] for n in webs)  # every web stands on the skins, none meets one at a corner
    cells = pairs - len(groups) + 1
    named = {"skin": skins, "web": webs, "stiffener": stiffeners}
    pieces = any(len(groups[n]) > 1 for n in range(len(groups)))
    for role, members in named.items():
        why = {"skin": "flat, along the length, the box's webs joined to it", "web": "flat, along the length, standing between the two skins",
               "stiffener": "flat, along the length, standing on a skin with its other edge free"}[role]
        for n in members:
            for w in groups[n]:
                reading.roles[w] = (role, why + (", one of its pieces in one plane" if len(groups[n]) > 1 else ""))
    for w in ends:
        reading.roles[w] = ("end wall", "flat, across the length, closing an end")
    closed = len(ends) >= 2
    says = (f"a {'closed box' if closed else 'box beam'} {_n(reading.length_mm)} mm long along {_axis_name(reading.length)}: "
            f"{_count(len(skins), 'skin')} and {_count(len(webs), 'web')} between them, {_count(cells, 'cell')}"
            + (", the skins running past the webs" if run_past else "")
            + (f", {_count(len(stiffeners), 'stiffener')} on a skin" if stiffeners else "")
            + (" (a skin or web drawn in pieces in one plane counts as one)" if pieces else "")
            + (f", {_count(len(ends), 'end wall')}" if ends else ", its ends open"))
    ids = {role: set().union(*(groups[n] for n in members)) if members else set() for role, members in named.items()}
    skin_ids = _and(["+".join(sorted(groups[n], key=lambda w: int(w[1:]))) for n in sorted(skins, key=lambda n: min(
        int(w[1:]) for w in groups[n]))])
    why = [f"{_ids(ids['web'])} flat along the length, each standing between the skins {skin_ids}",
           f"{_count(cells, 'cell')} closed round by skins and webs"]
    why += [f"{_ids(ids['stiffener'])} standing on a skin with its other edge free"] if stiffeners else []
    return _kind("closed box" if closed else "box beam", says, why, _layup_open(*walls.values()), cells=cells)


def _bent_tube(reading: _Reading) -> dict | None:
    """Walls each closed round on itself, joined end to end one after another: a tube with bends in it, an elbow (ADR-0167 amendment
    10). A wall is closed round on itself where it is curved and has two ends and no side: drawn as a surface, two edges; drawn as a
    solid, whose edges are its free faces, as many as it has ends not joined to the next wall. A wall curved one way is a straight
    length, one curved both ways a bend."""
    walls = reading.walls
    links = {w: reading.smooth[w] | reading.corners[w] for w in walls}
    if len(walls) < 2 or any(w["shape"]["is"] == "flat" or len(w["edges"]) + (len(links[i]) if w["drawn_as"] == "solid" else 0) != 2
                             for i, w in walls.items()):
        return None
    if any(reading.joined(w) - links[w] for w in walls) or any(len(n) > 2 for n in links.values()):
        return None
    if not _connected(set(walls), lambda w: links[w]) or sum(len(n) for n in links.values()) != 2 * (len(walls) - 1):
        return None  # not one open chain
    straight = [w for w in walls if walls[w]["shape"]["is"] == "curved one way"]
    bends = [w for w in walls if walls[w]["shape"]["is"] != "curved one way"]
    mitres = sum(1 for w in walls for n in reading.corners[w]) // 2
    if not bends and not mitres:
        return None
    for w in straight:
        reading.roles[w] = ("tube wall", "curved one way and closed round on itself: a straight length of the tube")
    for w in bends:
        reading.roles[w] = ("bend", "curved both ways and closed round on itself: the tube turning between its straight lengths")
    across = sorted({_n(2 * walls[w]["shape"]["radius_mm"][0]) for w in straight}, key=float)
    says = (f"a bent tube{' ' + _and([a + ' mm' for a in across]) + ' across' if across else ''}: "
            f"{_count(len(straight), 'straight length')} and {_count(len(bends), 'bend')}"
            + (f", turning at {_count(mitres, 'sharp corner')}" if mitres else ""))
    why = [f"{_ids(set(walls))} each closed round on itself, joined end to end"]
    return _kind("bent tube", says, why, _layup_open(*walls.values()))


def _strip(reading: _Reading) -> dict | None:
    """Walls joined one after another, by bends or corners and nothing else: an angle, a strip turned back on itself, a bent strip."""
    walls = reading.walls
    links = {w: reading.smooth[w] | reading.corners[w] for w in walls}
    if len(walls) < 2 or any(len(n) > 2 for n in links.values()) or any(reading.joined(w) - links[w] for w in walls):
        return None
    if not _connected(set(walls), lambda w: links[w]) or sum(len(n) for n in links.values()) != 2 * (len(walls) - 1):
        return None  # not one open chain
    if any(walls[w]["shape"]["is"] != "flat" and links[w] - reading.smooth[w] for w in walls):
        return None  # a curved wall another meets sharp is no bend (a fin on a tube; amendment 13)
    flats = [w for w in walls if walls[w]["shape"]["is"] == "flat"]
    bends = [w for w in walls if walls[w]["shape"]["is"] != "flat"]
    ends = [w for w in walls if len(links[w]) == 1]
    for w in flats:
        reading.roles[w] = ("leg", "flat, one of the strip's straight parts")
    for w in bends:
        reading.roles[w] = ("bend", "curved one way, joining two straight parts smoothly")
    first, last = walls[ends[0]], walls[ends[1]]
    chain, before = [ends[0]], None  # the walls in the order they run, from one end to the other
    while len(chain) < len(walls):
        before, chain = chain[-1], chain + [next(n for n in sorted(links[chain[-1]]) if n != before)]
    straight = [walls[w] for w in chain if walls[w]["shape"]["is"] == "flat"]
    way = _section_way(straight)
    bent = ", joined by bends" if bends else ""
    if first["normal"] is not None and last["normal"] is not None:
        turned = math.degrees(math.acos(min(1.0, abs(float(np.dot(first["normal"], last["normal"]))))))
        if turned <= TURNED_BACK_DEGREES and way is not None:  # a channel, a Z or a hat: which way each part turns (amendment 15)
            named = _turned_back(straight, way, bent)
            if named is not None:
                says, why, roles = named
                for w, role in zip((w for w in chain if walls[w]["shape"]["is"] == "flat"), roles, strict=True):
                    reading.roles[w] = role
                return _kind("bent strip", says, [f"its end parts {ends[0]} and {ends[1]} face the same way", why],
                             _layup_open(*walls.values()))
        if turned <= TURNED_BACK_DEGREES:
            says = f"a strip turned back on itself (a U or a J): {_count(len(flats), 'straight part')} and {_count(len(bends), 'bend')}"
            return _kind("bent strip", says, [f"its end parts {ends[0]} and {ends[1]} face the same way"], _layup_open(*walls.values()))
        if len(flats) == 2:
            if way is not None:  # its legs across its section and its length along it (amendment 15)
                (one, _, long_one), (two, _, long_two) = (_across(w, way) for w in straight)
                says = (f"an angle {_n(max(long_one, long_two))} mm long along {_axis_name(way)}: two legs {_n(one)} and {_n(two)} mm "
                        f"wide, their planes {_n(turned)} degrees apart{bent.replace('bends', 'a bend')}")
            else:
                says = (f"an angle: two legs, {_n(first['size_mm'][0])} and {_n(last['size_mm'][0])} mm long, their planes "
                        f"{_n(turned)} degrees apart" + (", joined by a bend" if bends else ""))
            return _kind("angle", says, [f"two flat legs {ends[0]} and {ends[1]}, joined " + ("by a bend" if bends else "at a corner")],
                         _layup_open(*walls.values()))
    says = f"a bent strip: {_count(len(flats), 'straight part')} and {_count(len(bends), 'bend')}"
    return _kind("bent strip", says, ["walls joined one after another"], _layup_open(*walls.values()))


def _section_way(straight: list[dict]) -> np.ndarray | None:
    """The way flat walls joined one after another all run along, a section swept along a length (amendment 15): the line two of
    them meet along, every one's facing square to it; None where they share none."""
    normals = [np.asarray(w["normal"], dtype=float) for w in straight if w["normal"] is not None]
    if len(normals) < 2 or len(normals) != len(straight):
        return None
    way = next((np.cross(a, b) for a in normals for b in normals if _angle(a, b) > PARALLEL_DEGREES), None)
    if way is None:
        return None
    way = way / np.linalg.norm(way)
    return way if all(_angle(n, way) >= 90 - PARALLEL_DEGREES for n in normals) else None


def _across(wall: dict, way: np.ndarray) -> tuple[float, float, float]:
    """A flat wall of a section swept along `way`: its width across the section, and its length along `way`, from its size along
    and across it, and its place across the section (its centre's, square to `way`)."""
    long, wide = wall["size_mm"]
    along = _angle(wall["along"], way) <= 45
    return (wide if along else long), float(np.asarray(wall["centre_mm"], dtype=float) @ way), (long if along else wide)


def _turns(straight: list[dict], way: np.ndarray) -> list[int]:
    """Which way the section turns from each flat wall to the next, about `way`: +1 one way, -1 the other. Each wall is its segment
    across the section, from its centre half its width each way; the ends of two walls nearest each other are where they join."""
    segments = []
    for wall in straight:
        width = _across(wall, way)[0]
        normal = np.asarray(wall["normal"], dtype=float)
        u = np.cross(way, normal)
        u = u / np.linalg.norm(u)
        centre = np.asarray(wall["centre_mm"], dtype=float)
        segments.append((centre - u * width / 2, centre + u * width / 2))
    signs = []
    for (a0, a1), (b0, b1) in zip(segments, segments[1:], strict=False):
        _, i, j = min((float(np.linalg.norm(p - q)), i, j) for i, p in enumerate((a0, a1)) for j, q in enumerate((b0, b1)))
        into = (a1 - a0) if i == 1 else (a0 - a1)  # along the first toward where they join
        out = (b1 - b0) if j == 0 else (b0 - b1)  # along the second away from it
        signs.append(1 if float(way @ np.cross(into, out)) > 0 else -1)
    return signs


def _turned_back(straight: list[dict], way: np.ndarray, bent: str) -> tuple[str, str, list[tuple[str, str]]] | None:
    """A strip whose end parts face the same way, by which way it turns at each corner (amendment 15): three parts turning one way
    are a channel (a U, a C or a J), turning opposite ways a Z, each a web between two flanges; five parts turning out, in, in, out
    are a hat, a crown on two webs with a flange (its brim) either side. Answers the words, why, and each flat part's role in order;
    None for any other."""
    turns = _turns(straight, way)
    widths = [_across(w, way)[0] for w in straight]
    long = max(_across(w, way)[2] for w in straight)
    pair = lambda a, b: f"{_n(a)} mm" if _n(a) == _n(b) else f"{_n(a)} and {_n(b)} mm"  # noqa: E731
    run = f"{_n(long)} mm long along {_axis_name(way)}"
    flange = ("flange", "flat, at an end of the section, turning off the web")
    web = ("web", "flat, between the section's two flanges")
    if len(straight) == 3 and turns[0] == turns[1]:
        return (f"a channel (a U, a C or a J) {run}: a web {_n(widths[1])} mm deep, its flanges {pair(widths[0], widths[2])} wide "
                f"turning the same way from it{bent}", "its end parts turn the same way from the part between them", [flange, web, flange])
    if len(straight) == 3:
        return (f"a Z section {run}: a web {_n(widths[1])} mm deep, its flanges {pair(widths[0], widths[2])} wide turning opposite "
                f"ways from it{bent}", "its end parts turn opposite ways from the part between them", [flange, web, flange])
    if len(straight) == 5 and turns[0] == turns[3] == -turns[1] and turns[1] == turns[2]:
        side = ("web", "flat, one of the hat's two sides, between its crown and a brim")
        brim = ("flange", "flat, a brim of the hat at an end of the section, turning out from a side")
        return (f"a hat section {run}: a crown {_n(widths[2])} mm wide on two sides {pair(widths[1], widths[3])} high, a brim "
                f"{pair(widths[0], widths[4])} wide either side{bent}", "it turns out, in, in and out: a crown on two sides with a brim "
                "either side", [brim, side, ("crown", "flat, the hat's top between its two sides"), side, brim])
    return None


def _pinned(reading: _Reading) -> dict | None:
    """One wall with a round hole and a solid block touching it there: a lug with a pin or a fastener through its hole."""
    if len(reading.walls) != 1:
        return None
    bodies = {body["id"]: body for body in reading.mapped["bodies"]}
    for join in reading.mapped["body_joins"]:
        one, two = (bodies[b] for b in join["bodies"])
        for body, block in ((one, two), (two, one)):
            if block["is"] != "block":
                continue
            for w in body["walls"]:
                wall = reading.walls[w]
                for hole in wall["holes"]:
                    if hole["is"] == "round" and wall["normal"] is not None and _in_plane_distance(
                            wall, block["centre_mm"], hole["centre_mm"]) < hole["diameter_mm"] / 2:
                        reading.roles[w] = ("lug", f"a hole of {_n(hole['diameter_mm'])} mm with a pin through it")
                        says = (f"a pinned joint: a lug {_n(wall['size_mm'][0])} x {_n(wall['size_mm'][1])} mm{_thick(wall)}, with a pin "
                                f"through its {_n(hole['diameter_mm'])} mm hole")
                        return _kind("pinned joint", says, [f"block {block['id']} touches {w} at its hole {hole['id']}"],
                                     ["the pin's material and fit, and how the lug is loaded, are not in the shape"])
    return None


def _touching(reading: _Reading) -> dict | None:
    """Separate bodies, each walls of its own, that touch and are not joined into one: parts of an assembly resting on each other."""
    mapped = reading.mapped
    if len(mapped["bodies"]) < 2 or not mapped["body_joins"] or mapped["wall_joins"]:
        return None
    for wall in reading.walls.values():
        reading.roles[wall["id"]] = ("plate" if wall["shape"]["is"] == "flat" else "wall", "a part of its own, touching others")
    alike: dict[str, int] = {}
    for w in reading.walls.values():
        what = f"{'plate' if w['shape']['is'] == 'flat' else 'wall'} {_n(w['size_mm'][0])} x {_n(w['size_mm'][1])} mm{_thick(w)}"
        alike[what] = alike.get(what, 0) + 1
    parts = [("a " if n == 1 else f"{n} ") + (what if n == 1 else what.replace(" ", "s ", 1)) for what, n in alike.items()]
    says = f"{len(mapped['bodies'])} separate parts that touch: {_and(parts)}"
    return _kind("parts that touch", says, [f"{len(mapped['body_joins'])} places where two bodies touch, none joined into one"],
                 ["parts that touch are not joined: are they bonded, fastened or only resting on each other?"])


def _stepped(reading: _Reading) -> dict | None:
    """Flat walls side by side in one plane, of different thicknesses: a plate with a step in its thickness."""
    walls = reading.walls
    if len(walls) < 2 or any(reading.joined(w) - reading.steps[w] for w in walls) or not _connected(set(walls), lambda w: reading.steps[w]):
        return None
    for wall in walls.values():
        reading.roles[wall["id"]] = ("plate", "a part of the plate of one thickness")
    thicknesses = sorted({_n(_thickness(w) or 0.0, 2) for w in walls.values()}, key=float)
    return _kind("stepped plate", f"a plate stepping in thickness: {_and([t + ' mm' for t in thicknesses])}",
                 [f"{_ids(set(walls))} side by side, of different thicknesses"], _layup_open(*walls.values()))


def _joined(reading: _Reading) -> dict:
    """What no rule above fits: the walls and how they meet, counted."""
    kinds: dict[str, int] = {}
    for join in reading.mapped["wall_joins"]:
        kinds[join["is"]] = kinds.get(join["is"], 0) + 1
    meets = ", ".join(f"{_count(n, kind)}" for kind, n in sorted(kinds.items()))
    says = f"{_count(len(reading.walls), 'wall')}" + (f" joined by {meets}" if meets else "")
    return _kind("walls", says, ["no rule of a known kind fits it"], ["what is this part, and what does it carry?"])


# --- small helpers ------------------------------------------------------------------------------------------------------------------

def _angle(one, two) -> float:
    """The angle between two lines, 0 to 90 degrees."""
    one, two = np.asarray(one, dtype=float), np.asarray(two, dtype=float)
    return math.degrees(math.acos(min(1.0, abs(float(one @ two)) / (np.linalg.norm(one) * np.linalg.norm(two)))))


def _connected(nodes: set[str], neighbours) -> bool:
    if not nodes:
        return False
    seen, queue = set(), [next(iter(nodes))]
    while queue:
        node = queue.pop()
        if node not in seen:
            seen.add(node)
            queue.extend(n for n in neighbours(node) if n in nodes)
    return seen == nodes


def _in_plane_distance(wall: dict, point, other) -> float:
    offset = np.asarray(point, dtype=float) - np.asarray(other, dtype=float)
    normal = np.asarray(wall["normal"], dtype=float)
    return float(np.linalg.norm(offset - (offset @ normal) * normal))


def _thickness(wall: dict) -> float | None:
    if wall["thickness_mm"] is not None:
        return wall["thickness_mm"]
    return max(wall["thickness_range_mm"]) if wall["thickness_range_mm"] else None


def _thick(wall: dict) -> str:
    if wall["drawn_as"] == "mid-surface":
        return " (a surface: its layup gives its thickness)"
    if wall["constant_thickness"]:
        return f", {_n(wall['thickness_mm'], 2)} mm thick"
    low, high = wall["thickness_range_mm"]
    return f", {_n(low, 2)} to {_n(high, 2)} mm thick"


def _holes(wall: dict) -> str:
    round_ = sorted(hole["diameter_mm"] for hole in wall["holes"] if hole["is"] == "round")
    other = sum(1 for hole in wall["holes"] if hole["is"] != "round")
    parts = []
    if round_:
        sizes = sorted({_n(d) for d in round_}, key=float)
        parts.append(f"{_count(len(round_), 'round hole')} ({_and([s + ' mm' for s in sizes])})")
    if other:
        parts.append(_count(other, "other cut-out"))
    return f", with {_and(parts)}" if parts else ""


def _layup_open(*walls: dict) -> list[str]:
    """What the shape never says: the material and layup of every wall drawn as a surface (a solid's says its thickness only)."""
    surfaces = [w["id"] for w in walls if w["drawn_as"] == "mid-surface"]
    if surfaces:
        return [f"the material and layup of {_ids(set(surfaces))} (a surface carries none)"]
    return ["the material and layup (a STEP file carries none)"]


def _name_agrees(name: str | None, role: str) -> bool | None:
    """Whether a wall's name agrees with its role: None when the name uses no word for a role."""
    if not name:
        return None
    words = set(re.findall(r"[a-z]+", name.lower()))
    said = [roles for word, roles in _NAME_WORDS.items() if word in words or word + "s" in words]
    if not said:
        return None
    return any(role in roles for roles in said)


def _axis_name(direction) -> str:
    direction = np.asarray(direction, dtype=float)
    for name, axis in (("x", (1, 0, 0)), ("y", (0, 1, 0)), ("z", (0, 0, 1))):
        if _angle(direction, axis) <= 5.0:
            return name
    return "(" + ", ".join(f"{v:.3f}" for v in direction) + ")"


def _direction(direction) -> list[float]:
    return [round(float(v), 9) + 0.0 for v in direction]


def _label(wall: dict) -> str:
    return f"{wall['id']} \"{wall['name']}\"" if wall["name"] else wall["id"]


def _ids(ids: set[str]) -> str:
    return _and(sorted(ids, key=lambda w: int(w[1:])))


def _and(items: list[str]) -> str:
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _count(n: int, thing: str) -> str:
    return f"{n} {thing}" + ("" if n == 1 else ("es" if thing.endswith(("s", "x")) else "s"))


def _n(value: float, decimals: int = 1) -> str:
    """A number as an engineer writes it: to `decimals` places, without trailing zeros."""
    text = f"{value:.{decimals}f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text
