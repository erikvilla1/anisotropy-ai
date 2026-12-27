"""Every part of a message is counted or named (ADR-0248), and a number of bolts is put back into the joint. Made-up joints, no model; each load is worked here by hand."""

import json
import math
import random
import re
from pathlib import Path

import pytest
from test_direct import BOND, BONDED, PEAK_ASK, solved, stated

from anisotropy_api.direct import Answer, Direct, as_read
from anisotropy_api.direct_unread import unread

WORDS = json.loads((Path(__file__).parent / "fixtures" / "direct-words.json").read_text())
ASK = "What load can the joint carry"
JOINT = ("Two aluminium plates 5 mm thick and 120 mm wide are joined by 2 rows of 2 bolts in single shear. The bolt diameter is 12 mm and the hole diameter is 12.5 mm. {} The bolts share the load equally. "
         "The plates have a tensile strength of 450 MPa and a bearing strength of 1900 MPa. The bolts have a shear strength of 600 MPa. " + ASK + "?")
STATED = ("units mm-MPa; shear single; rows.count 2; rows.all.bolts 2; stiffness.method equal; layout.width 120 mm; members.all.thickness 5 mm; members.all.material metal; members.all.tension_strength 450 MPa; "
          "members.all.bearing_strength 1900 MPa; bolt.diameter 12 mm; bolt.hole_diameter 12.5 mm; bolt.shear_strength 600 MPa")
NOT_USED = "In your message and not used here"


def answered(words: str) -> Answer | dict:
    direct = Direct(JOINT.format(words))
    found = direct.solve("bolted_joint", stated(STATED))
    return direct.reply([{"quote": ASK, "rows": ["s1.first_total"]}]) if "rows" in found else found


@pytest.mark.parametrize("words", WORDS["not_counted"])
def test_what_no_solver_counts_is_named_beside_the_number_or_there_is_no_number(words):
    out = answered(words)
    if isinstance(out, Answer):
        assert out.not_used and NOT_USED in out.text and "the real strength is lower" in out.text
        assert out.text.index(NOT_USED) < out.text.index("Values used")
    else:
        assert out["refused"]


def test_a_joint_stated_in_full_has_nothing_named():
    out = answered("")
    assert isinstance(out, Answer) and out.not_used == [] and NOT_USED not in out.text


@pytest.mark.parametrize("words", ["in a zigzag pattern", "with the threads in the shear plane", "with countersunk heads", "with slotted holes"])
def test_words_inside_a_sentence_that_is_used_are_named_too(words):
    direct = Direct(JOINT.format("").replace("in single shear", f"in single shear {words}"))
    assert "rows" in direct.solve("bolted_joint", stated(STATED))
    out = direct.reply([{"quote": ASK, "rows": ["s1.first_total"]}])
    assert isinstance(out, Answer) and any(words in one for one in out.not_used), out


def test_plain_statements_are_let_through():
    """A line that says too much costs a reader a moment, and one that says too little a joint: of the ordinary statements no more than one in twenty may be named."""
    kind = lambda one: frozenset(["bonded_joint" if re.search("adhes|bond|epoxy|overlap", one) else "bolted_joint"])  # noqa: E731
    named = [one for one in WORDS["plain"] if unread(as_read(one), kind(one))]
    assert len(named) <= len(WORDS["plain"]) // 20, named


@pytest.mark.parametrize("words", ["The bond has a void in the middle.", "The straps are also riveted.", "The adhesive was cured wet.", "The ends of the straps are scarfed.", "The adhesive leaves a fillet at the ends."])
def test_a_bonded_joints_words_are_held_the_same_way(words):
    direct = solved(BOND.format(ask="").replace("They are pulled", f"{words} They are pulled"), "bonded_joint", BONDED)
    out = direct.reply([PEAK_ASK])
    assert isinstance(out, Answer) and out.not_used and NOT_USED in out.text


# ------------------------------------------------------------------------------------------------------------------------ a number of bolts put back

def counted(message: str, entries: str, load: str, each: str = "s1.bearing_inner_per_bolt", factor: str | None = None):
    ask = f"How many bolts are needed to carry {load}"
    direct = Direct(f"{message}{f' Use a factor of safety of {factor}.' if factor else ''} {ask}?")
    assert "rows" in direct.solve("bolted_joint", stated(entries))
    step = direct.step("count", {"needed": load, "each": each, "factor": factor})
    return direct, step, ask


