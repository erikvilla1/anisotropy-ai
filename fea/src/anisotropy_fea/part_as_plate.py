"""A part on the one model that is a flat rectangular panel, stated as the plate the plate page holds (ADR-0206 amendment 12).

The plate engine (`spec`, `femodel`, ADR-0054) solves one flat rectangle: x across its width, y along its length, z out of its top
face, its plies listed from the bottom face up with angles counted counter-clockwise from y seen from above, its edges named
Edge-Left and Edge-Right (the least and the greatest x) and Edge-Bottom and Edge-Top (the least and the greatest y), and its whole
area Face. The one model (`part_map`, `part_setup`) states any part: walls with edges, plies from side A to side B with angles
turned from `zero_degrees` about the normal out of side A, supports and loads on edges and walls in the part's own axes.

`plate_of` reads a part map and its setup and answers the values a plate set up on the model tree sends (`tension_input.PLATE_INPUT`)
for the same problem, or the reasons this model is no plate. It changes nothing and solves nothing. The setup's check answers a ready
setup with it (`studio_tool.py part-setup`), and the part's page offers the plate engine on it (`POST /v1/part-plates`, amendment 13);
nothing the product's AI is shown reads it.

What is carried, and how:

- the size: the wall's extent along the part's x is the plate's width and along y its length, so the part's axes are the plate's
  but for where the origin lies, which no plate value states;
- one round hole at the wall's middle is the plate's hole;
- the plies: reversed when side A is the wall's upper side (+z), since a plate lists from the bottom; a plate's angle is the part's
  plus the angle from +y to `zero_degrees`, counted counter-clockwise seen from +z, and the part's angle changes sign when side A is
  the lower side, since its turn is then clockwise seen from above; a stack that reads the same from both faces is stated as its
  lower half and a mirror, as the plate page states it, and any other ply by ply;
- the material: a library material by its id, or a material of the setup's own, or a library dataset other than the one the plate
  reads, by its constants; G13 and G23 follow the rule the part's own solve uses (G13 = G12, G23 = E2 / 3) where the setup states
  none, so the two engines are given one laminate: they are stated, but for a library material for which the plate page's own choice
  is that rule (a tape), whose rows are left to the page's choice as on the page; the values are in millimetres, megapascals and
  newtons, the plate page's own units, which are not stated either;
- a support on an edge: clamped holds freedoms 1 to 6, pinned 1 to 3, `held` its freedoms (x, y, z, rx, ry, rz are 1 to 6), a
  symmetry plane the translation along its normal and the turns about the other two axes, and a simply supported edge the
  displacement out of the plate, the one along the edge and the turn about the in-plane normal to the edge (2, 3, 4 on the left and
  right edges, 1, 3, 5 on the bottom and top), as `part_solve.held_directions` holds it;
- an edge force: each component of the total is a force along that freedom on its edge; a total over several edges is shared by
  their lengths, as the part spreads it evenly per unit length;
- a pressure in kPa is the plate's in MPa, positive when it pushes on the upper side.

What makes a model no plate is said in a sentence each (`reasons`): more or other than one flat wall, a wall that is no rectangle
along x and y, holes other than one round hole at the middle, plies of more than one material, more plies than the plate's rows, a
point force, a piece of an edge, a criterion the plate engine does not judge. What a plate cannot carry and the problem does not need
(`left_out`) is named too: probes, and where the mesh is refined.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from anisotropy_engine.library import library_material

from .intake import FORM_VERSION, PLIES
from .part_setup import DEFAULT_CRITERION, MATERIAL_ID, check_part_setup, held_freedoms
from .tension_input import PLATE_INPUT, PLATE_TEST, transverse_estimates

FLAT_TOLERANCE = 1e-6  # a unit vector's component this close to 1 lies along the axis, the map's being rounded to 9 decimals
SIZE_TOLERANCE_MM = 1e-3  # sizes and places in the map are rounded to a micrometre and beyond
AREA_SHARE = 1e-6  # the wall's area agrees with its rectangle less its hole within this share
PLATE_CRITERIA = {"max_stress": "maximum stress", "tsai_hill": "tsai-hill"}  # Tsai-Wu needs an interaction term no setup states
MPA_PER_KPA = 1e-3
PAGE_DECIMALS = 2  # the plate page writes its own G13 and G23 to 0.01 MPa (`tension_input.transverse_estimates`)
MPA = 1e6  # Pa


@dataclass(frozen=True)
class AsPlate:
    """`values`: the plate's values, None when the model is no plate; `reasons`: why it is none, one sentence each; `left_out`: what
    the setup holds that a plate's values do not, without changing the problem."""

    values: dict[str, Any] | None
    reasons: tuple[str, ...] = ()
    left_out: tuple[str, ...] = field(default=())


