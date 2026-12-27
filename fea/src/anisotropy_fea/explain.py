"""The explanation the studio shows beside a result, written from the solve's summary by a template (ADR-0051).

Every number in a sentence is in the fact sheet first, and the sentence quotes it: the fact sheet is what a later assistant may
rephrase and what its guard checks against (ADR-0048, ADR-0052). The sheet holds each measured value at the precision the sentences
print, DIGITS significant figures, so a fact and its mention agree digit for digit and a writer that copies the sheet copies a
printable number (ADR-0052 amendment 1). The template never computes: it reads `fields.field_data`'s
summary and says, in the words the coupon document uses, what the coupon carries, where it moves most, which ply is stressed
most, and by each criterion whether the laminate exceeds it and which ply limits it, on which face when the coupon bends
(ADR-0053), where, and why.
"""

from __future__ import annotations

import math
import re
from typing import Any

from .audit import CRITERION

# a number on its own, not the digits of a name like Coupon-1.1068; a full stop after it ends the sentence, not the number (as the
# API's guard reads it, `anisotropy_api.assistant.NUMBER`)
NUMBER = re.compile(r"(?<![\w.])(?<![A-Za-z_][-+])[-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?(?!\w)(?!\.\d)")
MODE_WORDS = {  # the engine's governing modes, each with what it means for an engineer
    "longitudinal tension": "tension along the fibres (sigma_1 reaching F1t, a fibre-dominated mode)",
    "longitudinal compression": "compression along the fibres (sigma_1 reaching F1c, a fibre-dominated mode)",
    "transverse tension": "tension across the fibres (sigma_2 reaching F2t, a matrix-dominated mode)",
    "transverse compression": "compression across the fibres (sigma_2 reaching F2c, a matrix-dominated mode)",
    "in-plane shear": "in-plane shear (tau_12 reaching F6, a matrix-dominated mode)",
    "interactive": "the combined stresses (no single component governs)",
    "none": "no stress at all (the ply carries nothing there)",
}
AXIS_WORDS = {"x": "across the coupon", "y": "along the coupon", "z": "out of the plane (the deflection w)"}
# the ply stress components as the fields name them, said with their symbols; a viewer's global-axis S11 is another quantity (ADR-0066)
STRESS_WORDS = {"S11": "sigma_1 along the fibres", "S22": "sigma_2 across the fibres", "S12": "tau_12 in-plane shear"}
# an isotropic material is one layer whose axis 1 runs along the coupon (ADR-0075): no fibres to name
ISOTROPIC_WORDS = {"S11": "sigma_1 along the coupon", "S22": "sigma_2 across it", "S12": "tau_12 in-plane shear"}
# where the answer is read (ADR-0085): the gauge section away from the clamped edges, or the whole model of a coupon without one
BASIS_WORDS = {"gauge": "the gauge section", "whole": "the whole model"}
# a plate's first failure at a held edge (ADR-0108 amendments 5 and 6): where a held edge meets a free one on a plate loaded in its plane the
# stress has no single value; elsewhere on a held edge or region it is finite but read half an element in, so it changes with the mesh
HELD_CORNER_WORDS = ("where a held edge meets a free one: the stress there has no single value and keeps changing with the mesh, so this number "
                     "depends on the mesh and the real support decides")
HELD_EDGE_WORDS = "the stress changes as the mesh is refined: solve again with a smaller element size before relying on it"


def held_sentence(at_corner: bool, subject: str = "The first failure") -> str:
    """The one sentence a first failure at a plate's held edge or held region gets (ADR-0108 amendment 6), the same words wherever it is said:
    the explanation, the downloaded report, and on the page (lib/studio-answer.ts heldSentence)."""
    return f"{subject} is {HELD_CORNER_WORDS}." if at_corner else f"{subject} is at a held edge, where {HELD_EDGE_WORDS}."
EXTREME_WORDS = {("S11", "tension"): "the largest tension along the fibres (sigma_1)", ("S11", "compression"): "the largest compression along the fibres (sigma_1)",
                 ("S22", "tension"): "the largest tension across the fibres (sigma_2)", ("S22", "compression"): "the largest compression across the fibres (sigma_2)",
                 ("S12", "largest"): "the largest in-plane shear (tau_12)"}
DIGITS = 4
PLAIN_FROM, PLAIN_BELOW = 1e-3, 1e6  # the site's one number rule (lib/number-format.ts; ADR-0091 amendment 1)


def number(value: float) -> str:
    """A value as a sentence writes it: DIGITS significant figures without trailing zeros, plain digits from 0.001 up to a million
    (16220, not 1.622e+04) and an exponent outside (1.5e+06), the site's one number rule. The page prints the exponent as "x 10^n"
    in superscript and the sign as a minus; the sentence stays ASCII so the number guard reads it (ADR-0052)."""
    if value == 0 or not math.isfinite(value):
        return f"{value:g}"
    rounded = float(f"{value:.{DIGITS - 1}e}")
    if PLAIN_FROM <= abs(rounded) < PLAIN_BELOW:
        text = f"{rounded:.{DIGITS}g}"
        return text if "e" not in text else f"{rounded:f}".rstrip("0").rstrip(".")
    mantissa, exponent = f"{value:.{DIGITS - 1}e}".split("e")
    return f"{mantissa.rstrip('0').rstrip('.')}e{int(exponent):+03d}"


# On a thick laminate, the share of its plies' shear flexibility that one shear stiffness cannot follow is said from 1 % of its mean
# (`mesh.shear_direction_spread`, ADR-0053 amendment 8): one material and a unidirectional stack have none.
SPREAD_FROM = 0.01


# How far a thick laminate's ply stresses may be off, said by the size of its shear's share (ADR-0053 amendment 9): on the cross-ply plate
# of amendment 5 the top face's stress is off by about a fifth of the share, so a share of a half is about ten percent and one and a half
# about thirty.
OFF_BY_TENS = 1.5
OFF_BY_TEN = 0.5


def off_by(share: float) -> str:
    """How far a shell's ply stresses can be off on a laminate whose shear through the thickness stores `share` of its bending's energy."""
    return "tens of percent" if share >= OFF_BY_TENS else "ten percent or more" if share >= OFF_BY_TEN else "several percent"


def spread_sentence(percent: float) -> str:
    """The limit of the shell's one shear stiffness on a thick laminate, in the words the explanation, the check and the report say."""
    return (f"The shell carries the shear through the thickness in one stiffness, taken in the laminate's own axes; this laminate's plies "
            f"change their shear flexibility with direction by up to {number(percent)} % more than one stiffness can follow, so the shear's "
            "part of the answer is uncertain by about that much.")


def printed(value: float) -> float:
    """A measured value as the sheet keeps it: DIGITS significant figures, the same digits `number` prints (ADR-0052 amendment 1).
    Zero and a value that is not finite pass through."""
    if value == 0 or not math.isfinite(value):
        return value
    return float(f"{value:.{DIGITS - 1}e}")


