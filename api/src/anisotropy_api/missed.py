"""What the library had nothing useful for, by topic alone (ADR-0242): the missed list the librarian works from.

A question is turned into one topic of a fixed list by the words it shares with it, and only the topic is ever put on the list. The
question's own words, its numbers and who asked are not: a topic is one of the keys below or `OTHER`, so nothing a person wrote can be
in it. No model reads the question.
"""

from __future__ import annotations

from .theory import words_of

OTHER = "something else"

# What engineers ask our library about, with the words that say so. A topic is as wide as one entry or one page could answer.
TOPICS: dict[str, str] = {
    "adhesives and bond lines": "adhesive glue bond bondline paste film epoxy shear lag peak step",
    "airfoils": "airfoil naca camber chord outline",
    "allowables and test statistics": "allowable basis b-basis a-basis coupon statistic knockdown scatter",
    "bolted joints and fasteners": "bolt bolted fastener rivet blind bearing pull-through torque edge margin countersunk",
    "buckling": "buckle buckling crippling panel compression stiffness",
    "core and sandwich": "core honeycomb foam sandwich potting face sheet nomex",
    "cost, time and shop work": "cost price hour shop crew schedule tool tooling",
    "curing and heat": "cure curing autoclave oven blanket vacuum bag temperature debulk residual cooling exotherm",
    "damage and inspection": "damage dent impact delamination disbond crack inspect inspection ultrasonic tap thermography void porosity",
    "design rules for layups": "layup stacking sequence symmetric balanced drop neighbour neighbouring rule percent quasi-isotropic",
    "failure criteria and strength": "failure fail tsai-wu tsai-hill hashin criterion strength first ultimate margin",
    "fatigue and life": "fatigue cycle life endurance spectrum",
    "hot, wet and other environments": "moisture wet humid hot cold environment fluid corrosion galvanic lightning",
    "laminate theory": "abd stiffness matrix effective modulus laminate curl off-axis angle poisson expansion",
    "loads and supports": "load support clamp clamped pinned pressure hinge roller reaction grip limit",
    "materials": "material prepreg fabric weave tow carbon glass kevlar resin thermoplastic density",
    "metal parts": "aluminium aluminum titanium steel metal",
    "mesh and solver": "mesh element node converge refine solver nonlinear shell superposition",
    "repairs of bonded patches": "repair patch scarf doubler taper overlap stepped flush lay-up",
    "rules and certification": "faa easa certification regulation approve approval manual srm airworthiness",
    "stiffeners, spars and ribs": "stiffener stringer spar rib hat cap web flange",
    "surface preparation": "surface abrade sand grit plasma primer clean solvent contamination peel-ply",
    "test methods": "test astm specimen standard tension compression open hole",
    "vibration and impact response": "vibration frequency mode flutter dynamic modal",
}
_WORDS = {topic: frozenset(words_of(words)) for topic, words in TOPICS.items()}


def topic_of(question: str) -> str:
    """The topic whose words the question shares most of, the first named of equals; `OTHER` where it shares none."""
    asked = set(words_of(question))
    shared = {topic: len(asked & words) for topic, words in _WORDS.items()}
    best = max(shared.values())
    return next(topic for topic, count in shared.items() if count == best) if best else OTHER
