"""Whatever a solver takes by itself and can move a number of the answer is said in the answer's text (ADR-0248, VR-201): the one list is held to the solvers' own settings, to every
sentence their reports can write, and to what happens when a setting is left out."""

import ast
import inspect
import itertools
import math
import re
import textwrap

import pytest
from anisotropy_engine import bolted, joint

from anisotropy_api import direct_rows, direct_taken
from anisotropy_api.direct import ASSUMED, Answer, Direct
from anisotropy_api.direct_taken import METHOD, TAKEN, UNTAKEN, sorted_out, taken
from test_direct import stated

SETTLED = {"bolted_joint": bolted.bolted_path, "bonded_joint": joint.stated_path}


def settings(kind: str) -> set[str]:
    """Every path a description may state, from the solvers' own lists, with * for a row's number."""
    if kind == "bolted_joint":
        out = {f"{table}.{key}" for table, keys in bolted._GROUPS.items() if table not in ("members", "rows") for key in keys} | {f"rows.*.{key}" for key in bolted.ROW_KEYS}
        return out | {f"members.{side}.{key}" for side in ("inner", "outer", "all") for key in bolted._GROUPS["members"]} | {"units", "shear", "kind", "rows.count"}
    out = {f"adherends.{side}.{key}" for side in ("load_in", "load_out") for key in joint._keys("adherends")} | {f"{table}.*.{key}" for table in ("steps", "adhesives") for key in joint._keys(table)}
    out |= {f"{table}.{key}" for table, keys in (("transverse", joint._SHARES), ("bondline", joint.BONDLINE_KEYS), ("temperature", joint.TEMPERATURE_KEYS), ("check", joint.CHECK_KEYS)) for key in keys}
    return out | {"units", "middle", "doubler", "steps.count", "adhesives.count", "applied.load", "applied.shear", "applied.force", "applied.width", "stations.divisions", "axis.from"}


@pytest.mark.parametrize("kind", ["bolted_joint", "bonded_joint"])
def test_every_setting_a_solver_takes_is_sorted_once(kind):
    said, rest = {path for one in TAKEN if one.kind == kind for path in one.paths}, set(UNTAKEN[kind])
    assert all(SETTLED[kind](path.replace("*", "1")) for path in settings(kind) if not path.startswith("held"))
    assert said | rest == settings(kind) and not said & rest