def extreme_facts(prefix: str, overall: dict[str, Any]) -> dict[str, Any]:
    """The largest ply stresses of one set of elements (`fields.ply_extremes`, overall), flat, each with its ply, element, place and face."""
    facts: dict[str, Any] = {}
    for name, pick in EXTREME_WORDS:
        e = overall[name][pick]
        if e is None:
            continue
        key = f"{prefix}_{name}_{pick}"
        facts.update({key: printed(float(e["value"])), f"{key}_ply": int(e["ply"]), f"{key}_angle": printed(float(e["angle"])),
                      f"{key}_element": e["label"].rsplit(".", 1)[-1], f"{key}_x": printed(float(e["xy"][0])), f"{key}_y": printed(float(e["xy"][1])),
                      f"{key}_face": e.get("face")})
    return facts


def fact_sheet(summary: dict[str, Any], coupon: dict[str, Any], units: str, labels: dict[str, str]) -> dict[str, Any]:
    """Every number and word the sentences may use, flat, by name."""
    facts: dict[str, Any] = {
        "designation": coupon.get("designation") or "the coupon", "test": coupon.get("test") or "", "layup": coupon.get("layup") or "",
        "units": units, "length_unit": labels["length"], "force_unit": labels["force"], "stress_unit": labels["stress"],
        "control": summary["applied"]["control"], "applied": printed(abs(float(summary["applied"]["value"]))), "applied_unit": summary["applied"]["unit"],
        "applied_direction": summary["applied"].get("direction", "along the coupon"),
        # which way the supports or the grip push back: named for the reaction, so no reader takes it for the load's own way (ADR-0099 am. 17)
        "reaction": printed(abs(float(summary["reaction"]["value"]))), "reaction_sense": summary["reaction"]["sense"], "reaction_set": summary["reaction"].get("set", "the top grip"),
        "max_displacement": printed(float(summary["max_displacement"]["value"])), "max_displacement_node": summary["max_displacement"]["label"].rsplit(".", 1)[-1],
        "max_displacement_x": printed(float(summary["max_displacement"]["xy"][0])), "max_displacement_y": printed(float(summary["max_displacement"]["xy"][1])),
        "max_displacement_axis": summary["max_displacement"].get("axis", "y"),
        "isotropic": bool(summary.get("isotropic", False)),
    }
    for name, m in summary["max_ply"].items():
        if name == "mises":
            continue  # a ply's von Mises is not a laminate quantity (ADR-0066): the sheet leaves it out, so no sentence can quote it
        facts[f"max_{name}"] = printed(float(m["value"]))
        facts[f"max_{name}_ply"] = int(m["ply"])
        facts[f"max_{name}_angle"] = printed(float(m["angle"]))
        facts[f"max_{name}_element"] = m["label"].rsplit(".", 1)[-1]
        facts[f"max_{name}_face"] = m.get("face")
    # the answer is given on the verdict's basis (ADR-0085): the gauge section when the coupon has one, the whole model otherwise
    peak, study = summary.get("hole_peak"), summary.get("hole_study")
    if study:  # an open-hole coupon's hole rows refined until its answer settled, or the finest the limit allows (ADR-0030 amendment 13)
        facts.update({"hole_settled": bool(study["settled"]), "hole_left": None if study["left"] is None else printed(100.0 * float(study["left"])),
                      "hole_meshes": int(study["meshes"]), "hole_first_nodes": int(study["first"]["nodes"]), "hole_nodes": int(study["rows"]["nodes"]),
                      "hole_series": [printed(float(entry["factor"])) for entry in study["series"]], "hole_on": study.get("on", "factor")})
        ring = study.get("ring")
        if ring and ring.get("checks"):  # the ring checked on the settled rows (amendment 15)
            facts.update({"hole_ring_built": printed(float(ring["built"])), "hole_ring": printed(float(ring["used"])),
                          "hole_ring_checked": None if ring.get("checked") is None else printed(float(ring["checked"])),
                          "hole_ring_moved": None if ring.get("moved") is None else printed(100.0 * abs(float(ring["moved"]))),
                          "hole_ring_held": ring.get("held")})
    elif peak:  # a quick solve: the laminate's peak beside the hole against the largest its rows are measured for (ADR-0030 amendment 12)
        facts.update({"hole_peak": printed(float(peak["peak"])), "hole_peak_measured": printed(float(peak["measured_to"])),
                      "hole_peak_beyond": bool(peak["beyond"])})
    if summary.get("hole_edge"):  # the peak stress at the hole, read at its edge (ADR-0030 amendment 14)
        facts["hole_edge"] = printed(float(summary["hole_edge"]["value"]))
    bend = summary.get("bend_study")
    if bend:  # a bending coupon's mesh refined until its answer and its bend settled, or the finest the limit allows (ADR-0030 amendment 16)
        facts.update({"bend_settled": bool(bend["settled"]), "bend_left": None if bend["left"] is None else printed(100.0 * float(bend["left"])),
                      "bend_meshes": int(bend["meshes"]), "bend_first_elements": int(bend["first"]["elements"]),
                      "bend_elements": int(bend["mesh"]["elements"]), "bend_series": [printed(float(entry["factor"])) for entry in bend["series"]],
                      "bend_on": bend["on"], "bend_of": bend["bend"]})
    plate = summary.get("plate_study")
    if plate:  # a plate's mesh refined until its answer and its largest deflection settled, or the finest the limit allows (amendment 17)
        each = plate.get("left_each") or {}
        facts.update({"plate_settled": bool(plate["settled"]), "plate_left": None if plate["left"] is None else printed(100.0 * float(plate["left"])),
                      "plate_deflection_left": None if each.get("deflection") is None else printed(100.0 * float(each["deflection"])),
                      "plate_meshes": int(plate["meshes"]), "plate_first_elements": int(plate["first"]["elements"]),
                      "plate_elements": int(plate["mesh"]["elements"]), "plate_series": [printed(float(entry["factor"])) for entry in plate["series"]],
                      "plate_on": plate["on"], "plate_corner": bool(plate.get("corner")),
                      "plate_where": [printed(float(v)) for v in plate["where"]] if plate.get("where") else None})
    from .fields import bend_not_known, hole_not_known, plate_not_known  # noqa: E402  (fields imports this module's printing through working.py)

    facts["hole_not_known"] = hole_not_known(summary)
    facts["bend_not_known"] = bend_not_known(summary)
    facts["plate_not_known"] = plate_not_known(summary)
    verdict, extremes = summary.get("verdict"), summary.get("ply_extremes")
    # without a verdict (no criterion) the place is the one the largest ply stresses were read over, never assumed; an isotropic
    # coupon's sentence quotes the whole model's stresses, so its basis stays the whole model
    read_over = extremes["basis"] if extremes else "whole"
    gauge = verdict["basis"] == "gauge" if verdict else read_over == "gauge" and not facts["isotropic"]
    table = summary.get("fpf_gauge", {}) if gauge else summary["fpf"]
    facts["basis"] = BASIS_WORDS["gauge" if gauge else "whole"]
    if extremes and (verdict is None or BASIS_WORDS[read_over] != facts["basis"]):  # each set of largest stresses with its own place
        facts.update(ext_basis=BASIS_WORDS[read_over], max_basis=BASIS_WORDS["whole"])
    facts["criteria"] = list(table)
    facts["earliest"] = verdict["earliest"] if verdict else summary.get("earliest")
    for criterion, f in table.items():
        facts[f"{criterion}_factor"] = printed(float(f["factor"]))
        facts[f"{criterion}_index"] = printed(float(f["index"]))
        facts[f"{criterion}_ply"] = int(f["ply"])
        facts[f"{criterion}_angle"] = printed(float(f["angle"]))
        facts[f"{criterion}_face"] = f.get("face")
        facts[f"{criterion}_element"] = f["label"].rsplit(".", 1)[-1]
        facts[f"{criterion}_x"] = printed(float(f["xy"][0]))
        facts[f"{criterion}_y"] = printed(float(f["xy"][1]))
        facts[f"{criterion}_mode"] = f["mode"]
        facts[f"{criterion}_place"] = f["place"]
        facts[f"{criterion}_tied"] = [int(p) for p in f["tied_plies"] if int(p) != int(f["ply"])]
        facts[f"{criterion}_touches_grip"] = bool(f["touches_grip"])
        if "touches_held" in f:  # a plate without grips (ADR-0108 amendments 5 and 6)
            facts[f"{criterion}_touches_held"] = bool(f["touches_held"])
            facts[f"{criterion}_at_held_corner"] = bool(f.get("at_held_corner", False))
        facts[f"{criterion}_fails"] = bool(f.get("fails", float(f["factor"]) <= 1.0))
        at = f.get("at_failure")
        if at:
            facts[f"{criterion}_applied_at_failure"] = printed(abs(float(at["applied"])))
            facts[f"{criterion}_reaction_at_failure"] = printed(abs(float(at["reaction"])))
            facts["every_load"] = bool(at.get("every_load", False))
            if "fraction" in at:  # a followed plate: the share of the load at which the ply's limit was reached, between two levels (ADR-0142)
                facts.update({f"{criterion}_percent_at_failure": printed(100.0 * float(at["fraction"])),
                              f"{criterion}_percent_before": printed(100.0 * float(at["between"][0])),
                              f"{criterion}_percent_after": printed(100.0 * float(at["between"][1]))})
    deflection = summary.get("deflection")
    if deflection and facts["test"] == "plate" and not summary.get("followed") and deflection["past_linear"]:
        # a linear plate that leaves its plane by more than about half its thickness: said, with the switch that follows its shape (ADR-0142)
        facts.update(deflection_ratio=printed(float(deflection["ratio"])), deflection_thickness=printed(float(deflection["thickness"])))
    thickness = summary.get("shell_thickness")
    if thickness and thickness["thick"] and not summary.get("followed"):  # thick for a shell's first-order theory (ADR-0053 amendment 5)
        share = float(thickness["shear_share"])
        facts.update({"shear_share_times": printed(share)} if share >= 1.0 else {"shear_share_percent": printed(100.0 * share)},
                     shear_share_limit_percent=printed(100.0 * float(thickness["limit"])))
        spread = thickness.get("direction_spread")
        if spread is not None and float(spread) >= SPREAD_FROM:  # what one shear stiffness cannot follow (ADR-0053 amendment 8)
            facts["shear_spread_percent"] = printed(100.0 * float(spread))
    followed = summary.get("followed")
    if followed:  # the shape followed as the load rose (ADR-0142): what a linear solve of the same plate gives, and how far the two are apart
        linear = abs(float(followed["linear"]["largest"]))
        facts.update(followed=True, followed_levels=len(followed["fractions"]), followed_linear_displacement=printed(linear))
        if followed["linear"].get("change_percent") is not None:
            facts.update(followed_change_percent=printed(float(followed["linear"]["change_percent"])), followed_change=followed["linear"]["change"])
    outside = verdict.get("outside_earlier") if verdict else None
    if outside:  # earlier than the gauge section's answer, at the clamped edge of a grip or inside the stand-off (ADR-0108): reported apart
        facts.update(outside_criterion=outside["criterion"], outside_factor=printed(float(outside["factor"])),
                     outside_element=outside["label"].rsplit(".", 1)[-1], outside_place=outside["place"], outside_touches_grip=bool(outside["touches_grip"]),
                     outside_near_tab=bool(outside.get("near_tab", False)))
        if followed:  # a followed answer does not scale (ADR-0142): the failure index there at the loads applied, no multiple of them
            facts["outside_index"] = printed(1.0 / float(outside["factor"]))
    reading = summary.get("gauge_reading")
    if gauge and reading:  # where the gauge section is read (ADR-0108): the stand-off from each tab line, in the result's length unit
        facts.update(gauge_stand_off=printed(float(reading["stand_off"])), gauge_stand_off_of=reading["of"])
    if extremes:  # the largest ply stresses on the same basis, tension and compression apart (ADR-0085)
        facts.update(extreme_facts("ext", extremes["overall"]))
        if extremes.get("whole"):  # and the whole model's, for a gauge section read with no criterion
            facts.update(extreme_facts("whole", extremes["whole"]))
    flexure = summary.get("flexure")
    if flexure:  # a bending coupon read on its centre line (ADR-0089 amendment 10): what a flexure test reports, at the loading nose
        facts.update(flex_place=flexure["place"], flex_x=printed(float(flexure["x"])), flex_y=printed(float(flexure["y"])),
                     flex_deflection=printed(float(flexure["deflection"])))
        for side in ("bottom", "top"):
            face = flexure[side]
            facts.update({f"flex_{side}_ply": int(face["ply"]), f"flex_{side}_angle": printed(float(face["angle"])),
                          **{f"flex_{side}_{name}": printed(float(face[name])) for name in ("S11", "S22", "S12")}})
        for name, pick in (("S11", "tension"), ("S11", "compression")):  # the largest stress along the fibres on the nose's line (ADR-0085 am. 3)
            e = ((flexure.get("nose_line") or {}).get(name) or {}).get(pick)
            if e:
                key = f"flex_line_{name}_{pick}"
                facts.update({key: printed(float(e["value"])), f"{key}_ply": int(e["ply"]), f"{key}_angle": printed(float(e["angle"])),
                              f"{key}_face": e["face"], f"{key}_x": printed(float(e["xy"][0])), f"{key}_y": printed(float(e["xy"][1]))})
        shear = flexure.get("shear")
        if shear:  # the shear between the plies halfway along each shear span: the largest, and each interface while they are few
            top = shear["largest"]
            facts.update(flex_shear_place=shear["place"], flex_shear_y_left=printed(float(shear["y"][0])), flex_shear_y_right=printed(float(shear["y"][1])),
                         flex_shear_max_below=int(top["below"]), flex_shear_max_above=int(top["above"]), flex_shear_max_z=printed(float(top["z"])),
                         flex_shear_max_y=printed(float(top["y"])), flex_shear_max=printed(float(top["value"])), flex_shear_count=len(shear["interfaces"]))
            if len(shear["interfaces"]) <= SHEAR_LISTED:
                top_ply = int(flexure["top"]["ply"])
                for face in shear["interfaces"]:
                    k = int(face["below"])
                    facts.update({f"flex_shear_{k}_below": k, f"flex_shear_{k}_above": int(face["above"]), f"flex_shear_{k}_z": printed(float(face["z"])),
                                  f"flex_shear_{k}_left": printed(float(face["values"][0])), f"flex_shear_{k}_right": printed(float(face["values"][1]))})
                    where = interface_words(k, int(face["above"]), top_ply, float(face["z"]))
                    if where:  # an interface named as an engineer names it ("under the top ply"), so a question in those words finds its plies
                        facts[f"flex_shear_{k}_where"] = where
    method = summary.get("test_method")
    if method:  # the quantities of the test standard, as the standard computes them from a test (ADR-0072)
        u = method["units"]
        red = method["reduction"]
        facts.update(standard=method["designation"] or "", area_unit=u["area"], modulus_unit=u["modulus"],
                     tm_width=printed(method["width"]), tm_thickness=printed(method["thickness"]), tm_area=printed(method["area"]),
                     tm_force=printed(abs(method["force"])), tm_stress=printed(abs(method["stress"])), tm_area_name=red["area"],
                     tm_modulus_name=red["modulus"], tm_isotropic=bool(method.get("laminate_theory", {}).get("isotropic", False)))
        if method.get("hole"):
            h = method["hole"]
            facts.update(tm_net_area=printed(h["net_area"]), tm_net_stress=printed(abs(h["net_stress"])), tm_width_to_hole=printed(h["width_to_hole"]),
                         tm_hole_to_thickness=printed(h["hole_to_thickness"]))
            if method["area"] and h["net_area"]:
                facts["tm_net_over_gross"] = printed(method["area"] / h["net_area"])
        lt = method.get("laminate_theory") or {}
        if method.get("strain"):
            s = method["strain"]
            facts.update(tm_device=s["device"], tm_gauge_length=printed(s["modelled_length"]), tm_strain=printed(abs(s["value"]) * 1e6),
                         tm_chord_from=printed(s["chord"]["from"] * 1e6), tm_chord_to=printed(s["chord"]["to"] * 1e6),
                         tm_modulus=printed(s["chord"]["modulus"]), tm_modulus_theory=printed(lt.get("modulus", 0.0)))
            if s.get("poisson") is not None:
                facts.update(tm_poisson=printed(s["poisson"]), tm_poisson_theory=printed(lt.get("poisson", 0.0)))
        earliest = method.get("earliest")
        if earliest:
            first = method["fpf"][earliest]
            facts.update(tm_fpf_criterion=earliest, tm_fpf_basis=method["fpf_basis"], tm_fpf_stress=printed(abs(first["stress"])))
            if "net_stress" in first:
                facts["tm_fpf_net_stress"] = printed(abs(first["net_stress"]))
    return facts


