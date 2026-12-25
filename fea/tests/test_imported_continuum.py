"""One layer of continuum shells read as the shell on its mid-surface (ADR-0105 amendment 3).

The proof is a twin: the same strip written once as four-node shells and once as continuum shells, every value invented, must be
the same model. The continuum form is written wherever the file may put it (any height, its plies as relative thicknesses, its
plies stacked along any of the element's own directions), held, loaded and coupled on both faces, and answers as the shell does:
what was read, the first solve, and the pull to failure. What cannot be said of a shell on a mid-surface is refused in words.
"""

from __future__ import annotations

import pytest

from anisotropy_fea.abaqus_reader import parse_deck
from anisotropy_fea.continuum_shell import FACES, STACKS, mid_surface
from anisotropy_fea.imported import import_model, unread
from anisotropy_fea.model import DeckError

LENGTH, WIDTH, PLY_MM = 60.0, 12.0, 0.2  # mm
ALONG, ACROSS = 20, 4
ANGLES = (45.0, 0.0, -45.0, 90.0, 90.0, -45.0, 0.0, 45.0)
THICK = PLY_MM * len(ANGLES)
E1, E2, NU, G12 = 130000.0, 8000.0, 0.28, 4500.0  # MPa, invented
XT, XC, YT, YC, SL, ST = 1900.0, 1100.0, 55.0, 190.0, 80.0, 60.0  # MPa, invented
GF, GM = 90.0, 1.2  # N/mm, invented
MOVE = 1.5  # mm
COUNT = (ALONG + 1) * (ACROSS + 1)
SOFTENS = (f"*Damage Initiation, criterion=HASHIN\n{XT}, {XC}, {YT}, {YC}, {SL}, {ST}\n"
           f"*Damage Evolution, type=ENERGY\n{GF}, {GF}, {GM}, {GM}")
STRONG = f"*Fail Stress\n{XT}, {XC}, {YT}, {YC}, {SL}"
STATIC = "*Static\n0.1, 1., 1e-05, 0.1"
# how each stack direction lists a continuum shell's nodes for the bottom face b1..b4 and the top face t1..t4 to be the stacked ones
LISTED = {3: "b1 b2 b3 b4 t1 t2 t3 t4", 1: "b1 t1 t2 b2 b4 t4 t3 b3", 2: "b1 b4 t4 t1 b2 b3 t3 t2"}


