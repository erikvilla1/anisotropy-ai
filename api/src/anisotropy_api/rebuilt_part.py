"""A customer's part rebuilt from its own file as named sizes (ADR-0226), as the page and the agents name it.

The fea package rebuilds a flat part read from a STEP file as an `anisotropy.drawn-part.v2` description whose numbers are named sizes
(`anisotropy_fea.part_rebuild`), and draws it again to prove it is the file's part (`studio_tool.py part-match` with `rebuild`). The
names follow one grammar, so that what each size is can be said from its name alone, here, wherever the part is shown: the answer of
`POST /v1/part-matches`, the size a sentence changes (`change_size`, `part_start.part_shown`) and a finished model kept as a design
(`design_library.kept_design`). Nothing here reads a file or draws; the part's description and sizes are the page's, sent back as the
model holds them, and checked against these names.

The grammar (ADR-0226):

- the outline: `width_mm` (across the part, x), `length_mm` (along it, y), `diameter_mm` (a round part), `chord_mm` (a NACA four-digit
  airfoil; x then runs along the chord from the nose, y toward the upper surface) (ADR-0226 amendment 3), and the three numbers its
  digits stand for, each in percent of the chord: `camber_percent`, `camber_position_percent` (where the camber is largest, from the
  nose) and `thickness_percent` (amendment 14); a polygon's corners step at
  `step_x<k>_mm` and `step_y<k>_mm`, the k-th place from the corner; its rounded corners' radius `corner_radius_mm` (outside corners)
  and `inside_corner_radius_mm` (inside corners), with a letter for each radius where corners of one kind have several
  (`corner_a_radius_mm`, in the order met going round the outline from its corner nearest the origin) (ADR-0226 amendment 2);
- the flanges (ADR-0226 amendment 4): `flange_height_mm` and `flange_angle_degrees` (one flange), `flanges_height_mm` and
  `flanges_angle_degrees` (several of one height and angle), a letter each where there are several families (`flange_a_height_mm`);
  where a part has flanges its outline's width and length are its base wall's; a bent flange's bend radius, at the middle of the
  wall's thickness, `bend_radius_mm` (one radius) or `bend_a_radius_mm`, `bend_b_radius_mm`, ... (several, in the order the flanges
  are built out from the base wall) (ADR-0226 amendment 5); a flange along part of a side, a tab, by its family's `flange_length_mm`
  and, where it is neither centred nor at an end of its side, `flange_along_mm`, where its middle is along that side from its end
  (`flanges_along_mm`, `flanges_along_2_mm`, ... each place of a family of several) (ADR-0226 amendment 7); a tab set in from its
  sheet's edge as a CAD program stands it, by `tab_inset_mm`, how far in from that edge the walls meet drawn sharp, and its bend
  reliefs beside its ends by `relief_width_mm` (along the side) and `relief_depth_mm` (into the sheet from that line), a letter each
  where tabs differ (`tab_inset_a_mm`, `relief_a_width_mm`, `relief_a_depth_mm`, in the order the flanges are built) (ADR-0226
  amendment 12), a round-ended relief's depth to the bottom of its round (amendment 13);
- a part of one section swept along its length, its walls standing on each other (amendment 15) or closing round a cell (a box beam,
  amendment 18; a section names `height_mm`): the section's `width_mm` across it (x) and `height_mm` (z, from its bottom to its top;
  z from the wall most walls stand on toward them, or square to a closed box's widest side), the part's `length_mm` along
  it (y), and each other place where a wall of the section stands or turns `step_x<k>_mm` (across) or `step_z<k>_mm` (up), the k-th
  from the side where x or z is least; a place as far in from the far side is that size taken back from the width or height; where
  a wall starts or ends short of the part's ends (a stiffener running out, amendment 21) `step_y<k>_mm` (along), the k-th from its
  end where y is least, a place as far in from the other end that size taken back from the length;
- the holes: a kind (`hole`, `slot`, `cutout`; `notch`, a rectangle cut into an airfoil's surface, amendment 23), a letter when the
  part has more than one family of that kind (`hole_a`, `hole_b`), a number when a family is placed in more than one row or one by
  one (`hole_a_2`), then what the size is: `diameter_mm`; `length_mm` and `width_mm` (a slot, or a cutout's `width_mm` and
  `height_mm`, a notch's `width_mm` and `depth_mm`); `corner_radius_mm` (a cutout's rounded corners); `x_mm` and
  `y_mm` (where the first one's centre is); `count`,
  `pitch_mm` (or `pitch_x_mm` and `pitch_y_mm`, a slanting row) and `row_pitch_mm` (or `row_pitch_x_mm`, `row_pitch_y_mm`); holes in a
  flange (ADR-0226 amendment 6) are placed in the flange's own axes: `along_mm` (along it, from the end of the edge it stands on) and
  `up_mm` (up it, from that edge), `pitch_along_mm`, `pitch_up_mm`, `row_pitch_along_mm`, `row_pitch_up_mm`; holes in a wall of a
  section swept along the part (amendment 16) are placed in that wall's own axes: `along_mm` (along the part, y, from its end where y
  is least) and `across_mm` (across the wall, from its lower edge, or from its edge where x is least where it lies flat), a cutout's
  `width_mm` along the part and `height_mm` across its wall, `pitch_along_mm`, `pitch_across_mm`, `row_pitch_along_mm`,
  `row_pitch_across_mm`; a family of holes is one family whatever wall each is in.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

REBUILT_DESIGN = "rebuilt-from-your-file"  # the id a model's `design` holds for a part rebuilt from its own file: no library design's
NAME = "Your part, rebuilt from its file"
WORDS = ("A flat part read from the engineer's own STEP file and rebuilt as named sizes: its outline (a rectangle, a polygon of straight "
         "edges, a circle or a NACA four-digit airfoil by its camber, where that is largest and its thickness, each in percent of its "
         "chord, its corners sharp or rounded), its holes (round holes, slots and cutouts, a "
         "cutout's corners sharp or rounded, those in a row by their count and spacing) and any flanges standing on its straight sides "
         "(each a rectangle along a side, the whole of it or part of it as a tab by its length and where its middle is along the side, by "
         "its height and its angle from the wall it stands on, flanges of one height, angle and length sharing those sizes: a bracket, a "
         "channel, a Z or a hat section), a tab set in from its sheet's edge and relieved beside its ends as a CAD program draws it "
         "(square or round-ended reliefs), "
         "or walls standing on each other or closing round a cell as one section swept along the part's length (an I or T beam, a "
         "panel with blades, a wing box whose skins run past its spars, a box beam with or without webs inside it, a stiffener "
         "running out short of its skin's ends: each place where a wall of the section stands or turns, or starts or ends along the "
         "part, a size of it, holes in its walls placed along the part and across their wall), "
         "each joined sharp or by a bend, a bend's radius taken at "
         "the middle of the wall's thickness and its walls' sizes reaching where they would meet drawn sharp, a flange's holes placed "
         "along it from the end of the edge it stands on and up it from that edge. Drawn again at these sizes it is the file's part "
         "to within 0.01 mm. Places are measured from the corner of the part's outline where x and y are least (where a rounded corner's "
         "sides would meet; a round part's centre; an airfoil's nose); y runs along the part, x across it (an airfoil: x along its chord, "
         "y toward its upper surface; a section swept along the part: x across the section, z up it).")
SAME_MM = 0.01  # how near the drawing at these sizes lay to the customer's file (`part_rebuild.SAME_PART_MM`)
UNITS = {"_mm": "mm", "_degrees": "degrees", "_count": "count", "_percent": "percent"}
_OUTLINE = {"width_mm": "the part's width, across it (x)", "length_mm": "the part's length, along it (y)", "diameter_mm": "the part's diameter",
            "chord_mm": "the chord of the part's airfoil outline, from its nose to its trailing edge (x)",
            # a NACA four-digit airfoil's digits as the three numbers they stand for (ADR-0226 amendment 14)
            "camber_percent": "the largest camber of the part's NACA four-digit airfoil, in percent of its chord (its first digit)",
            "camber_position_percent": "where along the chord the airfoil's camber is largest, in percent of the chord from its nose "
                                       "(its second digit, in tenths)",
            "thickness_percent": "the airfoil's largest thickness, in percent of its chord (its last two digits)"}
_AXES = ("across the part (x)", "along the part (y)")
_CHORDWISE = ("along the chord (x)", "across the chord (y)")  # a part whose outline is an airfoil
_CHORD_PLACES = ("along the chord from the nose (x)", "from the chord line toward the upper surface (y)")  # where on it
_STEP = re.compile(r"step_([xyz])(\d+)_mm")
_CORNER = re.compile(r"(inside_)?corner(?:_([a-z]))?_radius_mm")
_FLANGE = re.compile(r"(flanges?)(?:_([a-z]))?_(height_mm|angle_degrees|length_mm|along(?:_(\d+))?_mm)")
_BEND = re.compile(r"bend(?:_([a-z]))?_radius_mm")
_INSET = re.compile(r"tab_inset(?:_([a-z]))?_mm")  # a tab set in from its sheet's edge (ADR-0226 amendment 12)
_RELIEF = re.compile(r"relief(?:_([a-z]))?_(width|depth)_mm")  # a tab's bend reliefs (amendment 12)
_BASE = {"width_mm": "the base wall's width, across it (x)", "length_mm": "the base wall's length, along it (y)"}  # a part with flanges
_SECTION = {"width_mm": "the width of the part's section, across it (x)",  # a section swept along the part (amendment 15)
            "height_mm": ("the height of the part's section (z), from its bottom to its top: z points from the wall most of its walls "
                          "stand on toward them, or square to a closed box's widest side"),
            "length_mm": "the part's length, along it (y), end to end"}
_SECTION_STEPS = {"x": ("across it (x)", "its side where x is least", "in from its other side"),
                  "z": ("up it (z)", "its bottom", "down from its top")}
# a depth is a notch's alone (ADR-0226 amendment 23)
_FEATURE = re.compile(r"(?!(?:hole|slot|cutout)_.*depth_mm$)(hole|slot|cutout|notch)(?:_([a-z]))?(?:_(\d+))?_(diameter_mm|length_mm|"
                      r"width_mm|height_mm|depth_mm|corner_radius_mm|x_mm|y_mm|along_mm|up_mm|across_mm|count|pitch_mm|pitch_x_mm|"
                      r"pitch_y_mm|pitch_along_mm|pitch_up_mm|pitch_across_mm|"
                      r"row_pitch_mm|row_pitch_x_mm|row_pitch_y_mm|row_pitch_along_mm|row_pitch_up_mm|row_pitch_across_mm)")
_PLURAL = {"hole": "holes", "slot": "slots", "cutout": "cutouts", "notch": "notches"}


NACA_SHARES = ("camber_percent", "camber_position_percent", "thickness_percent")


def naca_digits(drawn: Any) -> str | None:
    """The four digits of the NACA airfoil a description's first move outlines: stated as digits, or as the three numbers they stand
    for (ADR-0226 amendment 14), numbers or named sizes of the description, read back into digits; None for any other outline."""
    moves = drawn.get("moves") if isinstance(drawn, dict) else None
    outline = moves[0].get("outline") if isinstance(moves, list) and moves and isinstance(moves[0], dict) else None
    naca = outline.get("naca") if isinstance(outline, dict) and outline.get("is") == "airfoil" else None
    if isinstance(naca, str):
        return naca if re.fullmatch(r"\d{4}", naca) else None
    if not isinstance(naca, dict):
        return None
    sizes = drawn.get("sizes") if isinstance(drawn.get("sizes"), dict) else {}
    shares = []
    for key in NACA_SHARES:
        raw = naca.get(key)
        value = sizes.get(raw.get("size")) if isinstance(raw, dict) and set(raw) == {"size"} else raw
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
            return None
        shares.append(int(value))
    camber, position, thickness = shares
    if not (0 <= camber <= 9 and position % 10 == 0 and 0 <= position <= 90 and 1 <= thickness <= 99) or (camber == 0) != (position == 0):
        return None
    return f"{camber}{position // 10}{thickness:02d}"


def size_unit(name: str) -> str:
    """A named size's unit, from its name's ending."""
    return next((unit for ending, unit in UNITS.items() if name.endswith(ending)), "mm")


def is_rebuilt_name(name: Any) -> bool:
    """Whether a name is one a rebuilt part's size can have (the grammar above)."""
    return isinstance(name, str) and (name in _OUTLINE or name in _SECTION or any(
        grammar.fullmatch(name) for grammar in (_STEP, _CORNER, _FLANGE, _BEND, _INSET, _RELIEF, _FEATURE)))


