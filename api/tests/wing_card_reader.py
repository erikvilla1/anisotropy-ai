"""Reads a wing's run card back into numbers with units of its own, and holds it to the records a solver is given (`wing_from_dict`): shared by
`test_wing_run_card.py` and the approvals of `test_planner_kinds.py`. It uses none of the card's own words or factors."""

import re

from pydantic import BaseModel

SI = {"m": 1, "mm": 1e-3, "in": 0.0254, "ft": 0.3048, "N": 1, "lb": 4.4482216152605, "GPa": 1e9, "MPa": 1e6, "Msi": 6.894757293168e9, "ksi": 6.894757293168e6,
      "kg/m³": 1, "lb/in³": 0.45359237 / 0.0254**3, "m/s": 1, "km/h": 1 / 3.6, "kt": 1852 / 3600, "mph": 0.44704, "ft/s": 0.3048, "%": 0.01, "m²": 1, "in²": 0.0254**2, "": 1}
SKIN, WEB, CAP, RIB = "Skins, upper and lower", "Spar webs, front and rear", "Spar caps, all four", "Ribs, all"
PARTS = {"skin": SKIN, "spar": WEB, "spar_caps": CAP, "rib": RIB}
NUMBER = r"(−?\d+(?:\.\d+)?(?:e[+−-]?\d+)?)"
# each number of the records: the row it stands in and the words before it there
LABELS = {
    "geometry.half_span_m": ("Shape", "half span"), "geometry.chord_m": ("Shape", "chord"), "geometry.front_spar": ("Shape", "front spar at"),
    "geometry.rear_spar": ("Shape", "rear spar at"), "aerodynamics.aerodynamic_center": ("Airfoil data", "aerodynamic center at"),
    "aerodynamics.pitching_moment_coefficient": ("Airfoil data", "pitching moment coefficient"), "aerodynamics.lift_curve_slope_per_rad": ("Airfoil data", "lift curve slope"),
    "design_rules.min_share": ("Design rules", "at least"), "design_rules.max_in_a_row": ("Design rules", "at most (?=\\d+ plies of one angle)"),
    "design_rules.drop_ratio": ("Design rules", "a run-out of"), "design_rules.max_dropped": ("Design rules", "at most (?=\\d+ plies ending)"),
    "spar_caps.front_width_m": (CAP, "front width"), "spar_caps.rear_width_m": (CAP, "rear width"),
    "material.ply_thickness_m": ("Ply material", "ply thickness"), "material.density_kg_m3": ("Ply material", "density"),
    **{f"material.lamina.{k}": ("Ply material", k) for k in ("E1", "E2", "G12", "nu12")},
    **{f"material.lamina.strengths.{k}": ("Ply material", k) for k in ("F1t", "F1c", "F2t", "F2c", "F6")},
    **{f"material.lamina.strain_limits.{k}": ("Strength check", f"strain limit from the strengths {k}") for k in ("eps1t", "eps1c", "eps2t", "eps2c", "gamma12")},
    "envelope.gross_weight_N": ("Flight loads", "gross weight"), "envelope.positive_load_factor": ("Flight loads", "load factor up"),
    "envelope.negative_load_factor": ("Flight loads", "load factor down"), "envelope.ultimate_factor": ("Strength check", "ultimate factor"),
    "envelope.proof_factor": ("Strength check", "proof factor"), "envelope.f12_star": ("Strength check", "f12\\*"),
    **{f"envelope.speeds.{k}": ("Speeds", words) for k, words in {
        "stall_flaps": "stall with flaps", "stall_clean": "stall clean", "cruise": "cruise", "dive": "dive", "flutter": "flutter", "positive_maneuver": "positive maneuver",
        "negative_maneuver": "negative maneuver"}.items()},
    "envelope.gust.cruise_gust_speed_m_s": ("Gusts", "gust at cruise"), "envelope.gust.dive_gust_speed_m_s": ("Gusts", "gust at dive"),
    "envelope.gust.lift_curve_slope_per_rad": ("Gusts", "lift curve slope"), "envelope.gust.wing_area_m2": ("Gusts", "wing area"),
    "envelope.aileron.span_start_m": ("Aileron", "starts at"), "envelope.aileron.span_end_m": ("Aileron", "ends at"),
    **{f"envelope.aileron.{way}_delta_{k}": ("Aileron", f"{words} change {way}") for way in ("down", "up") for k, words in (("cl", "lift"), ("cm", "moment"))},
    "envelope.aileron.roll_pull_up_fraction": ("Aileron", "rolling pull-up at"),
}
LISTS = {"geometry.rib_stations_m": ("Shape", r"ribs (?:every [^,]+, so )?at (.+?) (m|in) from the root"), "envelope.altitudes_m": ("Flight loads", r"altitudes (.+?) (m|ft)(?:, |$)")}
WORDED = {"geometry.airfoil.name": "Shape", "material.name": "Ply material", "envelope.airspeed": "Flight loads"}
CRITERION = {"max_stress": "maximum stress", "tsai_wu": "Tsai-Wu", "tsai_hill": "Tsai-Hill", "hashin": "Hashin"}
# no number of a run: a title, where a value was printed, and what the airfoil row says by its name
NAMES = {"name", "material.strength_citation", "material.strength_sources", "geometry.airfoil.naca", "material.strength_dataset", "material.strength_basis"}


