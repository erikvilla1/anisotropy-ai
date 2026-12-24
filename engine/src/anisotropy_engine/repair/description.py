"""A stepped patch repair of a flat laminate, described by a few numbers (ADR-0131).

Two kinds are stated. In a flush repair (the first kind, and the one meant unless said) a round piece of damage is cut out of a laminate from its top face in steps: the deepest step has the damage's diameter, and
every step above it is cut wider by the step length all round, so each leaves a ledge to bond to. The cavity is lined with
adhesive and filled with patch plies, one group of plies for each step, and cover plies may be laid over the patch and a ring
of the laminate around it.

    parent      the laminate: its ply material and its angles, bottom face first
    damage      the diameter of the deepest cut
    steps       how many, the length of each ledge, and how many plies each step removes (one unless said)
    patch       its ply material and its angles, deepest ply first; unless said, the material and the angles of the plies removed
    pocket      the deepest step, filled with patch plies unless a resin is stated (ADR-0199): a resin cast into it, level with
                the ledge above it, and the patch's plies over it, one group fewer
    cover       plies over the patch, and how far they reach past the widest cut
    delamination  optional (ADR-0200): where the patch's plies may part from each other, between every two of its plies and
                cover plies or between its groups only, and the law between them, the bond's six numbers
    adhesive    its shear modulus, the thickness of the bondline, and its shear strength when the elastic limit is wanted
    panel       the length (along the load) and the width of the laminate drawn around the repair
    shape       "round", or "strip" (ADR-0131 amendment 4): every cut runs straight across the panel's whole width, so each
                step is a band stepped along the load only, the deepest as long along the load as the damage's diameter,
                and the patch and the cover plies are bands too. A strip is as wide as its panel, however narrow: a coupon
                cut across by its repair.

Steps and groups are counted from the top face down: step 1 is the widest cut, and group 1 the patch plies that fill it. The
load runs along x, the repair's middle is at x = 0 and z is 0 at the bottom face. SI throughout: m, Pa.

A pocket filled with resin (ADR-0199) is the deepest step's cut, the damage's diameter across, cast full of a stated resin
(isotropic: its Young's modulus and Poisson's ratio) up to the ledge of the step above it. The resin is cast against the cut:
no adhesive lines the pocket's floor or its cut face. The adhesive on the ledge above runs on over the resin's top, and the
patch's groups fill the steps above the pocket, so the patch has one group fewer than the repair has steps. A pocket needs a
step above it and plies under it: at least two steps, and a cut that does not go through.

In an external repair (ADR-0131 amendment 1) nothing is cut in steps. The damage is cut out as a round hole through every
ply, and a patch made flat is bonded on the laminate's top face over it: one flat bondline, the patch's longest plies on it
and each step above shorter by the step length at each edge, so the patch thins toward its edge in ledges.

    kind            "external"
    damage          the hole's diameter
    steps           how many, the length of each ledge, and how many patch plies each step has (one unless said)
    patch           its angles, from the ply on the laminate upward (always said); its ply material (the laminate's unless
                    said, and its plies may be of any thickness); how far its shortest plies reach past the hole's edge
                    (`patch_overlap_m`); and its shape: "round", or "strip", a band across the panel's whole width stepped
                    along the load only
    cover           none: the patch's longest plies are its first step

Its steps are counted from the laminate up: step 1 is the longest, on the bondline.

The patch's plies may part from each other (ADR-0200). A repair that says so states where: between every two plies that lie one
on the other, of the patch and its cover plies ("plies"), or between its groups only, each step's plies and the cover plies
being one group each ("groups"). And it states the law between them, the bond's own (ADR-0140): a stiffness, a strength
and a fracture energy in peel and in shear. Plies cured together have no bondline, so the stiffnesses are stated, not worked
out from a layer's modulus and thickness.

Steps of different lengths (ADR-0131 amendment 3) are stated as one length for each ledge, from the widest step inward:
`step_lengths_m`, a step fewer than there are steps, with `step_length_m` the shortest of them. Cover plies may be of a
material of their own, typed or from the library, with a ply thickness of their own (`cover_material`); unless said they are
of the patch's material.

What this description cannot state yet: a flush patch whose plies are thicker or thinner than the laminate's, a scarf (a
taper with no ledges), a flush repair that is neither round nor a strip, a round repair wider than its panel, a curved
laminate, a backing under a cut that goes through every ply, an external patch laid shortest ply first (its longer plies
joggle down over the shorter), a patch on both faces, and damage left in place under an external patch.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..lamina import Lamina
from .step_lap import Adhesive


REPAIR_KINDS = ("flush", "external")
PATCH_SHAPES = ("round", "strip")
# How the panel is held under its load (ADR-0195): flat on its back face, or gripped at its two ends and free to bend
# between them, as a coupon is in a test machine. Only a strip may be gripped: a round repair's panel would bend in
# three dimensions, which the slice through its middle cannot follow.
PANEL_HOLDS = ("flat", "ends")
PANEL_NEEDED = "The repair's shape needs the panel's length, along the load, and its width"  # the solid's and the CAD's, not the hand calculation's
DRAWN_PAST = 1.25  # how far past the repair's edge a slice of no stated length is drawn, as the page draws a long one
# How a ply's fibres run (ADR-0197): all along 1 (a unidirectional tape), or both along 1 and along 2 (a woven fabric,
# its warp and its weft). A ply is a tape unless said.
WEAVES = ("tape", "woven")
# What fills the deepest step (ADR-0199): patch plies, as every step is filled unless said, or a resin cast into it.
POCKET_FILLS = ("patch", "resin")
# Where the patch's plies may part from each other (ADR-0200): between every two of its plies and cover plies, or between its
# groups only, the plies of one step and the cover plies each one group.
DELAMINATION_PLACES = ("plies", "groups")
# The face a gauge on a gripped strip reads (ADR-0196): the laminate's back face, or the front, the repair's own side, where
# it reads whatever lies on top there (the laminate, the patch or a cover ply).
GAUGE_FACES = ("back", "front")


class RepairError(ValueError):
    """The numbers do not describe a repair this description can state; the message says which one and why."""


def _positive(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise RepairError(f"{name} must be a positive, finite number, got {value!r}")
    return float(value)


def _count(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise RepairError(f"{name} must be a whole number, 1 or more, got {value!r}")
    return value


def _angles(values, name: str) -> tuple[float, ...]:
    if isinstance(values, (str, bytes)) or not hasattr(values, "__iter__"):
        raise RepairError(f"{name} must be a list of ply angles in degrees")
    angles = tuple(values)
    for angle in angles:
        if isinstance(angle, bool) or not isinstance(angle, (int, float)) or not math.isfinite(angle) or not -90 <= angle <= 90:
            raise RepairError(f"{name}: a ply angle is a number from -90 to 90 degrees, got {angle!r}")
    return tuple(float(angle) for angle in angles)


@dataclass(frozen=True)
class ThroughThickness:
    """A ply's constants through its thickness (ADR-0132), 3 the thickness direction: Young's modulus E3 and the shear
    moduli G13 and G23 (Pa), and Poisson's ratios nu13 and nu23 (the strain along 3 for a strain along 1 or 2, with the sign
    changed). A hand calculation in the laminate's plane does not use them; the solve of a repair's slice does."""

    E3: float
    G13: float
    G23: float
    nu13: float
    nu23: float

    def __post_init__(self) -> None:
        for name in ("E3", "G13", "G23"):
            object.__setattr__(self, name, _positive(getattr(self, name), name))
        for name in ("nu13", "nu23"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise RepairError(f"{name} must be a finite number, got {value!r}")
            object.__setattr__(self, name, float(value))


@dataclass(frozen=True)
class PlyEnergies:
    """A ply's fracture energies (J/m^2): the energy it takes to part a unit area of one crack (ADR-0141). `fibre_tension`
    and `fibre_compression` are a break across the fibres, pulled apart and crushed; `matrix_tension` and `matrix_shear` a
    crack along the fibres, pulled open and slid. A hand calculation and the elastic solve do not use them; following the
    plies as they damage does.

    A woven ply (ADR-0197) has fibres both ways: `fibre_tension` and `fibre_compression` are its warp's, along 1, and
    `weft_tension` and `weft_compression` its weft's, along 2; `matrix_shear` is a crack that slides between the two, and it
    has no crack pulled open across its fibres, so no `matrix_tension`. Which a ply needs is its material's to say."""

    fibre_tension: float
    fibre_compression: float
    matrix_tension: float | None
    matrix_shear: float
    weft_tension: float | None = None
    weft_compression: float | None = None

    def __post_init__(self) -> None:
        for name in ("fibre_tension", "fibre_compression", "matrix_shear"):
            object.__setattr__(self, name, _positive(getattr(self, name), name.replace("_", " ")))
        for name in ("matrix_tension", "weft_tension", "weft_compression"):
            if getattr(self, name) is not None:
                object.__setattr__(self, name, _positive(getattr(self, name), name.replace("_", " ")))


