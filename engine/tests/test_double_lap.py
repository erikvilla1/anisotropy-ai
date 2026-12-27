"""A double lap stated whole (ADR-0184 amendment 34): the same numbers as its half worked by hand on its own, every load twice the half's and
every stress the same; a published double lap; the long double lap's strength in closed form; and what a sentence states of it."""

import math

import pytest

from anisotropy_engine.joint import describe_joint, described_words, joint_from_dict, joint_missing, joint_report, stated_path
from anisotropy_engine.joint_compare import compare_joint

ALUMINIUM = {"modulus": 70000, "shear_modulus": 26300, "transverse_shear_modulus": 26300, "thermal_expansion": 23e-6, "tension_strength": 310, "compression_strength": 280}
CARBON = {"modulus": 55000, "shear_modulus": 5000, "transverse_shear_modulus": 4000, "thermal_expansion": 2e-6, "tension_strength": 260, "compression_strength": 200}
LOADS = {"shear_load", "load_in_force", "load_out_force", "load_in_shear", "load_out_shear", "elastic_limit_load", "elastic_limit_total", "elastic_limit_shear", "failure_load",
         "failure_total", "past_failure", "limit", "above", "whole", "total", "long_load"}


def plain(row: dict, *keys: str) -> dict:
    return {key: value for key, value in row.items() if key in ("modulus", *keys)}


def lap(middle: str | None, *keys: str, load=600.0, **more) -> dict:
    """A carbon plate stepped between two aluminium straps, the plate carrying the load in: whole, or the half of it."""
    share = 1.0 if middle else 0.5
    side = middle or "load_in"
    steps = [{"length": 12, "load_in_thickness": 6.0, "load_out_thickness": 1.0}, {"length": 18, "load_in_thickness": 4.0, "load_out_thickness": 2.5}]
    data = {"units": "mm-MPa", "adherends": {"load_in": plain(CARBON, *keys), "load_out": plain(ALUMINIUM, *keys)},
            "steps": [step | {f"{side}_thickness": step[f"{side}_thickness"] * share} for step in steps],
            "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35, "plastic_strain": 0.3}, {"shear_modulus": 1200, "thickness": 0.15, "shear_strength": 40}],
            "applied": {"load": load * share, "width": 25}, "stations": {"divisions": 4, "at": [{"step": 2, "fraction": 0.3}]}} | more
    if middle:
        data["middle"] = middle
    return data


def is_load(path: tuple) -> bool:
    """Whether a number of an answer, by its keys, is a load of the joint: twice its half's in the joint stated whole."""
    key, above = path[-1], [part for part in path[:-1] if isinstance(part, str)]
    if "equations" in above:  # what each load is multiplied by is the bond's; what a row adds up to is a load's
        return key in ("load", "long_load", "value") or above[-1] == "loads"
    if "long_bond" in above:
        return True
    if above[:1] == ["stiffness"]:  # E t of the whole middle and of both outer adherends together; their ratio is the half's own
        return key != "ratio"
    if key == "shear" and "interaction" in above:  # the shear load a step boundary takes
        return True
    if key in ("shear", "average_shear", "peak", "ratio", "factor", "percent", "thickness") or "strains" in above or "bond_holds" in above:  # the last is a load over a load
        return False
    if key == "load":
        return not ("temperature" in above and "boundaries" in above)  # there the stress the load gives
    if key in ("from", "to"):
        return "range" in above
    if key == "value":
        return "held" in above
    if key == "failure":
        return True
    return key in LOADS


def held_together(whole, half, path=()) -> int:
    """Every number of the two answers: a load twice the half's, anything else the half's own. Gives how many were loads."""
    if isinstance(whole, dict):
        assert set(whole) == set(half), path
        return sum(held_together(whole[key], half[key], (*path, key)) for key in whole)
    if isinstance(whole, list):
        assert len(whole) == len(half), path
        return sum(held_together(a, b, (*path, n)) for n, (a, b) in enumerate(zip(whole, half, strict=True)))
    if isinstance(whole, float) and isinstance(half, float):
        times = 2.0 if is_load(path) else 1.0
        assert whole == pytest.approx(times * half, rel=1e-8, abs=1e-9), path
        return int(times == 2.0)
    assert whole == half, path
    return 0