def _along(vector, axis: int) -> int:
    """+1 or -1 when a unit vector lies along the axis, 0 when it does not."""
    return 0 if abs(abs(vector[axis]) - 1.0) > FLAT_TOLERANCE else (1 if vector[axis] > 0 else -1)


def _folded(angle: float) -> float:
    """A fibre angle in (-90, 90]: a fibre at 135 degrees is the fibre at -45."""
    angle = (angle + 90.0) % 180.0 - 90.0
    angle = 90.0 if abs(angle + 90.0) < 1e-9 else angle
    return round(angle, 9) + 0.0


def _edge_names(wall: dict, low: tuple[float, float], high: tuple[float, float]) -> dict[str, str] | None:
    """Each edge of the wall as the plate's edge it is, by where its middle lies, or None when the four are not a rectangle's."""
    names: dict[str, str] = {}
    width, length = high[0] - low[0], high[1] - low[1]
    middle = ((low[0] + high[0]) / 2, (low[1] + high[1]) / 2)
    for edge in wall["edges"]:
        x, y = edge["centre_mm"][0], edge["centre_mm"][1]
        size = edge["length_mm"]
        if abs(y - middle[1]) < SIZE_TOLERANCE_MM and abs(size - length) < SIZE_TOLERANCE_MM and abs(x - low[0]) < SIZE_TOLERANCE_MM:
            name = "Edge-Left"
        elif abs(y - middle[1]) < SIZE_TOLERANCE_MM and abs(size - length) < SIZE_TOLERANCE_MM and abs(x - high[0]) < SIZE_TOLERANCE_MM:
            name = "Edge-Right"
        elif abs(x - middle[0]) < SIZE_TOLERANCE_MM and abs(size - width) < SIZE_TOLERANCE_MM and abs(y - low[1]) < SIZE_TOLERANCE_MM:
            name = "Edge-Bottom"
        elif abs(x - middle[0]) < SIZE_TOLERANCE_MM and abs(size - width) < SIZE_TOLERANCE_MM and abs(y - high[1]) < SIZE_TOLERANCE_MM:
            name = "Edge-Top"
        else:
            return None
        if name in names.values():
            return None
        names[edge["id"]] = name
    return names if len(names) == 4 else None