def strip(solid: bool, *, level: float = 0.0, relative: float | None = None, stack: int | str | None = None, material: str = SOFTENS,
          held: str = "*Boundary\nHeld, ENCASTRE", procedure: str = STATIC, moved: str = f"*Boundary\nPulled, 1, 1, {MOVE}\nPulled, 2, 3",
          loads: str = "", extra: str = "", section: str = "", thickness=lambda i, j: THICK, lift=lambda i, j: 0.0,
          sets: dict[str, str] | None = None, kind: str = "SC8R", placed: str = "") -> str:
    """The strip as a deck: four-node shells, or with `solid` one layer of continuum shells whose bottom face stands at `level`.
    Every node set holds both faces unless `sets` states one. `relative`, a ply's thickness as the section writes it."""
    grid = [(i, j) for j in range(ACROSS + 1) for i in range(ALONG + 1)]
    lines = ["*Heading", "a strip written for a test, every value invented", "*Part, name=Strip", "*Node"]
    if solid:
        lines += [f"{n + 1}, {LENGTH * i / ALONG:g}, {WIDTH * j / ACROSS:g}, {level + lift(i, j):g}" for n, (i, j) in enumerate(grid)]
        lines += [f"{COUNT + n + 1}, {LENGTH * i / ALONG:g}, {WIDTH * j / ACROSS:g}, {level + lift(i, j) + thickness(i, j):g}" for n, (i, j) in enumerate(grid)]
    else:
        lines += [f"{n + 1}, {LENGTH * i / ALONG:g}, {WIDTH * j / ACROSS:g}, 0." for n, (i, j) in enumerate(grid)]
    lines.append(f"*Element, type={kind if solid else 'S4R'}")
    for j in range(ACROSS):
        for i in range(ALONG):
            a = j * (ALONG + 1) + i + 1
            bottom = dict(zip(("b1", "b2", "b3", "b4"), (a, a + 1, a + ALONG + 2, a + ALONG + 1)))
            nodes = {**bottom, **{f"t{k}": bottom[f"b{k}"] + COUNT for k in range(1, 5)}}
            listed = LISTED[stack if isinstance(stack, int) else 3].split() if solid else ["b1", "b2", "b3", "b4"]
            lines.append(f"{j * ALONG + i + 1}, " + ", ".join(str(nodes[name]) for name in listed))
    stacked = f", stack direction={stack}" if solid and stack is not None else ""
    lines += ["*Elset, elset=All, generate", f"1, {ALONG * ACROSS}, 1",
              "*Orientation, name=Ori-1", "1., 0., 0., 0., 1., 0.", "3, 0.",
              f"*Shell Section, elset=All, composite, orientation=Ori-1{stacked}{section}"]
    lines += [f"{relative if solid and relative is not None else PLY_MM}, 3, Tape, {angle:g}" for angle in ANGLES]
    both = lambda labels: ", ".join(str(n) for n in labels + ([n + COUNT for n in labels] if solid else []))  # noqa: E731
    named = {"Held": both([j * (ALONG + 1) + 1 for j in range(ACROSS + 1)]),
             "Pulled": both([j * (ALONG + 1) + ALONG + 1 for j in range(ACROSS + 1)]), "Corner": both([1]), **(sets or {})}
    lines += ["*End Part", "*Assembly, name=Assembly", "*Instance, name=Strip-1, part=Strip", placed, "*End Instance"]
    for name, labels in named.items():
        lines += [f"*Nset, nset={name}, instance=Strip-1", labels]
    lines += ["*Elset, elset=EndEls, instance=Strip-1", ", ".join(str(j * ALONG + ALONG) for j in range(ACROSS)),
              extra, "*End Assembly", "*Material, name=Tape", material, "*Elastic, type=LAMINA", f"{E1}, {E2}, {NU}, {G12}, {G12}, 3000.",
              held, "*Step, name=Pull", procedure, moved, loads, "*End Step"]
    return "\n".join(line for line in lines if line) + "\n"


def brought(text: str) -> dict:
    return import_model(text.encode("utf-8"), "strip.inp", "mm-MPa")


def pulled(answer: dict) -> dict:
    assert answer["state"] == "solved", answer["problem"]
    return answer["pull"]["progressive"]["moved"][0]


def same_pull(found: dict, shell: dict) -> None:
    assert found["start_stiffness_n_per_mm"] == pytest.approx(shell["start_stiffness_n_per_mm"], rel=1e-4)
    assert found["first_failure"]["force_n"] == pytest.approx(shell["first_failure"]["force_n"], rel=1e-4)
    assert found["largest_force_n"] == pytest.approx(shell["largest_force_n"], rel=1e-4)
    assert found["at_move_mm"] == pytest.approx(shell["at_move_mm"], rel=1e-4)


SHELL = None


def shell_pull() -> dict:
    global SHELL
    if SHELL is None:
        SHELL = brought(strip(False, moved=f"*Boundary\nPulled, 1, 1, {MOVE}\nPulled, 2, 6"))
    return SHELL


def test_a_strip_of_continuum_shells_is_the_strip_of_shells_on_its_mid_surface():
    """Read, solved once and followed to failure, it answers as the shell does; the reading says what was done with it."""
    shell, solid = shell_pull(), brought(strip(True))
    same_pull(pulled(solid), pulled(shell))
    assert solid["fields"]["summary"]["reaction"]["value"] == pytest.approx(shell["fields"]["summary"]["reaction"]["value"], rel=1e-6)
    reading = solid["reading"]
    assert reading["element_types"] == {"SC8R": ALONG * ACROSS} and reading["elements"] == ALONG * ACROSS
    assert reading["nodes"] == COUNT  # the two faces' nodes are one
    assert reading["layup"] == shell["reading"]["layup"]
    assert reading["sections"][0]["thickness"] == pytest.approx(THICK)
    assert any("80 continuum shells (SC8R) are read as the shell on their mid-surface, 1.6 thick" in note for note in reading["notes"])
    assert any("rotations on continuum shell nodes" in skipped for skipped in reading["skipped"])  # ENCASTRE names six, a brick's node has three
    assert pulled(solid)["support"] == "Pulled"