def _face(face: str | None) -> str:
    return f" on its {face} face" if face else ""


def result_sentences(facts: dict[str, Any]) -> list[str]:
    """What the result says, one sentence at a time, every number quoted from the facts. The verdict comes first, by each criterion where
    the laminate fails; the load, the largest displacement and the ply stresses, which the page's summary already shows, follow. The
    coupon is named in the engineer's words, its test and layup, never its record's name (ADR-0091 amendment 2)."""
    test = facts["test"]
    named = ", ".join(word for word in (test[:1].upper() + test[1:], facts["layup"]) if word)
    context = [f"{named + ', under' if named else 'Under'} a {facts['control']} of {number(facts['applied'])} {facts['applied_unit']} "
               f"{facts['applied_direction']}: {facts['reaction_set']} {'carry' if facts['reaction_set'] == 'the supports' else 'carries'} "
               f"{number(facts['reaction'])} {facts['force_unit']}, {facts['reaction_sense']}.",
               f"The largest displacement is {number(facts['max_displacement'])} {facts['length_unit']} at node {facts['max_displacement_node']} "
               f"({number(facts['max_displacement_x'])}, {number(facts['max_displacement_y'])} {facts['length_unit']}), mostly "
               f"{AXIS_WORDS.get(facts['max_displacement_axis'], facts['max_displacement_axis'])}.",
               ply_stress_sentence(facts)]
    if "flex_deflection" in facts:
        context.insert(2, flexure_sentence(facts))
    if "deflection_ratio" in facts:
        context.insert(2, f"That is {number(facts['deflection_ratio'])} times the plate's thickness of {number(facts['deflection_thickness'])} "
                          f"{facts['length_unit']}. Past about half the thickness a linear solve overstates the deflection: nonlinear geometry, in "
                          "the Analysis step, follows the shape as the load rises.")
    if "shear_share_percent" in facts or "shear_share_times" in facts:
        share = f"{number(facts['shear_share_percent'])} %" if "shear_share_percent" in facts else f"{number(facts['shear_share_times'])} times"
        ratio = facts["shear_share_percent"] / 100.0 if "shear_share_percent" in facts else facts["shear_share_times"]
        context.append(f"The laminate is thick for a shell: the shear through its thickness stores {share} as much "
                       f"energy as its bending, above {number(facts['shear_share_limit_percent'])} %. A shell keeps each ply's in-plane stress "
                       f"straight through its thickness, so on a laminate this thick its stresses can be off by {off_by(ratio)}; a model with "
                       "each ply as a solid is the check.")
        if "shear_spread_percent" in facts:
            context.append(spread_sentence(facts["shear_spread_percent"]))
    if facts.get("followed"):
        context = followed_sentences(facts) + context
    if facts["isotropic"]:
        return ["The material is isotropic: its yield and failure are not modelled yet, so no failure is reported.", *context, *method_sentences(facts)]
    if not facts["criteria"]:
        return ["No failure criterion was asked for, so first-ply failure is not reported.", *hole_sentences(facts), *bend_sentences(facts),
                *plate_sentences(facts), *context, *whole_model_sentences(facts), *stand_off_sentences(facts), *method_sentences(facts)]
    out: list[str] = []
    ordered = sorted(facts["criteria"], key=lambda c: facts[f"{c}_factor"])
    L = facts["length_unit"]
    loads = "every applied load" if facts.get("every_load") else "the applied loading"
    holds = "reads as holding" if facts.get("hole_not_known") or facts.get("bend_not_known") or facts.get("plate_not_known") else "holds"
    for criterion in ordered:
        name = CRITERION.get(criterion, criterion)
        factor, ply, angle = facts[f"{criterion}_factor"], facts[f"{criterion}_ply"], facts[f"{criterion}_angle"]
        mode = MODE_WORDS.get(facts[f"{criterion}_mode"], facts[f"{criterion}_mode"])
        tied = facts[f"{criterion}_tied"]
        where = (f"element {facts[f'{criterion}_element']} ({number(facts[f'{criterion}_x'])}, {number(facts[f'{criterion}_y'])} {L}), "
                 f"{facts[f'{criterion}_place']}")
        who = (f"ply {ply} ({number(angle)} degrees){_face(facts[f'{criterion}_face'])}"
               + (f", tied with {'ply' if len(tied) == 1 else 'plies'} {', '.join(str(p) for p in tied)}" if tied else ""))
        at = ""
        if f"{criterion}_applied_at_failure" in facts:
            at = f"{number(facts[f'{criterion}_applied_at_failure'])} {facts['applied_unit']}"
            if facts["control"] != "force":
                at += f", {number(facts[f'{criterion}_reaction_at_failure'])} {facts['force_unit']} at {facts['reaction_set']}"
            at += "; "
        if facts.get("followed"):  # the answer does not scale: the failure index at the loads applied, and the share of them at failure when reached
            index = number(facts[f"{criterion}_index"])
            if f"{criterion}_percent_at_failure" in facts:
                text = (f"By the {name} criterion the laminate fails before the applied loading is reached, in {facts['basis']}: {who} reaches its "
                        f"limit first, at {where}, by {mode}, at about {number(facts[f'{criterion}_percent_at_failure'])} % of the applied loading "
                        f"(between the levels at {number(facts[f'{criterion}_percent_before'])} % and {number(facts[f'{criterion}_percent_after'])} %); "
                        f"its failure index at the applied loading is {index}. No ply damage is modelled, so the stresses shown at the applied "
                        "loading are those of a laminate with every ply whole.")
            elif facts[f"{criterion}_fails"]:
                text = (f"By the {name} criterion the laminate fails at the applied loading, in {facts['basis']}: {who}, at {where}, by {mode}, has a "
                        f"failure index of {index}.")
            else:
                text = (f"By the {name} criterion the laminate {holds} at the applied loading, in {facts['basis']}: the failure index is {index}, largest "
                        f"in {who}, at {where}, by {mode}.")
        elif facts[f"{criterion}_fails"]:
            text = (f"By the {name} criterion the laminate fails at the applied loading, in {facts['basis']}: {who} fails first, at {where}, by {mode}, "
                    f"at {number(factor)} of {loads} ({at}failure index {number(facts[f'{criterion}_index'])}); the stresses shown are those of a "
                    "linear model past that point.")
        else:
            text = (f"By the {name} criterion the laminate {holds} at the applied loading, in {facts['basis']}: the first ply to fail would be {who}, at "
                    f"{where}, by {mode}, at {number(factor)} times {loads} ({at}failure index {number(facts[f'{criterion}_index'])}).")
        if facts[f"{criterion}_touches_grip"]:
            text += " That element touches a gripped tab, where the stress is not expected to settle as the mesh is refined: read it as first damage at the grip."
        if facts.get(f"{criterion}_touches_held") and "plate_settled" not in facts:  # a run that refined the plate's mesh says how it did instead
            text += " " + held_sentence(bool(facts.get(f"{criterion}_at_held_corner")), "That element")
        out.append(text)
    out.extend(hole_sentences(facts))
    out.extend(bend_sentences(facts))
    out.extend(plate_sentences(facts))
    if len(ordered) > 1:
        out.append(f"The earliest of the criteria is {CRITERION.get(ordered[0], ordered[0])}.")
    if "outside_criterion" in facts:
        outside_name = CRITERION.get(facts["outside_criterion"], facts["outside_criterion"])
        out.append((f"Outside {facts['basis']}, the {outside_name} failure index is higher, {number(facts['outside_index'])} at the applied loading"
                    if "outside_index" in facts else
                    f"Outside {facts['basis']}, {outside_name} is reached earlier, at {number(facts['outside_factor'])} times {loads}")
                   + f", at element {facts['outside_element']}, {facts['outside_place']}"
                   + (": the clamped edge of a grip, where the stress grows as the mesh is refined, so it is reported apart from the answer."
                      if facts["outside_touches_grip"] else
                      ": inside the stand-off from a tab line, where the corner of the grip sets the stress and it grows as the mesh is refined, "
                      "so it is reported apart from the answer." if facts.get("outside_near_tab") else "."))
    return out + stand_off_sentences(facts) + context + method_sentences(facts)


