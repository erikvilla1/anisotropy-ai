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
  right edges, 1, 3, 5 on the bottom and top), as `part_solve.held_directions` holds it, and one free in its plane the same without
  the one along the edge (3, 4 and 3, 5; ADR-0169 amendment 18);
- a piece of the wall's area (ADR-0187 amendment 2), held or pressed: the whole wall is Face; a band across the whole width at an end,
  with no name or a tab's, is that tab, and its length the plate's tab length; any other box is a region of the plate's own, by the
  piece's name (amendment 34);
- an edge force: each component of the total is a force along that freedom on its edge; a total over several edges is shared by
  their lengths, as the part spreads it evenly per unit length;
- a moment on edges: each component of its total, in N mm, is a total on the turn about that axis (freedoms 4 to 6) of its edge,
  shared as a force is (amendment 35);
- a pressure in kPa is the plate's in MPa, positive when it pushes on the upper side.

What makes a model no plate is said in a sentence each (`reasons`): more or other than one flat wall, a wall that is no rectangle
along x and y, holes other than one round hole at the middle, plies of more than one material, more plies than the plate's rows, a
point force, a piece of an edge, a force on a hole's rim, a criterion the plate engine does not judge. What a plate cannot carry and
the problem does not need (`left_out`) is named too: probes, and where the mesh is refined.

`part_of` and `setup_of` read the other way (amendment 14): a plate's spec as the panel to draw and the setup on its map, or what the
one model cannot state of it yet. A plate stated so and read back by `plate_of` is the same solver input.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from anisotropy_engine.library import library_material

