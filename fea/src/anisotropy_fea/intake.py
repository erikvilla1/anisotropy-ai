"""The coupon input form (ADR-0046): the Excel template an engineer fills in with the inputs of a coupon test, and its reading into
the two spec files our tools build from.

`write_blank_form` writes the template: one input sheet with a labelled row per input (the team's cells yellow, the fixed words
as lists, the units and what the row means beside each), a "How to fill it in" sheet, a Definitions sheet that explains every term
with an example, a read-only sheet of the library materials the team may pick, and a hidden Record sheet for our tools. The library list and the versions are read at write time, so the form is
generated, never kept as a file in the repository.

`read_form` reads a filled-in form back by its labels, and `read_values` reads the same rows from one JSON object, the values file
the workspace sends (ADR-0046 amendment 2); `read_input` takes either. `check_form` turns the cells into typed values and names every
problem at once (ADR-0003); `designation_for` gives the coupon its name by the rules of the coupon tests (one code, one meaning);
`spec_data` builds the spec as a plain dict with our defaults filled in; `render_toml` writes it as the commented TOML the rest of
the tools read; `build_specs` does all of that for the team's build and its CalculiX twin and lets `spec.parse_spec` judge the
exact text that will be written. The form never re-implements a spec rule.

The Units row says which unit system every number on the form is in, "mm-MPa" unless another is picked; the spec is written in
that system and the decks in `units.deck_units_of` it (ADR-0061). The library sheet lists its constants in MPa and mm.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from collections.abc import Callable
from typing import Any

from anisotropy_engine.library import LibraryMaterial, library_material, list_datasets

from . import __version__, enabled, forms, paths, tension_input
from .dogbone import OutlineError, dogbone_outline
from .standards import NONE as NO_STANDARD, PROFILES, STANDARD_WORDS, VARIANT_WORDS, profile_of_word
from .spec import (MOST_ELEMENTS, MOST_ELEMENTS_STATED, AREA_REGIONS, EDGE_REGIONS, PLATE_KINDS, PRESSURE_DISTRIBUTIONS, BENDING_KINDS, ABAQUS_NAME, DEFAULT_NAMES, DESIGNATION, IN_PLANE_KINDS, TEST_CODES, TOW_TEST, CouponSpec, SpecError, follows_shape, full_angles, element_count_text, load_spec, parse_spec,
                   to_si)
from .mesher import hole_blocks
from .spec import test_name as test_word
from .units import UNIT_LABEL, UNIT_SYSTEMS, deck_units_of, unit_factors, units_words
from .units import from_si as value_from_si, to_si as value_to_si

FORM_VERSION = "0.10"  # 0.10: twenty ply rows, so a symmetric stack of 40 plies is entered as printed (ADR-0046 amendment 11)
# 0.9: a plastic, one isotropic material with no plies, and the dog-bone's rows (ADR-0075)
# 0.8: the Standard row is a list of the standards we check, with the Specimen, tab and strain rows (ADR-0072)
# 0.7: the ply rows count their angles from the coupon's length axis (ADR-0065); a 0.6 file is refused, never reinterpreted. A 0.7 file is read
# as it is: no row changed its meaning in 0.8, the new rows are blank, and a Standard row that names no standard of the list is refused by row.
# A 0.8 file is read as it is too: every 0.9 row is new, and blank means a laminate of plies cut as a straight strip. A 0.9 file is
# read as it is: its sixteen ply rows mean what they meant, and the four new ones are blank.
PLIES = 20  # rows offered for the ply angles: 40 plies mirrored, the most the second solver's memory was measured on (calculix.FITTED_PLIES)
READ_VERSIONS = ("0.7", "0.8", "0.9", FORM_VERSION)
ROWS_ADDED = {"0.8": ("specimen", "tab_thickness", "tab_bevel", "tab_material", "strain_device", "strain_length"),
              "0.9": ("narrow_width", "narrow_length", "radius", "outer_radius", "material_kind", "thickness", "own_E", "own_nu"),
              "0.10": tuple(f"ply_{i}" for i in range(17, PLIES + 1))}  # a form of an older version lacks them
INPUT, HOWTO, DEFINITIONS, LIBRARY, RECORD = "Coupon", "How to fill it in", "Definitions", "Library materials", "Record"
UNITS = "mm-MPa"  # the system the rows are in unless the Units row says another, the one the labels are written in, and the library sheet's
TEST_ORDER = ("unnotched_tension", "compression", "open_hole_tension", "shear_pm45", "three_point_bending", "four_point_bending", "plate")  # as the form lists them
assert set(TEST_ORDER) == set(IN_PLANE_KINDS) | set(BENDING_KINDS) | set(PLATE_KINDS)
PLATE_LISTS = ("supports", "loads", "regions")  # the lists a plate carries beside the rows, sent by the workspace only (ADR-0054)
FOLLOWED_KEY, FOLLOWED_LABEL = "nonlinear_geometry", "Nonlinear geometry"  # the Analysis step's switch, sent by the workspace only (ADR-0142)
FOLLOWED_PLATE_ONLY = ("offered on a plate only: a coupon pulled along its length keeps its shape, and following it changes the answer only at "
                       "strains past first failure, where solvers differ by the stress and strain they use")  # ADR-0142
TESTS = {TEST_CODES[kind][1]: kind for kind in TEST_ORDER}  # the test's name on the form -> the spec's kind
YES_NO = ("yes", "no")
CONTROLS = ("displacement", "force")
GRIPS = ("coupling", "nodal")
REGIONS = ("tabs", "line")
STRAIN_DEVICES = ("extensometer", "strain gauge")
MATERIAL_KINDS = ("plies", "isotropic")  # a laminate of plies, or one isotropic material with no plies (ADR-0075)
DOGBONE_KEYS = ("narrow_width", "narrow_length", "radius", "outer_radius")
ISOTROPIC_KEYS = ("thickness", "own_E", "own_nu")
PLY_MATERIAL_KEYS = ("library", "own_E1", "own_E2", "own_G12", "own_nu12", "own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6", "G13", "G23", "f12_star")
HOLE_DEFAULTS = {"circumferential": 32, "radial_layers": 6, "ring_ratio": 2.0, "growth": 1.2}  # the public open-hole check's O-grid
# The fewest hole rows a model is built with, as a multiple of the defaults: 64 nodes around a hole and 12 rings, the fewest of those
# measured whose element at the peak beside a hole matches the closed form at its centroid within 1 % of the far-field stress
# (ADR-0030 amendment 10). The stress beside a hole scales with its radius, so the same rows resolve a hole of any size.
HOLE_RESOLVED = 2
# The largest element size, in hole radii, at which those rows resolve it so: the plate's elements meet the ringed square, and larger
# ones read the peak low however many rows the hole has (ADR-0030 amendment 10; at 0.67 radii 0.73 % of S, at 0.83 radii 1.07 %).
HOLE_ELEMENT_RADII = 0.8
ELEMENT_SIZE_DEFAULT = 2.0  # mm, the public checks' row spacing; `element_size_default` gives it in the stated units
FPF_CRITERIA = ("max_stress", "tsai_hill")  # what "all" reports when the material has strengths; Tsai-Wu joins when f12* is given
CRITERION_WORDS = ("all", "maximum stress", "tsai-hill", "tsai-wu", "none")  # the Failure criterion row
CRITERION_OF_WORD = {"maximum stress": "max_stress", "tsai-hill": "tsai_hill", "tsai-wu": "tsai_wu"}
WORD_OF_CRITERION = {criterion: word for word, criterion in CRITERION_OF_WORD.items()}
VALUES_SUFFIX = ".json"  # a values file: the form's rows as one JSON object, what the workspace sends (ADR-0046 amendment 2)
MATERIAL_CODE = re.compile(r"^[A-Z][A-Z0-9]*$")
LAYUP_CODE = re.compile(r"^L[1-9][0-9]*$")
# The most a coupon's name and a tab's material hold, counted in bytes of UTF-8, as a file counts: what the API's coupon field and a
# name of a deck hold. A coupon's name is capitals, digits and hyphens (`spec.DESIGNATION`), so its bytes are its characters; a tab's
# material is free text, where a letter outside ASCII takes 2 to 4 bytes.
NAME_LENGTH = 80
# The most bytes of UTF-8 in one word of a text row that is written into a model's file (`FILE_TEXT`). Such a row goes in as comment
# lines broken between words and never inside one (a source's address would break). A line of an Abaqus input file holds 256 bytes, the text as typed
# (`write_abaqus.MAX_LINE`); one of a Mechanical APDL file holds 640 characters of ASCII, a letter outside ASCII written as its code
# of up to ten characters (`write_ansys.ascii_text`). A word of 200 bytes fits both with its line's prefix: at most 205 bytes in the
# first, and at most 504 characters in the second (fifty letters of four bytes, ten characters each).
WORD_BYTES = 200
# The free text rows the writers put into a file for Abaqus or Ansys (`tests/test_studio_tool.py` holds the list against the files). A
# tab's material goes in too, and into a STEP file, under its own bound, `NAME_LENGTH`. Who filled the form in and the notes reach no file.
FILE_TEXT = ("size_from", "team_model", "test_data", "own_source")


class TooLarge(ValueError):
    """A whole number too large for a float: JSON may hold one of hundreds of digits."""


def real(value) -> float:
    """A value of a list row as a finite number, or ValueError as for text that is no number: JSON as Python reads it holds Infinity,
    NaN and whole numbers too large for a float."""
    try:
        number = float(value)
    except OverflowError:
        raise TooLarge("the number is too large") from None
    if not math.isfinite(number):
        raise ValueError(f"{number:g} is not a finite number")
    return number
LIBRARY_HELP = ("pick a material by its id; the sheet Library materials lists each one with its constants and source, and once you pick one "
                "this cell shows its constants")  # shown until a material is picked; an Excel text in a formula holds at most 255 characters
assert len(LIBRARY_HELP) <= 255 and '"' not in LIBRARY_HELP


class IntakeError(ValueError):
    """A form that is not ours, incomplete or inconsistent: every problem, each naming its row."""


# --------------------------------------------------------------------------------------------- the rows of the form

@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: str  # "text", "number", "whole", "date", "list", "angle"
    help: str = ""
    required: bool = False
    default: Any = None
    words: tuple[str, ...] = ()  # the list a "list" field offers; the library list is bound to the Library sheet instead
    at_least: float | None = None
    above: float | None = None
    unit: str | None = None  # the kind of unit the row's number carries, read off the label: "length", "stress", "force" or "amount" (a length or a force)

    def __post_init__(self) -> None:
        for suffix, kind in LABEL_UNITS.items():
            if self.unit is None and self.label.endswith(suffix):
                object.__setattr__(self, "unit", kind)

    def label_in(self, units: str) -> str:
        """The label with its unit in the stated system: "Length (mm)" is "Length (in)" for a coupon stated in in-psi."""
        if self.unit is None or units == UNITS:
            return self.label
        lab, mm = UNIT_LABEL[units], UNIT_LABEL[UNITS]
        if self.unit == "amount":
            return self.label.replace(f"({mm['length']} or {mm['force']})", f"({lab['length']} or {lab['force']})")
        return self.label.replace(f"({mm[self.unit]})", f"({lab[self.unit]})")


LABEL_UNITS = {"(mm)": "length", "(MPa)": "stress", "(N)": "force", "(mm or N)": "amount"}  # a label's unit, in the form's own system


BLOCKS: tuple[tuple[str, tuple[Field, ...]], ...] = (
    ("Who fills this in", (
        Field("filled_by", "Filled in by", "text", "your name, so we know whom to ask", required=True),
        Field("date", "Date", "date", "the day you filled it in, as YYYY-MM-DD, e.g. 2026-10-26", required=True),
        Field("notes", "Notes to us", "text", "anything we should know: where a value comes from, which values are estimates, what you want to learn from this coupon"),
    )),
    ("The coupon", (
        Field("units", "Units", "list", "the unit system every number on this form is in: mm-MPa (mm, MPa and N), m-Pa (m, Pa and N), in-psi "
              "(in, psi and lbf) or in-ksi (in, ksi and lbf); left blank, it is mm-MPa; the row labels are written for mm-MPa, so with another "
              "system read each unit as that "
              "system's. Results come back in the units you pick; our Abaqus and CalculiX decks are written in mm, MPa and N whatever you pick",
              default=UNITS, words=tuple(UNIT_SYSTEMS)),
        Field("test", "Test", "list", "the kind of test: unnotched tension (a plain strip pulled), unnotched compression (a plain strip pushed), "
              "open-hole tension (a strip with a hole at its centre, pulled), in-plane shear (a strip of +45 and -45 plies only, pulled), "
              "three-point bending (a strip on two supports pushed down at midspan), four-point bending (pushed down at two lines), plate "
              "(a laminate held and loaded on regions you name, stated from the workspace) or fibre tow tension (a resin-impregnated carbon fibre tow "
              "under ASTM D4018, stated and calculated from the workspace, with no model); see Definitions, Tests", required=True,
              words=(*TESTS, TOW_TEST)),
        Field("material_code", "Material code", "text", "optional: a short code for the material in the coupon's name, capital letters and digits, "
              "X840PW in X840PW-UNT-L1; left blank, the code this material already has is reused, or a new one is derived from the library "
              "record (IM78552 for im7-8552) or numbered (M1, M2, ...) for your own constants"),
        Field("layup_code", "Layup code", "text", "optional: a short code for the stacking sequence, L1, L2 and so on; left blank, the code of this "
              "same stacking sequence is reused or the next free one is given"),
        Field("standard", "Standard", "list", "the test standard the specimen follows, from our list, or none for your own design. With a standard "
              "picked we check the coupon against each of its clauses a model can meet and report the deviations; see Definitions, Test standards",
              default=NO_STANDARD, words=STANDARD_WORDS),
        Field("specimen", "Specimen", "list", "the standard's specimen when it names more than one: for ASTM C1869, A (a 6 mm hole in a 36 mm "
              "wide strip), B (a 3 mm hole in a 10 mm wide strip) or other (a size of its Annex A1, reported as a variation); for ASTM D638, its "
              "Type I, II, III, IV or V of Fig. 1; blank otherwise", words=VARIANT_WORDS),
        Field("size_from", "Where the size comes from", "text", "where the length, width and tabs come from: a standard, a drawing, or your own design",
              required=True),
        Field("team_model", "Your Abaqus model of this coupon", "text", "the name of your Abaqus model or job for this coupon, or not built yet",
              default="not built yet"),
        Field("test_data", "Test data", "text", "measured results we can compare with (a test report or a file name), or none", default="none"),
    )),
    ("Geometry: the coupon lies with its length along y, the direction it is pulled, pushed or spanned; lengths in the units stated above", (
        Field("length", "Length (mm)", "number", "the whole coupon from end to end along the pull, tabs included, e.g. 250; for bending, the span plus the "
              "two overhangs", required=True, above=0),
        Field("width", "Width (mm)", "number", "across the coupon, e.g. 25", required=True, above=0),
        Field("tab_length", "Tab length (mm)", "number", "how much of each end the grip holds, e.g. 56; 0 for no tabs, and then set Grip region to line. "
              "Required for the pulled and pushed tests; leave it blank for bending, which has supports instead of grips", at_least=0),
    )),
    ("Dog-bone (unnotched tension only: a dumbbell, as ASTM D638 Fig. 1 draws it; leave the four rows blank for a straight strip)", (
        Field("narrow_width", "Narrow width (mm)", "number", "the width of the narrow section at mid-length, W in ASTM D638, e.g. 13; the Width row "
              "above is then the overall width at the ends, WO", above=0),
        Field("narrow_length", "Narrow length (mm)", "number", "the length of the straight narrow section, L in ASTM D638, e.g. 57", above=0),
        Field("radius", "Fillet radius (mm)", "number", "the radius of the fillet that joins the narrow section to the wider ends, tangent to the "
              "narrow section, R in ASTM D638, e.g. 76", above=0),
        Field("outer_radius", "Outer radius (mm)", "number", "only for a reverse curve, ASTM D638 Type IV: the second arc's radius, tangent to the "
              "wide end, RO, e.g. 25; blank when the fillet meets the full width at a corner", above=0),
    )),
    ("Tabs and strain measurement (pulled and pushed tests; leave blank for bending and a plate)", (
        Field("tab_thickness", "Tab thickness (mm)", "number", "the thickness of each bonded tab, e.g. 1.5; leave the three tab rows blank when the "
              "coupon is gripped directly or through emery cloth. We draw and report the tabs; our model holds the gripped length rigidly", above=0),
        Field("tab_bevel", "Tab bevel angle (deg)", "number", "the angle of the tab's end facing the gauge section, in degrees: 90 is a square "
              "end, 7 a long taper; ASTM D3039 takes 5 to 90", above=0),
        Field("tab_material", "Tab material", "text", "what the tabs are made of, e.g. E-glass/epoxy at 45 degrees, or steel"),
        Field("strain_device", "Strain measurement", "list", "how the test reads strain along the coupon: an extensometer or a bonded strain "
              "gauge; ASTM D3039 needs it, since its minimum length counts the gauge length", words=STRAIN_DEVICES),
        Field("strain_length", "Strain measurement length (mm)", "number", "the extensometer's gauge length or the strain gauge's active length, "
              "e.g. 25; it must fit between the grips", above=0),
    )),
    ("Bending (three- and four-point bending only; ignored for the other tests)", (
        Field("span", "Support span (mm)", "number", "the distance between the two support lines, e.g. 48, as the standard you follow sets it. "
              "The coupon lies across the supports with its length along y", above=0),
        Field("overhang", "Overhang (mm)", "number", "how far the coupon reaches past each support, so that Length = span + 2 overhang; 0 for a coupon "
              "that ends at its supports", default=0.0, at_least=0),
        Field("load_span", "Loading span (mm)", "number", "four-point bending only: the distance between the two loading noses, centred on the span, "
              "e.g. half the support span", above=0),
    )),
    ("Open hole (open-hole tension, or a plate with a hole; ignored for the other tests)", (
        Field("hole_diameter", "Hole diameter (mm)", "number", "the diameter of the hole at the centre of the coupon, e.g. 6; on a plate the hole's ring "
              "becomes a region you can hold or load", above=0),
        Field("hole_circumferential", "Nodes around the hole", "whole", "how many mesh points sit on the edge of the hole; a multiple of 4, at least 8. "
              "More points give a rounder hole and a sharper peak stress. The model uses at least 64, which resolve the peak beside a hole of any "
              "size, more below an element size of 2 mm (128 at 1 mm, so a finer size refines the hole too) and more round a hole large against "
              "the element size", default=HOLE_DEFAULTS["circumferential"], at_least=8),
        Field("hole_radial", "Element rings around the hole", "whole", "how many rings of elements surround the hole before the regular mesh starts; "
              "more rings give more detail near the hole. The model uses at least 12, more where it adds nodes around the hole (24 at 1 mm), "
              "with the ring growth eased so the grading stays the same", default=HOLE_DEFAULTS["radial_layers"], at_least=1),
        Field("hole_ring", "Ring ratio", "number", "how far the ringed region reaches from the hole's centre, in hole radii: 2 means a square reaching "
              "2 radii out on each side; it must stay inside the width", default=HOLE_DEFAULTS["ring_ratio"], above=1),
        Field("hole_growth", "Ring growth", "number", "how much thicker each ring is than the one inside it: 1.2 means 20% thicker, so the smallest "
              "elements sit at the edge of the hole, where stress changes fastest; 1 keeps every ring the same", default=HOLE_DEFAULTS["growth"], at_least=1),
    )),
    ("What the coupon is made of: plies of a composite, or one isotropic material such as a plastic", (
        Field("material_kind", "Material kind", "list", "plies: a laminate of plies, stated by the layup and a ply material below; isotropic: one "
              "material alike in every direction, such as a plastic or a metal sheet, stated by its thickness, E and nu here, with its name and "
              "source on the Own material rows, and no plies", default="plies", words=MATERIAL_KINDS),
        Field("thickness", "Thickness (mm)", "number", "isotropic only: the coupon's thickness, e.g. 3.2", above=0),
        Field("own_E", "Own material: E (MPa)", "number", "isotropic only: Young's modulus, e.g. 3000 for a rigid plastic", above=0),
        Field("own_nu", "Own material: nu", "number", "isotropic only: Poisson's ratio, above -1 and below 0.5, e.g. 0.35 for a plastic; no unit"),
    )),
    ("Layup, bottom ply first", tuple(
        Field(f"ply_{i}", f"Ply {i}" + (" (bottom)" if i == 1 else ""), "angle",
              "the fibre angle of the bottom ply in degrees, measured from the coupon's length, the direction it is pulled: 0 = fibres along the pull, "
              "90 = fibres across the width, 45 and -45 diagonal. Then one ply per row upward; leave the rest blank" if i == 1
              else "the next ply up" if i == 2 else "")
        for i in range(1, PLIES + 1)) + (
        Field("symmetric", "Symmetric", "list", "yes: the plies listed are the lower half and are mirrored, so 0, 45, -45, 90 becomes 8 plies; "
              "no: the plies listed are the whole stack; required for plies", words=YES_NO),
        Field("ply_thickness", "Ply thickness (mm)", "number", "the cured thickness of one ply, e.g. 0.127; or, when the plies differ, one per ply "
              "row from the bottom, separated by commas, e.g. 0.1, 0.1, 0.4; leave blank only when the library material gives one (its Ply "
              "thickness column on the sheet Library materials)", above=0),
    )),
    ("Material: pick one from our library, or give your own constants", (
        Field("library", "Library material", "list", LIBRARY_HELP),
        Field("own_name", "Own material: name", "text", "the material's name as in your Abaqus model, no spaces, e.g. PREPREG-01"),
        Field("own_E1", "Own material: E1 (MPa)", "number", "stiffness along the fibres (Young's modulus in direction 1)", above=0),
        Field("own_E2", "Own material: E2 (MPa)", "number", "stiffness across the fibres, in the plane of the ply (direction 2)", above=0),
        Field("own_G12", "Own material: G12 (MPa)", "number", "in-plane shear stiffness (shear modulus in the 1-2 plane)", above=0),
        Field("own_nu12", "Own material: nu12", "number", "Poisson's ratio: how much the ply narrows across the fibres when stretched along them, "
              "e.g. 0.3; no unit"),
        Field("own_F1t", "Own material: F1t (MPa)", "number", "strength along the fibres in tension. Give all five strengths, or none: without them "
              "we predict no failure", above=0),
        Field("own_F1c", "Own material: F1c (MPa)", "number", "strength along the fibres in compression, as a positive number", above=0),
        Field("own_F2t", "Own material: F2t (MPa)", "number", "strength across the fibres in tension", above=0),
        Field("own_F2c", "Own material: F2c (MPa)", "number", "strength across the fibres in compression, as a positive number", above=0),
        Field("own_F6", "Own material: F6 (MPa)", "number", "in-plane shear strength", above=0),
        Field("own_source", "Own material: source", "text", "where these numbers come from: the supplier's datasheet and its date, or a test report. "
              "They stay with this coupon and never go into our library"),
        Field("G13", "G13 (MPa)", "number", "out-of-plane shear stiffness in the plane of the fibres and the thickness, as in your Abaqus material "
              "(Lamina); required for plies. No measured value? For a tape use G13 = G12 and say so in the notes; see Definitions, Material", above=0),
        Field("G23", "G23 (MPa)", "number", "out-of-plane shear stiffness across the fibres and the thickness, as in your Abaqus material (Lamina). "
              "Required for plies. No measured value? For a tape use G23 = E2 / 3 and say so in the notes; see Definitions, Material", above=0),
    )),
    ("Failure criterion: which first-ply failure criterion we report", (
        Field("criteria", "Failure criterion", "list", "all: every criterion the material allows (maximum stress and Tsai-Hill, and Tsai-Wu when "
              "f12* is given below); or one of them; or none. A criterion needs the material's strengths; see Definitions, First-ply failure",
              default="all", words=CRITERION_WORDS),
        Field("f12_star", "Tsai-Wu interaction f12*", "number", "the normalised interaction term of the Tsai-Wu criterion, a number between -1 and 1, "
              "neither included; required for Tsai-Wu; leave it blank otherwise, and Tsai-Wu is not reported"),
    )),
    ("Loading: the bottom grip is held, the top grip moves; in bending, the supports hold and the nose moves", (
        Field("control", "Loading type", "list", "displacement: the top grip moves by the value, a length; force: a total force pulls or pushes "
              "the top grip. In bending, displacement: the loading nose travels down by the value; force: the nose pushes down with the value in "
              "all, spread evenly across the width", required=True, words=CONTROLS),
        Field("value", "Value (mm or N)", "number", "the amount as a positive number, e.g. 1 mm or 10000 N; for compression we push, for the other "
              "tests we pull; in bending the nose pushes down by this travel or with this force", required=True, above=0),
    )),
    ("Mesh: an element size, or your Abaqus mesh", (
        Field("element_size", "Element size (mm)", "number", "the size of the small pieces (elements) the coupon is divided into for the calculation, "
              "e.g. 2. Smaller is finer: more detail near the grips and a hole, but slower. We put a row of nodes exactly on each tab line",
              default=ELEMENT_SIZE_DEFAULT, above=0),
        Field("mesh_nx", "Your Abaqus mesh: elements across the width", "whole", "only if you already meshed this coupon in Abaqus: the number of "
              "elements across the width. Give this and the next two instead of an element size, and our mesh matches yours node for node", at_least=1),
        Field("mesh_partitions", "Your Abaqus mesh: partition lines (mm)", "text", "where your partition lines cross the length, measured from the "
              "bottom end, comma-separated, e.g. 56, 110, 140, 194"),
        Field("mesh_seeds", "Your Abaqus mesh: rows per segment", "text", "how many rows of elements lie in each segment between those lines, from the "
              "bottom, so one more number than there are lines, e.g. 28, 27, 10, 27, 28"),
    )),
    ("Grips (ignored for bending, which rests on supports)", (
        Field("grips", "Grip kind", "list", "coupling: the gripped nodes at each end are tied to one reference point, held at the bottom and moved at "
              "the top, as in your Abaqus models; nodal: the gripped nodes themselves are held or moved", default="coupling", words=GRIPS),
        Field("region", "Grip region", "list", "tabs: every node on the tab is held; line: only the row of nodes at each end (use it when Tab length "
              "is 0)", default="tabs", words=REGIONS),
    )),
    ("Names in your Abaqus model (optional: give them and our Abaqus file uses them)", (
        Field("name_part", "Abaqus name: part", "text", "the part's name; leave all five blank and we use ours"),
        Field("name_instance", "Abaqus name: instance", "text", "the instance's name in the assembly, e.g. Coupon-1"),
        Field("name_material", "Abaqus name: material", "text", "the material's name under Property, Material"),
        Field("name_layup", "Abaqus name: layup", "text", "the composite layup's name"),
        Field("name_section", "Abaqus name: section set", "text", "the set the layup is assigned to"),
    )),
)
FIELDS: dict[str, Field] = {f.key: f for _, fields in BLOCKS for f in fields}
KEY_OF_LABEL: dict[str, str] = {f.label_in(units): f.key for units in UNIT_SYSTEMS for f in FIELDS.values()}  # a label in any system names its row
assert all(f.label != f.label_in("in-psi") for f in FIELDS.values() if f.unit), "a row with a unit carries it in its label"
OWN_KEYS = ("own_name", "own_E1", "own_E2", "own_G12", "own_nu12", "own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6", "own_source")
STRENGTH_KEYS = ("own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6")
NAME_KEYS = {"name_part": "part", "name_instance": "instance", "name_material": "material", "name_layup": "layup", "name_section": "section_set"}

# Which rows of the form a spec rule concerns, when `parse_spec` refuses the rendered spec.
ROWS_OF_KEY = {
    "geometry.length": "length", "geometry.width": "width", "geometry.tab_length": "tab_length", "geometry.hole_diameter": "hole_diameter",
    "geometry.span": "span", "geometry.overhang": "overhang", "geometry.load_span": "load_span",
    "mesh.hole": "hole_circumferential", "mesh.element_size": "element_size", "mesh.nx": "mesh_nx", "mesh.y_partitions": "mesh_partitions",
    "mesh.y_seeds": "mesh_seeds", "mesh.ny": "element_size", "mesh.mesher": "test", "layup.angles": "ply_1", "layup.ply_thickness": "ply_thickness",
    "material.library": "library", "material.E1": "own_E1", "material.E2": "own_E2", "material.G12": "own_G12", "material.nu12": "own_nu12",
    "material.F1t": "own_F1t", "material.F1c": "own_F1c", "material.F2t": "own_F2t", "material.F2c": "own_F2c", "material.F6": "own_F6",
    "material.transverse": "G13", "grips.region": "region", "grips.kind": "grips", "loading.value": "value", "loading.control": "control",
    "names.part": "name_part", "names.instance": "name_instance", "names.material": "name_material", "names.layup": "name_layup",
    "names.section_set": "name_section", "coupon.designation": "material_code", "output.fpf_criteria": "criteria", "material.f12_star": "f12_star",
    "coupon.standard": "standard", "test_method.id": "standard", "test_method.variant": "specimen", "test_method": "standard",
    "tabs.thickness": "tab_thickness", "tabs.bevel": "tab_bevel", "tabs.material": "tab_material", "tabs": "tab_thickness",
    "strain.device": "strain_device", "strain.gauge_length": "strain_length", "strain": "strain_device",
    "geometry.dogbone": "narrow_width", "geometry.dogbone.narrow_width": "narrow_width", "geometry.dogbone.narrow_length": "narrow_length",
    "geometry.dogbone.radius": "radius", "geometry.dogbone.outer_radius": "outer_radius",
    "geometry.thickness": "thickness", "material.E": "own_E", "material.nu": "own_nu", "layup": "material_kind",
}

HOW_TO = (
    "What this form is for. You describe one coupon test; from it we build the model in our engine, solve it, and send back a package: "
    "the document, our Abaqus deck of the same coupon, and the audit form on which you compare your Abaqus results with ours.",
    "Fill in the yellow cells only. Rows marked 'required' must be given; the others have a default or may stay blank. The Units row says which "
    "units every number is in: mm, MPa and N unless you pick another system (m-Pa, in-psi or in-ksi); the results come back in the same units, and "
    "our Abaqus and CalculiX decks are written in mm, MPa and N whatever you pick. "
    "Every row says what it means beside it; the sheet Definitions explains each term with an example.",
    "Directions: the coupon lies with its length along y, the direction it is pulled or pushed, and its width along x. Ply angles are measured "
    "from the coupon's length, the direction it is pulled, as ASTM D3039 counts them: 0 = fibres along the pull, 90 = fibres across the width. "
    "Our Abaqus deck carries this as a layup orientation whose direction 1 is global y, so its layer lines show the angles as you wrote them.",
    "Layup: one ply per row, bottom ply first, angles in degrees. With Symmetric = yes, the plies you list are the lower half and are mirrored.",
    "Material: either pick one from the sheet Library materials, or give your own constants with their source. Not both. G13 and G23 are needed "
    "in both cases, for the shell section of the Abaqus model; take them from your Abaqus material, or estimate them as the sheet Definitions "
    "says and write in the notes that they are estimates. If the library material has no strength in a column, we predict no failure; if it has "
    "no ply thickness, give one. A plastic, or any material alike in every direction, is Material kind = isotropic: give its thickness, E and nu, "
    "and its name and source on the Own material rows, and leave the plies, the ply material, G13 and G23 blank.",
    "Failure criterion: all reports every criterion the material's strengths allow, maximum stress and Tsai-Hill, and Tsai-Wu too when you give "
    "its interaction term f12*; or pick one criterion, or none.",
    "Mesh: give an element size and we divide the coupon so that a row of nodes sits on each tab line; or, when you already have an Abaqus model, "
    "give its mesh (elements across the width, the partition lines from the bottom, and the rows per segment) so that ours matches it node for node.",
    "Dog-bone: for a dumbbell specimen, such as ASTM D638's, give the narrow section's width and length and the fillet radius (and Type IV's outer "
    "radius); Width and Length are then the overall sizes at the ends. Unnotched tension only; leave the rows blank for a straight strip. "
    "Open hole: the hole rows are read only for open-hole tension and for a plate with a hole. Bending: the span, overhang and loading span rows are read "
    "only for the two bending tests, which rest on two support lines instead of grips. Loading: give the amount; for compression we apply it as a push, "
    "and in bending the nose pushes down by it, a travel or a force. A plate lists its supports and loads over named regions instead; it is stated from the workspace.",
    "Where we read results: at the centre of the coupon and just past the bottom tab; on an open-hole coupon, beside and above the hole and halfway "
    "to the tab. You do not enter these points: we place them from the geometry.",
    "Standard: pick the test standard the specimen follows from the list, or none for your own design. With a standard picked we check the "
    "coupon against each of its clauses a model can meet, list every deviation with its clause, and list the clauses of the procedure (specimens, "
    "conditioning, speed, alignment, failure mode) as the laboratory's. ASTM D3039 also needs the strain measurement; ASTM C1869 needs its "
    "specimen, A, B or other; ASTM D638 needs its type, I to V. A deviation never stops the run, and we never say a model conforms to a test standard.",
    "Names: if you give the names of your Abaqus part, instance, material, layup and section set, our deck opens in Abaqus/CAE with them.",
    "Send the file back as it is. If something is missing or inconsistent, we send it back with every problem named.",
)

# The sheet Definitions: per group, (term, what it means, an example or a tip). Plain words; the questions an engineer asks first.
GLOSSARY: tuple[tuple[str, tuple[tuple[str, str, str], ...]], ...] = (
    ("The coupon and its directions", (
        ("Coupon", "A test specimen: a flat strip of the laminate, held at both ends by grips and pulled or pushed along its length.",
         "A 250 x 25 mm strip with 56 mm tabs."),
        ("x and y", "Lay the coupon flat with its length running up the page. x runs across the width from the left edge (x = 0); y runs along "
         "the length from the bottom end (y = 0). The coupon is pulled or pushed along y.",
         "The centre of a 250 x 25 mm coupon is at x = 12.5, y = 125."),
        ("Tab, tab line", "A tab is the end region a grip holds. The tab line is where the tab ends and the free part of the coupon begins.",
         "With 56 mm tabs on a 250 mm coupon the tab lines are at y = 56 and y = 194."),
        ("Gauge section", "The free part between the tabs, where the coupon should fail and where results are read.", ""),
        ("Dog-bone", "A coupon narrower in its middle than at its ends: a straight narrow section joined to the wide ends by fillets, so that "
         "it fails in the narrow section and not in the grips. The plastics tensile test, ASTM D638, uses it.",
         "ASTM D638 Type I: 13 mm wide over 57 mm, a 76 mm fillet, 19 mm wide at the ends."),
    )),
    ("Tests", (
        ("Unnotched tension", "A plain strip pulled along its length. It gives the laminate's tensile stiffness and strength.",
         "ASTM D3039/D3039M for composites, and ASTM D638 for plastics on a dog-bone, both in our Standard list."),
        ("Unnotched compression", "A plain strip pushed along its length. It gives the compressive stiffness and strength. Our model is flat and "
         "in-plane, so it does not buckle.", "ASTM D6641 (not in our Standard list yet)."),
        ("Open-hole tension", "A strip with a hole drilled through its centre, pulled. The hole concentrates the stress at its edge.",
         "ASTM D5766 for polymer composites (not in our Standard list yet); ASTM C1869 for ceramic composites, in our list, whose Specimen A is "
         "a 6 mm hole in a 36 mm wide strip (Table 1)."),
        ("In-plane shear", "A strip made of +45 and -45 plies only, pulled. The plies are loaded in shear, which gives the shear stiffness and "
         "strength.", "ASTM D3518 (not in our Standard list yet). Every ply +45 or -45, as many of each."),
        ("Plate", "A flat laminate held and loaded on regions you name: an edge, a tab, the ring of a hole, the whole face, or a box you draw on it. "
         "Each support says which directions it holds (and a travel, if it moves); each load is a force along a direction spread over its region, or a "
         "pressure on an area. Stated from the workspace, which draws the regions; the Excel form has no rows for them.",
         "A square plate simply supported on its four edges under a pressure."),
        ("Three-point bending", "A strip resting on two support lines, pushed down at midspan by a loading nose that moves by the value you give, or "
         "pushes with it as a force. It "
         "gives the flexural stiffness and strength; the outer plies carry most of the stress, the bottom ones in tension.",
         "ASTM D7264 procedure A (not in our Standard list yet)."),
        ("Four-point bending", "A strip on two support lines, pushed down by two loading noses centred on the span. Between the noses the moment "
         "is constant, so the failure is not under a nose.", "ASTM D7264 procedure B (not in our Standard list yet)."),
        ("Support span, overhang, loading span", "The span is the distance between the support lines; the overhang is what reaches past each "
         "support (Length = span + 2 overhang); the loading span is the distance between the two noses of four-point bending.",
         "Span 48, overhang 6: a 60 mm coupon."),
    )),
    ("Test standards", (
        ("Standard", "The test method the specimen follows, picked from the list on the Standard row, or none for your own design. With a "
         "standard picked we check the coupon against each of its clauses a model can meet and say which are met. We hold the standard's "
         "values with their clause numbers, in our words; read the clauses in your own copy.", "ASTM D3039/D3039M-17 for unnotched tension."),
        ("Specimen", "A size the standard names. ASTM C1869 names Specimen A, a 6 mm hole in a 36 mm wide strip (Table 1), and Specimen B, a "
         "3 mm hole in a 10 mm wide strip (Table 2); other is a size of its Annex A1, reported as a variation (section 9.2.6).", "A."),
        ("Deviation", "A requirement of the standard the coupon does not meet. The coupon still runs; the checklist and the document state the "
         "deviation with its clause. We never say a model conforms: the procedure (specimens, conditioning, speed, alignment, failure mode) is "
         "the laboratory's.", "D3039 Table 1: a 150 mm coupon that needs at least 187 mm."),
        ("Recommendation", "A size or value the standard suggests without requiring it, such as the sizes ASTM D3039 suggests for each class of "
         "laminate in its Table 2. A recommendation not followed is noted, not counted as a deviation.", ""),
        ("Strain measurement", "How the test reads strain along the coupon: an extensometer, by its gauge length, or a bonded strain gauge, by "
         "its active length. ASTM D3039 counts the gauge length in its minimum length (Table 1).", "An extensometer of 25 mm."),
        ("Tab thickness, bevel and material", "Bonded tabs: their thickness, the angle of their end (90 degrees is a square end), and what "
         "they are made of. We draw and report them; our model holds the gripped length rigidly and does not carry the tabs as material.",
         "1.5 mm glass/epoxy tabs with a 7 degree bevel."),
    )),
    ("Layup and plies", (
        ("Ply", "One layer of the laminate: fibres in resin, all at one angle.", ""),
        ("Ply angle", "The direction of a ply's fibres, in degrees, measured from the coupon's length, the direction it is pulled, positive "
         "counterclockwise when you look down on the coupon. 0 = fibres along the pull, 90 = fibres across the width, 45 and -45 diagonal. "
         "Our Abaqus deck sets the layup's direction 1 along global y, so its layer lines carry these angles as written.",
         "If your own Abaqus model counts its angles from x, across the width, in the global axes, subtract 90 from every angle: 90, -45, 45, 0 "
         "becomes 0, 45, -45, 90."),
        ("Bottom ply first", "List the plies from the bottom face up, in the order you would lay them on the tool.", ""),
        ("Symmetric", "The stack is mirrored about its middle. With Symmetric = yes, list only the lower half.",
         "0, 45, -45, 90 with yes is 8 plies: 0, 45, -45, 90, 90, -45, 45, 0."),
        ("Ply thickness", "The cured thickness of one ply.", "0.127 mm (0.005 in)."),
    )),
    ("Material", (
        ("Library material", "A material whose constants we hold with their source and page. Pick its id; the sheet Library materials lists each "
         "one with its constants, and the row on the form shows the one you picked.", "im7-8552: IM7/8552 carbon/epoxy tape, NCAMP."),
        ("Empty cell on the sheet Library materials", "The source does not give that value. With no strength we cannot predict when a ply fails, "
         "so we leave failure out; with no ply thickness, give one on the form.", ""),
        ("Own material", "Your own constants, with where they come from. They stay with this coupon and never go into our library.", ""),
        ("Isotropic material", "A material alike in every direction, such as a plastic or a metal sheet: it has no plies, and two constants "
         "state it, Young's modulus E and Poisson's ratio nu (the shear modulus is E / (2 (1 + nu))). Our deck writes it as Abaqus's isotropic "
         "Elastic and a homogeneous shell section of the thickness you give.", "A rigid plastic: E = 3000 MPa, nu = 0.35, 3.2 mm thick."),
        ("Directions 1, 2, 3", "The ply's own directions: 1 along the fibres, 2 across the fibres in the plane of the ply, 3 through the thickness.",
         ""),
        ("E1, E2", "Stiffness (Young's modulus) along the fibres (E1) and across them (E2).", "IM7/8552 in our library: E1 = 158,510 MPa, "
         "E2 = 8,963 MPa."),
        ("G12", "In-plane shear stiffness: how the ply resists shear in its own plane.", "IM7/8552: G12 = 4,688 MPa."),
        ("nu12", "Poisson's ratio: how much the ply narrows across the fibres when it is stretched along them. No unit.", "IM7/8552: 0.316."),
        ("Strengths F1t, F1c, F2t, F2c, F6", "The stress at which a ply fails: along the fibres in tension (F1t) and compression (F1c), across the "
         "fibres in tension (F2t) and compression (F2c), and in in-plane shear (F6). Compression as a positive number. Give all five or none.", ""),
        ("Failure criterion", "The rule that says when a ply has failed, from its stresses and strengths. Maximum stress: a ply fails when one "
         "stress reaches its strength. Tsai-Hill and Tsai-Wu: the stresses are combined, so no single one governs. All reports every criterion "
         "the material's strengths allow.", "all, our default; or one of maximum stress, tsai-hill, tsai-wu; or none."),
        ("f12*", "The interaction term of the Tsai-Wu criterion, normalised, between -1 and 1 (neither included). Tsai-Wu needs it; the other "
         "criteria do not.", "Leave it blank and Tsai-Wu is not reported."),
        ("G13, G23", "Out-of-plane shear stiffness: G13 in the plane that holds the fibres and the thickness, G23 across the fibres and the "
         "thickness. Abaqus needs them for the shell section (its Lamina material asks for them). Our own solver does not use them, so they do "
         "not change our results for a thin coupon pulled or pushed.",
         "No measured value: for a tape the usual estimate is G13 = G12 and G23 = E2 / 3 (the ply taken as the same in every direction across "
         "the fibres, with nu23 = 0.5; MIL-HDBK-17-3F, section 10.2.4.1). For a woven fabric there is no reliable estimate: ask the supplier. "
         "Either way, write in the notes which values are estimates."),
        ("Source", "Where your own constants come from.", "The supplier's datasheet and its date, or a test report and its number."),
    )),
    ("Loading and grips", (
        ("Displacement", "The top grip moves by a set distance; the bottom grip is held. We report the force it takes.", "1 mm."),
        ("Force", "A set total force pulls or pushes the top grip; the bottom grip is held. We report how far it moves.", "10000 N."),
        ("Coupling grip", "The gripped nodes at each end are tied to one reference point, which moves like a rigid grip: held at the bottom, moved "
         "at the top. This is how your Abaqus models grip the coupon.", ""),
        ("Nodal grip", "The gripped nodes are held or moved directly, without a reference point.", ""),
        ("Grip region", "tabs: every node on the tab is held. line: only the row of nodes at each end.", "Use line when Tab length is 0."),
    )),
    ("Mesh", (
        ("Mesh, element, node", "For the calculation the coupon is divided into small four-sided pieces called elements; their corners are the "
         "nodes. The stress is worked out in every element. The whole set of elements is the mesh.",
         "A 250 x 25 mm coupon with 2.5 mm elements has 10 across and 100 along: 1,000 elements."),
        ("Element size", "About how long an element's side is. We divide the width, and each part of the length, into whole numbers of elements "
         "of about this size, with a row of nodes exactly on each tab line.", "2 mm, our default; 1 mm for a finer check."),
        ("Finer mesh", "Smaller elements. They show more detail where the stress changes quickly (at the end of a tab, around a hole) and take "
         "longer to solve. In the middle of a plain coupon the stress is the same everywhere, so a finer mesh changes nothing there.", ""),
        ("Your Abaqus mesh", "If you have meshed this coupon in Abaqus, give its seeds instead of an element size: elements across the width, the "
         "partition lines from the bottom, and the rows in each segment. Our mesh is then the same as yours node for node, and the results can "
         "be compared element by element.", "10 across; lines at 56, 110, 140, 194; rows 28, 27, 10, 27, 28."),
        ("Mesh around a hole", "Nodes around the hole: points on the hole's edge. Element rings: rings of elements around the hole. Ring ratio: how "
         "far the ringed region reaches, in hole radii. Ring growth: how much thicker each ring is than the one inside it.",
         "Our defaults: 32 nodes, 6 rings, ratio 2, growth 1.2."),
    )),
    ("What we send back", (
        ("Reaction force", "The force the grip needs to make the movement you gave.", ""),
        ("First-ply failure", "The load at which the first ply anywhere in the coupon reaches its strength, by the criterion you chose on the "
         "Failure criterion row; given as a fraction of your load, with the place and the ply.", "0.93: the first ply fails at 93% of a 1 mm pull."),
        ("Where we read results", "At the centre of the coupon and just past the bottom tab; on an open-hole coupon, beside and above the hole and "
         "halfway to the tab. We place these points from the geometry; you do not enter them.", ""),
        ("Coupon name", "Material code, test code and layup code. Test codes: UNT unnotched tension, UNC unnotched compression, OHT open-hole "
         "tension, IPS in-plane shear.", "X840PW-UNT-L1: X840 plain weave, unnotched tension, layup 1."),
    )),
)


# --------------------------------------------------------------------------------------------- the library sheet

LIBRARY_COLUMNS = ("Id", "Name", "Dataset", "E1 (MPa)", "E2 (MPa)", "G12 (MPa)", "nu12", "F1t (MPa)", "F1c (MPa)", "F2t (MPa)", "F2c (MPa)",
                   "F6 (MPa)", "Ply thickness (mm)", "Source", "Rights")


def library_records() -> list[LibraryMaterial]:
    """Every library material the form may offer: those whose primary dataset gives the elastic constants, by id."""
    ids = sorted({d["material_id"] for d in list_datasets() if d["primary"] and d["elastic_inputs"]})
    records = []
    for material_id in ids:
        try:
            records.append(library_material(material_id))
        except ValueError:  # a record the engine cannot resolve to one value per constant (a ranged thickness): a spec could not use it either
            continue
    return records


def library_row(lib: LibraryMaterial) -> tuple:
    mpa = lambda pa: None if pa is None else pa / 1e6  # noqa: E731
    s = lib.lamina.strengths
    return (lib.material_id, lib.name, lib.dataset_id, mpa(lib.lamina.E1), mpa(lib.lamina.E2), mpa(lib.lamina.G12), lib.lamina.nu12,
            *(mpa(getattr(s, role)) if s is not None else None for role in ("F1t", "F1c", "F2t", "F2c", "F6")),
            None if lib.ply_thickness_m is None else lib.ply_thickness_m * 1e3, lib.citation, lib.rights)


# --------------------------------------------------------------------------------------------- the blank form

def write_blank_form(path: Path | str) -> Path:
    """The coupon input form, blank: the input sheet, the instructions, the library materials and the hidden record."""
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter

    path = Path(path)
    records = library_records()
    offer_all = enabled.all_tests()
    book = Workbook()
    book.properties.creator = "Anisotropy"
    book.properties.title = "Coupon input form"
    sheet = book.active
    sheet.title = INPUT
    sheet["A1"] = "Coupon input form"
    sheet["A1"].font = forms.font(14, bold=True)
    sheet.cell(2, 1, "The inputs our engine needs to build and solve your coupon. Fill in the yellow cells and send the file back.").font = forms.font(11, muted=True)
    widths = {1: 44, 2: 30, 3: 76}
    row = 4
    library_cell = None
    for title, fields in BLOCKS:
        for col in (1, 2, 3):
            forms.fill(sheet.cell(row, col), forms.BANNER_FILL)
        sheet.cell(row, 1, title).font = forms.font(11, bold=True)
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
        row += 1
        for f in fields:
            sheet.cell(row, 1, f.label).font = forms.font(bold=f.required)
            sheet.cell(row, 1).alignment = forms.wrap()  # the label beside the first line of its explanation
            cell = sheet.cell(row, 2, f.default)
            cell.alignment = forms.wrap()
            forms.open_cell(cell)
            if f.kind == "date":
                cell.number_format = "yyyy-mm-dd"
            help_text = ("required" + ("; " if f.help else "") if f.required else "") + (enabled.offered_help(f.key, f.help, offer_all) if f.key == "test" else f.help)
            sheet.cell(row, 3, help_text or None).font = forms.font(muted=True)
            sheet.cell(row, 3).alignment = forms.wrap()
            words = enabled.offered_words(f.key, f.words, offer_all)  # the tests the workspace offers until the first is validated (ADR-0089)
            if f.kind == "list" and words:
                forms.listing(sheet, words, [cell.coordinate])
            elif f.key == "library":
                library_cell = cell
            elif f.kind in ("number", "whole", "angle"):
                forms.number_rule(sheet, [cell.coordinate], whole=f.kind == "whole", at_least=f.at_least, above=f.above, label=f.label)
            row += 1
        row += 1
    last = row - 1
    if library_cell is not None and records:
        n = len(records) + 1
        ids = f"'{LIBRARY}'!$A$2:$A${n}"
        forms.listing(sheet, ids, [library_cell.coordinate])
        column = lambda letter: f"'{LIBRARY}'!${letter}$2:${letter}${n}"  # noqa: E731
        pick = lambda letter: f"INDEX({column(letter)},MATCH({library_cell.coordinate},{ids},0))"  # noqa: E731
        shown = (f'=IFERROR({pick("B")}&": E1 "&{pick("D")}&", E2 "&{pick("E")}&", G12 "&{pick("F")}&" MPa, nu12 "&{pick("G")}'
                 f'&IF({pick("M")}="","",", ply "&{pick("M")}&" mm"),"{LIBRARY_HELP}")')
        shown_cell = sheet.cell(library_cell.row, 3, shown)
        shown_cell.font = forms.font(muted=True)
        shown_cell.alignment = forms.wrap()
        sheet.row_dimensions[library_cell.row].height = 13.0 * forms.lines_of(LIBRARY_HELP, widths[3]) + 4  # fit_rows skips formulas
    for col, width in widths.items():
        sheet.column_dimensions[get_column_letter(col)].width = width
    forms.fit_rows(sheet, {3: widths[3]}, 4, last)
    sheet.freeze_panes = "A4"
    forms.protect(sheet)
    forms.printable(sheet, landscape=False)

    sheet = book.create_sheet(HOWTO)
    sheet["A1"] = HOWTO
    sheet["A1"].font = forms.font(14, bold=True)
    row = 3
    for text in HOW_TO:
        forms.paragraph(sheet, row, text, 2, 120)
        row += 1
    sheet.column_dimensions["A"].width = 40
    sheet.column_dimensions["B"].width = 80
    forms.protect(sheet)
    forms.printable(sheet, landscape=False)

    write_definitions(book.create_sheet(DEFINITIONS))

    sheet = book.create_sheet(LIBRARY)
    sheet.append(list(LIBRARY_COLUMNS))
    for cell in sheet[1]:
        cell.font = forms.font(bold=True)
        forms.fill(cell, forms.HEADER_FILL)
        cell.alignment = forms.wrap()
    sheet.row_dimensions[1].height = 30
    for lib in records:
        sheet.append(list(library_row(lib)))
    for j, width in enumerate((16, 28, 34, 10, 10, 10, 8, 10, 10, 10, 10, 10, 12, 60, 18), start=1):
        sheet.column_dimensions[get_column_letter(j)].width = width
    for cells in sheet.iter_rows(min_row=2, min_col=4, max_col=13):
        for cell in cells:
            if isinstance(cell.value, float):
                cell.number_format = "0.000" if cell.column in (7, 13) else "0"
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(LIBRARY_COLUMNS))}{len(records) + 1}"
    forms.protect(sheet)
    forms.printable(sheet, landscape=True, title_rows="1:1")

    sheet = book.create_sheet(RECORD)
    for r, (label, value) in enumerate((("Form version", FORM_VERSION), ("Made on", date.today().isoformat()),
                                        ("Engine", f"anisotropy-fea {__version__}"), ("Library materials listed", len(records))), start=1):
        sheet.cell(r, 1, label).font = forms.font(bold=True)
        sheet.cell(r, 2, value)
    sheet.column_dimensions["A"].width = 26
    sheet.column_dimensions["B"].width = 40
    forms.protect(sheet)
    sheet.sheet_state = "hidden"

    forms.one_font(book)
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
    return path


def write_definitions(sheet) -> None:
    """The sheet Definitions: a banner per group of GLOSSARY, then one row per term with what it means and an example."""
    from openpyxl.utils import get_column_letter

    widths = {1: 30, 2: 74, 3: 56}
    sheet["A1"] = DEFINITIONS
    sheet["A1"].font = forms.font(14, bold=True)
    sheet.cell(2, 1, "What each term on the form means, with an example. The row on the sheet Coupon says the same in short.").font = forms.font(11, muted=True)
    for col, heading in enumerate(("Term", "What it means", "Example or tip"), start=1):
        cell = sheet.cell(4, col, heading)
        cell.font = forms.font(bold=True)
        forms.fill(cell, forms.HEADER_FILL)
    row = 5
    for title, terms in GLOSSARY:
        for col in (1, 2, 3):
            forms.fill(sheet.cell(row, col), forms.BANNER_FILL)
        sheet.cell(row, 1, title).font = forms.font(11, bold=True)
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
        row += 1
        for term, meaning, example in terms:
            sheet.cell(row, 1, term).font = forms.font(bold=True)
            sheet.cell(row, 2, meaning)
            sheet.cell(row, 3, example or None).font = forms.font(muted=True)
            for col in (1, 2, 3):
                sheet.cell(row, col).alignment = forms.wrap()
            row += 1
    for col, width in widths.items():
        sheet.column_dimensions[get_column_letter(col)].width = width
    forms.fit_rows(sheet, widths, 5, row - 1)
    sheet.freeze_panes = "A5"
    forms.protect(sheet)
    forms.printable(sheet, landscape=True, title_rows="4:4")


def fill_form(blank: Path | str, values: dict[str, Any], out: Path | str) -> Path:
    """A blank form filled in by field key (an `angles` list spreads over the ply rows): for tests and demonstrations."""
    from openpyxl import load_workbook

    values = dict(values)
    for i, angle in enumerate(values.pop("angles", []), start=1):
        values[f"ply_{i}"] = angle
    book = load_workbook(blank)
    sheet = book[INPUT]
    rows = {KEY_OF_LABEL[forms.text_of(sheet.cell(r, 1).value)]: r for r in range(1, sheet.max_row + 1)
            if forms.text_of(sheet.cell(r, 1).value) in KEY_OF_LABEL}
    for key, value in values.items():
        if key not in rows:
            raise KeyError(f"the form has no row for {key!r}")
        sheet.cell(rows[key], 2).value = value
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    book.save(out)
    return out


# --------------------------------------------------------------------------------------------- a filled-in form

@dataclass(frozen=True)
class FormInput:
    """A filled-in form as read: the cell of every known row by field key, as typed; and, from a values file, a plate's lists (ADR-0054)."""

    path: Path
    version: str
    cells: dict[str, Any]
    lists: dict[str, list] = field(default_factory=dict)  # supports, loads, regions of a plate, as sent
    followed: bool = False  # the Analysis step's switch: the shape followed as the load rises (ADR-0142)
    built: tuple = ()  # the rows the tension screen's input left to us, each with its value and reason (ADR-0090)

    @property
    def units(self) -> str:
        """The unit system the Units row states; the form's own when the row is blank. A word that is no system is refused by `check_form`."""
        value = forms.text_of(self.cells.get("units")).lower()
        return next((name for name in UNIT_SYSTEMS if name.lower() == value), UNITS)

    def label(self, key: str) -> str:
        """A row's label with its unit in the stated system: what a refusal names."""
        return FIELDS[key].label_in(self.units)