@pytest.mark.parametrize(("keys", "more"), [
    ((), {}),
    ((), {"load": 2500.0}),  # past the first adhesive's elastic limit
    ((), {"load": -600.0}),
    ((), {"applied": None}),
    (("transverse_shear_modulus",), {"bondline": {"from": 0.1, "to": 0.5, "count": 5}}),
    (("thermal_expansion",), {"temperature": {"change": -40}, "load": 300.0}),
    (("shear_modulus",), {}),
    (("tension_strength",), {}),
    (("tension_strength", "compression_strength"), {"load": -600.0}),
], ids=["a load", "past the elastic limit", "in compression", "no load", "through the thickness", "after cooling", "two moduli", "strengths", "strengths in compression"])
def test_a_double_lap_stated_whole_is_its_half_with_every_load_twice(keys, more):
    whole, half = lap("load_in", *keys, **more), lap(None, *keys, **more)
    for data in (whole, half):
        if data["applied"] is None:
            del data["applied"]
    whole, half = joint_report(joint_from_dict(whole), bending=False), joint_report(joint_from_dict(half), bending=False)  # neither is worked, each for its own reason
    stated = more.get("load", 600.0) if "applied" not in more else None
    assert (whole.pop("middle"), whole.pop("bonds"), whole.pop("load_each")) == ("load_in", 2, None if stated is None else pytest.approx(stated / 2)) and "middle" not in half
    assert held_together(whole, half) > 100


def test_a_double_lap_under_a_load_along_it_and_a_shear_load_at_once():
    whole, half = lap("load_in", "shear_modulus"), lap(None, "shear_modulus")
    whole["adhesives"], half["adhesives"] = ([data["adhesives"][1]] for data in (whole, half))  # two loads at once are worked to the elastic limit
    whole["applied"], half["applied"] = {"load": 600.0, "shear": 200.0}, {"load": 300.0, "shear": 100.0}
    whole["held"], half["held"] = [{"load": 500.0}, {"load_share": 0.25}], [{"load": 250.0}, {"load_share": 0.25}]
    whole, half = joint_report(joint_from_dict(whole)), joint_report(joint_from_dict(half))
    del whole["middle"], whole["bonds"], whole["load_each"]
    assert held_together(whole, half) > 100


PLIES = {"ply_thickness": 0.25, "E1": 150000, "E2": 9000, "G12": 5000, "nu12": 0.3, "F1t": 1900, "F1c": 1300, "F2t": 55, "F2c": 190, "F6": 85}


@pytest.mark.parametrize("load", [100.0, -100.0])
def test_the_middle_adherends_plies_are_those_of_its_whole_thickness_and_end_at_both_bonds(load):
    """A laminate in the middle, 2 mm of [0/45/-45/90]s and in its thinner step the four plies left when two have ended at each bond: the half
    that is one bond on its own has the plies from the middle plane out, and takes half the load."""
    whole, half = lap("load_in", load=load), lap(None, load=load)
    for data, share, layup in ((whole, 1.0, "[0/45/-45/90]s"), (half, 0.5, "90, -45, 45, 0")):
        data["adherends"]["load_in"] = PLIES | {"layup": layup, "plies_dropped_at": "bond"}
        for step, thick in zip(data["steps"], (2.0, 1.0), strict=True):
            step["load_in_thickness"] = thick * share
        data["adhesives"] = data["adhesives"][:1]
    one, other = (joint_report(joint_from_dict(data))["adhesives"][0] for data in (whole, half))
    broke, alone = (answer["breaks"]["adherends"]["load_in"] for answer in (one, other))
    assert broke["load"] == pytest.approx(2 * alone["load"], rel=1e-9) and one["breaks"]["load"] == pytest.approx(2 * other["breaks"]["load"], rel=1e-9)
    assert (broke["step"], broke["ply"]["angle"], broke["ply"]["mode"]) == (alone["step"], alone["ply"]["angle"], alone["ply"]["mode"])
    assert broke["ply"]["stress"] == pytest.approx(alone["ply"]["stress"], rel=1e-9)
    assert (broke["ply"]["of"], alone["ply"]["of"]) in ((8, 4), (4, 2))
    # plies that end elsewhere, or not alike at each bond, are stated for the step
    for change, step in (({"plies_dropped_at": "outside"}, 1.0), ({}, 1.25)):
        data = whole | {"adherends": whole["adherends"] | {"load_in": whole["adherends"]["load_in"] | change}, "steps": [whole["steps"][0], whole["steps"][1] | {"load_in_thickness": step}]}
        with pytest.raises(ValueError, match="in the middle of a double lap and holds . of its 8 plies: they end at both bonds"):
            joint_from_dict(data)
        assert joint_from_dict(data | {"steps": [data["steps"][0], data["steps"][1] | {"load_in_layup": "0"}]})