from .intake import FORM_VERSION, PLIES
from .spec import ABAQUS_NAME, RESERVED_REGIONS, region_bounds
from .part_setup import DEFAULT_CRITERION, MATERIAL_ID, SIMPLY_FREE, check_part_setup, held_freedoms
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
    if any(isinstance(ply, dict) and "core" in ply for ply in region["plies"]):  # ADR-0169 amendment 14
        return AsPlate(None, tuple(reasons) + ("Its layup has a sandwich core layer, and a plate's plies are of one ply material",))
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

    regions: list[dict] = []
    named: dict[str, str] = {}

    def area_of(piece: dict) -> str:
        """The plate's region a piece of the wall's area is (ADR-0187 amendment 2): the whole face; a band across the plate at an end, a
        tab; any other box, a region of the plate's own by the piece's name."""
        if piece["id"] in named:
            return named[piece["id"]]
        box = piece.get("within_mm")
        if box is None:
            name = "Face"
        else:
            bx0, bx1 = (min(max(box[k][0] - x0, 0.0), width) for k in (0, 1))
            by0, by1 = (min(max(box[k][1] - y0, 0.0), length) for k in (0, 1))
            said = piece.get("name")
            across = bx0 < SIZE_TOLERANCE_MM and width - bx1 < SIZE_TOLERANCE_MM
            tab = None
            if across and said in (None, "Tab-Bottom", "Tab-Top") and 0.0 < by1 - by0 < length / 2:
                tab = "Tab-Bottom" if by0 < SIZE_TOLERANCE_MM else "Tab-Top" if length - by1 < SIZE_TOLERANCE_MM else None
            if tab is not None and abs(values.setdefault("tab_length", _plain(by1 - by0)) - (by1 - by0)) < SIZE_TOLERANCE_MM:
                name = tab
            else:
                taken = {r["name"] for r in regions}
                name = said if said and ABAQUS_NAME.match(said) and said not in RESERVED_REGIONS and not said.startswith(("Probe-", "RF-", "Pin-")) and said not in taken else f"Area-{piece['id']}"
                if bx1 - bx0 <= 0.0 or by1 - by0 <= 0.0:
                    reasons.append(f"{piece['id']}'s box holds none of the plate's area")
                regions.append({"name": name, "x0": _plain(bx0), "x1": _plain(bx1), "y0": _plain(by0), "y1": _plain(by1)})
        named[piece["id"]] = name
        return name

    def edge_of(entry: dict, owner: str, force: bool = False) -> str | None:
        if "piece" in entry:
            piece = next(p for p in setup.get("pieces") or [] if p["id"] == entry["piece"])
            if "edge" not in piece and "hole" not in piece:
                return area_of(piece)
            if piece.get("within_mm") is not None:
                reasons.append(f"{owner} is on a piece of an edge, and a plate's supports and loads are on whole edges")
                return None
            entry = piece  # a piece with no box is the whole of its edge or hole
        if entry.get("hole") is not None:
            if force:  # a plate spreads a force on its hole over an area, the part along the hole's rim: not one load
                reasons.append(f"{owner} is a force on the rim of a hole, and a plate's forces are on its outer edges")
                return None
            return "Hole" if "hole_diameter" in values else None  # with holes that are no plate's the reason is said already
        return edges[entry["edge"]]

    supports: list[dict] = []
    for support in setup["supports"]:
        for entry in support["on"]:
            name = edge_of(entry, support["id"])
            if name is None:
                continue
            if support["holds"] in ("simply supported", SIMPLY_FREE):
                if name == "Hole":
                    reasons.append(f"{support['id']} simply supports the rim of a hole, whose held directions turn along it; a plate holds freedoms in its own axes")
                    continue
                dofs = [2, 3, 4] if name in ("Edge-Left", "Edge-Right") else [1, 3, 5]
                if support["holds"] == SIMPLY_FREE:  # free along the edge's own line too (ADR-0169 amendment 18)
                    dofs = [dof for dof in dofs if dof == 3 or dof > 3]
            else:
                dofs = [freedom + 1 for freedom in held_freedoms(support)]
            # a held translation moved by a stated amount (ADR-0193 amendment 2) is a plate's support of that one freedom with its value
            moves = support.get("moves_mm") or [0.0, 0.0, 0.0]
            still = [dof for dof in dofs if dof > 3 or moves[dof - 1] == 0.0]
            if still:
                supports.append({"region": name, "dofs": still})
            supports.extend({"region": name, "dofs": [dof], "value": moves[dof - 1]} for dof in dofs if dof <= 3 and moves[dof - 1] != 0.0)
    loads: list[dict] = []
    lengths = {edges[edge["id"]]: edge["length_mm"] for edge in wall["edges"]}
    for load in setup["loads"]:
        if load["is"] == "point force":
            reasons.append(f"{load['id']} is a force at a point, and a plate's forces are on edges")
        elif load["is"] == "pressure" and ("varies" in load or "acts" in load):
            reasons.append(f"{load['id']} varies along a line or acts along a direction (ADR-0169 amendment 12), and a plate's pressure is "
                           "uniform or a sine along its own normal")
        elif load["is"] == "pressure":
            on_top = (load["pushes_on"] == "side_a") == side_a_up
            pressure = load["pressure_kPa"] * MPA_PER_KPA * (1.0 if on_top else -1.0)
            sine = {"distribution": "sine"} if load.get("distribution", "uniform") == "sine" else {}
            for entry in load["on"]:  # a wall is the whole face; a piece of its area, the region that piece is
                name = "Face" if isinstance(entry, str) else edge_of(entry, load["id"])
                if name is not None:
                    loads.append({"region": name, "pressure": pressure, **sine})
        else:
            names = [edge_of(entry, load["id"], force=True) for entry in load["on"]]
            if any(name is None for name in names):
                continue
            if any(name not in lengths for name in names):  # a piece of the wall's area: the setup's check refuses a force there
                reasons.append(f"{load['id']} is on a piece of the wall's area, and a plate's forces and moments from a part are on whole edges")
                continue
            # a moment on edges (ADR-0193 amendment 3) is a total on the turns about the part's axes, the plate's freedoms 4 to 6, in N mm
            moment = load["is"] == "edge moment"
            whole = sum(lengths[name] for name in names)
            for name in names:
                share = lengths[name] / whole
                loads.extend({"region": name, "dof": dof, "total": component * share}
                             for dof, component in enumerate(load["moment_N_mm" if moment else "force_N"], start=4 if moment else 1)
                             if component != 0.0)
    values["supports"], values["loads"], values["regions"] = supports, loads, regions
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


# ------------------------------------------------------------------------------------------- a plate, stated on the one model