@dataclass(frozen=True)
class PlyShear:
    """How a ply's shear yields and softens before any crack (ADR-0203), as a fabric's resin does, in the form of Johnson's
    fabric model. Two groups of three numbers, each stated whole or left out, at least one stated (amendment 1):
    its effective shear stress yields at `yield_pa` and hardens as yield + `hardening_pa` e^`power`, e the plastic shear
    strain so far (the tensor's, half the engineering shear's); its shear damage begins where the effective stress reaches
    `onset_pa` and grows as min(`rate` ln(r), `most`), r the largest effective stress so far over the onset. A ply with only
    the first group yields and never softens; one with only the second softens and never yields. Only following the plies
    as they damage uses it; the hand calculation and the elastic solve keep the ply linear."""

    yield_pa: float | None
    hardening_pa: float | None
    power: float | None
    onset_pa: float | None = None
    rate: float | None = None
    most: float | None = None

    def __post_init__(self) -> None:
        groups = ({"yield_pa": "The shear yield stress", "hardening_pa": "The shear hardening coefficient", "power": "The shear hardening power"},
                  {"onset_pa": "The stress at which shear damage begins", "rate": "The shear damage rate", "most": "The largest shear damage"})
        for group in groups:
            given = [name for name in group if getattr(self, name) is not None]
            if given and len(given) != len(group):
                missing = [said.lower() for name, said in group.items() if getattr(self, name) is None]
                raise RepairError(f"{group[given[0]]} needs {' and '.join(missing)} with it")
            for name in given:
                object.__setattr__(self, name, _positive(getattr(self, name), group[name]))
        if self.yield_pa is None and self.onset_pa is None:
            raise RepairError("A ply's shear law needs its yield (stress, hardening, power) or its damage (onset, rate, largest), or both")
        if self.most is not None and self.most > 1:
            raise RepairError(f"The largest shear damage is at most 1, got {self.most!r}")

    @property
    def yields(self) -> bool:
        """Whether the ply's shear yields (the first group is stated)."""
        return self.yield_pa is not None

    @property
    def softens(self) -> bool:
        """Whether the ply's shear softens (the second group is stated)."""
        return self.onset_pa is not None