def test_the_joint_written_from_its_other_end_is_the_same_joint():
    data = lap("load_in")
    turned = data | {"middle": "load_out", "adherends": {"load_in": data["adherends"]["load_out"], "load_out": data["adherends"]["load_in"]},
                     "steps": [{"length": s["length"], "load_in_thickness": s["load_out_thickness"], "load_out_thickness": s["load_in_thickness"]} for s in reversed(data["steps"])],
                     "stations": {"divisions": 4}}
    one, other = (joint_report(joint_from_dict(each))["adhesives"][0] for each in (data | {"stations": {"divisions": 4}}, turned))
    assert one["elastic_limit_load"] == pytest.approx(other["elastic_limit_load"], rel=1e-9)
    assert [s["shear"] for s in one["at_load"]["stations"]] == pytest.approx([s["shear"] for s in reversed(other["at_load"]["stations"])], rel=1e-9)


def test_the_handbooks_double_lap_stated_as_it_is_written():
    """MIL-HDBK-17-3F, volume 3, 6.2.3.4.4: outer adherends 0.1 in and an inner one 0.2 in thick, of composite, bonds 0.01 in thick of
    150 ksi, transverse shear moduli of 700 ksi: the largest stress falls by the factor of 1.56, about 36 %, against adherends that do not
    shear through their thickness."""
    side = {"modulus": 20e6, "transverse_shear_modulus": 700e3}
    report = joint_report(joint_from_dict({
        "units": "psi", "middle": "load_in", "adherends": {"load_in": side, "load_out": side}, "steps": [{"length": 6, "load_in_thickness": 0.2, "load_out_thickness": 0.1}],
        "adhesives": [{"shear_modulus": 150e3, "thickness": 0.01}], "applied": {"load": 1000}}))
    ratio = report["adhesives"][0]["transverse"]["with"]["ratio"]
    assert round(1 / ratio, 2) == 1.56 and round(100 * (1 - ratio)) == 36


def test_a_long_double_lap_fails_at_the_strength_nasa_gives_it():
    """Hart-Smith, NASA CR-112235 (1973): with the inner adherend as stiff as the two outer ones together, 4 sqrt(eta tau_p (gamma_e / 2 +
    gamma_p) E t_o) per unit width of the whole joint; with no plastic strain, its elastic limit."""
    E, t, eta, G, strength, plastic = 70000.0, 3.0, 0.2, 800.0, 35.0, 0.4
    side = {"modulus": E}
    answer, = joint_report(joint_from_dict({
        "units": "mm-MPa", "middle": "load_in", "adherends": {"load_in": side, "load_out": side}, "steps": [{"length": 400, "load_in_thickness": 2 * t, "load_out_thickness": t}],
        "adhesives": [{"shear_modulus": G, "thickness": eta, "shear_strength": strength, "plastic_strain": plastic}]}))["adhesives"]
    elastic = strength / G
    assert answer["failure_load"] == pytest.approx(4 * math.sqrt(eta * strength * (elastic / 2 + plastic) * E * t), rel=1e-6)
    assert answer["elastic_limit_load"] == pytest.approx(4 * math.sqrt(eta * strength * elastic / 2 * E * t), rel=1e-6)


