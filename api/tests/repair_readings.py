"""Readings of whole repair messages a model could give, written by hand for the tests of the code that judges them (ADR-0254). Every message is made up."""

from __future__ import annotations

from typing import Any


def value(of: str, what: str, number: str, unit: str = "", quote: str = "", **more: Any) -> dict[str, Any]:
    return {"of": of, "what": what, "value": number, "to": "", "unit": unit, "also_value": "", "also_unit": "", "times_of": "none", "lowered": "no", "only_for": "",
            "quote": quote or f"{number} {unit}".strip(), **more}


def member(of: str, name: str = "", given: str = "not_given", quote: str = "", **more: Any) -> dict[str, Any]:
    return {"of": of, "name": name, "given": given, "same": "none", "typical": "no", "typical_quote": "", "form": "not_said", "quote": quote or name, **more}


def layup(of: str, written: str, code: str | None = None, **more: Any) -> dict[str, Any]:
    return {"of": of, "form": "code", "written": written, "code": written if code is None else code, "plies": [], "first": "not_said", "first_quote": "", "count": "", "count_quote": "", **more}


def ask(what: str, quote: str, *changed: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {"what": what, "find": "none", "changed": [{"option": "", **one} for one in changed], "quote": quote, **more}


def said(name: str = "not_said", quote: str = "") -> dict[str, str]:
    return {"is": name, "quote": quote}


def reading(**more: Any) -> dict[str, Any]:
    silent = {name: said() for name in ("place", "cut", "held", "sides", "core", "shape", "through", "zero", "sense", "steps_from", "load_on")}
    return {"about": "repair", "part": "", **silent, "members": [], "layups": [], "values": [], "asks": [], "aside": [], "elsewhere": [], "doubts": [], **more}


PLY = "E1 = 138 GPa, E2 = 9.5 GPa, G12 = 5.2 GPa, nu12 = 0.29"


def ply(of: str = "laminate") -> list[dict[str, Any]]:
    return [value(of, "E1", "138", "GPa", "E1 = 138 GPa"), value(of, "E2", "9.5", "GPa", "E2 = 9.5 GPa"), value(of, "G12", "5.2", "GPa", "G12 = 5.2 GPa"),
            value(of, "nu12", "0.29", "", "nu12 = 0.29")]


# a patch on top with values left out, a second case, and a date
ON_TOP = ("Our skin is 8 plies, [0/45/-45/90]s, 0.19 mm each. We covered a 30 mm round hole with a patch of the same material bonded over it, its plies stepped by 0.3 in, "
          "and the film is 0.15 mm thick. It is pulled with 240 kN/m. What margin does it have, and what would it be with 0.6 in steps? The skin was painted in 2019.")


def on_top() -> dict[str, Any]:
    return reading(
        part="Our skin", place=said("on_top", "bonded over it"), cut=said("steps", "stepped by 0.3 in"), held=said("bonded", "bonded over it"), shape=said(), through=said("through", "round hole"),
        sense=said("tension", "pulled"),
        members=[member("patch", quote="of the same material", same="material"), member("glue", quote="the film", form="film")],
        layups=[layup("laminate", "[0/45/-45/90]s", count="8", count_quote="8 plies")],
        values=[value("laminate", "ply_thickness", "0.19", "mm", "0.19 mm each"), value("damage", "diameter", "30", "mm", "30 mm round hole"),
                value("taper", "step_length", "0.3", "in", "stepped by 0.3 in"), value("glue", "thickness", "0.15", "mm", "0.15 mm thick"),
                value("load", "load_force_per_width", "240", "kN/m", "pulled with 240 kN/m")],
        asks=[ask("margin", "What margin does it have"), ask("margin", "what would it be with 0.6 in steps", value("taper", "step_length", "0.6", "in", "0.6 in steps"))],
        aside=["painted in 2019"])


# a patch on top, everything said
WHOLE = ("A 1.52 mm skin, eight plies [0/45/-45/90]s, has a 30 mm hole. The patch is bonded on top, four plies [0/45/-45/0] of the same material, one ply dropped every 8 mm, and its "
         f"shortest ply reaches 20 mm past the edge of the hole. {PLY}. The glue is 0.15 mm thick with G = 700 MPa and a shear strength of 38 MPa. The pull is 180 N/mm. "
         "What is the margin, and the highest shear in the glue? How much of the undamaged strength do we get back? What if the steps were 12 mm?")


def whole() -> dict[str, Any]:
    return reading(
        part="skin", place=said("on_top", "bonded on top"), cut=said("steps", "one ply dropped every 8 mm"), held=said("bonded", "bonded on top"), sense=said("tension", "The pull"),
        members=[member("patch", quote="of the same material", same="material")],
        layups=[layup("laminate", "[0/45/-45/90]s", count="8", count_quote="eight plies"), layup("patch", "[0/45/-45/0]", count="4", count_quote="four plies")],
        values=[value("laminate", "thickness", "1.52", "mm", "1.52 mm skin"), value("damage", "diameter", "30", "mm", "30 mm hole"), value("taper", "plies_per_step", "1", "", "one ply dropped"),
                value("taper", "step_length", "8", "mm", "every 8 mm"), value("patch", "first_overlap", "20", "mm", "20 mm past the edge"), *ply(),
                value("glue", "thickness", "0.15", "mm", "0.15 mm thick"), value("glue", "shear_modulus", "700", "MPa", "G = 700 MPa"),
                value("glue", "shear_strength", "38", "MPa", "shear strength of 38 MPa"), value("load", "load_force_per_width", "180", "N/mm", "180 N/mm")],
        asks=[ask("margin", "What is the margin"), ask("bond_shear", "the highest shear in the glue"), ask("share_of_undamaged", "How much of the undamaged strength do we get back"),
              ask("margin", "What if the steps were 12 mm", value("taper", "step_length", "12", "mm", "12 mm"))])


# a flush scarf, everything said
SCARF = ("Flush repair of a 16-ply laminate [45/0/-45/90]2s, each ply 0.18 mm, scarfed 25:1 right through with the plies put back. " f"{PLY}. "
         "Adhesive: 0.2 mm, shear modulus 0.6 GPa, shear strength 36 MPa. Tension 350 N/mm, factor of safety 1.5. Does it hold? What load does it carry, and what if we ground it at 40:1?")


def scarf() -> dict[str, Any]:
    return reading(
        part="laminate", place=said("cut_in", "Flush repair"), cut=said("slope", "scarfed 25:1"), through=said("through", "right through"), sense=said("tension", "Tension"),
        members=[member("patch", quote="the plies put back", same="all")], layups=[layup("laminate", "[45/0/-45/90]2s", "[45/0/-45/90]_2s", count="16", count_quote="16-ply")],
        values=[value("laminate", "ply_thickness", "0.18", "mm", "each ply 0.18 mm"), value("taper", "slope", "25", "", "25:1"), *ply(), value("glue", "thickness", "0.2", "mm", "0.2 mm"),
                value("glue", "shear_modulus", "0.6", "GPa", "shear modulus 0.6 GPa"), value("glue", "shear_strength", "36", "MPa", "shear strength 36 MPa"),
                value("load", "load_force_per_width", "350", "N/mm", "Tension 350 N/mm"), value("load", "safety", "1.5", "", "factor of safety 1.5")],
        asks=[ask("holds", "Does it hold"), ask("load_carried", "What load does it carry"), ask("load_carried", "what if we ground it at 40:1", value("taper", "slope", "40", "", "40:1"))])


# flush in steps, in inches, with a stress for the load and the glue's strength lowered
FLUSH = ("Stepped flush repair in a [0/45/-45/90]s panel, 0.0075 in per ply, four plies cut out in two steps of 0.6 in each around 1.5 in of damage. " f"{PLY}. "
         "Film 0.006 in thick, G 90 ksi, shear strength 5.5 ksi, take 20 % off that strength for heat. One extra 0 ply on top runs 0.5 in past the cut. Stress in the panel 12 ksi, pulling. "
         "When does the glue yield, and how wide is the whole repair?")


def flush() -> dict[str, Any]:
    return reading(
        part="panel", place=said("cut_in", "flush repair"), cut=said("steps", "two steps"), through=said("part", "four plies cut out"), sense=said("tension", "pulling"),
        layups=[layup("laminate", "[0/45/-45/90]s"), layup("cover", "", form="list", plies=[{"angle": "0", "material": ""}])],
        values=[value("laminate", "ply_thickness", "0.0075", "in", "0.0075 in per ply"), value("taper", "plies_removed", "4", "", "four plies cut out"), value("taper", "steps", "2", "", "two steps"),
                value("taper", "step_length", "0.6", "in", "0.6 in each"), value("damage", "diameter", "1.5", "in", "1.5 in of damage"), *ply(), value("glue", "thickness", "0.006", "in", "0.006 in thick"),
                value("glue", "shear_modulus", "90", "ksi", "G 90 ksi"), value("glue", "shear_strength", "5.5", "ksi", "shear strength 5.5 ksi"),
                value("glue", "shear_strength", "20", "%", "take 20 % off that strength", lowered="by"), value("cover", "overlap", "0.5", "in", "0.5 in past the cut"),
                value("load", "load_stress", "12", "ksi", "Stress in the panel 12 ksi")],
        asks=[ask("elastic_limit_load", "When does the glue yield"), ask("size", "how wide is the whole repair")])