def version_tuple(version: str) -> tuple[int, ...]:
    """A form version as numbers, "0.8" as (0, 8), so that versions compare; a version that is not numbers sorts first."""
    try:
        return tuple(int(part) for part in version.split("."))
    except ValueError:
        return ()


def read_form(path: Path | str) -> FormInput:
    """The cells of a filled-in form, by field key; refused when the file is not a coupon input form."""
    from openpyxl import load_workbook

    path = Path(path)
    try:
        book = load_workbook(path, data_only=True)
    except Exception as exc:  # openpyxl raises several kinds for a file that is not a workbook
        raise IntakeError(f"{path.name}: not a coupon input form ({exc})") from None
    if RECORD not in book.sheetnames or INPUT not in book.sheetnames:
        raise IntakeError(f"{path.name}: not a coupon input form (no {INPUT} and {RECORD} sheets)")
    version = forms.labelled(book[RECORD]).get("Form version", "")
    if not version:
        raise IntakeError(f"{path.name}: not a coupon input form (no form version on its record)")
    sheet = book[INPUT]
    cells: dict[str, Any] = {}
    for r in range(1, sheet.max_row + 1):
        key = KEY_OF_LABEL.get(forms.text_of(sheet.cell(r, 1).value))
        if key is not None:
            value = sheet.cell(r, 2).value
            cells[key] = None if isinstance(value, str) and not value.strip() else value
    added = {key for since, keys in ROWS_ADDED.items() if version_tuple(str(version)) < version_tuple(since) for key in keys}
    missing = [FIELDS[key].label for key in FIELDS if key not in cells and key not in added]
    if len(missing) > len(FIELDS) // 2:
        raise IntakeError(f"{path.name}: not a coupon input form (its rows are not ours)")
    if missing:
        raise IntakeError(f"{path.name}: rows missing from the form: {', '.join(missing)}")
    return FormInput(path, version, cells)