def stand_off_sentences(facts: dict[str, Any]) -> list[str]:
    """Where the gauge section is read (ADR-0108); none for a result without one."""
    if "gauge_stand_off" not in facts:
        return []
    return [f"The gauge section is read at least {number(facts['gauge_stand_off'])} {facts['length_unit']} from each tab line, a quarter of the "
            f"{facts['gauge_stand_off_of']}, the same distance on every mesh."]


def whole_model_sentences(facts: dict[str, Any]) -> list[str]:
    """The whole model's largest ply stresses that are higher than the gauge section's, for a result with no criterion: nothing else then
    says that a stress is higher outside it, as `outside_earlier` does for a criterion. None when no stress is higher."""
    higher = [(name, pick) for name, pick in EXTREME_WORDS
              if abs(facts.get(f"whole_{name}_{pick}", 0.0)) > abs(facts.get(f"ext_{name}_{pick}", 0.0))]
    if facts["isotropic"] or not higher:
        return []
    return [f"In {BASIS_WORDS['whole']}, the elements at the grips included, {_extremes_said(facts, 'whole', higher)}, higher than in "
            f"{BASIS_WORDS['gauge']}; at the clamped edge of a grip a stress grows as the mesh is refined."]


def _extremes_said(facts: dict[str, Any], prefix: str, found: list[tuple[str, str]]) -> str:
    """Each of the largest stresses `found` with its value, ply, face, element and place."""
    L = facts["length_unit"]
    return "; ".join(f"{EXTREME_WORDS[(name, pick)]} is {number(facts[key])} {facts['stress_unit']} in ply {facts[f'{key}_ply']} "
                     f"({number(facts[f'{key}_angle'])} degrees){_face(facts[f'{key}_face'])} at element {facts[f'{key}_element']} "
                     f"({number(facts[f'{key}_x'])}, {number(facts[f'{key}_y'])} {L})"
                     for name, pick in found if (key := f"{prefix}_{name}_{pick}"))


