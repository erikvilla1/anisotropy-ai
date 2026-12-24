"""A plate the start box's card set up, stated as a part (ADR-0212 amendment 11), for the practice run: the values the plate's page would
send are checked and made a spec as its run makes them, and the fea package states the same plate on the one model
(`part_as_plate.part_of`, `setup_of`), so a confirmed card is graded, solved and answered like every other attempt.

Reads {"plate": values, "map": the drawn panel's map or null} from the file named and prints {"drawn": the panel to draw, or null,
"reasons": why the one model cannot state it, "left_out": what the part's solve does otherwise, "setup": the part's setup on the map, or
null}. Run by `scripts/practice-run.py`: `uv run --project fea python scripts/practice-plate.py ask.json`, from the repository's root,
with every test offered (`ANISOTROPY_ALL_TESTS=on`), as the site offers plates."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from anisotropy_fea.intake import FORM_VERSION, build_specs, check_form, designation_for, read_values
from anisotropy_fea.part_as_plate import part_of, setup_of
from anisotropy_fea.spec import parse_spec, to_si

# The boxes the card holds a corner's own node in (`reading_setup`), so a plate free to slide or turn as a whole does not: the part's
# solve holds such a part at the fewest points itself (`part_rigid`), and boxes so small would cut its mesh into slivers.
CORNERS = ("Corner-A", "Corner-B", "Corner-C")


def without_corners(plate: dict[str, Any]) -> dict[str, Any]:
    return {**plate, **{name: [entry for entry in plate.get(name) or [] if entry.get(key) not in CORNERS]
                        for name, key in (("supports", "region"), ("regions", "name"))}}


def as_part(plate: dict[str, Any], part_map: dict[str, Any] | None) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="practice-plate-") as held:
        path = Path(held) / "values.json"
        path.write_text(json.dumps({"form_version": FORM_VERSION, **without_corners(plate)}), encoding="utf-8")
        try:
            checked = check_form(read_values(path))
            text, _ = build_specs(checked, designation_for(checked, Path(held) / "none"), path.name)
            spec = to_si(parse_spec(text))
        except ValueError as refused:
            return {"drawn": None, "reasons": [str(refused)], "left_out": [], "setup": None}
    found = part_of(spec)
    return {"drawn": found.drawn, "reasons": list(found.reasons), "left_out": list(found.left_out),
            "setup": setup_of(spec, part_map) if part_map is not None and found.drawn is not None else None}


if __name__ == "__main__":
    ask = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    print(json.dumps(as_part(ask["plate"], ask.get("map")), ensure_ascii=False))