def read_values(path: Path | str) -> FormInput:
    """The form's rows read from a values file: one JSON object whose keys are the rows' field keys, as the workspace sends them.

    `form_version` is required and must be the current form's; `angles` may stand in for the ply rows; a mesh row may hold a list
    where the form holds comma-separated text; a yes-or-no row may hold a boolean; an absent key is a blank cell; an unknown key is
    refused by name (ADR-0003).
    """
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise IntakeError(f"{path.name}: not a values file ({exc})") from None
    if not isinstance(data, dict):
        raise IntakeError(f"{path.name}: a values file is one JSON object of the form's rows by field key")
    data = dict(data)
    if str(data.get("test", "")).strip().lower() == TOW_TEST:
        raise IntakeError(f"{path.name}: Test: {TOW_TEST} is no coupon; its record is calculated by `studio_tool.py tow` (POST /v1/tow-tests, "
                          "ADR-0074), not checked as a coupon")
    version = data.pop("form_version", None)
    if version is None:
        raise IntakeError(f"{path.name}: form_version is required; the current form is {FORM_VERSION}")
    if str(version) not in READ_VERSIONS:
        raise IntakeError(f"{path.name}: form_version {version!r} is not one this tool reads ({', '.join(READ_VERSIONS)}); the current form is "
                          f"{FORM_VERSION} and the rows follow its definition")
    built: tuple = ()
    followed = data.pop(FOLLOWED_KEY, None)
    if isinstance(followed, str) and followed.strip().lower() in YES_NO:
        followed = followed.strip().lower() == "yes"
    if followed is not None and not isinstance(followed, bool):
        raise IntakeError(f"{path.name}: {FOLLOWED_KEY} is true or false (the Analysis step's switch), not {followed!r}")
    screen = data.pop("input", None)
    if screen is not None:  # the tension screen sends the material and the layup; the rest is chosen, each choice stated (ADR-0090)
        if screen == tension_input.PLATE_INPUT:  # a plate set up on the model tree: its size, supports and loads are the engineer's (ADR-0089 amendment 8)
            data, built = tension_input.complete_plate(data, followed=bool(followed))
        elif screen != tension_input.INPUT:
            raise IntakeError(f"{path.name}: input {screen!r} is not one this tool reads; the tension screen sends {tension_input.INPUT!r} "
                              f"and a plate on the model tree {tension_input.PLATE_INPUT!r}")
        else:
            data, built = tension_input.complete_tension(data)
    lists: dict[str, list] = {}
    for name in PLATE_LISTS:
        if name in data:
            value = data.pop(name)
            if not isinstance(value, list) or not all(isinstance(entry, dict) for entry in value):
                raise IntakeError(f"{path.name}: {name} must be a list of objects (a plate's {name}, each with its rows)")
            lists[name] = value
    angles = data.pop("angles", None)
    if angles is not None:
        if not isinstance(angles, list):
            raise IntakeError(f"{path.name}: angles must be a list of ply angles, bottom ply first")
        if len(angles) > PLIES:
            raise IntakeError(f"{path.name}: angles lists {len(angles)} plies; the form holds {PLIES} ply rows")
        if any(f"ply_{i}" in data for i in range(1, PLIES + 1)):
            raise IntakeError(f"{path.name}: give angles or the ply rows (ply_1, ply_2, ...), not both")
        for i, angle in enumerate(angles, start=1):
            data[f"ply_{i}"] = angle
    unknown = sorted(key for key in data if key not in FIELDS)
    if unknown:
        raise IntakeError(f"{path.name}: unknown keys {', '.join(unknown)}; the keys are the form's field keys")
    cells: dict[str, Any] = {}
    for key, f in FIELDS.items():
        value = data.get(key)
        if isinstance(value, list):
            value = ", ".join(str(v) for v in value)
        elif isinstance(value, bool) and f.words == YES_NO:
            value = "yes" if value else "no"
        elif isinstance(value, dict):
            raise IntakeError(f"{path.name}: {key} holds an object; a row holds one value")
        cells[key] = None if value is None or (isinstance(value, str) and not value.strip()) else value
    return FormInput(path, str(version), cells, lists, built=built, followed=bool(followed))