def hole_sentences(facts: dict[str, Any]) -> list[str]:
    """What an open-hole coupon's result says of its hole: how the run's study of the hole's rows ended (ADR-0030 amendment 13), on the
    answer's factor, or with no criterion on the peak stress at the hole, which it then gives (amendment 14); on a quick solve, the
    laminate's peak against the largest the rows as built are measured for (amendment 12). Empty for any other coupon."""
    if "hole_settled" not in facts:
        if not facts.get("hole_peak_beyond") or not facts["criteria"]:
            return []
        return [f"Beside the hole this laminate's stress peaks at {number(facts['hole_peak'])} times the far stress, past the "
                f"{number(facts['hole_peak_measured'])} the mesh round the hole is measured for: a peak this sharp is read low there, so the "
                "factor can read high and whether the laminate holds is not known from this mesh; where a ply fails at the applied loading "
                "it fails all the same."]
    meshes = f"{facts['hole_meshes']} meshes, from {facts['hole_first_nodes']} to {facts['hole_nodes']} nodes round the hole"
    ring = ring_sentence(facts)
    if ring and not facts["hole_settled"]:  # the rows settled, a wider ring did not let them (amendment 15)
        what = "the peak stress at the hole" if facts.get("hole_on") == "peak" else "the answer"
        unknown = ("it is not known from this mesh, and the stresses beside the hole read low." if facts.get("hole_on") == "peak" else
                   "whether the laminate holds is not known from this mesh." if facts["hole_not_known"] else
                   "a ply fails at the applied loading, and each finer mesh and the wider ring lowered the factor, so it fails all the same.")
        return [f"The mesh round the hole was refined until {what} settled, {meshes}, but {ring}: {unknown}"]
    if facts.get("hole_on") == "peak":
        S = facts["stress_unit"]
        out = [f"The peak stress at the hole is {number(facts['hole_edge'])} {S}: the laminate's stress along the hole's edge, its plies' "
               "mean through the thickness."] if "hole_edge" in facts else []
        if facts["hole_settled"]:
            out.append(f"With no failure criterion, the mesh round the hole was refined until the peak stress at the hole settled: {meshes}, the "
                       f"error left estimated at {number(facts['hole_left'])} %" + (f"; {ring}" if ring else "") + ". It is a stress, not a strength.")
        else:
            out.append(f"With no failure criterion, the mesh round the hole was refined to the finest the element limit allows, {meshes}, and the "
                       f"peak stress at the hole did not settle (on the last meshes {', '.join(number(v) for v in facts['hole_series'])} {S}): "
                       "it is not known from this mesh, and the stresses beside the hole read low.")
        return out
    if facts["hole_settled"]:
        return [f"The mesh round the hole was refined until the answer settled: {meshes}, the error left estimated at "
                f"{number(facts['hole_left'])} %" + (f"; {ring}" if ring else "") + "."]
    return [f"The mesh round the hole was refined to the finest the element limit allows, {meshes}, and the answer did not settle "
            f"(the factor on the last meshes {', '.join(number(v) for v in facts['hole_series'])}): "
            + ("whether the laminate holds is not known from this mesh." if facts["hole_not_known"] else
               "a ply fails at the applied loading, and each finer mesh lowered the factor, so it fails all the same.")]


