"""A repair stated on the repair's page, stated on the one model (ADR-0206 amendment 19): the panel to draw, the setup on its map
and the repair asked for on its wall, or what the one model cannot state of it yet.

The repair's page holds one table, the engine's repair file (`anisotropy_engine.repair.repair_file`, ADR-0131): a laminate, its
damage, the steps, the patch or the cover plies, the adhesive, a panel and a load per unit width along the panel's length. The one
model states the same problem in three parts: a flat panel drawn as a part (`drawn_part`), its setup (the laminate as a region, an
end held and the other pulled), and a repair asked for on its wall (`part_repair`, ADR-0175), which is cut from the wall's own layup
along the load the wall has there and worked by hand by the same engine.

`part_of_repair` reads a repair file and answers those three, or the reasons the one model cannot state the repair yet. It changes
nothing and solves nothing, and nothing the product's AI is shown reads it. Read back by `part_repair.repair_part`, the repair's file
is the one it was but for its panel, and the engine's hand calculation of both is the same (fea/tests/test_repair_as_part.py).

What is carried, and how:

- the panel: a rectangle `width` across x and `length` along y, the load's direction, drawn at its mid-surface with side A up;
- the laminate: one region of a library material at the file's ply thickness; the file lists its plies from the bottom face with the
  side cut from on top, and the setup from side A, so the setup's plies are the file's reversed, the repair cut from side A, and
  `zero_degrees` is the load's direction, +y, from which the file counts its angles about the same normal;
- the hold and the load: the end at y = 0 held along y and out of its plane and the side at x = 0 held across and out of its plane,
  which leaves the panel free to narrow as it stretches, and the load times the panel's width as a force along y on the other end:
  the wall's running load is then the file's everywhere, for a laminate that does not shear as it stretches;
- the repair: at the panel's middle, its kind, damage, steps, plies a step, cover plies or patch, and the adhesive's shear modulus,
  thickness, shear strength, Poisson's ratio and peel strength.

What the one model cannot state yet is said in a sentence each (`reasons`): a laminate, patch or cover plies stated by their constants
or of another material, a patch of a flush repair with angles of its own, ledges of several lengths, a pocket filled with resin, plies
that may part from each other, a strip gripped at its ends with its gauge, a file with no load or no adhesive shear strength. What is
left out without changing the hand calculation is named (`left_out`): a library ply's constants through its thickness, fracture
energies and shear law and the adhesive's fracture energies, which only the repair's deeper runs read, the title and the source, and
the panel's size in the file a part's repair writes, which is a square of the repair's own.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from anisotropy_engine.library import library_material
from anisotropy_engine.repair import PANEL_NEEDED, RepairError, repair_from_dict
from anisotropy_engine.units import UNIT_SYSTEMS

from .drawn_part import SCHEMA as DRAWN_SCHEMA

SETUP_SCHEMA = "anisotropy.part-setup.v1"
MM, MPA, N_PER_MM = 1e-3, 1e6, 1e3  # m, Pa and N/m
PLACE_TOLERANCE_MM = 1e-3  # an edge's middle lies on the panel's side within this
LIBRARY_KEYS = {"library", "dataset", "ply_thickness", "layup"}


@dataclass(frozen=True)
class RepairAsPart:
    """A repair as the one model states it. `drawn`: the panel to draw (`drawn_part.SCHEMA`), None when the repair cannot be
    stated; `repair`: the repair to ask for on the drawn panel's wall (`part_repair.read_repair`); `reasons`: what the one model
    cannot state of it, one sentence each; `left_out`: what the file holds that the model does not, without changing the hand
    calculation. `setup_on` states the setup on the drawn panel's map."""

    drawn: dict[str, Any] | None
    repair: dict[str, Any] | None = None
    reasons: tuple[str, ...] = ()
    left_out: tuple[str, ...] = field(default=())
    region: dict[str, Any] | None = None
    force_n: float | None = None

    def setup_on(self, part_map: dict) -> dict[str, Any]:
        """The setup on the map of the drawn panel: the laminate, the end at y = 0 and the side at x = 0 held, the other end pulled."""
        if self.drawn is None or self.region is None or self.force_n is None:
            raise ValueError("This repair is not stated on the one model: read its reasons")
        (wall,) = part_map["walls"]
        length = self.drawn["panel"]["length_mm"]

        def edge(axis: int, at: float) -> dict[str, str]:
            other = 1 - axis
            found = [e for e in wall["edges"] if abs(e["centre_mm"][axis] - at) < PLACE_TOLERANCE_MM
                     and abs(e["centre_mm"][other] - wall["centre_mm"][other]) < PLACE_TOLERANCE_MM]
            if len(found) != 1:
                raise ValueError("The map is not the drawn panel's: its sides are not where the panel's are")
            return {"wall": wall["id"], "edge": found[0]["id"]}

        return {"schema": SETUP_SCHEMA, "regions": [{**self.region, "walls": [wall["id"]]}],
                "supports": [{"id": "S1", "holds": "held", "freedoms": ["y", "z"], "on": [edge(1, 0.0)]},
                             {"id": "S2", "holds": "held", "freedoms": ["x", "z"], "on": [edge(0, 0.0)]}],
                "loads": [{"id": "L1", "is": "edge force", "on": [edge(1, length)], "force_N": [0.0, self.force_n, 0.0]}]}


def _plain(value: float) -> float:
    """A number converted between units without the last-digit noise the conversion leaves."""
    return float(f"{value:.12g}") + 0.0