def _material(setup: dict, plies: list[dict], reasons: list[str]) -> dict[str, Any]:
    """The plate's material rows for plies of one material, with G13 and G23 as the part's own solve takes them."""
    kinds = {(ply["material"], ply.get("dataset")) for ply in plies}
    if len(kinds) != 1:
        reasons.append("Its plies are of more than one material, and a plate's plies are of one")
        return {}
    (material_id, dataset), = kinds
    if MATERIAL_ID.fullmatch(material_id):
        own = next(m for m in setup.get("materials", []) if m["id"] == material_id)
        rows: dict[str, Any] = {"own_name": str(own["name"]).strip().replace(" ", "-"), "own_E1": own["E1_MPa"], "own_E2": own["E2_MPa"],
                                "own_G12": own["G12_MPa"], "own_nu12": own["nu12"],
                                "own_source": own.get("source") or "stated in the setup",
                                "G13": own.get("G13_MPa", own["G12_MPa"]), "G23": own.get("G23_MPa", own["E2_MPa"] / 3)}
        for key, value in (own.get("strengths_MPa") or {}).items():
            rows[f"own_{key}"] = value
        return rows
    found = library_material(material_id, dataset)
    lamina = found.lamina
    shear = {"G13": lamina.G12 / MPA, "G23": lamina.E2 / 3 / MPA}
    if dataset is None or found.dataset_id == library_material(material_id).dataset_id:
        # where the plate page's own choice for a library material is the part's rule (a tape), the rows are left to it, as on the page
        page = transverse_estimates(material_id)
        same = (page.G13, page.G23) == (round(shear["G13"], PAGE_DECIMALS), round(shear["G23"], PAGE_DECIMALS))
        return {"library": material_id, **({} if same else shear)}
    rows = {"own_name": f"{material_id}-{found.dataset_id}".replace(" ", "-"), "own_E1": lamina.E1 / MPA, "own_E2": lamina.E2 / MPA,
            "own_G12": lamina.G12 / MPA, "own_nu12": lamina.nu12, "own_source": found.citation, **shear}
    if lamina.strengths is not None:
        rows.update({f"own_{key}": getattr(lamina.strengths, key) / MPA for key in ("F1t", "F1c", "F2t", "F2c", "F6")})
    return rows