def ring_sentence(facts: dict[str, Any]) -> str | None:
    """How the ringed mesh round an open-hole coupon's hole was checked (ADR-0030 amendment 15), as a clause: widened and held, held as
    built, moved past the mark, or not checked within the element limit. None where the study made no check of it."""
    if "hole_ring_held" not in facts:
        return None
    built, used, checked, moved = facts["hole_ring_built"], facts["hole_ring"], facts["hole_ring_checked"], facts["hole_ring_moved"]
    if facts["hole_ring_held"] is None:
        return f"a refined ring round the hole of {number(checked)} radii, to check the one of {number(used)}, would pass the element limit"
    if checked is None:
        widened = f"its refined ring widened from {number(built)} to {number(used)} hole radii, " if built != used else ""
        return f"{widened}the refined ring round the hole reaches the plate's sides, so no wider ring could check it"
    if not facts["hole_ring_held"]:
        return f"a refined ring round the hole of {number(checked)} radii, not {number(used)}, still moved it {number(moved)} %"
    if built != used:
        return (f"its refined ring widened from {number(built)} to {number(used)} hole radii, since a wider ring moved it, and one of "
                f"{number(checked)} radii moved it {number(moved)} %")
    return f"a refined ring round the hole of {number(checked)} radii, not {number(used)}, moved it {number(moved)} %"


def bend_sentences(facts: dict[str, Any]) -> list[str]:
    """What a bending coupon's result says of its run's study of the mesh (ADR-0030 amendment 16): that the mesh was refined until the
    answer and the bend settled, with how many meshes and the error left, or that it did not settle within the element limit, with the
    factor on the last meshes, and whether the laminate holds is then not known (a ply that fails with the factor falling at every finer
    mesh fails all the same). With no criterion the answer settled is the largest sigma_1 on the loading nose's line. Empty for any other
    coupon, and for a quick solve, which has no study."""
    if "bend_settled" not in facts:
        return []
    bend = "the force the loading nose carries" if facts["bend_of"] == "force" else "the deflection under the loading nose"
    meshes = f"{facts['bend_meshes']} meshes, from {facts['bend_first_elements']} to {facts['bend_elements']} elements"
    if facts.get("bend_on") == "peak":
        S = facts["stress_unit"]
        if facts["bend_settled"]:
            return [f"With no failure criterion, the mesh was refined until the largest sigma_1 on the loading nose's line and {bend} settled: "
                    f"{meshes}, the error left estimated at {number(facts['bend_left'])} %. It is a stress, not a strength."]
        return [f"With no failure criterion, the mesh was refined to the finest the element limit allows, {meshes}, and the largest sigma_1 on "
                f"the loading nose's line and {bend} did not both settle (sigma_1 on the last meshes "
                f"{', '.join(number(v) for v in facts['bend_series'])} {S}): it is not known from this mesh."]
    if facts["bend_settled"]:
        return [f"The mesh was refined until the answer and {bend} settled: {meshes}, the error left estimated at {number(facts['bend_left'])} %."]
    return [f"The mesh was refined to the finest the element limit allows, {meshes}, and the answer and {bend} did not both settle (the "
            f"factor on the last meshes {', '.join(number(v) for v in facts['bend_series'])}): "
            + ("whether the laminate holds is not known from this mesh." if facts["bend_not_known"] else
               "a ply fails at the applied loading, and each finer mesh lowered the factor, so it fails all the same.")]