def read_input(path: Path | str) -> FormInput:
    """A filled-in form (.xlsx) or a values file (.json), by its suffix."""
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        return read_form(path)
    if path.suffix.lower() == VALUES_SUFFIX:
        return read_values(path)
    raise IntakeError(f"{path.name}: a coupon arrives as a filled-in form (.xlsx) or a values file (.json)")


def values_of_spec(spec: CouponSpec) -> dict[str, Any]:
    """The form's rows, by field key, that `spec_data` would turn back into this spec: how the studio reopens a coupon to change it.

    Works on a spec as parsed (its own units) or loaded (SI). The rows the spec does not record (who filled it in, when, the notes)
    are blank. A spec the form cannot state, in other units or asking for a set of criteria the row does not offer, is refused.
    """
    if spec.units not in UNIT_SYSTEMS:
        raise IntakeError(f"the form states a coupon in one of {', '.join(UNIT_SYSTEMS)}; the spec is in {spec.units}")
    isotropic = spec.layup is None  # one isotropic material with no plies (ADR-0075)
    if not isotropic and not (spec.material.transverse.plane_stress and spec.material.transverse.transverse_isotropy):
        raise IntakeError("the form fixes plane_stress = true and transverse_isotropy = true for the out-of-plane constants; the spec states them otherwise")
    if spec.mesh.element_order != 1:
        raise IntakeError(f"the form fixes element_order = 1; the spec asks for order {spec.mesh.element_order}")
    f = unit_factors(spec.units) if spec.si else {kind: 1.0 for kind in unit_factors(spec.units)}
    L, S, F = f["length"], f["stress"], f["force"]
    back = lambda v, k: None if v is None else v / k  # noqa: E731
    g, m, mat, t = spec.geometry, spec.mesh, spec.material, spec.material.transverse
    values: dict[str, Any] = {"form_version": FORM_VERSION, "units": spec.units, "filled_by": None, "date": None, "notes": None,
                              "test": TEST_CODES[spec.kind][1]}
    if spec.coupon is not None:
        match = DESIGNATION.match(spec.coupon.designation)
        values.update(material_code=match["material"], layup_code=match["layup"], standard=spec.coupon.standard, size_from=spec.coupon.size_from,
                      team_model=spec.coupon.team_model, test_data=spec.coupon.test_data)
    if spec.test_method is not None:  # the standard as the list names it, and its specimen (ADR-0072)
        values.update(standard=PROFILES[spec.test_method.id].designation, specimen=spec.test_method.variant)
    if spec.tabs is not None:
        values.update(tab_thickness=back(spec.tabs.thickness, L), tab_bevel=spec.tabs.bevel, tab_material=spec.tabs.material)
    if spec.strain is not None:
        values.update(strain_device=spec.strain.device, strain_length=back(spec.strain.gauge_length, L))
    values.update(length=back(g.length, L), width=back(g.width, L), tab_length=back(g.tab_length, L) if g.tab_length is not None else None,
                  hole_diameter=back(g.hole_diameter, L), span=back(g.span, L), overhang=back(g.overhang, L), load_span=back(g.load_span, L))
    if m.hole is not None:
        values.update(hole_circumferential=m.hole.circumferential, hole_radial=m.hole.radial_layers, hole_ring=m.hole.ring_ratio, hole_growth=m.hole.growth)
    if g.dogbone is not None:
        values.update(narrow_width=back(g.dogbone.narrow_width, L), narrow_length=back(g.dogbone.narrow_length, L), radius=back(g.dogbone.radius, L),
                      outer_radius=back(g.dogbone.outer_radius, L))
    if isotropic:
        values.update(material_kind="isotropic", thickness=back(g.thickness, L), own_E=back(mat.E, S), own_nu=mat.nu, own_source=mat.source,
                      own_name=spec.names.material if spec.names is not None else None)
    else:
        values.update(angles=[int(a) if float(a).is_integer() else a for a in spec.layup.angles], symmetric="yes" if spec.layup.symmetric else "no",
                      ply_thickness=None if spec.layup.ply_thickness == "library"
                      else [back(t, L) for t in spec.layup.ply_thickness] if isinstance(spec.layup.ply_thickness, list)
                      else back(spec.layup.ply_thickness, L))
    if isotropic:
        pass
    elif mat.library is not None:
        values["library"] = mat.library
    else:
        values.update(own_name=spec.names.material if spec.names is not None else None, own_E1=back(mat.E1, S), own_E2=back(mat.E2, S),
                      own_G12=back(mat.G12, S), own_nu12=mat.nu12, own_F1t=back(mat.F1t, S), own_F1c=back(mat.F1c, S), own_F2t=back(mat.F2t, S),
                      own_F2c=back(mat.F2c, S), own_F6=back(mat.F6, S), own_source=mat.source)
    if not isotropic:
        values.update(G13=back(t.G13, S), G23=back(t.G23, S), f12_star=mat.f12_star)
    strengths = mat.library is not None and library_material(mat.library, mat.dataset).lamina.strengths is not None or mat.F1t is not None
    asked = list(spec.output.fpf_criteria)
    every = [*FPF_CRITERIA, *(["tsai_wu"] if mat.f12_star is not None else [])] if strengths else []
    if isotropic:
        values["criteria"] = "none"
    elif asked == every:
        values["criteria"] = "all"
    elif not asked:
        values["criteria"] = "none"
    elif len(asked) == 1:
        values["criteria"] = WORD_OF_CRITERION[asked[0]]
    else:
        raise IntakeError(f"the form's Failure criterion row offers all, one criterion or none; the spec asks for {', '.join(asked)}")
    if spec.loading is not None:
        values.update(control=spec.loading.control, value=abs(back(spec.loading.value, L if spec.loading.control == "displacement" else F)))
    if spec.kind in PLATE_KINDS:
        values.update(supports=[{"region": s.region, "dofs": list(s.dofs), "value": back(s.value, L if max(s.dofs) <= 3 else 1.0)} for s in spec.supports],
                      loads=[({"region": ld.region, "pressure": back(ld.pressure, S), **({"distribution": ld.distribution} if ld.distribution != "uniform" else {})}
                               if ld.pressure is not None
                              else {"region": ld.region, "dof": ld.dof, "total": back(ld.total, F)}) for ld in spec.loads],
                      regions=[{"name": r.name, "x0": back(r.x0, L), "x1": back(r.x1, L), "y0": back(r.y0, L), "y1": back(r.y1, L)} for r in spec.regions])
        if follows_shape(spec):
            values[FOLLOWED_KEY] = True
    if m.y_seeds is not None:
        values.update(mesh_nx=m.nx, mesh_partitions=[back(p, L) for p in m.y_partitions], mesh_seeds=list(m.y_seeds))
    elif m.element_size is not None:
        values["element_size"] = back(m.element_size, L)
    elif g.tab_length:  # nx and ny with tabs: the same mesh seeded by segment, the tab lines being node rows (validate_spec)
        tab_rows = round(m.ny * g.tab_length / g.length)
        values.update(mesh_nx=m.nx, mesh_partitions=[back(g.tab_length, L), back(g.length - g.tab_length, L)],
                      mesh_seeds=[tab_rows, m.ny - 2 * tab_rows, tab_rows])
    else:  # nx and ny without tabs: an element size that mesh_data rounds back to the same counts, or nothing the form can state
        size = g.length / m.ny
        if max(1, round(g.width / size)) != m.nx:
            raise IntakeError(f"the form states a mesh by element size or by seeds per segment; {m.nx} by {m.ny} elements on this coupon is neither")
        values["element_size"] = back(size, L)
    if spec.grips is not None:
        values.update(grips=spec.grips.kind, region=spec.grips.region)
    if spec.names is not None:
        names = spec.names.model_dump()
        given = {key: names[key] for key in ("part", "instance", "layup", "section_set") if names[key] != DEFAULT_NAMES[key]}
        if isotropic:
            given.pop("layup", None)  # no layup to name: the material's name is its own row
        if mat.library is not None and names["material"] != mat.library.upper():
            given["material"] = names["material"]
        for key, spec_key in NAME_KEYS.items():
            if spec_key in given:
                values[key] = given[spec_key]
    return {key: value for key, value in values.items() if value is not None or key in ("filled_by", "date", "notes")}


def spec_from_values(values: Values, designation: Designation, source_name: str) -> CouponSpec:
    """The spec the team's build would be, in SI, judged by `parse_spec`; nothing is written."""
    main, _ = build_specs(values, designation, source_name)
    return to_si(parse_spec(main, source_name))


@dataclass(frozen=True)
class Values:
    """What the form says, typed and checked: the inputs `spec_data` builds the spec from."""

    filled_by: str
    day: str
    notes: str
    kind: str
    material_code: str | None
    layup_code: str | None
    standard: str
    size_from: str
    team_model: str
    test_data: str
    length: float
    width: float
    tab_length: float
    hole_diameter: float | None
    hole: dict[str, float | int]
    angles: list[float]
    symmetric: bool
    ply_thickness: float | list[float] | None  # one for every ply, or one per listed ply when they differ (ADR-0046 amendment 10)
    library: str | None
    own: dict[str, Any] | None  # name, E1, E2, G12, nu12, strengths (dict or None), source
    G13: float
    G23: float
    control: str
    value: float  # an amount; the sign follows the test
    element_size: float | None
    mesh_nx: int | None
    partitions: list[float] | None
    seeds: list[int] | None
    grips: str
    region: str
    names: dict[str, str] | None
    criteria: tuple[str, ...] | None = None  # the criteria asked for by name; None = "all", every one the material allows
    f12_star: float | None = None
    span: float | None = None  # bending kinds: the distance between the support lines
    overhang: float | None = None  # bending kinds: what reaches past each support
    load_span: float | None = None  # four-point bending: the distance between the loading noses
    supports: list[dict] | None = None  # a plate's supports, loads and regions as the studio sent them (ADR-0054)
    loads: list[dict] | None = None
    regions: list[dict] | None = None
    units: str = UNITS  # the unit system every number above is in (ADR-0061)
    specimen: str | None = None  # the standard's specimen when it names more than one (ADR-0072)
    tab_thickness: float | None = None  # bonded tabs: drawn and reported, not modelled
    tab_bevel: float | None = None  # degrees
    tab_material: str | None = None
    strain_device: str | None = None  # "extensometer" or "strain gauge"
    strain_length: float | None = None
    isotropic: dict[str, Any] | None = None  # one isotropic material with no plies (ADR-0075): thickness, E, nu, name, source
    dogbone: dict[str, float] | None = None  # a dumbbell outline: narrow_width, narrow_length, radius, and outer_radius when given
    chosen: tuple[tuple[str, str], ...] = ()  # the rows the tension screen chose, each with why (ADR-0090): the spec's comments say so
    followed: bool = False  # a plate whose shape is followed as the load rises (ADR-0142)

    @property
    def test_code(self) -> str:
        return TEST_CODES[self.kind][0]

    @property
    def stacking(self) -> tuple[float, ...]:
        """The full stack, bottom first, that a layup code names; none for an isotropic material, which has no plies."""
        if self.isotropic is not None:
            return ()
        return tuple(float(a) for a in (self.angles + self.angles[::-1] if self.symmetric else self.angles))


# A row of thicknesses, one per ply row (ADR-0046 amendment 10): split at a semicolon, a slash or a comma followed by a space, so "0,127" stays one number
# written with a decimal comma, as a lone number on the row always has been read
THICKNESS_SPLIT = re.compile(r"\s*[;/]\s*|,\s+")


def ply_thicknesses(raw: Any, label: str, plies: int, problems: list[str]) -> float | list[float] | None:
    """The Ply thickness row: one number for every ply, or one per ply row when the plies differ, bottom first (ADR-0046 amendment 10). A list whose
    numbers are all equal is that one number. Each must be a finite number above zero, and a list must have one per ply row given."""
    if raw is None:
        return None
    text = forms.text_of(raw).strip() if isinstance(raw, str) else None
    parts = [p for p in THICKNESS_SPLIT.split(text) if p] if text is not None else [raw]
    values: list[float] = []
    for part in parts:
        try:
            value = float(str(part).replace(",", ".")) if isinstance(part, str) else float(part)
        except (TypeError, ValueError, OverflowError):
            problems.append(f"{label}: a number in mm is needed for each ply, not {forms.text_of(part)!r}")
            return None
        if not math.isfinite(value) or not value > 0:
            problems.append(f"{label}: a ply's thickness is a finite number greater than 0, not {forms.text_of(part)!r}")
            return None
        values.append(value)
    if len(values) == 1:
        return values[0]
    if plies and len(values) != plies:
        problems.append(f"{label}: {len(values)} thicknesses for {plies} ply rows; give one per ply row, bottom first, or one for every ply")
        return None
    return values[0] if all(v == values[0] for v in values) else values


