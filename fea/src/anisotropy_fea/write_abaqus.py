"""Write an FEModel as an Abaqus input deck in the dialect our own reader accepts (ADR-0030).

The deck has the structure of the team's Abaqus/CAE decks: one part with nodes, elements and the composite
shell section; one instance; assembly-level node and element sets, reference nodes, node surfaces and
kinematic couplings when the grips are couplings; the material; one linear static step with numeric boundary
conditions, concentrated loads and output requests. Numbers are written in the deck's unit system from the
model's SI values. The text is deterministic, so its SHA-256 identifies the model.

The deck is valid Abaqus/Standard input as written (ADR-0045 amendment 2): every line is at most 256 bytes, the longest
Abaqus reads, so a longer heading comment is wrapped. Abaqus counts bytes of the UTF-8 file, not characters: it truncated a
389-character comment on 2026-10-24, and on 2026-10-25 a 253-character line holding five two-byte "·" (258 bytes). Every
`*El Print` table holds one variable, because Abaqus/Standard refused the combined tables `SF, SE` and `S, E` of a composite
shell ("THERE ARE MORE THAN 9 OUTPUT REQUESTS IN A SINGLE TABLE"). The `S` and `E` tables of a membrane coupon list every
layer's middle section point on their first data line, because without the list Abaqus printed the bottom of ply 1 and the top of
the last ply only (2026-11-08), and the validation table needs every ply at its centroid (ADR-0066). A data line holds at most 16
entries (PER_LINE): Abaqus 2025 reads the first 16 section points of a longer list and leaves the rest out of the print and the
field output without a warning, so a longer list is one request per 16 points (ADR-0045 amendment 3). The step's field output holds
the section forces SF of every element, which Abaqus 2025's PRESELECT leaves out for a shell, so the laminate's stress can be read
across the whole model.
"""

from __future__ import annotations

from .femodel import FEModel, section_shear_stiffness
from .spec import follows_shape
from .units import deck_units_of, from_si, load_from_si

SECTION_POINTS = 3  # Simpson integration points per layer, Abaqus's default for a composite shell; the middle of layer k is point 3k - 1

PER_LINE = 16
MAX_LINE = 256  # bytes in one line of an Abaqus input file, in the UTF-8 the deck is written in


def number(value: float) -> str:
    text = f"{value:.10g}"
    return text if ("." in text or "e" in text or "inf" in text or "nan" in text) else text + "."


def _rows(labels: list[int]) -> list[str]:
    return [", ".join(str(label) for label in labels[i:i + PER_LINE]) for i in range(0, len(labels), PER_LINE)]


