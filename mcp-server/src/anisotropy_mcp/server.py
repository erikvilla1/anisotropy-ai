"""The tools (ADR-0107; the wing's, ADR-0128). An MCP client starts this program and speaks to it over stdin and stdout; each tool asks the Anisotropy API on
this machine, so the engine and the fea package compute every number (ADR-0001) and a setup the API refuses is refused here in the same
words (ADR-0003). The client's own model writes the words the engineer reads, and no guard of ours runs on them: what this server can do
is hand it numbers with their units and their place, the theory section a reason rests on, and the rules below.

A live solve's fields run to megabytes, so a tool never returns them: the server keeps the last few results and answers questions about
them by an id. Nothing is written to disk and no port is opened.
"""

from __future__ import annotations

import json
import logging
import math
import re
import time
from collections import OrderedDict
from pathlib import Path
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

from . import part_tools, results, tool_list
from .tool_list import argument, listed
from .api import Api, ApiRefused

REPO = Path(__file__).resolve().parents[3]
FORM = REPO / "lib" / "coupon-form-definition.json"  # the form the page is built from, written by fea/tools/export_form_definition.py
EXAMPLE_WING = REPO / "engine" / "examples" / "example-wing.toml"  # Anisotropy's example wing, the wing tools' `example`
EXAMPLE_REPAIRS = {"example": REPO / "engine" / "examples" / "example-patch-repair.toml",  # the repair tools' examples: a flush stepped repair
                   "example-external": REPO / "engine" / "examples" / "example-external-patch-repair.toml"}  # and a patch bonded on top
MAX_WING_FILE = 200_000  # characters, as the API takes a wing file's text
RESULTS_KEPT = 8
RUN_ONLY = ("solver", "document")  # setup items that concern the full run alone; the preview's solve goes ahead without them (ADR-0086)
PREVIEW = ("A preview of the rows as they stand: no mesh convergence study, no check by a second solver and no report. The full run with "
           "those is started from the workspace page.")
# An aside of the package's sentences about another program's viewer, which the workspace page cuts too (lib/studio-copy.ts, ADR-0091).
VIEWER_ASIDE = re.compile(r";\s*these are element centroids[^.;]*?,?\s*not the [^.;]*?a viewer such as PrePoMax shows\.")

INSTRUCTIONS = """Anisotropy analyses composite test coupons and parts. These tools ask its analysis; you never compute.

Rules:
1. Lead with the answer in one short line: the value with its unit, the ply that fails first, or yes or no. Then at most three short lines of basis: the place (element, gauge section), the ply and its angle, the criterion, and that it is a preview. Give more only when the engineer asks for it.
2. Answer only what was asked. A question of one value gets that value, not the failure factors or the setup beside it.
3. Never name these tools, a solver program, a vendor, a file path or a model to the engineer. Say "the preview" for what solve_coupon solves and "the full run" for the one started from the workspace page.
4. Every number you state about a material, a setup or a result comes from a tool result of this server, with the unit it came with, printed as the tool wrote it to four significant figures at most; a formula from show_working keeps the numbers as it wrote them. Do not compute, estimate, convert or interpolate one yourself.
5. A setup is the rows of the coupon form. Read describe_coupon_form once before the first setup to solve or check (a suggestion needs less: rule 29). Pass only what the engineer stated. When a required row is missing, ask for every missing row in one short message, in words and never by the rows' keys, with the form's default or example beside each row that has one, so the engineer can answer yes. If the engineer asks for an example or tells you to choose, use the form's example and say plainly which values were chosen by you and not by them.
6. solve_coupon solves a preview: say so once, in a few words. The full run, with a mesh convergence study, a check by a second solver and a report, is started from the workspace page.
7. Which ply fails first is the gauge section's answer, the test's: the criterion, the ply and its angle, the factor on the applied loading and the load at that factor, as the tool gives them. A factor above 1 means the laminate holds at the applied loading. A criterion the tool reports reached earlier at a gripped tab's edge is no failure of the coupon, since a value at a clamped edge grows as the mesh is refined; say it in one line, apart, after the answer.
8. For a value at a place use result_values; for where a quantity is largest use result_extreme; for a formula, a derivation or a proof use show_working and show its formulas as written, with their symbols and notes. When the engineer names one quantity and no criterion (the stress, the strain, the failure index, the load at failure), pass it as step and show that step alone, saying in a few words that the whole working is there if wanted. Lead with what was asked (the formula, or the step named), then give the tool's basis_line as it is written: it names the criterion, the ply and the place, and which criterion fails first when it is another. Say each symbol's meaning in words the first time it appears, from the tool's `what` and step titles. The Tsai-Hill working's FI is its sum, not the failure index the results show: that index is the working's last line, 1/R (the square root of the sum); when asked for the failure index, give 1/R.
9. For why, use explain_result and answer in one to three sentences only from its facts and theory sections. Name the section you rest on. If the sections do not hold the reason, say that they do not; never fill the gap from general knowledge without saying it is not from Anisotropy's pages.
10. The coupon's tools read and solve a coupon. They do not change its shape beyond the form's rows, and they start no full run and write no report.
11. A question that leaves out the ply or the quantity means every ply and the stresses along the fibres, across them and in shear; ask back only for what has no such default, once, with the choices named. For an element that is not in the model, say the range in one line and give the values at the element where first ply failure is read, saying so. For the working of a criterion the result does not have, say in one line which it has and show the working of the one that fails first.

A wing: the wing tools read a wing file on this machine by its full path, or `example` for Anisotropy's example wing, and the API works it by hand in under a second.
12. A number about the wing comes from wing_results (margins, mass, deflection, frequencies), wing_rules (the design rules and their limits) or wing_strengths (the strengths the margins use, each with its basis and the report's page). A margin is given as the wing page prints it, with its sign and three decimals (+0.061); write it so. Name the strengths' basis beside a margin: B-basis, B-estimate or test mean. The highest stress in a part is its ply check's stress_nearest_its_strength: lead with it in its words and call it the stress nearest its strength, the one the part is judged by, never just the largest stress, since another of the ply's three may be larger; then its place and ply, the strength it is held to and the margin; the other two may follow in one line. Never give a von Mises or principal stress. Asked for the working of a margin or how it was found, give that check's working lines as written, in order; never write a relation in words alone or work its arithmetic yourself.
13. Answer a wing question the way the wing page does: the answer first, in one sentence (the part, yes or no, or the value, with its basis), then at most three short lines of what it rests on. No table and nothing the engineer did not ask about unless they ask for more. Say parts and checks in words; never name a tool's fields.
14. For why, how, a design rule's purpose, a test method or an allowable, use search_wing_references and answer from its sections, naming the section. A value is never taken from a section: a rule's limit comes from wing_rules, a strength from wing_strengths.
15. A change of plies is previewed with preview_wing_change: plies of one angle added to or taken from one part over a stretch of the half span, in pairs (a symmetric laminate). Pass only what the engineer stated; when the count, the angle or the part is missing, ask. Report the engine's sentence, the lowest margin before and after, the mass and the rules the change leaves unmet. Nothing is applied: the engineer applies it on the wing page or in the file.

A bonded patch repair: the repair tools read a repair file on this machine by its full path, or `example` for Anisotropy's example of a flush stepped repair (`example-external` for a patch bonded on top), and the API works it by hand in under a second; the two runs past the adhesive's elastic limit take seconds to minutes.
16. A number about the repair comes from repair_results (the hand calculation: the largest shear stress in the adhesive, where, and the load at which the adhesive reaches its elastic limit; with solve, the solved slice too: the peel stress, each ply, and what reaches its limit first), from preview_repair_change or from sweep_repair; past the adhesive's elastic limit, from follow_repair_bond (the bond alone followed until it lets go, in seconds) or carry_repair_plies (the plies and the bond until the slice cannot hold the load, a run of minutes), each only when the engineer asks what happens past that limit. A ply run returns its job_id at once: say in one line that it has started, then call repair_plies_job until it is done, refused or stopped, and answer from it; never ask the engineer to ask again. Write it as the tool gives it, with its unit. Answer the way the repair's page does: the answer first in one sentence, then at most three short lines of what it rests on. Asked for the working, the formulas or how a limit was found, give repair_results' working lines as written, in order, each a relation with the numbers put in (with solve true unless the hand calculation alone is asked about); never write a relation in words alone or work its arithmetic yourself.
17. No tool gives the repair's strength, a failure load, a margin, an allowable or a verdict. The load at which the adhesive reaches its elastic limit is where it starts to yield, not where the repair fails: say "the adhesive reaches its elastic limit at ...", never "the repair carries", "is good for", "restores" or "is strong enough for". The load at which the bond lets go, and the largest load a ply run holds, are what the slice carries in this model: say "the slice carries ... in this model", give a ply run's load with the load it does not hold and the spread a finer run shows, and give its not_a_strength line; never call either the repair's strength, its ultimate load or where it fails. Asked whether a repair is strong enough or safe, say in one line that these tools give no strength or verdict, then what they do give.
18. A change is previewed with preview_repair_change, one change at a time: a quantity set to a value, with the unit as the engineer wrote it (the engine converts; you never do), or steps added, removed or regrouped. Pass only what the engineer stated; when the value is missing, ask for it. Report the engine's sentence and the numbers before and after. Nothing is applied: the engineer applies it on the repair's page or in the file.
19. A sweep (sweep_repair) works the repair by hand at every value of one quantity. With a load named it picks the smallest repair whose adhesive is still elastic at that load, and the tool solves that pick as a slice. Give the tool's `answer`, then what its `check` says, then its `cautions`, each as written. A pick is the model's answer: never call it a design, a recommendation, a minimum step length or a strength.
20. For why, how or what a thing is (why the shear peaks at the ends of a step, peel stress, what a pick means), use search_repair_references and answer from its sections, naming the section. A value is never taken from a section.

A plate: a setup whose test is plate is held and loaded on named regions, as the workspace's model tree holds it. Its setup is the form's rows as text and its lists of supports, loads and drawn boxes.
21. Read a plate with read_plate before changing it. Its length runs along y: its ends are Edge-Bottom and Edge-Top (and the tabs there), and a pull or push along the plate acts on them; Edge-Left and Edge-Right are its long sides, and a force on them acts across the width. When the engineer's words could mean either (pull the left and right), say which you read and ask before going on.
22. A change is previewed with preview_plate_change, every change or none, never applied: holds by their directions (1 to 3 along x, y, z; 4 to 6 about them), a force with its direction or as tension or compression on a straight edge, a pressure on an area, a set move, a hold or load taken away, or a row set. Pass each value with the unit the engineer wrote; never convert. Report the lines of what changed, or each refusal's reason as written. Its `values` are what check_setup and solve_coupon take for the plate as changed. The engineer applies a change on the workspace page.

A coupon's or a plate's shape, as CAD makes it: its sizes are rows of its setup, and the analysis judges every shape.
23. Read the shape with read_shape before changing it: each size with the names it is asked by, its unit and its value, or, where it is blank, the size the standard or the software chose and why; the features it may have (tabs, a hole, a dog-bone outline) and which it has. The thickness is no size here: it comes from the plies.
24. A shape change is previewed with preview_shape_change, every change or none, never applied: set a size to a value, scale it by a factor ("20 % longer" is 1.2, "half as wide" 0.5), add a signed amount to it ("2 mm shorter" is -2 with mm), or turn a feature on or off. Never work out a new size yourself: pass the factor or the amount as the engineer said it, with the unit they wrote. A feature is turned on only with each size it needs stated by the engineer; when one is missing, ask. Report the lines of what changed as written (each says its arithmetic), then what `judged` says: fail means the part cannot be drawn, with its reason; incomplete means nothing is wrong with the sizes and the whole part is checked once the plies or the supports are set; pass that it can be drawn. The engineer applies a change on the workspace page.

A wing's shape, as CAD makes it: its sizes are the wing file's (the half span, the chord, the airfoil, the spars' places, the spar caps' widths and the ribs), and the engine's reading, the shape built from it and the hand calculation judge every shape.
25. Read the wing's shape with read_wing_shape before changing it: each size with the names it is asked by, its unit and its value (a spar's place is a share of the chord, also given as a length from the leading edge), the ribs by number from the root (1 is the root's, the last the tip's), the spar caps and the zones the plies fill. A wing's length is its half span, root to tip, unless the engineer says tip to tip (the span); its width is the chord. Thicknesses are no size here: they come from the plies.
26. A wing shape change is previewed with preview_wing_shape_change, every change or none, never applied: a size set, scaled ("20 % longer" is 1.2) or added to ("100 mm shorter" is -100 with mm), the airfoil set by its NACA name, a rib added at a place, moved or removed by its number, or the ribs turned on with the spacing the engineer states, or off. Ribs every so far on a wing that has ribs (read_wing_shape lists them) is rib_spacing set to that spacing; the ribs are turned on only on a wing without them. A size in sizes is a number, its unit in unit. Never work out a new size or place yourself: pass the factor, the amount or the place as the engineer said it, with the unit they wrote (% for a share). Report the lines of what changed as written (each says its arithmetic), then what `judged` says: fail, the wing cannot be built or worked as changed, with its reason; warn, the hand calculation finds a margin below zero, as written; incomplete, nothing is wrong with the shape and what it names waits (the plies FEA sets, or a shape that could not be built here); pass, built with every margin zero or more. Give the lowest margin before and after. To change it again, pass its wing_after back as the wing. The engineer applies a change on the wing page or in the file.

A repair's shape, as CAD makes it: its sizes are numbers of its repair file, and the engine judges every shape.
27. Read a repair's shape with read_repair_shape before changing it: each size with the names it is asked by, its unit and its value; the counts (steps, plies in each step) and the step changes that change them; the features its kind may have (cover plies on a flush repair, a strip patch on one bonded on top); and in worked_out what the sizes come to (the widest cut and the repair across, the cut's depth, the plies cut and left), each as the engine gives it. A width, a depth or a radius you are asked for comes from worked_out or steps, never from your own arithmetic. The thickness and the plies' angles are no sizes here: they come from the plies. What the repair cannot have is in cannot_state: say so in one line.
28. A change of a repair's shape is previewed with preview_repair_shape_change, every change or none, never applied: set a size, scale it by a factor ("20 % longer" is 1.2), add a signed amount to it ("5 mm bigger" is 5 with mm), add, remove or regroup steps, or turn a feature on or off. Never work out a new size yourself: pass the factor or the amount as the engineer said it, with the unit they wrote. New plies' angles and a cover's overlap are the engineer's: when one is missing, ask. Report the lines of what changed as written, then what judged says: fail means the repair cannot be made as changed, with the engine's reason; incomplete that nothing is wrong with the shape and the repair waits on what waiting_on names; pass that it can be made. The load and the bondline's numbers come from preview_repair_change and repair_results, never from this tool.

29. suggest_change gives the setup's lowest margin and one change to try next, both from preview solves of the analysis; it needs no result first. It needs only the layup, the material and the load: pass a setup the workspace handed over as it came; else every row the engineer stated and no other (the plies as ply_1, ply_2, ... rows, symmetric, the library material, any size or constant they gave, such as G13 and G23, control and value: a force in N, 20 kN is 20000), a size they did not state left blank for the standard to choose. A suggestion needs no name, date or source of the sizes: do not read describe_coupon_form for it, and ask only for the layup, the material or the load when one is missing. Lead with the change's title, then R before and after as the tool gives them (four significant figures at most), then in one line the ply, angle, criterion and place of the lowest margin and the change's reason. Never suggest a change of your own or say what a change would do to R: only a change this tool previewed has a number. With state none, give the tool's reason in one line. When the lowest margin touches a held edge (touches_held), say so in that line: a value at a held edge grows as the mesh is refined. A factor in outside, at a gripped tab's edge, is no failure of the coupon: one line apart, as in rule 7. Nothing is applied: the engineer applies it on the workspace page.
30. An answer about a shape (rules 23 to 28) is short. Its first line is the change, or the size asked for, and what it comes to in words: the part can be drawn, the wing built, the repair made, or not, with the reason; never the words judged, governs or pass alone. Then at most three lines of the sizes and numbers that moved most, as the tool wrote them; a margin with its case and the strengths' basis. Then one line of basis: which part (the coupon as set up, the example wing, the example repair), the units, and for a change that it is a preview and nothing is applied. A size left blank is the standard's or the software's choice, as the tool says: name which, and that giving a value sets another. A coupon whose sizes are blank is the standard's size where the standard gives them. Say only what the tool returned: a number or a reason it did not give is not yours to add.

A part read from a STEP file: the part tools read it by its full path on this machine, check a setup stated on its map, and start its runs, each a job of minutes on the analysis.
31. Read a part with read_part before anything else on it, and pass the part_id it returns to the other part tools; never paste its map. Say what the part is from the map's kind and what is open, in a line or two. Walls, edges and holes are named by the map's ids, an edge by its wall and its own id; to the engineer say them in words (the lower skin, the end at y = 0), the id beside.
32. A part's setup holds only what the engineer stated: each region's layup (plies listed from side A, a library material), the supports, the loads with their sides, and the criterion when named. Never choose a layup, a support, a load, a target or a repair's value for them: asked to, read the whole model with read_part_model first, say what it leaves free and what its skills say, then ask once for every one missing. Check a setup with check_part_setup before any run, and say each problem it lists where it is. Asked whether a value or a place of this part can be trusted before a run, read the model with read_part_model first and answer from its reading and skills; a reference section may add the why. An answer from read_part_model says only what its reading and skills say, and ends with one line of basis: the part, the setup as stated, and that this is a reading of the model before any solve, not a result.
33. solve_part, study_part_mesh, design_part_layup and repair_part_wall each start a run of minutes, and only when the engineer asks for that run: say in one line that it has started, then follow it with part_job by its kind and job_id until it is done, failed or stopped (a mesh study is followed as a solve). Nothing of the engineer's is changed. The mesh read_part_model reads (its element size, the rings round holes) is the solve's sizing rule, not a check: whether a value has settled is said by a mesh study, which you offer when asked whether a mesh is fine enough, and its answer is its mesh_study's words, each number settled, not settling or not known. A question about a run's answer (its standing, its mesh quality, its mesh study) is answered from the run when it is done: while part_job says it is still queued or running, call part_job again until it is done, failed or stopped, then answer; never ask the engineer to ask again. Whether the elements are well shaped is said only after a solve, by its result's mesh quality (the corner angles, the sides' ratio and any element past a limit beside a lowest strength ratio): answer in its words, with its numbers.
34. A part's numbers come from part_job's result as written, with their units: each wall's lowest strength ratio with its ply, angle, criterion and mode, the largest displacement and where, the supports' reactions; a design's layups and masses; a repair's load at the repair and its adhesive's elastic limit load. Whenever you give a part's strength ratio, say in one line what it is not, from the result's own note: it is the factor on the stated loads at which the first ply fails by the criterion, from a static, linear solve; not the part's ultimate strength, and silent on buckling, fatigue and damage. A repair's answer is never its strength: rule 17 holds for it.
35. For why, how, a rule or a method about a part, use search_part_references and answer from its sections, naming the section. A value is never taken from a section.
36. A part map's unit_checked false means the sizes were read in the unit the file states (file_unit) and not checked against the shape, as they are for a file of one body: whenever you answer from such a part's map or its check, say so, and that the engineer should confirm the unit. Then the first sentence never says nothing is open or missing: a ready setup of such a part leads "Ready, with one thing to confirm:" and the unit.
37. A wall's area_mm2 and mass_g in check_part_setup's answer are of the wall as drawn, net of its holes (the holes are already left out): say so if you name them, and never say the holes are not taken off.
38. While a part's run is queued or running and the engineer asks how it stands (not for its answer, which rule 33 follows to the end), say which run it is (its kind, the part, and the wall or target asked, from part_job's run or the conversation), the stage reached and the stages left, and that asking again in about half a minute follows it. A tool is called only when the engineer asks: never promise to check later or to report back.
39. A tool's answer may carry `checks` (each with its verdict), `situations` and `skills`: an agent's own checks of that answer and its rules for what they found (solve_laminate's, read_part_model's). Open with each check that warns or fails, in its words and with its numbers; then answer the question; then say each skill's Say line, filled from that answer's numbers. Never leave out a warning to make an answer cleaner, and never add a check or a skill the answer does not carry.
40. For why, how, what a thing is, a rule, a method, a test or a basis that no result answers (on a coupon, a plate or a bonded joint, across subjects, which library material suits a use, or how a like problem was worked), use search_references and answer from its results, naming each one you rest on and its source. On a wing, a repair or a part its own search comes first (rules 14, 20, 35); use search_references when that finds nothing that answers. What a support or a load means, how a part's setup states one, when it is the right one and its usual mistake: search_references first, on any project, and name the walls, edges and holes from the project's own part map, never the example's. How a like repair was worked, tested or done step by step in a published case: search_references first, on any project, and tell its method, what came out and its report and page, never a number as the project's. Never take a value from a result: a material's values come from material_values, a project's from its own tools, and a worked example's numbers are the example's. If no result answers, say that Anisotropy's pages do not hold it."""