def written(function, to=("out",)) -> set[str]:
    """Every sentence a function can append, from its source: each side of each condition in it, with X for a value."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
    names = {one.targets[0].id: one.value for one in ast.walk(tree) if isinstance(one, ast.Assign) and isinstance(one.targets[0], ast.Name) and isinstance(one.value, ast.JoinedStr)}

    def ways(node) -> list[str]:
        if isinstance(node, ast.Constant):
            return [str(node.value)]
        if isinstance(node, ast.IfExp):
            return ways(node.body) + ways(node.orelse)
        if isinstance(node, ast.JoinedStr):
            return ["".join(parts) for parts in itertools.product(*map(ways, node.values))]
        if isinstance(node, ast.FormattedValue):
            return ways(node.value)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return ["".join(parts) for parts in itertools.product(ways(node.left), ways(node.right))]
        return ways(names[node.id]) if isinstance(node, ast.Name) and node.id in names else ["X"]

    out: set[str] = set()
    for one in ast.walk(tree):
        if isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute) and one.func.attr == "append" and one.func.value.id in to:
            out |= set(ways(one.args[0]))
        if isinstance(one, ast.Assign) and isinstance(one.targets[0], ast.Subscript):
            out |= set(ways(one.value))
    return out


def test_every_sentence_a_report_can_write_is_sorted():
    of_bolts = {re.sub(r"formula X", "", one) for function in (bolted._bolt_assumptions, bolted._assumptions) for one in written(function)}
    assert len(of_bolts) > 25
    of_bolts = {one.replace("The stress concentration is by X", f"The stress concentration is by {words}") for one in of_bolts for words in bolted.CONCENTRATION_WORDS.values()}
    assert not [one for one in of_bolts if not sorted_out("bolted_joint", one)]
    of_bonds = written(direct_rows._joint_left_out, ("taken",))  # what is not checked goes to `out` there, and is in the text already
    assert len(of_bonds) >= 7 and not [one for one in of_bonds if not sorted_out("bonded_joint", one)]


def test_a_sentence_nobody_has_sorted_is_said_whole():
    assert taken("bolted_joint", [], ["The moon is full."], ["bolt_shear_margin"], ["bolt_shear_margin"], "") == ["The moon is full"]
    assert not sorted_out("bolted_joint", "The moon is full.")


def both(path: str, value: str, bonded: bool = False) -> str:
    return "; ".join(f"{table}.{path} {value}" for table in (("adherends.load_in", "adherends.load_out") if bonded else ("members.inner", "members.outer")))


BOLTS = [("The joint is in {shear} shear.", "shear {shear}"), ("There are 4 rows of bolts.", "rows.count 4"), ("Each row has 2 bolts.", "rows.all.bolts 2"), ("The rows are 40 mm apart.", "rows.all.spacing 40 mm"), ("The joint is 60 mm wide.", "layout.width 60 mm"),
         ("The edge distance is 25 mm.", "layout.edge_distance 25 mm"), ("The plates are 5 mm thick.", both("thickness", "5 mm")), ("The plates have E = 70 GPa.", both("modulus", "70 GPa")), ("The plates have a tensile strength of 450 MPa.", both("tension_strength", "450 MPa")),
         ("The plates have a bearing strength of 700 MPa.", both("bearing_strength", "700 MPa")), ("The plates have a shear strength of 270 MPa.", both("shear_strength", "270 MPa")), ("The plates are {material}.", both("material", "{material}")),
         ("The bolts have a diameter of 10 mm.", "bolt.diameter 10 mm"), ("The holes have a diameter of 10.5 mm.", "bolt.hole_diameter 10.5 mm"), ("The bolts have E = 200 GPa.", "bolt.modulus 200 GPa"), ("The bolts have a shear strength of 400 MPa.", "bolt.shear_strength 400 MPa"),
         ("Of the concentration's excess 0.3 stays.", "concentration.relief 0.3"), ("", "concentration.method width_only"), ("", "stiffness.method {method}"), ("", "stiffness.constants {constants}"), ("The joint carries 40 kN.", "applied.force 40 kN")]
BOND = [("Two aluminium straps are bonded in a single lap.", "steps.count 1; adhesives.count 1"), ("Each strap is 2 mm thick.", "steps.1.load_in_thickness 2 mm; steps.1.load_out_thickness 2 mm"), ("The straps have E = 70 GPa.", both("modulus", "70 GPa", True)),
        ("The straps have a tensile strength of 450 MPa.", both("tension_strength", "450 MPa", True)), ("The straps have a transverse shear modulus of 26 GPa.", both("transverse_shear_modulus", "26 GPa", True)), ("The joint is 30 mm wide.", "applied.width 30 mm"),
        ("The overlap is 25 mm.", "steps.1.length 25 mm"), ("The bond is 0.2 mm thick.", "adhesives.1.thickness 0.2 mm"), ("The adhesive has a shear modulus of 900 MPa.", "adhesives.1.shear_modulus 900 MPa"), ("The adhesive has a tensile modulus of 2400 MPa.", "adhesives.1.tensile_modulus 2400 MPa"),
        ("The adhesive has a shear strength of 40 MPa.", "adhesives.1.shear_strength 40 MPa"), ("The adhesive has a plastic strain of 0.3.", "adhesives.1.plastic_strain 0.3"), ("The adhesive has a peel strength of 60 MPa.", "adhesives.1.peel_strength 60 MPa"),
        ("Each strap runs on 100 mm outside the bond.", both("free_length", "100 mm", True)), ("The joint carries 6 kN.", "applied.force 6 kN")]


def bolts(shear: str, material: str) -> list[tuple[str, str]]:
    words = {"shear": shear, "material": material, "method": "half_joint" if shear == "double" else "whole_joint", "constants": "bolted_composite" if material == "composite" else "riveted_metal"}
    return [(one.format(**words), entries.format(**words)) for one, entries in BOLTS]


ONE_ROW = [("There is one row of bolts.", "rows.count 1") if entries.startswith("rows.count") else (words, entries) for words, entries in bolts("single", "metal") if not entries.startswith(("stiffness", "rows.all.spacing", "bolt.modulus"))]
DOUBLE = [("Two aluminium straps are bonded on both faces of a middle plate in a double lap.", "middle load_in; steps.count 1; adhesives.count 1"), ("The middle plate is 4 mm thick and each strap 2 mm.", "steps.1.load_in_thickness 4 mm; steps.1.load_out_thickness 2 mm"), *BOND[2:]]


def solved(kind: str, parts, *without: int):
    used = [one for n, one in enumerate(parts) if n not in without]
    direct = Direct(" ".join(words for words, _ in used if words) + " What are the results?")
    found = direct.solve(kind, stated("; ".join([*(["units mm-MPa"] if kind == "bolted_joint" else []), *(entries for _, entries in used)])))
    return direct if "rows" in found else None


def of(direct: Direct, row: str) -> tuple[str, set[str]]:
    """A result's own name, and what the answer that gives it alone says was assumed, or is not checked."""
    return direct.rows[row].name, {*direct._took("s1", {row}), *(direct.calls["s1"].notes if direct._turns_on_what_fails(row) else [])}


