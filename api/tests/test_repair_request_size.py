"""A repair's description is held to one rule wherever a request carries it: the plan request and the approval alike refuse one
bigger than a repair's description can be (VALUES_LIMIT_BYTES), before any digest is worked out,
and take an empty one, a repair not stated yet (ADR-0136 amendment 10)."""

import pytest
from pydantic import ValidationError

from anisotropy_api.schemas import VALUES_LIMIT_BYTES, RepairApproveRequest, RepairPlanRequest

BASE = "0" * 64
SMALL = {"units": "SI", "steps": {"count": 3, "length": 10.0}}
HUGE = {"note": "x" * (VALUES_LIMIT_BYTES + 1)}


def request(kind: str, repair: dict):
    if kind == "plan":
        return RepairPlanRequest(ask="Solve the slice", repair=repair)
    return RepairApproveRequest(repair=repair, base=BASE)


@pytest.mark.parametrize("kind", ["plan", "approve"])
def test_a_repair_description_of_ordinary_size_is_taken(kind):
    assert request(kind, SMALL).repair == SMALL


@pytest.mark.parametrize("kind", ["plan", "approve"])
def test_an_oversized_repair_description_is_refused_in_plain_words(kind):
    with pytest.raises(ValidationError, match="a repair's description is far below"):
        request(kind, HUGE)


@pytest.mark.parametrize("kind", ["plan", "approve"])
def test_an_empty_description_is_a_repair_not_stated_yet(kind):
    assert request(kind, {}).repair == {}