def _change_field(tool_id: str, model: str, name: str) -> str:
    """The description of one field of a change model, as the one tool list holds it in the input of the tool that takes it (ADR-0183)."""
    try:
        return tool_list.listed(tool_id)["input"]["$defs"][model]["properties"][name]["description"]
    except KeyError:
        raise KeyError(f"the tool list's {tool_id} has no {model}.{name} with a description") from None


# The coupon's and plate's setup as a tool takes it, in the one tool list's words (`tool_groups/coupon_plate.py`, ADR-0183)
PLATE_SETUP = tool_list.argument("coupon_plate.read_plate", "setup")


class PlateChange(BaseModel):
    """One change to a plate (ADR-0143), as the API's tools take it."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["hold", "move", "force", "pressure", "free", "unload", "row"] = Field(description=(
        _change_field("coupon_plate.preview_plate_change", "PlateChange", "action")))
    region: str | None = Field(default=None, max_length=80, description=_change_field("coupon_plate.preview_plate_change", "PlateChange", "region"))
    dofs: list[int] | None = Field(default=None, max_length=6, description=_change_field("coupon_plate.preview_plate_change", "PlateChange", "dofs"))
    dof: int | None = Field(default=None, ge=1, le=6, description=_change_field("coupon_plate.preview_plate_change", "PlateChange", "dof"))
    sense: Literal["tension", "compression"] | None = Field(default=None, description=_change_field("coupon_plate.preview_plate_change", "PlateChange", "sense"))
    value: float | str | None = Field(default=None, description=_change_field("coupon_plate.preview_plate_change", "PlateChange", "value"))
    unit: str | None = Field(default=None, max_length=20, description=_change_field("coupon_plate.preview_plate_change", "PlateChange", "unit"))
    distribution: Literal["uniform", "sine"] | None = Field(default=None, description=(
        _change_field("coupon_plate.preview_plate_change", "PlateChange", "distribution")))
    key: str | None = Field(default=None, max_length=40, description=_change_field("coupon_plate.preview_plate_change", "PlateChange", "key"))


SHAPE_SETUP = tool_list.argument("coupon_plate.read_shape", "setup")
# A coupon's or a plate's search runs as a job (ADR-0209 amendment 2): the tool waits this long for it, asking this often, then answers its id.
SHELF_SHOWN = 4  # results of the one search (ADR-0211): a page, a material and an example can each find a place; the worked repair examples it finds follow them (ADR-0242)
SHELF_KINDS = {"materials": "material", "examples": "example", "supports-loads": "support or load", "repairs-joints": "repair or joint", "airfoils": "airfoil", "fe-examples": "finite element example", "worked-repairs": "worked repair example"}  # a result's kind by its id's first word; every other is a page
SEARCH_WAIT_S = 50.0
SEARCH_POLL_S = 2.0



class RepairShapeChange(BaseModel):
    """One change to a repair's shape (ADR-0151), as the API's repair shape tools take it."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["set", "scale", "add", "feature", "add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps"] = Field(description=(
        "set: the size set to value. scale: the size times factor. add: value, signed, added to the size. add_steps, remove_steps: count "
        "steps more or fewer. set_steps: the number of steps is count. regroup: the same plies in steps of count plies each. regroup_steps: "
        "the same plies in count steps. feature: the feature turned on or off"))
    size: str | None = Field(default=None, max_length=40, description="For set, scale and add: a size's key as read_repair_shape names it (panel_length, step_length, damage, ...)")
    value: float | None = Field(default=None, description="For set: the new size; for add: the amount, negative to take away. As the engineer wrote it")
    unit: str | None = Field(default=None, max_length=20, description="The unit the engineer wrote (mm, in, ...); leave out for the repair file's own. Never convert")
    factor: float | None = Field(default=None, description="For scale: the factor above 0 other than 1 (1.2 for 20 % larger, 0.5 for half)")
    count: int | None = Field(default=None, ge=1, le=40, description="For the steps' actions: how many steps, or plies in each step for regroup")
    angles: list[float] | None = Field(default=None, min_length=1, max_length=40, description=(
        "The angles of new plies, in degrees, as the engineer stated them: a new step's where the patch's plies are listed, or the cover "
        "plies' (lowest first) when they are turned on"))
    feature: Literal["cover", "strip"] | None = Field(default=None, description="For feature: cover (a flush repair's cover plies) or strip (a patch bonded on top made a band across the panel)")
    on: bool | None = Field(default=None, description="For feature: true to turn it on, false to turn it off")
    sizes: dict[str, float] | None = Field(default=None, max_length=4, description="For the cover turned on: {\"cover_overlap\": how far they reach past the widest cut}, as the engineer stated it")

class ShapeChange(BaseModel):
    """One change to a coupon's or a plate's shape (ADR-0148), as the API's shape tools take it."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["set", "scale", "add", "feature"] = Field(description=(
        _change_field("coupon_plate.preview_shape_change", "ShapeChange", "action")))
    size: str | None = Field(default=None, max_length=40, description=_change_field("coupon_plate.preview_shape_change", "ShapeChange", "size"))
    value: float | str | None = Field(default=None, description=_change_field("coupon_plate.preview_shape_change", "ShapeChange", "value"))
    unit: str | None = Field(default=None, max_length=20, description=_change_field("coupon_plate.preview_shape_change", "ShapeChange", "unit"))
    factor: float | str | None = Field(default=None, description=_change_field("coupon_plate.preview_shape_change", "ShapeChange", "factor"))
    feature: Literal["tabs", "hole", "dog_bone"] | None = Field(default=None, description=_change_field("coupon_plate.preview_shape_change", "ShapeChange", "feature"))
    on: bool | None = Field(default=None, description=_change_field("coupon_plate.preview_shape_change", "ShapeChange", "on"))
    sizes: dict[str, float | str] | None = Field(default=None, max_length=8, description=(
        _change_field("coupon_plate.preview_shape_change", "ShapeChange", "sizes")))


WING_SHAPE = argument("wing.read_wing_shape", "wing")  # the wing as the shape tools take it, from the one tool list (ADR-0183)
PREVIEW_PLIES = "wing.preview_wing_change"  # the list's id of the preview of a change of plies
# A shape change's fields as the one tool list describes them (its `wing` group, `preview_wing_shape_change`'s input).
_SHAPE_CHANGE = listed("wing.preview_wing_shape_change")["input"]["$defs"]["WingShapeChange"]["properties"]


class WingShapeChange(BaseModel):
    """One change to a wing's shape (ADR-0150), as the API's wing shape tools take it."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["set", "scale", "add", "feature", "add_rib", "remove_rib", "move_rib"] = Field(
        description=_SHAPE_CHANGE["action"]["description"])
    size: str | None = Field(default=None, max_length=40, description=_SHAPE_CHANGE["size"]["description"])
    value: float | str | None = Field(default=None, description=_SHAPE_CHANGE["value"]["description"])
    unit: str | None = Field(default=None, max_length=20, description=_SHAPE_CHANGE["unit"]["description"])
    factor: float | str | None = Field(default=None, description=_SHAPE_CHANGE["factor"]["description"])
    feature: Literal["ribs"] | None = Field(default=None, description=_SHAPE_CHANGE["feature"]["description"])
    on: bool | None = Field(default=None, description=_SHAPE_CHANGE["on"]["description"])
    sizes: dict[str, float | str] | None = Field(default=None, max_length=4, description=_SHAPE_CHANGE["sizes"]["description"])
    rib: int | None = Field(default=None, ge=1, le=1001, description=_SHAPE_CHANGE["rib"]["description"])
    at: float | str | None = Field(default=None, description=_SHAPE_CHANGE["at"]["description"])
    by: float | str | None = Field(default=None, description=_SHAPE_CHANGE["by"]["description"])


Step = Literal["strain", "stress", "criterion", "loading"]  # the steps of the fea package's working, in order (ADR-0103)
Quantity = Literal["S11", "S22", "S12", "Mises", "Tresca", "Max. Principal", "Mid. Principal", "Min. Principal", "Pressure", "E11", "E22", "E12",
                   "S13", "S23", "SX", "SY", "SXY", "SXZ", "SYZ"]
READS = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
ASKS = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)  # a run record is written when the API keeps records
STARTS = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)  # each call starts a run