def rows_of(card: dict) -> dict[str, str]:
    """Each row's words as a reader has them: a changed value as it will be, never as it was."""
    out: dict[str, str] = {}
    for what, words in [(c["what"], c["now"]) for c in card["changes"]] + [(r["what"], v) for r in (*card["worked_at"], *card["rest"]) for v in r["values"]]:
        words = (words or "").replace("; ", ", ")  # a semicolon only sets a value that lists things of its own apart from the next
        out[what] = f"{out[what]}, {words}" if what in out else words
    return out


def _leaves(record: BaseModel, path: str = ""):
    for name in type(record).model_fields:
        value = getattr(record, name)
        if isinstance(value, BaseModel):
            yield from _leaves(value, f"{path}{name}.")
        else:
            yield f"{path}{name}", value


def _near(read: str, unit: str, value: float) -> bool:
    return abs(float(read.replace("−", "-")) * SI[unit] - value) <= 1e-5 * abs(value) + 1e-12


def _stack_at(layup, x: float) -> list[float]:
    return list(next((z.half_stack_deg for z in layup.zones if z.start <= x < z.end), layup.half_stack_deg))


def wrong_in(card: dict, stated, envelope) -> tuple[list[str], int]:
    """What of the records the card does not say, or says otherwise, and how many values were compared."""
    rows, wrong, n = rows_of(card), [], 0
    for part, what in PARTS.items():
        held, words = getattr(stated, part), rows.get(what, "")
        n += 1
        if held is None:
            wrong += [] if words == "None" or words == "none" else [part]
            continue
        layup = getattr(held, "layup", held)
        stretches = re.findall(r"\[([^\]]+)\]s, (\d+) plies \((\d+) on each side of the middle\), (?:along the whole half span|from (\S+) % to (\S+) % of the half span)", words)
        covered = 0.0
        for stack, plies, each, start, end in stretches:
            angles, a, b = [float(x.replace("−", "-")) for x in stack.split("/")], float(start or 0) / 100, float(end or 100) / 100
            right = abs(a - covered) < 1e-6 and 2 * int(each) == int(plies) == 2 * len(angles)
            wrong += [] if right and all(_stack_at(layup, a + (b - a) * k / 50 + 1e-9) == angles for k in range(50)) else [f"{part} {start}-{end}"]
            covered = b
        wrong += [] if abs(covered - 1) < 1e-6 else [f"{part} does not reach the tip"]
        core = [] if not layup.core_thickness_m else [("core", " thick", layup.core_thickness_m), ("core density", "", layup.core_density_kg_m3)] + (
            [] if layup.core is None else [("core modulus", "", layup.core.modulus_Pa), ("core shear modulus", "", layup.core.shear_modulus_Pa), ("core shear strength", "", layup.core.shear_strength_Pa)])
        wrong += [] if core or "no core" in words.lower() else [f"{part} core"]
        for label, after, value in core:
            n += 1
            found = re.search(rf"(?i:(?:^|, ){label}) {NUMBER} (\S+?){after}(?:, |$)", words)
            wrong += [] if found and _near(*found.groups(), value) else [f"{part} {label}"]
    for path, value in [*_leaves(stated), *((f"envelope.{p}", v) for p, v in _leaves(envelope)), *((f"material.{p}", v) for p, v in _leaves(stated.skin.material))]:
        if path.split(".")[0] in ("skin", "spar", "rib") or path.startswith("spar_caps.layup") or path in NAMES or path == "spar_caps":
            continue
        n += 1
        if path in LABELS and value is not None:
            what, label = LABELS[path]
            found = re.search(rf"(?i:(?:^|, ){label}) ?{NUMBER}(?: ?(%|[a-zA-Z][\w/³²]*))?", rows.get(what, ""))
            unit = (found.group(2) or "") if found else ""
            ok = bool(found) and _near(found.group(1), unit if unit in SI else "", value)
        elif path in LISTS and value:
            what, form = LISTS[path]
            found = re.search(f"(?i:{form})", rows.get(what, ""))
            read = re.split(", | and ", found.group(1)) if found else []
            ok = len(read) == len(value) and all(_near(r, found.group(2), v) for r, v in zip(read, value))
        elif path in WORDED:
            ok = str(value).lower() in rows.get(WORDED[path], "").lower()
        elif path == "envelope.criterion":
            ok = f"{CRITERION[value]} criterion".lower() in rows.get("Strength check", "").lower()
        elif path in ("geometry.airfoil.upper", "geometry.airfoil.lower"):
            ok = not value or f"{path.rsplit('.', 1)[1]} surface through {len(value)} points" in rows.get("Shape", "").lower()
        else:  # a value the records leave empty: said to be none, or a field this reader must be taught
            ok = value is None or value == ()
        wrong += [] if ok else [f"{path} = {value}: {rows.get(LABELS.get(path, ('',))[0], '')[:80]}"]
    return wrong, n
