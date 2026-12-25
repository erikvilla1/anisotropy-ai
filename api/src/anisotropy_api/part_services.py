"""The part agent's services (ADR-0171): what the agent can do for a part read from a STEP file, each with an id, a name, what it answers
in plain words, what it needs, and whether it is available now. The order is the founder's build order of 2026-12-03: the static check
first, then the layup design, then the repair (each available now: the repair since ADR-0176). The static check finds the part's
buckling when a sentence asks for it (ADR-0171 amendment 11).

The model names the service a sentence asks for, or none (the `service` of its answer, `part_planner.part_schema`). It never writes what
a service is or whether it is available: a sentence that asks for a service not available yet is answered here, in fixed words that say
what is available now (`unavailable_words`), and the model is not asked again.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Service:
    """One thing the part agent does: its id (what the model names), its name, what it answers, what it gives in a few words, what it
    needs of the part and its setup, and whether it is available now (`comes` says when one that is not will be)."""

    id: str
    name: str
    answers: str
    gives: str
    needs: tuple[str, ...]
    available: bool
    comes: str | None = None

    def offered(self) -> dict[str, Any]:
        """The service as the model and the page are shown it."""
        return {"id": self.id, "name": self.name, "answers": self.answers, "needs": list(self.needs), "available": self.available}


SERVICES: tuple[Service, ...] = (
    Service(
        id="static_check",
        name="Static check",
        answers="How the part takes the loads stated on it, from one static solve of its surfaces: the largest displacement, each wall's "
                "lowest strength ratio and the supports' reactions; and, when asked, the lowest factors on those loads that buckle the "
                "part, from a linear buckling solve after the static one.",
        gives="the largest displacement, each wall's lowest strength ratio and the supports' reactions under the loads stated on the part, "
              "and the lowest factors on them that buckle it when asked",
        needs=("a part whose walls are drawn at their mid-surface", "a layup on every wall", "at least one support on an edge",
               "at least one load"),
        available=True,
    ),
    Service(
        id="layup_design",
        name="Layup design",
        answers="Which layup each layup region should have to carry the loads stated on it: the lightest symmetric, balanced stack of "
                "the plies allowed that reaches a stated lowest strength ratio, solved again until it settles and checked by its last solve.",
        gives="the lightest layup of each region that reaches a stated lowest strength ratio, checked by a last solve",
        needs=("the static check's setup", "a lowest strength ratio to reach", "at most how many plies a region may have",
               "a material with strengths"),
        available=True,
    ),
    Service(
        id="repair",
        name="Repair",
        answers="How a stepped repair of damage in one wall of the part works by hand at the wall's own load there: the wall's largest "
                "in-plane load at the repair from one static solve of the part as set up, and the load at which the repair's adhesive "
                "leaves its elastic range, beside it. Not the repair's strength: the adhesive yields before it fails. And what a damaged "
                "part still carries: the part solved undamaged, damaged and with a step patch the software suggests, the loads side by side.",
        gives="the wall's largest in-plane load at a repair and the adhesive's elastic limit load there, worked by hand, and the load a "
              "damaged part still carries with and without a step patch",
        needs=("the static check's setup", "the wall the damage is in, where it is and its diameter",
               "the repair's steps and each step's length", "the adhesive's shear modulus, thickness and shear strength",
               "for what a damaged part still carries, only where the damage is, how wide and how deep"),
        available=True,
    ),
)
BY_ID = {service.id: service for service in SERVICES}
SERVICE_IDS = tuple(BY_ID)


def catalog() -> list[dict[str, Any]]:
    """Every service, in the build order, as the model and the page are shown it."""
    return [service.offered() for service in SERVICES]


def available_now() -> list[Service]:
    return [service for service in SERVICES if service.available]


def unavailable_words(service_id: str) -> str:
    """The server's answer to a sentence that asks for a service not available yet: its name, that it is not available yet, and what
    is, each in the catalog's own words. Never the model's."""
    service = BY_ID[service_id]
    now = "; ".join(f"the {s.name.lower()}, which gives {s.gives}" for s in available_now())
    return f"{service.name} is not available for a part yet. Available now: {now}."
