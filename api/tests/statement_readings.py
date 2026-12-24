"""Readings a model could give, written by hand for the tests of the code that judges them (ADR-0232). The statements are made up, or
short passages of public NASA reports named beside each; none is a benchmark's."""

from __future__ import annotations

from typing import Any


def size(what: str, value: str, unit: str = "", quote: str = "", **more: Any) -> dict[str, Any]:
    return {"of": "part", "what": what, "axis": "not_said", "value": value, "to": "", "unit": unit, "also_value": "", "also_unit": "",
            "times_of": "none", "only_for": "", "quote": quote, **more}


def layup(written: str, code: str | None = None, **more: Any) -> dict[str, Any]:
    return {"form": "code", "written": written, "code": written if code is None else code, "plies": [], "first": "not_said", "first_quote": "",
            "count": "", "count_quote": "", "case": "", **more}


def ply(angle: str, thickness: str = "", unit: str = "", material: str = "") -> dict[str, str]:
    return {"angle": angle, "thickness": thickness, "unit": unit, "material": material}


def support(where: str, quote: str, deflection: str = "held", rotation: str = "free", **more: Any) -> dict[str, Any]:
    return {"where": where, "deflection": deflection, "rotation": rotation, "normal": "not_said", "along": "not_said", "length": "", "unit": "", "through": "not_said",
            "word": "", "fixture": False, "quote": quote, **more}


def load(quantity: str, value: str, unit: str, quote: str, **more: Any) -> dict[str, Any]:
    return {"quantity": quantity, "component": "not_said", "value": value, "to": "", "unit": unit, "also_value": "", "also_unit": "", "on": "face",
            "sense": "not_said", "shape": "not_said", "relation": "", "role": "none", "varies": False, "place": "", "edge": "not_said", "case": "", "quote": quote, **more}


def ask(quantity: str, quote: str, **more: Any) -> dict[str, Any]:
    return {"quantity": quantity, "component": "not_said", "quote": quote, "place": "", "unit": "", "method": "", "criterion": "not_said", "safety": "", "how": "value", **more}


def place(quote: str, **more: Any) -> dict[str, Any]:
    return {"quote": quote, "x": "", "y": "", "z": "", "unit": "", "ply": "", "face": "not_said", "known": "words", **more}


def material(name: str, given: str = "name_only", *properties: tuple[str, str, str], **more: Any) -> dict[str, Any]:
    return {"name": name, "of": "ply", "given": given, "sheet": False, "usual_ply": False, "quote": name,
            "properties": [{"role": r, "value": v, "unit": u, "also_value": "", "also_unit": ""} for r, v, u in properties], **more}


def reading(**more: Any) -> dict[str, Any]:
    return {"kind": "plate", "part": "", "sizes": [], "holes": [], "layups": [], "zero": {"along": "not_said", "positive": "not_said", "quote": ""}, "supports": [],
            "loads": [], "not_static": [], "places": [], "origin": {"along": "not_said", "height": "not_said", "quote": ""}, "asks": [], "measured": [], "given_answers": [], "material": [], "elsewhere": [], "cases": [],
            "system": {"name": "not_said", "quote": ""}, "doubts": [], **more}


# made up: every item said
FULL = ("A flat panel 400 mm x 200 mm is made of eight plies, [0/45/-45/90]s, each 0.125 mm thick, with the x-axis along the 400 mm edge and 0° "
        "measured from x. All four edges are simply supported and free to move in the plane. A uniform pressure of 2 kPa acts on the top face. "
        "Find the largest deflection. E1 = 140 GPa, E2 = 10 GPa, G12 = 5 GPa, v12 = 0.3.")


def full() -> dict[str, Any]:
    return reading(
        part="A flat panel",
        sizes=[size("length", "400", "mm", "400 mm x 200 mm", axis="x"), size("width", "200", "mm", "400 mm x 200 mm"),
               size("ply_thickness", "0.125", "mm", "each 0.125 mm thick")],
        layups=[layup("[0/45/-45/90]s", "[0/45/-45/90]_s", count="eight", count_quote="eight plies")],
        zero={"along": "x", "positive": "not_said", "quote": "0° measured from x"},
        supports=[support("all_edges", "All four edges are simply supported", word="simply supported", normal="free", along="free")],
        loads=[load("pressure", "2", "kPa", "A uniform pressure of 2 kPa", component="z", shape="uniform")],
        asks=[ask("deflection", "Find the largest deflection")],
        material=[material("", "words", ("E1", "140", "GPa"), ("E2", "10", "GPa"), ("G12", "5", "GPa"), ("nu12", "0.3", ""), quote="E1 = 140 GPa")])


# NASA TP-3007 (1990), "Buckling and Postbuckling Behavior of Square Compression-Loaded Graphite-Epoxy Plates With Circular Cutouts", with
# its marks as copying leaves them
COPIED = ("Nominal lamina properties were assumed to include a longitudinal modulus E1 of 18.5 x 106 psi, a transverse modulus E2 of 1.6 x 106 psi, "
          "an inplane shear modulus G12 of 0.832 x 106 psi, a major Poisson's ratio v12 of 0.35, and a nominal ply thickness of 0.005 in. The tapes "
          "were laid up to form 20-ply-thick laminates having [010]s, [(0/90)5]s, and [9010]s stacking sequences. All specimens were 10 in. long by "
          "10 in. wide. The loaded ends of the specimens were clamped by fixtures during testing, and the unloaded edges were simply supported by "
          "restraints that prevent the specimen from buckling as a wide column.")


def copied() -> dict[str, Any]:
    twenty = {"count": "20", "count_quote": "20-ply-thick laminates"}
    return reading(
        part="specimens",
        sizes=[size("length", "10", "in.", "10 in. long"), size("width", "10", "in.", "10 in. wide"),
               size("ply_thickness", "0.005", "in", "a nominal ply thickness of 0.005 in")],
        layups=[layup("[010]s", "[0_10]_s", **twenty), layup("[(0/90)5]s", "[(0/90)_5]_s", **twenty), layup("[9010]s", "[90_10]_s", **twenty)],
        supports=[support("loaded_edges", "The loaded ends of the specimens were clamped", rotation="held", word="clamped", fixture=True),
                  support("unloaded_edges", "the unloaded edges were simply supported", word="simply supported", fixture=True)],
        loads=[load("force_per_length", "", "", "loaded ends", component="x", on="edges", sense="compression", varies=True)],
        material=[material("graphite", "words", ("E1", "18.5 x 10^6", "psi"), ("E2", "1.6 x 10^6", "psi"), ("G12", "0.832 x 10^6", "psi"),
                           ("nu12", "0.35", ""), quote="Nominal lamina properties")])