@dataclass(frozen=True)
class AsPart:
    """A plate as the one model states it. `drawn`: the panel to draw (`drawn_part.SCHEMA`), None when the plate cannot be stated;
    `reasons`: what the one model cannot state of it, one sentence each; `left_out`: what the plate asks that the part's solve does
    otherwise, without changing the problem; `element_size_mm`: the plate's element size, when it states one."""

    drawn: dict[str, Any] | None
    reasons: tuple[str, ...] = ()
    left_out: tuple[str, ...] = field(default=())
    element_size_mm: float | None = None


MM, KPA = 1e-3, 1e3  # m and Pa
FREEDOM_NAMES = ("x", "y", "z", "rx", "ry", "rz")
EDGES = ("Edge-Left", "Edge-Right", "Edge-Bottom", "Edge-Top")
PART_CRITERIA = {"max_stress": "max-stress", "tsai_hill": "tsai-hill"}  # the criteria the part's own check and the plate both judge


def _plain(value: float) -> float:
    """A number converted between units without the last-digit noise the conversion leaves (0.2 m is 200 mm, not 200.00000000000003)."""
    return float(f"{value:.12g}")


def part_of(spec) -> AsPart:
    """The panel to draw for a plate's spec in SI units (`spec.to_si` of `intake.spec_from_values`), or what the one model cannot
    state of it. `setup_of` states the rest on the drawn panel's map. Together they are `plate_of` read the other way: a plate stated
    here and read back by `plate_of` is the plate it was (ADR-0206 amendment 14)."""
    if spec.kind != PLATE_TEST or not spec.si:
        raise ValueError("part_of reads a plate's spec in SI units")
    reasons: list[str] = []
    left_out: list[str] = []
    geometry = spec.geometry
    if spec.analysis is not None and spec.analysis.large_displacement:
        reasons.append("Its shape is followed as the load rises (large displacements), which a part's setup has no word for")
    if spec.layup is None:
        reasons.append("Its material is isotropic with no plies, and a part's setup states plies")
    boxes = {region.name for region in spec.regions}
    tabs = ("Tab-Bottom", "Tab-Top")
    used: set[str] = set()

    def place(region: str, what: str) -> None:
        """A force on a part of the face: a part's forces are along edges or at points. A support or a pressure there is a piece of the
        wall's area (ADR-0187 amendment 2)."""
        if region in boxes:
            reasons.append(f"{what} is a force spread over {region}, a box of the plate's own, and a part's forces are along edges or at points")
        elif region in tabs:
            reasons.append(f"{what} is a force spread over {region}, a band of the plate, and a part's forces are along edges or at points")

    for k, support in enumerate(spec.supports, start=1):
        what = f"Support {k}"
        if support.value and support.dofs[0] > 3:
            reasons.append(f"{what} turns {support.region} by a stated angle, and a part's supports move translations only")
        used.add(support.region)
    for k, load in enumerate(spec.loads, start=1):
        what = f"Load {k}"
        if load.pressure is not None:
            if load.region != "Face" and load.distribution == "sine":
                reasons.append(f"{what} is a sine pressure on {load.region}, part of the face, and a part's pressure on a piece of a wall "
                               "is not a sine")
            used.add(load.region)
            continue
        if load.region in ("Face", "Hole"):
            reasons.append(f"{what} is a {'moment' if load.dof > 3 else 'force'} spread over {'the whole face' if load.region == 'Face' else 'the hole'}, "
                           f"and a part's {'moments are along edges' if load.dof > 3 else 'forces are along edges or at points'}")
        place(load.region, what)
    asked = list(spec.output.fpf_criteria)
    if len(asked) > 1 or any(name not in PART_CRITERIA for name in asked):
        left_out.append("its criteria but the first the part's own check judges: a part's setup states one, maximum stress or Tsai-Hill")
    if geometry.tab_length and not used & set(tabs):
        left_out.append("its tab lines, which nothing is held or pressed on: a part's mesh is cut only where a piece is stated")
    if reasons:
        return AsPart(None, tuple(reasons), tuple(left_out))
    width, length = _plain(geometry.width / MM), _plain(geometry.length / MM)
    holes = [] if geometry.hole_diameter is None else [{"diameter_mm": _plain(geometry.hole_diameter / MM), "at_mm": [width / 2, length / 2]}]
    drawn = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": length, "width_mm": width}, "holes": holes}
    mesh, size = spec.mesh, None
    if mesh.element_size is not None:
        size = _plain(mesh.element_size / MM)
    elif mesh.ny and mesh.nx and mesh.y_seeds is None and max(1, round(geometry.width / (geometry.length / mesh.ny))) == mesh.nx:
        size = _plain(geometry.length / mesh.ny / MM)  # rows and columns an element size gives again, as the form states them
    elif _tab_size(spec) is not None:
        size = _plain(_tab_size(spec) / MM)  # rows seeded by segment so that a node row lies on each tab line, from one element size
    else:
        left_out.append("its mesh, which is seeded in a way one element size does not state")
    return AsPart(drawn, (), tuple(left_out), size)