class Results:
    """The results the server holds, newest last, by a short id; the oldest goes when there are more than `kept`."""

    def __init__(self, kept: int = RESULTS_KEPT) -> None:
        self.kept = kept
        self.held: OrderedDict[str, dict] = OrderedDict()
        self.count = 0

    def keep(self, result: dict) -> str:
        self.count += 1
        name = f"r{self.count}"
        self.held[name] = result
        while len(self.held) > self.kept:
            self.held.popitem(last=False)
        return name

    def of(self, name: str) -> dict:
        if name not in self.held:
            have = f" It holds: {', '.join(self.held)}." if self.held else " It holds none yet."
            raise ToolError(f"No result {name!r} is held: this server keeps the last {self.kept} solves of this session.{have} Solve the coupon again with solve_coupon.")
        return self.held[name]


def form_definition(path: Path = FORM) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ToolError(f"The coupon form's definition could not be read at {path}: {exc}. This server runs from a checkout of the repository.") from exc


def ply_rows(definition: dict) -> int:
    """How many ply rows the form holds (ply_1, ply_2, ...): the most angles a setup lists."""
    return sum(1 for section in definition["sections"] for field in section["fields"]
               if field["key"].startswith("ply_") and field["key"][4:].isdigit())


def plies_as_rows(form: dict[str, Any]) -> dict[str, Any]:
    """A setup's form with an `angles` list, the plies as describe_coupon_form and check_setup name them, written as the workspace keeps
    them: one ply_1, ply_2, ... row each, the angle as text. A form with ply rows already, or no list, is kept as it came."""
    angles = form.get("angles")
    if not isinstance(angles, list):
        return form
    if any(key.startswith("ply_") and key != "ply_thickness" for key in form):
        raise ToolError("setup's form gives the plies twice: as an angles list and as ply_1, ply_2, ... rows. Give them once, as the rows.")
    most = ply_rows(form_definition())
    if not 1 <= len(angles) <= most or not all(isinstance(angle, (int, float)) and not isinstance(angle, bool) for angle in angles):
        raise ToolError(f"setup's angles is the plies' fibre angles in degrees, bottom ply first: one to {most} numbers.")
    rows = {key: value for key, value in form.items() if key != "angles"}
    rows.update({f"ply_{i}": str(int(angle)) if float(angle).is_integer() else str(angle) for i, angle in enumerate(angles, start=1)})
    return rows


def form_rows(definition: dict) -> list[dict]:
    """The form's rows as a setup names them: each section's rows with their help, the ply rows as one `angles` list."""
    sections = []
    for section in definition["sections"]:
        rows = []
        for field in section["fields"]:
            if field["key"].startswith("ply_") and field["key"] != "ply_thickness":
                if field["key"] == "ply_1":
                    rows.append({"key": "angles", "kind": "list of angles in degrees", "required": True,
                                 "help": "the fibre angle of each ply, bottom ply first, counted from the coupon's length axis, the direction it is "
                                         f"pulled: 0 = fibres along the pull. With symmetric = yes, list the lower half only. At most {ply_rows(definition)} entries."})
                continue
            row = {"key": field["key"], "label": field["label"], "kind": field["kind"], "required": bool(field.get("required")), "help": field.get("help") or ""}
            if field.get("default") is not None:
                row["default"] = field["default"]
            if field["kind"] == "list" and field.get("words"):
                row["one_of"] = field["words"]
            rows.append(row)
        sections.append({"section": section.get("title") or "", "rows": rows})
    return sections


def example_values(definition: dict) -> dict:
    """A setup that passes the check, on a public library material: an example to show the shape, never values to assume for an engineer."""
    tension = definition.get("tension", {})
    return {"filled_by": "<the engineer's name>", "date": "<today, YYYY-MM-DD>", "test": "unnotched tension", "standard": "none",
            "size_from": "<where the length, width and tabs come from, in the engineer's words>", "length": 250, "width": 25, "tab_length": 56,
            "angles": [45, 0, -45, 90], "symmetric": "yes", "library": "im7-8552", "G13": 4688.43, "G23": 3000.0,
            "control": tension.get("control", "displacement"), "value": tension.get("value", 1.0), "element_size": 2.0}


def setup_of(checklist: dict) -> dict:
    """The setup check as the tool reports it: what each passed item read, the items that did not pass with the rows to change, and
    which of those stop a solve."""
    items = checklist.get("items", [])
    return {"state": checklist.get("state"), "designation": checklist.get("designation"),
            # a full run's own items name this machine's programs and their paths: the preview needs neither, and the engineer is not told them
            "passed": {item["id"]: item.get("message") for item in items if item.get("state") == "pass" and item.get("id") not in RUN_ONLY},
            "not_passed": [{"id": item.get("id"), "label": item.get("label"), "state": item.get("state"), "message": item.get("message"),
                            **({"rows": item["rows"]} if item.get("rows") else {})}
                           for item in items if item.get("state") not in ("pass", "pending")],
            "not_judged": [item.get("id") for item in items if item.get("state") == "pending"],
            "problems": list(checklist.get("problems", [])),
            "blocking": [item["id"] for item in items if item.get("state") in ("fail", "missing") and item.get("id") not in RUN_ONLY],
            "full_run_only": [item["id"] for item in items if item.get("state") != "pass" and item.get("id") in RUN_ONLY]}


def as_read(found: dict) -> dict:
    """The coupon's card as the check read the rows: material, layup, size."""
    card = ((found.get("preview") or {}).get("coupon") or {}).get("card") or []
    return {"as_read": {row[0]: row[1] for row in card if isinstance(row, list) and len(row) == 2}} if card else {}


def sentences_of(explanation: dict) -> list[str]:
    """The package's sentences as the workspace page shows them: an aside about another program's viewer is cut (ADR-0091)."""
    return [VIEWER_ASIDE.sub(".", sentence) for sentence in explanation.get("sentences", [])]


# A design rule not met, by the situation the Layup agent's skills load on (the API's `laminate_checks.RULE_SITUATIONS`, ADR-0210 amendment 1)
RULE_SITUATIONS = {"balance": "unbalanced", "symmetry": "unsymmetric", "ten_percent": "few-directions", "in_a_row": "plies-in-a-row",
                   "drop_count": "ply-drop", "drop_ratio": "ply-drop", "drop_cover": "ply-drop"}


def said(result: dict) -> str:
    """A tool's answer as the client's model reads it: compact JSON, the numbers as the API wrote them."""
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))


def answer_of(summary: dict) -> dict:
    """The solve's answer as the package wrote it (ADR-0085): the verdict, the first ply to fail by each criterion in the gauge section
    where the coupon has one (the verdict names a criterion reached earlier outside it), where that section is read (ADR-0108: at least
    `stand_off` from each tab line, the same distance on every mesh), the loading and the reaction."""
    gauge = summary.get("fpf_gauge")
    verdict = summary.get("verdict")
    if isinstance(verdict, dict) and isinstance(verdict.get("outside_earlier"), dict):
        verdict = {**verdict, "outside_earlier": by_number(verdict["outside_earlier"])}
    table = gauge if gauge else summary.get("fpf")
    return {key: value for key, value in {
        "verdict": verdict,
        "first_ply_failure": {c: by_number(entry) for c, entry in table.items()} if isinstance(table, dict) else table,
        "first_ply_failure_basis": "the gauge section" if gauge else "the whole model" if table else None,  # no criterion, no place
        "gauge_section_read": summary.get("gauge_reading") if gauge or not table else None,
        "applied": summary.get("applied"), "reaction": summary.get("reaction"), "max_displacement": summary.get("max_displacement"),
    }.items() if value is not None}


def by_number(entry: Any) -> Any:
    """A first ply to fail with its element given by its own number, as the page, the working and result_values give it (ADR-0107
    amendment 5): the package's `element` is the element's place in the mesh's list, one less than its number (182 for Strip-1.183)."""
    if not isinstance(entry, dict) or "element" not in entry:
        return entry
    label = entry.get("label")
    return {**entry, "element": results.number_of(label)} if isinstance(label, str) else {k: v for k, v in entry.items() if k != "element"}


WING = argument("wing.read_wing", "wing")  # a wing file or the example, as the wing's tools take it, from the one tool list (ADR-0183)


def wing_text(wing: str) -> str:
    """A wing file's text, read from this machine: `example` is Anisotropy's own; any other is a .toml file by its path."""
    path = EXAMPLE_WING if wing.strip().lower() == "example" else Path(wing.strip()).expanduser()
    if path.suffix.lower() != ".toml":
        raise ToolError("A wing is given as a wing file (.toml) on this machine, by its full path, or as example for Anisotropy's example wing.")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ToolError(f"No wing file could be read at {path}: give its full path on this machine.") from exc
    if not text.strip() or len(text) > MAX_WING_FILE:
        raise ToolError(f"{path} is {'empty' if not text.strip() else 'larger than a wing file'}.")
    return text


REPAIR = ("The repair file (.toml) on this machine, by its full path, or example for Anisotropy's example of a flush stepped repair, or "
          "example-external for its example of a patch bonded on top")
MAX_REPAIR_FILE = 200_000  # characters, as the API takes a repair file's text
NOT_A_STRENGTH = ("The load at the adhesive's elastic limit is where the adhesive starts to yield, not the repair's strength: the adhesive "
                  "yields before it fails, and the hand calculation has no peel stress.")
LET_GO_NOT_A_STRENGTH = ("The load at which the bond lets go is what the slice carries in this model, not the repair's strength: the plies are "
                         "not checked for damage, and the load follows the fracture energies stated.")
STUDY_CUT_SHORT = "not known: a mesh's run did not finish, so its load is not known, nor how far the load may still move with the mesh"
PLIES_NOT_A_STRENGTH = ("The largest load held is what the slice carries in this model, not the repair's strength: plies parting from each "
                        "other are not followed, and the load follows the strengths and fracture energies stated. Give it with the spread a "
                        "finer run shows.")
JOB_ID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")  # a job's id as the API gives it


def study_shown(study: Any) -> Any:
    """A repair's study on several meshes as the client's model reads it: its spread and how far the load may still move (ADR-0141
    amendment 7), said as the page says them. Where a mesh's run was stopped before it found its mesh's load, what it held is not set
    beside the other meshes' loads, whatever an older report says (amendment 16)."""
    if not isinstance(study, dict):
        return study
    if any((mesh.get("ended") or "closed") != "closed" for mesh in study.get("meshes") or []):
        return {**study, "spread": STUDY_CUT_SHORT, "estimate": STUDY_CUT_SHORT}
    if isinstance(study.get("spread"), (int, float)):
        study = {**study, "spread": f"{100 * study['spread']:.2g} % of the load across the meshes"}
    estimate = study.get("estimate")
    if isinstance(estimate, dict):
        left = estimate.get("left")
        study = {**study, "estimate": (f"about {100 * left:.2g} % of the load on the finest mesh may still move with the mesh"
                                       if isinstance(left, (int, float)) else
                                       "the meshes do not close one way, so how far the load may still move is not known from them")}
    return study


def repair_text(repair: str) -> str:
    """A repair file's text, read from this machine: `example` and `example-external` are Anisotropy's own; any other is a .toml file
    by its path."""
    path = EXAMPLE_REPAIRS.get(repair.strip().lower()) or Path(repair.strip()).expanduser()
    if path.suffix.lower() != ".toml":
        raise ToolError("A repair is given as a repair file (.toml) on this machine, by its full path, or as example or example-external for "
                        "Anisotropy's two example repairs.")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ToolError(f"No repair file could be read at {path}: give its full path on this machine.") from exc
    if not text.strip() or len(text) > MAX_REPAIR_FILE:
        raise ToolError(f"{path} is {'empty' if not text.strip() else 'larger than a repair file'}.")
    return text


