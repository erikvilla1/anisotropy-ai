"""The first ply of an adherend to fail (ADR-0130 amendment 7, ADR-0184 amendment 29), checked against a flat laminate worked here without the
engine's laminate code, and against the same joint stated by one strength for each adherend."""

import math

import pytest

from anisotropy_engine.joint import describe_joint, described_words, joint_from_dict, joint_report
from anisotropy_engine.layup_text import LAYUP_WRITTEN, layup_angles
from anisotropy_engine.library import library_material
from anisotropy_engine.repair.ply_failure import laminate_modulus
from anisotropy_engine.repair.step_lap import Adhesive, Step, step_lap

# A ply of our own: moduli and strengths in MPa, thickness in mm.
PLY = {"E1": 140000, "E2": 9000, "G12": 4500, "nu12": 0.3, "ply_thickness": 0.25, "F1t": 2000, "F1c": 1200, "F2t": 50, "F2c": 200, "F6": 80}
GLUE = {"shear_modulus": 900, "thickness": 0.2, "shear_strength": 35, "plastic_strain": 0.6}
WHOLE = [0, 45, -45, 90, 0, 0, 90, -45, 45, 0, 0, 0]


def flat(angles: list[float], force: float) -> tuple[list[list[float]], float]:
    """Classical laminate theory written out here: each ply's [s1, s2, t12] in MPa under N_x in N/mm with no curvature, and the stack's
    modulus along the load."""
    e1, e2, g, nu, t = (PLY[key] for key in ("E1", "E2", "G12", "nu12", "ply_thickness"))
    d = 1 - nu * nu * e2 / e1
    q = (e1 / d, e2 / d, nu * e2 / d, g)

    def turned(angle: float) -> list[list[float]]:
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        q11, q22, q12, q66 = q
        a, b = q11 - q12 - 2 * q66, q12 - q22 + 2 * q66
        cross = (q11 + q22 - 4 * q66) * s * s * c * c + q12 * (s**4 + c**4)
        return [[q11 * c**4 + 2 * (q12 + 2 * q66) * s * s * c * c + q22 * s**4, cross, a * s * c**3 + b * s**3 * c],
                [cross, q11 * s**4 + 2 * (q12 + 2 * q66) * s * s * c * c + q22 * c**4, a * s**3 * c + b * s * c**3],
                [a * s * c**3 + b * s**3 * c, a * s**3 * c + b * s * c**3, (q11 + q22 - 2 * q12 - 2 * q66) * s * s * c * c + q66 * (s**4 + c**4)]]

    def det(m: list[list[float]]) -> float:
        return sum(m[0][i] * (m[1][(i + 1) % 3] * m[2][(i + 2) % 3] - m[1][(i + 2) % 3] * m[2][(i + 1) % 3]) for i in range(3))

    a = [[sum(turned(angle)[i][j] for angle in angles) * t for j in range(3)] for i in range(3)]
    strain = [det([[(force if r == 0 else 0.0) if c == k else a[r][c] for c in range(3)] for r in range(3)]) / det(a) for k in range(3)]
    out = []
    for angle in angles:
        x, y, xy = (sum(turned(angle)[i][j] * strain[j] for j in range(3)) for i in range(3))
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        out.append([x * c * c + y * s * s + 2 * xy * s * c, x * s * s + y * c * c - 2 * xy * s * c, (y - x) * s * c + xy * (c * c - s * s)])
    return out, force / (strain[0] * len(angles) * t) if force else 0.0


def nearest(angles: list[float], force: float) -> tuple[float, int, str]:
    """The largest stress over strength in a stack, the first ply it is in and how, by the maximum stress."""
    found = (0.0, 0, "")
    for k, (one, two, shear) in enumerate(flat(angles, force)[0]):
        for value, most, mode in ((one, PLY["F1t"], "longitudinal tension"), (-one, PLY["F1c"], "longitudinal compression"), (two, PLY["F2t"], "transverse tension"),
                                  (-two, PLY["F2c"], "transverse compression"), (abs(shear), PLY["F6"], "in-plane shear")):
            if value / most > found[0] * (1 + 1e-9):
                found = (value / most, k + 1, mode)
    return found


def plied(load: float = 300, layup: object = WHOLE, **changed) -> dict:
    """A laminate of 12, 8 and 4 plies over three steps, its plies ending at the bond, on an aluminium strap."""
    side = {**PLY, "layup": layup, "plies_dropped_at": "bond", **changed}
    return {"units": "mm-MPa", "adherends": {"load_in": {key: value for key, value in side.items() if value is not None}, "load_out": {"modulus": 70000}},
            "steps": [{"length": 10, "load_in_thickness": 3.0, "load_out_thickness": 0.5}, {"length": 15, "load_in_thickness": 2.0, "load_out_thickness": 1.5},
                      {"length": 20, "load_in_thickness": 1.0, "load_out_thickness": 2.5}], "adhesives": [GLUE], "applied": {"load": load}}