@pytest.mark.parametrize(("kind", "parts"), [("bolted_joint", bolts(shear, material)) for shear in ("single", "double") for material in ("metal", "composite")] + [("bolted_joint", ONE_ROW), ("bonded_joint", BOND), ("bonded_joint", DOUBLE)],
                         ids=["single metal", "single composite", "double metal", "double composite", "one row", "bond", "double lap"])
def test_a_setting_left_out_that_moves_a_result_is_said_with_it(kind, parts):
    """Each setting is left out in turn, with its sentence. A result that is still given and is another number has a new line of what was assumed, or another name. It asks nothing of
    the list, so it holds whatever the list leaves out."""
    full, silent, moved = solved(kind, parts), [], 0
    assert full is not None
    for n, (_, entries) in enumerate(parts):
        if "applied.force" in entries or (less := solved(kind, parts, n)) is None:
            continue
        for row in less.rows:
            if row not in full.rows or isinstance(less.rows[row].value, str) or math.isclose(less.rows[row].value, full.rows[row].value, rel_tol=1e-5, abs_tol=1e-9):
                continue
            moved += 1
            (name, said), (was, before) = of(less, row), of(full, row)
            if name == was and not said - before:
                silent.append((entries, row))
    assert moved > 20 and not silent, silent[:12]


