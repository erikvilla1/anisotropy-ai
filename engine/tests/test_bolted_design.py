"""What makes a bolted joint stronger, and a layout worked out by the design rules (ADR-0236 amendment 1): every trial a whole joint, the
rules kept, the strongest or the lightest chosen, and nothing made up that nobody stated."""

import pytest

from anisotropy_engine.bolted import Bolted, MissingValues, bolted_report, describe_bolted
from anisotropy_engine.bolted_design import design_bolted, design_limits, improve_bolted
from anisotropy_engine.improve import ranked

from test_bolted import four_rows, one_row, stated


def failure(table: dict) -> float:
    return bolted_report(Bolted(table))["failure"]["load"]


def skin(**changes) -> dict:
    """A skin with a hole, the bolts for its patch, and no patch."""
    return {"units": "mm-MPa", "kind": "patch", "shear": "single",
            "members": {"inner": {"thickness": 2.5, "modulus": 52000.0, "tension_strength": 420.0, "bearing_strength": 480.0, "material": "composite"}},
            "bolt": {"diameter": 5.0, "modulus": 110000.0, "shear_strength": 620.0}, "layout": {"width": 120.0}, "patch": {"hole_diameter": 30.0}} | changes


SHEET = [stated("members.outer.modulus", 71, "GPa"), stated("members.outer.tension_strength", 430, "MPa"), stated("members.outer.material", "metal"),
         *(stated("members.outer.thickness", size, "mm") for size in (1.0, 1.6, 2.5, 3.2))]


def test_every_trial_is_the_joint_worked_with_that_value():
    table = one_row()
    found = improve_bolted(table, "failure")
    assert found["present"] == pytest.approx(failure(table)) and found["unit"] == "N/mm"
    for row in found["rows"]:
        for option in row["options"]:
            if "refused" not in option:
                changed = describe_bolted(table, [stated(row["path"], option["value"])])
                assert option["result"] == pytest.approx(failure(changed)) and option["ratio"] == pytest.approx(option["result"] / found["present"])
    gains = [row["gain"] for row in found["rows"]]
    assert gains == sorted(gains, reverse=True) and gains[0] > 0
    assert all(row["best"] is None or row["best"]["rules_missed"] == [] for row in found["rows"]), "what is put forward keeps the design rules"


def test_the_load_on_the_most_loaded_bolt_is_lowered_at_the_same_load():
    table = four_rows(members={"inner": {"thickness": 6.0, "modulus": 70000.0}, "outer": {"thickness": 1.5, "modulus": 70000.0}})
    found = improve_bolted(table, "bolts")
    now = bolted_report(Bolted(table))
    assert found["present"] == pytest.approx(max(row["bolt_load"] for row in now["rows"])) and found["at"] == pytest.approx(250)
    by = {row["path"]: row for row in found["rows"]}
    assert by["members.outer.thickness"]["best"]["value"] == 2.25, "outer plates nearer the middle one's stiffness even the bolts out"
    assert not any(path.endswith("strength") for path in by), "a strength moves no load"
    no_load = improve_bolted({key: value for key, value in table.items() if key != "applied"}, "bolts")
    assert [row["path"] for row in no_load["rows"]] == [row["path"] for row in found["rows"]] and no_load["rows"][0]["gain"] == pytest.approx(found["rows"][0]["gain"])


def test_what_would_help_needs_what_it_is_about():
    with pytest.raises(MissingValues) as lacking:
        improve_bolted(four_rows(), "failure")
    assert "the bolts' shear strength" in lacking.value.missing
    with pytest.raises(ValueError, match="goal"):
        improve_bolted(one_row(), "looks")


def test_the_inputs_are_ranked_by_what_helps_and_a_refused_value_keeps_its_reason():
    def work(entry, value):
        if value == 9:
            raise ValueError("too wide")
        return {"result": value * entry["by"], "rules_missed": ["a rule"] if value == 4 else []}
    rows = ranked(10.0, [{"name": "a", "by": 1, "values": [9, 10.1]}, {"name": "b", "by": 5, "values": [1, 3]}, {"name": "c", "by": 9, "values": [1, 4]}], work, higher=True)
    assert [row["name"] for row in rows] == ["b", "a", "c"] and [row["matters"] for row in rows] == ["strong", "little", "strong"]
    assert rows[1]["options"][0] == {"value": 9, "refused": "too wide"} and rows[2]["best"] is None