def tape_through_thickness(lamina: Lamina, nu23: float) -> ThroughThickness:
    """The through-thickness constants of a unidirectional ply from one number. Such a ply is the same in every direction
    across its fibres, so E3 = E2, G13 = G12 and nu13 = nu12, and the shear modulus across the fibres follows from E2 and
    nu23 as in an isotropic material: G23 = E2 / (2 (1 + nu23))."""
    if isinstance(nu23, bool) or not isinstance(nu23, (int, float)) or not math.isfinite(nu23) or not -1 < nu23 < 1:
        raise RepairError(f"nu23 must be above -1 and below 1, got {nu23!r}")
    return ThroughThickness(E3=lamina.E2, G13=lamina.G12, G23=lamina.E2 / (2 * (1 + nu23)), nu13=lamina.nu12, nu23=float(nu23))


@dataclass(frozen=True)
class RepairMaterial:
    """A ply material of a repair: its name, its in-plane constants and its cured ply thickness; and, when the slice is to be
    solved, its constants through the thickness, and when the plies are to be followed as they damage, its fracture
    energies. `weave` says how its fibres run (`WEAVES`): a woven ply's F2t and F2c are its weft's strengths, and it is
    followed as it damages with its weft's energies in place of a matrix crack pulled open (ADR-0197). `shear`, when stated,
    says how its shear yields and softens as it is followed (ADR-0203)."""

    name: str
    lamina: Lamina
    ply_thickness_m: float
    through: ThroughThickness | None = None
    energies: PlyEnergies | None = None  # for following the plies as they damage (ADR-0141)
    weave: str = "tape"
    shear: PlyShear | None = None  # how its shear yields and softens, for following the plies as they damage (ADR-0203)

    @property
    def woven(self) -> bool:
        return self.weave == "woven"

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise RepairError("A material needs a name")
        if not isinstance(self.lamina, Lamina):
            raise RepairError(f"Material {self.name!r} needs its ply constants (E1, E2, G12, nu12)")
        object.__setattr__(self, "ply_thickness_m", _positive(self.ply_thickness_m, f"The ply thickness of {self.name!r}"))
        if self.weave not in WEAVES:
            raise RepairError(f"A ply's weave is one of {', '.join(WEAVES)}, got {self.weave!r}")
        if self.shear is not None and not isinstance(self.shear, PlyShear):
            raise RepairError(f"How the shear of {self.name!r} yields and softens must be its six numbers")
        if self.energies is not None and not isinstance(self.energies, PlyEnergies):
            raise RepairError(f"The fracture energies of {self.name!r} must be the fibre's in tension and compression and the matrix "
                              "crack's in tension and shear")
        if self.energies is not None:
            weft = (self.energies.weft_tension, self.energies.weft_compression)
            if self.woven and (None in weft or self.energies.matrix_tension is not None):
                raise RepairError(f"{self.name!r} is woven: its fracture energies are its warp's and its weft's, each in tension and "
                                  "compression, and a crack's in shear; it has no matrix crack pulled open")
            if not self.woven and (weft != (None, None) or self.energies.matrix_tension is None):
                raise RepairError(f"{self.name!r} is a unidirectional ply: its fracture energies are the fibre's in tension and compression "
                                  "and the matrix crack's in tension and shear; it has no weft")
        if self.through is not None:
            if not isinstance(self.through, ThroughThickness):
                raise RepairError(f"The through-thickness constants of {self.name!r} must be E3, G13, G23, nu13 and nu23")
            # The three direct strains under the three direct stresses: a material stores energy under every load only when
            # this matrix is positive definite, which its three leading minors say.
            la, th = self.lamina, self.through
            s11, s22, s33 = 1 / la.E1, 1 / la.E2, 1 / th.E3
            s12, s13, s23 = -la.nu12 / la.E1, -th.nu13 / la.E1, -th.nu23 / la.E2
            minor = s11 * s22 - s12**2
            whole = s11 * (s22 * s33 - s23**2) - s12 * (s12 * s33 - s23 * s13) + s13 * (s12 * s23 - s22 * s13)
            if minor <= 0 or whole <= 0:
                raise RepairError(f"The constants of {self.name!r} do not make a material: with these Poisson's ratios it would give "
                                  "energy back under some load (nu13 and nu23 are too large for E1, E2 and E3)")


