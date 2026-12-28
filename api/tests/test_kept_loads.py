"""A breaking load kept from before its answer said where its break starts (ADR-0205 amendment 10)."""

import copy
import json
from pathlib import Path

import pytest
from anisotropy_api.kept_loads import SAID, SAYS, with_the_warning, with_todays_figure

STRIP = json.loads((Path(__file__).resolve().parents[2] / "tests/fixtures/part-page/pulled-strip.json").read_text(encoding="utf-8"))


def kept(name: str, **more) -> dict:
    """A pull as it was kept before amendment 10: said to have settled, with nothing on where its break starts."""
    result = copy.deepcopy(STRIP[name]["result"]) | more
    found = result["progressive"]
    del found["break_starts_at_one_place"]
    found.update({"ultimate_settled": True, "meshes_settled": True, "says": "The largest force had settled."})
    for check in result["checks"] + result["standing"]["checks"]:
        if check["name"] == "ultimate load":
            check.update({"settled": True, "says": "the largest force had settled", "verdict": "pass", "left": 0.0002})
    return result


def test_a_kept_load_whose_break_began_in_part_of_the_part_is_never_handed_out_as_settled():
    uneven = kept("free")
    uneven["progressive"]["events"][0]["elements"] = 3
    holed = kept("free")
    holed["checks"].append({"name": "stress at holes", "passed": True, "says": ""})
    unlisted = kept("free")
    for event in unlisted["progressive"]["events"]:
        event["elements"] = unlisted["mesh"]["elements"]
    unlisted["progressive"]["events_not_listed"] = 1
    for before in (uneven, holed, unlisted):
        asked = copy.deepcopy(before)
        after = with_the_warning(before)
        found, words = after["progressive"], json.dumps(after)
        assert before == asked, "the kept answer itself is not written over"
        assert found["ultimate_settled"] is found["meshes_settled"] is found["mesh_settled"] is False and "had settled" not in words
        assert "may read high, by about 70 % on one plate checked" in found["says"] and "may read high, by about 70 % on one plate checked" in after["standing"]["opening"]
        check = next(c for c in after["checks"] if c["name"] == "ultimate load")
        assert check["settled"] is False and check["left"] is None
        assert next(c for c in after["standing"]["checks"] if c["name"] == "ultimate load")["verdict"] == "warn"
        assert after["standing"]["trusted"] is False
        assert found["moved"] == before["progressive"]["moved"], "no number changes"


def test_an_even_strip_an_answer_that_says_it_itself_and_any_other_answer_are_left_as_they_are():
    even, today, static = kept("free"), STRIP["clamped"]["result"], {"analysis": "static", "checks": []}
    for event in even["progressive"]["events"]:
        event["elements"] = even["mesh"]["elements"]
    for result in (even, today, static):
        assert with_the_warning(result) is result


@pytest.mark.parametrize("percent", [29, 43])
def test_a_load_kept_with_an_earlier_figure_says_todays(percent):
    today = STRIP["clamped"]["result"]
    before = json.loads(json.dumps(today).replace(SAID, f"by up to {percent} % on the plates checked"))
    before["progressive"]["may_read_high_measured_percent"] = percent
    asked = copy.deepcopy(before)
    assert SAID in json.dumps(today) and SAID not in json.dumps(before) and SAID in SAYS
    assert with_todays_figure(before) == today and before == asked, "only the warning changes, and the kept answer is not written over"
    for result in (today, kept("free"), {"analysis": "static"}, None):
        assert with_todays_figure(result) is result
