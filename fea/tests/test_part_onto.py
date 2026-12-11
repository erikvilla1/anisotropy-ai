"""A setup stated on a customer's own file carried onto the drawing of the description that is that part (ADR-0226 amendment 1):
`part_onto.setup_onto_drawing`, and the resize tool that moves a part held as its own file onto its drawing."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from test_part_rebuild import plate_with_a_row, solid, textbook_file

from anisotropy_fea.part_onto import setup_onto_drawing
from anisotropy_fea.part_rebuild import rebuild
from anisotropy_fea.part_recipe import draw_recipe, read_recipe, with_sizes
from anisotropy_fea.part_replace import replace_setup
from anisotropy_fea.part_setup import SCHEMA, check_part_setup

gmsh = pytest.importorskip("gmsh")

QUASI = (45, 0, -45, 90, 90, -45, 0, 45)
ALONG_X = ((0.0, 0.0, 1.0), 90.0, (500.0, 20.0, -7.0))  # the plate turned to run along the file's x, and shifted: its axes lie on the file's


def setup_on(found: dict) -> dict:
    """A setup a customer could state on the file's map: a region, a clamped end, a held edge, a point force and a probe at a hole's
    rim, a pressure, a path and a refine of a hole."""
    wall = found["walls"][0]
    ends = sorted(wall["edges"], key=lambda e: e["length_mm"])[:2]  # the two short ends
    hole = wall["holes"][0]
    normal, centre = np.asarray(wall["normal"]), np.asarray(hole["centre_mm"])
    rim = centre + 20.0 * np.cross(normal, np.asarray(wall["along"]))  # on the 40 mm hole's rim, across the plate
    return {"schema": SCHEMA,
            "regions": [{"id": "R1", "walls": [wall["id"]], "zero_degrees": list(wall["along"]),
                         "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.375} for a in QUASI]}],  # 3 mm, the file's
            "supports": [{"id": "S1", "on": [{"wall": wall["id"], "edge": ends[0]["id"]}], "holds": "clamped"},
                         {"id": "S2", "on": [{"wall": wall["id"], "edge": ends[1]["id"]}], "holds": "held", "freedoms": ["z", "rx"]}],
            "loads": [{"id": "L1", "is": "point force", "wall": wall["id"], "at_mm": [round(float(v), 6) for v in rim],
                       "force_N": [round(float(v), 6) for v in 100.0 * normal]},
                      {"id": "L2", "is": "pressure", "on": [wall["id"]], "pressure_kPa": 5, "pushes_on": "side_a"}],
            "probes": [{"id": "P1", "wall": wall["id"], "at_mm": [round(float(v), 6) for v in rim]}],
            "paths": [{"id": "A1", "wall": wall["id"], "from_mm": ends[0]["centre_mm"], "to_mm": ends[1]["centre_mm"]}],
            "refine": [{"id": "F1", "size_mm": 1, "wall": wall["id"], "hole": hole["id"]}]}


def drawn_of(tmp_path, found):
    rebuilt = rebuild(found)
    assert rebuilt.reasons == ()
    return rebuilt, draw_recipe(read_recipe(rebuilt.description), tmp_path / "drawn.step")


def test_a_setup_on_a_file_turned_anywhere_is_carried_onto_its_drawing_and_what_names_the_files_axes_is_not(tmp_path):
    found, _ = solid(tmp_path, "row", plate_with_a_row)
    rebuilt, drawn = drawn_of(tmp_path, found)
    setup = setup_on(found)
    assert check_part_setup(found, setup)["state"] == "ready"
    carried, not_found = setup_onto_drawing(setup, found, rebuilt.motion, drawn)
    # the file lies turned 37 degrees about a slanting axis: no axis of the drawing is the file's z, so the held support is not found
    assert [(n["in"], n["id"]) for n in not_found] == [("supports", "S2")]
    assert "the file's axes" in not_found[0]["says"] and not_found[0]["was"] == setup["supports"][1]
    rotation = np.asarray(rebuilt.motion["rotation"])
    shift = np.asarray(rebuilt.motion["shift_mm"])
    drawn_wall = drawn.part_map["walls"][0]
    assert carried["regions"][0]["walls"] == [drawn_wall["id"]]
    assert carried["regions"][0]["zero_degrees"] == pytest.approx(rotation @ setup["regions"][0]["zero_degrees"], abs=1e-6)
    # the clamped end is the drawing's edge at the moved centre of the file's end
    edge = carried["supports"][0]["on"][0]
    file_end = next(e for e in found["walls"][0]["edges"] if e["id"] == setup["supports"][0]["on"][0]["edge"])
    drawn_end = next(e for e in drawn_wall["edges"] if e["id"] == edge["edge"])
    assert edge["wall"] == drawn_wall["id"]
    assert math.dist(drawn_end["centre_mm"], rotation @ np.asarray(file_end["centre_mm"]) + shift) < 0.01
    # the point force and the probe are still on the hole's rim, on the drawing's mid-surface, and the force is turned with the part
    force, probe = carried["loads"][0], carried["probes"][0]
    hole = next(h for h in drawn_wall["holes"] if h["id"] == carried["refine"][0]["hole"])
    assert force["wall"] == drawn_wall["id"] and force["force_N"] == pytest.approx([0, 0, 100], abs=1e-6)
    for point in (force["at_mm"], probe["at_mm"]):
        assert math.dist(point, hole["centre_mm"]) == pytest.approx(20, abs=0.01)
        assert point[2] == pytest.approx(drawn_wall["centre_mm"][2], abs=1e-9)  # laid on the mid-surface: the file's point was on a face
    assert carried["loads"][1] == {**setup["loads"][1], "on": [drawn_wall["id"]]}  # the drawing's side A is the file's
    assert carried["paths"][0]["from_mm"][1] == pytest.approx(0, abs=0.01) and carried["paths"][0]["to_mm"][1] == pytest.approx(250, abs=0.01)
    assert check_part_setup(drawn.part_map, carried)["state"] in ("ready", "incomplete")
    assert check_part_setup(drawn.part_map, carried)["problems"] == []
    # then a size changes as any drawing's does, the setup going with it
    wider = draw_recipe(with_sizes(read_recipe(rebuilt.description), {"width_mm": 100}), tmp_path / "wider.step")
    again, lost = replace_setup(carried, drawn, wider)
    assert lost == [] and check_part_setup(wider.part_map, again)["problems"] == []


def test_a_file_lying_along_its_own_axes_carries_its_held_freedoms_renamed_and_a_mirror_carries_nothing(tmp_path):
    found, _ = solid(tmp_path, "along", plate_with_a_row, turned=ALONG_X)
    rebuilt, drawn = drawn_of(tmp_path, found)
    setup = setup_on(found)
    rotation = np.asarray(rebuilt.motion["rotation"])
    assert np.allclose(np.abs(rotation), np.round(np.abs(rotation)), atol=1e-9)  # each of the file's axes lies on one of the drawing's
    carried, not_found = setup_onto_drawing(setup, found, rebuilt.motion, drawn)
    assert not_found == []
    names = {"x": rotation[:, 0], "y": rotation[:, 1], "z": rotation[:, 2]}
    axis = {f: "xyz"[int(np.argmax(np.abs(v)))] for f, v in names.items()}
    assert carried["supports"][1]["freedoms"] == [axis["z"], "r" + axis["x"]]
    assert check_part_setup(drawn.part_map, carried)["problems"] == []
    mirror = {"rotation": (rotation @ np.diag([1.0, 1.0, -1.0])).tolist(), "shift_mm": rebuilt.motion["shift_mm"]}
    with pytest.raises(Exception, match="not this file's part"):  # mirrored, the file does not lie on the drawing at all
        setup_onto_drawing(setup, found, mirror, drawn)


def test_an_edge_the_drawing_cuts_at_other_places_is_listed_as_not_carried_and_the_rest_is_carried(tmp_path):
    # ADR-0226 amendment 9: a rib drawn as one curve round its nose is our upper and lower edges; a support along that curve is not
    # carried onto them (it is said why), and one on its trailing edge is
    found = textbook_file(tmp_path, "4415", 600.0, 61, "one", hole=(12.0, 180.0, 22.5))
    rebuilt, drawn = drawn_of(tmp_path, found)
    wall = found["walls"][0]
    curve, trailing = sorted(wall["edges"], key=lambda e: -e["length_mm"])
    setup = {"schema": SCHEMA, "supports": [{"id": "S1", "on": [{"wall": wall["id"], "edge": trailing["id"]}], "holds": "clamped"},
                                            {"id": "S2", "on": [{"wall": wall["id"], "edge": curve["id"]}], "holds": "clamped"}]}
    carried, not_found = setup_onto_drawing(setup, found, rebuilt.motion, drawn)
    assert [(n["in"], n["id"]) for n in not_found] == [("supports", "S2")]
    assert "cut into edges at other places" in not_found[0]["says"]
    drawn_trailing = min(drawn.part_map["walls"][0]["edges"], key=lambda e: e["length_mm"])
    assert carried["supports"] == [{**setup["supports"][0], "on": [{"wall": drawn.part_map["walls"][0]["id"], "edge": drawn_trailing["id"]}]}]


def test_the_tool_moves_a_part_held_as_its_file_onto_its_drawing_with_its_setup_then_resizes_it(tmp_path):
    tool = Path(__file__).resolve().parents[1] / "tools" / "studio_tool.py"
    found, _ = solid(tmp_path, "row", plate_with_a_row)
    rebuilt = rebuild(found)
    setup = setup_on(found)

    def run(request: dict, folder: str) -> dict:
        path = tmp_path / f"{folder}.json"
        path.write_text(json.dumps(request), encoding="utf-8")
        done = subprocess.run([sys.executable, str(tool), "part-resize", str(path), "--out", str(tmp_path / folder), "--limit-s", "120"],
                              capture_output=True, text=True, timeout=240)
        assert done.returncode == 0, done.stderr
        return json.loads((tmp_path / folder / "part-resized.json").read_text(encoding="utf-8"))

    held = {"part_map": found, "motion": rebuilt.motion}
    onto = run({"description": rebuilt.description, "sizes": {}, "setup": setup, "held": held}, "onto")
    assert onto["state"] == "drawn" and onto["description"] == rebuilt.description
    assert [(n["in"], n["id"]) for n in onto["not_found"]] == [("supports", "S2")]
    assert check_part_setup(onto["map"], onto["setup"])["problems"] == []
    wider = run({"description": rebuilt.description, "sizes": {"width_mm": 100}, "setup": setup, "held": held}, "wider")
    assert wider["state"] == "drawn" and wider["description"]["sizes"]["width_mm"] == 100
    assert [(n["in"], n["id"]) for n in wider["not_found"]] == [("supports", "S2")]
    assert check_part_setup(wider["map"], wider["setup"])["problems"] == []
    bare = run({"description": rebuilt.description, "sizes": {}, "held": held}, "bare")
    assert bare["state"] == "drawn" and "setup" not in bare
    assert run({"description": rebuilt.description, "sizes": {}}, "none")["state"] == "refused"  # no sizes and no part held
    assert run({"description": rebuilt.description, "sizes": {}, "held": {"part_map": found}}, "half")["state"] == "refused"