@dataclass(frozen=True)
class PocketResin:
    """A resin cast into a flush repair's deepest step, its pocket, in place of patch plies (ADR-0199): isotropic, its
    Young's modulus (Pa) and Poisson's ratio, and its name."""

    modulus_pa: float
    poisson_ratio: float
    name: str = "Resin"

    def __post_init__(self) -> None:
        object.__setattr__(self, "modulus_pa", _positive(self.modulus_pa, "The pocket resin's Young's modulus"))
        nu = self.poisson_ratio
        if isinstance(nu, bool) or not isinstance(nu, (int, float)) or not math.isfinite(nu) or not -1 < nu < 0.5:
            raise RepairError(f"The pocket resin's Poisson's ratio must be above -1 and below 0.5, got {nu!r}")
        object.__setattr__(self, "poisson_ratio", float(nu))
        if not isinstance(self.name, str) or not self.name.strip():
            raise RepairError("The pocket resin needs a name")

    @property
    def shear_modulus_pa(self) -> float:
        """G = E / (2 (1 + nu)), as for any isotropic solid."""
        return self.modulus_pa / (2 * (1 + self.poisson_ratio))


# The stiffness between two of a patch's plies when the repair leaves it out (ADR-0200 amendment 1): a penalty, not a property of
# the material, set as Turon, Davila, Camanho and Costa set it (NASA/TM-2005-213547, eq. 13; Eng. Fract. Mech. 74 (2007)
# 1665-1682): K = alpha E3 / t, t the thickness of the plies beside the line. At alpha 50 the line takes less than 2 % of the
# plies' stiffness through the thickness (their Fig. 4); the shear's is alpha G13 / t alike.
DELAMINATION_PENALTY = 50.0


@dataclass(frozen=True)
class Delamination:
    """How the patch's plies may part from each other (ADR-0200): `between` "plies" (every two that lie one on the other, of
    the patch and its cover plies) or "groups" (only where one group lies on another: the plies of one step are a group, and
    the cover plies one more), and the law between them, the bond's six numbers (ADR-0140): stiffness (Pa/m), strength (Pa)
    and fracture energy (J/m^2), in peel and in shear. The two stiffnesses may be left out together (amendment 1): the
    repair then sets them from the plies beside the line (`Repair.delamination_stiffness`)."""

    between: str
    peel_stiffness_pa_m: float | None
    shear_stiffness_pa_m: float | None
    peel_strength_pa: float
    shear_strength_pa: float
    peel_energy_j_m2: float
    shear_energy_j_m2: float

    def __post_init__(self) -> None:
        if self.between not in DELAMINATION_PLACES:
            raise RepairError(f"The plies part between one of {', '.join(DELAMINATION_PLACES)}, got {self.between!r}")
        if (self.peel_stiffness_pa_m is None) != (self.shear_stiffness_pa_m is None):
            raise RepairError("State the plies' stiffness between them in peel and in shear, or leave both out")
        for name, words in (("peel_stiffness_pa_m", "stiffness in peel"), ("shear_stiffness_pa_m", "stiffness in shear"),
                            ("peel_strength_pa", "strength in peel"), ("shear_strength_pa", "strength in shear"),
                            ("peel_energy_j_m2", "fracture energy in peel"), ("shear_energy_j_m2", "fracture energy in shear")):
            if getattr(self, name) is not None:
                object.__setattr__(self, name, _positive(getattr(self, name), f"The plies' {words} between them"))
        if self.stated_stiffness:
            self.check_energies(self.peel_stiffness_pa_m, self.shear_stiffness_pa_m)

    @property
    def stated_stiffness(self) -> bool:
        """Whether the law states its two stiffnesses (or leaves them to the plies beside the line)."""
        return self.peel_stiffness_pa_m is not None

    def check_energies(self, peel_stiffness_pa_m: float, shear_stiffness_pa_m: float) -> None:
        """A fracture energy under the energy the law holds at its strength, with these stiffnesses, is refused."""
        for mode, stiffness in (("peel", peel_stiffness_pa_m), ("shear", shear_stiffness_pa_m)):
            least = getattr(self, f"{mode}_strength_pa") ** 2 / (2 * stiffness)
            if not getattr(self, f"{mode}_energy_j_m2") > least:
                raise RepairError(f"The plies' fracture energy in {mode} between them is under the energy they hold when they reach their "
                                  f"{mode} strength: it must be above {least:.4g} J/m^2")

    def least_energy_j_m2(self, mode: str) -> float:
        """The energy the law holds when it reaches its strength in peel or in shear, J/m^2, with its stated stiffness: its
        fracture energy must be above it, or the plies would part before they reached their strength."""
        return getattr(self, f"{mode}_strength_pa") ** 2 / (2 * getattr(self, f"{mode}_stiffness_pa_m"))