def part_of_repair(file: dict) -> RepairAsPart:
    """The panel, the setup and the repair of a repair file (see the module), or what the one model cannot state of it. Raises
    `ValueError` in the engine's words for a table that is no repair file."""
    try:
        repair, _ = repair_from_dict(file)
        if repair.panel_length_m is None or repair.panel_width_m is None:
            raise RepairError(PANEL_NEEDED)
    except RepairError as error:
        raise ValueError(str(error)) from None
    system = UNIT_SYSTEMS[file["units"]]
    mm = lambda value: _plain(value * system["length"][0] / MM)  # noqa: E731
    mpa = lambda value: _plain(value * system["stress"][0] / MPA)  # noqa: E731
    reasons: list[str] = []
    left_out: list[str] = []
    kind = file.get("kind", "flush")

    parent = file["parent"]
    if "library" not in parent:
        reasons.append("Its laminate is stated by its constants, and a part's repair cuts a laminate of a library ply material")
    elif set(parent) - LIBRARY_KEYS:
        left_out.append("the laminate's " + ", ".join(sorted(set(parent) - LIBRARY_KEYS)) + ", which only the solved slice and following "
                        "the plies as they damage read")
    patch, cover = file.get("patch"), file.get("cover")
    if kind == "flush" and patch is not None and set(patch) - {"shape"} | ({"shape"} if patch.get("shape", "round") != "round" else set()):
        reasons.append("Its patch states plies, a material or a shape of its own, and a part's flush repair is filled with the wall's own "
                       "plies in the angles of those cut, round")
    if kind == "external" and patch is not None and set(patch) - {"layup", "overlap", "shape"}:
        reasons.append("Its patch is of a material of its own, and a part's patch is of the wall's material")
    if cover is not None and set(cover) - {"layup", "overlap"}:
        reasons.append("Its cover plies are of a material of their own, and a part's cover plies are of the wall's material")
    steps = file["steps"]
    if isinstance(steps["length"], list):
        reasons.append("Its ledges are of several lengths, and a part's repair has one step length")
    if "pocket" in file:
        reasons.append("Its pocket is filled with resin, which a part's repair has no word for")
    if "delamination" in file:
        reasons.append("Its patch's plies may part from each other, which a part's repair has no word for")
    panel = file["panel"]
    if panel.get("held", "flat") != "flat" or "gauge" in panel or "gauge_face" in panel:
        reasons.append("Its panel is a strip gripped at its ends, with or without a gauge, and a part's repair is worked on a wall taken "
                       "flat at the repair")
    adhesive = file["adhesive"]
    if "shear_strength" not in adhesive:
        reasons.append("Its adhesive states no shear strength, and a part's repair asks for it")
    load = (file.get("applied") or {}).get("load")
    if load is None:
        reasons.append("It states no load, and a part's repair is worked at the load its wall has")
    elif load == 0:
        reasons.append("Its load is nothing, and a part's repair is worked at the load its wall has")
    for key in ("peel_energy", "shear_energy"):
        if key in adhesive:
            left_out.append(f"the adhesive's {key.replace('_', ' ')}, which only following the bond until it lets go reads")
    for key in ("title", "source"):
        if key in file:
            left_out.append(f"its {key}")
    left_out.append("the panel's size in the file a part's repair writes, a square twice the repair's width: the part is drawn at the size stated")
    if reasons:
        return RepairAsPart(None, None, tuple(reasons), tuple(left_out))

    length, width = mm(panel["length"]), mm(panel["width"])
    # a library material with no thickness stated is cut at its record's, as the engine reads it
    ply_mm = mm(parent["ply_thickness"]) if "ply_thickness" in parent else \
        _plain(library_material(parent["library"], parent.get("dataset")).ply_thickness_m / MM)
    plies = [{"material": parent["library"], **({"dataset": parent["dataset"]} if "dataset" in parent else {}),
              "angle_degrees": float(angle), "thickness_mm": ply_mm} for angle in reversed(parent["layup"])]
    region = {"id": "R1", "zero_degrees": [0.0, 1.0, 0.0], "plies": plies}
    asked: dict[str, Any] = {"wall": "W1", "at": {"point_mm": [_plain(width / 2), _plain(length / 2), 0.0]},
                             "damage_diameter_mm": mm(file["damage"]["diameter"]), "kind": kind, "cut_from": "side_a",
                             "steps": steps["count"], "step_length_mm": mm(steps["length"]), "plies_per_step": steps.get("plies", 1)}
    if kind == "flush" and cover is not None:
        asked["cover"] = {"angles_degrees": [float(a) for a in cover["layup"]], "overlap_mm": mm(cover["overlap"])}
    if kind == "external":
        asked["patch"] = {"angles_degrees": [float(a) for a in patch["layup"]], "overlap_mm": mm(patch["overlap"]),
                          "shape": patch.get("shape", "round")}
    asked["adhesive"] = {"shear_modulus_MPa": mpa(adhesive["shear_modulus"]), "thickness_mm": mm(adhesive["thickness"]),
                         "shear_strength_MPa": mpa(adhesive["shear_strength"]),
                         **({"poisson": adhesive["poisson"]} if "poisson" in adhesive else {}),
                         **({"peel_strength_MPa": mpa(adhesive["peel_strength"])} if "peel_strength" in adhesive else {})}
    drawn = {"schema": DRAWN_SCHEMA, "panel": {"length_mm": length, "width_mm": width}}
    force = _plain(load * system["N"][0] / N_PER_MM * width)
    return RepairAsPart(drawn, asked, (), tuple(left_out), region, force)
