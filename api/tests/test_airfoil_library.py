"""The airfoil shelf (ADR-0214 amendment 2): every entry read strictly and proved the airfoil its name says (x increasing from one nose
point, no crossing, thickness and camber within 0.1 % of the chord, the trailing edge as stated, smooth), a wrong entry refused with
why; found by its name however it is written, and by the one search, which says plainly what the shelf does not hold."""

import copy
import json
from pathlib import Path

import pytest
from anisotropy_engine.wing import naca4

from anisotropy_api import airfoil_library, theory
from anisotropy_api.airfoil_library import AirfoilRefused, by_name, points, proof, read_airfoil, shelf

REPO = Path(__file__).resolve().parents[2]
FOUR_DIGIT = ("0006", "0009", "0012", "0015", "0018", "0021", "2412", "2415", "2418", "4412", "4415", "4418")
QUESTIONS = json.loads((Path(__file__).parent / "fixtures" / "airfoil-reference-questions.json").read_text(encoding="utf-8"))


def entry(digits: str = "2412") -> dict:
    return copy.deepcopy(next(e for e in shelf() if e["naca"] == digits))


def as_points(digits: str = "2412") -> dict:
    """An entry given by its points, as a transcribed table would be: the four-digit outline, rounded as tables print it."""
    found = entry(digits)
    outline = points(found)
    found["naca"], found["family"] = None, "other"
    found["points"] = {side: [[round(x, 5), round(z, 5)] for x, z in outline[side]] for side in ("upper", "lower")}
    found["source"] = {**found["source"], "table": "a transcribed table", "page": "1", "drawn_by": None}
    return found


def test_the_shelf_holds_the_twelve_four_digit_airfoils_each_proved_and_named_for_its_file():
    assert [e["naca"] for e in shelf()] == sorted(FOUR_DIGIT)
    for found in shelf():
        seen = proof(found)
        digits = found["naca"]
        assert seen["thickness"] == pytest.approx(int(digits[2:]) / 100, abs=0.001)
        assert seen["camber"] == pytest.approx(int(digits[0]) / 100, abs=0.001)
        assert found["rights"] == "Public domain" and "Report 460" in found["source"]["report"]
        assert (REPO / "library" / "airfoils" / f"{found['id']}.json").exists()


def test_an_outline_runs_from_one_nose_point_to_the_tail_on_both_surfaces():
    outline = points(entry("4415"))
    assert outline["upper"][0] == outline["lower"][0] == [0.0, 0.0]
    assert outline["upper"][-1][0] == outline["lower"][-1][0] == 1.0
    assert len(outline["upper"]) == airfoil_library.STATIONS


def test_an_entry_given_by_its_points_is_proved_alike_and_a_mistyped_ordinate_is_refused():
    found = as_points("2412")
    assert proof(found)["thickness"] == pytest.approx(0.12, abs=0.001)
    mistyped = copy.deepcopy(found)
    mistyped["points"]["upper"][40][1] += 0.01  # one digit wrong in the second decimal
    coarse = copy.deepcopy(found)  # a smooth table at the stations old reports print (10 % apart past 10 %) is smooth all the same
    stations = [0, 0.0125, 0.025, 0.05, 0.075, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0]
    heights = [naca4("2412").surface_heights(x) for x in stations]
    coarse["points"] = {"upper": [[x, round(u, 5)] for x, (u, _) in zip(stations, heights)],
                        "lower": [[x, round(lo, 5)] for x, (_, lo) in zip(stations, heights)]}
    proof(coarse)
    with pytest.raises(AirfoilRefused, match="kinks"):
        proof(mistyped)
    backwards = copy.deepcopy(found)
    backwards["points"]["lower"][10], backwards["points"]["lower"][11] = backwards["points"]["lower"][11], backwards["points"]["lower"][10]
    with pytest.raises(AirfoilRefused, match="does not increase"):
        proof(backwards)
    crossed = copy.deepcopy(found)
    crossed["points"]["upper"], crossed["points"]["lower"] = crossed["points"]["lower"], crossed["points"]["upper"]
    with pytest.raises(AirfoilRefused, match="cross"):
        proof(crossed)