@dataclass(frozen=True)
class Repair:
    """A stepped patch repair. Angles are in degrees from x, the load's direction; a list of the laminate's or the patch's
    plies starts at the lowest ply. `kind` is "flush" (a stepped cut filled level) or "external" (a stepped patch bonded on
    top over a hole); `patch_overlap_m` belongs to the external kind. `patch_shape` is "round" or "strip": a strip runs across
    the panel's whole width, a flush one cut straight across it (ADR-0131 amendment 4), an external one bonded over a round hole.
    `panel_held` is "flat" (held flat on its back face) or "ends" (gripped at its two ends, free to bend between them, ADR-0195):
    the panel's length is then its length free between the grips. A gripped strip may state a gauge (ADR-0196), as its test
    reads it: `gauge_length_m` long, centred on the repair, on the `gauge_face` ("back" or "front"). A flush repair's deepest
    step may be filled with a resin, `pocket` (ADR-0199), in place of patch plies. The patch's plies may part from each other
    as `delamination` says (ADR-0200); unless said they are one solid. The panel's length and width may be left unstated: the hand
    calculation is the bond's alone and uses neither (ADR-0136 amendment 10)."""

    parent_material: RepairMaterial
    parent_angles: tuple[float, ...]
    damage_diameter_m: float
    steps: int
    step_length_m: float
    adhesive: Adhesive
    panel_length_m: float | None  # None where the panel is not stated: the hand calculation does not use it, the solve does
    panel_width_m: float | None
    plies_per_step: int = 1
    patch_material: RepairMaterial | None = None
    patch_angles: tuple[float, ...] | None = None
    cover_angles: tuple[float, ...] = field(default=())
    cover_overlap_m: float = 0.0
    kind: str = "flush"
    patch_overlap_m: float = 0.0
    patch_shape: str = "round"
    step_lengths_m: tuple[float, ...] = field(default=())  # one for each ledge, from the widest step inward, when they differ
    cover_material: RepairMaterial | None = None  # the cover plies' own material; the patch's unless said
    panel_held: str = "flat"
    gauge_length_m: float | None = None
    gauge_face: str = "back"
    pocket: PocketResin | None = None
    delamination: Delamination | None = None

    def __post_init__(self) -> None:
        set_ = lambda name, value: object.__setattr__(self, name, value)  # noqa: E731
        if not isinstance(self.parent_material, RepairMaterial):
            raise RepairError("The laminate needs its ply material")
        set_("parent_angles", _angles(self.parent_angles, "The laminate's layup"))
        if not self.parent_angles:
            raise RepairError("The laminate needs at least one ply")
        set_("damage_diameter_m", _positive(self.damage_diameter_m, "The damage's diameter"))
        set_("steps", _count(self.steps, "The number of steps"))
        set_("plies_per_step", _count(self.plies_per_step, "The plies in a step"))
        set_("step_length_m", _positive(self.step_length_m, "The step length"))
        self._step_lengths(set_)
        if not isinstance(self.adhesive, Adhesive):
            raise RepairError("The repair needs its adhesive")
        for name, words in (("panel_length_m", "The panel's length"), ("panel_width_m", "The panel's width")):
            if getattr(self, name) is not None:
                set_(name, _positive(getattr(self, name), words))
        if self.kind not in REPAIR_KINDS:
            raise RepairError(f"The kind of repair is one of {', '.join(REPAIR_KINDS)}, got {self.kind!r}")
        if self.patch_shape not in PATCH_SHAPES:
            raise RepairError(f"The patch's shape is one of {', '.join(PATCH_SHAPES)}, got {self.patch_shape!r}")
        if self.panel_held not in PANEL_HOLDS:
            raise RepairError(f"The panel is held one of {', '.join(PANEL_HOLDS)}, got {self.panel_held!r}")
        if self.panel_held == "ends" and self.patch_shape != "strip":
            raise RepairError("Only a strip can be gripped at its ends and free to bend: a round repair's panel bends in three dimensions, "
                              "which the slice through its middle cannot follow. Make the repair a strip, or hold the panel flat")
        if self.panel_held == "ends" and self.panel_length_m is None:
            raise RepairError("A strip gripped at its ends needs its length free between the grips: the panel's length")
        self._gauge(set_)
        if self.pocket is not None and not isinstance(self.pocket, PocketResin):
            raise RepairError("The pocket's resin must be stated as a resin: its Young's modulus and Poisson's ratio")
        if self.delamination is not None and not isinstance(self.delamination, Delamination):
            raise RepairError("Where the patch's plies may part must be stated with the law between them")
        if self.kind == "external":
            self._external(set_)
            self._delamination()
            return
        if self.patch_overlap_m not in (0, 0.0):
            raise RepairError("A flush repair's deepest cut has the damage's diameter: a patch overlap belongs to an external repair")
        set_("patch_overlap_m", 0.0)
        if self.plies_removed > len(self.parent_angles):
            raise RepairError(f"{self.steps} steps of {self.plies_per_step} plies remove {self.plies_removed} plies, and the laminate has "
                              f"{len(self.parent_angles)}")
        if self.pocket is not None and self.steps < 2:
            raise RepairError("A resin-filled pocket is the deepest step, and the patch's plies fill the steps above it: a repair with a "
                              "pocket needs at least two steps")
        if self.pocket is not None and self.through:
            raise RepairError("A resin-filled pocket rests on the plies the cut leaves under it, and a cut through every ply leaves none: "
                              "cut fewer plies, or fill the deepest step with patch plies")
        if self.patch_material is None:
            set_("patch_material", self.parent_material)
        elif not isinstance(self.patch_material, RepairMaterial):
            raise RepairError("The patch's material must be a ply material")
        if not math.isclose(self.patch_material.ply_thickness_m, self.parent_material.ply_thickness_m, rel_tol=1e-9):
            raise RepairError("The patch's plies must be as thick as the laminate's: each group of patch plies fills the step cut for it "
                              f"(patch {self.patch_material.ply_thickness_m:g} m, laminate {self.parent_material.ply_thickness_m:g} m)")
        removed = self.parent_angles[len(self.parent_angles) - self.plies_removed:]  # lowest first: the pocket's plies first
        if self.pocket is not None:
            removed = removed[self.plies_per_step:]
        set_("patch_angles", removed if self.patch_angles is None else _angles(self.patch_angles, "The patch's layup"))
        if len(self.patch_angles) != self.patch_plies:
            each = "one for each ply removed above the pocket's resin" if self.pocket is not None else "one for each ply removed"
            raise RepairError(f"The patch needs {self.patch_plies} plies, {each}, and {len(self.patch_angles)} are listed")
        set_("cover_angles", _angles(self.cover_angles, "The cover plies"))
        if self.cover_angles:
            set_("cover_overlap_m", _positive(self.cover_overlap_m, "The cover plies' overlap"))
        elif self.cover_overlap_m not in (0, 0.0):
            raise RepairError("An overlap is given for cover plies, and no cover ply is listed")
        else:
            set_("cover_overlap_m", 0.0)
        self._cover_material(set_)
        bondline = self.adhesive.thickness_m
        if bondline >= self.group_thickness_m:
            raise RepairError(f"The bondline ({bondline:g} m) must be thinner than the plies of one step ({self.group_thickness_m:g} m)")
        if bondline >= self.step_length_m or bondline >= self.damage_diameter_m / 2:
            raise RepairError("The bondline must be thinner than a step is long and than the damage's radius")
        if self.through and self.steps == 1 and not self.cover_angles:
            raise RepairError("One step through every ply leaves no ledge to bond to: give more steps, or cover plies")
        reach = 2 * self.cover_radius_m
        if self.patch_shape == "strip" and self.panel_length_m is not None and reach >= self.panel_length_m:
            raise RepairError(f"The repair is {reach:g} m long along the load, so the panel must be longer than that (it is "
                              f"{self.panel_length_m:g} m long); a strip runs across the panel's whole width, whatever its width")
        if self.patch_shape == "round" and reach >= min(self._panel_sides(), default=math.inf):
            raise RepairError(f"The repair is {reach:g} m across, so the panel must be longer and wider than that "
                              f"(it is {self._panel_words()})")
        self._delamination()

    def _delamination(self) -> None:
        """Plies that may part need two plies to part (ADR-0200): two plies of the patch and its cover plies, or two groups."""
        if self.delamination is None:
            return
        plies = self.patch_plies + len(self.cover_angles)
        if self.delamination.between == "plies" and plies < 2:
            raise RepairError("The patch has one ply and no cover ply, so no two of its plies could part from each other: leave the "
                              "delamination out")
        groups = self.patch_groups + bool(self.cover_angles)
        if self.delamination.between == "groups" and groups < 2:
            raise RepairError("The patch is one group of plies with no cover plies, so no two groups could part from each other: say "
                              "between = \"plies\" to let its plies part, or leave the delamination out")
        self.delamination.check_energies(*self.delamination_stiffness())

    def delamination_stiffness(self) -> tuple[float, float]:
        """The stiffness between two of the patch's plies where they may part, in peel and in shear (Pa/m): as the repair states
        it, or set from the plies beside the line (amendment 1), DELAMINATION_PENALTY times E3 / t in peel and G13 / t in shear,
        with E3 and G13 the lower of the patch's and the cover plies' and t the thinnest of what lies beside a line: a ply
        where every two plies may part, a group (a step's plies, or the cover plies) where only groups may. Refused, with what
        to state, when a material has no constants through its thickness."""
        law = self.delamination
        if law is None:
            raise RepairError("The repair does not say that its patch's plies may part")
        if law.stated_stiffness:
            return law.peel_stiffness_pa_m, law.shear_stiffness_pa_m
        materials = [self.patch_material] + ([self.cover_material or self.patch_material] if self.cover_angles else [])
        if any(material.through is None for material in materials):
            raise RepairError("To set the stiffness between the patch's plies from the plies themselves, the patch's material needs its "
                              "constants through the thickness (E3 and G13); or state peel_stiffness and shear_stiffness in [delamination]")
        e3, g13 = min(m.through.E3 for m in materials), min(m.through.G13 for m in materials)
        if law.between == "plies":
            thickness = min(m.ply_thickness_m for m in materials)
        else:
            groups = [self.group_thickness_m] + ([self.cover_thickness_m] if self.cover_angles else [])
            thickness = min(groups)
        return DELAMINATION_PENALTY * e3 / thickness, DELAMINATION_PENALTY * g13 / thickness

    def _gauge(self, set_) -> None:
        """A gauge reads a strip gripped at its ends, as a coupon's test reads it (ADR-0196): centred on the repair, shorter than the
        length free between the grips, on one of the two faces."""
        if self.gauge_face not in GAUGE_FACES:
            raise RepairError(f"The gauge is on one of the faces {', '.join(GAUGE_FACES)}, got {self.gauge_face!r}")
        if self.gauge_length_m is None:
            return
        set_("gauge_length_m", _positive(self.gauge_length_m, "The gauge's length"))
        if self.panel_held != "ends":
            raise RepairError("A gauge reads a strip gripped at its ends, as its test does: grip the strip at its ends, or leave the gauge out")
        if self.gauge_length_m >= self.panel_length_m:
            raise RepairError(f"The gauge must be shorter than the length free between the grips: it is {self.gauge_length_m:g} m long, "
                              f"and the panel {self.panel_length_m:g} m")

    def _step_lengths(self, set_) -> None:
        """The ledges' own lengths, when they are listed: one for each ledge, the steps less one, from the widest step inward,
        and the step length the shortest of them, which the checks of a step's length use."""
        if isinstance(self.step_lengths_m, (str, bytes)) or not hasattr(self.step_lengths_m, "__iter__"):
            raise RepairError("The steps' lengths must be a list of lengths, one for each ledge")
        lengths = tuple(self.step_lengths_m)
        if not lengths:
            set_("step_lengths_m", ())
            return
        ledges = self.steps - 1
        if not ledges:
            raise RepairError("One step has no ledge between steps: give it one step length, not a list")
        if len(lengths) != ledges:
            each = "1 step length, for the ledge" if ledges == 1 else f"{ledges} step lengths, one for each ledge from the widest step inward"
            raise RepairError(f"{self.steps} steps have {ledges} {'ledge' if ledges == 1 else 'ledges'} between them, so the list holds {each}; "
                              f"it holds {len(lengths)}")
        lengths = tuple(_positive(value, f"The length of step {number}") for number, value in enumerate(lengths, 1))
        if not math.isclose(self.step_length_m, min(lengths), rel_tol=1e-12):
            raise RepairError("With the steps' lengths listed, the step length is the shortest of them")
        set_("step_lengths_m", lengths)

    def _cover_material(self, set_) -> None:
        """The cover plies' material: the patch's unless one is given, and none without cover plies."""
        if self.cover_material is None:
            set_("cover_material", self.patch_material)
        elif not isinstance(self.cover_material, RepairMaterial):
            raise RepairError("The cover plies' material must be a ply material")
        elif not self.cover_angles:
            raise RepairError("A material is given for cover plies, and no cover ply is listed")

    def _external(self, set_) -> None:
        """The checks of a patch bonded on top over a hole."""
        if self.pocket is not None:
            raise RepairError("A patch bonded on top has no stepped cut to fill: only a flush repair's deepest step may be filled with resin")
        if self.patch_material is None:
            set_("patch_material", self.parent_material)
        elif not isinstance(self.patch_material, RepairMaterial):
            raise RepairError("The patch's material must be a ply material")
        if self.patch_angles is None:
            raise RepairError("An external patch needs its plies listed, from the one on the laminate upward")
        set_("patch_angles", _angles(self.patch_angles, "The patch's layup"))
        if len(self.patch_angles) != self.patch_plies:
            raise RepairError(f"{self.steps} steps of {self.plies_per_step} plies make a patch of {self.patch_plies} plies, and "
                              f"{len(self.patch_angles)} are listed")
        if tuple(self.cover_angles) or self.cover_overlap_m not in (0, 0.0) or self.cover_material is not None:
            raise RepairError("An external patch has no cover plies: its longest plies are its first step")
        set_("cover_angles", ())
        set_("cover_overlap_m", 0.0)
        set_("patch_overlap_m", _positive(self.patch_overlap_m, "The patch's overlap past the damage's edge"))
        bondline = self.adhesive.thickness_m
        if bondline >= self.step_length_m or bondline >= self.patch_overlap_m:
            raise RepairError("The bondline must be thinner than a step is long and than the patch's overlap")
        reach = 2 * self.patch_radius_m
        if self.patch_shape == "round" and reach >= min(self._panel_sides(), default=math.inf):
            raise RepairError(f"The patch is {reach:g} m across, so the panel must be longer and wider than that "
                              f"(it is {self._panel_words()})")
        length, width = (math.inf if side is None else side for side in (self.panel_length_m, self.panel_width_m))
        if self.patch_shape == "strip" and (reach >= length or self.damage_diameter_m >= width):
            raise RepairError(f"A strip patch {reach:g} m long over a hole of {self.damage_diameter_m:g} m needs a panel longer than "
                              f"the patch and wider than the hole (it is {self._panel_words()})")

    def _panel_sides(self) -> tuple[float, ...]:
        """The panel's length and width as far as they are stated."""
        return tuple(side for side in (self.panel_length_m, self.panel_width_m) if side is not None)

    def _panel_words(self) -> str:
        if self.panel_width_m is None:
            return f"{self.panel_length_m:g} m long"
        return f"{self.panel_width_m:g} m wide" if self.panel_length_m is None else f"{self.panel_length_m:g} m by {self.panel_width_m:g} m"

    # ------------------------------------------------------------------------------------------------------- sizes
    @property
    def external(self) -> bool:
        return self.kind == "external"

    @property
    def half_length_m(self) -> float:
        """How far the half slice reaches from the repair's middle: to the panel's end, or, where the panel's length is not stated, a
        quarter past the repair's edge, only so that the slice can be drawn."""
        reach = self.patch_radius_m if self.external else self.cover_radius_m
        return DRAWN_PAST * reach if self.panel_length_m is None else self.panel_length_m / 2

    @property
    def plies(self) -> int:
        return len(self.parent_angles)

    @property
    def ply_thickness_m(self) -> float:
        return self.parent_material.ply_thickness_m

    @property
    def thickness_m(self) -> float:
        """The laminate's thickness."""
        return self.plies * self.ply_thickness_m

    @property
    def patch_groups(self) -> int:
        """How many groups of plies the patch has: one for each step, less the pocket's when it is filled with resin."""
        return self.steps - (self.pocket is not None)

    @property
    def patch_plies(self) -> int:
        """How many plies the patch has: one group for each step it fills."""
        return self.patch_groups * self.plies_per_step

    @property
    def plies_removed(self) -> int:
        """The laminate plies the steps cut: none under an external patch, whose hole is the damage itself."""
        return 0 if self.external else self.steps * self.plies_per_step

    @property
    def group_thickness_m(self) -> float:
        """The height of one step: the thickness of its patch plies, which in a flush repair is that of the plies it removes."""
        material = self.patch_material if self.external else self.parent_material
        return self.plies_per_step * material.ply_thickness_m

    @property
    def patch_thickness_m(self) -> float:
        return self.patch_groups * self.group_thickness_m

    @property
    def through(self) -> bool:
        """Every ply is cut at the repair's middle: the deepest step of a flush repair is a hole, as an external repair's
        damage always is."""
        return self.external or self.plies_removed == self.plies

    @property
    def depth_m(self) -> float:
        """How deep the stepped cavity is, from the top face: nothing under an external patch."""
        return 0.0 if self.external else self.steps * self.group_thickness_m

    def cut_radius_m(self, step: int) -> float:
        """The radius of step `step`. Flush (step 1 at the top): where it is cut, the damage's radius for the deepest and one
        step length more for each step above it. External (step 1 on the laminate): how far its plies reach, the damage's
        radius and the patch's overlap for the shortest and one step length more for each step under it."""
        if not 1 <= step <= self.steps:
            raise RepairError(f"The repair has steps 1 to {self.steps}, not {step}")
        ledges = math.fsum(self.step_lengths_m[step - 1:]) if self.step_lengths_m else (self.steps - step) * self.step_length_m
        return self.damage_diameter_m / 2 + self.patch_overlap_m + ledges

    @property
    def ledge_lengths_m(self) -> tuple[float, ...]:
        """The length of each ledge, the steps less one, from the widest step inward: each the step length, or each its own."""
        return self.step_lengths_m or (self.step_length_m,) * (self.steps - 1)

    @property
    def patch_radius_m(self) -> float:
        """The radius of the widest cut, at the top face; of an external patch, how far its longest plies reach."""
        return self.cut_radius_m(1)

    @property
    def cover_radius_m(self) -> float:
        """How far the repair reaches from its middle: the cover plies' edge, or the widest cut where there is no cover."""
        return self.patch_radius_m + self.cover_overlap_m

    @property
    def cover_thickness_m(self) -> float:
        return len(self.cover_angles) * self.cover_ply_thickness_m

    @property
    def cover_ply_thickness_m(self) -> float:
        """The thickness of one cover ply: its own material's, which is the patch's unless said."""
        return (self.cover_material or self.patch_material).ply_thickness_m

    def material(self, kind: str) -> RepairMaterial:
        """The ply material of a part of the slice: "parent", "patch" or "cover"."""
        found = {"parent": self.parent_material, "patch": self.patch_material, "cover": self.cover_material or self.patch_material}.get(kind)
        if found is None:
            raise RepairError(f"A ply's part is the laminate, the patch or a cover ply, not {kind!r}")
        return found

    # ------------------------------------------------------------------------------------------------------- plies
    def parent_ply_step(self, ply: int) -> int | None:
        """The step that removes laminate ply `ply` (1 at the bottom face), or None for a ply no step cuts."""
        if not 1 <= ply <= self.plies:
            raise RepairError(f"The laminate has plies 1 to {self.plies}, not {ply}")
        if self.external:
            return None
        from_top = self.plies - ply  # 0 for the top ply
        return from_top // self.plies_per_step + 1 if from_top < self.plies_removed else None

    def patch_group(self, step: int) -> tuple[float, ...]:
        """The angles of the patch plies of step `step`, lowest first: none in a pocket filled with resin (ADR-0199)."""
        self.cut_radius_m(step)
        if self.pocket is not None and step == self.steps:
            return ()
        start = (step - 1 if self.external else self.patch_groups - step) * self.plies_per_step
        return self.patch_angles[start:start + self.plies_per_step]

    def patch_over(self, groups: int) -> tuple[float, ...]:
        """The angles of patch groups 1 to `groups` (step 1 the top), lowest first: the patch plies that lie over step
        `groups`'s ledge in a flush repair."""
        return tuple(angle for step in range(groups, 0, -1) for angle in self.patch_group(step))