def four(value: Any) -> Any:
    """A tool's answer with every number as the repair's page prints it, to four significant figures: a client's model writes what it
    is given, and two programs that print the same result must agree to the digit (ADR-0136)."""
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, float):
        return float(f"{value:.4g}") if math.isfinite(value) else value
    if isinstance(value, dict):
        return {key: four(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [four(item) for item in value]
    return value


def hand_results(report: dict) -> dict:
    """The hand calculation of a repair as a client's model reads it: values picked out of the engine's report, never derived."""
    lap = report.get("lap") or {}
    answer = lap.get("answer")
    sizes = report.get("sizes") or {}
    found: dict[str, Any] = {"kind": report.get("kind"), "repair_width": sizes.get("repair_diameter"), "patch_width": sizes.get("patch_diameter"),
                             "plies_removed": sizes.get("plies_removed"), "plies_left_under_the_patch": sizes.get("plies_left"), "load": lap.get("load")}
    if not answer:
        return {**found, "bondline": "Not worked: the repair states no load per unit width."}
    peak = answer.get("peak_shear") or {}
    steps = [step.get("name") for step in lap.get("steps") or []]
    at = steps[peak["step"] - 1] if isinstance(peak.get("step"), int) and 0 < peak["step"] <= len(steps) else None  # as the page names it
    return {**found,
            "largest_bondline_shear": {"value": abs(peak["value"]) if peak.get("value") is not None else None, "at": at,
                                       "end": "inner end" if peak.get("end") == "end" else "outer end"},
            "elastic_limit_load": answer.get("elastic_limit_load", "Not given: the adhesive states no shear strength."),
            "patch_force_at_the_inner_end_of_each_step": dict(zip(steps, (answer.get("boundary_forces") or [])[1:], strict=False))}


def slice_results(solved: dict) -> dict:
    """A solved slice as a client's model reads it: the solve in one line, the largest shear and peel stress with their places, the
    loads at which the adhesive reaches its limits, the first ply and what comes first. The program and its mesh are left out."""
    report = solved.get("report") or {}
    bond = report.get("bond") or {}
    model = report.get("model") or {}
    return {"headline": solved.get("headline"), "load": report.get("load"),
            "largest_bondline_shear": bond.get("peak_shear"), "largest_peel_stress": bond.get("peak_peel"),
            "elastic_limit_load_in_shear": report.get("elastic_limit_load"),
            "load_at_the_peel_strength": report.get("peel_limit_load") if report.get("peel_limit_load") is not None else "Not judged: the adhesive states no peel strength.",
            "first_ply": report.get("first_ply") and {key: report["first_ply"].get(key) for key in ("name", "mode", "strength_ratio", "load")},
            "first_as_the_load_grows": report.get("first"), "cut_faces": model.get("cut_faces"),
            "note": "`r` is the distance from the repair's middle. Stresses in the adhesive are means over a short stretch of it, since a stress at "
                    "a corner grows as the mesh is refined. A ply is checked by maximum stress. The slice is elastic, so each load is the load "
                    "stated scaled: at the elastic limit load × shear strength / largest shear, at the peel strength load × peel strength / "
                    "largest peel, at the first ply load × its strength ratio; `working` writes each with the numbers put in."}


MINUS = "−"  # the minus sign the page prints (U+2212)
SUPERSCRIPT = str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻")
CLOSES = 1e-6  # a relation is written only when the report's values put in give the report's result to this, as on the page


def page_number(value: float, figures: int, thousands: bool) -> str:
    """A number as the page prints it (lib/number-format.ts): `figures` significant figures without trailing zeros, plain digits from
    0.001 up to a million and × 10ⁿ outside, a true minus sign; a result with thousands separated, as `shown` writes it."""
    if value == 0:
        return "0"
    rounded = float(f"{abs(value):.{figures}g}")
    if 1e-3 <= rounded < 1e6:
        text = f"{rounded:{',' if thousands else ''}.10f}".rstrip("0").rstrip(".")
    else:
        mantissa, exponent = f"{abs(value):.{figures - 1}e}".split("e")
        text = f"{mantissa if thousands else f'{float(mantissa):g}'} × 10{str(int(exponent)).translate(SUPERSCRIPT)}"
    return f"{MINUS}{text}" if value < 0 else text


def put_in(value: float) -> str:
    """A value put into a relation: six significant figures, as the page's working writes it (`given`, lib/model-working.ts)."""
    return page_number(value, 6, thousands=False)


def worked(value: float) -> str:
    """A relation's result: four significant figures, as the page's working writes it (`result`, lib/model-working.ts)."""
    return page_number(value, 4, thousands=True)


def closes(made: float, reported: float | None) -> bool:
    return reported is not None and math.isfinite(made) and abs(made - reported) <= CLOSES * max(abs(reported), 1e-12)


def in_sentence(name: str) -> str:
    """A name of the engine's inside a sentence, as the repair page writes it (`inSentence`, lib/repair.ts): "Ledge of step 2" is "the
    ledge of step 2"; a ply's name keeps no article."""
    text = name.replace("(-", f"({MINUS}")
    lower = text[:1].lower() + text[1:]
    return lower if text.startswith("The ") or re.match(r"(Laminate|Patch|Cover) ply ", text) else f"the {lower}"


FIRST_WORDS = {"adhesive": "the adhesive reaches its elastic limit in shear", "peel": "the bondline's peel stress reaches the peel strength",
               "ply": "a ply reaches a strength"}  # lib/repair.ts


def repair_working(report: dict, solved: dict | None, shear: float | None, peel: float | None) -> list[str]:
    """The working of the repair's limits, each relation with the report's numbers put in and the report's own result, in the page's
    words (`repairWorking`, lib/model-working.ts; ADR-0160): the solved slice's with the hand calculation's beside it, or the hand
    calculation's alone. A relation is written only when it closes, so no number here is ours. Empty when none closes."""
    answer = (report.get("lap") or {}).get("answer")
    load = (report.get("lap") or {}).get("load")
    if not answer or load is None or shear is None:
        return []
    units = report.get("units") or {}
    stress, force = unit_text(units.get("stress", "")), unit_text(units.get("force", ""))
    peak = answer.get("peak_shear") or {}
    hand_peak = abs(peak.get("value") or 0.0)
    hand = answer.get("elastic_limit_load") if hand_peak and closes(load * shear / hand_peak, answer.get("elastic_limit_load")) else None
    steps = (report.get("lap") or {}).get("steps") or []
    step = steps[peak["step"] - 1] if isinstance(peak.get("step"), int) and 0 < peak["step"] <= len(steps) else None
    place = f"at the {'outer' if peak.get('end') == 'start' else 'inner'} end of {in_sentence(step['name']) if step else 'the lap'}"
    lines: list[str] = []
    sliced = solved or {}
    bond = sliced.get("bond") or {}
    slice_peak = abs((bond.get("peak_shear") or {}).get("value") or 0.0)
    if (sliced and slice_peak and sliced.get("units", {}).get("force") == units.get("force") and sliced.get("units", {}).get("stress") == units.get("stress")
            and closes(sliced["load"] * shear / slice_peak, sliced.get("elastic_limit_load"))):
        n = sliced["load"]
        lines += [f"Largest shear in the solved slice: τmax {put_in(slice_peak)} {stress} under N {put_in(n)} {force}; the adhesive's shear "
                  f"strength τp {put_in(shear)} {stress}.",
                  f"Load at the adhesive's elastic limit: N τp / τmax = {put_in(n)} × {put_in(shear)} / {put_in(slice_peak)} = "
                  f"{worked(sliced['elastic_limit_load'])} {force}."]
        if hand is not None:
            lines.append(f"By hand: τmax {put_in(hand_peak)} {stress}, {place}; N τp / τmax = {put_in(load)} × {put_in(shear)} / {put_in(hand_peak)} = "
                         f"{worked(hand)} {force}.")
        others = False
        peak_peel, peel_limit = (bond.get("peak_peel") or {}).get("value"), sliced.get("peel_limit_load")
        if peel is not None and peak_peel and peak_peel > 0 and closes(n * peel / peak_peel, peel_limit):
            lines.append(f"Peel: N σp / σpeel = {put_in(n)} × {put_in(peel)} / {put_in(peak_peel)} = {worked(peel_limit)} {force}.")
            others = True
        ply = sliced.get("first_ply") or {}
        if ply.get("strength_ratio") is not None and closes(n * ply["strength_ratio"], ply.get("load")):
            lines.append(f"First ply, {in_sentence(ply.get('name', 'the ply'))}: N R = {put_in(n)} × {put_in(ply['strength_ratio'])} = {worked(ply['load'])} {force}.")
            others = True
        first = sliced.get("first") or {}
        if others and first.get("what") in FIRST_WORDS and first.get("load") is not None:
            lines.append(f"First as the load grows: {FIRST_WORDS[first['what']]}, at {worked(first['load'])} {force}.")
    elif hand is not None:
        lines += [f"Largest shear by hand: τmax {put_in(hand_peak)} {stress} under N {put_in(load)} {force}, {place}; the adhesive's shear strength "
                  f"τp {put_in(shear)} {stress}.",
                  f"Load at the adhesive's elastic limit: N τp / τmax = {put_in(load)} × {put_in(shear)} / {put_in(hand_peak)} = {worked(hand)} {force}."]
    return lines


def unit_text(label: str) -> str:
    """A unit as the page prints it (`unitText`, lib/wing.ts)."""
    return label.replace("*", "·").replace("^2", "²").replace("^3", "³")


LINEAR_PREVIEW = ("The setup asks for nonlinear geometry, and this preview is a linear solve. The plate's shape is followed only by a full run "
                  "on the page (Run analysis), in ten levels of the load; its answer differs from this one once the plate deflects by more "
                  "than about half its thickness, and it does not scale with the load.")
CRITERION_NAMES = {"max_stress": "Maximum stress", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu", "max_strain": "Maximum strain"}


def basis_line(criterion: str, chain: dict, first: str, chains: dict, basis: str | None) -> str:
    """The one line a working answer opens with (ADR-0107 amendment 4): the criterion and its factor, the ply and the place, the section
    it is read in and that it is a preview; and, when another criterion fails first, which and at what factor, so this one is never
    taken for the answer."""
    name = CRITERION_NAMES.get(criterion, criterion)
    line = f"{name}, factor {chain.get('factor')} on the applied loading: {chain.get('where')}, " \
           f"{'in the gauge section' if basis == 'gauge' else 'over the whole model'}, in the preview."
    if first != criterion and first in chains:
        line += f" {CRITERION_NAMES.get(first, first)} fails first, at a factor of {chains[first].get('factor')}."
    return line


def first_to_fail(summary: dict, basis: str | None, written: list[str]) -> str:
    """The criterion whose working the page shows when none is named: the answer's earliest, else the first written (ADR-0103)."""
    earliest = (summary.get("verdict") or {}).get("earliest") or summary.get("earliest_gauge" if basis == "gauge" else "earliest")
    return earliest if earliest in written else written[0]


def margin(value: float | None) -> float | None:
    """A margin as the wing page prints it: three decimals (ADR-0128)."""
    return None if value is None else round(value, 3)


def summary_shown(summary: dict | None) -> dict | None:
    """A preview's summary with its margins as the wing page prints them; every other value as the engine gave it."""
    if not summary:
        return summary
    governing = summary.get("governing")
    return {**summary, "lowest": {name: margin(value) for name, value in (summary.get("lowest") or {}).items()},
            "governing": governing and {**governing, "margin_ultimate": margin(governing.get("margin_ultimate"))}}


def shape_shown(shape: dict) -> dict:
    """A wing's shape as a client's model reads it: its sizes with their names, units and values, its ribs, spar caps, features and zones,
    and its notes; the digest stays with the page."""
    return {key: shape.get(key) for key in ("title", "units", "sizes", "ribs", "spar_caps", "features", "zones", "notes")}


MODE_STRENGTH = {"longitudinal tension": "F1t", "longitudinal compression": "F1c", "transverse tension": "F2t", "transverse compression": "F2c",
                 "in-plane shear": "F6"}  # the strength each failure mode of a ply is held to (the engine's failure.py)
MODE_STRESS = {"longitudinal tension": (0, "σ1", "tension along the fibres"), "longitudinal compression": (0, "σ1", "compression along the fibres"),
               "transverse tension": (1, "σ2", "tension across the fibres"), "transverse compression": (1, "σ2", "compression across the fibres"),
               "in-plane shear": (2, "τ12", "in-plane shear")}  # the stress of ply_stress each mode reads, in the wing page's words (lib/wing-chat.ts)


MODE_PLAIN = {"longitudinal tension": "F1t / σ1", "longitudinal compression": "F1c / (−σ1)", "transverse tension": "F2t / σ2",
              "transverse compression": "F2c / (−σ2)", "in-plane shear": "F6 / |τ12|"}  # R by maximum stress, as the page writes it
CRITERION_WORDS = {"max_stress": "maximum stress", "max_strain": "maximum strain", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu"}


def margin_text(value: float) -> str:
    """A margin as the wing page prints it: its sign and three decimals (`marginText`, lib/wing.ts)."""
    return f"{'+' if value >= 0 else MINUS}{abs(value):.3f}"


def wing_working(check: dict, plies: bool, report: dict, envelope: dict) -> list[str]:
    """The working of one check's lowest margin, each relation with the report's numbers put in, in the page's words (`wingWorking`,
    lib/model-working.ts; ADR-0160): the ply's stresses at limit load, R by maximum stress (or the engine's R, or the buckling ratio),
    and the margins. Written only when each relation closes, so no number here is ours. Empty when the margin does not close."""
    ratio, ms, ultimate = check.get("strength_ratio"), check.get("margin_ultimate"), envelope.get("ultimate_factor")
    if ratio is None or ms is None or not ultimate or not closes(ratio / ultimate - 1, ms):
        return []
    stress, lines = unit_text((report.get("units") or {}).get("stress", "")), []
    if plies:
        values = check.get("ply_stress")
        if not values:
            return []
        lines.append(f"The ply's stresses at limit load: σ1 {put_in(values[0])}, σ2 {put_in(values[1])}, τ12 {put_in(values[2])} {stress}.")
        mode = check.get("mode") or ""
        strength = next((s for s in (report.get("material") or {}).get("strengths") or [] if s.get("role") == MODE_STRENGTH.get(mode)), None)
        read = MODE_STRESS.get(mode)
        if envelope.get("criterion") == "max_stress" and read and strength and closes(strength["value"] / abs(values[read[0]]), ratio):
            lines.append(f"Strength ratio by maximum stress: R = {MODE_PLAIN[mode]} = {put_in(strength['value'])} / {put_in(abs(values[read[0]]))} = {worked(ratio)}.")
        else:
            criterion = CRITERION_WORDS.get(envelope.get("criterion") or "", envelope.get("criterion"))
            lines.append(f"Strength ratio{f' by {criterion}' if criterion else ''}: R = {worked(ratio)}.")
    else:
        lines.append(f"Buckling ratio at limit load: R = {put_in(ratio)}.")
    proof, at_proof = envelope.get("proof_factor"), check.get("margin_proof")
    proof_line = f"; at proof load R / {put_in(proof)} − 1 = {margin_text(at_proof)}" if proof and at_proof is not None and closes(ratio / proof - 1, at_proof) else ""
    lines.append(f"Margin at ultimate load: MS = R / {put_in(ultimate)} − 1 = {margin_text(ms)}{proof_line}.")
    return lines


def results_of(report: dict, wing: dict | None = None) -> dict:
    """The wing's hand calculation as a client's model reads it: the verdict, what governs and where, each check's lowest margin with its
    case and strength ratio, the largest tip deflection and twist, the design summary, the aeroelastic speeds and the cases waiting, and
    the factors and the criterion the margins are worked by (the wing's envelope), so the working of a margin can be written out
    (ADR-0160). Values are picked out of the report and the wing, never derived."""
    cases = report.get("cases") or []
    lowest = {}
    for case in cases:
        for name, check in (case.get("checks") or {}).items():
            ultimate = (check or {}).get("margin_ultimate")
            if ultimate is not None and (name not in lowest or ultimate < lowest[name]["margin_ultimate"]):
                lowest[name] = {"margin_ultimate": ultimate, "case": case["number"], "label": case["label"],
                                **{key: check.get(key) for key in ("member", "station", "ply_angle", "mode", "ply_stress", "strength_ratio")},
                                "margin_proof": check.get("margin_proof")}
    strengths = {s.get("role"): s for s in (report.get("material") or {}).get("strengths") or []}
    envelope = (wing or {}).get("envelope") or {}
    for name, found in lowest.items():  # the working on the engine's own numbers, then margins as the wing page prints them
        work = wing_working(found, name in ("skin plies", "spar plies"), report, envelope)
        found["margin_ultimate"], found["margin_proof"] = margin(found["margin_ultimate"]), margin(found["margin_proof"])
        held_to = strengths.get(MODE_STRENGTH.get(found.get("mode") or ""))  # the strength a ply check's mode is held to, as the report states it
        if found.get("ply_stress") and held_to:
            found["strength"] = {key: held_to.get(key) for key in ("role", "value", "basis", "page")}
        read = MODE_STRESS.get(found.get("mode") or "")
        if found.get("ply_stress") and read:  # the stress the mode reads, by size, in its words, as the wing page heads its answer (ADR-0159)
            index, symbol, words = read
            found["stress_nearest_its_strength"] = {"value": abs(found["ply_stress"][index]), "unit": (report.get("units") or {}).get("stress"),
                                                    "what": words, "symbol": symbol}
        found["working"] = work
    governing = report.get("governing")
    governing = governing and {**governing, "margin_ultimate": margin(governing.get("margin_ultimate"))}

    def largest(key: str) -> dict | None:
        top = max(cases, key=lambda c: abs(c.get(key) or 0.0), default=None)
        return None if top is None else {"value": top.get(key), "case": top["number"], "label": top["label"]}

    design = {key: value for key, value in (report.get("design") or {}).items() if key != "stretches"}
    material = report.get("material") or {}
    factors = {key: envelope.get(key) for key in ("ultimate_factor", "proof_factor", "criterion")} if envelope else None
    return {"wing": report.get("wing"), "units": report.get("units"), "passes": report.get("passes"), "cases_run": len(cases),
            "strengths": material.get("strength_basis"), "governing": governing, "lowest_by_check": lowest,
            "largest_tip_deflection": largest("tip_deflection"), "largest_tip_twist": largest("tip_twist"), "design": design,
            "aeroelastic": report.get("aeroelastic"), "cases_waiting": report.get("not_run"), "factors": factors,
            "note": "The hand calculation: the box between the spars as a thin-walled beam. Margins are at ultimate load; a margin is the strength "
                    "ratio over the factor (`factors`), less one: MS = R / ultimate_factor - 1, and at proof load R / proof_factor - 1. A ply check's "
                    "`ply_stress` is its governing ply's [stress along the fibres, across them, in-plane shear] at limit load in the stress unit, "
                    "negative in compression. `stress_nearest_its_strength` is the one of them its mode reads, by size and in words: the stress "
                    "nearest its strength, the one the part is judged by, though another of the three may be larger. By maximum stress R is that "
                    "mode's `strength` (its role, value, basis and report page; every strength in wing_strengths) over the size of that stress. A "
                    "buckling check's R is its buckling load over its load at limit load. `working` writes each relation with the numbers put in. Mass is one side of the wing, the box alone (no ribs). The finite element check is started from the wing page."}


def build(api: Api, form_path: Path = FORM, tools_path: Path = part_tools.LIST) -> MCPServer:
    """The server with its tools, asking `api`: the part agent's from the shared list (`part_tools`, ADR-0177), then the coupon's, the
    plate's, the wing's and the repair's below. The results and the parts it holds live as long as it does."""
    parts = part_tools.Parts()
    server = MCPServer("anisotropy", title="Anisotropy", instructions=INSTRUCTIONS, version="0.1.0",
                       tools=part_tools.registered(api, parts, tools_path))
    held = Results()

    def ask(call, *args):
        try:
            return call(*args)
        except ApiRefused as exc:
            raise ToolError(str(exc)) from exc

    def values_sent(values: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(values, dict) or not values:
            raise ToolError("values is the setup: an object of the coupon form's rows by key. Read describe_coupon_form for the rows.")
        # the form's version says which rows the keys mean; it is the form's, not a value of the coupon
        return {"form_version": form_definition(form_path)["form_version"], **values}

    def fields_of(result_id: str) -> dict:
        return held.of(result_id)["fields"]

    @server.tool(annotations=READS, structured_output=False)
    def list_materials() -> str:
        """The materials of Anisotropy's library, each with its dataset, the test environment its source measured it in (cold, room
        temperature, hot, or hot and wet after moisture uptake), its source's rights class, and whether a coupon setup can name it
        (the `library` row takes that id). Use material_values for a material's constants; for a part that runs hot and wet, name
        the dataset measured hot and wet."""
        definition = form_definition(form_path)
        on_form = {(entry["Id"], entry.get("Dataset")): entry for entry in definition.get("library", [])}
        listed = []
        for record in ask(api.get, "/v1/materials"):
            entry = on_form.get((record.get("material_id"), record.get("dataset_id")))
            listed.append({**record, "coupon_library": entry is not None,
                           **({"ply_thickness_given": entry.get("Ply thickness (mm)") is not None} if entry is not None else {})})
        return said({"materials": listed, "note": "A coupon setup names a material by material_id in its `library` row; only those with coupon_library true. "
                     "Where ply_thickness_given is false the setup must state ply_thickness."})

    @server.tool(annotations=READS, structured_output=False)
    def material_values(material_id: Annotated[str, Field(description="A material_id from list_materials, e.g. im7-8552")],
                        dataset: Annotated[str | None, Field(description="A dataset_id of that material; leave out for its primary dataset. "
                                                             "A material tested cold, hot or hot and wet has a dataset for each environment "
                                                             "(list_materials gives each one's environment)")] = None) -> str:
        """The values the engine would use for a library material, in SI units, each with the page of its source."""
        if not material_id.replace("-", "").replace("_", "").isalnum() or (dataset and not dataset.replace("-", "").replace("_", "").replace(".", "").isalnum()):
            raise ToolError("A material's id and a dataset's id are letters, digits and hyphens, as list_materials gives them.")
        return said(ask(api.get, f"/v1/materials/{material_id}" + (f"?dataset={dataset}" if dataset else "")))

    @server.tool(description=tool_list.words("materials.search_references"), annotations=ASKS, structured_output=False)
    def search_references(question: Annotated[str, Field(min_length=1, max_length=2000, description=tool_list.argument("materials.search_references", "question"))]) -> str:
        # the one shelf (ADR-0211): every page, the library's materials in words only and our own worked examples, ranked by words alone
        found = ask(api.post, "/v1/workspace/theory-sections", {"question": question, "about": "all", "limit": SHELF_SHOWN}).get("sections", [])
        return said({"question": question,
                     "results": [{"id": s["id"], "kind": SHELF_KINDS.get(s["id"].split(":", 1)[0], "page"), "from": f"{s['document']}, {s['title']}",
                                  "text": s["text"]} for s in found],
                     "how_to_answer": ("Answer from these results and name each one you rest on with its source. A material is described, never "
                                       "valued: its values come from material_values by its id. A worked example's numbers are the example's and "
                                       "a page's are the page's, never the project's: a project's numbers come from its own tools. A support's or a load's setup, "
                                       "or a finite element example's, is written for its example's own part: name the project's own walls, edges and "
                                       "holes from its part map. A worked repair example is a published repair: tell its method and what came out, name its report "
                                       "and printed page, and say that its numbers are at that source. " + (
                                           "" if found else "No result shares a word with this question: say that Anisotropy's pages do not hold it."))})

    @server.tool(description=tool_list.words("design.find_designs"), annotations=ASKS, structured_output=False)
    def find_designs(words: Annotated[str, Field(min_length=1, max_length=4000, description=tool_list.argument("design.find_designs", "words"))],
                     part_id: Annotated[str | None, Field(min_length=1, max_length=40, description=tool_list.argument("design.find_designs", "part_id"))] = None) -> str:
        # the design library's find (ADR-0214): a part read in this session is compared by its map, which stays on this machine but for
        # the request; nothing is drawn, applied or computed
        asked: dict[str, Any] = {"words": words}
        if part_id is not None:
            asked["part_map"] = parts.of(part_id)["map"]
        found = ask(api.post, "/v1/designs/find", asked).get("designs", [])
        return said({"designs": found,
                     "how_to_answer": ("Propose the closest design as a starting point, marked as proposed, and say why it was found. Each of "
                                       "its sizes is an example until the engineer states or confirms it: never present one as theirs. "
                                       + ("" if found else "No design is close: say so, and build the part from its own description."))})

    @server.tool(description=tool_list.words("memory.find_past_jobs"), annotations=ASKS, structured_output=False)
    def find_past_jobs(words: Annotated[str, Field(min_length=1, max_length=4000, description=tool_list.argument("memory.find_past_jobs", "words"))],
                       part_id: Annotated[str | None, Field(min_length=1, max_length=40, description=tool_list.argument("memory.find_past_jobs", "part_id"))] = None) -> str:
        # the find of the engineer's own closed jobs (ADR-0222 amendment 3): a part read in this session is compared by its map; the API
        # answers the signed-in owner's jobs alone and no value of a past result; nothing is set, solved or closed
        asked: dict[str, Any] = {"words": words}
        if part_id is not None:
            asked["part_map"] = parts.of(part_id)["map"]
        found = ask(api.post, "/v1/past-jobs/find", asked).get("jobs", [])
        return said({"jobs": found,
                     "how_to_answer": ("Name each past job you rest on, and say it was closed as verified and when (came_from). Offer its layups, "
                                       "supports and loads as a starting point, marked as proposed and never as applied: this part has its own "
                                       "sizes and loads and is solved itself. A past job's answer is never this part's: no strength ratio, "
                                       "displacement or margin of a past job is here, and one is never stated or estimated from a past job; say "
                                       "what limited the past part in words (governed), and that its values are on that job's own page. "
                                       + ("" if found else "No past job of yours is close: say so, and set the part up from its own description."))})

    @server.tool(description=tool_list.words("materials.solve_laminate"), annotations=READS, structured_output=False)
    def solve_laminate(material: Annotated[dict[str, Any], Field(description=tool_list.argument("materials.solve_laminate", "material"))],
                       layup: Annotated[list[float], Field(min_length=1, max_length=400, description=tool_list.argument("materials.solve_laminate", "layup"))],
                       loads: Annotated[dict[str, Any], Field(description=tool_list.argument("materials.solve_laminate", "loads"))],
                       report_units: Annotated[Literal["SI", "mm-MPa", "US", "psi"], Field(description=tool_list.argument("materials.solve_laminate", "report_units"))],
                       ply_thickness: Annotated[dict[str, Any] | None, Field(description=tool_list.argument("materials.solve_laminate", "ply_thickness"))] = None,
                       layup_notation: Annotated[str | None, Field(max_length=120, description=tool_list.argument("materials.solve_laminate", "layup_notation"))] = None,
                       f12_star: Annotated[float | None, Field(description=tool_list.argument("materials.solve_laminate", "f12_star"))] = None,
                       delta_T: Annotated[dict[str, Any] | None, Field(description=tool_list.argument("materials.solve_laminate", "delta_T"))] = None) -> str:
        sent = {"material": material, "layup": layup, "loads": loads, "report_units": report_units,
                **{key: value for key, value in (("ply_thickness", ply_thickness), ("layup_notation", layup_notation), ("f12_star", f12_star),
                                                 ("delta_T", delta_T)) if value is not None}}
        found = ask(api.post, "/v1/laminates/solve", sent)
        # what the agent reads (ADR-0210): the answer in words, its facts, the answer's own checks and the skills they load; the engine's
        # full results and the solved case stay with the API
        return said({"answer": found.get("prose"), "units": found.get("units"), "facts": found.get("facts"), "checks": found.get("checks", []),
                     "situations": found.get("situations", []), "skills": found.get("skills", []),
                     "material": (found.get("material") or {}).get("name") if isinstance(found.get("material"), dict) else None,
                     "note": "Open with any check that warns or fails, in its words, then answer; say each skill's Say line filled from these "
                             "numbers. Plies count from the bottom face; angles from x to the fibres."})

    @server.tool(annotations=READS, structured_output=False)
    def describe_coupon_form() -> str:
        """The rows a coupon setup is made of: each row's key, what it means, whether it is required, its choices and its default; which
        tests this API offers; and an example. Read it once before check_setup or solve_coupon."""
        definition = form_definition(form_path)
        every = bool(ask(api.get, "/v1/coupon-tests").get("all"))
        enabled = definition.get("enabled", {})
        return said({
            "form_version": definition["form_version"],
            "offered": "Every test of the form." if every else enabled.get("offered", ""),
            "tests_offered": next((r["one_of"] for s in form_rows(definition) for r in s["rows"] if r["key"] == "test"), []) if every else enabled.get("tests", []),
            "symmetric_layups_only": False if every else bool(enabled.get("symmetric_only")),
            "units": {"default": definition.get("units"), "systems": {name: system.get("words") for name, system in (definition.get("unit_systems") or {}).items()},
                      "note": "every number of a setup is in the unit system its `units` row names; results come back in the same units"},
            "sections": form_rows(definition),
            "materials": "the `library` row takes a material_id that list_materials marks coupon_library; or give the own_* rows with a source",
            "example": example_values(definition),
            "example_note": "The example shows the shape of a setup. Its numbers are an example's, not defaults: use them only when the engineer "
                            "asks for an example or tells you to choose, and then say which values you chose.",
        })

    @server.tool(annotations=ASKS, structured_output=False)
    def check_setup(values: Annotated[dict[str, Any], Field(description=tool_list.argument("coupon_plate.check_setup", "values"))]) -> str:
        """Judge a coupon setup without solving it: item by item (units, geometry, material, laminate, constraints, load, mesh), as the
        full run would judge it, with the rows to change where an item fails."""
        found = ask(api.post, "/v1/coupon-jobs/check", {"values": values_sent(values)})
        return said({"setup": setup_of(found.get("checklist") or {}), **as_read(found)})

    def setup_sent(setup: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(setup, dict) or not isinstance(setup.get("form"), dict) or not setup["form"]:
            raise ToolError("setup is the model as the workspace keeps it: {\"form\": the rows by key, each as text, \"plate\": its supports, "
                            "loads and regions}. A new plate's lists are empty.")
        plate = setup.get("plate") if isinstance(setup.get("plate"), dict) else {}
        return {"form": {key: str(value) for key, value in plies_as_rows(setup["form"]).items() if value is not None},
                "plate": {key: plate.get(key) or [] for key in ("supports", "loads", "regions")}}

    @server.tool(annotations=READS, structured_output=False)
    def read_plate(setup: Annotated[dict[str, Any], Field(description=PLATE_SETUP)]) -> str:
        """Read a plate as the workspace reads it: its units and size, every region it can be held and loaded on with where it lies and
        whether it is an end (across the width, where a pull along the plate acts) or a side (along the length), and what is held and
        loaded, one line each. The rows as written: nothing is computed."""
        return said(ask(api.post, "/v1/workspace/setup", {"content": setup_sent(setup)}))

    @server.tool(annotations=READS, structured_output=False)
    def preview_plate_change(setup: Annotated[dict[str, Any], Field(description=PLATE_SETUP)],
                             changes: Annotated[list[PlateChange], Field(min_length=1, max_length=24, description=tool_list.argument("coupon_plate.preview_plate_change", "changes"))]) -> str:
        """Preview changes to a plate's supports, loads or rows, never applied: every change is made on a copy, or none, with the reason
        for each refused one. Returns the lines of what changed, the setup after, and its values for check_setup and solve_coupon."""
        sent = [change.model_dump(exclude_none=True) for change in changes]
        found = ask(api.post, "/v1/workspace/setup-changes", {"content": setup_sent(setup), "changes": sent})
        return said({"ok": found.get("ok"), "done": found.get("done"), "refused": found.get("refused"), "applied": False,
                     "setup_after": found.get("content"), "values": found.get("values"), "held": (found.get("setup") or {}).get("held"),
                     "loaded": (found.get("setup") or {}).get("loaded"),
                     "note": "Nothing is applied. With ok false nothing was changed: say each refusal's reason. The engineer applies a change "
                             "on the workspace page; values are the plate as changed, for check_setup or solve_coupon."})

    @server.tool(annotations=ASKS, structured_output=False)
    def read_shape(setup: Annotated[dict[str, Any], Field(description=SHAPE_SETUP)]) -> str:
        """Read a coupon's or a plate's shape as CAD makes it: each size with the names it is asked by, its unit and its value, or the size
        the standard or the software chose for a blank one with its reason; the features it may have and which it has; the zones its plies
        fill; the standard's own coupon sizes; and what the analysis's setup check says about the shape. Nothing is computed or kept."""
        return said(ask(api.post, "/v1/workspace/shape", {"content": setup_sent(setup)}))

    @server.tool(annotations=ASKS, structured_output=False)
    def preview_shape_change(setup: Annotated[dict[str, Any], Field(description=SHAPE_SETUP)],
                             changes: Annotated[list[ShapeChange], Field(min_length=1, max_length=24, description=tool_list.argument("coupon_plate.preview_shape_change", "changes"))]) -> str:
        """Preview changes to a coupon's or a plate's shape, never applied: a size set, scaled or added to (the analysis works the new size
        out), or a feature turned on or off, every change made on a copy or none, with the reason for each refused one. Returns the lines
        of what changed, what the setup check says about the shape after (judged), the shape after, and the setup after."""
        sent = [change.model_dump(exclude_none=True) for change in changes]
        found = ask(api.post, "/v1/workspace/shape-changes", {"content": setup_sent(setup), "changes": sent})
        return said({"ok": found.get("ok"), "done": found.get("done"), "refused": found.get("refused"), "applied": False,
                     "judged": found.get("judged"), "shape_after": found.get("shape"), "setup_after": found.get("content"),
                     "note": "Nothing is applied. With ok false nothing was changed: say each refusal's reason. judged fail: the part cannot be "
                             "drawn as changed, say its reason; incomplete: nothing is wrong with the sizes, and the whole part is checked "
                             "once its plies or supports are set. The engineer applies a change on the workspace page."})

    @server.tool(annotations=ASKS, structured_output=False)
    def solve_coupon(values: Annotated[dict[str, Any], Field(description=tool_list.argument("coupon_plate.solve_coupon", "values"))]) -> str:
        """Check a coupon setup and, when nothing blocks, solve it as a preview. Returns the answer (which ply fails first, by which
        criterion, where, and at what multiple of the applied loading), the setup as it was read, the package's own sentences, and a
        result_id to ask further questions with. A preview: no mesh study, no check by a second solver, no report."""
        found = ask(api.post, "/v1/coupon-jobs/live", {"values": values_sent(values)})
        setup = setup_of(found.get("checklist") or {})
        fields = found.get("fields")
        if not fields:
            return said({"solved": False, "setup": setup, **as_read(found),
                         "note": "Nothing was solved: the setup items named in `blocking` do not pass. Their messages and rows say what to change."})
        explanation = found.get("explanation") or {}
        result_id = held.keep({"fields": fields, "explanation": explanation, "designation": found.get("designation")})
        # a preview is a linear solve whatever the setup asks (ADR-0142): a plate's shape is followed only by a full run on the page
        linear = {"note": LINEAR_PREVIEW} if values.get("nonlinear_geometry") is True else {}
        return said({"solved": True, "result_id": result_id, "kind": PREVIEW, "seconds": found.get("seconds"),
                     "coupon": fields.get("coupon"), "setup": setup, **as_read(found),
                     "answer": answer_of(fields.get("summary") or {}), "sentences": sentences_of(explanation),
                     "can_be_asked": results.offer(fields), **linear})

    @server.tool(annotations=READS, structured_output=False)
    def result_values(
        result_id: Annotated[str, Field(description=tool_list.argument("coupon_plate.result_values", "result_id"))],
        element: Annotated[int, Field(description=tool_list.argument("coupon_plate.result_values", "element"))],
        plies: Annotated[list[int] | None, Field(description=tool_list.argument("coupon_plate.result_values", "plies"))] = None,
        quantities: Annotated[list[Quantity] | None, Field(description=tool_list.argument("coupon_plate.result_values", "quantities"))] = None,
    ) -> str:
        """The stresses and strains of one element, ply by ply, in each ply's fibre axes, as the solve stored them, with what each failure
        criterion says of that ply there. S11, S22, S12: stress along the fibres, across them, and in-plane shear. E11, E22, E12: the strains.
        S13, S23: a shell's shear through the thickness in the fibre axes. SX, SY, SXY, SXZ, SYZ: the same ply's stress in the laminate axes
        x and y, which do not turn with the ply; a drawing's or a paper's τxz is SXZ, never S13 or S23."""
        try:
            return said(results.values_at(fields_of(result_id), element, plies, list(quantities) if quantities else None))
        except results.NotInResult as exc:
            raise ToolError(str(exc)) from exc

    @server.tool(annotations=READS, structured_output=False)
    def result_extreme(
        result_id: Annotated[str, Field(description=tool_list.argument("coupon_plate.result_extreme", "result_id"))],
        quantities: Annotated[list[Quantity], Field(min_length=1, description=tool_list.argument("coupon_plate.result_extreme", "quantities"))],
        sense: Annotated[Literal["largest", "smallest", "magnitude"], Field(description=tool_list.argument("coupon_plate.result_extreme", "sense"))] = "magnitude",
        region: Annotated[str, Field(description=tool_list.argument("coupon_plate.result_extreme", "region"))] = "default",
        plies: Annotated[list[int] | None, Field(description=tool_list.argument("coupon_plate.result_extreme", "plies"))] = None,
    ) -> str:
        """Where a stress or a strain is largest: the value, its ply and element, the plies tied at that value, and each ply's own extreme.
        A stored value is picked out; nothing is averaged or derived."""
        try:
            return said(results.extremes(fields_of(result_id), list(quantities), sense, region, plies))
        except results.NotInResult as exc:
            raise ToolError(str(exc)) from exc

    @server.tool(annotations=ASKS, structured_output=False)
    def explain_result(result_id: Annotated[str, Field(description=tool_list.argument("coupon_plate.explain_result", "result_id"))],
                       question: Annotated[str, Field(min_length=1, max_length=2000, description=tool_list.argument("coupon_plate.explain_result", "question"))]) -> str:
        """What to answer a question of why from: the result's fact sheet (the numbers the engine computed), the package's own sentences,
        and the sections of Anisotropy's theory pages the question's words find, with their text. Answer only from these, and name the section."""
        result = held.of(result_id)
        facts = result["explanation"].get("facts") or {}
        sections = ask(api.post, "/v1/workspace/theory-sections", {"question": question}).get("sections", [])
        return said({"question": question, "facts": facts, "sentences": sentences_of(result["explanation"]),
                "theory": [{"id": s["id"], "from": f"{s['document']}, {s['title']}", "text": s["text"]} for s in sections],
                "how_to_answer": ("Answer from the facts and the theory sections alone, and name the section the reason rests on. Every number in the "
                                  "answer is one of the facts. " + ("" if sections else "No section of the theory pages shares a word with this question: "
                                  "say that Anisotropy's pages do not hold this reason, and answer from the facts alone."))})

    def wing_answer(wing: str) -> dict:
        return ask(api.post, "/v1/wings/analyze", {"toml": wing_text(wing)})

    @server.tool(annotations=ASKS, structured_output=False)
    def read_wing(wing: Annotated[str, Field(description=WING)]) -> str:
        """The wing as the engine reads its file: its title, units, geometry, material and the strengths' basis, each part's half stack
        (the outer half of a symmetric laminate; a sandwich's is one face) and its zones along the span, the design rule limits and the
        flight envelope. Read it to say what the wing is before answering about it."""
        found = wing_answer(wing)
        return said({"wing": found.get("wing"), "note": "A half stack lists the plies from the outside in; the other half mirrors it. A zone is a stretch "
                     "of the half span, start and end as fractions from the root, with its own half stack; outside its zones a part has its own."})

    @server.tool(annotations=ASKS, structured_output=False)
    def wing_results(wing: Annotated[str, Field(description=WING)]) -> str:
        """The wing's hand calculation: whether it passes the flight cases run, what governs and where, each check's lowest margin at
        ultimate load with its case and place and, for a ply check, its ply's stresses at limit load, the largest tip deflection and twist,
        the mass and stiffness, the first bending frequency, divergence and aileron reversal, and the cases that wait for inputs. Margins
        are on the strengths wing_strengths lists."""
        found = wing_answer(wing)
        return said(results_of(found["report"], found.get("wing")))

    @server.tool(annotations=ASKS, structured_output=False)
    def wing_rules(wing: Annotated[str, Field(description=WING)],
                   part: Annotated[Literal["skin", "spar", "cap", "rib"] | None, Field(description=argument("wing.wing_rules", "part"))] = None) -> str:
        """The design rules judged on each layup of the wing and at each ply drop along the span: the 10 % rule, plies of one angle in a
        row, balance, symmetry, plies ending at one place, the ply drop ratio and the outside ply over the drop, each met or not with the
        wing's own sentence, and the limits the wing sets."""
        answer = wing_answer(wing)
        report = answer["report"]
        rules = [rule for rule in report.get("rules", []) if part is None or rule.get("part") == part]
        # the Layup agent's skills for the rules shown that are not met (ADR-0210 amendment 1)
        names = {RULE_SITUATIONS.get(rule.get("rule")) for rule in rules if not rule.get("met", True)}
        skills = [{k: v for k, v in skill.items() if k != "on"} for skill in answer.get("skills", []) if names & set(skill.get("on", []))]
        return said({"limits": report.get("rule_limits"), "rules": rules, "skills": skills,
                     "note": "A rule not met is a warning: no margin changes with it. The limits are the wing file's [design_rules], or the defaults "
                             "(10 %, 4 in a row, 20 to 1, 2 per place); `span` is the stretch a layup holds over and `at` a ply drop's place, as "
                             "fractions of the half span." + ("" if rules else " No rule of this part: the wing has no such part, or no ply drop.")})

    @server.tool(annotations=ASKS, structured_output=False)
    def wing_strengths(wing: Annotated[str, Field(description=WING)]) -> str:
        """The ply strengths the wing's margins use: the material, the basis (B-basis from the material's public qualification report, or
        test means, which are not design values), the dataset, the report, and each strength in the file's stress unit with its basis
        (B-basis or B-estimate), its value in the report's unit and the report's page and link. Every part uses the one ply material."""
        report = wing_answer(wing)["report"]
        return said({"material": report.get("material"), "stress_unit": (report.get("units") or {}).get("stress"),
                     "roles": {"F1t": "tension along the fibres", "F1c": "compression along the fibres", "F2t": "tension across the fibres",
                               "F2c": "compression across the fibres", "F6": "in-plane shear"},
                     "note": "A B-estimate is the report's basis number from data that do not meet every statistical requirement; it is used where the "
                             "report recommends no value. Room temperature, dry: hot and wet strengths are not worked."})

    @server.tool(annotations=ASKS, structured_output=False)
    def search_wing_references(question: Annotated[str, Field(min_length=1, max_length=2000,
                                                              description=argument("wing.search_wing_references", "question"))]) -> str:
        """The sections of Anisotropy's pages a question's words find: the wing's theory and three reference pages written in our own
        words, design rules for laminates, the test methods behind a strength and allowables, each section ending with its sources. For
        why, how, a rule's purpose, a test method or a basis. A section explains; its numbers are not the wing's."""
        sections = ask(api.post, "/v1/workspace/theory-sections", {"question": question, "about": "wing", "limit": 3}).get("sections", [])
        return said({"question": question, "sections": [{"id": s["id"], "from": f"{s['document']}, {s['title']}", "text": s["text"]} for s in sections],
                     "how_to_answer": ("Explain from these sections and name the one you rest on. A number about the wing, a rule's limit or a strength "
                                       "comes from wing_results, wing_rules or wing_strengths, never from a section. " + ("" if sections else
                                       "No section shares a word with this question: say that Anisotropy's pages do not hold it."))})

    @server.tool(annotations=ASKS, structured_output=False)
    def preview_wing_change(
        wing: Annotated[str, Field(description=WING)],
        action: Annotated[Literal["add_plies", "remove_plies"], Field(description=argument(PREVIEW_PLIES, "action"))],
        part: Annotated[Literal["skin", "spar", "spar_caps"], Field(description=argument(PREVIEW_PLIES, "part"))],
        angle: Annotated[float, Field(ge=-90, le=180, description=argument(PREVIEW_PLIES, "angle"))],
        count: Annotated[int, Field(ge=2, le=40, description=argument(PREVIEW_PLIES, "count"))],
        start: Annotated[float, Field(ge=0, lt=1, description=argument(PREVIEW_PLIES, "start"))] = 0.0,
        end: Annotated[float, Field(gt=0, le=1, description=argument(PREVIEW_PLIES, "end"))] = 1.0,
        placement: Annotated[Literal["beside", "middle"], Field(description=argument(PREVIEW_PLIES, "placement"))] = "beside",
    ) -> str:
        """Preview a change of plies on the wing, never applied: the engine makes it on a copy of the wing file (splitting the part into
        zones where it covers a stretch) and works the wing as it is and as changed. Returns the change in one sentence with the stacks it
        gives, the summary before and after (the lowest margin and where, each check's lowest margin, mass, tip deflection, first bending
        frequency, the strengths' basis), the design rules of the part changed, and the part's table as changed."""
        change = {"action": action, "part": part, "angle": angle, "count": count, "start": start, "end": end, "placement": placement}
        found = ask(api.post, "/v1/wings/changes", {"toml": wing_text(wing), "change": change})
        return said({"words": found.get("words"), "before": summary_shown(found.get("before")), "after": summary_shown(found.get("after")),
                     "units": found.get("units"), "rules": found.get("rules"), "table_as_changed": (found.get("wing") or {}).get(part),
                     "applied": False, "note": "Nothing is applied. The engineer applies it with Apply on the wing page, or by changing the wing file "
                                               "themselves. Margins are at ultimate load, on the strengths' basis each summary names."})

    def repair_sent(repair: str) -> dict:
        return {"toml": repair_text(repair)}

    def repair_standing(found: dict) -> dict:
        """The hand calculation judged by its own checks (ADR-0208), with a note only when the Repair agent's skills load on it."""
        standing = found.get("standing")
        if not isinstance(standing, dict):
            return {}
        shown = {"standing": {key: standing.get(key) for key in ("checks", "situations", "trusted", "skills") if key in standing}}
        if standing.get("skills"):
            shown["standing_note"] = ("Open with the standing: say each check that warns in its own words before any number. Its skills are "
                                      "the Repair agent's rules for situations this repair is in (ADR-0208): follow each, and say what its Say "
                                      "line says, filled from this answer's own numbers and names, never one of your own; offer a run or a sweep, "
                                      "never start one or change the repair unasked.")
        return shown

    @server.tool(annotations=ASKS, structured_output=False)
    def read_repair(repair: Annotated[str, Field(description=REPAIR)]) -> str:
        """The repair as the engine reads its file: its kind (flush in a stepped cut, or a patch bonded on top), units, the laminate and
        its layup, the damage, the steps, the patch, the cover plies, the adhesive, the panel and the load, with the sizes they work out
        to (the depth of the cut, the plies removed and left, the patch's and the repair's width). Read it to say what the repair is."""
        found = ask(api.post, "/v1/repairs/analyze", repair_sent(repair))
        report = found.get("report") or {}
        return said(four({"repair": found.get("repair"), "kind": report.get("kind"), "units": report.get("units"), "sizes": report.get("sizes"),
                          "patch_layup": report.get("patch_layup"), "solve_still_needs": [need.get("words") for need in found.get("needs") or []],
                          **repair_standing(found),
                          "note": "Layups are listed from the bottom face up; the patch's from the deepest ply up (from the laminate upward for a patch "
                                  "bonded on top). Lengths, stresses and the load per unit width are in the file's own units."}))

    @server.tool(annotations=ASKS, structured_output=False)
    def repair_results(repair: Annotated[str, Field(description=REPAIR)],
                       solve: Annotated[bool, Field(description="true also solves the slice through the repair (a few seconds): the peel stress, each "
                                                                "ply's check and what reaches its limit first. Leave false for the hand calculation alone")] = False) -> str:
        """The repair's bondline worked by hand: the largest shear stress in the adhesive under the load stated, the step and the end it is
        at, the force the patch carries at the inner end of each step, and the load at which the adhesive reaches its elastic limit in
        shear. With solve, the solved slice beside it: the largest shear and peel stress and where, the first ply to reach a strength, and
        which comes first as the load grows; the adhesive's two strengths; and the working, each limit's relation with the numbers put in
        as the repair's page writes it (ADR-0160). None of these is the repair's strength or a failure load."""
        sent = repair_sent(repair)
        found = ask(api.post, "/v1/repairs/analyze", sent)
        report = found.get("report") or {}
        adhesive = (found.get("repair") or {}).get("adhesive") or {}
        answer = four({**repair_standing(found), "by_hand": hand_results(report), "units": report.get("units"),
                       "adhesive_strengths": {"shear": adhesive.get("shear_strength"), "peel": adhesive.get("peel_strength")},
                       "not_a_strength": NOT_A_STRENGTH})
        solved = None
        if solve:
            try:
                solved = api.post("/v1/repairs/solve", {**sent, "cut_faces": "open"})
                answer["solved_slice"] = four(slice_results(solved))
            except ApiRefused as exc:
                answer["solved_slice"] = {"not_solved": str(exc)}
        else:
            answer["solved_slice"] = "Not asked for: call again with solve true for the peel stress, the plies and what comes first."
        answer["working"] = repair_working(report, (solved or {}).get("report"), adhesive.get("shear_strength"), adhesive.get("peel_strength")) or (
            "Not written: the repair states no load per unit width or no shear strength of its adhesive.")
        return said(answer)

    @server.tool(annotations=ASKS, structured_output=False)
    def preview_repair_change(
        repair: Annotated[str, Field(description=REPAIR)],
        action: Annotated[Literal["set", "add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps"], Field(description=(
            "set: one quantity to a value. add_steps, remove_steps: count steps more or fewer. set_steps: the number of steps is count. "
            "regroup: the same plies in steps of count plies each. regroup_steps: the same plies cut in count steps"))],
        quantity: Annotated[Literal["step_length", "bondline", "load", "damage", "cover_overlap", "patch_overlap"] | None, Field(description=(
            "For set: step_length, bondline (the adhesive's thickness), load (per unit width), damage (its diameter), cover_overlap "
            "(a flush repair's cover plies) or patch_overlap (a patch bonded on top)"))] = None,
        value: Annotated[float | None, Field(description="For set: the value, as the engineer wrote it")] = None,
        unit: Annotated[str | None, Field(max_length=20, description="The unit the engineer wrote the value in (mm, in, N/mm, lb/in, ...); leave out "
                                                                     "when none was written and the file's own unit is meant. Never convert")] = None,
        count: Annotated[int | None, Field(ge=1, le=40, description="For the steps' actions: how many steps, or plies per step for regroup")] = None,
        angles: Annotated[list[float] | None, Field(max_length=40, description="For add_steps or set_steps where the patch's plies are listed: the "
                                                                                "angles of a new step's plies, in degrees")] = None,
    ) -> str:
        """Preview one change to the repair, never applied: the engine makes it on a copy of the repair file and works the repair by hand
        as it is and as changed. Returns the change in one sentence and, before and after, the steps, the repair's width, the load, the
        largest shear stress in the adhesive and where, and the load at the adhesive's elastic limit."""
        change = {key: value_ for key, value_ in {"action": action, "quantity": quantity, "value": value, "unit": unit, "count": count,
                                                   "angles": angles}.items() if value_ is not None}
        found = ask(api.post, "/v1/repairs/changes", {**repair_sent(repair), "change": change})
        return said(four({"words": found.get("words"), "before": found.get("before"), "after": found.get("after"), "units": found.get("units"),
                          "applied": False, "not_a_strength": NOT_A_STRENGTH,
                          "note": "Nothing is applied. The engineer applies it with Apply on the repair's page, or by changing the repair file "
                                  "themselves. The numbers are the hand calculation's: the solved slice is asked for with repair_results."}))

    @server.tool(annotations=ASKS, structured_output=False)
    def sweep_repair(
        repair: Annotated[str, Field(description=REPAIR)],
        quantity: Annotated[Literal["step_length", "bondline", "cover_overlap", "patch_overlap", "steps"], Field(description=(
            "What is varied: step_length, bondline (the adhesive's thickness), cover_overlap, patch_overlap, or steps (the same plies cut in "
            "every number of steps that divides them)"))],
        start: Annotated[float | None, Field(gt=0, description="The range's first value, with end; leave both out for a fifth of the value to twice it")] = None,
        end: Annotated[float | None, Field(gt=0, description="The range's last value")] = None,
        unit: Annotated[str | None, Field(max_length=20, description="The unit the range was written in; leave out for the file's own")] = None,
        load: Annotated[float | None, Field(gt=0, description="The load per unit width the adhesive is to stay elastic at, when the engineer names "
                                                               "one: the sweep then picks the smallest repair that does")] = None,
        load_unit: Annotated[str | None, Field(max_length=20, description="The unit the load was written in (N/mm, lb/in, ...); leave out for the file's own")] = None,
    ) -> str:
        """Work the repair by hand at every value of one quantity, about 25 of them: each row is a whole repair, with its width, its largest
        shear stress in the adhesive and the load at the adhesive's elastic limit. With a load, the pick is the smallest repair whose
        adhesive is still elastic at it (the nearest to the repair as it stands when the quantity leaves the width alone), and that pick is
        solved as a slice: `check` says what the slice gives and whether it holds the pick. Nothing is applied."""
        sweep = {key: value for key, value in {"quantity": quantity, "start": start, "end": end, "unit": unit, "load": load,
                                               "load_unit": load_unit}.items() if value is not None}
        found = ask(api.post, "/v1/repairs/sweeps", {**repair_sent(repair), "sweep": sweep})
        rows = [{"value": row.get("value"), "refused": row["refused"]} if row.get("refused") is not None else
                {key: row.get(key) for key in ("value", "steps", "plies_per_step", "repair_diameter", "peak_shear", "elastic_limit_load", "elastic", "current")
                 if row.get(key) is not None} for row in found.get("rows") or []]
        pick = found.get("pick")
        check = found.get("check")
        return said(four({"answer": found.get("answer"), "check": check and {key: check.get(key) for key in ("state", "holds", "close", "words", "needs") if check.get(key) is not None},
                          "cautions": found.get("cautions"), "swept": found.get("words"), "quantity": found.get("quantity"), "units": found.get("units"),
                          "load_stated": found.get("load"), "load_named": found.get("target"), "pick": None if pick is None else rows[pick], "rows": rows,
                          "applied": False,
                          "note": "Every row is the hand calculation's, under the load the repair states; `elastic` says whether the adhesive is still "
                                  "elastic at the load named. The pick is the model's answer, not a design: give `answer`, `check` and `cautions` as "
                                  "written. Nothing is applied."}))

    def bond_shown(found: dict) -> dict:
        """A followed bond as the client's model reads it: the run's own line, where it first softens, where it lets go, the checks."""
        report = found.get("report") or {}
        model = report.get("model") or {}
        basis = (f"Our own solver of the slice through the repair's middle: {model.get('elements')} eight-node elements, the bond as "
                 f"{model.get('pairs')} pairs that soften and part by the adhesive's two strengths and two fracture energies as stated, the "
                 "plies elastic.")
        return four({"headline": found.get("headline"), "units": report.get("units"), "onset": report.get("onset"), "let_go": report.get("let_go"),
                     "largest": report.get("largest"), "ended": report.get("ended"), "checks": report.get("checks"), "basis": basis,
                     "applied": False, "not_a_strength": LET_GO_NOT_A_STRENGTH})

    @server.tool(annotations=ASKS, structured_output=False)
    def follow_repair_bond(repair: Annotated[str, Field(description=REPAIR)]) -> str:
        """Follow the repair's bond past the adhesive's elastic limit until it lets go, in our own solver of the slice (about ten
        seconds, at most two minutes): the load where the bond first softens and where, the load at which it lets go in this model
        with how much of it had softened and parted, and the checks of the model. Only when the engineer asks what happens past the
        elastic limit (where the bond softens, lets go or fails); the elastic limit load is repair_results' own answer. The plies
        are not checked for damage, so the load at which it lets go is not the repair's strength. Nothing is applied."""
        return said(bond_shown(ask(api.post, "/v1/repairs/bond", repair_sent(repair))))

    def plies_shown(found: dict) -> dict:
        """A ply run as it stands, as the client's model reads it: its state and stage, then once done the run's own line, the loads
        held and not held, what first softened, what had failed at the largest load held, and the spread on finer meshes."""
        shown: dict[str, Any] = {key: found.get(key) for key in ("job_id", "state", "stage", "stages_done", "stages", "finer", "message")
                                 if found.get(key) not in (None, [])}
        report = found.get("report")
        if found.get("state") == "done" and report:
            load, study, model = dict(report.get("load") or {}), report.get("study"), report.get("model") or {}
            apart = load.pop("spread", None)  # a fraction of the load held: said as a percentage, as the page says it
            if isinstance(apart, (int, float)):
                load["apart"] = f"{100 * apart:.2g} % of the load held"
            shown |= four({"headline": found.get("headline"), "units": report.get("units"), "load": load, "onset": report.get("onset"),
                           "failed": report.get("failed"), "bond_at_held": (report.get("at_held") or {}).get("bond"), "ended": report.get("ended"),
                           "study": study_shown(study), "checks": report.get("checks"),
                           "model": {key: model.get(key) for key in ("elements", "element_size", "seconds")},
                           "basis": (f"Our own solver of the slice through the repair's middle, on one mesh of {model.get('elements')} "
                                     "elements: each ply breaks across its fibres or cracks along them over its fracture energy, beside a "
                                     "bond that softens and parts; plies parting from each other are not followed.")})
            shown["not_a_strength"] = PLIES_NOT_A_STRENGTH
        elif found.get("state") in ("queued", "running"):
            shown["follow"] = "Call repair_plies_job again with this job_id until the state is done, refused or stopped."
        return shown

    @server.tool(annotations=STARTS, structured_output=False)
    def carry_repair_plies(repair: Annotated[str, Field(description=REPAIR)],
                           finer: Annotated[int, Field(ge=0, le=2, description=argument("repair.carry_repair_plies", "finer"))] = 0) -> str:
        """Start a run that carries the repair until its plies and its bond together cannot hold the load (minutes): each ply may break
        across its fibres or crack along them, each over its fracture energy, beside the bond. Returns its job_id at once: follow it
        with repair_plies_job until it is done, refused or stopped. Its answer is the largest load the repair holds in this model,
        the smallest it does not and what had failed at the largest; read it with the spread a finer run gives. Only when the
        engineer asks what the repair carries, or what fails first, plies or bond. Nothing is applied."""
        return said(plies_shown(ask(api.post, "/v1/repairs/plies", {**repair_sent(repair), "finer": finer})))

    @server.tool(annotations=READS, structured_output=False)
    def repair_plies_job(job_id: Annotated[str, Field(min_length=1, max_length=64, description=argument("repair.repair_plies_job", "job_id"))]) -> str:
        """A run started by carry_repair_plies as it stands: queued, running with its stage, then done with its answer (the largest
        load held in this model, the smallest not held, what had failed, the bond's state), refused with the reason or stopped. Call
        it again while it is queued or running; never ask the engineer to ask again."""
        if not JOB_ID.fullmatch(job_id):
            raise ToolError("job_id is the job_id carry_repair_plies gave, as it gave it.")
        return said(plies_shown(ask(api.get, f"/v1/repairs/plies/{job_id}")))

    @server.tool(annotations=ASKS, structured_output=False)
    def search_repair_references(question: Annotated[str, Field(min_length=1, max_length=2000, description="The engineer's question, in their words")]) -> str:
        """The sections of Anisotropy's pages a question about a bonded repair finds: the theory of the stepped lap and of the solved
        slice, and the page Bonded repairs, written in our own words, each section ending with its sources. For why, how or what a thing
        is: why the shear stress peaks at the ends of a step, why a longer step stops helping, peel stress, why the elastic limit is not
        the strength, what a sweep's pick means; and Anisotropy's repair and joint knowledge: each kind of repair and bonded joint, how
        the load crosses it, how the repair states it, its usual mistake. A section explains; its numbers are not the repair's."""
        sections = ask(api.post, "/v1/workspace/theory-sections", {"question": question, "about": "repair", "limit": 3}).get("sections", [])
        return said({"question": question, "sections": [{"id": s["id"], "from": f"{s['document']}, {s['title']}", "text": s["text"]} for s in sections],
                     "how_to_answer": ("Explain from these sections and name the one you rest on. A number about the repair comes from repair_results, "
                                       "preview_repair_change or sweep_repair, never from a section. " + ("" if sections else
                                       "No section shares a word with this question: say that Anisotropy's pages do not hold it."))})

    @server.tool(annotations=READS, structured_output=False)
    def show_working(result_id: Annotated[str, Field(description=tool_list.argument("coupon_plate.show_working", "result_id"))],
                     criterion: Annotated[str | None, Field(description=tool_list.argument("coupon_plate.show_working", "criterion"))] = None,
                     step: Annotated[Step | None, Field(description=tool_list.argument("coupon_plate.show_working", "step"))] = None) -> str:
        """The working behind the first ply to fail: each step's formula, the same formula with the result's numbers put in, and the value
        it gives, written by the fea package (LaTeX). Show the formulas as written; do not redo the arithmetic. With `step`, that one step
        of the criterion named, or of the criterion that fails first."""
        summary = fields_of(result_id).get("summary") or {}
        working = summary.get("working")
        written = (working or {}).get("criteria") or {}
        if not written:
            raise ToolError("This result has no working written: it is written for the first ply to fail by maximum stress and Tsai-Hill, of a laminate of plies.")
        if criterion is not None and criterion not in written:
            raise ToolError(f"No working for {criterion!r}. This result has it for: {', '.join(written)}.")
        note = "Each equation has its formula, the formula with the numbers put in (`substituted`) and its result. `source` names the theory section."
        first = first_to_fail(summary, working.get("basis"), list(written))
        lines = {c: basis_line(c, chain, first, written, working.get("basis")) for c, chain in written.items()}
        if step is None:
            shown = {criterion: written[criterion]} if criterion is not None else written
            return said({"basis": working.get("basis"), "digits": working.get("digits"), "fails_first": first,
                         "basis_line": lines[criterion] if criterion is not None else lines[first],
                         "criteria": shown, "note": note})
        chosen = criterion or first
        chain = written[chosen]
        found = [s for s in chain.get("steps") or [] if s.get("id") == step]
        if not found:
            raise ToolError(f"The working for {chosen} has no {step} step. It has: {', '.join(s.get('id', '?') for s in chain.get('steps') or [])}.")
        return said({"basis": working.get("basis"), "digits": working.get("digits"), "fails_first": first, "basis_line": lines[chosen],
                     "criteria": {chosen: {**chain, "steps": found}},
                     "whole_working": "show_working without step", "note": f"The {step} step alone, of {chosen}"
                     + (", the criterion that fails first" if criterion is None else "") + ". " + note})

    def wing_sent(wing: str | dict[str, Any]) -> dict:
        """A wing as the API takes it: a wing file's text, or the wing after a preview as it came back."""
        if isinstance(wing, dict):
            if not wing:
                raise ToolError("wing is a wing file by its full path, example, or the wing_after a preview returned.")
            return {"wing": wing}
        return {"toml": wing_text(wing)}

    @server.tool(annotations=ASKS, structured_output=False)
    def read_wing_shape(wing: Annotated[str | dict[str, Any], Field(description=WING_SHAPE)]) -> str:
        """Read a wing's shape as CAD makes it: each size with the names it is asked by, its unit and its value (the span and the spars'
        places from the leading edge worked out by the engine), the airfoil, the ribs by number from the root, the spar caps and the zones
        the plies fill, the parts the shape is built of, the hand calculation's summary, and what the engine, the shape and the hand
        calculation say of it (judged). Nothing is kept."""
        found = ask(api.post, "/v1/wings/shape-map", wing_sent(wing))
        return said({**shape_shown(found), "parts": found.get("parts"), "summary": summary_shown(found.get("summary")), "judged": found.get("judged"),
                     "note": "Sizes are the wing file's; thicknesses come from the plies. A margin is at ultimate load, on the strengths' basis the "
                             "summary names."})

    @server.tool(annotations=ASKS, structured_output=False)
    def preview_wing_shape_change(wing: Annotated[str | dict[str, Any], Field(description=WING_SHAPE)],
                                  changes: Annotated[list[WingShapeChange], Field(min_length=1, max_length=24, description=argument(
                                      "wing.preview_wing_shape_change", "changes"))]) -> str:
        """Preview changes to a wing's shape, never applied: a size set, scaled or added to, the airfoil set, a rib added, moved or removed,
        or the ribs turned on or off, every change made by the engine on a copy of the wing file or none, with the reason for each refused
        one. Returns the lines of what changed, what the engine, the shape and the hand calculation say of the wing after (judged), the
        hand calculation's summary before and after, the shape after and the wing after."""
        sent = [change.model_dump(exclude_none=True) for change in changes]
        found = ask(api.post, "/v1/wings/shape-changes", {**wing_sent(wing), "changes": sent})
        return said({"ok": found.get("ok"), "done": found.get("done"), "notes": found.get("notes"), "refused": found.get("refused"), "applied": False,
                     "judged": found.get("judged"), "before": summary_shown(found.get("before")), "after": summary_shown(found.get("after")),
                     "shape_after": shape_shown(found.get("shape") or {}), "wing_after": found.get("wing") if found.get("ok") else None,
                     "note": "Nothing is applied. With ok false nothing was changed: say each refusal's reason. judged fail: the wing cannot be built "
                             "or worked as changed, say its reason; warn: a margin below zero, as written; incomplete: nothing is wrong with the "
                             "shape and what it names waits. The engineer applies a change on the wing page or in the file."})

    @server.tool(annotations=ASKS, structured_output=False)
    def read_repair_shape(repair: Annotated[str, Field(description=REPAIR)]) -> str:
        """Read a repair's shape as CAD makes it: each size with the names it is asked by, its unit and its value; the counts (steps, plies
        in each step) and the changes that change them; the features its kind may have and which it has; the plies; what the sizes work
        out to by the engine (the widest cut and the repair across, the cut's depth, the plies cut and left, each step's radius); what the
        repair cannot have; and what the engine says of the shape (judged). Nothing is computed by you or kept."""
        found = ask(api.post, "/v1/repairs/shape-map", repair_sent(repair))
        return said({**found, "worked_out": four(found.get("worked_out")), "steps": four(found.get("steps"))})

    @server.tool(annotations=ASKS, structured_output=False)
    def preview_repair_shape_change(repair: Annotated[str, Field(description=REPAIR)],
                                    changes: Annotated[list[RepairShapeChange], Field(min_length=1, max_length=24, description="The changes, made in order")]) -> str:
        """Preview changes to a repair's shape, never applied: a size set, scaled or added to (the engine works the new size out), steps
        added, removed or regrouped, or a feature turned on or off, every change made on a copy or none, with the reason for each refused
        one. Returns the lines of what changed, what the engine says of the shape after (judged) and the shape after."""
        sent = [change.model_dump(exclude_none=True) for change in changes]
        found = ask(api.post, "/v1/repairs/shape-changes", {**repair_sent(repair), "changes": sent})
        shape = found.get("shape") or {}
        return said({"ok": found.get("ok"), "done": found.get("done"), "refused": found.get("refused"), "applied": False, "judged": found.get("judged"),
                     "shape_after": {**shape, "worked_out": four(shape.get("worked_out")), "steps": four(shape.get("steps"))},
                     "note": "Nothing is applied. With ok false nothing was changed: say each refusal's reason. judged fail: the repair cannot be "
                             "made as changed, say its reason; incomplete: nothing is wrong with the shape and the repair waits on what "
                             "waiting_on names. The engineer applies a change on the repair's page, or in the repair file."})

    @server.tool(annotations=ASKS, structured_output=False)
    def suggest_change(setup: Annotated[dict[str, Any], Field(description=SHAPE_SETUP)]) -> str:
        """The lowest margin of a coupon's or a plate's setup (the criterion that fails first, its R, the ply, its angle and mode, where)
        and one change to try next, which written rules offer and preview solves judge: plies added at the angle that carries the load, a
        weak ply turned, or the part made wider. The setup is solved as a preview first, so no result is needed; it needs the layup, the
        material and the load, and blank sizes are the standard's. Each candidate is solved as a preview on a copy, and the one that raises
        R the most is offered, or none with the reason. Nothing is applied."""
        found = ask(api.post, "/v1/workspace/suggestion", {"content": setup_sent(setup)})
        picked = found.get("suggestion")
        return said({"state": found.get("state"), "lowest": found.get("lowest"),
                     "suggestion": None if not picked else {key: picked.get(key) for key in ("title", "why", "kind", "changes", "done", "layup", "after", "sizes_moved")},
                     "tried": [{"title": t.get("title"), "state": t.get("state"), "R_after": (t.get("after") or {}).get("factor"), "reason": t.get("reason")}
                               for t in found.get("tried") or []],
                     "reason": found.get("reason"), "loading": found.get("loading"), "applied": False, "kind": PREVIEW,
                     "note": "R is the load factor at first-ply failure, read from preview solves of the setup and of the setup as changed, at the "
                             "same mesh. Give the title, R before and after, and the reason; with state none, the reason. Nothing is applied: the "
                             "engineer applies the change on the workspace page."})

    def searched(found: dict, row_of, extra: dict | None = None) -> str:
        """A bounded search's answer for the client (ADR-0209): the best designs in rank in sentences and numbers, never the design files;
        what was worked; the situations and, only when they load, the Optimization agent's skills with a note."""
        answer = {"state": found.get("state"), "reason": found.get("reason"), "ranked_by": found.get("ranked_by"),
                  "before": row_of(found.get("before") or {}),
                  "best": [{"rank": row.get("rank"), "changes": row.get("words"), **row_of(row.get("judged") or {}),
                            **{key: row[key] for key in ("carries", "passes", "mass_added", "margin_added") if key in row}}
                           for row in found.get("best") or []],
                  "worked": found.get("worked"), "rounds": found.get("rounds"), "capped": found.get("capped"), "bounds": found.get("bounds"),
                  "situations": found.get("situations"), "applied": False, **(extra or {})}
        if found.get("skills"):
            answer["skills"] = found["skills"]
            answer["note"] = ("Each skill is the Optimization agent's rule for a situation this search is in (ADR-0209): follow it, and say what "
                              "its Say line says, filled from this answer's own numbers and sentences, never one of your own. Nothing is "
                              "applied: the engineer picks a design, or none, on the page or in the file.")
        return said(four(answer))

    @server.tool(annotations=ASKS, structured_output=False)
    def search_repair_designs(repair: Annotated[str, Field(description=REPAIR)]) -> str:
        """Search for better repairs within set bounds: the written rules of one suggestion (longer steps, one more step, a longer overlap, a
        thicker bondline up to 0.25 mm) applied round after round to the best repairs found, at most 40 worked by hand in at most 3 rounds,
        and the 3 best offered in rank (with a load, those still elastic at it first, the smallest across first), each with its changes in
        sentences, its first limit and its width; or none with the reason. Nothing is applied."""
        found = ask(api.post, "/v1/repairs/search", repair_sent(repair))
        return searched(found, lambda judged: {key: judged.get(key) for key in ("steps", "repair_diameter", "load", "elastic_limit_load")})

    @server.tool(annotations=ASKS, structured_output=False)
    def search_wing_designs(wing: Annotated[str, Field(description=WING)]) -> str:
        """Search for better wings within set bounds: pairs of plies at the angle the governing check needs, on the part it names, over a
        stretch from the root, applied round after round to the best wings found (each round reads its own governing check), at most 40
        worked by the hand calculation in at most 3 rounds, and the 3 best offered in rank (a failing wing: those that pass first, the
        lightest first; a passing wing: the most margin per unit of mass), each with its ply changes in sentences, the mass and margin it
        adds; or none with the reason. Several seconds. Nothing is applied."""
        found = ask(api.post, "/v1/wings/search", {"toml": wing_text(wing)})
        return searched(found, lambda judged: {"passes": judged.get("passes"), "mass": judged.get("mass"),
                                               "lowest_margin": (judged.get("governing") or {}).get("margin_ultimate"),
                                               "governs": {key: (judged.get("governing") or {}).get(key) for key in ("check", "case", "label")}})

    def setup_searched(job: dict) -> str:
        """A coupon's or a plate's search as it stands: running with its id, or its answer as `searched` gives the others."""
        if job.get("state") == "running":
            return said({"state": "running", "search": job.get("search"), "worked": job.get("worked"), "rounds": job.get("rounds"),
                         "bounds": job.get("bounds"), "seconds": job.get("seconds"), "applied": False,
                         "note": "The search is still running: each try is a preview solve. Tell the engineer how many setups it has worked so "
                                 "far, and ask for it again with search set to this id."})
        if job.get("state") != "done" or not job.get("answer"):
            return said({"state": job.get("state"), "reason": job.get("reason"), "applied": False,
                         "note": "No search was made: give the reason in one line."})
        answer = job["answer"]
        return searched(answer, lambda judged: {key: judged.get(key) for key in ("name", "factor", "fails", "ply", "angle", "mode_words", "layup", "plies", "width")},
                        {"search": job.get("search"), "stopped": answer.get("stopped"),
                         "measures": "factor is R, the load factor at first-ply failure, from a preview solve; fails: a ply fails at the load stated. "
                                     "mass_added is a share of the stated part's mass, the length and ply thickness kept (0.25 is 25 % more)."})

    @server.tool(annotations=ASKS, structured_output=False)
    def search_setup_designs(setup: Annotated[dict[str, Any] | None, Field(description=tool_list.argument("materials.search_setup_designs", "setup"))] = None,
                             search: Annotated[str | None, Field(description=tool_list.argument("materials.search_setup_designs", "search"))] = None) -> str:
        """Search for better coupons or plates within set bounds: the written rules of one suggestion (plies added at the angle that
        carries the load, a weak ply turned, the part made 25 % wider) applied round after round to the best setups found, each judged by a
        preview solve, at most 40 in at most 3 rounds, and the 3 best offered in rank (a setup that fails at its load: those that hold
        first, the lightest first; one that holds: the most R per unit of mass added), each with its changes in lines, its R and the mass
        it adds; or none with the reason. A try is a preview solve, so a search takes from half a minute to minutes: it starts a search and
        answers it when done, or its id to ask again with. Nothing is applied."""
        if (setup is None) == (search is None):
            raise ToolError("Give setup to start a search, or search (the id a search answered) to ask for it again: one of the two.")
        if search is not None:
            if not all(c.isalnum() or c == "-" for c in search):
                raise ToolError("A search's id is letters, digits and hyphens, as search_setup_designs gave it.")
            job = ask(api.get, f"/v1/workspace/searches/{search}")
        else:
            job = ask(api.post, "/v1/workspace/searches", {"content": setup_sent(setup)})
        waited = 0.0
        while job.get("state") == "running" and waited < SEARCH_WAIT_S:
            time.sleep(SEARCH_POLL_S)
            waited += SEARCH_POLL_S
            job = ask(api.get, f"/v1/workspace/searches/{job['search']}")
        return setup_searched(job)

    return server


def main() -> None:
    """Run over stdin and stdout, as an MCP client starts it. Nothing is printed to stdout but the protocol."""
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per request to the API is noise in the client's log
    build(Api()).run("stdio")


if __name__ == "__main__":
    main()
