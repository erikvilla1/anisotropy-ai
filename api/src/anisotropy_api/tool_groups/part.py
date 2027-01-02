"""The tool list's `part` group (ADR-0183 amendment 6): a part read from a STEP file.

- `MCP_TOOLS`: the part agent's seven tools (ADR-0177), read from `part_tools.TOOLS`, where they are defined, so `GET /v1/part-tools`,
  `lib/part-tool-list.json` and the MCP server's generated part tools stay exactly as they are. Each is shown by the MCP server alone and
  registered there with no code (`generated`).
- `STEPS`: the part planner's steps (ADR-0171), shown by `part_planner.py` (door `part_planner`), which makes its `TOOL_WORDS` from them:
  the setup's changes, the three runs (each standing for the service it starts, `part_services.SERVICES`) and the answer. Each is carried by
  its plan's approval as the step of its name.

Every word of `STEPS` is as it was on main (189683c) when the list was made: `api/tests/test_tool_list_part.py` holds the planner's
`TOOL_WORDS` to what it was then (`tests/fixtures/tool-list/part-planner.json`). A word changed here changes what the model reads: that is
a change of its own, proved by the part's question banks.
"""

from __future__ import annotations

from .. import part_tools
from ..tool_list import Route, Tool

GROUP = "part"
PART = ("part",)
PART_PLANNER = ("part_planner",)

MCP_TOOLS: tuple[Tool, ...] = tuple(
    Tool(group=GROUP, name=t.name, kind=t.kind, fits=PART, doors=("mcp",), words=t.words, input=t.input,
         route=Route(method=t.method, path=t.route, body=t.body), service=t.service, generated=True)
    for t in part_tools.TOOLS
)

# How a point is given, said of `point_force` and `probe` alike
AT_WORDS = ("the point's x, y and z in the part's axes, three values each copied exactly as the sentence writes it with its unit (such as "
            '["250 mm", "-40 mm", "12.5 mm"]); a coordinate the sentence writes only in words (the root, a wall\'s plane) is taken from '
            "the part's walls and the sentence's own numbers, never made up; [] for any other tool")