def _tab_size(spec) -> float | None:
    """The element size a tabbed plate's rows were seeded from (`intake`: the rows of each tab and of the length between them, and the
    columns, each the nearest whole number of that size), or None when its seeds are another mesh's."""
    mesh, g = spec.mesh, spec.geometry
    tab = g.tab_length
    if not tab or mesh.y_seeds is None or len(mesh.y_seeds) != 3 or not mesh.nx:
        return None
    size = (g.length - 2 * tab) / mesh.y_seeds[1]
    rows = lambda span: max(1, round(span / size))  # noqa: E731
    return size if [rows(tab), rows(g.length - 2 * tab), rows(tab)] == list(mesh.y_seeds) and rows(g.width) == mesh.nx else None


def setup_of(spec, part_map: dict) -> dict[str, Any]:
    """The part setup (`part_setup.SCHEMA`) of a plate's spec on the map of its panel as `part_of` has it drawn: its plies from the
    wall's side A, its supports and loads on the wall's own edges and, as a piece, its hole. Raises ValueError for a plate `part_of` gives reasons
    for, and for a map that is not that panel's."""
    found = part_of(spec)
    if found.drawn is None:
        raise ValueError("; ".join(found.reasons))
    walls = part_map["walls"]
    wall = walls[0]
    up = _along(wall["normal"], 2) if len(walls) == 1 else 0
    (x0, y0), (x1, y1) = _box(wall)
    edges = _edge_names(wall, (x0, y0), (x1, y1)) if up else None
    panel = found.drawn["panel"]
    if edges is None or abs(x1 - x0 - panel["width_mm"]) > SIZE_TOLERANCE_MM or abs(y1 - y0 - panel["length_mm"]) > SIZE_TOLERANCE_MM \
            or len(wall.get("holes") or []) != len(found.drawn["holes"]):
        raise ValueError("The map is not the map of this plate's panel")
    side_a_up = up > 0
    where: dict[str, dict] = {name: {"wall": wall["id"], "edge": edge} for edge, name in edges.items()}
    pieces: list[dict[str, Any]] = []
    if wall.get("holes") and any(support.region == "Hole" for support in spec.supports):
        pieces.append({"id": "C1", "wall": wall["id"], "hole": wall["holes"][0]["id"]})  # a hole is held as a piece: the whole of it
        where["Hole"] = {"piece": "C1"}
    level = wall["centre_mm"][2]
    areas = [name for name in ("Face", "Tab-Bottom", "Tab-Top", *(r.name for r in spec.regions))
             if any(s.region == name for s in spec.supports) or any(ld.region == name and ld.pressure is not None and name != "Face" for ld in spec.loads)]
    for name in areas:  # a part of the face that is held or pressed is a piece of the wall's area (ADR-0187 amendment 2), by the region's name
        piece: dict[str, Any] = {"id": f"C{len(pieces) + 1}", "name": name, "wall": wall["id"]}
        if name != "Face":
            bx0, bx1, by0, by1 = (_plain(bound / MM) for bound in region_bounds(spec, name))
            piece["within_mm"] = [[_plain(x0 + bx0), _plain(y0 + by0), level], [_plain(x0 + bx1), _plain(y0 + by1), level]]
        pieces.append(piece)
        where[name] = {"piece": piece["id"]}

    layup, material = spec.layup, spec.material
    angles = list(layup.angles)
    stated = layup.ply_thickness
    if stated == "library":
        stated = library_material(material.library, material.dataset).ply_thickness_m
    thicknesses = list(stated) if isinstance(stated, list) else [stated] * len(angles)
    if layup.symmetric:
        angles, thicknesses = angles + angles[::-1], thicknesses + thicknesses[::-1]
    ply_material, materials = _part_material(material, spec.names.material if spec.names is not None else None)
    plies = [{"material": ply_material, **({"dataset": material.dataset} if material.library and material.dataset and not materials else {}),
              "angle_degrees": (angle if side_a_up else -angle) + 0.0, "thickness_mm": _plain(t / MM)}
             for angle, t in zip(angles, thicknesses)]
    if side_a_up:  # a plate lists from the bottom, a part from side A
        plies.reverse()
    setup: dict[str, Any] = {"schema": "anisotropy.part-setup.v1",
                             "regions": [{"id": "R1", "name": "Plate", "walls": [wall["id"]], "zero_degrees": [0.0, 1.0, 0.0], "plies": plies}]}
    if materials:
        setup["materials"] = materials
    if pieces:
        setup["pieces"] = pieces

    held: dict[str, set[int]] = {}
    moved: dict[str, list[float]] = {}
    for support in spec.supports:  # an edge is held by one support, so a plate's several on one region are one
        held.setdefault(support.region, set()).update(support.dofs)
        if support.value:  # one freedom moved by its value: the support's moves_mm along that axis (ADR-0193 amendment 2)
            moved.setdefault(support.region, [0.0, 0.0, 0.0])[support.dofs[0] - 1] = _plain(support.value / MM)
    supports = []
    for k, (region, dofs) in enumerate(held.items(), start=1):
        entry: dict[str, Any] = {"id": f"S{k}", "on": [where[region]]}
        if dofs == {1, 2, 3, 4, 5, 6}:
            entry["holds"] = "clamped"
        elif dofs == {1, 2, 3}:
            entry["holds"] = "pinned"
        else:
            entry.update(holds="held", freedoms=[FREEDOM_NAMES[d - 1] for d in sorted(dofs)])
        if region in moved:
            entry["moves_mm"] = moved[region]
        supports.append(entry)
    forces: dict[str, list[float]] = {}
    loads: list[dict[str, Any]] = []
    moments: dict[str, list[float]] = {}
    for load in spec.loads:
        if load.pressure is None and load.dof <= 3:
            forces.setdefault(load.region, [0.0, 0.0, 0.0])[load.dof - 1] += load.total
        elif load.pressure is None:  # a total on a turn is a moment, N m in SI (ADR-0054 amendment 3): the part's is in N mm
            moments.setdefault(load.region, [0.0, 0.0, 0.0])[load.dof - 4] += load.total / MM
    for region, force in forces.items():
        loads.append({"id": f"L{len(loads) + 1}", "is": "edge force", "on": [where[region]], "force_N": [_plain(f) for f in force]})
    for region, moment in moments.items():
        loads.append({"id": f"L{len(loads) + 1}", "is": "edge moment", "on": [where[region]], "moment_N_mm": [_plain(m) for m in moment]})
    for load in spec.loads:
        if load.pressure is not None:
            on_top = load.pressure > 0  # a plate's pressure is positive pressing on its top face
            loads.append({"id": f"L{len(loads) + 1}", "is": "pressure", "on": [wall["id"] if load.region == "Face" else where[load.region]], "pressure_kPa": _plain(abs(load.pressure) / KPA),
                          "pushes_on": "side_a" if on_top == side_a_up else "side_b",
                          **({"distribution": "sine"} if load.distribution == "sine" else {})})
    setup["supports"], setup["loads"] = supports, loads
    judged = [PART_CRITERIA[name] for name in spec.output.fpf_criteria if name in PART_CRITERIA]
    if judged:
        setup["criterion"] = judged[0]
    return setup


