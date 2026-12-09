"""A part stated in sizes is drawn as the file the part flow reads, and read back as itself (ADR-0206)."""

from __future__ import annotations

import base64
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from anisotropy_fea.drawn_part import MOST_HOLES, SCHEMA, DrawnPartRefused, draw_part, read_drawn_part
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.wing_shape import ShapeError

needs_gmsh = pytest.mark.skipif(gmsh_available() is None, reason="Gmsh (the optional extra `mesh`) is not installed")
TOOL = Path(__file__).resolve().parents[1] / "tools" / "studio_tool.py"


def described(length=300.0, width=60.0, holes=()):
    return {"schema": SCHEMA, "panel": {"length_mm": length, "width_mm": width},
            "holes": [{"diameter_mm": d, "at_mm": [x, y]} for d, x, y in holes]}


def test_a_description_is_read_as_stated_and_nothing_is_added():
    part = read_drawn_part(described(holes=[(10, 30, 150)]))
    assert part.stated() == described(holes=[(10.0, 30.0, 150.0)])
    assert read_drawn_part({"schema": SCHEMA, "panel": {"length_mm": 5, "width_mm": 2}}).holes == ()
    assert part.area_mm2 == pytest.approx(300 * 60 - math.pi * 25)


@pytest.mark.parametrize("description, says", [
    ([], "not stated as its sizes"),
    ({"schema": SCHEMA}, "does not state panel"),
    ({"schema": "anisotropy.drawn-part.v2", "panel": {"length_mm": 1, "width_mm": 1}}, "not stated as " + SCHEMA),
    (described() | {"thickness_mm": 2}, "states thickness_mm, which a drawn part does not have"),
    ({"schema": SCHEMA, "panel": {"length_mm": 300}}, "does not state width_mm"),
    ({"schema": SCHEMA, "panel": {"length_mm": 300, "width_mm": 60, "layup": "[0/90]s"}}, "states layup"),
    (described(length="300"), "The panel's length is not a number"),
    (described(length=True), "The panel's length is not a number"),
    (described(width=float("nan")), "The panel's width is not a number"),
    (described(width=0), "the smallest size drawn"),
    (described(length=-5), "the smallest size drawn"),
    (described(length=1e9), "the largest size drawn"),
    (described() | {"holes": {"diameter_mm": 5}}, "not stated as a list"),
    (described() | {"holes": [{"diameter_mm": 5}]}, "The hole does not state at_mm"),
    (described() | {"holes": [{"diameter_mm": 5, "at_mm": [30]}]}, "two distances"),
    (described() | {"holes": [{"diameter_mm": 5, "at_mm": "centre"}]}, "two distances"),
    (described(holes=[(10, 30, 150), (0, 30, 50)]), "Hole 2's diameter"),
    (described(holes=[(10, 3, 150)]), "does not lie inside the panel"),
    (described(holes=[(60, 30, 150)]), "does not lie inside the panel"),
    (described(holes=[(10, 30, 400)]), "does not lie inside the panel"),
    (described(holes=[(10, 30, 150), (10, 30, 158)]), "Holes 1 and 2 meet"),
    (described(holes=[(10, 30, 150), (10, 30, 160)]), "Holes 1 and 2 meet"),  # touching: no ligament left between them
    (described(holes=[(0.01, 0.02 * n, 1) for n in range(1, MOST_HOLES + 2)]), f"at most {MOST_HOLES}"),
])
def test_what_cannot_be_drawn_is_refused_in_a_sentence(description, says):
    with pytest.raises(DrawnPartRefused) as refused:
        read_drawn_part(description)
    words = str(refused.value)
    assert says in words
    assert "/" not in words and "gmsh" not in words.lower() and "Traceback" not in words


