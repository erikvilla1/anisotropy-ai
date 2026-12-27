"""A load given on each of the two outside plates of a joint in double shear is half of the joint's (ADR-0248, direct_sides.py)."""

import math

import pytest

from anisotropy_api.direct import Answer, Direct

SET = "A lug between two cheek plates, double shear, 2 bolts of 12 mm in one row."
AFTER = "The lug is 10 mm thick and the cheek plates are 6 mm each. The bolts share the load equally. What is the shear stress in the bolts?"


def solved(message: str, load: str = "9", unit: str = "kN", half: bool = True, shear: str = "double", path: str = "applied.force") -> tuple[Direct, dict]:
    values = [("shear", shear, None), ("rows.count", "1", None), ("rows.1.bolts", "2", None), ("bolt.diameter", "12", "mm"), ("members.inner.thickness", "10", "mm"),
              ("members.outer.thickness", "6", "mm"), ("stiffness.method", "equal", None), (path, load, unit), *([("applied.on", "half", None)] if half else [])]
    direct = Direct(message)
    return direct, direct.solve("bolted_joint", [{"path": one, "value": value, "unit": own} for one, value, own in values])


@pytest.mark.parametrize("said", [
    "Each cheek plate carries 9 kN.", "Each of the two cheek plates carries 9 kN.", "The load in each cheek plate is 9 kN.", "9 kN goes through each side plate.", "Every outer plate takes 9 kN.",
    "There is 9 kN in each splice plate.", "Each strap sees a tension load of 9 kN.", "The two cheek plates carry 9 kN each.", "The two cheek plates each carry 9 kN.", "The force per side plate is 9 kN.",
])
def test_a_plain_load_on_each_outside_plate_is_half_of_the_joints(said):
    direct, found = solved(f"{SET} {said} {AFTER}")
    rows = {row["id"]: row["value"] for row in found["rows"]}
    assert rows["s1.bolt_shear"] == pytest.approx(9000 / 2 / (math.pi * 144 / 4))
    assert rows["s1.inner_bearing"] == pytest.approx(18000 / 2 / 12 / 10) and rows["s1.outer_bearing"] == pytest.approx(9000 / 2 / 12 / 6)
    answer = direct.reply([{"quote": "What is the shear stress in the bolts?", "rows": ["s1.bolt_shear"]}])
    assert isinstance(answer, Answer) and "as it is given on each outside plate: 18 kN on the whole joint" in answer.text


@pytest.mark.parametrize("said", [
    "The pull on either cheek plate is 9 kN.", "Each cheek plate can carry 9 kN.", "Each cheek plate carries at most 9 kN.", "Each cheek plate carries 9 kN per bolt.", "Each side carries 9 kN.",
    "Each cheek plate takes 9 kN from each bolt.", "Each cheek plate carries 9 kN. That is per shear plane.", "Each cheek plate carries 9 kN. This is for one bolt of 12 mm.", "Each plate carries 9 kN.",
    "Each cheek plate carries 9 kN. The upper cheek plate is steel.", "One cheek plate carries 9 kN and the other 7 kN.", "The cheek plates carry 9 kN.", "The lug pulls 20 kN. Each cheek plate carries 9 kN.",
    "Look at a single bolt of 12 mm. Each cheek plate carries 9 kN.", "For one row, each cheek plate carries 9 kN.", "Each cheek plate carries 9 kN. The two cheek plates differ in thickness.",
    "Each cheek plate does not carry 9 kN.", "Will each cheek plate carry 9 kN?", "Each of the three cheek plates carries 9 kN.", "The cheek plates are 6 mm and 4 mm thick. Each cheek plate carries 9 kN.",
])
def test_anything_less_plain_is_not_taken(said):
    _, found = solved(f"{SET} {said} {AFTER}")
    assert "rows" not in found


def test_it_is_asked_where_half_is_left_out_or_the_shear_is_single():
    message = f"{SET} Each cheek plate carries 9 kN. {AFTER}"
    assert "whether the 9 kN is the load on the whole joint" in solved(message, half=False)[1]["needs"]
    assert "rows" not in solved(message.replace("double shear", "single shear"))[1]
    assert "rows" not in solved(message.replace("double shear, ", ""))[1]


def test_another_number_or_a_bolts_load_is_not_taken():
    message = f"{SET} Each cheek plate carries 9 kN. {AFTER}"
    assert "rows" not in solved(message, load="12")[1]
    assert "rows" not in solved(message, load="=2*9 kN")[1]
    assert "rows" not in solved(message, path="rows.all.bolt_load")[1]