def _part_material(material, named: str | None) -> tuple[str, list[dict[str, Any]]]:
    """The plies' material in a part's setup: the library's by its id where the plate's G13 and G23 are the part's own rule to the
    plate page's rounding, and a material of the setup's own, with the plate's shear moduli, in every other case."""
    transverse = material.transverse
    if material.library:
        lamina = library_material(material.library, material.dataset).lamina
        rule = (lamina.G12, lamina.E2 / 3)
        if all(abs(a - b) <= 0.5 * 10 ** -PAGE_DECIMALS * MPA * (1 + 1e-9) for a, b in zip((transverse.G13, transverse.G23), rule)):
            return material.library, []
        name, source, strengths = material.library, library_material(material.library, material.dataset).citation, lamina.strengths
        constants = (lamina.E1, lamina.E2, lamina.G12, lamina.nu12)
        limits = None if strengths is None else {key: getattr(strengths, key) for key in ("F1t", "F1c", "F2t", "F2c", "F6")}
    else:
        name, source = named or "plate-material", material.source or "stated with the plate"
        constants = (material.E1, material.E2, material.G12, material.nu12)
        limits = {key: getattr(material, key) for key in ("F1t", "F1c", "F2t", "F2c", "F6")}
        limits = None if any(value is None for value in limits.values()) else limits
    E1, E2, G12, nu12 = constants
    own: dict[str, Any] = {"id": "M1", "name": name, "E1_MPa": _plain(E1 / MPA), "E2_MPa": _plain(E2 / MPA), "G12_MPa": _plain(G12 / MPA),
                           "nu12": nu12, "G13_MPa": _plain(transverse.G13 / MPA), "G23_MPa": _plain(transverse.G23 / MPA), "source": source}
    if limits is not None:
        own["strengths_MPa"] = {key: _plain(value / MPA) for key, value in limits.items()}
    return "M1", [own]