def check_form(form: FormInput) -> Values:
    """The typed values of a filled-in form; refused with every problem named, each by its row."""
    cells, problems = form.cells, []

    def text(key: str) -> str:
        value = forms.text_of(cells.get(key))
        if not value and FIELDS[key].required:
            problems.append(f"{form.label(key)}: required")
        longest = max((len(word.encode("utf-8")) for word in value.split()), default=0)
        if key in FILE_TEXT and longest > WORD_BYTES:  # no file of the model can hold the word on one line, and none cuts a word
            problems.append(f"{form.label(key)}: one word of it takes {longest} bytes, and a line of a model file holds a word of at most {WORD_BYTES}; "
                            "shorten it or put a space in it")
        return value

    def number(key: str, whole: bool = False) -> float | int | None:
        value = cells.get(key)
        f, label = FIELDS[key], form.label(key)
        if value is None:
            if f.required:
                problems.append(f"{label}: required")
            return None
        try:
            number_ = float(str(value).replace(",", ".")) if isinstance(value, str) else float(value)
        except (TypeError, ValueError):
            problems.append(f"{label}: a number is needed, not {forms.text_of(value)!r}")
            return None
        except OverflowError:  # a whole number of hundreds of digits, which JSON may hold and a float may not
            problems.append(f"{label}: the number is too large")
            return None
        if not math.isfinite(number_):  # inf and nan are numbers to Python and to no model: said here, before a size is divided by one
            problems.append(f"{label}: a finite number is needed, not {number_:g}")
            return None
        if whole and number_ != int(number_):
            problems.append(f"{label}: a whole number is needed, not {number_:g}")
            return None
        if f.above is not None and not number_ > f.above:
            problems.append(f"{label}: must be greater than {f.above:g}, not {number_:g}")
        if f.at_least is not None and not number_ >= f.at_least:
            problems.append(f"{label}: must be at least {f.at_least:g}, not {number_:g}")
        return int(number_) if whole else number_

    def word(key: str) -> str:
        f, label = FIELDS[key], form.label(key)
        value = forms.text_of(cells.get(key)).lower()
        if not value:
            if f.required:
                problems.append(f"{label}: required; one of {', '.join(f.words)}")
            return f.default or ""
        known = next((w for w in f.words if w.lower() == value), None)  # the words are matched whatever the case they are typed in
        if known is None:
            problems.append(f"{label}: {forms.text_of(cells.get(key))!r} is not one of {', '.join(f.words)}")
        return known or value

    units = word("units")  # the unit system every number is in; `form.units` already names the labels in it
    lab = UNIT_LABEL[form.units]
    L = form.label

    def numbers(key: str, whole: bool = False) -> list | None:
        raw = forms.text_of(cells.get(key))
        if not raw:
            return None
        try:
            parts = [float(p.strip()) for p in raw.replace(";", ",").split(",") if p.strip()]
            if not all(math.isfinite(p) for p in parts) or whole and any(p != int(p) for p in parts):
                raise ValueError
            return [int(p) for p in parts] if whole else parts
        except ValueError:
            problems.append(f"{form.label(key)}: comma-separated {'whole ' if whole else ''}numbers are needed, not {raw!r}")
            return None

    filled_by, notes = text("filled_by"), text("notes")
    raw_day = cells.get("date")
    if isinstance(raw_day, (datetime, date)):
        day = forms.text_of(raw_day)
    else:
        day = forms.text_of(raw_day)
        if not day:
            problems.append("Date: required")
        else:
            try:
                day = date.fromisoformat(day).isoformat()
            except ValueError:
                problems.append(f"Date: {day!r} is not a date (write YYYY-MM-DD)")
    test_name = forms.text_of(cells.get("test"))
    kind = TESTS.get(test_name.lower() if test_name else "", "")
    offer_all = enabled.all_tests()  # one workflow first: the unnotched tension coupon only, unless the switch says all (ADR-0089)
    if test_name.lower() == TOW_TEST:
        problems.append(f"Test: {TOW_TEST} is stated and calculated from the studio's tow panels (ADR-0074); this form's rows describe a coupon"
                        if offer_all else f"Test: {TOW_TEST} is {enabled.NOT_AVAILABLE}")
    elif not kind:
        problems.append(f"Test: {test_name!r} is not one of {', '.join(TESTS)}" if test_name else f"Test: required; one of {', '.join(TESTS)}")
    elif not enabled.is_test_enabled(TEST_CODES[kind][1], offer_all):
        problems.append(f"Test: {TEST_CODES[kind][1]} is {enabled.NOT_AVAILABLE}")
    material_code = text("material_code").upper() or None
    if material_code and not MATERIAL_CODE.match(material_code):
        problems.append(f"Material code: {material_code!r} is not capital letters and digits starting with a letter")
    layup_code = text("layup_code").upper() or None
    if layup_code and not LAYUP_CODE.match(layup_code):
        problems.append(f"Layup code: {layup_code!r} is not L followed by a number, such as L1")
    standard, size_from = word("standard") or NO_STANDARD, text("size_from")  # "none" or a designation of the list (ADR-0072)
    profile = profile_of_word(standard)
    if profile is not None and not enabled.is_standard_enabled(profile.designation, offer_all):
        problems.append(f"{L('standard')}: {profile.designation} is {enabled.NOT_AVAILABLE}")
    if profile is not None and kind and kind not in profile.kinds:
        covers = ", ".join(test_word(k) for k in profile.kinds)
        problems.append(f"{L('standard')}: {profile.designation} covers {covers}, not {TEST_CODES[kind][1]}; pick none or the standard of this test")
    specimen = word("specimen") or None
    if profile is not None and profile.variant_words:
        if specimen is None:
            problems.append(f"{L('specimen')}: required for {profile.designation}; one of {', '.join(profile.variant_words)}")
        elif specimen not in profile.variant_words:
            problems.append(f"{L('specimen')}: {specimen!r} is not a specimen of {profile.designation}; one of {', '.join(profile.variant_words)}")
    elif specimen is not None:
        named = ", ".join(p.designation for p in PROFILES.values() if p.variant_words)
        problems.append(f"{L('specimen')}: belongs to a standard that names its specimens ({named}); leave it blank")
    team_model, test_data = text("team_model") or "not built yet", text("test_data") or "none"

    length, width, tab_length = number("length"), number("width"), number("tab_length")
    bending = kind in BENDING_KINDS
    plate = kind in PLATE_KINDS
    if tab_length is None and kind and not bending and not plate:
        problems.append(f"{L('tab_length')}: required for the pulled and pushed tests (0 for no tabs)")
    if bending and tab_length:
        problems.append(f"{L('tab_length')}: a bending coupon has supports, not tabs; leave it blank or 0")
    if not bending and tab_length and length is not None and length > 0 and 2 * tab_length >= length:  # before the spec: its mesh rule would name the partition rows
        problems.append(f"{L('length')} and {L('tab_length')}: the two tabs, {2 * tab_length:g} {lab['length']}, must be shorter than the length, "
                        f"{length:g} {lab['length']}, so that a gauge section is left between them (is the length the long side?)")
    span, overhang, load_span = number("span"), number("overhang"), number("load_span")
    if bending:
        if span is None:
            problems.append(f"{L('span')}: required for bending")
        overhang = 0.0 if overhang is None else overhang
        if span is not None and length is not None and abs(length - (span + 2 * overhang)) > 1e-9 * length:
            problems.append(f"{L('length')}: must equal the support span plus twice the overhang, {span + 2 * overhang:g}, not {length:g}")
        if kind == "four_point_bending":
            if load_span is None:
                problems.append(f"{L('load_span')}: required for four-point bending")
            elif span is not None and not load_span < span:
                problems.append(f"{L('load_span')}: must be smaller than the support span {span:g}, not {load_span:g}")
        elif load_span is not None:
            problems.append(f"{L('load_span')}: belongs to four-point bending only")
    elif kind and (span is not None or load_span is not None or overhang):  # the overhang row carries a default of 0 on every form
        problems.append("Support span, Overhang and Loading span: belong to the bending tests only")
    hole_diameter = number("hole_diameter")
    if kind == "open_hole_tension" and hole_diameter is None:
        problems.append(f"{L('hole_diameter')}: required for open-hole tension")
    supports = loads = regions = None
    if plate:
        supports, loads, regions = plate_lists(form, problems, tab_length, hole_diameter)
    elif any(form.lists.get(name) for name in PLATE_LISTS):
        problems.append("Supports, Loads and Regions: belong to a plate only")
    if form.followed and kind and not plate:
        problems.append(f"{FOLLOWED_LABEL}: {FOLLOWED_PLATE_ONLY}")
    hole = {"circumferential": number("hole_circumferential", whole=True), "radial_layers": number("hole_radial", whole=True),
            "ring_ratio": number("hole_ring"), "growth": number("hole_growth")}
    hole = {k: HOLE_DEFAULTS[k] if v is None else v for k, v in hole.items()}
    tab_thickness, tab_bevel, tab_material = number("tab_thickness"), number("tab_bevel"), text("tab_material") or None
    if tab_thickness is not None or tab_bevel is not None or tab_material is not None:
        if kind and (bending or plate):
            problems.append(f"{L('tab_thickness')} and the other tab rows: belong to the pulled and pushed tests; leave them blank")
        else:
            if tab_thickness is None or tab_bevel is None:
                problems.append(f"{L('tab_thickness')} and {L('tab_bevel')}: give both for bonded tabs, or leave the three tab rows blank")
            if not tab_length:
                problems.append(f"{L('tab_thickness')}: bonded tabs need a {L('tab_length')} above 0")
    if tab_material is not None and len(tab_material.encode("utf-8")) > NAME_LENGTH:  # in bytes, as a file counts it
        problems.append(f"{L('tab_material')}: at most {NAME_LENGTH} bytes (a letter outside the basic Latin letters takes 2 to 4), not "
                        f"{len(tab_material.encode('utf-8'))}")
    if tab_bevel is not None and tab_bevel > 90:
        problems.append(f"{L('tab_bevel')}: at most 90 (a square end), not {tab_bevel:g}")
    strain_device, strain_length = word("strain_device") or None, number("strain_length")
    if strain_device is not None or strain_length is not None:
        if kind and (bending or plate):
            problems.append(f"{L('strain_device')} and {L('strain_length')}: belong to the pulled and pushed tests; leave them blank")
        elif strain_device is None or strain_length is None:
            problems.append(f"{L('strain_device')} and {L('strain_length')}: give both, or neither")
    elif profile is not None and profile.requires_strain:
        problems.append(f"{L('strain_device')}: required for {profile.designation}, whose minimum length counts the gauge length (Table 1); "
                        f"one of {', '.join(STRAIN_DEVICES)}, with its length")

    dogbone_given = {key: number(key) for key in DOGBONE_KEYS}
    dogbone = None
    if any(cells.get(key) is not None for key in DOGBONE_KEYS):
        if not (offer_all or enabled.DOGBONE):
            problems.append(f"{L('narrow_width')} and the other dog-bone rows: a dog-bone is {enabled.NOT_OFFERED}, so leave them blank. {enabled.OFFERED}")
        if kind and kind != "unnotched_tension":
            problems.append(f"{L('narrow_width')} and the other dog-bone rows: belong to unnotched tension only; leave them blank")
        missing = [L(key) for key in ("narrow_width", "narrow_length", "radius") if cells.get(key) is None]
        if missing:
            problems.append(f"{', '.join(missing)}: required for a dog-bone (with {L('narrow_width')}, {L('narrow_length')} and {L('radius')} "
                            f"together; {L('outer_radius')} only for a reverse curve)")
        elif all(dogbone_given[key] is not None for key in ("narrow_width", "narrow_length", "radius")):
            dogbone = {key: value for key, value in dogbone_given.items() if value is not None}

    material_kind = word("material_kind") or "plies"
    if not enabled.is_material_kind_enabled(material_kind, offer_all):
        problems.append(f"{L('material_kind')}: one isotropic material is {enabled.NOT_AVAILABLE}")
    isotropic = None
    angles: list[float] = []
    if material_kind == "isotropic":
        given = [L(key) for key in (*(f"ply_{i}" for i in range(1, PLIES + 1)), "symmetric", "ply_thickness", *PLY_MATERIAL_KEYS)
                 if cells.get(key) is not None]
        if given:
            problems.append(f"{', '.join(given)}: belong to a material of plies; an isotropic material has none, so leave them blank")
        for key in ("thickness", "own_E", "own_nu", "own_name", "own_source"):
            if cells.get(key) is None:
                problems.append(f"{L(key)}: required for an isotropic material")
        isotropic = {"thickness": number("thickness"), "E": number("own_E"), "nu": number("own_nu"), "name": text("own_name"),
                     "source": text("own_source")}
        if isotropic["nu"] is not None and not -1.0 < isotropic["nu"] < 0.5:
            problems.append(f"{L('own_nu')}: Poisson's ratio of an isotropic material lies above -1 and below 0.5, not {isotropic['nu']:g}")
        if isotropic["name"] and not ABAQUS_NAME.match(isotropic["name"]):
            problems.append(f"Own material: name: {isotropic['name']!r} must start with a letter and hold only letters, digits, - and _")
        if kind and kind not in ("unnotched_tension", "compression", "open_hole_tension"):
            problems.append(f"{L('material_kind')}: an isotropic material is built for the pulled and pushed tests, not {TEST_CODES[kind][1]}")
    else:
        given = [L(key) for key in ISOTROPIC_KEYS if cells.get(key) is not None]
        if given:
            problems.append(f"{', '.join(given)}: belong to an isotropic material; pick Material kind = isotropic, or leave them blank")
    ended = False
    for i in range(1, PLIES + 1) if isotropic is None else ():  # an isotropic material reads no ply rows
        value = cells.get(f"ply_{i}")
        if value is None:
            ended = True
            continue
        if ended:
            problems.append(f"Ply {i}: a blank ply row above it; list the plies without gaps")
            continue
        try:
            angles.append(real(value))
        except TooLarge:  # said without its digits, which may be hundreds
            problems.append(f"Ply {i}: the number is too large")
        except (TypeError, ValueError):
            problems.append(f"Ply {i}: an angle in degrees is needed, not {forms.text_of(value)!r}")
    if not angles and isotropic is None:
        problems.append("Ply 1 (bottom): at least one ply is needed")
    if isotropic is None and not forms.text_of(cells.get("symmetric")):
        problems.append(f"{L('symmetric')}: required; one of {', '.join(YES_NO)}")
    symmetric = word("symmetric") == "yes"
    ply_thickness = ply_thicknesses(cells.get("ply_thickness"), L("ply_thickness"), len(angles), problems)
    if kind == "unnotched_tension" and isotropic is None and angles and forms.text_of(cells.get("symmetric")):
        every_ply = angles + angles[::-1] if symmetric else angles  # bottom first, as the spec expands it
        each = ply_thickness if isinstance(ply_thickness, list) else None  # plies that differ in thickness mirror theirs too (ADR-0046 amendment 10)
        every_thickness = None if each is None else each + each[::-1] if symmetric else each
        if not enabled.is_layup_enabled(every_ply, offer_all, every_thickness):  # one workflow first: a layup that only stretches (ADR-0089 amendment 4)
            problems.append(f"{L('symmetric')}: {enabled.UNSYMMETRIC}")

    library = forms.text_of(cells.get("library")) or None
    own_given = {key: cells.get(key) for key in OWN_KEYS if cells.get(key) is not None}
    own = None
    if isotropic is not None:
        pass  # the isotropic material's name and source are its own rows; the ply material's rows were refused above
    elif library and own_given:
        problems.append("Library material and Own material: give one of the two, not both")
    elif not library and not own_given:
        problems.append("Library material or Own material: one of the two is needed")
    elif own_given:
        own = {"name": text("own_name"), "E1": number("own_E1"), "E2": number("own_E2"), "G12": number("own_G12"), "nu12": number("own_nu12"),
               "source": text("own_source")}
        for key in ("own_name", "own_E1", "own_E2", "own_G12", "own_nu12", "own_source"):
            if cells.get(key) is None:
                problems.append(f"{form.label(key)}: required with your own constants")
        if own["name"] and not ABAQUS_NAME.match(own["name"]):
            problems.append(f"Own material: name: {own['name']!r} must start with a letter and hold only letters, digits, - and _")
        strengths = {key[4:]: number(key) for key in STRENGTH_KEYS}
        given = [k for k, v in strengths.items() if v is not None]
        if given and len(given) != len(STRENGTH_KEYS):
            problems.append(f"Own material strengths: enter all five, or none; {', '.join(given)} given")
        own["strengths"] = strengths if len(given) == len(STRENGTH_KEYS) else None
    G13, G23 = number("G13"), number("G23")
    if isotropic is None:
        for key, value in (("G13", G13), ("G23", G23)):
            if value is None and cells.get(key) is None:
                problems.append(f"{L(key)}: required")

    strengths_known: bool | None = None  # whether the material has strengths, when the form says enough to know
    if library and not own_given:
        try:
            picked = library_material(library)
            strengths_known = picked.lamina.strengths is not None
            if isotropic is None and ply_thickness is None and cells.get("ply_thickness") is None and picked.ply_thickness_m is None:
                problems.append(f"{L('ply_thickness')}: required: the library's record of {picked.name} gives no ply thickness; give the cured "
                                "ply thickness")
        except ValueError as exc:
            problems.append(f"{form.label('library')}: {exc}")
    elif own is not None:
        strengths_known = own["strengths"] is not None
    criterion_word, f12_star = word("criteria"), number("f12_star")
    criteria: tuple[str, ...] | None = None
    if isotropic is not None and criterion_word not in (None, "all", "none"):  # blank too: the studio hides the row for a plastic
        problems.append(f"{L('criteria')}: an isotropic material's yield and failure are not modelled yet; choose none")
    if criterion_word == "none" or isotropic is not None:  # an isotropic material has no strengths yet: no criterion (ADR-0075)
        criteria = ()
    elif criterion_word in CRITERION_OF_WORD:
        criteria = (CRITERION_OF_WORD[criterion_word],)
    if f12_star is not None and not -1.0 < f12_star < 1.0:
        problems.append(f"{form.label('f12_star')}: must lie strictly between -1 and 1, not {f12_star:g}")
    if criteria and strengths_known is False:
        problems.append(f"{form.label('criteria')}: the material has no strengths, so no criterion can be reported; choose none, pick a library "
                        "material with strengths, or give your own")
    if criteria and "tsai_wu" in criteria and f12_star is None:
        problems.append(f"{form.label('f12_star')}: required for Tsai-Wu")

    if plate:  # a plate lists its loads; the loading rows are not read
        control, value = "", None
    else:
        control = word("control")
        value = number("value")

    element_size = number("element_size")
    mesh_nx = number("mesh_nx", whole=True)
    partitions, seeds = numbers("mesh_partitions"), numbers("mesh_seeds", whole=True)
    abaqus_mesh = [v for v in (mesh_nx, partitions, seeds) if v is not None]
    size_given = cells.get("element_size") is not None
    if abaqus_mesh and size_given:
        problems.append("Element size and Your Abaqus mesh: give one of the two, not both (clear the element size to use your mesh)")
    elif abaqus_mesh and len(abaqus_mesh) != 3:
        problems.append("Your Abaqus mesh: give all three rows (elements across the width, partition lines, rows per segment)")
    elif not abaqus_mesh and not size_given:
        problems.append(f"{L('element_size')}: required unless you give your Abaqus mesh")
    if partitions is not None and seeds is not None and len(seeds) != len(partitions) + 1:
        problems.append(f"Your Abaqus mesh: rows per segment: {len(seeds)} counts for {len(partitions)} partition lines; one count per segment, "
                        f"one more than the lines")

    # What the mesh needs of the length (ADR-0046 amendment 9). `mesh_data` lays the rows out before the spec's own rules are read, so a
    # coupon too short for its strain measurement has to be refused here: its partition line falls outside the coupon and the layout ends
    # in a ValueError, with no checklist for the engineer to read. The spec holds the same rule (`spec.py`, the gauge length must fit
    # between the grips); this reads it early. A mesh too large is refused from the spec's counts (ADR-0086 amendment 1).
    if not bending and not plate and strain_length is not None and length is not None and length > 0:
        free = length - 2 * (tab_length or 0.0)  # the gauge section between the tabs, as spec.py reads it
        if free > 0 and strain_length >= free:
            problems.append(f"{L('length')} and {L('strain_length')}: the {strain_length:g} {lab['length']} {strain_device or 'strain measurement'} "
                            f"must fit between the tabs, {free:g} {lab['length']} apart; lengthen the coupon, shorten the tabs, or measure over a "
                            f"shorter length")
    grips, region = word("grips"), word("region")

    names = {spec_key: forms.text_of(cells.get(key)) for key, spec_key in NAME_KEYS.items() if cells.get(key) is not None}
    for key, spec_key in NAME_KEYS.items():
        if spec_key in names and not ABAQUS_NAME.match(names[spec_key]):
            problems.append(f"{form.label(key)}: {names[spec_key]!r} must start with a letter and hold only letters, digits, - and _")
    if problems:
        raise IntakeError(f"{form.path.name}: " + "; ".join(problems))
    return Values(filled_by, day, notes, kind, material_code, layup_code, standard, size_from, team_model, test_data, length, width, tab_length or 0.0,
                  hole_diameter, hole, angles, symmetric, ply_thickness, library, own, G13, G23, control, value, element_size if size_given else None,
                  mesh_nx, partitions, seeds, grips, region, names or None, criteria, f12_star,
                  span=span if bending else None, overhang=overhang if bending else None, load_span=load_span if bending else None,
                  supports=supports, loads=loads, regions=regions, units=units, specimen=specimen, tab_thickness=tab_thickness, tab_bevel=tab_bevel,
                  tab_material=tab_material, strain_device=strain_device, strain_length=strain_length, isotropic=isotropic, dogbone=dogbone,
                  chosen=tuple((b.row, b.reason) for b in form.built), followed=form.followed)


