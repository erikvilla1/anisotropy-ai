"""The bank of the reading of a plate problem (`tests/assistant-questions/plate-reading.json`, ADR-0232), graded by code field by field.
A question is a statement as an engineer might paste it; what is wanted (`live.reading`) is what each of the eight fields should hold,
or what should be marked in it as assumed, missing or in doubt. A field the bank wants nothing of is not graded; a question that wants
nothing at all is no plate, and must be told so. A value given with no
mark where the bank wants a mark is a miss, and so is a value that is not the statement's. `scripts/assistant-live.py --features
plate-reading` asks the real model; `--readings FILE` there reads the statements of another file of this shape, one with no `reading`
printed for a person to grade."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BANK = ROOT / "tests" / "assistant-questions" / "plate-reading.json"
FEATURE = "plate-reading"
ROUTE = "read"
WITHIN = 0.002  # of the value: a statement's own digits, converted


def bank(path: Path = BANK) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def questions(path: Path = BANK) -> list[dict[str, Any]]:
    return [{"page": "workspace", "route": ROUTE, **question, "id": f"{FEATURE}#{n}", "feature": FEATURE} for n, question in enumerate(bank(path)["questions"], 1)]


def as_got(planned: Any) -> dict[str, Any]:
    """What `statement_reader.make_reading` answered, as it is graded and shown."""
    change = planned.steps[0]["change"] if planned.steps else None
    return {"state": planned.state, "reason": planned.reason, "writer": planned.writer, "reading": change and change["reading"], "raw": change and change["raw"]}


def _near(want: float, got: Any) -> bool:
    return got is not None and abs(float(got) - want) <= WITHIN * max(abs(want), 1e-12)


def _size(want: dict[str, Any], setup: dict[str, Any]) -> list[str]:
    out = []
    for key, mm in want.items():
        if key in ("x_mm", "y_mm"):
            had = (setup.get(key[0]) or {}).get("si")
            if not _near(mm / 1000, had):
                out.append(f"{key[0]} is {had} m, not {mm} mm")
        elif key == "sides_mm":  # both sides, whichever is x
            had = sorted(float((setup.get(a) or {}).get("si") or 0) for a in ("x", "y"))
            if not all(_near(a / 1000, b) for a, b in zip(sorted(mm), had, strict=True)):
                out.append(f"the sides are {had} m, not {mm} mm")
        elif key == "thickness_mm":
            if not _near(mm / 1000, (setup.get("thickness") or {}).get("si")):
                out.append(f"the thickness is {setup.get('thickness')}, not {mm} mm")
        elif key == "ply_mm":
            had = sorted(float(p["si"]) for p in setup.get("ply_thickness", []) if p["si"])
            if not had or not all(any(_near(w / 1000, h) for h in had) for w in (mm if isinstance(mm, list) else [mm])):
                out.append(f"the ply thickness is {had} m, not {mm} mm")
        elif key == "holes":  # how many there are
            had = (setup.get("holes") or {}).get("count", 0)
            if had != mm:
                out.append(f"{had} holes are read, not {mm}")
        elif key in ("face_mm", "core_mm"):  # a sandwich's own layers
            had = ((setup.get("sandwich") or {}).get({"face_mm": "face_sheet", "core_mm": "core"}[key]) or {}).get("si")
            if not _near(mm / 1000, had):
                out.append(f"the {key.partition('_')[0]} is {had} m thick, not {mm} mm")
    return out


def _layup(want: dict[str, Any], setup: dict[str, Any]) -> list[str]:
    """Each layup wanted, bottom ply first, is among those read; `any_of` holds the readings that are all right."""
    had, of = [m["plies"] for m in setup.get("layups", [])], ["/".join(m["of"]) for m in setup.get("layups", [])]
    out = [f"no layup reads {'/'.join(plies)}: read {['/'.join(h) for h in had]}" for plies in (code.split("/") for code in want.get("plies", [])) if plies not in had]
    return out + [f"no layup's plies are of {names}: {of}" for names in want.get("of", []) if names not in of]


def _supports(want: dict[str, Any], setup: dict[str, Any]) -> list[str]:
    out = []
    had = setup.get("supports", [])
    for where, parts in want.get("held", {}).items():
        names = where.split("|")
        entry = next((h for h in had if h["where"] in names), None)
        if entry is None:
            out.append(f"no support is read at {where}: {[h['where'] for h in had]}")
            continue
        for part, value in parts.items():
            if entry[part] not in value.split("|"):
                out.append(f"{part} at {where} is {entry[part]}, not {value}")
    if len(had) > want.get("most", 9):
        out.append(f"{len(had)} supports are read")
    return out


def _loads(want: dict[str, Any], setup: dict[str, Any]) -> list[str]:
    out = []
    had = setup.get("loads", [])
    for load in want.get("are", []):
        kinds = load["quantity"].split("|")
        same = [h for h in had if h["quantity"] in kinds and load.get("component", h["component"]) == h["component"] and load.get("edge", h.get("edge")) == h.get("edge")
                and ("si" not in load or _near(load["si"], h["si"])) and ("sense" not in load or h["sense"] in load["sense"].split("|"))]
        if not same:
            out.append(f"no load reads {json.dumps(load)}")
    if "count" in want and len(had) != want["count"]:
        out.append(f"{len(had)} loads are read, not {want['count']}: {[(h['quantity'], h['component'], h['value'], h['unit']) for h in had]}")
    return out


def _places(want: dict[str, Any], setup: dict[str, Any]) -> list[str]:
    text = " ; ".join(" ".join(str(p[k]) for k in ("quote", "x", "y", "z", "unit")) for p in setup.get("places", [])).lower()
    return [f"no place says {words}: {text}" for words in want.get("say", []) if not any(w in text for w in words.lower().split("|"))]


def _asks(want: dict[str, Any], setup: dict[str, Any]) -> list[str]:
    had = [a["quantity"] for a in setup.get("asks", [])]
    out = [f"{kind} is not among what is asked: {had}" for kind in want.get("are", []) if not any(k in had for k in kind.split("|"))]
    for key in ("criterion", "safety"):
        named = [a.get(key) for a in setup.get("asks", [])]
        if key in want and want[key] not in named:
            out.append(f"the {key} asked for is {named}, not {want[key]}")
    if want.get("none") and had:
        out.append(f"{had} is read as asked, and the statement asks for nothing")
    measured = [a["quantity"] for a in setup.get("measured", [])]
    return out + [f"{kind} is not proposed as what was measured: {measured}" for kind in want.get("proposed", []) if not any(k in measured for k in kind.split("|"))]


def _material(want: dict[str, Any], setup: dict[str, Any]) -> list[str]:
    """Each property wanted, in SI, of the material the plies are made of or, under `core`, of the core."""
    out = []
    for of, key in (("ply", "values"), ("core", "core")):
        had: dict[str, list[Any]] = {}
        for entry in setup.get("material") or []:
            for role, value in entry["sizes"].items() if entry["of"] == of else ():
                had.setdefault(role, []).append(value["si"])
        if of == "ply" and "library" in want and want["library"] not in (names := [m.get("library") for m in setup.get("material") or []]):
            out.append(f"the library's material is {names}, not {want['library']}")
        if of == "ply" and "f12" in want and not _near(want["f12"], setup.get("f12")):
            out.append(f"f12* is {setup.get('f12')}, not {want['f12']}")
        out += [f"{of} {role} is {had.get(role)}, not {value}" for role, value in want.get(key, {}).items() if not any(_near(value, h) for h in had.get(role, []))]
    return out


def _codes(field: dict[str, Any]) -> list[str]:
    return [flag["code"] for flag in field["flags"]]


def field_faults(name: str, want: dict[str, Any], reading: dict[str, Any]) -> list[str]:
    """Why a field is not what the bank wants. `marked` lists the marks wanted, each a set of codes any of which will do; `or_marked`
    takes the field as right when it carries one of those marks, whatever its value; `state` is the field's own, where a value read and
    the same value assumed are not alike."""
    shown, setup = reading["fields"][name], reading["setup"]
    codes = _codes(shown)
    if any(code in codes for code in want.get("or_marked", "").split("|")):
        return []
    out = [f"it is not marked {wanted}: {codes}" for wanted in want.get("marked", []) if not any(code in codes for code in wanted.split("|"))]
    if name == "zero" and "along" in want and setup.get("zero") != want["along"]:
        out.append(f"0° is along {setup.get('zero')}, not {want['along']}")
    if "state" in want and shown["state"] not in want["state"].split("|"):
        out.append(f"it is {shown['state']}, not {want['state']}: {codes}")
    if want.get("clean") and shown["state"] in ("missing", "check"):
        out.append(f"it is marked with no reason: {codes}")
    checks = {"size": _size, "layup": _layup, "supports": _supports, "loads": _loads, "places": _places, "asks": _asks, "material": _material}
    return out + (checks[name](want, setup) if name in checks else [])


def graded(want: dict[str, Any], got: dict[str, Any] | None) -> dict[str, list[str]]:
    """Each field the bank wants something of, with why it is a miss; empty when it is right."""
    if got is None or got["reading"] is None:
        return {name: [f"no reading: {(got or {}).get('reason') or 'the model gave no answer'}"] for name in want}
    return {name: field_faults(name, wanted, got["reading"]) for name, wanted in want.items()}


def faults(want: dict[str, Any], got: dict[str, Any] | None) -> list[str]:
    if not want:  # not a plate: said so, and nothing read
        return [] if got is not None and got["state"] == "refused" else ["it is read as a plate, and it is none"]
    return [f"{name}: {why}" for name, reasons in graded(want, got).items() for why in reasons]


def shown(got: dict[str, Any] | None) -> str:
    """The reading in a few lines, as a person grades it."""
    if got is None or got["reading"] is None:
        return f"no reading: {(got or {}).get('reason') or 'no answer'}"
    out = []
    for field in got["reading"]["fields"].values():
        said = " | ".join([line["text"] for line in field["lines"]] + [f"[{flag['code']}] {flag['words']}" for flag in field["flags"]])
        out.append(f"{field['shown_as']} ({field['state']}): {said}")
    return "\n".join(out)


def score(rows: list[tuple[dict[str, Any], dict[str, Any] | None]]) -> str:
    """The share of fields read right, over every question and by field, as the run's report gives it."""
    by_field: dict[str, list[bool]] = {}
    whole = 0
    for question, got in rows:
        found = graded(question["live"]["reading"], got)
        whole += not faults(question["live"]["reading"], got)
        for name, reasons in found.items():
            by_field.setdefault(name, []).append(not reasons)
    every = [ok for oks in by_field.values() for ok in oks]
    if not every:
        return "No field graded."
    lines = [f"Fields read right: {sum(every)} of {len(every)} ({Decimal(100 * sum(every)) / len(every):.1f} %); statements with no miss: {whole} of {len(rows)}."]
    return "\n".join(lines + [f"- {name}: {sum(oks)} of {len(oks)}" for name, oks in by_field.items()])