def plate_sentences(facts: dict[str, Any]) -> list[str]:
    """What a plate's result says of its run's study of the mesh (ADR-0030 amendment 17): that the mesh was refined until the answer and
    the largest deflection settled, with how many meshes and the error left; that the answer keeps moving at a corner of the supports,
    where the model's stress has no finite value (ADR-0108 amendment 8), so it is not known from this model while the deflection settled;
    or that it did not settle within the element limit elsewhere, with the series and whether it is not known from this mesh (or a ply
    fails all the same). With no criterion the answer settled is the largest sigma_1 over the plate. Empty for any other model, and for a
    quick solve, which has no study."""
    if "plate_settled" not in facts:
        return []
    meshes = f"{facts['plate_meshes']} meshes, from {facts['plate_first_elements']} to {facts['plate_elements']} elements"
    peak = facts.get("plate_on") == "peak"
    what = "the largest sigma_1 over the plate" if peak else "the answer"
    if facts["plate_settled"]:
        return [f"{'With no failure criterion, the' if peak else 'The'} mesh was refined until {what} and the plate's largest deflection settled: "
                f"{meshes}, the error left estimated at {number(facts['plate_left'])} %." + (" It is a stress, not a strength." if peak else "")]
    series = (f"{'sigma_1' if peak else 'the factor'} on the last meshes {', '.join(number(v) for v in facts['plate_series'])}"
              + (f" {facts['stress_unit']}" if peak else ""))
    if facts.get("plate_corner"):
        where = facts.get("plate_where")
        near = f" near ({number(where[0])}, {number(where[1])} {facts['length_unit']})" if where else ""
        deflection = (f"the largest deflection settled (the error left estimated at {number(facts['plate_deflection_left'])} %)"
                      if facts.get("plate_deflection_left") is not None else "the largest deflection is read as solved")
        return [f"The mesh was refined to the finest the element limit allows, {meshes}: {deflection}, but {what} keeps "
                f"{'rising' if peak else 'falling'} at a corner of the supports{near} ({series}). The stress at such a corner has no finite "
                f"value in this plate model, so {'it' if peak else 'whether the laminate holds'} is not known from this model: what the real "
                "support does at that corner decides it."]
    return [f"The mesh was refined to the finest the element limit allows, {meshes}, and {what} and the largest deflection did not both settle "
            f"({series}): " + ("it is not known from this mesh." if peak else "whether the laminate holds is not known from this mesh."
                                if facts["plate_not_known"] else "a ply fails at the applied loading, and each finer mesh lowered the factor, so it fails all the same.")]


def followed_sentences(facts: dict[str, Any]) -> list[str]:
    """What a followed plate's result says of how it was solved (ADR-0142): by which solver and in how many levels, that its answer does not
    scale with the load, and what a linear solve of the same plate gives beside it. The page shows these sentences, so the solver is the
    reference solver, as the page names it everywhere (ADR-0091)."""
    out = [f"The plate's shape was followed as the load rose (nonlinear geometry), in {facts['followed_levels']} levels of the load, by the "
           "reference solver alone: no second solver checks this answer. Each ply's stress and failure index come from the strains it found, by "
           "the same ply law as a linear solve.",
           "Such an answer does not scale with the load: the loading at first-ply failure is found by raising the loads, not by a factor."]
    if "followed_change_percent" in facts:
        out.append(f"A linear solve of the same plate gives a largest displacement of {number(facts['followed_linear_displacement'])} "
                   f"{facts['length_unit']}: following the shape makes it {number(facts['followed_change_percent'])} % {facts['followed_change']}.")
    return out


SHEAR_LISTED = 12  # a bending coupon's sentence lists the shear at each interface up to this many interfaces; past it, the largest alone


def flexure_sentence(facts: dict[str, Any]) -> str:
    """A bending coupon on its centre line (ADR-0089 amendment 10): the deflection and the two outer faces' stresses, each in its ply's fibre
    axes, read on the line itself rather than at an element's centre, as a flexure test reports them; then the shear stress between the
    plies halfway along each shear span, the largest and, while there are few, each interface's."""
    S, L = facts["stress_unit"], facts["length_unit"]

    def face(side: str, words: str) -> str:
        return (f"the {words} face (ply {facts[f'flex_{side}_ply']}, {number(facts[f'flex_{side}_angle'])} degrees) carries sigma_1 = "
                f"{number(facts[f'flex_{side}_S11'])} {S} along the fibres, sigma_2 = {number(facts[f'flex_{side}_S22'])} {S} across them and "
                f"tau_12 = {number(facts[f'flex_{side}_S12'])} {S}")

    said = (f"On the coupon's centre line {facts['flex_place']} ({number(facts['flex_x'])} {L} across, {number(facts['flex_y'])} {L} along), the "
            f"deflection is {number(facts['flex_deflection'])} {L}; {face('bottom', 'bottom')}; {face('top', 'top')}.")
    line = [(name, pick) for name, pick in EXTREME_WORDS if name == "S11" and f"flex_line_{name}_{pick}" in facts]
    if line:  # the line itself, across the whole width, where the strength check reads it too (ADR-0085 amendment 4): the stress along
        # the fibres, which the moment drives; the rest of the line's extremes are in the summary, and the strength check reads them all
        said += (" Along the loading nose's line, across the whole width and read from the elements either side of it, as the strength "
                 "check reads it: "
                 + "; ".join(f"{EXTREME_WORDS[(name, pick)]} is {number(facts[f'flex_line_{name}_{pick}'])} {S} in ply "
                             f"{facts[f'flex_line_{name}_{pick}_ply']} ({number(facts[f'flex_line_{name}_{pick}_angle'])} degrees)"
                             f"{_face(facts[f'flex_line_{name}_{pick}_face'])} at ({number(facts[f'flex_line_{name}_{pick}_x'])}, "
                             f"{number(facts[f'flex_line_{name}_{pick}_y'])} {L})" for name, pick in line) + ".")
    if "flex_shear_max" not in facts:
        return said
    said += (f" {facts['flex_shear_place'][:1].upper() + facts['flex_shear_place'][1:]} ({number(facts['flex_shear_y_left'])} and "
             f"{number(facts['flex_shear_y_right'])} {L} along), the shear stress between the plies in the length-thickness plane is largest "
             f"between plies {facts['flex_shear_max_below']} and {facts['flex_shear_max_above']} (z = {number(facts['flex_shear_max_z'])} {L}), "
             f"{number(facts['flex_shear_max'])} {S} at {number(facts['flex_shear_max_y'])} {L}")
    listed = [k for k in range(1, int(facts["flex_shear_count"]) + 1) if f"flex_shear_{k}_left" in facts]
    if not listed:
        return said + "."
    each = "; ".join(f"between plies {facts[f'flex_shear_{k}_below']} and {facts[f'flex_shear_{k}_above']} (z = {number(facts[f'flex_shear_{k}_z'])} "
                     f"{L}), {number(facts[f'flex_shear_{k}_left'])} and {number(facts[f'flex_shear_{k}_right'])} {S}" for k in listed)
    return said + f". At each interface, at the two places in turn: {each}."