def breaks(data: dict) -> dict:
    return joint_report(joint_from_dict(data))["adhesives"][0]["breaks"]


@pytest.mark.parametrize("load", [300, -300])
def test_the_first_ply_to_fail_is_the_one_a_flat_laminate_worked_here_finds(load):
    data = plied(load, F2t=5, F2c=20)  # weak across the fibres, so a ply goes while the bond is elastic
    row = breaks(data)["adherends"]["load_in"]
    stacks = [WHOLE[:n] for n in (12, 8, 4)]
    steps = [Step(s["length"] / 1000, s["load_out_thickness"] / 1000, 70e9, s["load_in_thickness"] / 1000, flat(stack, 1.0)[1] * 1e6) for s, stack in zip(data["steps"], stacks, strict=True)]
    lap = step_lap(steps, Adhesive(900e6, 0.2e-3, 35e6), math.copysign(row["load"], load) * 1000)
    assert not row["past_limit"] and abs(lap.peak_shear[0]) < 35e6
    held, PLY["F2t"], PLY["F2c"] = (PLY["F2t"], PLY["F2c"]), 5, 20
    try:
        found = [(*nearest(stack, (lap.load_n_per_m - float(lap.forces[k + end])) / 1000), k + 1, ("start", "end")[end]) for k, stack in enumerate(stacks) for end in (0, 1)]
    finally:
        PLY["F2t"], PLY["F2c"] = held
    worst = max(found, key=lambda each: each[0])
    assert worst[0] == pytest.approx(1.0, rel=1e-9)  # at the load given one ply, and no other, is at its strength
    ply = row["ply"]
    assert (ply["number"], ply["mode"], row["step"], row["end"]) == worst[1:] and ply["angle"] == stacks[row["step"] - 1][ply["number"] - 1] and ply["of"] == len(stacks[row["step"] - 1])
    force = row["stress"] * data["steps"][row["step"] - 1]["load_in_thickness"]
    assert ply["stress"] == pytest.approx(flat(stacks[row["step"] - 1], force)[0][ply["number"] - 1], rel=1e-9, abs=1e-9)


@pytest.mark.parametrize("load, strength", [(300, {"tension_strength": 2000}), (-300, {"compression_strength": 1200})])
@pytest.mark.parametrize("plastic", [0.6, None])
def test_plies_all_along_the_load_answer_as_one_strength_does(load, strength, plastic):
    glue = {key: value for key, value in {**GLUE, "shear_strength": 60, "plastic_strain": plastic}.items() if value is not None}
    thin = [{"length": 40, "load_in_thickness": 0.5, "load_out_thickness": 0.5}, {"length": 40, "load_in_thickness": 0.25, "load_out_thickness": 1.0}]
    by_ply = plied(load, "0") | {"adhesives": [glue], "steps": thin}
    plain = by_ply | {"adherends": {"load_in": {"modulus": 140000, **strength}, "load_out": {"modulus": 70000}}}
    one, other = breaks(by_ply), breaks(plain)
    for key in ("load", "whole", "stress", "x", "past_limit"):
        assert one["adherends"]["load_in"][key] == pytest.approx(other["adherends"]["load_in"][key], rel=1e-9)
    assert one["first"] == other["first"] and one["missing"] == other["missing"]
    assert one["adherends"]["load_in"]["ply"]["alike"] and one["adherends"]["load_in"]["ply"]["mode"] == f"longitudinal {'tension' if load > 0 else 'compression'}"