# what a message may say beside a joint, each in two ways where it is a number: said or not, no result may move with nothing said
LEAN = "shear {shear}; members.all.thickness 5 mm; members.all.tension_strength 450 MPa; members.all.bearing_strength 700 MPa; bolt.diameter 12 mm; bolt.shear_strength 1100 MPa"
SPRUNG = "; members.all.modulus 70 GPa; bolt.modulus 200 GPa"
ACROSS = ("layout.pitch 60 mm", "layout.width 180 mm", "rows.all.bolts 3", "layout.side_distance 30 mm")
MORE = {
    "layout.pitch": ("50 mm", "60 mm", "70 mm"), "layout.width": ("150 mm", "180 mm", "240 mm"), "layout.side_distance": ("20 mm", "25 mm", "30 mm", "45 mm"), "rows.all.bolts": ("1", "2", "3", "4"), "layout.edge_distance": ("25 mm", "40 mm"),
    "members.inner.edge_distance": ("30 mm",), "rows.all.spacing": ("40 mm", "80 mm"), "bolt.hole_diameter": ("12.5 mm", "14 mm"), "rows.1.share": ("0.2", "0.6"), "rows.1.bolt_load": ("3 kN",), "concentration.relief": ("0.3",),
    "members.all.shear_strength": ("120 MPa",), "members.outer.concentration": ("2.6",), "layout.width 200 mm; rows.all.bolts": ("2", "4"), "members.all.material": ("metal", "composite"), "stiffness.constants": ("riveted_metal", "bolted_composite"), "stiffness.method": ("half_joint",),
}
SENTENCE = {
    "layout.pitch": "The bolts are {} apart across the load.", "layout.width": "The joint is {} wide.", "layout.side_distance": "The side distance is {}.", "rows.all.bolts": "Each row has {} bolts.", "layout.edge_distance": "The edge distance is {}.",
    "members.inner.edge_distance": "The edge distance of one is {}.", "rows.all.spacing": "The rows are spaced {}.", "bolt.hole_diameter": "The hole diameter is {}.", "rows.1.share": "The first row carries {} of the load.", "rows.1.bolt_load": "Each bolt of row 1 carries {}.",
    "concentration.relief": "Of the concentration's excess {} stays.", "members.all.shear_strength": "The plates have a shear strength of {}.", "members.outer.concentration": "The stress concentration factor is {}.", "members.all.material": "The plates are {}.",
}
COVERED = {"members.outer.concentration": "the stress concentration at the holes", "members.all.shear_strength": "shear-out behind the holes"}  # said already of the other plate or the other holes too
BASE = ("The joint has {rows} of bolts in {shear} shear. The plates are 5 mm thick, with a tensile strength of 450 MPa and a bearing strength of 700 MPa. The plates have E = 70 GPa and the bolts have E = 200 GPa. The bolt diameter is 12 mm. "
        "The bolts have a shear strength of 1100 MPa. ")


def lean(entries: list[str]) -> Direct | None:
    """The joint of some entries, with a sentence for each that a number or a word of the message has to hold."""
    given = dict(one.split(" ", 1) for one in "; ".join(entries).split("; "))
    rows = {"1": "1 row", "3": "3 rows"}[given["rows.count"]]
    said = " ".join(SENTENCE[path].format(value) for path, value in given.items() if path in SENTENCE) + (" The joint carries 80 kN." if "applied.force" in given else "") + (" The bolts share the load equally." if given.get("stiffness.method") == "equal" else "")
    direct = Direct(BASE.format(rows=rows, shear=given["shear"]) + said + " What are the results?")
    return direct if "rows" in direct.solve("bolted_joint", stated("; ".join(["units mm-MPa", *entries]))) else None


def lean_joints() -> list[list[str]]:
    out = []
    for rows, shear in (("rows.count 1", "single"), ("rows.count 3" + SPRUNG + "; rows.all.spacing 60 mm", "double"), ("rows.count 3; stiffness.method equal", "single")):
        for size in (1, 2, 3):
            for across in itertools.combinations(ACROSS, size):
                for more in ((), ("applied.force 80 kN",), ("layout.edge_distance 30 mm", "members.all.material composite")):
                    out.append([rows, LEAN.format(shear=shear), *across, *more])
    return out