def interface_words(below: int, above: int, top_ply: int, z: float) -> str:
    """Where an interface between two plies stands, in words (ADR-0102 amendment 9): plies are counted from the bottom face, ply 1 at
    the bottom and `top_ply` at the top, and z is measured up from the mid-plane. Empty for an interface inside the laminate that is
    none of these."""
    said = []
    if above == top_ply:
        said.append(f"under the top ply ({top_ply})")
    if below == 1:
        said.append("over the bottom ply (1)")
    if abs(z) < 1e-9:
        said.append("at the mid-plane")
    return " and ".join(said)


def ply_stress_sentence(facts: dict[str, Any]) -> str:
    """The largest stresses: each ply's in its own fibre axes, or an isotropic material's along and across the coupon (ADR-0075)."""
    if facts["isotropic"]:
        return ("The largest stresses, along and across the coupon, are "
                + ", ".join(f"{ISOTROPIC_WORDS[name]} = {number(facts[f'max_{name}'])} {facts['stress_unit']}{_face(facts[f'max_{name}_face'])} "
                            f"at element {facts[f'max_{name}_element']}" for name in ("S11", "S22", "S12"))
                + "; these are element centroids.")
    found = [(name, pick) for name, pick in EXTREME_WORDS if f"ext_{name}_{pick}" in facts]
    if found:  # on the answer's basis, tension and compression apart (ADR-0085)
        return (f"In {facts.get('ext_basis', facts['basis'])}, each ply in its own fibre axes: {_extremes_said(facts, 'ext', found)}; these are "
                "element centroids in the ply's axes.")
    return ("The largest ply stresses, each in its own ply's fibre axes, are "
            + ", ".join(f"{STRESS_WORDS[name]} = {number(facts[f'max_{name}'])} {facts['stress_unit']} in ply {facts[f'max_{name}_ply']} "
                        f"({number(facts[f'max_{name}_angle'])} degrees){_face(facts[f'max_{name}_face'])} at element {facts[f'max_{name}_element']}"
                        for name in ("S11", "S22", "S12"))
            + "; these are element centroids in the ply's axes.")


def method_sentences(facts: dict[str, Any]) -> list[str]:
    """The test standard's quantities, as the standard computes them from a test, every number from the facts (ADR-0072); none without them."""
    if "tm_area" not in facts:
        return []
    L, S = facts["length_unit"], facts["stress_unit"]
    out = [f"{'As ' + facts['standard'] + ' reduces a test' if facts['standard'] else 'As a test is reduced'}: the {facts['tm_area_name']} is {number(facts['tm_area'])} {facts['area_unit']} ({number(facts['tm_width'])} by "
           f"{number(facts['tm_thickness'])} {L}), so the force along the coupon, {number(facts['tm_force'])} {facts['force_unit']}, is a stress of "
           f"{number(facts['tm_stress'])} {S}."]
    if "tm_net_area" in facts:
        times = f", {number(facts['tm_net_over_gross'])} times the one on the gross area" if "tm_net_over_gross" in facts else ""
        out.append(f"Through the hole the net area is {number(facts['tm_net_area'])} {facts['area_unit']}, a net stress of {number(facts['tm_net_stress'])} {S}{times}; "
                   f"the width is {number(facts['tm_width_to_hole'])} hole diameters and the hole {number(facts['tm_hole_to_thickness'])} thicknesses.")
    if "tm_strain" in facts:
        theory = "the material's own value" if facts["tm_isotropic"] else "laminate theory"
        text = (f"The {facts['tm_device']} over {number(facts['tm_gauge_length'])} {L} reads {number(facts['tm_strain'])} microstrain, so the {facts['tm_modulus_name']} "
                f"between {number(facts['tm_chord_from'])} and {number(facts['tm_chord_to'])} microstrain is {number(facts['tm_modulus'])} {facts['modulus_unit']} "
                f"({theory} gives {number(facts['tm_modulus_theory'])} {facts['modulus_unit']})")
        if "tm_poisson" in facts:
            text += f", and Poisson's ratio is {number(facts['tm_poisson'])} ({theory}: {number(facts['tm_poisson_theory'])})"
        out.append(text + "; a linear model gives the same slope over any range.")
    if "tm_fpf_stress" in facts:
        net = f" ({number(facts['tm_fpf_net_stress'])} {S} on the net area)" if "tm_fpf_net_stress" in facts else ""
        out.append(f"By {CRITERION.get(facts['tm_fpf_criterion'], facts['tm_fpf_criterion'])} in {facts['tm_fpf_basis']}, the first ply fails at a "
                   f"{'gross stress' if facts['tm_area_name'] == 'gross area' else 'stress on the ' + facts['tm_area_name']} "
                   f"of {number(facts['tm_fpf_stress'])} {S}{net}: a first-ply-failure stress, not the ultimate strength the standard takes at the "
                   "maximum force of a test, which a linear model cannot give.")
    return out


def setup_sentences(checklist: dict[str, Any]) -> list[str]:
    """What the setup check says, one sentence per item that has been judged."""
    items = checklist["items"]
    blocked = [item for item in items if item["state"] in ("fail", "missing")]
    warned = [item for item in items if item["state"] == "warn"]
    if blocked:
        head = (f"The setup is blocked: {len(blocked)} item{'s' if len(blocked) != 1 else ''} need{'s' if len(blocked) == 1 else ''} input "
                f"({', '.join(item['label'].lower() for item in blocked)}).")
    else:
        head = "The setup is ready to solve" + (f", with {len(warned)} warning{'s' if len(warned) != 1 else ''}." if warned else ".")
    out = [head]
    for item in items:
        if item["state"] == "pending":
            continue
        if item["state"] in ("fail", "missing"):
            out.append(f"{item['label']} needs attention: {item['message']}" + (f" (rows: {', '.join(item['rows'])})." if item["rows"] else "."))
        elif item["state"] == "warn":
            out.append(f"Warning, {item['label'].lower()}: {item['message']}.")
        else:
            out.append(f"{item['label']}: {item['message']}.")
    return out


def numbers_in(text: str) -> list[str]:
    """Every number token in a text, as written: what a guard checks against the facts."""
    return NUMBER.findall(text)


def explanation(summary: dict[str, Any], coupon: dict[str, Any], units: str, labels: dict[str, str], checklist: dict[str, Any] | None = None) -> dict[str, Any]:
    """The template's explanation of a result: the facts, the sentences, and the setup's sentences when the checklist is given."""
    facts = fact_sheet(summary, coupon, units, labels)
    return {"writer": "template", "facts": facts, "sentences": result_sentences(facts),
            "setup_sentences": setup_sentences(checklist) if checklist is not None else []}