def test_the_plies_a_step_holds_follow_from_its_thickness_and_where_they_end():
    layup = [0, 0, 0, 0, 45, -45, 90, 90, 45, -45, 90, 90]
    stacks = lambda **changed: [[ply.angle_deg for ply in stack] for stack in joint_from_dict(plied(layup=layup, **changed)).plies["load_in"]["steps"]]  # noqa: E731
    assert stacks() == [layup, layup[:8], layup[:4]]  # under the bond: the ones next to it are the top ones
    assert stacks(plies_dropped_at="outside") == [layup, layup[4:], layup[8:]]
    over = plied()
    over["adherends"] = {"load_in": {"modulus": 70000}, "load_out": {**PLY, "layup": layup, "plies_dropped_at": "bond"}}
    over["steps"] = [{"length": 10, "load_in_thickness": 2, "load_out_thickness": t} for t in (1, 2, 3)]
    held = lambda: [[ply.angle_deg for ply in stack] for stack in joint_from_dict(over).plies["load_out"]["steps"]]  # noqa: E731
    assert held() == [layup[8:], layup[4:], layup]  # over the bond: the ones next to it are the bottom ones
    over["steps"][0]["load_out_layup"] = "[45/-45]2"
    assert held()[0] == [45, -45, 45, -45]
    with pytest.raises(ValueError, match="holds 8 of its 12 plies: state where its plies end"):
        joint_from_dict(plied(layup=layup, plies_dropped_at=None))
    assert stacks(plies_dropped_at="bond") == [[ply.angle_deg for ply in stack] for stack in joint_from_dict(plied(layup="[0_4/45/-45/90_2/45/-45/90_2]")).plies["load_in"]["steps"]]


def test_a_layup_is_read_as_it_is_written():
    assert layup_angles("[0/±45/90]s") == [0, 45, -45, 90, 90, -45, 45, 0]
    assert layup_angles("0, 45, −45, 90") == [0, 45, -45, 90] and layup_angles("0") == [0] and layup_angles("[+45/-45/0]s") == [45, -45, 0, 0, -45, 45] and layup_angles("the usual one") is None


def test_a_layup_keeps_the_repeat_and_the_mirror_written_below_the_line():
    for written in ("[+45/-45]_2s", "[45/-45]₂s", "[45/-45]_2_s", "[+45/-45]₂ₛ"):
        assert layup_angles(written) == [45, -45, 45, -45, -45, 45, -45, 45], written
    assert layup_angles("[45/-45]_s") == [45, -45, -45, 45] and layup_angles("[0/90]₁₀") == [0, 90] * 10
    for unread in ("[45/-45]²s", "[45/-45]^2", "[45/-45]_{2s}", "[45/-45]_2x", "[45/-45]__2"):
        assert layup_angles(unread) is None and not LAYUP_WRITTEN.search(f"the plate is {unread}, 2 mm thick"), unread


def test_a_word_or_a_size_behind_a_layup_is_neither_its_mirror_nor_its_repeat():
    for behind in (" skin", " stack", " S-2 glass", " S/epoxy", " S-type carbon", "\n2. width 25 mm", "\n3) width", " 2 mm thick", " 0.125 mm plies", " 36 x 250 mm"):
        found = LAYUP_WRITTEN.search(f"a [+45/-45]{behind}")
        assert found and layup_angles(found.group(0)) == [45, -45], behind
    for behind in (" s - 0.125 mm plies", " s/0.125 mm plies", " S - IM7/8552"):
        assert layup_angles(LAYUP_WRITTEN.search(f"a [+45/-45]{behind}").group(0)) == [45, -45, -45, 45], behind
    for behind in (" 2 panels", " 8 plies", "sym", "_T"):  # a repeat or a mirror, or neither: it is not read
        assert LAYUP_WRITTEN.search(f"a [+45/-45]{behind}") is None, behind
    assert layup_angles("[+45/-45] 2s") == [45, -45, 45, -45, -45, 45, -45, 45] and layup_angles("[+45/-45] 2") == [45, -45, 45, -45]


@pytest.mark.parametrize("changed, words", [
    ({"E2": None}, "ply is missing: E2"), ({"ply_thickness": None}, "ply is missing: ply_thickness"), ({"layup": None}, "its layup is stated with it"),
    ({"layup": "quasi"}, "not one that can be read"), ({"layup": [0, 120]}, "from -90 to 90"), ({"tension_strength": 500}, "not both"),
    ({"library": "hexply-im7-8552"}, "library material or typed, not both"), ({"ply_thickness": 0.27}, "not a whole number of plies"), ({"layup": [0, 90]}, "the whole layup has 2")])
def test_plies_that_cannot_be_read_are_refused_in_words(changed, words):
    with pytest.raises(ValueError, match=words):
        joint_from_dict(plied(**changed))


def test_strengths_left_out_are_named_and_the_laminate_is_still_worked():
    row = breaks(plied(F2c=None, F6=None))
    assert row["adherends"]["load_in"] == {"checked": False, "needs": ["F2c", "F6"]} and row["missing"] == ["load_in", "load_out"]