@pytest.mark.parametrize("level", [3.7, -0.8, -25.0])
def test_where_the_file_puts_the_plate_along_z_changes_nothing(level):
    same_pull(pulled(brought(strip(True, level=level))), pulled(shell_pull()))


def test_a_part_of_continuum_shells_placed_along_z_is_the_same_plate():
    """The instance's move along z only says where the plate stands; a part of four-node shells moved off its plane stays refused."""
    same_pull(pulled(brought(strip(True, level=1.0, placed="0., 0., -7.5"))), pulled(shell_pull()))
    refused = brought(strip(False, placed="0., 0., -7.5", moved=f"*Boundary\nPulled, 1, 1, {MOVE}\nPulled, 2, 6"))
    assert refused["state"] == "refused" and "is moved by -7.5 along z" in refused["problem"]["message"]


def test_a_continuum_shells_layer_lines_are_relative_thicknesses():
    """Its thickness is the distance between its faces; the plies share it in the proportion the section writes, whatever the
    numbers add up to, and the reading says so."""
    answer = brought(strip(True, relative=1.0))
    same_pull(pulled(answer), pulled(shell_pull()))
    assert answer["reading"]["sections"][0]["thickness"] == pytest.approx(THICK)
    assert any("the plies of section 'All' are stated as 8 in all and take their shares of 1.6" in note for note in answer["reading"]["notes"])
    # stated as they stand, nothing is said of a scale
    assert not any("take their shares" in note for note in brought(strip(True))["reading"]["notes"])


@pytest.mark.parametrize("stack", [1, 2, 3, "ORIENTATION"])
def test_the_plies_are_stacked_along_the_direction_the_section_states(stack):
    """With stack direction 1 or 2 the stacked faces are other faces of the element as it lists its nodes; listed so that they
    are the plate's bottom and top, the model is the same. ORIENTATION takes the element direction along the plate's normal."""
    same_pull(pulled(brought(strip(True, stack=stack))), pulled(shell_pull()))


def test_each_stack_direction_keeps_the_element_right_handed_and_names_every_face():
    """The bottom and top of each stack direction are opposite faces, the four pairs across it are edges of the element, and each
    of the six faces is the mid-surface's bottom, its top or one of its four edges, each once."""
    edges = {frozenset(pair) for face in FACES.values() for pair in zip(face, face[1:] + face[:1])}
    for low, high in STACKS.values():
        assert set(low) | set(high) == set(range(8)) and not set(low) & set(high)
        assert all(frozenset((b, t)) in edges for b, t in zip(low, high))
        assert all(frozenset(pair) in edges for pair in zip(low, low[1:] + low[:1]))
    corners = {0: (0, 0, 0), 1: (1, 0, 0), 2: (1, 1, 0), 3: (0, 1, 0), 4: (0, 0, 1), 5: (1, 0, 1), 6: (1, 1, 1), 7: (0, 1, 1)}
    for stack, turned in ((3, (0, 1, 2)), (1, (1, 2, 0)), (2, (2, 0, 1))):
        # the unit cube turned so that the element's own direction `stack` is along +z
        xyz = [tuple(float(corners[k][axis]) for axis in turned) for k in range(8)]
        mid = mid_surface("cube", list(range(1, 9)), xyz, [tuple(range(1, 9))], stack)
        assert mid.thickness == 1.0 and sorted(mid.sides.values()) == ["E1", "E2", "E3", "E4", "SNEG", "SPOS"]
        (a, b, c, d), at = mid.connectivity[0], dict(zip(mid.labels, mid.xyz))
        area = 0.5 * sum(at[p][0] * at[q][1] - at[q][0] * at[p][1] for p, q in ((a, b), (b, c), (c, d), (d, a)))
        assert area == pytest.approx(1.0)  # counterclockwise seen from the top: its normal runs from the bottom face to the top
    leaning = [(float(x + 0.3 * z), float(y), float(z)) for x, y, z in corners.values()]
    with pytest.raises(DeckError, match="stacked along a direction other than z"):
        mid_surface("cube", list(range(1, 9)), leaning, [tuple(range(1, 9))], 3)


