"""The repair tools carry the hand calculation's own checks (ADR-0208): the standing of the repair as the API gives it, and a note telling
the client's model to open with it and follow the Repair agent's skills only when skills load."""

from conftest import repair_case


def test_a_repair_in_a_trap_comes_with_its_standing_its_skills_and_the_note(call):
    read, results = call(("read_repair", {"repair": str(repair_case("past-limit"))}),
                         ("repair_results", {"repair": str(repair_case("past-limit"))}))
    for answer in (read, results):
        assert answer["standing"]["situations"] == ["past-elastic-limit"] and answer["standing"]["trusted"] is False
        assert [s["name"] for s in answer["standing"]["skills"]] == ["past-the-elastic-limit"]
        assert "Open with the standing" in answer["standing_note"] and "never start one or change the repair unasked" in answer["standing_note"]


def test_a_repair_with_nothing_to_say_carries_its_checks_and_no_note(call):
    answer = call(("repair_results", {"repair": "example"}))[0]
    assert answer["standing"]["situations"] == [] and answer["standing"]["skills"] == [] and "standing_note" not in answer
    assert [c["name"] for c in answer["standing"]["checks"]][:2] == ["elastic", "elastic trough"]
