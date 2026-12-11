"""Writes the cases of the CAD agent's exam (ADR-0208 amendment 1): four maps made from the fea test library's public skin panel
(tests/fixtures/part-agent/skin-panel-surface.json, 200 x 80 mm with holes of 10 and 16 mm), each with one trap of its shape, as
tests/fixtures/part-agent/cad-<case>.json, and beside each, tests/fixtures/cad/exam/<case>-read.json, what POST /v1/part-maps answers
for it: the map and the shape judged by the API's own `_shape_standing`, skills and all. The maps are the panel's map with its holes
moved or resized, or every size read as if written in inches and taken as millimetres; no file was read for them, so the MCP server's
stand-in holds each as a part of its own.

Run from the repository root:

    uv run --project api python scripts/make-cad-exam-fixtures.py
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from anisotropy_api.main import _shape_standing
from anisotropy_engine.shape_standing import map_standing

PARTS = Path("tests/fixtures/part-agent")
OUT = Path("tests/fixtures/cad/exam")
INCH = 25.4


def _holes(panel: dict, moved: dict[str, dict], says: str) -> dict:
    """The panel with its holes moved or resized, and its kind's sentence to match."""
    made = copy.deepcopy(panel)
    made["name"] = made["bodies"][0]["name"] = made["walls"][0]["name"] = None
    for hole in made["walls"][0]["holes"]:
        hole.update(moved.get(hole["id"], {}))
    made["kind"]["says"] = says
    return made


def _scaled(value, by: float, key: str = ""):
    """Every size of a map multiplied by `by`: lengths once, areas twice, volumes three times; directions and counts left."""
    if isinstance(value, dict):
        return {k: _scaled(v, by, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_scaled(v, by, key) for v in value]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        power = 3 if key.endswith("_mm3") else 2 if key.endswith("_mm2") else 1 if key.endswith("_mm") else 0
        return round(value * by ** power, 6) if power else value
    return value


def cases(panel: dict) -> dict[str, dict]:
    slip = _scaled(panel, 1 / INCH)
    slip["name"] = slip["bodies"][0]["name"] = slip["walls"][0]["name"] = None
    slip["kind"]["says"] = ("a flat panel 7.87 x 3.15 mm (a surface: its layup gives its thickness), with 2 round holes (0.394 mm and "
                            "0.63 mm)")
    return {
        "hole-near-edge": _holes(panel, {"H1": {"centre_mm": [50.0, 12.0, 0.0]}},
                                 "a flat panel 200 x 80 mm (a surface: its layup gives its thickness), with 2 round holes (10 mm and 16 mm)"),
        "holes-close": _holes(panel, {"H1": {"centre_mm": [120.0, 40.0, 0.0]}},
                              "a flat panel 200 x 80 mm (a surface: its layup gives its thickness), with 2 round holes (10 mm and 16 mm)"),
        "hole-wide": _holes(panel, {"H2": {"diameter_mm": 24.0}},
                            "a flat panel 200 x 80 mm (a surface: its layup gives its thickness), with 2 round holes (10 mm and 24 mm)"),
        "unit-slip": slip,
    }


def main() -> None:
    panel = json.loads((PARTS / "skin-panel-surface.json").read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    for name, made in cases(panel).items():
        (PARTS / f"cad-{name}.json").write_text(json.dumps(made, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        read = {"run_id": None, "state": "read", "problem": None, "map": made, "drawing": None, "seconds": None,
                "shape": _shape_standing(map_standing, made)}
        (OUT / f"{name}-read.json").write_text(json.dumps(read, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote cad-{name}: {read['shape']['situations']}")


if __name__ == "__main__":
    main()