def plate_of(part_map: dict, setup: dict, element_size_mm: float | None = None) -> AsPlate:
    """The plate values of a part map and its setup (see the module), or why the model is no plate. Raises `PartSetupRefused` for a
    map or a setup that is not one, as the setup's check does; a setup that is one but not ready is answered with its problems."""
    check = check_part_setup(part_map, setup)
    if check["state"] != "ready":
        return AsPlate(None, tuple(f"The setup is not ready: {problem['says']}" for problem in check["problems"]))
    reasons: list[str] = []
    walls = part_map["walls"]
    if len(walls) != 1:
        return AsPlate(None, (f"The part has {len(walls)} walls, and a plate is one flat wall",))
    wall = walls[0]
    if wall["shape"].get("is") != "flat":
        return AsPlate(None, (f"{wall['id']} is not flat, and a plate is",))
    up = _along(wall["normal"], 2)
    if up == 0:
        return AsPlate(None, (f"{wall['id']} does not lie in the part's x-y plane, where a plate lies",))
    (x0, y0), (x1, y1) = _box(wall)
    width, length = x1 - x0, y1 - y0
    edges = _edge_names(wall, (x0, y0), (x1, y1))
    if edges is None:
        return AsPlate(None, (f"{wall['id']} is not a rectangle whose sides run along x and y",))
    values: dict[str, Any] = {"form_version": FORM_VERSION, "input": PLATE_INPUT, "test": PLATE_TEST, "length": length, "width": width}
    holes = wall.get("holes") or []
    hole_area = 0.0
    if holes:
        hole = holes[0]
        centred = (abs(hole["centre_mm"][0] - (x0 + x1) / 2) < SIZE_TOLERANCE_MM and abs(hole["centre_mm"][1] - (y0 + y1) / 2) < SIZE_TOLERANCE_MM)
        if len(holes) > 1 or hole.get("is") != "round" or not centred:
            reasons.append("Its holes are not one round hole at the middle, the one hole a plate has")
        else:
            values["hole_diameter"] = hole["diameter_mm"]
            hole_area = math.pi * hole["diameter_mm"] ** 2 / 4
    if not reasons and abs(wall["area_mm2"] - (width * length - hole_area)) > AREA_SHARE * width * length:
        reasons.append(f"{wall['id']}'s area is not its rectangle's, so its outline is no plate's")

    side_a_up = up > 0  # the map's normal of a wall is the one out of its side A
    region = setup["regions"][0]
    if len(setup["regions"]) != 1:
        reasons.append("The setup has more than one region, and a plate has one layup")
    zero = region["zero_degrees"]
    from_y = math.degrees(math.atan2(-zero[0], zero[1]))  # counter-clockwise from +y to the 0 degree direction, seen from +z
    stated = list(region["plies"])
    plies = stated[::-1] if side_a_up else stated
    angles = [_folded(from_y + (ply["angle_degrees"] if side_a_up else -ply["angle_degrees"])) for ply in plies]
    thicknesses = [ply["thickness_mm"] for ply in plies]
    # a stack that reads the same from both faces is stated as the plate page states it: its lower half, mirrored
    mirrored = len(plies) % 2 == 0 and angles == angles[::-1] and thicknesses == thicknesses[::-1]
    if mirrored:
        angles, thicknesses = angles[:len(plies) // 2], thicknesses[:len(plies) // 2]
    elif len(plies) > PLIES:
        reasons.append(f"Its layup has {len(plies)} plies and is not a mirrored stack, and a plate lists at most {PLIES} plies or {PLIES} and a mirror")
    values["angles"], values["symmetric"] = angles, "yes" if mirrored else "no"
    values["ply_thickness"] = thicknesses[0] if len(set(thicknesses)) == 1 else thicknesses
    values.update(_material(setup, plies, reasons))
    criterion = check["criterion"] or DEFAULT_CRITERION
    strengths = "library" in values or "own_F1t" in values
    if "library" in values and library_material(values["library"]).lamina.strengths is None:
        strengths = False
    if not strengths:
        values["criteria"] = "none"
    elif criterion in PLATE_CRITERIA:
        values["criteria"] = PLATE_CRITERIA[criterion]
    else:
        reasons.append(f"Its criterion is {criterion.replace('_', ' ')}, which the plate engine does not judge")
    if element_size_mm is not None:
        values["element_size"] = element_size_mm

    def edge_of(entry: dict, owner: str) -> str | None:
        if "piece" in entry:
            reasons.append(f"{owner} is on a piece of an edge, and a plate's supports and loads are on whole edges")
            return None
        return edges[entry["edge"]]

    supports: list[dict] = []
    for support in setup["supports"]:
        for entry in support["on"]:
            name = edge_of(entry, support["id"])
            if name is None:
                continue
            if support["holds"] == "simply supported":
                dofs = [2, 3, 4] if name in ("Edge-Left", "Edge-Right") else [1, 3, 5]
            else:
                dofs = [freedom + 1 for freedom in held_freedoms(support)]
            supports.append({"region": name, "dofs": dofs})
    loads: list[dict] = []
    lengths = {edge["id"]: edge["length_mm"] for edge in wall["edges"]}
    for load in setup["loads"]:
        if load["is"] == "point force":
            reasons.append(f"{load['id']} is a force at a point, and a plate's forces are on edges")
        elif load["is"] == "pressure":
            on_top = (load["pushes_on"] == "side_a") == side_a_up
            pressure = load["pressure_kPa"] * MPA_PER_KPA * (1.0 if on_top else -1.0)
            sine = {"distribution": "sine"} if load.get("distribution", "uniform") == "sine" else {}
            loads.append({"region": "Face", "pressure": pressure, **sine})
        else:
            names = [(edge_of(entry, load["id"]), entry) for entry in load["on"]]
            if any(name is None for name, _ in names):
                continue
            whole = sum(lengths[entry["edge"]] for _, entry in names)
            for name, entry in names:
                share = lengths[entry["edge"]] / whole
                loads.extend({"region": name, "dof": dof, "total": component * share}
                             for dof, component in enumerate(load["force_N"], start=1) if component != 0.0)
    values["supports"], values["loads"], values["regions"] = supports, loads, []
    left_out = tuple(words for key, words in (("probes", "its probes, the points where the part's solve reads a displacement"),
                                              ("refine", "where its mesh is made finer")) if setup.get(key))
    if reasons:
        return AsPlate(None, tuple(reasons), left_out)
    return AsPlate(values, (), left_out)


def _box(wall: dict) -> tuple[tuple[float, float], tuple[float, float]]:
    """The wall's extent along x and y, from its edges' middles: a rectangle's sides have theirs on its box."""
    xs = [edge["centre_mm"][0] for edge in wall["edges"]]
    ys = [edge["centre_mm"][1] for edge in wall["edges"]]
    return (min(xs), min(ys)), (max(xs), max(ys))


__all__ = ["AsPlate", "plate_of"]