def test_a_force_on_both_faces_is_their_sum_on_the_mid_surface():
    """Half the force on each face's node is the whole force on the shell's node."""
    shell = brought(strip(False, material=STRONG, held="*Boundary\nHeld, ENCASTRE", moved="", loads="*Cload\nPulled, 1, 600."))
    solid = brought(strip(True, material=STRONG, held="*Boundary\nHeld, ENCASTRE", moved="", loads="*Cload\nPulled, 1, 300."))
    assert solid["state"] == shell["state"] == "solved"
    assert solid["fields"]["summary"]["max_displacement"]["value"] == pytest.approx(shell["fields"]["summary"]["max_displacement"]["value"], rel=1e-9)
    # stated face by face in two sets, it is the same force
    faces = {"Low": ", ".join(str(j * (ALONG + 1) + ALONG + 1) for j in range(ACROSS + 1)),
             "High": ", ".join(str(j * (ALONG + 1) + ALONG + 1 + COUNT) for j in range(ACROSS + 1))}
    apart = brought(strip(True, material=STRONG, moved="", sets=faces, loads="*Cload\nLow, 1, 300.\nHigh, 1, 300."))
    assert apart["fields"]["summary"]["max_displacement"]["value"] == pytest.approx(shell["fields"]["summary"]["max_displacement"]["value"], rel=1e-9)


def test_a_pressure_on_a_side_face_is_the_same_force_on_the_mid_surfaces_edge():
    """A pressure p on the end face pushes p times the thickness on each length of the shell's edge; negative, it pulls."""
    surface = "*Surface, type=ELEMENT, name=End\nEndEls, {side}"
    shell = brought(strip(False, material=STRONG, moved="", extra=surface.format(side="E2"), loads=f"*Dsload\nEnd, EDNOR, {-50.0 * THICK}"))
    solid = brought(strip(True, material=STRONG, moved="", extra=surface.format(side="S4"), loads="*Dsload\nEnd, P, -50."))
    assert solid["state"] == shell["state"] == "solved", solid["problem"]
    assert solid["fields"]["summary"]["max_displacement"]["value"] == pytest.approx(shell["fields"]["summary"]["max_displacement"]["value"], rel=1e-9)
    assert solid["fields"]["summary"]["max_displacement"]["value"] == pytest.approx(50.0 * LENGTH / 49000.0, rel=0.15)  # about p L / Ex


COUPLED = ("*Node\n9001, 60., 6., {z}\n*Nset, nset=Ref\n9001,\n*Surface, type=NODE, name=End\nPulled, 1.\n"
           "*Coupling, constraint name=Grip, ref node=Ref, surface=End\n*Kinematic")


def test_a_coupling_of_both_faces_carries_the_mid_surface_as_the_shells_coupling_does():
    moved = f"*Boundary\nRef, 1, 1, {MOVE}\nRef, 2, 6"
    shell = pulled(brought(strip(False, extra=COUPLED.format(z=0.0), moved=moved)))
    solid = pulled(brought(strip(True, level=2.0, extra=COUPLED.format(z=2.0 + THICK / 2), moved=moved)))  # the reference point at mid-height
    assert solid["support"] == shell["support"] == "End"
    same_pull(solid, shell)
    same_pull(solid, pulled(shell_pull()))


def test_a_reference_point_off_the_mid_surface_carries_the_plate_only_where_it_cannot_turn():
    """Held against every rotation it moves the plate's end as one on the mid-surface does, wherever it stands along z; free to
    turn about x or y it would bend the plate about its distance from the mid-surface, which is refused with what to do."""
    held = pulled(brought(strip(True, level=2.0, extra=COUPLED.format(z=0.0), moved=f"*Boundary\nRef, 1, 1, {MOVE}\nRef, 2, 6")))
    same_pull(held, pulled(shell_pull()))
    free = brought(strip(True, level=2.0, extra=COUPLED.format(z=0.0), moved=f"*Boundary\nRef, 1, 1, {MOVE}\nRef, 2, 3"))
    assert free["state"] == "refused"
    assert "reference node 9001 stands 2.8 below the plate's mid-surface (z = 2.8) with its rotations about x and y free" in free["problem"]["message"]
    assert "hold its rotations, as a grip does, or put it at the plate's mid-thickness" in free["problem"]["message"]


def low_face(name: str) -> dict[str, str]:
    first = {"Held": 1, "Pulled": ALONG + 1}[name]
    return {name: ", ".join(str(j * (ALONG + 1) + first) for j in range(ACROSS + 1))}