def test_a_ply_of_the_library_brings_its_values_and_its_thickness():
    record = library_material("im7-8552")
    side = {"library": "im7-8552", "layup": "[0/45/-45/90]s"}
    data = plied() | {"adherends": {"load_in": side, "load_out": {"modulus": 70000}}, "steps": [{"length": 30, "load_in_thickness": 8 * record.ply_thickness_m * 1000, "load_out_thickness": 2}]}
    joint = joint_from_dict(data)
    assert joint.plies["load_in"]["name"] == record.name and joint.plies["load_in"]["steps"][0][0].material == record.lamina
    assert joint.steps[0].inner_modulus_pa == pytest.approx(laminate_modulus(joint.plies["load_in"]["steps"][0]))
    assert breaks(data)["adherends"]["load_in"]["checked"] is (record.lamina.strengths is not None)


def test_tsai_wu_and_tsai_hill_check_the_same_plies_and_name_no_mode_of_their_own():
    loads = {}
    for check in ({}, {"criterion": "tsai_hill"}, {"criterion": "tsai_wu", "f12_star": -0.5}):
        row = breaks(plied(F2t=5) | ({"check": check} if check else {}))["adherends"]["load_in"]
        loads[row["criterion"]] = row["load"]
        assert (row["ply"]["mode"] == "interactive") == bool(check)
    assert loads["tsai_hill"] < loads["max_stress"] and loads["tsai_wu"] != loads["tsai_hill"]
    with pytest.raises(ValueError, match="f12"):
        joint_from_dict(plied() | {"check": {"criterion": "tsai_wu"}})


def entry(path: str, value: object, unit: str | None = None) -> dict:
    return {"path": path, "value": value, "unit": unit}


def test_a_description_states_a_patch_by_its_plies_and_the_engine_counts_them():
    patch = [entry("adherends.load_out.layup", "0"), entry("adherends.load_out.ply_thickness", 0.2, "mm"), entry("adherends.load_out.plies_per_step", 3),
             *[entry(f"adherends.load_out.{key}", PLY[key], None if key == "nu12" else "MPa") for key in ("E1", "E2", "G12", "nu12", "F1t", "F1c", "F2t", "F2c", "F6")]]
    before = plied() | {"adherends": {"load_in": {"modulus": 70000, "tension_strength": 300}, "load_out": {"modulus": 70000, "tension_strength": 500, "name": "patch"}}}
    before["steps"][0]["load_out_modulus"] = 65000
    table = describe_joint(before, patch)
    held = table["adherends"]["load_out"]
    assert "modulus" not in held and "tension_strength" not in held and held["name"] == "patch" and held["layup"] == "0" and held["ply_thickness"] == 0.2
    assert [step["load_out_thickness"] for step in table["steps"]] == [0.6, 1.2, 1.8] and "load_out_modulus" not in table["steps"][0]
    said = " ".join(described_words(table, patch))
    assert "every ply at 0°" in said and "ply tension strength across the fibres 50 MPa" in said and "Poisson's ratio 0.3" in said
    # a modulus stated anew takes the plies' place, and a ply's strength on its own keeps them
    assert describe_joint(table, [entry("adherends.load_out.modulus", 60000)])["adherends"]["load_out"] == {"modulus": 60000, "name": "patch"}
    assert describe_joint(table, [entry("adherends.load_out.F1t", 1800)])["adherends"]["load_out"] == {**held, "F1t": 1800}
    # the units of the plies turn with the joint's
    inches = describe_joint(table, [entry("units", "US")])["adherends"]["load_out"]
    assert inches["ply_thickness"] == pytest.approx(0.2 / 25.4) and inches["nu12"] == 0.3 and inches["F1t"] == pytest.approx(2000 / 6.894757, rel=1e-6)


def test_a_steps_thickness_is_counted_from_the_layup_it_holds():
    stated = [entry("units", "mm-MPa"), entry("adherends.load_in.layup", "[0/45/-45/90]s"), entry("adherends.load_out.modulus", 70000),
              *[entry(f"adherends.load_in.{key}", value) for key, value in PLY.items()], entry("steps.1.length", 20), entry("steps.2.length", 20), entry("steps.all.load_out_thickness", 1.5),
              entry("steps.2.load_in_layup", "[0/45/-45/90]"), entry("adhesives.1.shear_modulus", 900), entry("adhesives.1.thickness", 0.2), entry("adhesives.1.shear_strength", 35),
              entry("check.criterion", "tsai_hill")]
    table = describe_joint(None, stated, whole=True)
    assert [step["load_in_thickness"] for step in table["steps"]] == [2.0, 1.0] and table["check"] == {"criterion": "tsai_hill"}
    assert "the plies checked by Tsai-Hill" in described_words(table, stated)