def plate_regions_of(tab_length: float | None, hole_diameter: float | None, regions: list[dict]) -> list[str]:
    """The region names a plate's supports and loads may use: the built-in ones its geometry gives, and its own boxes."""
    names = [*EDGE_REGIONS, *(["Hole"] if hole_diameter is not None else []), *AREA_REGIONS, *(["Tab-Bottom", "Tab-Top"] if tab_length else [])]
    return names + [r["name"] for r in regions]


def plate_lists(form: FormInput, problems: list[str], tab_length: float | None, hole_diameter: float | None) -> tuple[list, list, list]:
    """A plate's supports, loads and regions as sent, typed and checked by shape and name; every problem names its list (ADR-0054)."""
    raw = form.lists
    if not raw.get("supports"):
        problems.append("Supports: required for a plate (at least one); a plate is stated from the studio, which sends its supports and loads")
    regions: list[dict] = []
    for i, r in enumerate(raw.get("regions") or [], start=1):
        if set(r) != {"name", "x0", "x1", "y0", "y1"}:
            problems.append(f"Regions: entry {i} needs name, x0, x1, y0, y1")
            continue
        try:
            regions.append({"name": str(r["name"]).strip(), **{k: real(r[k]) for k in ("x0", "x1", "y0", "y1")}})
        except (TypeError, ValueError):
            problems.append(f"Regions: entry {i} ({r.get('name')!r}) has a bound that is not a number")
    known = plate_regions_of(tab_length, hole_diameter, regions)
    supports: list[dict] = []
    for i, s in enumerate(raw.get("supports") or [], start=1):
        if not {"region", "dofs"} <= set(s) or set(s) - {"region", "dofs", "value"}:
            problems.append(f"Supports: entry {i} needs region and dofs, and may have value")
            continue
        region = str(s["region"]).strip()
        if region not in known:
            problems.append(f"Supports: entry {i} names region {region!r}, not one of {', '.join(known)}")
        dofs = s["dofs"]
        if not isinstance(dofs, list) or not dofs or not all(isinstance(d, int) and not isinstance(d, bool) and 1 <= d <= 6 for d in dofs) or len(set(dofs)) != len(dofs):
            problems.append(f"Supports: entry {i} ({region}) needs dofs as a list of distinct numbers from 1 to 6")
            dofs = []
        try:
            value = real(s.get("value") or 0.0)
        except (TypeError, ValueError):
            problems.append(f"Supports: entry {i} ({region}) has a value that is not a number")
            value = 0.0
        if value and len(dofs) != 1:
            problems.append(f"Supports: entry {i} ({region}) moves, so it needs exactly one dof")
        supports.append({"region": region, "dofs": dofs, "value": value})
    loads: list[dict] = []
    for i, ld in enumerate(raw.get("loads") or [], start=1):
        keys = set(ld)
        region = str(ld.get("region", "")).strip()
        if region not in known:
            problems.append(f"Loads: entry {i} names region {region!r}, not one of {', '.join(known)}")
        if keys in ({"region", "pressure"}, {"region", "pressure", "distribution"}):
            try:
                pressure = real(ld["pressure"])
            except (TypeError, ValueError):
                problems.append(f"Loads: entry {i} ({region}) has a pressure that is not a number")
                continue
            if pressure == 0.0:
                problems.append(f"Loads: entry {i} ({region}) has a pressure of 0")
            distribution = str(ld.get("distribution") or "uniform").strip().lower()
            if distribution not in PRESSURE_DISTRIBUTIONS:  # how the pressure is spread over its region (ADR-0054 amendment 2)
                problems.append(f"Loads: entry {i} ({region}) has a distribution {ld.get('distribution')!r}, not one of {', '.join(PRESSURE_DISTRIBUTIONS)}")
                continue
            loads.append({"region": region, "pressure": pressure, **({"distribution": distribution} if distribution != "uniform" else {})})
        elif keys == {"region", "dof", "total"}:
            dof = ld["dof"]
            try:
                total = real(ld["total"])
            except (TypeError, ValueError):
                problems.append(f"Loads: entry {i} ({region}) has a total that is not a number")
                continue
            if not isinstance(dof, int) or isinstance(dof, bool) or not 1 <= dof <= 5:
                problems.append(f"Loads: entry {i} ({region}) needs dof from 1 to 5")
            if total == 0.0:
                problems.append(f"Loads: entry {i} ({region}) has a total of 0")
            loads.append({"region": region, "dof": dof, "total": total})
        else:
            problems.append(f"Loads: entry {i} needs region with dof and total (a force), or region with pressure (and a distribution, uniform or sine)")
    if raw.get("supports") and not loads and not any(s["value"] for s in supports):
        problems.append("Loads: a plate needs a load, or a support that moves")
    return supports, loads, regions


# --------------------------------------------------------------------------------------------- the coupon's name

@dataclass(frozen=True)
class Designation:
    material_code: str
    test_code: str
    layup_code: str

    @property
    def name(self) -> str:
        return f"{self.material_code}-{self.test_code}-{self.layup_code}"


def kept(value: float) -> float:
    """A typed number as the coupon's spec keeps it (`toml_value`: nine significant figures)."""
    return float(f"{value:.9g}")


def material_meaning(values: Values) -> tuple:
    """What a material code stands for: a library record (and its primary dataset), or one set of own constants, in SI. Typed numbers are
    taken as the spec keeps them, so constants typed to more than nine figures are the same material when typed again, as
    `spec_material_meaning` reads them back from the spec."""
    if values.isotropic is not None:  # an isotropic material is its E and nu (ADR-0075)
        iso = values.isotropic
        return ("isotropic", round(value_to_si(kept(iso["E"]), "stress", values.units), 3), round(kept(iso["nu"]), 6))
    if values.library:
        return ("library", values.library, library_material(values.library).dataset_id)
    own = values.own
    return ("own", *(round(value_to_si(kept(own[k]), "stress", values.units), 3) for k in ("E1", "E2", "G12")), round(kept(own["nu12"]), 6))


def spec_material_meaning(spec) -> tuple:
    mat = spec.material
    if mat.E is not None:
        return ("isotropic", round(mat.E, 3), round(mat.nu, 6))
    if mat.library is not None:
        return ("library", mat.library, mat.dataset or library_material(mat.library).dataset_id)
    return ("own", round(mat.E1, 3), round(mat.E2, 3), round(mat.G12, 3), round(mat.nu12, 6))


def stored_coupons(root: Path) -> tuple[dict[str, Any], dict[str, str]]:
    """Every coupon under `root` with a spec, by name (the rule of paths.model_dirs on another root): those that load, in SI, and those
    whose spec the current rules refuse, with why. A spec written under older rules must not stop every other coupon from being checked,
    named or listed: one such spec on the hosted store took the whole coupon studio down on 2026-11-10."""
    root = Path(root)
    loaded: dict[str, Any] = {}
    refused: dict[str, str] = {}
    if not root.is_dir():
        return loaded, refused
    for d in sorted(root.iterdir()):
        path = d / "ours" / f"{d.name}.toml"
        if not (d.is_dir() and path.is_file()):
            continue
        try:
            loaded[d.name] = load_spec(path)
        except (SpecError, ValueError, OSError) as exc:  # a TOML or validation error is a ValueError
            refused[d.name] = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
    return loaded, refused


def existing_coupons(root: Path) -> dict[str, Any]:
    """Every coupon under `root` whose spec loads, by name, in SI (`stored_coupons` lists those that do not)."""
    return stored_coupons(root)[0]


def derived_material_code(meaning: tuple, materials: dict[str, tuple]) -> str:
    """A code for a material that has none (ADR-0038 amendment 1): the library record's id without its punctuation (im7-8552 gives IM78552,
    7781-5245c gives M77815245C, since a code starts with a letter) when that code is free, else the next free M<n>, which is also what a
    set of own constants gets. Never a code that already means something else, so a code still means one thing."""
    if meaning[0] == "library":
        candidate = re.sub(r"[^A-Z0-9]", "", str(meaning[1]).upper())
        if candidate and not candidate[0].isalpha():
            candidate = "M" + candidate
        if candidate and MATERIAL_CODE.match(candidate) and candidate not in materials:
            return candidate
    n = 1
    while f"M{n}" in materials:
        n += 1
    return f"M{n}"


UNREADABLE = "a spec the current rules refuse"


def _held(row: str, code: str, meaning: tuple) -> str | None:
    """The refusal for a code held only by a coupon whose spec no longer loads; None for any other meaning."""
    if len(meaning) == 3 and meaning[0] == UNREADABLE:
        return f"{row}: {code} is held by {meaning[1]}, whose spec the current rules refuse ({meaning[2]}); give another code"
    return None


def designation_for(values: Values, root: Path) -> Designation:
    """The coupon's name, <material code>-<test code>-<layup code>, by the rules every coupon on this machine follows: a code
    means one thing and one thing has one code. A blank code is reused from the coupons that exist, or, for a layup, proposed."""
    problems = []
    coupons, refused = stored_coupons(root)
    materials: dict[str, tuple] = {}
    layups: dict[str, tuple] = {}
    for spec in coupons.values():
        match = DESIGNATION.match(spec.coupon.designation) if spec.coupon else None
        if match is None:
            continue
        materials.setdefault(match.group("material"), spec_material_meaning(spec))
        layups.setdefault(match.group("layup"), () if spec.layup is None else tuple(full_angles(spec)))  # no plies: no stack (ADR-0075)
    # a coupon whose spec no longer loads keeps its codes, by its folder's name: no new coupon takes them with another meaning
    for name, reason in refused.items():
        match = DESIGNATION.match(name)
        if match is not None:
            materials.setdefault(match.group("material"), (UNREADABLE, name, reason))
            layups.setdefault(match.group("layup"), (UNREADABLE, name, reason))
    meaning = material_meaning(values)
    code = values.material_code
    if code is None:
        code = next((c for c, m in materials.items() if m == meaning), None)
        if code is None:
            code = derived_material_code(meaning, materials)  # a new material names itself (ADR-0038 amendment 1)
    else:
        if code in materials and materials[code] != meaning:
            problems.append(_held("Material code", code, materials[code]) or f"Material code: {code} already names another material on this machine; give another code")
        other = next((c for c, m in materials.items() if m == meaning and c != code), None)
        if other is not None:
            problems.append(f"Material code: this material already has the code {other}; use it")
    stacking = values.stacking
    layup = values.layup_code
    if layup is None:
        layup = next((c for c, angles in layups.items() if angles == stacking), None)
        if layup is None:
            n = 1
            while f"L{n}" in layups:
                n += 1
            layup = f"L{n}"
    else:
        if layup in layups and layups[layup] != stacking:
            problems.append(_held("Layup code", layup, layups[layup]) or f"Layup code: {layup} already names another stacking sequence on this machine; give another code")
        other = next((c for c, angles in layups.items() if angles == stacking and c != layup), None)
        if other is not None:
            problems.append(f"Layup code: this stacking sequence already has the code {other}; use it")
    named = Designation(code, values.test_code, layup)
    if len(named.name) > NAME_LENGTH:
        problems.append(f"Material code and Layup code: the coupon's name would be {len(named.name)} characters, and a name is at most {NAME_LENGTH}; "
                        "give shorter codes")
    if problems:
        raise IntakeError("; ".join(problems))
    return named


# --------------------------------------------------------------------------------------------- the spec

def element_size_default(units: str) -> float:
    """Our default element size, 2 mm, in the stated units."""
    return value_from_si(value_to_si(ELEMENT_SIZE_DEFAULT, "length", UNITS), "length", units)