def size_role(name: str, names: Iterable[str] = ()) -> str:
    """What a named size of a rebuilt part is, in words, from its name and the other names of the part: the same words wherever the
    part's sizes are read, so the page and the agents say one thing. A family of holes is said as one (`hole A`) unless the part names
    its count, then as each and the first of them; x and y are said along and across the chord where the part is an airfoil. A name
    outside the grammar is said as its own words."""
    names = set(names)
    if "height_mm" in names and not any(_FLANGE.fullmatch(other) for other in names):  # a section swept along the part (amendment 15)
        if name in _SECTION:
            return _SECTION[name]
        step = _STEP.fullmatch(name)
        if step and step.group(1) == "y":  # where a wall starts or ends short of the part's ends (amendment 21)
            return (f"where a wall of the section starts or ends along the part (y), short of its ends (a stiffener running out): the "
                    f"{_ordinal(int(step.group(2)))} such place from its end where y is least (a place as far in from its other end "
                    "moves with it)")
        if step and step.group(1) in _SECTION_STEPS:
            way, start, mirror = _SECTION_STEPS[step.group(1)]
            return (f"where a wall of the section stands or turns, {way}: the {_ordinal(int(step.group(2)))} such place from {start} "
                    f"(a place as far {mirror} moves with it)")
    x, y = _CHORDWISE if "chord_mm" in names else _AXES
    at_x, at_y = _CHORD_PLACES if "chord_mm" in names else _AXES
    if name in _BASE and any(_FLANGE.fullmatch(other) for other in names):
        return _BASE[name]
    if name in _OUTLINE:
        return _OUTLINE[name]
    flange = _FLANGE.fullmatch(name)
    if flange:
        word, letter, what, number = flange.groups()
        label = f" {letter.upper()}" if letter else ""
        one = "flange" + label if label else "the flange"
        if what == "length_mm":
            return (f"the length of each of the flanges{label} along the side each stands on (a tab, along part of it)" if word == "flanges"
                    else f"the length of {one} along the side it stands on (a tab, along part of it)")
        if what.startswith("along"):
            if word == "flanges":
                return (f"where the middle of a flange{label} is along the side it stands on, from the end of that side"
                        + (f" (the {_ordinal(int(number))} such place)" if number else ""))
            return f"where the middle of {one} is along the side it stands on, from the end of that side"
        if what == "height_mm":
            return (f"the height of each of the flanges{label}, from the side each stands on" if word == "flanges" else
                    f"the height of {'flange' + label if label else 'the flange'}, from the side it stands on")
        return (f"the angle each of the flanges{label} is bent from the wall it stands on (90 stands square)" if word == "flanges" else
                f"the angle {'flange' + label if label else 'the flange'} is bent from the wall it stands on (90 stands square)")
    bend = _BEND.fullmatch(name)
    if bend:
        letter = bend.group(1)
        if not letter:
            return "the radius of the bends, at the middle of the wall's thickness (half the thickness more than inside each bend)"
        return (f"the radius of bends {letter.upper()}, at the middle of the wall's thickness (half the thickness more than inside each "
                f"bend): the {_ordinal(ord(letter) - ord('a') + 1)} radius met building the flanges out from the base wall")
    inset = _INSET.fullmatch(name)
    if inset:
        letter = inset.group(1)
        if not letter:
            return ("how far a tab stands in from the edge of the sheet beside it, where the walls meet drawn sharp (half the thickness "
                    "where its outside face is flush with that edge)")
        return (f"how far tabs {letter.upper()} stand in from the edge of the sheet beside them, where the walls meet drawn sharp: the "
                f"{_ordinal(ord(letter) - ord('a') + 1)} inset met building the flanges out from the base wall")
    relief = _RELIEF.fullmatch(name)
    if relief:
        letter, what = relief.groups()
        said = ("the width of {} beside a tab's ends, along the side it stands on" if what == "width" else
                "the depth of {} beside a tab's ends, into the sheet from where the walls meet drawn sharp to their deepest point")
        if not letter:
            return said.format("the bend reliefs")
        return (said.format(f"bend reliefs {letter.upper()}") + f": the {_ordinal(ord(letter) - ord('a') + 1)} relief met building the "
                "flanges out from the base wall")
    step = _STEP.fullmatch(name)
    if step:
        axis, n = step.groups()
        return f"where the outline steps, {x if axis == 'x' else y if axis == 'y' else 'up the part (z)'}: the {_ordinal(int(n))} step from the corner"
    corner = _CORNER.fullmatch(name)
    if corner:
        inside, letter = corner.groups()
        corners = f"the part's rounded {'inside ' if inside else ''}corners"
        if not letter:
            return f"the radius of {corners}"
        return (f"the radius of {corners} {letter.upper()}, the {_ordinal(ord(letter) - ord('a') + 1)} radius met going round the outline "
                "from its corner nearest x = 0, y = 0")
    feature = _FEATURE.fullmatch(name)
    if not feature:
        return name.rsplit("_", 1)[0].replace("_", " ") if name.endswith(tuple(UNITS)) else name.replace("_", " ")
    word, letter, number, what = feature.groups()
    label = (letter or "").upper() + (number or "")
    family = name[: feature.start(4)]  # `hole_b_2_`: the family's names begin so
    several = f"{family}count" in names
    one = (f"each {word} {label}" if several else f"{word} {label}" if label else f"the {word}").strip()
    first = (f"the first {word} {label}" if several else f"{word} {label}" if label else f"the {word}").strip()
    many = f"{_PLURAL[word]} {label}".strip()
    flanged = any(_FLANGE.fullmatch(other) for other in names)  # a cutout may be in a flange, whose own axes its sides then follow
    if "height_mm" in names and not flanged:  # in a wall of a section swept along the part, placed in its own axes (amendment 16)
        section = {
            "width_mm": f"the width of {one}, along the part (y)",
            "height_mm": f"the height of {one}, across its wall of the section",
            "along_mm": f"where {first}'s centre is along the part (y), from its end where y is least",
            "across_mm": (f"where {first}'s centre is across its wall of the section, from the wall's lower edge (from its edge where x "
                          "is least, where the wall lies flat)"),
            "pitch_along_mm": f"the spacing of the {many}, centre to centre, along the part (y)",
            "pitch_across_mm": f"the spacing of the {many}, centre to centre, across their wall",
            "row_pitch_along_mm": f"the spacing between the rows of {many}, along the part (y)",
            "row_pitch_across_mm": f"the spacing between the rows of {many}, across their wall",
        }
        if what in section and (word != "slot" or what not in ("width_mm", "height_mm")):
            return section[what]
    return {
        "diameter_mm": f"the diameter of {one}",
        "length_mm": f"the length of {one}, tip to tip" if word == "slot" else f"the length of {one}",
        "width_mm": f"the width of {one}" + ("" if word == "slot" else
                                             ": across the base wall (x), or along the edge in a flange" if flanged else f", {x}"),
        "height_mm": f"the height of {one}" + (": along the base wall (y), or up from the edge in a flange" if flanged else f", {y}"),
        "corner_radius_mm": f"the radius of the rounded corners of {one}",
        # a notch cut into an airfoil's surface (ADR-0226 amendment 23): how far in from the surface, at its middle
        "depth_mm": f"the depth of {one}, in from the airfoil's surface at its middle",
        "x_mm": f"where {first}'s centre is, {at_x}",
        "y_mm": f"where {first}'s centre is, {at_y}",
        "along_mm": f"where {first}'s centre is along its flange, from the end of the edge the flange stands on",
        "up_mm": f"where {first}'s centre is up its flange, from the edge the flange stands on",
        "across_mm": f"where {first}'s centre is across its wall",
        "count": f"how many {many} in a row",
        "pitch_mm": f"the spacing of the {many}, centre to centre",
        "pitch_x_mm": f"the spacing of the {many}, centre to centre, {x}",
        "pitch_y_mm": f"the spacing of the {many}, centre to centre, {y}",
        "pitch_along_mm": f"the spacing of the {many}, centre to centre, along their flange's edge",
        "pitch_up_mm": f"the spacing of the {many}, centre to centre, up their flange",
        "pitch_across_mm": f"the spacing of the {many}, centre to centre, across their wall",
        "row_pitch_mm": f"the spacing between the rows of {many}",
        "row_pitch_x_mm": f"the spacing between the rows of {many}, {x}",
        "row_pitch_y_mm": f"the spacing between the rows of {many}, {y}",
        "row_pitch_along_mm": f"the spacing between the rows of {many}, along their flange's edge",
        "row_pitch_up_mm": f"the spacing between the rows of {many}, up their flange",
        "row_pitch_across_mm": f"the spacing between the rows of {many}, across their wall",
    }[what]


def rebuilt_design(names: list[str]) -> dict[str, Any] | None:
    """A rebuilt part as a design reads (`design_library.view`'s `id`, `name`, `words` and `sizes`, each size's `name`, `role` and
    `unit`), for the planner of sizes; None when a name is not one a rebuilt part's size can have."""
    if not names or not all(is_rebuilt_name(name) for name in names):
        return None
    return {"id": REBUILT_DESIGN, "name": NAME, "words": WORDS,
            "sizes": [{"name": name, "role": size_role(name, names), "unit": size_unit(name)} for name in names]}


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"