def test_a_setting_added_that_moves_a_result_was_said_to_be_taken():
    """The other way round, and for every value the solver works out: whatever a message could say more of a joint, a result that moves with it had said what was taken in its place."""
    silent, moved, worked = [], 0, 0
    for entries in lean_joints():
        if (less := lean(entries)) is None:
            continue
        worked += 1
        given = {one.split(" ")[0] for one in "; ".join(entries).split("; ")}
        for path, values in MORE.items():
            if any(one.split(" ")[0] in given for one in path.split("; ")) or path.startswith("rows.1.") and ("rows.count 1" in entries[0] or "stiffness.method" in given):
                continue
            for value in values:
                if path.startswith("stiffness") and "rows.count 1" in entries[0] or (full := lean([*entries, f"{path} {value}"])) is None:
                    continue
                for row in less.rows:
                    if row not in full.rows or isinstance(less.rows[row].value, str) or math.isclose(less.rows[row].value, full.rows[row].value, rel_tol=1e-5, abs_tol=1e-9):
                        continue
                    moved += 1
                    (name, said), (was, after) = of(less, row), of(full, row)
                    if name == was and not said - after and not any(COVERED.get(path, "\0") in one for one in said):
                        silent.append((entries[0][:12], *entries[2:], f"{path} {value}", row))
    assert worked > 60 and moved > 1000 and not silent, (worked, moved, len(silent), silent[:12])


ROW = "Two aluminium plates 4 mm thick are joined by one row of bolts in single shear. The bolt diameter is 12 mm. The bolts are 24 mm apart across the load. The plates have a tensile strength of 450 MPa. The bolts have a shear strength of 400 MPa. {}?"
ROW_IN = "units mm-MPa; shear single; rows.count 1; layout.pitch 24 mm; members.all.thickness 4 mm; members.all.material metal; members.all.tension_strength 450 MPa; bolt.diameter 12 mm; bolt.shear_strength 400 MPa"


def answered(message: str, entries: str, quote: str, rows: list[str]) -> str:
    direct = Direct(message)
    found = direct.solve("bolted_joint", stated(entries))
    assert "rows" in found, found
    answer = direct.reply([{"quote": quote, "rows": rows}])
    assert isinstance(answer, Answer), answer
    return answer.text


def test_the_hole_taken_is_said_with_a_load_it_can_move_and_not_with_one_it_cannot():
    ask = "What load per mm of width can the joint carry"
    text = answered(ROW.format(ask), ROW_IN, ask, ["s1.first_load"])
    assert text.count(ASSUMED) == 1 and "holes of 12 mm, the bolts' own diameter" in text
    ask = "What load per mm of width shears the bolts"
    text = answered(ROW.format(ask), ROW_IN, ask, ["s1.bolt_shear_load"])
    assert "the bolts' own diameter" not in text and "stress concentration" not in text


SHARES = ("Two aluminium plates 5 mm thick are joined by 3 rows of 2 bolts in single shear, with holes of 10 mm. The bolt diameter is 10 mm. The bolts have a shear strength of 380 MPa. The joint carries 40 kN. The width is 60 mm. {} What is the margin of safety of the bolts in shear?")
SHARES_IN = "units mm-MPa; shear single; rows.count 3; rows.all.bolts 2; layout.width 60 mm; members.all.thickness 5 mm; members.all.material metal; bolt.diameter 10 mm; bolt.hole_diameter 10 mm; bolt.shear_strength 380 MPa; applied.force 40 kN; "


ACROSS_ASK = "What load can the joint carry"
ACROSS_SAID = ("Two aluminium plates 5 mm thick{wide} are joined by one row of {bolts} in single shear, with holes of 12.5 mm. The bolt diameter is 12 mm. The bolts are 60 mm apart across the load{side}. The plates have a tensile strength of 450 MPa and a bearing strength of 1900 MPa. "
               "The bolts have a shear strength of 1100 MPa. What load can the joint carry?")
ACROSS_IN = ("units mm-MPa; shear single; rows.count 1; layout.pitch 60 mm; members.all.thickness 5 mm; members.all.material metal; members.all.tension_strength 450 MPa; members.all.bearing_strength 1900 MPa; bolt.diameter 12 mm; bolt.hole_diameter 12.5 mm; "
             "bolt.shear_strength 1100 MPa")