def test_a_patch_is_laid_out_by_the_rules_and_the_strongest_with_the_fewest_bolts_is_chosen():
    found = design_bolted(skin(), [{"name": "aluminium", "stated": SHEET}])
    report, chosen = found["report"], found["chosen"]
    assert all(rule["meets"] for rule in report["rules"] if rule["rule"] != "bolt_diameter")
    assert chosen["load"] == pytest.approx(failure(found["table"])) == pytest.approx(report["failure"]["load"])
    assert [line["thickness"] for line in found["options"]] and {line["thickness"] for line in found["options"]} == {1.0, 1.6, 2.5, 3.2}
    assert chosen["load"] >= max(line["load"] for line in found["options"]) * 0.98 and sum(line["chosen"] for line in found["options"]) == 1
    assert chosen["length"] == pytest.approx(30 + 4 * 15 + 2 * (chosen["rows"] - 1) * 20) == pytest.approx(report["patch"]["length"])
    # every other layout the rules allow is no more than a fiftieth stronger
    for rows in range(1, 7):
        for across in range(1, 6):
            pitch = 120 / across if 60 / across >= 12.5 + 1.524 else (120 - 2 * (12.5 + 1.524)) / (across - 1)
            laid = found["table"] | {"layout": found["table"]["layout"] | {"pitch": pitch}, "rows": [{"bolts": across, "spacing": 20.0}] * (rows - 1) + [{"bolts": across}]}
            if pitch >= 20:
                assert failure(laid) <= chosen["load"] / 0.98


def test_a_patch_of_the_skins_own_material_takes_the_skins_values_and_says_so():
    found = design_bolted(skin(), [{"name": "the same laminate", "stated": []}])
    assert found["table"]["members"]["outer"] == found["table"]["members"]["inner"]
    assert set(found["taken"]) == {"thickness", "modulus", "strength in tension", "strength in bearing"}
    with pytest.raises(MissingValues) as lacking:  # another material's values are asked for, never taken from the skin
        design_bolted(skin(), [{"name": "steel", "stated": [stated("members.outer.modulus", 200, "GPa")]}])
    assert lacking.value.missing


def test_a_design_is_held_to_what_is_stated():
    limits = design_limits([stated("design.longest", 9, "cm"), stated("design.load", 60, "N/mm"), stated("design.aim", "lightest")], "mm-MPa")
    assert limits == {"longest": pytest.approx(90), "load": pytest.approx(60), "aim": "lightest"}
    light = design_bolted(skin(), [{"name": "aluminium", "stated": SHEET}], limits)
    strong = design_bolted(skin(), [{"name": "aluminium", "stated": SHEET}], {"load": 60.0, "aim": "strongest"})
    assert design_bolted(skin(), [{"name": "aluminium", "stated": SHEET}], {"load": 60.0})["aim"] == "lightest", "a load to carry and no more said"
    assert light["need"]["met"] and light["chosen"]["load"] >= 60 and light["chosen"]["length"] <= 90 + 1e-9
    assert light["chosen"]["thickness"] * light["chosen"]["length"] < strong["chosen"]["thickness"] * strong["chosen"]["length"]
    beyond = design_bolted(skin(), [{"name": "aluminium", "stated": SHEET}], {"load": 1e5})
    assert beyond["need"] == {"load": 1e5, "met": False, "any": False}
    kept = design_bolted(skin(rows=[{"spacing": 25.0}, {}]), [{"name": "aluminium", "stated": SHEET}])
    assert kept["chosen"]["rows"] == 2 and kept["table"]["rows"][0]["spacing"] == 25.0, "what the engineer stated stands"
    with pytest.raises(ValueError, match="does not fit|No layout"):
        design_bolted(skin(layout={"width": 20.0}), [{"name": "aluminium", "stated": SHEET}])
    with pytest.raises(MissingValues):
        design_bolted(skin(layout={}), [{"name": "aluminium", "stated": SHEET}])
    with pytest.raises(ValueError, match="one of its units"):
        design_limits([stated("design.longest", 9, "MPa")], "mm-MPa")


def lap(**changes) -> dict:
    """A lap with its rows left open."""
    plate = {"thickness": 5.0, "modulus": 70000.0, "tension_strength": 430.0, "bearing_strength": 760.0, "material": "metal"}
    return {"units": "mm-MPa", "shear": "single", "members": {"inner": dict(plate), "outer": dict(plate)}, "bolt": {"diameter": 6.0, "modulus": 200000.0, "shear_strength": 580.0}, "layout": {"width": 140.0}, "concentration": {"method": "none"}} | changes