def _middles(model: FEModel) -> list[int]:
    """The middle section point of every layer, bottom first: 2, 5, 8, ... (SECTION_POINTS to a layer)."""
    return [SECTION_POINTS * k + (SECTION_POINTS + 1) // 2 for k in range(len(model.section.plies))]


def line_bytes(line: str) -> int:
    return len(line.encode("utf-8"))


def _comment(line: str) -> list[str]:
    """`** line`, wrapped at spaces into lines of at most MAX_LINE bytes when longer; a continuation is indented two spaces more
    than the line it continues. A single word that cannot fit a line is refused rather than cut (a URL would break)."""
    whole = f"** {line}"
    if line_bytes(whole) <= MAX_LINE:
        return [whole]
    indent = line[:len(line) - len(line.lstrip())]
    pieces, prefix, words = [], f"** {indent}", []
    for word in line.split():
        if words and line_bytes(prefix + " ".join([*words, word])) > MAX_LINE:
            pieces.append(prefix + " ".join(words))
            prefix, words = f"** {indent}  ", []
        if line_bytes(prefix + word) > MAX_LINE:
            raise ValueError(f"a heading word of {line_bytes(word)} bytes cannot fit an Abaqus line of {MAX_LINE} bytes: {word[:60]}...")
        words.append(word)
    pieces.append(prefix + " ".join(words))
    return pieces


# How Abaqus/CAE takes a file a person downloads (ADR-0129 amendment 5): File > Import > Part reads the mesh alone, and a job made from
# that model has an empty assembly ("THIS MODEL HAS EITHER INCORRECT OR NO ELEMENT DEFINITIONS"). Said first in the file, as comments.
OPENING = (
    "To open this file in Abaqus/CAE: File > Import > Model. It makes a new model named after the file; create the job from that model.",
    "File > Import > Part reads the mesh alone (no material, layup, step, boundary conditions or loads), so a job from it has no elements.",
    "To run the file as it is: in the Job module, Create with Source: Input file. On a command line: abaqus job=<name> input=<this file>.",
)


# A plate whose shape is followed (ADR-0142, step 2): the step as the file a person downloads states it, in the tenths of the load our own
# followed solve is read at. A pressure follows the surface in Abaqus as in CalculiX, and a force keeps its direction.
FOLLOWED_STEP = ("*Step, name=Step-1, nlgeom=YES, inc=200", "*Static", "0.1, 1., 1e-06, 0.1")
FOLLOWED_NOTE = ("The step follows the plate's shape as the load rises (nlgeom=YES), in increments of a tenth of the load: the answer is not "
                 "a linear one and does not scale with the load.")


# What the stated stiffness costs in Abaqus, and how to trade it (ADR-0053 amendment 4): Abaqus gives no shear stress between the plies for a
# section that states its transverse shear stiffness.
SHEAR_STIFFNESS_NOTE = ("The shell's transverse shear stiffness as we solve it, from the plies' equilibrium (ADR-0053 amendment 3), in Ori-1's "
                        "axes (1 along +y, 2 along -x), force per length: stated so that Abaqus solves the same shell. While it is stated, "
                        "Abaqus gives no shear stress between the plies (TSHR13, TSHR23). To get that output, put '** ' in front of the two "
                        "lines below: Abaqus then computes its own stiffness from the plies. Its documentation calls that stiffness a less "
                        "accurate approximation for plies not symmetric about the midsurface, and the assumption behind it a simplifying "
                        "one for an unbalanced section. Our own shear between the plies is in our result.")


def local_shear_stiffness(model: FEModel) -> tuple[float, float, float]:
    """K11, K22, K12 of the section's transverse shear stiffness (`section_shear_stiffness`, SI) in the decks' local axes, direction 1 along
    global +y and 2 along global -x (Ori-1 here, ESYS 11 in the Ansys file): K = R H R^T with R = [[0, 1], [-1, 0]]. An off-diagonal below
    1e-12 of the diagonal, the round-off of a section with none, is written as 0."""
    H = section_shear_stiffness(model)
    k12 = float(-H[0, 1]) if abs(H[0, 1]) > 1e-12 * float(max(H[0, 0], H[1, 1])) else 0.0
    return float(H[1, 1]), float(H[0, 0]), k12


def write_abaqus_download(model: FEModel, units: str | None = None) -> str:
    """The deck as a person downloads it (ADR-0129): the deck a run writes, with how to open it said first (`OPENING`), and its step
    with nonlinear geometry on when the plate's Analysis step asks for it (ADR-0142)."""
    return write_abaqus(model, units, opening=True, followed=follows_shape(model.spec))


def write_abaqus(model: FEModel, units: str | None = None, opening: bool = False, followed: bool = False) -> str:
    """The deck text. `opening` puts how Abaqus/CAE opens the file first under the heading, for a file a person downloads. `followed`
    writes the step with nonlinear geometry on; the deck our own kernel reads never has it, the kernel being linear."""
    units = units or deck_units_of(model.spec.units)  # a deck is written in a deck system, whatever the coupon is stated in (ADR-0061)
    length = lambda v: from_si(v, "length", units)  # noqa: E731
    stress = lambda v: from_si(v, "stress", units)  # noqa: E731
    mesh, spec, material = model.mesh, model.spec, model.material
    out: list[str] = ["*Heading"]
    if opening:
        out += [piece for line in OPENING for piece in _comment(line)]
    if followed:
        out += _comment(FOLLOWED_NOTE)
    out += [piece for line in model.heading for piece in _comment(line)]
    out.append("*Preprint, echo=NO, model=NO, history=NO, contact=NO")

    out.append(f"*Part, name={model.part}")
    out.append("*Node")
    for index, (x, y) in enumerate(mesh.xy, start=1):
        out.append(f"{index}, {number(length(x))}, {number(length(y))}, 0.")
    element_type = spec.output.abaqus.element if mesh.order == 1 else "S8R"  # S4R unless the spec asks for S4 (ADR-0089 amendment 2)
    out.append(f"*Element, type={element_type}")
    for index, nodes in enumerate(mesh.connectivity(), start=1):
        out.append(f"{index}, " + ", ".join(str(int(n) + 1) for n in nodes))
    out.append(f"*Elset, elset={model.section.elset}, generate")
    out.append(f"1, {mesh.element_count}, 1")
    # The layup's local direction 1 is global +y, the coupon's length axis, so the layer lines carry the angles as the coupon states them
    # (ADR-0065): a = (0, 1, 0), b = z cross a = (-1, 0, 0), a right-handed frame with axis 3 along +z, and no extra rotation.
    out.append("*Orientation, name=Ori-1")
    out.append("0., 1., 0., -1., 0., 0.")
    out.append("3, 0.")
    section = model.section
    if section.homogeneous:  # one isotropic material (ADR-0075): its thickness and the layer's section points; axis 1 along the length as above
        ply = section.plies[0]
        out.append(f"*Shell Section, elset={section.elset}, material={ply.material}, orientation=Ori-1")
        out.append(f"{number(length(ply.thickness_m))}, {SECTION_POINTS}")
    else:
        out.append(f"*Shell Section, elset={section.elset}, composite, orientation=Ori-1, layup={section.layup}" + (", symmetric" if section.symmetric else ""))
        for ply in section.listed:
            out.append(f"{number(length(ply.thickness_m))}, {SECTION_POINTS}, {ply.material}, {number(ply.angle_deg)}, {ply.name}")
    k11, k22, k12 = local_shear_stiffness(model)
    out += _comment(SHEAR_STIFFNESS_NOTE)
    out.append("*Transverse Shear Stiffness")
    out.append(", ".join(number(from_si(v, "force_per_length", units)) for v in (k11, k22, k12)))
    out.append("*End Part")

    out.append("*Assembly, name=Assembly")
    out.append(f"*Instance, name={model.instance}, part={model.part}")
    out.append("*End Instance")
    for point in model.reference_points:
        out.append("*Node")
        out.append(f"{point.label}, {number(length(point.xy[0]))}, {number(length(point.xy[1]))}, 0.")
        out.append(f"*Nset, nset={point.set_name}")
        out.append(f"{point.label},")
    for name, indices in model.node_sets.items():
        out.append(f"*Nset, nset={name}, instance={model.instance}")
        out += _rows([int(i) + 1 for i in indices])
    for name, indices in model.element_sets.items():
        out.append(f"*Elset, elset={name}, instance={model.instance}")
        out += _rows([int(i) + 1 for i in indices])
    for coupling in model.couplings:
        out.append(f"*Surface, type=NODE, name={coupling.node_set}_CNS_, internal")
        out.append(f"{coupling.node_set}, 1.")
    for coupling in model.couplings:
        out += _comment(f"Constraint: {coupling.name}")
        out.append(f"*Coupling, constraint name={coupling.name}, ref node={coupling.reference_set}, surface={coupling.node_set}_CNS_")
        out.append("*Kinematic")
    out.append("*End Assembly")

    out.append(f"*Material, name={material.name}")
    if material.isotropic:
        out.append("*Elastic")
        out.append(f"{number(stress(material.E1))}, {number(material.nu12)}")
    else:
        out.append("*Elastic, type=LAMINA")
        out.append(", ".join(number(stress(v)) for v in (material.E1, material.E2)) + f", {number(material.nu12)}, "
                   + ", ".join(number(stress(v)) for v in (material.G12, material.G13, material.G23)))
    if material.strengths is not None:
        s = material.strengths
        line = ", ".join(number(stress(v)) for v in (s.F1t, -s.F1c, s.F2t, -s.F2c, s.F6))
        if material.f12_star is not None:
            line += f", {number(material.f12_star)}"
        out.append("*Fail Stress")
        out.append(line)

    if followed:
        out += FOLLOWED_STEP
    else:
        out.append("*Step, name=Step-1, nlgeom=NO")
        out.append("*Static")
        out.append("1., 1., 1e-05, 1.")
    out.append("*Boundary")
    for boundary in model.boundaries:
        line = f"{boundary.target}, {boundary.dof_first}, {boundary.dof_last}"
        if boundary.value != 0.0:
            line += f", {number(length(boundary.value) if boundary.dof_last <= 3 else boundary.value)}"  # a rotation stays in radians
        out.append(line)
    if model.loads:
        out.append("*Cload")
        for load in model.loads:
            out.append(f"{load.target}, {load.dof}, {number(load_from_si(load.value, load.dof, units))}")  # a moment on dofs 4 to 6
    if model.pressures:
        out.append("** On a shell element the P label of *Dload is positive along the element normal (+z here). The spec's pressure is positive against it, pressing on the top face, so it is written here with the opposite sign.")
        out.append("*Dload")
        for pressure in model.pressures:
            if pressure.varies:  # each element its own value: the distribution's mean over it (ADR-0054 amendment 2)
                out += _comment(f"{pressure.elset}: a {pressure.distribution} pressure, {number(stress(pressure.value))} at the middle of the region, "
                                "each element carrying its mean over the element.")
                out += [f"{model.instance}.{e + 1}, P, {number(stress(-v))}" for e, v in zip(pressure.elements, pressure.values)]
            else:
                out.append(f"{pressure.elset}, P, {number(stress(-pressure.value))}")
    requests = spec.output.abaqus
    out.append("*Restart, write, frequency=0")
    if requests.field_preselect:
        out.append("*Output, field, variable=PRESELECT")
        out.append("*Output, history, variable=PRESELECT")
    if requests.node_print:
        for reaction_set in (model.support_sets if model.bending else model.support_sets[:1]):  # the moving grip, or the supports and the nose
            out.append(f"*Node Print, nset={reaction_set}, totals=YES")
            out.append("RF")
        for name in model.probe_nodes:
            out.append(f"*Node Print, nset=Probe-{name}")
            out.append("U")
    if requests.el_print:
        # a composite's *El Print writes the two outer section points unless the first data line lists the points wanted (seen on
        # 2026-11-08: points 1 and 24 of 8 layers); a membrane coupon lists the middle of every layer, the ply's centroid value the
        # validation table compares (ADR-0066); a bending coupon keeps the default, the faces, where its stresses are largest
        lists = [] if model.bending else _rows(_middles(model))  # one request per 16 points: a data line holds no more
        for name in model.probe_elements:
            for variable in ("SF", "SE", "S", "E"):
                for points in (lists if variable in ("S", "E") else []) or [None]:
                    out.append(f"*El Print, elset=Probe-{name}, position=CENTROIDAL")
                    if points:
                        out.append(points)
                    out.append(variable)
    if requests.every_layer and not model.section.homogeneous:
        # every layer's middle section point in the ODB, as the data line before the variables lists them: CAE shows each ply, and the
        # comparison reads every element and ply (tools/abaqus_every_output.py); Abaqus 2025 accepted this form on 2026-11-11. Past 16
        # plies the next points are a request of their own, with the stresses and strains alone (the section's SF and SE are written once)
        for k, points in enumerate(_rows(_middles(model))):
            out.append("*Output, field")
            out.append("*Element Output, directions=YES")
            out.append(points)
            out.append("S, E, SF, SE" if k == 0 else "S, E")
    else:
        # the section forces of every element in the field output: PRESELECT has none for a shell, and without them the laminate's stress
        # can be compared at the probes alone (ADR-0045 amendment 3)
        out.append("*Output, field")
        out.append("*Element Output, directions=YES")
        out.append("SF")
    out.append("*End Step")
    return "\n".join(out) + "\n"