STATED = [("units", "mm-MPa", None), ("middle", "load_in", None), ("adherends.load_in.modulus", 70, "GPa"), ("adherends.load_out.modulus", 70, "GPa"),
          ("steps.1.length", 40, "mm"), ("steps.1.load_in_thickness", 6, "mm"), ("steps.1.load_out_thickness", 3, "mm"), ("adhesives.1.shear_modulus", 800, "MPa"),
          ("adhesives.1.thickness", 0.2, "mm"), ("adhesives.1.shear_strength", 35, "MPa"), ("applied.load", 600, "N/mm")]
entries = lambda rows: [{"path": path, "value": value, "unit": unit} for path, value, unit in rows]  # noqa: E731


def test_a_double_lap_is_stated_in_a_sentence_and_changed():
    assert stated_path("middle") == ("middle", None, "middle") and stated_path("middle.load_in") is None
    table = describe_joint(None, entries(STATED), whole=True)
    assert table["middle"] == "load_in" and table["steps"][0]["load_in_thickness"] == 6
    assert "a double lap, the load-in adherend in the middle, bonded on both faces" in described_words(table, entries(STATED))
    # Volkersen's double lap in closed form: each bond passes half the load, tau = (P / 2) (lam / 2) coth(lam c)
    lam = math.sqrt(800 / 0.2 * 2 / (70000 * 3))
    answer = joint_report(joint_from_dict(table))["adhesives"][0]
    assert answer["at_load"]["peak_shear"]["value"] == pytest.approx(300 * lam / 2 / math.tanh(lam * 20), rel=1e-9)
    assert answer["at_load"]["step_loads"][0]["load"] == pytest.approx(600) and answer["at_load"]["step_loads"][0]["average_shear"] == pytest.approx(600 / (2 * 40))
    # a change keeps the joint a double lap, another unit system too, until a sentence makes it a single bond
    longer = describe_joint(table, entries([("steps.1.length", 50, "mm"), ("units", "US", None)]))
    assert longer["middle"] == "load_in" and longer["steps"][0]["load_in_thickness"] == pytest.approx(6 / 25.4)
    single = describe_joint(table, entries([("middle", "none", None)]))
    assert "middle" not in single and described_words(single, entries([("middle", "none", None)])) == ["a single bond between the two adherends"]
    # and a joint of its own is a single bond unless it says otherwise
    assert "middle" not in describe_joint(table, entries([row for row in STATED if row[0] != "middle"]), whole=True)


def test_a_middle_that_is_no_adherend_is_refused():
    for value, unit in (("both", None), (2, None), ("load_in", "mm")):
        with pytest.raises(ValueError, match="in the middle of a double lap"):
            describe_joint(None, entries([row for row in STATED if row[0] != "middle"]) + [{"path": "middle", "value": value, "unit": unit}], whole=True)
    with pytest.raises(ValueError, match="in the middle of a double lap"):
        joint_from_dict(lap(None) | {"middle": "both"})


def test_what_a_double_lap_still_needs_is_asked_as_for_any_joint():
    assert joint_missing({"units": "mm-MPa", "middle": "load_in", "adherends": {}, "steps": [], "adhesives": []})[0] == "each adherend's modulus"
    table = describe_joint(None, entries(STATED), whole=True)
    del table["adherends"]["load_out"]["modulus"], table["steps"][0]["load_in_thickness"]
    assert joint_missing(table) == ["the modulus of each outer adherend", "the thickness of the middle adherend"]


def test_an_overlap_compared_works_the_whole_joint_at_each():
    table = describe_joint(None, entries(STATED), whole=True)
    rows = compare_joint(table, "steps.1.length", [{"value": v, "unit": "mm"} for v in (20, 50)])["rows"]
    own = next(row for row in rows if row["current"])
    assert own["value"] == 40 and own["adhesives"][0]["elastic_limit_load"] == pytest.approx(716.7, abs=0.05)