@needs_gmsh
@pytest.mark.parametrize("holes", [(), ((10, 30, 150),), ((6, 15, 40), (12, 40, 220), (3, 50, 20))])
def test_a_drawn_part_reads_back_as_the_part_that_was_stated(tmp_path, holes):
    from anisotropy_fea.part_map import read_part

    part = read_drawn_part(described(holes=holes))
    path = draw_part(part, tmp_path / "part.step")
    mapped, drawing = read_part(path)
    assert mapped["file_unit"] == "millimetres" and mapped["kind"]["is"] == "plate"
    assert len(mapped["bodies"]) == 1 and len(mapped["walls"]) == 1 and not mapped["wall_joins"] and not mapped["body_joins"]
    wall = mapped["walls"][0]
    assert wall["drawn_as"] == "mid-surface" and wall["thickness_mm"] is None and wall["shape"] == {"is": "flat"}
    assert wall["size_mm"] == pytest.approx([300.0, 60.0], abs=1e-6)
    assert wall["along"] == pytest.approx([0.0, 1.0, 0.0]) and wall["normal"] == pytest.approx([0.0, 0.0, 1.0])
    assert wall["area_mm2"] == pytest.approx(part.area_mm2, rel=1e-9)
    assert sorted(edge["length_mm"] for edge in wall["edges"]) == pytest.approx([60.0, 60.0, 300.0, 300.0])
    found = sorted((hole["diameter_mm"], *hole["centre_mm"][:2]) for hole in wall["holes"])
    assert all(hole["is"] == "round" for hole in wall["holes"])
    assert found == pytest.approx(sorted((float(d), float(x), float(y)) for d, x, y in holes), abs=1e-6)
    assert drawing["walls"], "the page can draw it"


@needs_gmsh
def test_a_file_is_written_only_under_a_step_name_and_the_same_sizes_write_the_same_shape(tmp_path):
    part = read_drawn_part(described(holes=[(10, 30, 150)]))
    with pytest.raises(ShapeError):
        draw_part(part, tmp_path / "part.txt")
    assert not list(tmp_path.iterdir())
    from anisotropy_fea.part_map import read_part

    first, _ = read_part(draw_part(part, tmp_path / "a.step"))
    second, _ = read_part(draw_part(part, tmp_path / "b.stp"))
    assert first == second


def run_tool(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, timeout=120)


@needs_gmsh
def test_the_tool_answers_the_file_and_the_map_read_from_that_file(tmp_path):
    from anisotropy_fea.part_map import read_part

    request = tmp_path / "request.json"
    request.write_text(json.dumps(described(holes=[(10, 30, 150)])), encoding="utf-8")
    done = run_tool("part-draw", str(request), "--out", str(tmp_path / "out"), "--limit-s", "60")
    assert done.returncode == 0, done.stderr
    answer = json.loads((tmp_path / "out" / "part-drawn.json").read_text(encoding="utf-8"))
    assert answer["state"] == "drawn" and answer["description"] == described(holes=[(10.0, 30.0, 150.0)])
    data = base64.b64decode(answer["file_base64"])
    assert len(data) == answer["bytes"] and hashlib.sha256(data).hexdigest() == answer["sha256"]
    again = tmp_path / "again.step"
    again.write_bytes(data)
    mapped, drawing = read_part(again)
    assert mapped == answer["map"] and drawing == answer["drawing"], "the map is the one any reader of the file gets"


@needs_gmsh
@pytest.mark.parametrize("text, says", [("{not json", "is not JSON"), (json.dumps(described(holes=[(10, 3, 150)])), "does not lie inside the panel")])
def test_the_tool_refuses_in_a_sentence_and_writes_no_part(tmp_path, text, says):
    request = tmp_path / "request.json"
    request.write_text(text, encoding="utf-8")
    done = run_tool("part-draw", str(request), "--out", str(tmp_path / "out"))
    assert done.returncode == 0, done.stderr
    answer = json.loads((tmp_path / "out" / "part-drawn.json").read_text(encoding="utf-8"))
    assert answer["state"] == "refused" and says in answer["problem"] and set(answer) == {"state", "problem"}
    assert str(tmp_path) not in answer["problem"]