def _joint(t, d, h, pitch, side, ft, fb, tau, wide=None):
    across = f"The plates are {wide} mm wide." if wide else f"The bolts are {pitch} mm apart across the load" + (f" and {side} mm from the sides of the plates." if side else ".")
    message = (f"Two aluminium plates {t} mm thick are joined by one row of bolts in single shear. The bolt diameter is {d} mm and the hole diameter is {h} mm. {across} "
               f"The plates have a tensile strength of {ft} MPa and a bearing strength of {fb} MPa. The bolts have a shear strength of {tau} MPa.")
    entries = (f"units mm-MPa; shear single; rows.count 1; members.all.thickness {t} mm; members.all.material metal; members.all.tension_strength {ft} MPa; members.all.bearing_strength {fb} MPa; "
               f"bolt.diameter {d} mm; bolt.hole_diameter {h} mm; bolt.shear_strength {tau} MPa; " + (f"layout.width {wide} mm" if wide else f"layout.pitch {pitch} mm" + (f"; layout.side_distance {side} mm" if side else "")))
    return message, entries


def test_the_number_of_bolts_counts_the_plate_across_the_holes():
    """Bearing alone gives 3 (54 kN each); three in a plate of 160 mm break it at 122.5 kN, and four carry 170 kN."""
    direct, step, ask = counted(*_joint(5, 12, 12.5, 60, 20, 200, 900, 600), "150 kN")
    out = direct.reply([{"quote": ask, "rows": ["s2.count"]}])
    assert isinstance(out, Answer), out
    assert direct.rows["s2.count"].value == 4 and "which gives 3" in out.text and "4 in a width of 220 mm carry 170 kN" in out.text


def test_the_number_of_bolts_is_the_least_that_carries_the_load_by_hand():
    pick, seen = random.Random(7), {"raised": 0, "same": 0, "none": 0}
    for _ in range(60):
        t, d, tau, fb, ft = pick.choice([3, 4, 6]), pick.choice([6, 8, 10]), pick.choice([300, 600]), pick.choice([600, 900]), pick.choice([200, 300, 450])
        h, pitch, load, factor = d + 0.5, d * pick.choice([3, 4, 5]), pick.choice([31, 62, 113]), pick.choice([None, "1.5"])
        side, wide = pick.choice([None, 2 * d]), pick.choice([None, None, 120])
        bolt = min(tau * math.pi * d * d / 4, fb * d * t)
        plate = lambda n: ((wide or ((n - 1) * pitch + 2 * side if side else n * pitch)) - n * h) * t * ft  # noqa: B023, E731
        need = load * 1000 * float(factor or 1)
        right = next((n for n in range(1, 200) if min(n * bolt, plate(n)) >= need * (1 - 1e-9)), None)
        each = "s1.bearing_inner_per_bolt" if fb * d * t <= tau * math.pi * d * d / 4 else "s1.bolt_shear_per_bolt"
        direct, step, _ = counted(*_joint(t, d, h, pitch, side, ft, fb, tau, wide), f"{load} kN", each, factor)
        if right is None:
            assert "no number of bolts carries it" in step["refused"][0] and step["needs"]
            seen["none"] += 1
        else:
            assert "rows" in step and direct.rows["s2.count"].value == right, (step, right, t, d, tau, fb, ft, pitch, side, wide, load, factor)
            seen["raised" if right > math.ceil(need / bolt * (1 - 1e-9)) else "same"] += 1
    assert min(seen.values()) >= 5, seen


def test_no_number_of_bolts_is_said_with_what_the_joint_lacks():
    direct, step, ask = counted(*_joint(5, 12, 12.5, None, None, 200, 900, 600, wide=120), "150 kN")
    out = direct.reply([{"quote": ask, "needs": step["id"]}])
    assert isinstance(out, Answer) and "no number of bolts carries the load" in out.text and "82.5 kN" in out.text


def test_a_number_that_cannot_be_put_back_says_what_is_not_checked():
    message, entries = _joint(5, 12, 12.5, 60, None, 200, 900, 600)
    direct, step, ask = counted(message.replace("a tensile strength of 200 MPa and ", ""), entries.replace("members.all.tension_strength 200 MPa; ", ""), "150 kN")
    out = direct.reply([{"quote": ask, "rows": ["s2.count"]}])
    assert isinstance(out, Answer) and "tension across the holes" in out.text.split("Not checked:")[1].split("\n")[0]


@pytest.mark.parametrize("ask", ["What bolt diameter is needed to carry 150 kN", "How thick must the plates be to carry 150 kN", "What width is required for 150 kN"])
def test_a_size_that_is_needed_is_not_answered_with_something_else(ask):
    message, entries = _joint(5, 12, 12.5, 60, 20, 200, 900, 600)
    direct = Direct(f"{message} {ask}?")
    assert "rows" in direct.solve("bolted_joint", stated(entries))
    assert "a size that is needed" in direct.reply([{"quote": ask, "rows": ["s1.first"]}])["refused"][0]
    assert isinstance(direct.reply([{"quote": ask, "cannot": "a size"}]), Answer)