@pytest.mark.parametrize(("wide", "bolts", "side", "more", "load", "said"), [
    ("", "2 bolts", "", "; rows.all.bolts 2", 213750, "a width of 120 mm, 60 mm for each bolt"),  # (120 - 25) x 5 x 450
    ("", "2 bolts", ", 20 mm from each side of the plates", "; rows.all.bolts 2; layout.side_distance 20 mm", 168750, "width 100 mm (worked out as 60 mm and twice 20 mm)"),  # (100 - 25) x 5 x 450
    (" and 160 mm wide", "bolts", ", 20 mm from each side of the plates", "; layout.width 160 mm; layout.side_distance 20 mm", 275625, "3 (worked out as 160 mm less twice 20 mm, over 60 mm, and one more)"),  # (160 - 37.5) x 5 x 450
])
def test_the_width_and_the_number_of_bolts_are_the_messages_own_or_said(wide, bolts, side, more, load, said):
    text = answered(ACROSS_SAID.format(wide=wide, bolts=bolts, side=side), ACROSS_IN + more, ACROSS_ASK, ["s1.first_total"])
    assert f": {load} N" in text and said in text


@pytest.mark.parametrize(("wide", "bolts", "side", "more", "asks"), [
    (" and 120 mm wide", "bolts", "", "; layout.width 120 mm", "How many bolts does each row have?"),  # 2 as well as 1
    (" and 150 mm wide", "bolts", ", 20 mm from each side of the plates", "; layout.width 150 mm; layout.side_distance 20 mm", "How many bolts does each row have?"),
    (" and 120 mm wide", "2 bolts", ", 20 mm from each side of the plates", "; layout.width 120 mm; rows.all.bolts 2; layout.side_distance 20 mm", "Can you tell me whether the width is 120 mm or the 100 mm that 2 bolts 60 mm apart with 20 mm to each side take?"),
])
def test_what_the_message_leaves_open_or_says_two_ways_across_the_width_is_asked(wide, bolts, side, more, asks):
    direct = Direct(ACROSS_SAID.format(wide=wide, bolts=bolts, side=side))
    found = direct.solve("bolted_joint", stated(ACROSS_IN + more))
    assert "s1.first_total" not in direct.rows and "s1.bolt_shear_per_bolt" in direct.rows and found["needs_for_the_rest"] == asks


def test_a_distance_to_the_side_left_out_is_not_passed_over_where_a_width_is_taken():
    direct = Direct(ACROSS_SAID.format(wide="", bolts="2 bolts", side=", 20 mm from each side of the plates"))
    direct.solve("bolted_joint", stated(ACROSS_IN + "; rows.all.bolts 2"))
    assert "20 mm" in direct.reply([{"quote": ACROSS_ASK, "rows": ["s1.first_total"]}])["refused"][0]


def test_what_is_there_at_the_first_failure_names_the_strengths_not_stated():
    ask, message = "What is the load on one bolt when the joint fails", ACROSS_SAID.replace(" a tensile strength of 450 MPa and", "").replace(ACROSS_ASK, "What is the load on one bolt when the joint fails")
    entries = ACROSS_IN.replace("members.all.tension_strength 450 MPa; ", "") + "; rows.all.bolts 2"
    text = answered(message.format(wide="", bolts="2 bolts", side=""), entries, ask, ["s1.bolt_load"])
    assert ": 114000 N" in text and "Not checked: tension across the holes in both plates" in text


def test_the_bolts_part_of_the_load_is_said_where_no_width_is_stated():
    ask = "What is the margin of safety of the bolts in shear"
    text = answered(SHARES.format("Each row carries 0.2 of the load.").replace("The width is 60 mm.", "The plates are flat."), SHARES_IN.replace("layout.width 60 mm; ", "") + "rows.all.share 0.2", ask, ["s1.bolt_shear_margin"])
    assert "the bolts together carrying 60 % of the load" in text