# ------------------------------------------------------------------------------------------- a coupon, stated as a plate

def coupon_as_plate(spec) -> tuple[Any, tuple[str, ...]]:
    """A coupon pulled or pushed along its length, stated as the plate it is (amendment 15): the same strip, mesh, plies and material,
    with its grips and its loading written as a plate's supports and loads. Held node by node, the bottom grip is a support of all six
    freedoms and the top grip one of every freedom but the one along the length, which is moved by the stated amount or carries the
    force; a grip on the end rows is the plate's end edges and a grip on the whole tabs its tab bands. Answers the plate's spec, or
    None and what a plate's lists cannot state of this coupon. The coupon's own run, with its standard's checks and its settle rule,
    is not replaced by it: it says what a general model must hold to state a coupon."""
    if spec.kind == PLATE_TEST:
        return spec, ()
    reasons: list[str] = []
    grips, loading = spec.grips, spec.loading
    if grips is None or loading is None:
        return None, ("It is a bending coupon: its supports and noses are lines across the strip, and a plate's supports are on edges, bands and boxes",)
    if spec.geometry.dogbone is not None:
        reasons.append("Its outline is a dog-bone, and a plate is a rectangle")
    if grips.kind == "coupling" or loading.rigid_grip:
        reasons.append("Its top grip moves as one body, tied to one point that is moved or carries the force, and a plate's supports hold "
                       "each node by itself")
    elif loading.control == "force" and grips.region == "tabs":
        reasons.append("Its force is spread along the rows of the whole top tab, and a plate spreads a force on a band over its area")
    if reasons:
        return None, tuple(reasons)
    from .spec import Load, Support  # the spec's own records; kept local, as the module reads specs and builds none else

    bottom, top = ("Tab-Bottom", "Tab-Top") if grips.region == "tabs" else ("Edge-Bottom", "Edge-Top")
    supports = [Support(region=bottom, dofs=[1, 2, 3, 4, 5, 6]), Support(region=top, dofs=[1, 3, 4, 5, 6])]
    loads = []
    if loading.control == "displacement":
        supports.append(Support(region=top, dofs=[2], value=loading.value))
    else:
        loads.append(Load(region=top, dof=2, total=loading.value))
    # the standard's method and its strain measurement are the coupon run's own and no plate's (`spec.validate_spec`)
    plate = spec.model_copy(update={"kind": PLATE_TEST, "grips": None, "loading": None, "supports": supports, "loads": loads,
                                    "test_method": None, "strain": None})
    return plate, ()


__all__ = ["AsPart", "AsPlate", "coupon_as_plate", "part_of", "plate_of", "setup_of"]