@pytest.mark.parametrize("change, says", [
    (lambda e: e["thickness"].update(ratio=0.15), "largest thickness"),
    (lambda e: e["camber"].update(ratio=0.04), "largest camber"),
    (lambda e: e["camber"].update(at=0.1), "camber at 0.1"),
    (lambda e: e.update(trailing_edge=0.0), "trailing edge"),
])
def test_an_entry_that_does_not_state_its_own_airfoil_is_refused(change, says):
    found = entry("2412")
    change(found)
    with pytest.raises(AirfoilRefused, match=says):
        proof(read_airfoil(found))


@pytest.mark.parametrize("change, says", [
    (lambda e: e.update(schema="anisotropy.airfoil.v0"), "not anisotropy.airfoil.v1"),
    (lambda e: e.update(rights="Licensed reference"), "no other class goes on the shelf"),
    (lambda e: e.update(points={"upper": [[0, 0], [1, 0], [2, 0]], "lower": [[0, 0], [1, 0], [2, 0]]}), "one of the two"),
    (lambda e: e.update(naca="2400"), "four digits"),
    (lambda e: e.update(naca="0412"), "four digits"),
    (lambda e: e.update(family="naca5"), "four digits"),
    (lambda e: e.update(words=["NACA 2412"]), "lower-case"),
    (lambda e: e.update(extra=1), "not extra"),
    (lambda e: e["source"].update(drawn_by=None), "says what draws it"),
    (lambda e: e["camber"].update(at=None), "says where its largest camber is"),
])
def test_an_entry_is_read_strictly(change, says):
    found = entry("2412")
    change(found)
    with pytest.raises(AirfoilRefused, match=says):
        read_airfoil(found)


def test_points_name_their_table_and_page():
    found = as_points()
    found["source"]["page"] = None
    with pytest.raises(AirfoilRefused, match="table and the page"):
        read_airfoil(found)


@pytest.mark.parametrize("name, held", [
    ("NACA 2412", "naca-2412"), ("naca-4415", "naca-4415"), ("naca2412", "naca-2412"), ("2412", "naca-2412"), ("  NACA  0012 ", "naca-0012"),
    ("NACA_4418", "naca-4418"), ("NACA 23012", None), ("S1223", None), ("NACA 2413", None), ("12", None), ("", None),
])
def test_an_airfoil_is_found_by_its_name_however_written_and_one_not_held_is_none(name, held):
    found = by_name(name)
    assert (found["id"] if found else None) == held


def test_the_one_search_holds_each_airfoil_and_what_the_shelf_does_not_hold():
    sections = {s.id: s for s in theory.shelf_sections() if s.subject == "airfoils"}
    assert set(sections) == {f"airfoils:naca-{d}" for d in FOUR_DIGIT} | {"airfoils:not-held"}
    rib = sections["airfoils:naca-2412"]
    assert rib.text.startswith("NACA 2412: the largest camber is 2 % of the chord, at 40 % of the chord") and "Report 460" in rib.text
    assert "never drawn from a guess" in sections["airfoils:not-held"].text and "NACA 4418" in sections["airfoils:not-held"].text
    assert "airfoils" in theory.SHELF_SUBJECTS


@pytest.mark.parametrize("asked", QUESTIONS, ids=[q["question"] for q in QUESTIONS])
def test_each_scored_airfoil_question_finds_its_section_first_in_the_one_search(asked):
    assert theory.find(asked["question"], theory.shelf_sections(), limit=1)[0][0].id == asked["section"]


def test_a_designation_and_a_share_are_words_of_a_question_alone():
    assert theory.named_words("NACA 2412 and naca-4415, 12 % thick, ISO 527") == ["naca2412", "naca4415", "iso527", "pct12"]
    assert "naca2412" not in theory.words_of("NACA 2412") and "pct12" not in theory.words_of("12 %")  # a page's words are as they were