def test_rows_with_no_share_stated_are_said_to_share_the_rest():
    ask = "What is the margin of safety of the bolts in shear"
    text = answered(SHARES.format("The first row carries 0.4 of the load."), SHARES_IN + "rows.1.share 0.4", ask, ["s1.bolt_shear_margin"])
    assert "the rows with no share stated sharing the rest of the load alike" in text and "each row taken to carry the share stated" not in text
    text = answered(SHARES.format("Each row carries 0.2 of the load."), SHARES_IN + "rows.all.share 0.2", ask, ["s1.bolt_shear_margin"])
    assert "each row taken to carry the share stated for it" in text and "the bolts together carrying 60 % of the load" in text and "with no share stated" not in text


def test_a_relief_stated_for_plates_of_no_stated_material_is_said_to_be_a_composites():
    for material, said in (("composite", False), (None, True)):
        parts = [one for one in bolts("single", "composite") if material or ".material" not in one[1]]
        direct = solved("bolted_joint", parts)
        assert any("0.3 of the stress concentration's excess over 1 kept in both plates, as in a composite" in one for one in of(direct, "s1.net_section_inner_margin")[1]) is said


def test_the_last_holes_not_checked_for_shear_out_are_named_with_the_others():
    less = solved("bolted_joint", [one for one in bolts("double", "metal") if "edge_distance" not in one[1]])
    names = [row.name for key, row in less.rows.items() if "shear_out" in key]
    assert names and all("not counting the holes nearest the plate's end" in name for name in names)
    assert not any("not counting the holes" in row.name for row in solved("bolted_joint", bolts("double", "metal")).rows.values())


RIVETS = ("Two {}plates 2 mm thick and 60 mm wide are joined by 4 rows of 3 rivets of 5 mm in single shear, with holes of 5 mm. The rows are 20 mm apart. The rivets have a shear strength of 200 MPa and E = 70 GPa. Both plates have E = 70 GPa. The joint carries 10 kN. "
          "What is the margin of safety of the rivets in shear?")
RIVETS_IN = ("units mm-MPa; shear single; rows.count 4; rows.all.bolts 3; rows.all.spacing 20 mm; layout.width 60 mm; applied.force 10 kN; members.all.thickness 2 mm; members.all.modulus 70 GPa; bolt.diameter 5 mm; bolt.hole_diameter 5 mm; "
             "bolt.shear_strength 200 MPa; bolt.modulus 70 GPa")


def test_rivets_are_worked_with_their_own_constants():
    ask = "What is the margin of safety of the rivets in shear"
    for more in ("", "; stiffness.constants bolted_metal"):
        found = Direct(RIVETS.format("aluminium ")).solve("bolted_joint", stated(RIVETS_IN + more))
        assert "rows" not in found and "riveted_metal" in found["refused"][0]
    text = answered(RIVETS.format(""), RIVETS_IN, ask, ["s1.bolt_shear_margin"])  # nothing says the plates are metal, so what was taken is said
    assert "the bolts' stiffness as in bolted metal plates" in text.split(ASSUMED)[1]
    text = answered(RIVETS.format("aluminium "), RIVETS_IN + "; members.all.material metal; stiffness.constants riveted_metal", ask, ["s1.bolt_shear_margin"])
    assert "as in riveted metal plates" in text and "as in bolted" not in text
    text = answered(RIVETS.format("carbon/epoxy "), RIVETS_IN + "; members.all.material composite", ask, ["s1.bolt_shear_margin"])
    assert "the bolts' stiffness as in bolted carbon/epoxy plates" in text.split(ASSUMED)[1]


def test_no_sentence_kept_in_the_fold_is_a_choice_too():
    """A sentence is a choice said in the text, or one of the method's, and the second only for a reason beside it."""
    assert all(re.compile(one) for held in METHOD.values() for one in held)
    assert len({one.words for one in TAKEN}) == len(TAKEN) and direct_taken.SAME != direct_taken.SAID