STEPS: tuple[Tool, ...] = (
    Tool(group=GROUP, name='material', kind='changes', fits=PART, doors=PART_PLANNER, carries='material',
         words=('State the ply material the sentence gives by its constants rather than by a material listed: its E1, E2, G12 and nu12, '
                'and its G13 and G23, its five strengths and its density when the sentence gives them. A layup step after it names it as '
                'its material by "stated".'),
         takes={'quantities': 'each value as the sentence writes it, by what it is, copied exactly with the label that says what it is and '
                              'its unit: E1 (such as "E11 = 150 GPa"), E2, G12, nu12, G13 and G23 (the transverse shear moduli), F1t, F1c, F2t, F2c and F6 (the strengths), density, '
                              "and name (the material's name as written, without its values); leave out what it does not write, and [] for "
                              'any other tool'}),
    Tool(group=GROUP, name='layup', kind='changes', fits=PART, doors=PART_PLANNER, carries='layup',
         words=('Give walls one layup: plies of one material, listed from side A to side B as the sentence writes the layup; it takes the '
                'place of the layup those walls had. Also when the sentence turns some of the plies the walls have now ("make the 90 degree plies '
                '45"): the server writes the new layup from the one they have.'),
         takes={'walls': 'the walls, by id, or ["all"] for every wall',
                'material': 'the material, by id from those listed, or "stated" for the ply material the sentence states by its constants '
                            '(a material step before it); a ply the sentence calls woven (a plain weave, a fabric, PW) is the listed woven '
                            'material of the fibre and resin it writes, never the tape of them',
                'layup': 'the layup as the sentence writes it, such as [45/-45/0/90]s, or a count of plies at one angle as written (such '
                         'as "10 plies of the fabric, all at 0/90": a woven ply\'s 0/90 is its warp and fill, one ply at its warp angle), '
                         'or the plies told in order in words, such as "two plies at 45, then four at 0", the whole of them, '
                         'or the words that turn some of the plies the walls have, such as "make the 90 degree plies 45" (material and value '
                         'null then), or plies listed one to a line by the axis their fibres run along, x or y, each line with its own thickness or '
                         'none, copied whole as written (the server reads the angles, the order and each ply\'s thickness; give no value '
                         'then)',
                'value': "the ply thickness as the sentence writes it, or null for the library's ply",
                'unit': 'the unit written beside the ply thickness, or null',
                'quantities': 'the layup\'s total thickness when the sentence gives it so, as [{"what": "total_thickness", "text": ...}] '
                              'copied as written (such as "3.2 mm thick in total"), its plies each the total over their count; [] '
                              'otherwise',
                'zero_degrees': "the direction 0 degrees points, by id, when the sentence names one; null for the part's own rule (its "
                                "first axis, and on a flat wall that axis stands on, the wall's own length)"}),
    Tool(group=GROUP, name='add_plies', kind='changes', fits=PART, doors=PART_PLANNER, carries='add_plies',
         words=('Add plies to the layup walls have now, where the sentence says what is added and writes no whole new layup: the server '
                'writes the new layup.'),
         takes={'walls': 'the walls, by id, or ["all"] for every wall',
                'layup': 'the angle or angles of the plies added at one place, copied as the sentence writes them, an angle with '
                         'its word or a layup between brackets, from the face inward',
                'quantities': 'how many, each copied as written: plies_added, all of them together (such as "two more"), and plies_each_face, '
                              'those of one face (such as "one on each face"); leave out what it does not write',
                'place': 'where they go: each_face, side_a, side_b or middle; an empty string when the sentence does not say',
                'material': 'the material of the plies added, by id, only when the sentence names one for them; else null',
                'value': 'the thickness of the plies added as the sentence writes it, else null',
                'unit': 'the unit written beside it, or null'}),
    Tool(group=GROUP, name='change_material', kind='changes', fits=PART, doors=PART_PLANNER, carries='change_material',
         words=('Change the material of the plies walls have now, their angles kept, where the sentence names the new material and writes no '
                'whole new layup. Plan it even when no ply thickness is written: the server asks for what is missing.'),
         takes={'walls': 'the walls, by id, or ["all"] for every wall',
                'material': 'the new material, by id from those listed, or "stated" for the ply material the sentence states by its constants '
                            '(a material step before it)',
                'value': "the new material's ply thickness as the sentence writes it, else null",
                'unit': 'the unit written beside it, or null'}),
    Tool(group=GROUP, name='hold', kind='changes', fits=PART, doors=PART_PLANNER, carries='hold',
         words=('Hold edges, clamped (every translation and turn held), pinned (the translations held), simply supported (held out of '
                "the wall's plane and along the edge through the thickness, free to turn about the edge and to slide across it), simply "
                "supported, free in plane (held out of the wall's plane and against the turn along the edge, free in the wall's plane "
                'and to turn about the edge; a flat wall\'s edges only) or held in the freedoms the sentence names alone; it takes the '
                'place of the support those edges had.'),
         takes={'edges': ('the edge groups, by id: an end, the free edges of a wall, one edge of a wall\'s own outline (edge-W1-E2, '
                          'such as a curved lower edge) or the bore of one hole (hole-W1-H1) a bolt, a pin or a spar goes through; a '
                          'bore is clamped, pinned or held, never simply supported'),
                'walls': 'the walls whose edges in those groups are held, or null for all of them',
                'holds': 'clamped, pinned, simply supported or simply supported, free in plane, as the sentence says, in these words or '
                          'the supports library\'s: an edge that rests or sits on a support, or is latched, is simply supported; one '
                          'gripped, fixed, built in or bolted solidly or rigidly is clamped; one hinged is pinned. A simple support said '
                          'free in its plane or out-of-plane only ("simply supported, out-of-plane only") is simply supported, free in '
                          'plane, and so is a flat wall\'s edge simply supported in a sentence that asks for buckling, unless the words '
                          'hold it along its own line: a simple support holding a side that runs along the load would carry it. held '
                          'when the sentence names the freedoms held or left free with no simple support: "held out-of-plane only" holds '
                          'the wall\'s normal alone, and "built in against rotation but free to slide in the plane" the wall\'s normal and '
                          'the turns about the two in-plane axes, never the turn about the normal, which a thin wall has not',
                'freedoms': 'with held, the freedoms held, of x, y and z (translations along the part\'s axes) and rx, ry and rz (turns '
                            'about them), such as ["z"] for out-of-plane only and ["z", "rx", "ry"] for built in but free to slide '
                            'in the plane, on a wall lying in x and y; [] for any other kind and tool'}),
    Tool(group=GROUP, name='move', kind='changes', fits=PART, doors=PART_PLANNER, carries='move',
         words=('Move edges a set distance along one direction, as the moving grip of a test machine or a displacement applied to an '
                'end does ("pulled 2 mm", "displaced 0.05 in along x", "a prescribed displacement"): a support on those edges whose '
                'translation along that direction is the distance, not zero. It takes the place of the support those edges had. A '
                'part moved so and asked for its failure, its largest force or its force against displacement takes no force step '
                'beside the move: a progressive step after it pulls the part by this move.'),
         takes={'edges': 'the edge groups moved, by id (an end, or one edge of a wall\'s own outline)',
                'walls': 'the walls whose edges in those groups are moved, or null for all of them',
                'holds': 'how the moved edges are held beside their move: clamped when the words grip, clamp or fix them (a grip holds '
                         'every other translation and every turn), pinned when they pin them, held when the words only move them along '
                         'the direction or leave them free to narrow or to slide the other ways; never simply supported',
                'freedoms': 'with held, the freedoms held: the moved axis, such as ["x"], and any other the words hold; [] for clamped '
                            'and pinned',
                'value': 'the distance moved as the sentence writes it',
                'unit': 'the unit written beside it (mm, cm, m or in)',
                'direction': 'the direction the edges move along: +x, -x, +y, -y, +z or -z; a pull on an end moves it away from the '
                             'part, a push toward it'}),
    Tool(group=GROUP, name='force', kind='changes', fits=PART, doors=PART_PLANNER, carries='force',
         words='A force on edges, the total spread evenly along them; it takes the place of a force on the same edges along the same axis.',
         takes={'edges': 'the edge groups, by id (never a hole\'s bore)',
                'walls': 'the walls whose edges in those groups carry it, or null for all of them',
                'value': 'the force as the sentence writes it; null only when the sentence asks the load that buckles the part (a '
                         'buckling step after it) or the load at which its first ply fails (a solve after it) and gives no size of that '
                         'load',
                'unit': 'the unit written beside it; a load the sentence gives per unit of width (such as "150 N per mm of width") '
                        'keeps its per-length unit (N/mm), and the software multiplies it by the edges\' length. With a null value, '
                        'the unit the sentence asks the load in (such as lbf/in), or null when it writes none: the software states 1 of '
                        'it (1 N with none), and the buckling factor or the strength ratio on it is that load',
                'direction': 'the direction it acts along: +x, -x, +y, -y, +z or -z'}),
    Tool(group=GROUP, name='point_force', kind='changes', fits=PART, doors=PART_PLANNER, carries='point_force',
         words='A force at one point of a wall, as an actuator or a weight puts it on; it takes the place of a force at the same point.',
         takes={'walls': 'the one wall the point is on, by id',
                'at': AT_WORDS,
                'value': 'the force as the sentence writes it, or the mass hung or set on there (such as 2 for "hangs 2 kg"), whose '
                         'weight it carries',
                'unit': 'the unit written beside it: a force\'s, or a mass\'s (kg or g) for a weight',
                'direction': 'the direction it acts along: +x, -x, +y, -y, +z or -z; a weight acts down, -z where z is up'}),
    Tool(group=GROUP, name='moment', kind='changes', fits=PART, doors=PART_PLANNER, carries='moment',
         words=('A moment (a couple) on edges, such as a bending moment at a free end, the total spread evenly along them; it takes the '
                'place of a moment on the same edges about the same axis.'),
         takes={'edges': 'the edge groups, by id (never a hole\'s bore)',
                'walls': 'the walls whose edges in those groups carry it, or null for all of them',
                'value': 'the moment as the sentence writes it',
                'unit': 'the unit written beside it, such as in-lb, lbf·in, ft-lb, N·m or N·mm',
                'direction': 'the axis it turns about by the right-hand rule: +x, -x, +y, -y, +z or -z; a moment that bends a wall out '
                             'of its plane turns about an axis in that plane, along the edge it is on'}),
    Tool(group=GROUP, name='pressure', kind='changes', fits=PART, doors=PART_PLANNER, carries='pressure',
         words='A pressure on walls, pushing on the side named toward the other; it takes the place of the pressure those walls had.',
         takes={'walls': 'the walls, by id, or ["all"]',
                'value': 'the pressure as the sentence writes it, with a minus sign for suction; null only when the sentence asks the '
                         'pressure at which the first ply fails (a solve after it) or that buckles the part and gives no size of it: the '
                         'software states 1 of the unit the sentence asks it in (1 kPa with none)',
                'unit': 'the unit written beside it',
                'side': 'side_a or side_b, the side it pushes on; where the sentence names it only in words the walls do not settle '
                        '("inside" on a flat cover) and the walls\' stack is symmetric, side_a: the side changes no stress or strength ratio '
                        'of a symmetric stack, only the sign of the displacement and which face it names, and the line names the face',
                'distribution': 'sine when the sentence says the pressure varies as a sine over the walls, the value written at their '
                                'middle and nothing on their sides (flat walls in one plane); uniform otherwise'}),
    Tool(group=GROUP, name='acceleration', kind='changes', fits=PART, doors=PART_PLANNER, carries='acceleration',
         words=('An acceleration of walls\' own mass, as gravity, a crash case or an inertia load in g puts it on, and a mass the sentence '
                'fastens to one of them (a sensor, a box glued or bolted on), carried as that mass times the acceleration at its point; '
                'it takes the place of the acceleration those walls had. The walls\' own mass always counts: their plies\' density '
                'gives it.'),
         takes={'walls': 'the walls whose own mass it acts on, by id, or ["all"]; with a mass, the one wall the mass is on',
                'value': 'the acceleration as the sentence writes it (such as 9 for "9 g")',
                'unit': 'the unit written beside it: g, m/s^2 or ft/s^2',
                'direction': ('the direction it acts along: +x, -x, +y, -y, +z or -z; one the sentence gives as normal to the walls '
                              '(straight through the plate, out of its plane) is the axis of their normal, its sense the one the '
                              'sentence names, else -; gravity and a weight act down (-z where z is up)'),
                'quantities': ('a mass fastened on, as [{"what": "mass", "text": ...}] copied as written with its unit (such as '
                               '"0.5 kg"), one a step (a step for each mass); [] for none and for any other tool'),
                'edges': 'with a mass at the middle of one straight edge of its wall (the middle of the free end), that edge\'s group',
                'at': 'with a mass at a point the sentence gives by its coordinates: ' + AT_WORDS}),
    Tool(group=GROUP, name='criterion', kind='changes', fits=PART, doors=PART_PLANNER, carries='criterion',
         words='The failure criterion of the strength ratios; with none stated the solve takes maximum stress.',
         takes={'criterion': 'max_stress, tsai_hill or tsai_wu, as the sentence names it; Tsai-Wu takes its interaction term f12* as '
                             'the sentence writes it (such as "take the interaction term as -0.5"), and is asked back when it gives none'}),
    Tool(group=GROUP, name='free', kind='changes', fits=PART, doors=PART_PLANNER, carries='free',
         words='Take the supports off edges.',
         takes={'edges': 'the edge groups, by id', 'walls': 'the walls whose edges in those groups are freed, or null for all of them'}),
    Tool(group=GROUP, name='unload', kind='changes', fits=PART, doors=PART_PLANNER, carries='unload',
         words=('Take the loads off edges or walls: every force on an edge named, and the pressure on each wall named (with walls and no '
                'edges, every load on those walls and their edges).'),
         takes={'edges': 'the edge groups, by id, or null', 'walls': 'the walls, by id, or null'}),
    Tool(group=GROUP, name='probe', kind='changes', fits=PART, doors=PART_PLANNER, carries='probe',
         words=('Read one point of a wall when the part is solved: how far it moves along x, y and z, and every ply\'s stress through '
                'the thickness there (along and across its fibres and in shear, in the wall\'s 0 and 90 degree directions, and the '
                'transverse shear), and the stresses at each height through the thickness the sentence asks about (a face, the mid-plane, '
                'a share of the thickness h, or a length). One step for each point the sentence asks about; each value asked of it is '
                'an answer after the solve.'),
         takes={'walls': 'the one wall the point is on, by id', 'at': AT_WORDS,
                'edges': 'when the sentence names the point only by an end or an edge of the wall ("the loaded end of the web", '
                         '"the free edge of the flange"), the one edge group holding that edge, with at []: the point is read at the '
                         "middle of the wall's edge there; null otherwise",
                'quantities': 'each height through the thickness the sentence asks the stresses at, as {"what": "height", "text": copied '
                              'exactly as written, such as "z = -h/4", "the bottom face (z = -h/2)", "halfway through the thickness" or '
                              '"z = 0.5 mm"}; [] when it asks none'}),
    Tool(group=GROUP, name='bond_walls', kind='changes', fits=PART, doors=PART_PLANNER, carries='bond_walls',
         words=('Bond two walls face to face, such as a doubler on a skin, a flange on a web or one strap lapped on another: the wall '
                'bonded on moves with the wall under it wherever it lies over it. Through the adhesive layer the sentence gives (its '
                "thickness, shear modulus and Poisson's ratio, and its shear and peel strengths when written), or tied directly when the "
                'sentence names no adhesive. It takes the place of a bond between the same two walls.'),
         takes={'walls': 'the two walls, by id: the wall bonded to first, then the wall bonded on it (the skin, then the doubler)',
                'quantities': "each value of the adhesive the sentence writes, by what it is, copied exactly as written with its label and "
                              'unit: adhesive_thickness (such as "0.2 mm thick"), shear_modulus (such as "shear modulus 800 MPa"), '
                              'poisson_ratio (such as "Poisson\'s ratio 0.35"), shear_strength, peel_strength, and adhesive_name (its '
                              'name as written, without its values); leave out what it does not write, and [] for any other tool'}),
    Tool(group=GROUP, name='solve', kind='starts_run', fits=PART, doors=PART_PLANNER, carries='solve', service='static_check',
         words=('Solve the part as the changes before it leave it, the static check: the largest displacement, how far each point read '
                "moves and its plies' stresses, each wall's lowest strength ratio and the supports' reactions. The software checks the "
                "setup first."),
         takes={}),
    Tool(group=GROUP, name='study', kind='starts_run', fits=PART, doors=PART_PLANNER, carries='study', service='static_check',
         words=('Solve the part as the changes before it leave it on three meshes, each finer everywhere by 1.5, when the sentence asks how '
                'far its values can be trusted, whether the mesh is fine enough, or for a mesh or convergence study: the finest mesh\'s '
                'answer, and for each value (the lowest strength ratio, the largest displacement and every value read at a point) '
                'whether it settled and the error estimated left in it, with what the model itself leaves out beside the mesh. It stands '
                'in place of the solve. The software checks the setup first.'),
         takes={}),
    Tool(group=GROUP, name='cases', kind='starts_run', fits=PART, doors=PART_PLANNER, carries='cases', service='static_check',
         words=('Solve the part as the changes before it leave it once for each of the values the sentence lists of one quantity, as '
                'cases: a layup\'s total thickness on the walls named, or the size of the one force or pressure it names; each case\'s '
                'lowest strength ratio, largest displacement and every value read at a point, side by side. It stands in place of the '
                'solve. The software checks the setup of every case first.'),
         takes={'walls': 'for total thicknesses, the walls whose layup is made thicker or thinner, by id, or ["all"]; null for a load',
                'quantities': 'the values listed, as [{"what": "total_thickness" or "load_size", "text": ...}], copied as written with '
                              'their unit (such as "2, 4, 8 and 16 mm thick" or "1, 2 and 5 kN"), or total thicknesses listed as ratios of one '
                              'stated size as the ratios\' words with {"what": "ratio_size", "text": ...} for that size (such as '
                              '"a/h = 4, 10 and 20" with "a = 100 mm"), each worked out by the software and shown; the force or pressure step whose '
                              'sizes are listed gives one listed size written with its unit beside it, and each case sets its own'}),
    Tool(group=GROUP, name='buckling', kind='starts_run', fits=PART, doors=PART_PLANNER, carries='buckling', service='static_check',
         words=('Solve the part as the changes before it leave it, then find the lowest factors on its loads that buckle it, when the '
                'sentence asks whether or where the part buckles, its buckling load or its buckling factor: the lowest factor (the '
                'part buckles under its loads times that factor) and where each mode moves most, with the static answer beside it. A compression the '
                'sentence asks the buckling of is stated as a force or pressure step before it, at the size the sentence writes; when '
                'it asks the load that buckles the part and gives none, as a force step with a null value in the unit it asks. It '
                'stands in place of the solve. The software checks the setup first.'),
         takes={}),
    Tool(group=GROUP, name='progressive', kind='starts_run', fits=PART, doors=PART_PLANNER, carries='progressive', service='static_check',
         words=('Follow the part\'s plies to failure one after another, past the first, when the sentence asks its ultimate or peak '
                'load, the most it carries, its progressive failure or damage, or its load against displacement to failure. Pulled '
                'by a move step, with no force stated: the force against the move from rest until the part has broken, the '
                'stiffness it starts at, the first damage, the largest force and the move it is at, and each ply\'s failure in '
                'order, on three meshes to say whether the largest force settled. With forces or pressures stated: the factor on '
                'them at the first ply failure and at the ultimate load. The fracture energies the sentence writes are read by the '
                'software as written, so copy them in no step; it asks for them when a pull needs them and neither the sentence '
                'nor the library gives them. It stands in place of the solve. The software checks the setup first.'),
         takes={}),
    Tool(group=GROUP, name='design', kind='starts_run', fits=PART, doors=PART_PLANNER, carries='design', service='layup_design',
         words=("Design the layup of the walls' regions for the loads on the part (the layup design service): the lightest symmetric, "
                'balanced stack of the angles allowed that reaches the lowest strength ratio the sentence states, solved again until it '
                'settles. It ends with its own solve, so it stands in place of the solve. The software checks the setup first, and asks '
                'the engineer for any value the sentence does not write.'),
         takes={'walls': 'the walls whose layup is designed, by id, or ["all"]; null when the sentence names none',
                'target': 'the lowest strength ratio exactly as the sentence writes it, or an empty string when it writes none (a safety '
                          'factor, margin or reserve factor is no strength ratio: leave it empty)',
                'most_plies': 'the most plies a region may have exactly as the sentence writes it, or an empty string',
                'material': "the material, by id, when the sentence names one; null for the layup's material now",
                'value': "the ply thickness as the sentence writes it, or null for the library's ply",
                'unit': 'the unit written beside the ply thickness, or null',
                'angles': 'the ply angles the sentence allows, of 0, 45 (meaning +45 and -45) and 90, or an empty list when it names none'}),
    Tool(group=GROUP, name='repair', kind='starts_run', fits=PART, doors=PART_PLANNER, carries='repair', service='repair',
         words=("Repair damage in one wall (the repair service): the part is solved as set up, the wall's largest in-plane load is found "
                "at the damage, and a stepped repair cut from the wall's own plies along that load is worked by hand, giving the "
                "adhesive's elastic limit load beside that load. It begins with its own solve, so it stands in place of the solve. The "
                'software checks the setup first, and asks the engineer for any value the sentence does not write.'),
         takes={'walls': 'the one wall the damage is in, by id, as the sentence names it',
                'side': 'side_a or side_b when the sentence says which side the repair is made from (the outer side is side A where the '
                        "wall's side A is its outer side); null when it says none",
                'quantities': 'each value of the repair the sentence writes, by what it is, copied exactly as written with its unit: '
                              'damage (the damage\'s or the hole\'s diameter, such as "25 mm"), at (where the damage is: the point, such '
                              'as "x = 200 mm, y = 250 mm, z = -10 mm", or the words for the wall\'s weakest place), steps (how many), '
                              "step_length, plies_per_step, shear_modulus, adhesive_thickness and shear_strength (the adhesive's), "
                              "patch_layup and patch_overlap (an external patch's), cover_layup and cover_overlap (a flush repair's cover "
                              'plies); leave out what it does not write, and [] for any other tool'}),
    Tool(group=GROUP, name='damage', kind='starts_run', fits=PART, doors=PART_PLANNER, carries='damage', service='repair',
         words=('Work what a damaged part still carries, and a step patch for it (the repair service): the part is solved undamaged, with '
                'the damage and with a stepped patch in its place, each with the load it carries and what fails first. It stands in place '
                'of the solve. Plan it when the sentence asks how much load the part can still carry, keeps or loses with damage in a '
                'wall, asks for a step patch or a repair and leaves its sizes to the software, wants the part undamaged, damaged and '
                'repaired side by side, or changes the damage or the patch of the damaged part shown as damaged. The load is a force or '
                'pressure step before it, with a null value where the sentence asks the load and gives none. The software checks the '
                'setup first, suggests every size of the patch the sentence does not write, and asks only for where the damage is, how '
                'wide and how deep.'),
         takes={'walls': 'the one wall the damage is in, by id, as the sentence names it, or null when it names none',
                'edges': 'when the sentence places the damage by how far it is from ends or edges, the edge group each distance is measured '
                         'from, in the order the distances are written; when the damage is at a hole the wall already has, that '
                         "hole's group; null otherwise. A distance told from anything else (a rivet row, a stiffener) gets no edge in its place: "
                         "leave edges null and the server asks",
                'side': 'side_a or side_b when the sentence says which side the damage is on or the patch is cut from; null when it says none',
                'quantities': 'each value the sentence writes of the damage and of the patch, by what it is, copied exactly as written with '
                              'its unit: damage (how wide the damage or the hole is, or its radius or how far it reaches from its own '
                              'middle, or how much wider it is than before; a new width that may be the damage\'s or the patch\'s goes here, and the server asks which), at '
                              '(where its middle is: its coordinates, the words for the middle of the wall, or the distances from ends or '
                              'edges, all of them in one copy), depth (how deep it goes, such as "through the thickness", "4 plies deep" '
                              'or "1 mm deep", which plies it cuts, such as "plies 1 to 5", or what it leaves sound, such as "all but the last 4 plies"), steps (how many), step_length, '
                              'plies_per_step, patch_width (how wide the whole patch is), adhesive_name, shear_modulus, adhesive_thickness '
                              "and shear_strength (the adhesive's), cover_layup and cover_overlap (cover plies over the patch); leave out "
                              'what it does not write, never a size of your own, and [] when it writes none'}),
    Tool(group=GROUP, name='change_damaged', kind='starts_run', fits=PART, doors=PART_PLANNER, carries='damage', service='repair',
         words=('Change the damaged part shown (held_part): its damage, its patch, or the plies or the material of the wall it is in. The one step for every such change, all of them together '
                'in one step; it also works the damaged part again, so plan no run beside it unless the sentence asks for a run of another kind. Work out what each thing is now yourself, '
                'from what the sentence means and what held_part gives, and show the working: here, and here alone, you compute. The software does the working again and holds every number of it to the '
                'sentence and to held_part, so use only their numbers, copied with their units, each as it is written: "2.8 cm" or "1/8 in" stands so in the working and adds to one in mm as it is. '
                'Every number the sentence writes as a value must be used by some item. A thing the sentence does not change is left out, and so is all it says stays as it was. '
                'Ask one short question, and plan nothing, only when the sentence truly has two meanings that give different parts, or leaves out a value that neither it nor held_part gives: a width that may be the '
                'damage\'s or the patch\'s, plies added or taken out with nothing that says which or where, a number with no unit, one size written twice with two values that differ, a place measured from something held_part does not have. '
                'Ask for the missing point alone. Never ask for what the sentence or held_part settles: ends_and_edges says which end is clamped and which the load is on. The service is repair.'),
         takes={'walls': 'the wall the damage is in, or null',
                'changes': ('one item for each value that is new, each with: what (damage_width: how wide across; damage_x, damage_y, damage_z: where its middle is, one item for each axis it is moved or placed along, '
                            'the others left out when they stay; damage_depth: "through", or how many plies deep, or a depth as a length; damage_side: side_a or side_b, only when it changes or is said; '
                            'patch: none, suggested (its sizes left to the software again) or kept, and only when the sentence says so: "with the patch" alone, or a size of it, needs none; patch_width: the whole patch, edge to edge; step_length; steps; plies_per_step; adhesive: its name; adhesive_shear_modulus; '
                            'adhesive_shear_strength; adhesive_thickness; cover_layup: between brackets, such as [45]; cover_overlap; material: the new material of every ply, by id from materials, or "stated"; ply_thickness: of every ply; '
                            'added_material and added_thickness: of the plies put in alone, when the sentence gives them their own); value (what it is now, the result); unit (of the value: mm, in, plies, steps, or empty; for a sentence in cm or another unit give the value in mm); '
                            'working (how the value follows, as plain arithmetic with + - * / pi and brackets, each length with its unit: "30 mm" when the sentence says the value itself; "24 mm + 2 * 3 mm" for 3 mm more all round; '
                            '"24 mm * (1 + 20 %)"; "2 * 9 mm" for a radius; "95 mm - 60 mm" for a width told by its two ends, its middle then "(60 mm + 95 mm) / 2"; "200 mm - 45 mm" for 45 mm in from an edge at 200; "16 - 5" plies deep '
                            'when 5 of 16 are left sound; "7 - 3 + 1" for plies 3 to 7; "16 / 2" for down to the middle plane; "2.56 mm / 16" for a ply when the whole wall is given; the number alone for a count the sentence says itself; empty for a name or a word); '
                            'words (the words of the sentence the value comes from, copied character for character, with every number the working takes from them); '
                            'from (for damage_x, damage_y or damage_z measured from an end, an edge or a drawn hole: its id from ends_and_edges or drawn_holes; empty for one moved from where it was, or told as x or y). '
                            'A size told as a change starts from the size held_part gives. A distance is across the end or edge it is measured from. With x to the right and y up, left is low x and lower is low y. '
                            'Plies are counted from side A unless the sentence counts from the other side; damage through the last plies alone is on side_b. "The hole", when nothing tells it from a drawn hole, is the damage only if the sentence cannot mean the drawn one'),
                'plies': ('when plies are added, taken out, turned or laid up anew: every ply of the wall as it then is, from side A to side B, one entry each: "3" for ply 3 of plies_from_side_a as it was, "1-8" for a run of them, "4=45" for ply 4 turned to 45, "4" before "3" where the two change places, '
                          '"new 45" for one put in; a whole new layup, with all its plies written out, is all "new"; [] when no ply\'s angle or place changes, a new material or thickness alone included'),
                'plies_words': 'the words of the sentence that change the plies, copied character for character, with every number they give; an empty string with plies []'}),
    Tool(group=GROUP, name='answer', kind='reads', fits=PART, doors=PART_PLANNER, carries='answer',
         words="Answer a question about the result of the solve, from the result's own values, after it.",
         takes={'question': "the engineer's question about the result, in one short sentence"}),
    Tool(group=GROUP, name='coupon', kind='changes', fits=PART, doors=PART_PLANNER, carries='coupon',
         words=('Open the part as an open-hole tension coupon of its own sizes on the FEA page, where a coupon is worked: the stress round '
                "its hole and across its width, the stress concentration factor and each ply's stresses. Only for a part that shows "
                "open_hole_coupon, and the plan's only step: the coupon's own assistant there reads the rest of the sentence, its "
                'material, layup, load and what to read of the result.'),
         takes={'direction': 'the direction of the pull when the sentence names an axis for it, or null when it says the pull is along '
                             "the panel's length or names no axis"}),
)


TOOLS: tuple[Tool, ...] = (*MCP_TOOLS, *STEPS)