def hole_rows(hole: dict, size: float, units: str, diameter: float) -> dict:
    """The hole's mesh rows a model calls for at this element size (ADR-0030 amendments 8 and 10): the rows as stated, and never fewer
    than those that resolve the hole. A hole of any size is resolved by twice the default rows, 64 nodes around it and 12 rings
    (`HOLE_RESOLVED`); below our default element size (2 mm) they are refined in the same proportion, so a finer element size refines
    the hole too (128 and 24 at 1 mm); and round a hole large against the element size the square's sides get as many nodes as the
    element size gives them, so no element of the square is wider than the plate's. Where rings are added their growth is eased, so the
    ringed square is graded as stated and the first ring is thinner in proportion. The ring ratio is never changed. `hole_rows_built`
    keeps the model within the element limit."""
    if int(hole["circumferential"]) % 4 or int(hole["circumferential"]) < 8 or int(hole["radial_layers"]) < 1:
        return dict(hole)  # rows the spec refuses are left for it to refuse by name (ADR-0003)
    scale = max(HOLE_RESOLVED * max(1.0, element_size_default(units) / size),
                hole["ring_ratio"] * diameter / size / (HOLE_DEFAULTS["circumferential"] // 4))  # the square's side over the element size
    return scaled_hole(hole, scale)


def scaled_hole(hole: dict, scale: float) -> dict:
    """The rows as stated, with at least the default rows times `scale` (`fewer_rows` of them, whole)."""
    defaults = {"circumferential": 4 * math.ceil(HOLE_DEFAULTS["circumferential"] // 4 * scale - 1e-9),
                "radial_layers": math.ceil(HOLE_DEFAULTS["radial_layers"] * scale - 1e-9)}
    return fewer_rows(hole, defaults, 1.0)


def hole_rows_built(values: Values, size: float) -> dict:
    """The hole's rows the model is built with: those `hole_rows` calls for, with only as many of the nodes and rings it adds as keep
    the model within our solver's limit (`MOST_ELEMENTS`), or within the most a setup holds (`MOST_ELEMENTS_STATED`) when the rows as
    stated pass the solver's limit already. The rows added never refuse a model whose stated rows fit; where fewer are kept than
    called for, the setup check says the peak beside the hole reads low (ADR-0030 amendment 10). Rows stated past both limits are
    built as called for, and refused with them."""
    called = hole_rows(values.hole, size, values.units, values.hole_diameter or 0.0)
    count = lambda rows: hole_elements(values, size, int(rows["circumferential"]), int(rows["radial_layers"]))  # noqa: E731
    if called == values.hole or count(called) <= MOST_ELEMENTS:
        return called
    stated = count(values.hole)
    limit = MOST_ELEMENTS if stated <= MOST_ELEMENTS else MOST_ELEMENTS_STATED
    if stated > limit or count(called) <= limit:
        return called
    steps = int(called["circumferential"]) // 4  # step k keeps k/steps of the nodes and of the rings called for, never fewer than stated
    low, high = 0, steps  # low (the rows as stated) fits, high (the rows called for) does not
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if count(fewer_rows(values.hole, called, middle / steps)) <= limit else (low, middle)
    return fewer_rows(values.hole, called, low / steps)


def fewer_rows(stated: dict, called: dict, share: float) -> dict:
    """The rows as stated, with `share` (0 to 1) of the nodes and the rings called for where that is more: the nodes rounded up to a
    multiple of 4 and the rings up, with the stated grading kept over the rings added."""
    quarter = max(int(stated["circumferential"]) // 4, math.ceil(int(called["circumferential"]) // 4 * share - 1e-9))
    rings = max(int(stated["radial_layers"]), math.ceil(int(called["radial_layers"]) * share - 1e-9))
    growth = stated["growth"]
    if rings != int(stated["radial_layers"]):
        growth = float(f"{growth ** (int(stated['radial_layers']) / rings):.8g}")
    if 4 * quarter == int(stated["circumferential"]) and rings == int(stated["radial_layers"]):
        return dict(stated)
    return {**stated, "circumferential": 4 * quarter, "radial_layers": rings, "growth": growth}


def in_stated(value_mm: float, units: str) -> float:
    """A length our tools fix in mm (a probe offset), in the stated units."""
    return value_from_si(value_to_si(value_mm, "length", UNITS), "length", units)


def mesh_data(values: Values) -> tuple[dict, dict[str, str]]:
    """The [mesh] table: the team's Abaqus seeds, or seeds from an element size with a node row on each tab line."""
    comments: dict[str, str] = {}
    unit = UNIT_LABEL[values.units]["length"]
    if values.kind == "open_hole_tension" or (values.kind in PLATE_KINDS and values.hole_diameter is not None):
        size = values.element_size if values.element_size is not None else element_size_default(values.units)
        hole = hole_rows_built(values, size)
        data = {"mesher": "gmsh", "element_order": 1, "element_size": size, "hole": hole}
        comments["mesh.element_size"] = "the blocks around the hole; the square and the rings follow [mesh.hole]"
        if hole != values.hole:
            called = hole_rows(values.hole, size, values.units, values.hole_diameter or 0.0)
            comments["mesh.hole.circumferential"] = (
                f"raised from the {int(values.hole['circumferential'])} nodes and {int(values.hole['radial_layers'])} rings stated: a hole is "
                f"resolved by at least {HOLE_RESOLVED * HOLE_DEFAULTS['circumferential']} and {HOLE_RESOLVED * HOLE_DEFAULTS['radial_layers']}, more "
                f"below {element_size_default(values.units):g} {unit} and round a hole large against the element size"
                + ("" if hole == called else f"; {called['circumferential']} and {called['radial_layers']} are called for, kept fewer "
                   "within the element limit, so the peak beside the hole reads low"))
        return data, comments
    data: dict = {"mesher": "structured", "element_order": 1}
    if values.seeds is not None:
        data.update(nx=values.mesh_nx, y_partitions=values.partitions, y_seeds=values.seeds)
        comments["mesh.y_partitions"] = "the team's Abaqus mesh, seeded by segment as they seeded it"
        return data, comments
    size, L, w, tab = values.element_size, values.length, values.width, values.tab_length
    rows = lambda length: max(1, round(length / size))  # noqa: E731
    data["nx"] = rows(w)
    if values.dogbone is not None:  # a dog-bone (ADR-0075): a node row where the outline turns too, so the mesh keeps its corners
        d = values.dogbone
        try:
            turns = tuple(dogbone_outline(d["narrow_width"], d["narrow_length"], d["radius"], d.get("outer_radius"), w, L).lines().values())
        except OutlineError:
            turns = ()  # sizes that make no dog-bone: the spec refuses them by name, with the rows concerned
        data["nx"] = rows(d["narrow_width"])  # the rows are squeezed to the outline: the narrow section's elements are about the size asked
        half = values.strain_length / 2 if values.strain_length is not None else None
        lines = sorted({round(y, 9) for y in (tab, L - tab, *turns, *((L / 2 - half, L / 2 + half) if half else ())) if 0.0 < y < L})
        edges = [0.0, *lines, L]
        seeds = [rows(b - a) for a, b in zip(edges, edges[1:])]
        if half and round(L / 2 - half, 9) in edges:  # an even count over the gauge length puts a node row at mid-length
            middle = edges.index(round(L / 2 - half, 9))
            seeds[middle] += seeds[middle] % 2
            data["nx"] += data["nx"] % 2
        data.update(y_partitions=lines, y_seeds=seeds)
        comments["mesh.y_seeds"] = (f"about {size:g} {unit} rows, with a node row on each tab line, where the outline turns"
                                    + (f" and at each end of the {values.strain_length:g} {unit} {values.strain_device}" if half else ""))
        comments["mesh.nx"] = "across the narrow section; every row is squeezed to the outline's width"
        return data, comments
    if values.kind in BENDING_KINDS:  # a node row on each support line and each nose line
        lines = sorted({y for y in bending_lines_of(values) if 0.0 < y < L})
        edges = [0.0, *lines, L]
        data.update(y_partitions=lines, y_seeds=[rows(b - a) for a, b in zip(edges, edges[1:])])
        comments["mesh.y_seeds"] = f"about {size:g} {unit} rows, with a node row on each support line and each loading-nose line"
        return data, comments
    if values.strain_length is not None:  # a node row at each end of the strain measurement, centred on the coupon (ADR-0072)
        half = values.strain_length / 2
        lines = sorted({y for y in (tab, L / 2 - half, L / 2 + half, L - tab) if 0.0 < y < L})
        edges = [0.0, *lines, L]
        seeds = [rows(b - a) for a, b in zip(edges, edges[1:])]
        middle = edges.index(L / 2 - half)  # the gauge length's segment: an even count puts a node row at mid-length, for Poisson's ratio
        seeds[middle] += seeds[middle] % 2
        data["nx"] += data["nx"] % 2  # an even count across puts a node column on the centre line, where the measurement sits
        data.update(y_partitions=lines, y_seeds=seeds)
        comments["mesh.y_seeds"] = (f"about {size:g} {unit} rows, with a node row on each tab line and at each end of the "
                                    f"{values.strain_length:g} {unit} {values.strain_device}")
        return data, comments
    if tab > 0:
        data.update(y_partitions=[tab, L - tab], y_seeds=[rows(tab), rows(L - 2 * tab), rows(tab)])
        comments["mesh.y_seeds"] = f"about {size:g} {unit} rows, with a node row on each tab line"
    else:
        data["ny"] = rows(L)
        comments["mesh.ny"] = f"about {size:g} {unit} rows"
    return data, comments


def stated_elements(values: Values) -> int | None:
    """How many elements the rows' mesh would have, from the counts `mesh_data` writes into the spec: arithmetic, with nothing built.
    It is `spec.element_estimate` of the spec these rows make. None when the counts are beyond any number (an element size so small
    that a length over it is infinite), which is past every limit."""
    try:
        data, _ = mesh_data(values)
        if data["mesher"] == "gmsh":
            return hole_elements(values, data["element_size"], data["hole"]["circumferential"], data["hole"]["radial_layers"])
        return data["nx"] * (sum(data["y_seeds"]) if "y_seeds" in data else data["ny"])
    except OverflowError:  # a length over a size too small to divide by: more rows than any number
        return None


def hole_elements(values: Values, size: float, around: int, rings: int) -> int:
    """The elements of the rows' plate with a hole at this element size, with this many nodes around the hole and this many rings: the
    count of the blocks the mesher cuts (`mesher.hole_blocks`), so it is the mesh's own count and not an estimate."""
    blocks = hole_blocks(values.width, values.length, values.hole_diameter or 0.0, size, around, values.hole["ring_ratio"], values.tab_length or 0.0)
    return blocks.elements(rings)


def size_named(fits: float) -> float:
    """An element size as a refusal names it: two significant figures, rounded up, so the size named fits."""
    step = 10 ** math.floor(math.log10(fits) - 1)
    return float(f"{math.ceil(fits / step) * step:.2g}")  # printed plainly: a size of 100 or more reads "160", never "1.6e+02"


def size_named_down(most: float) -> float:
    """An element size as a note names the largest that does something: two significant figures, rounded down, so the size named does."""
    step = 10 ** math.floor(math.log10(most) - 1)
    return float(f"{math.floor(most / step + 1e-9) * step:.2g}")


def size_that_fits(length: float, width: float, limit: int) -> float:
    """An element size at which a coupon of this length and width has at most `limit` square elements, in the unit of the two sizes."""
    return size_named(math.sqrt(length * width / limit))


def has_hole_mesh(values: Values) -> bool:
    """Whether the rows' mesh is the one cut round a hole, where the nodes around the hole and the rings count as the element size does."""
    return values.seeds is None and (values.kind == "open_hole_tension" or (values.kind in PLATE_KINDS and values.hole_diameter is not None))


def most(fits: Callable[[int], bool], stated: int) -> int:
    """The largest whole number from 1 to `stated` that fits, where a smaller one fits if a larger one does; 0 when not even 1 fits."""
    if not fits(1):
        return 0
    low, high = 1, stated  # low fits
    while low < high:
        middle = (low + high + 1) // 2
        low, high = (middle, high) if fits(middle) else (low, middle - 1)
    return low


def hole_mesh_change(values: Values, limit: int) -> tuple[str, tuple[str, ...]]:
    """What to change in a plate with a hole so that its mesh has at most `limit` elements, and the rows it is changed in. The column
    and the band through the hole carry a quarter of the nodes around it across the whole plate, so those nodes can pass the limit at
    any element size; the rings add the nodes once each. Every count is of the mesh as it would be built, with the hole's rows that the
    element size calls for (`hole_rows`), so no advice thins the hole below that (ADR-0030 amendments 8 and 10). An
    element size is named when the element size is the cause: when the mesh would pass the limit with the fewest rows the size keeps.
    Else the most nodes, or the most rings, that fit as the other rows stand, of the rows stated above what the size keeps."""
    unit = UNIT_LABEL[values.units]["length"]
    size = values.element_size if values.element_size is not None else element_size_default(values.units)
    around, rings = int(values.hole["circumferential"]), int(values.hole["radial_layers"])

    def fits(size_: float, around_: int, rings_: int) -> bool:
        try:  # a size too small to divide by refines the hole past any number too
            built = hole_rows({**values.hole, "circumferential": around_, "radial_layers": rings_}, size_, values.units, values.hole_diameter or 0.0)
            return hole_elements(values, size_, built["circumferential"], built["radial_layers"]) <= limit
        except OverflowError:
            return False

    coarsest = 2 * max(values.length, values.width)  # every block outside the square is one element across: no size gives fewer
    if not fits(size, 8, 1):  # the element size is a cause: the fewest rows it keeps pass the limit
        if not fits(coarsest, around, rings):  # and so are the hole's rows: no element size fits them
            return ("use a larger element size, and fewer nodes around the hole or fewer element rings around it",
                    ("element_size", "hole_circumferential", "hole_radial"))
        low, high = size, coarsest  # high fits, low does not
        for _ in range(200):
            middle = math.sqrt(low * high) if low > 0 else high / 2
            low, high = (low, middle) if fits(middle, around, rings) else (middle, high)
        named = size_named(high)
        return f"use an element size of {(named if fits(named, around, rings) else high):g} {unit} or more", ("element_size",)
    kept = hole_rows({**values.hole, "circumferential": 8, "radial_layers": 1}, size, values.units, values.hole_diameter or 0.0)  # the fewest this size keeps
    nodes = 4 * most(lambda quarter: fits(size, 4 * quarter, rings), around // 4) if around > kept["circumferential"] else 0
    layers = most(lambda count: fits(size, around, count), rings) if rings > kept["radial_layers"] else 0
    if nodes >= 8 and layers >= 1:
        return (f"give at most {nodes:,} nodes around the hole, or at most {layers:,} element rings around it",
                ("hole_circumferential", "hole_radial"))
    if nodes >= 8:
        return f"give at most {nodes:,} nodes around the hole", ("hole_circumferential",)
    if layers >= 1:
        return f"give at most {layers:,} element rings around the hole", ("hole_radial",)
    return "give fewer nodes around the hole and fewer element rings around it", ("hole_circumferential", "hole_radial")


def mesh_change(values: Values, limit: int) -> tuple[str, tuple[str, ...]]:
    """What to change so that the rows' mesh has at most `limit` elements, in the form's units, and the rows it is changed in."""
    if values.seeds is not None:
        return "give fewer elements across the width or fewer rows per segment", ("mesh_nx", "mesh_seeds")
    if has_hole_mesh(values):
        return hole_mesh_change(values, limit)
    return f"use an element size of {size_that_fits(values.length, values.width, limit):g} {UNIT_LABEL[values.units]['length']} or more", ("element_size",)


def too_many_stated(values: Values, count: int | None) -> str:
    """Why rows whose mesh would have `count` elements are refused whatever is made of them (ADR-0086 amendment 2): the count, the most
    a setup holds, and what to change, in the form's units."""
    return (f"the mesh would have {element_count_text(count)} elements; a setup holds at most {MOST_ELEMENTS_STATED:,}, whatever is made of it: "
            f"{mesh_change(values, MOST_ELEMENTS_STATED)[0]}")


def bending_lines_of(values: Values) -> list[float]:
    """The support lines and the loading-nose line(s) of a bending coupon, as y from the bottom end (what spec.node_lines will compute)."""
    L = values.length
    lines = [values.overhang, L - values.overhang]
    if values.kind == "three_point_bending":
        lines.append(L / 2)
    else:
        lines += [L / 2 - values.load_span / 2, L / 2 + values.load_span / 2]
    return lines


def probes_data(values: Values) -> dict:
    """Where the results are read: the gauge centre, a point near the grip, and beside a hole when there is one; on a bending coupon the
    centre element under the nose and a quarter-span node and element."""
    L, w, tab = values.length, values.width, values.tab_length
    x, y = w / 2, L / 2
    mm = lambda v: in_stated(v, values.units)  # noqa: E731  the offsets beside a hole and past a tab are fixed in mm
    if values.kind in PLATE_KINDS:
        if values.hole_diameter is not None:
            r = values.hole_diameter / 2
            return {"nodes": {"centre_top": [x, y + r], "hole_side": [x + r, y]}, "elements": {"hole_side": [x + r + mm(0.2), y], "far": [x, (y + r) / 2 + y / 2]}}
        return {"nodes": {"centre": [x, y]}, "elements": {"centre": [x, y]}}
    if values.kind in BENDING_KINDS:
        quarter = (values.overhang + y) / 2
        return {"nodes": {"quarter": [x, quarter]}, "elements": {"centre": [x, y], "quarter": [x, quarter]}}
    if values.kind == "open_hole_tension":
        r = values.hole_diameter / 2
        far_y = (tab + y) / 2
        return {"nodes": {"centre_top": [x, y + r], "hole_side": [x + r, y], "gauge": [x, far_y], **strain_probes(values)},
                "elements": {"hole_side": [x + r + mm(0.2), y], "hole_top": [x, y + r + mm(0.2)], "far": [x, far_y]}}
    near = min(tab + mm(1.0), y) if tab > 0 else min(mm(1.0), y)
    return {"nodes": {"centre": [x, y], **strain_probes(values)}, "elements": {"centre": [x, y], "near_grip": [x, near]}}


def strain_probes(values: Values) -> dict[str, list[float]]:
    """The two nodes at the ends of the strain measurement, on the centre line around mid-length (ADR-0072); none without one."""
    if values.strain_length is None:
        return {}
    x, y, half = values.width / 2, values.length / 2, values.strain_length / 2
    return {"extensometer_bottom": [x, y - half], "extensometer_top": [x, y + half]}


def gauge_probes(kind: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The node and element probes a CalculiX record keeps: those in the gauge. Beside a tab line or a hole the bilinear kernel element
    and S8R differ in the small components, so those probes are left out of the record, as the coupons' records were made (ADR-0049)."""
    if kind in BENDING_KINDS:  # the element beside the nose line differs on its secondary components (the record reading says how much)
        return (("quarter",), ("quarter",))
    if kind in PLATE_KINDS:
        return (("centre",), ("centre",))  # a plate with a hole has hole_side and far instead; the run tool reads the spec's probes
    return (("gauge",), ("far",)) if kind == "open_hole_tension" else (("centre",), ("centre",))


def material_data(values: Values) -> tuple[dict, dict[str, str], str, bool]:
    """The [material] table, its comments, the material's name for the title, and whether it has strengths."""
    if values.isotropic is not None:  # one isotropic material (ADR-0075): E and nu, no transverse table
        iso = values.isotropic
        return ({"E": iso["E"], "nu": iso["nu"], "source": iso["source"]},
                {"material.E": "one isotropic material, as given on the form: no plies, a homogeneous shell section (ADR-0075)",
                 "material.source": "the team's own constants, as given on the form; they stay in this folder"}, iso["name"], False)
    comments = {"material.transverse.plane_stress": "nu13 = nu23 = 0 for CalculiX, the plane stress Abaqus LAMINA and our engine assume",
                "material.transverse.transverse_isotropy": "E3 = E2: a stated choice, used only by CalculiX",
                **{f"material.transverse.{key}": "as given on the form" for key in ("G13", "G23")}}
    for key, reason in values.chosen:  # a value the tension screen chose says so, with why, as the package's How we built it does
        if key in ("G13", "G23"):
            comments[f"material.transverse.{key}"] = f"chosen by the software: {reason}"
    transverse = {"G13": values.G13, "G23": values.G23, "plane_stress": True, "transverse_isotropy": True}
    if values.library:
        lib = library_material(values.library)
        data = {"library": lib.material_id, "dataset": lib.dataset_id, "transverse": transverse}
        comments["material.library"] = lib.citation.replace(" · ", "; ")
        return data, comments, lib.name, lib.lamina.strengths is not None
    own = values.own
    data = {k: own[k] for k in ("E1", "E2", "G12", "nu12")}
    if own["strengths"] is not None:
        data.update(own["strengths"])
    data["source"] = own["source"]
    data["transverse"] = transverse
    comments["material.source"] = "the team's own constants, as given on the form; they stay in this folder"
    return data, comments, own["name"], own["strengths"] is not None


def spec_data(values: Values, designation: Designation, grips_kind: str, form_name: str) -> tuple[dict, dict[str, str], tuple[str, ...]]:
    """The spec as a plain dict in the order the file is written, its comments by dotted key, and its header lines."""
    mesh, comments = mesh_data(values)
    material, material_comments, material_name, strengths = material_data(values)
    comments.update(material_comments)
    kind = values.kind
    bending = kind in BENDING_KINDS
    plate = kind in PLATE_KINDS
    test_name = TEST_CODES[kind][1]
    sign = -1.0 if kind == "compression" or bending else 1.0  # a push, and the nose moving down onto the coupon, are negative
    lab = UNIT_LABEL[values.units]
    mm, N = lab["length"], lab["force"]
    layup = (f"{values.isotropic['thickness']:g} {mm} thick" if values.isotropic is not None
             else "[" + "/".join(f"{a:g}" for a in values.angles) + "]" + ("s" if values.symmetric else ""))
    if plate:
        supports, loads = values.supports or [], values.loads or []
        grip_words = f"{len(supports)} support{'s' if len(supports) != 1 else ''}"
        load_words = f"{len(loads)} load{'s' if len(loads) != 1 else ''}" + (f", {values.tab_length:g} {mm} tabs" if values.tab_length else "")
    elif bending:
        grip_words = f"{values.span:g} {mm} span" + (f", {values.load_span:g} {mm} loading span" if kind == "four_point_bending" else "")
        load_words = (f"nose{'s' if kind == 'four_point_bending' else ''} pushed down {values.value:g} {mm}" if values.control == "displacement"
                      else f"nose{'s' if kind == 'four_point_bending' else ''} pushed down with {values.value:g} {N}")
    else:
        grip_words = (f"{'coupled' if grips_kind == 'coupling' else 'nodal'} grips on {values.tab_length:g} {mm} tabs" if values.region == "tabs"
                      else f"{'coupled' if grips_kind == 'coupling' else 'nodal'} grips on the end lines")
        load_words = (f"{values.value:g} {mm} {'push' if kind == 'compression' else 'pull'}" if values.control == "displacement"
                      else f"{values.value:g} {N} {'compression' if kind == 'compression' else 'tension'}")
    hole_words = f", {values.hole_diameter:g} {mm} hole in {values.width:g} {mm}" if values.hole_diameter is not None else ""
    if values.dogbone is not None:
        hole_words += f", dog-bone {values.dogbone['narrow_width']:g} {mm} wide over {values.dogbone['narrow_length']:g} {mm}"
    title = f"{designation.name}, {test_name}: {material_name} {layup}{hole_words}, {grip_words}, {load_words}"
    if plate:
        geometry: dict = {"length": values.length, "width": values.width}
        if values.tab_length:
            geometry["tab_length"] = values.tab_length
        if values.hole_diameter is not None:
            geometry["hole_diameter"] = values.hole_diameter
    elif bending:
        geometry: dict = {"length": values.length, "width": values.width, "span": values.span, "overhang": values.overhang}
        if kind == "four_point_bending":
            geometry["load_span"] = values.load_span
    else:
        geometry = {"length": values.length, "width": values.width, "tab_length": values.tab_length}
    if kind == "open_hole_tension":
        geometry["hole_diameter"] = values.hole_diameter
    if values.isotropic is not None:
        geometry["thickness"] = values.isotropic["thickness"]
    if values.dogbone is not None:
        geometry["dogbone"] = dict(values.dogbone)
        comments["geometry.width"] = "the overall width at the ends; the narrow section's is geometry.dogbone.narrow_width"
    tied = not bending and not plate and grips_kind == "nodal" and values.control == "force"  # a gripped tab under a force moves as one
    data: dict = {
        "title": title, "kind": kind, "units": values.units,
        "coupon": {"designation": designation.name, "standard": values.standard, "size_from": values.size_from, "team_model": values.team_model,
                   "test_data": values.test_data},
        "geometry": geometry, "mesh": mesh,
        **({} if values.isotropic is not None else {
            "layup": {"angles": [int(a) if float(a).is_integer() else a for a in values.angles], "angles_from": "length", "symmetric": values.symmetric,
                      "ply_thickness": values.ply_thickness if values.ply_thickness is not None else "library"}}),
        "material": material,
        **({} if bending or plate else {"grips": {"kind": grips_kind, "region": values.region}}),
        **({} if plate else {"loading": {"control": values.control, "value": sign * values.value, **({"rigid_grip": True} if tied else {})}}),
        "probes": probes_data(values),
    }
    if plate:
        data["supports"] = [{"region": s["region"], "dofs": list(s["dofs"]), **({"value": s["value"]} if s["value"] else {})} for s in values.supports or []]
        data["loads"] = [dict(ld) for ld in values.loads or []]
        if values.regions:
            data["regions"] = [dict(r) for r in values.regions]
        comments["supports"] = "what the plate holds, region by region, as stated in the studio (ADR-0054)"
        comments["loads"] = ("what the plate carries: a force along a dof spread over a region, or a pressure on an area, positive against the normal, "
                             "uniform or (distribution = sine) a double half-sine over the area with the pressure at its middle")
        if values.followed:
            data["analysis"] = {"large_displacement": True}
            comments["analysis.large_displacement"] = ("the plate's shape is followed as the load rises (nonlinear geometry): CalculiX solves it in increments and the plies "
                                    "are read from its strains (ADR-0142)")
    if values.names or values.own or values.isotropic:  # the team's own material always carries the name they gave it into the deck
        deck_material = (values.isotropic["name"] if values.isotropic else values.own["name"] if values.own else values.library.upper())
        given = {**DEFAULT_NAMES, "material": deck_material, **(values.names or {})}
        data["names"] = {key: given[key] for key in ("part", "instance", "material", "layup", "section_set")}
    if values.f12_star is not None:
        material["f12_star"] = values.f12_star
        comments["material.f12_star"] = "the Tsai-Wu interaction term, as given on the form"
    if values.criteria is None:  # "all": every criterion the material allows
        criteria = [*FPF_CRITERIA, *(["tsai_wu"] if values.f12_star is not None else [])] if strengths else []
    else:
        criteria = list(values.criteria)
    abaqus_output = {"field_preselect": True, "node_print": True, "el_print": True}
    if values.kind == "unnotched_tension" and values.isotropic is None:  # every ply in the ODB, for the comparison with Abaqus (ADR-0089 part 7)
        abaqus_output["every_layer"] = True
        abaqus_output["element"] = "S4"  # full integration, as our kernel's element: the founder's choice of 2026-11-11 (ADR-0089 amendment 2)
    data["output"] = {"fpf_criteria": criteria,
                      "abaqus": abaqus_output,
                      "calculix": {"node_print": True, "el_print": True, "frd": True, "el_print_global": True, "normal": "stiff"}}
    comments["output.calculix"] = ("normal = \"stiff\": on a membrane run the twin keeps the normal straight, as our kernel does, and its out-of-plane "
                                   "stresses are never compared (ADR-0030 amendment 11)")
    if values.isotropic is None:
        comments["layup.angles"] = "bottom ply first; the lower half when symmetric"
        comments["layup.angles_from"] = "counted from the coupon's length axis, the direction it is pulled: 0 = fibres along the pull (ADR-0065)"
        comments["layup.ply_thickness"] = "from the library record" if values.ply_thickness is None else "as given on the form"
    else:
        comments["geometry.thickness"] = "the isotropic material's thickness, as given on the form: no plies (ADR-0075)"
    if not bending and not plate:
        comments["grips.kind"] = ("a reference point at each end drives the whole tab, as in the team's decks" if grips_kind == "coupling"
                                  else "the grip nodes held directly: the CalculiX twin, which reports no reaction at a coupled reference node")
    if tied:
        comments["loading.rigid_grip"] = "the top grip's nodes move together, the force on their reference node: what a coupled grip does (ADR-0030 amendment 7)"
    if not plate:
        comments["loading.value"] = ("the nose moves down onto the coupon: negative along z" if bending
                                     else "a push: negative along the coupon" if kind == "compression" else "along the coupon")
    if bending:
        comments["geometry.span"] = "the distance between the support lines, as given on the form; w is held along each line"
    profile = profile_of_word(values.standard)
    extra: dict[str, tuple[str, dict]] = {}  # after which table each new one goes
    if profile is not None:
        extra["coupon"] = ("test_method", {"id": profile.id, **({"variant": values.specimen} if values.specimen else {})})
        comments["test_method.id"] = f"{profile.designation}: the specimen is checked against it and every deviation reported (ADR-0072)"
    if values.tab_thickness is not None:
        extra["geometry"] = ("tabs", {"thickness": values.tab_thickness, "bevel": values.tab_bevel, **({"material": values.tab_material} if values.tab_material else {})})
        comments["tabs.thickness"] = "bonded tabs as given on the form: drawn and reported; the model holds the gripped length rigidly"
    if values.strain_device is not None:
        extra["probes"] = ("strain", {"device": values.strain_device, "gauge_length": values.strain_length})
        comments["strain.device"] = "how the test reads strain along the coupon, as given on the form"
    if extra:
        ordered: dict = {}
        for key, value in data.items():
            ordered[key] = value
            if key in extra:
                ordered[extra[key][0]] = extra[key][1]
        data = ordered
    comments["output.fpf_criteria"] = (("every criterion the material allows" if values.criteria is None else "as chosen on the form") if criteria
                                       else "an isotropic material's yield and failure are not modelled yet (ADR-0075)" if values.isotropic is not None
                                       else ("no strengths given, so no failure criterion" if not strengths else "none chosen on the form"))
    header = (f"{designation.name}, {test_name}: built from the coupon input form {form_name}, filled in by {values.filled_by} on {values.day}.",
              *([f"Notes from the team: {values.notes}"] if values.notes else []),
              f"Units {values.units}" + (f"; the decks are written in {deck_units_of(values.units)}" if deck_units_of(values.units) != values.units else "")
              + ". Our defaults (element order, plane stress, probes, output requests) are commented where they stand.")
    return data, comments, header


INLINE = ("nodes", "elements", "abaqus", "calculix")  # nested tables written on one line, as every spec in this project writes them


def toml_value(value) -> str:
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(toml_value(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{k} = {toml_value(v)}" for k, v in value.items()) + " }"
    if isinstance(value, float):
        text = f"{value:.9g}"
        return text if "." in text or "e" in text else text + ".0"
    return str(value)


def render_toml(data: dict, comments: dict[str, str] | None = None, header: tuple[str, ...] = ()) -> str:
    """The spec dict as the commented TOML our tools read: scalars first, then one table per key, sub-tables for nested tables,
    and the usual inline tables for probes and output requests. `comments` are keyed by dotted path."""
    comments = comments or {}

    def line(path: str, key: str, value) -> str:
        text = f"{key} = {toml_value(value)}"
        return f"{text}  # {comments[path]}" if path in comments else text

    out = [f"# {h}" for h in header]
    for key, value in data.items():
        if not isinstance(value, dict):
            out.append(line(key, key, value))

    def table(path: str, body: dict) -> None:
        out.append("")
        out.append(f"[{path}]")
        for key, value in body.items():
            if isinstance(value, dict) and key not in INLINE:
                continue
            out.append(line(f"{path}.{key}", key, value))
        for key, value in body.items():
            if isinstance(value, dict) and key not in INLINE:
                table(f"{path}.{key}", value)

    for key, value in data.items():
        if isinstance(value, dict):
            table(key, value)
    return "\n".join(out) + "\n"


def form_rows_of(message: str, units: str = UNITS) -> list[str]:
    """The form rows a spec message concerns, by the table.key names it mentions (the longest one the table knows, so that
    geometry.dogbone.narrow_length is the Narrow length row), labelled in the stated units."""
    rows = []
    for key in re.findall(r"\b(?:geometry|mesh|layup|material|grips|loading|probes|names|coupon|output|test_method|tabs|strain)(?:\.[A-Za-z0-9_]+)+", message):
        parts = key.split(".")
        field_key = next((ROWS_OF_KEY[k] for k in (".".join(parts[:n]) for n in range(len(parts), 0, -1)) if k in ROWS_OF_KEY), None)
        if field_key and FIELDS[field_key].label_in(units) not in rows:
            rows.append(FIELDS[field_key].label_in(units))
    for word, label in (("supports", "Supports"), ("loads", "Loads"), ("regions", "Regions")):  # a plate's lists (ADR-0054)
        if re.search(rf"\b{word}(\[|:)", message) and label not in rows:
            rows.append(label)
    return rows


def build_specs(values: Values, designation: Designation, form_name: str) -> tuple[str, str]:
    """The team's build and its CalculiX twin as TOML texts, each judged by `parse_spec` before it is returned. Rows whose mesh would
    pass the most elements a setup holds are refused first, from the counts, before a spec is made of them (ADR-0086 amendment 2)."""
    count = stated_elements(values)
    if count is None or count > MOST_ELEMENTS_STATED:
        rows = mesh_change(values, MOST_ELEMENTS_STATED)[1]
        raise IntakeError(f"{form_name}: the spec refuses the inputs: {too_many_stated(values, count)} "
                          f"(form rows: {', '.join(FIELDS[key].label_in(values.units) for key in rows)})")
    texts = []
    for grips_kind, stem in ((values.grips, designation.name), ("nodal", f"{designation.name}-nodal")):
        data, comments, header = spec_data(values, designation, grips_kind, form_name)
        text = render_toml(data, comments, header)
        try:
            parse_spec(text, f"{stem}.toml")
        except SpecError as exc:
            rows = form_rows_of(str(exc), values.units)
            raise IntakeError(f"{form_name}: the spec refuses the inputs: {exc}" + (f" (form rows: {', '.join(rows)})" if rows else "")) from None
        texts.append(text)
    return texts[0], texts[1]


# --------------------------------------------------------------------------------------------- filing a form

@dataclass(frozen=True)
class Intake:
    """What reading a filled-in form did: the coupon's name and folder, the two spec texts, the files written, and what to run next."""

    designation: Designation
    folder: Path
    main: str
    twin: str
    written: tuple[Path, ...]
    commands: tuple[str, ...]


def next_commands(folder: Path, name: str, kind: str) -> tuple[str, ...]:
    """What to run from fea/ once the specs exist, with the coupon's paths filled in; the attempt folder is the one new_attempt.py prints.
    `tools/run_coupon.py` runs the same steps in one go."""
    import os

    rel = Path(os.path.relpath(folder, paths.FEA)).as_posix()
    if rel.startswith("../../"):  # a root outside the repository (a scratch folder): its full path reads better than a chain of ..
        rel = Path(folder).resolve().as_posix()
    ours = f"{rel}/{paths.OURS}"
    run = f"{ours}/{paths.RUNS}/attempt-NN_<date>/run"
    nodes, elements = gauge_probes(kind)
    return (
        f"uv run python tools/regenerate_decks.py {name} {name}-nodal --ccx",
        f"uv run python tools/new_attempt.py {name}   # prints the folder attempt-NN_<date>",
        f"uv run python examples/build_model.py {ours}/{name}.toml --out {run}/kernel",
        f"uv run python examples/run_calculix.py {ours}/{name}-nodal.toml --out {run}/calculix",
        f'uv run python tools/record_from_dat.py {ours}/{name}-nodal.toml {run}/calculix/{name}-nodal-ccx.dat --version 2.22 --run-by "..." '
        f'--machine "..." --tolerance 0.03 --floor 0.02 --node-probes {" ".join(nodes)} --element-probes {" ".join(elements)} --notes "..." '
        f'--out {ours}/{paths.VERIFICATION}/{name}-calculix.toml',
        f"uv run --project fea python docs/models/coupon.py {name}   # from the repository root",
    )


def material_words(values: Values) -> str:
    """The material as the READMEs name it, with its rights class, as the workspace rules ask."""
    if values.library:
        lib = library_material(values.library)
        return f"{lib.name} (library record {lib.material_id}, dataset {lib.dataset_id}; rights class {lib.rights})"
    own = values.own if values.isotropic is None else values.isotropic  # an isotropic material has its name and source too (ADR-0075)
    return (f"the team's own constants, named {own['name']} (source: {own['source']}; rights class user-supplied: private, kept in this folder and "
            "never published)")


def size_words(values: Values) -> str:
    mm = UNIT_LABEL[values.units]["length"]
    size = f"{values.length:g} {mm} long, {values.width:g} {mm} wide"
    if values.tab_length:
        size += f", {values.tab_length:g} {mm} tabs at each end"
    if values.kind in BENDING_KINDS:
        size += f", {values.span:g} {mm} span" + (f", {values.load_span:g} {mm} loading span" if values.kind == "four_point_bending" else "")
    if values.hole_diameter is not None:
        size += f", central hole of {values.hole_diameter:g} {mm}"
    if values.dogbone is not None:
        d = values.dogbone
        size += (f", a dog-bone {d['narrow_width']:g} {mm} wide over its {d['narrow_length']:g} {mm} narrow section, fillet radius {d['radius']:g} {mm}"
                 + (f", outer radius {d['outer_radius']:g} {mm}" if d.get("outer_radius") else ""))
    if values.isotropic is not None:
        size += f", {values.isotropic['thickness']:g} {mm} thick"
    return size


def team_readme(values: Values, designation: Designation, form_name: str, day: str) -> str:
    """The README of the dated team folder: who made the file, when, what it is, the material and its rights class."""
    lines = [
        f"# {designation.name}: the coupon input form, received {day}",
        "",
        f"Filled in by {values.filled_by} on {values.day}; read on {day} by `fea/tools/coupon_from_form.py` into `ours/{designation.name}.toml` "
        f"and `ours/{designation.name}-nodal.toml`.",
        "",
        f"Material: {material_words(values)}. The team's Abaqus model of this coupon: {values.team_model}. Test data: {values.test_data}.",
        "",
        f"Units: the coupon is stated in {units_words(values.units)}"
        + (f"; the decks are written in {units_words(deck_units_of(values.units))}, as every deck we solve is" if deck_units_of(values.units) != values.units else "") + ".",
    ]
    if values.notes:
        lines += ["", f"Notes from the team: {values.notes}"]
    what = ("the coupon's values as the studio sent them: the form's rows as one JSON object" if form_name.lower().endswith(VALUES_SUFFIX)
            else "the coupon input form as received")
    lines += ["", "| File | What it is |", "| --- | --- |", f"| `{form_name}` | {what} (form version {FORM_VERSION}) |", ""]
    return "\n".join(lines)


def case_page(values: Values, designation: Designation, form_name: str, day: str, commands: tuple[str, ...]) -> str:
    """A case page to start from: the case line, the problem, an empty result block, the attempt log's first row, where to look, the
    rebuild commands. The status and the accepted attempt are written by hand from here on."""
    name, test = designation.name, TEST_CODES[values.kind][1]
    layup = ("none (one isotropic material)" if values.isotropic is not None
             else "[" + "/".join(f"{a:g}" for a in values.angles) + "]" + ("s" if values.symmetric else ""))
    material = material_words(values).split(" (")[0]
    where = [
        (f"`team/{day}/`", "the coupon input form as received", "the team"),
        (f"`ours/{name}.toml`", f"the spec of the team's build; its deck `ours/decks/{name}-abaqus.inp` is the one to open in Abaqus/CAE",
         "`fea/tools/coupon_from_form.py`"),
        (f"`ours/{name}-nodal.toml`", "the CalculiX twin: the same grips as direct constraints on the tab nodes" if values.kind in IN_PLANE_KINDS
         else "the CalculiX twin: the same model (no couplings to replace)", "`fea/tools/coupon_from_form.py`"),
        ("`ours/decks/`", "the decks written from the two specs; never edited by hand", "`fea/tools/regenerate_decks.py`"),
        ("`ours/verification/`", "the CalculiX record and its reading; the team comparison once the team has built the coupon", "us"),
        ("`ours/runs/`", "`attempt-NN_<date>/run/`, NN being the row of the attempt log", "`fea/tools/new_attempt.py`, then our tools"),
        (f"`documents/<date>_{name}/`", "the packages that go out, one per delivery", "`docs/models/coupon.py`"),
    ]
    parts = [
        f"# {name}, {test} (`{name}`)",
        "",
        "**Case.** Category: team test | Status: in progress | Accepted attempt: 01",
        "",
        f"The team's {test} coupon {name}: {size_words(values)}; layup {layup}; material {material}. Stated on the coupon input form "
        f"`{form_name}` filled in by {values.filled_by} on {values.day}; the specs are written from it and nothing has run yet.",
        "",
        f"**Coupon.** Standard: {values.standard}. The size comes from {values.size_from}. The team's model: {values.team_model}. Test data: "
        f"{values.test_data}.",
        "",
        "**Status.** In progress. Verified means our engine agrees with another solver on this model; validated means it agrees with test data.",
        "",
        "## Result",
        "",
        "<!-- generated: result -->",
        "<!-- end generated -->",
        "",
        "## Attempt log",
        "",
        "Every try, failed ones included, oldest first; this table is the record of each one. A try that ran something keeps its runs in "
        "`ours/runs/attempt-NN_<date>/run/`, NN being its row here; start that folder with `tools/new_attempt.py`.",
        "",
        "| # | Date | What was tried | Result | Outcome | Evidence |",
        "| --- | --- | --- | --- | --- | --- |",
        f"| 01 | {day} | The team's input form `{form_name}` read into the specs `{name}.toml` and `{name}-nodal.toml`; nothing run yet | -- | "
        f"to run | `team/{day}/` |",
        "",
        "## Where to look",
        "",
        "Three parts beside this page: what the team sent, what we built, and what goes out.",
        "",
        "| Where | What it holds | Made by |",
        "| --- | --- | --- |",
        *(f"| {a} | {b} | {c} |" for a, b, c in where),
        "",
        "## Rebuild",
        "",
        "From `fea/`:",
        "",
        "```sh",
        *commands[:-1],
        "```",
        "",
        f"From the repository root, the coupon document and its package: `{commands[-1].split('   #')[0]}`.",
        "",
    ]
    return "\n".join(parts)


def convert(form_path: Path | str, *, root: Path | str | None = None, day: str | None = None, replace: bool = False, dry_run: bool = False) -> Intake:
    """Read a filled-in form, or a values file, and start its coupon under `root` (default .local/fea): the two specs in ours/, the
    input as received in team/<day>/ with a README, and a case page when there is none. Specs that exist are refused unless
    `replace`, which rewrites the two specs and files the input it read them from, so that every attempt has its input; the README
    and the case page are never rewritten. With `dry_run` nothing is written."""
    form_path = Path(form_path)
    root = Path(root) if root is not None else paths.LOCAL
    day = day or date.today().isoformat()
    date.fromisoformat(day)
    form = read_input(form_path)
    values = check_form(form)
    designation = designation_for(values, root)
    main, twin = build_specs(values, designation, form_path.name)
    name = designation.name
    folder = root / name
    ours = folder / paths.OURS
    specs = {ours / f"{name}.toml": main, ours / f"{name}-nodal.toml": twin}
    existing = [p.name for p in specs if p.exists()]
    if existing and not replace:
        raise IntakeError(f"{name}: {', '.join(existing)} already exist under {folder}; read the form again with --replace to rewrite the two specs")
    commands = next_commands(folder, name, values.kind)
    if dry_run:
        return Intake(designation, folder, main, twin, (), commands)
    written = []
    ours.mkdir(parents=True, exist_ok=True)
    for path, text in specs.items():
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    received = folder / paths.TEAM_FILES / day
    copy = received / form_path.name
    if copy.resolve() != form_path.resolve():
        received.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(form_path.read_bytes())
        written.append(copy)
    if not existing:
        readme = received / "README.md"
        if not readme.exists():
            received.mkdir(parents=True, exist_ok=True)
            readme.write_text(team_readme(values, designation, form_path.name, day), encoding="utf-8", newline="\n")
            written.append(readme)
        page = folder / "README.md"
        if not page.exists():
            page.write_text(case_page(values, designation, form_path.name, day, commands), encoding="utf-8", newline="\n")
            written.append(page)
    return Intake(designation, folder, main, twin, tuple(written), commands)
