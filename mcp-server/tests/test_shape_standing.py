"""The CAD agent's shape checks as the MCP client meets them (ADR-0208 amendment 1): read_part carries the shape's checks, and its skills
with a note only when they load."""

from conftest import STEP_FILES


def read(call, name, tmp_path):
    path = tmp_path / f"{name}.step"
    path.write_bytes(STEP_FILES[name])
    return call(("read_part", {"step_path": str(path)}))[0]


def test_a_part_whose_hole_is_near_an_edge_is_read_with_the_check_and_its_skill(call, tmp_path):
    found = read(call, "cad-hole-near-edge", tmp_path)
    assert found["state"] == "read" and found["shape"]["situations"] == ["hole-near-edge"]
    assert [s["name"] for s in found["shape"]["skills"]] == ["edge-distance"] and found["shape_note"]
    warned = [c for c in found["shape"]["checks"] if c["verdict"] == "warn"]
    assert warned and "1.2 times its diameter" in warned[0]["says"] and warned[0]["where"] == ["W1", "H1", "E1"]


def test_a_part_read_with_no_shape_judged_has_no_note(call, tmp_path):
    found = read(call, "skin-panel-surface", tmp_path)
    assert "shape_note" not in found