def test_a_design_carries_a_total_force_wherever_it_is_told():
    """Bolts of 6 mm at 580 MPa take 16.4 kN each in shear: 38 kN takes three of them, in one row."""
    limits = design_limits([stated("design.force", 38, "kN")], "mm-MPa")
    assert limits == {"force": pytest.approx(38000)}
    asked = design_bolted(lap(), None, limits)
    assert asked["need"] == {"load": pytest.approx(38000 / 140), "met": True, "any": True, "force": pytest.approx(38000)} and asked["aim"] == "lightest"
    assert (asked["chosen"]["rows"], asked["chosen"]["across"]) == (1, 3) and asked["chosen"]["load"] * 140 >= 38000
    told = design_bolted(lap(applied={"force": 38000.0}))
    per_width = design_bolted(lap(), None, {"load": 38000 / 140})
    assert told["chosen"] == asked["chosen"] == per_width["chosen"] and told["need"] == {**asked["need"], "load": pytest.approx(38000 / 140)}
    assert design_bolted(lap())["need"] is None and design_bolted(lap())["aim"] == "strongest"
    # that the loads are counted on half says no load: the design is still the strongest, on half of the joint
    double = {"shear": "double", "members": {"inner": lap()["members"]["inner"] | {"thickness": 10.0}, "outer": lap()["members"]["outer"]}}
    halves, whole = design_bolted(lap(**double, applied={"on": "half"}, stiffness={"method": "whole_joint"})), design_bolted(lap(**double))
    assert halves["need"] is None and halves["aim"] == "strongest" and halves["chosen"]["load"] == pytest.approx(whole["chosen"]["load"] / 2) and halves["chosen"]["bolts"] == whole["chosen"]["bolts"]
    assert design_limits([stated("design.force", 10, "kip")], "US") == {"force": pytest.approx(10000)}
    with pytest.raises(ValueError, match="with its unit"):
        design_limits([stated("design.force", 10)], "mm-MPa")


def test_a_design_carries_its_load_with_the_factor_of_safety():
    """38 kN with a factor of 1.5 is 57 kN at failure: four bolts of 16.4 kN, where three do for the load alone."""
    limits = design_limits([stated("design.force", 38, "kN")], "mm-MPa")
    kept, more = design_bolted(lap(safety={"factor": 1.5}), None, limits), design_bolted(lap(), None, design_limits([stated("design.force", 57, "kN")], "mm-MPa"))
    assert kept["need"] == {"load": pytest.approx(38000 / 140), "met": True, "any": True, "factor": 1.5, "force": pytest.approx(38000)}
    assert kept["chosen"]["bolts"] == more["chosen"]["bolts"] == 4 and kept["chosen"]["load"] == pytest.approx(more["chosen"]["load"]) and kept["chosen"]["load"] * 140 >= 57000
    told = design_bolted(lap(applied={"force": 38000.0}, safety={"factor": 1.5}))
    assert told["need"] == kept["need"] and told["chosen"]["bolts"] == 4


def test_a_width_the_options_state_is_laid_out_at_and_several_are_refused():
    joint = {"units": "mm-MPa", "shear": "single", "members": {side: {"thickness": 3.0, "tension_strength": 100.0, "bearing_strength": 900.0} for side in ("inner", "outer")},
             "bolt": {"diameter": 12.0, "shear_strength": 500.0}, "concentration": {"method": "none"}, "layout": {"width": 110.0}, "rows": [{"bolts": 2}], "applied": {"force": 8000.0}}
    wide = lambda value: {"path": "layout.width", "value": value, "unit": "mm"}  # noqa: E731
    found = design_bolted(joint, [{"name": "", "stated": [wide(80)]}], {"force": 20000.0})
    assert found["width"] == found["table"]["layout"]["width"] == 80.0 and found["chosen"]["load"] * 80 == pytest.approx((80 - 2 * 12) * 300) and not found["need"]["met"]
    for options in ([{"name": "", "stated": [wide(80), wide(90)]}], [{"name": "a", "stated": [wide(80)]}, {"name": "b", "stated": []}]):
        with pytest.raises(ValueError, match="one width"):
            design_bolted(joint, options)