@pytest.mark.parametrize(("change", "words"), [
    ({"thickness": lambda i, j: THICK * (1 + 0.1 * i / ALONG)}, "its continuum shells are 1.6 to 1.76 thick; a plate of one thickness is read"),
    ({"lift": lambda i, j: 0.05 * i}, "the bottom face of its continuum shells is not flat"),
    ({"thickness": lambda i, j: -THICK}, "its continuum shells are stacked along -z"),
    ({"section": ", stack direction=4"}, "stack direction=4 is not known; 1, 2, 3 or ORIENTATION is"),
    ({"sets": low_face("Held")}, "the boundary holds node Strip-1.1 along x and leaves the node across the thickness from it (Strip-1.106) free"),
    ({"sets": low_face("Pulled")}, "leaves the node across the thickness from it"),
    ({"moved": "", "loads": "*Cload\nPulled, 1, 10.", "sets": low_face("Pulled")}, "is not the same on the node across the thickness from it"),
    ({"moved": "", "loads": "*Cload\nPulled, 5, 10."}, "a moment on a node of continuum shells, which has no rotations"),
    ({"extra": COUPLED.format(z=THICK / 2), "sets": low_face("Pulled"), "moved": f"*Boundary\nRef, 1, 1, {MOVE}\nRef, 2, 6"},
     "coupling 'Grip' takes node Strip-1.21 and not the node across the thickness from it"),
])
def test_what_is_no_shell_on_a_mid_surface_is_refused_in_words(change, words):
    answer = brought(strip(True, **change))
    assert answer["state"] == "refused", answer["reading"]
    assert words in answer["problem"]["message"], answer["problem"]["message"]


def test_nodes_listed_for_one_stack_direction_and_read_with_another_are_not_a_plate():
    """The same eight nodes mean another element when the plies are stacked along another of its directions: its bottom and top
    are then faces that neighbours share, a stack of elements, and the refusal says where the direction is stated."""
    text = strip(True, stack=1).replace(", stack direction=1", "")
    answer = brought(text)
    assert answer["state"] == "refused"
    assert "more than one continuum shell through the thickness" in answer["problem"]["message"]
    assert "states it with stack direction=1 or 2" in answer["problem"]["message"]


def test_two_continuum_shells_through_the_thickness_are_refused():
    """A second layer of elements on top of the first: the first's top nodes are the second's bottom ones."""
    text = strip(True)
    nodes = "\n".join(f"{2 * COUNT + n + 1}, {LENGTH * i / ALONG:g}, {WIDTH * j / ACROSS:g}, {2 * THICK:g}"
                      for n, (i, j) in enumerate((i, j) for j in range(ACROSS + 1) for i in range(ALONG + 1)))
    elements = []
    for j in range(ACROSS):
        for i in range(ALONG):
            a = j * (ALONG + 1) + i + 1 + COUNT
            low = [a, a + 1, a + ALONG + 2, a + ALONG + 1]
            elements.append(f"{ALONG * ACROSS + j * ALONG + i + 1}, " + ", ".join(str(n) for n in low + [n + COUNT for n in low]))
    text = text.replace("*Element, type=SC8R", nodes + "\n*Element, type=SC8R").replace("*Elset, elset=All, generate\n1, 80, 1",
                                                                                         "\n".join(elements) + "\n*Elset, elset=All, generate\n1, 160, 1")
    with pytest.raises(DeckError, match="more than one continuum shell through the thickness"):
        parse_deck(text)
    assert brought(text)["state"] == "refused"


def test_triangular_continuum_shells_are_named_as_not_read_and_the_refusal_says_what_is():
    text = strip(True, kind="SC6R")
    found = unread(text)
    assert [(entry["what"], entry["keyword"]) for entry in found] == [("triangular continuum shell elements", "SC6R")]
    assert unread(strip(True)) == []
    message = brought(text)["problem"]["message"]
    assert "It reads flat four-node shells (S4, S4R, S4R5) and one layer of continuum shells (SC8R)" in message


def test_a_shell_parts_stack_direction_is_left_out_with_the_reason():
    answer = brought(strip(False, section=", stack direction=3", moved=f"*Boundary\nPulled, 1, 1, {MOVE}\nPulled, 2, 6"))
    assert answer["state"] == "solved"
    assert any("stack direction (it is a continuum shell's" in skipped for skipped in answer["reading"]["skipped"])
