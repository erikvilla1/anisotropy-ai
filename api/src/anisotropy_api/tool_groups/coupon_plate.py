"""The tool list's `coupon_plate` group (ADR-0183 amendment 1): the coupon's and the plate's tools, defined once here.

- `STEPS`: the coupon and plate planner's steps (ADR-0144), shown by `planner.py` (door `planner`), which makes its `TOOL_WORDS` from
  them. A plate's supports and loads (`hold`, `move`, `force`, `pressure`, `free`, `unload`) fit a plate alone, since a coupon is held and
  loaded by its test's grips; `material`, `size`, `stack` and `setting` (the form's rows, each its owning agent's,
  ADR-0210 amendment 3), `layup`, `run` and `answer` fit both. Each is carried by its plan's approval as the change of
  `setup_tools.ACTIONS` of its name, the run the server starts, or the answer the page gives.
- `MCP_TOOLS`: the MCP server's coupon and plate tools (ADR-0107), written there by hand around this entry: the server reads its
  arguments' descriptions from the list (`anisotropy_mcp/tool_list.py`), and its test holds each tool's docstring, whitespace made single
  spaces, and its schema, titles aside, to the entry, so the two cannot drift.

Every word is as it was on main (189683c) when the list was made: `api/tests/test_tool_list_coupon_plate.py` and
`mcp-server/tests/test_tool_list_coupon_plate.py` hold the planner's view and schema and the MCP server's tools to what they showed then
(`tests/fixtures/tool-list/coupon-plate-*.json`). A word changed here changes what a model reads: that is a change of its own, proved by
the question banks.
"""

from __future__ import annotations

from typing import Any

from ..tool_list import Route, Tool

GROUP = "coupon_plate"
PLANNER = ("planner",)
MCP = ("mcp",)

PLATE_SETUP = ('The model as the workspace keeps it: {"form": the coupon form\'s rows by key, each as text, with "test": "plate" '
               '("length": "250", "ply_1": "45", ...), "plate": {"supports": [...], "loads": [...], "regions": [...]}}; a new plate\'s '
               'lists are empty, and a setup_after from preview_plate_change is passed back as it came')
SHAPE_SETUP = ('The model as the workspace keeps it: {"form": the coupon form\'s rows by key, each as text ("length": "250", "ply_1": "0", '
               '..., one row a ply; a blank size is left to the standard and the software), "plate": {"supports": [...], "loads": [...], '
               '"regions": [...]}}; a coupon\'s lists are empty, and a setup_after from preview_shape_change is passed back as it came')
RESULT_ID = 'The result_id solve_coupon returned'
# One change to a plate (ADR-0143) and to a coupon's or a plate's shape (ADR-0148), as the MCP server's preview tools take them
PLATE_CHANGE: dict[str, Any] = {'additionalProperties': False,
                                'description': "One change to a plate (ADR-0143), as the API's tools take it.",
                                'properties': {'action': {'description': 'hold: the region holds dofs, in place of its hold. move: the '
                                                                         'region moved along dof 1-3 or turned about dof 4-6 by value. '
                                                                         'force: value, the total over the region, along dof 1-3 signed, '
                                                                         'or with sense tension or compression on a straight edge. '
                                                                         'pressure: value on an area, positive pressing down, uniform or '
                                                                         "with distribution sine. free: the region's holds removed. "
                                                                         "unload: its loads removed. row: the form's row key set to value",
                                                          'enum': ['hold', 'move', 'force', 'pressure', 'free', 'unload', 'row'],
                                                          'type': 'string'},
                                               'region': {'anyOf': [{'maxLength': 80, 'type': 'string'}, {'type': 'null'}],
                                                          'default': None,
                                                          'description': 'A region read_plate names: Edge-Bottom, Edge-Top, Edge-Left, '
                                                                         'Edge-Right, Face, ...'},
                                               'dofs': {'anyOf': [{'items': {'type': 'integer'}, 'maxItems': 6, 'type': 'array'},
                                                                  {'type': 'null'}],
                                                        'default': None,
                                                        'description': 'For hold: the directions held, each once: 1 to 3 along x, y, z; 4 '
                                                                       'to 6 about them'},
                                               'dof': {'anyOf': [{'maximum': 6, 'minimum': 1, 'type': 'integer'}, {'type': 'null'}],
                                                       'default': None,
                                                       'description': 'For move (1-6) or a signed force (1-3): the direction'},
                                               'sense': {'anyOf': [{'enum': ['tension', 'compression'], 'type': 'string'},
                                                                   {'type': 'null'}],
                                                         'default': None,
                                                         'description': 'For a force on a straight edge, instead of dof'},
                                               'value': {'anyOf': [{'type': 'number'}, {'type': 'string'}, {'type': 'null'}],
                                                         'default': None,
                                                         'description': 'The value as the engineer wrote it; blank for a row clears it'},
                                               'unit': {'anyOf': [{'maxLength': 20, 'type': 'string'}, {'type': 'null'}],
                                                        'default': None,
                                                        'description': 'The unit the engineer wrote (kN, MPa, mm, degrees, ...); leave out '
                                                                       "for the model's own. Never convert"},
                                               'distribution': {'anyOf': [{'enum': ['uniform', 'sine'], 'type': 'string'},
                                                                          {'type': 'null'}],
                                                                'default': None,
                                                                'description': 'For pressure: sine when the engineer gives it as a sine '
                                                                               "over the area, the value at the area's middle falling as a "
                                                                               'double half-sine to nothing on its sides; leave out for a '
                                                                               'uniform pressure'},
                                               'key': {'anyOf': [{'maxLength': 40, 'type': 'string'}, {'type': 'null'}],
                                                       'default': None,
                                                       'description': "For row: the row's key, as describe_coupon_form names it"}},
                                'required': ['action'],
                                'type': 'object'}
SHAPE_CHANGE: dict[str, Any] = {'additionalProperties': False,
                                'description': "One change to a coupon's or a plate's shape (ADR-0148), as the API's shape tools take it.",
                                'properties': {'action': {'description': 'set: the size set to value. scale: the size times factor. add: '
                                                                         'value, signed, added to the size. feature: the feature turned on '
                                                                         '(with sizes) or off',
                                                          'enum': ['set', 'scale', 'add', 'feature'],
                                                          'type': 'string'},
                                               'size': {'anyOf': [{'maxLength': 40, 'type': 'string'}, {'type': 'null'}],
                                                        'default': None,
                                                        'description': "For set, scale and add: a size's key as read_shape names it "
                                                                       '(length, width, tab_length, ...)'},
                                               'value': {'anyOf': [{'type': 'number'}, {'type': 'string'}, {'type': 'null'}],
                                                         'default': None,
                                                         'description': 'For set: the new size; for add: the amount, negative to take '
                                                                        'away. As the engineer wrote it'},
                                               'unit': {'anyOf': [{'maxLength': 20, 'type': 'string'}, {'type': 'null'}],
                                                        'default': None,
                                                        'description': 'The unit the engineer wrote (mm, in, m, ...); leave out for the '
                                                                       "model's own. Never convert"},
                                               'factor': {'anyOf': [{'type': 'number'}, {'type': 'string'}, {'type': 'null'}],
                                                          'default': None,
                                                          'description': 'For scale: the factor above 0 other than 1 (1.2 for 20 % larger, '
                                                                         '0.5 for half)'},
                                               'feature': {'anyOf': [{'enum': ['tabs', 'hole', 'dog_bone'], 'type': 'string'},
                                                                     {'type': 'null'}],
                                                           'default': None,
                                                           'description': 'For feature: the feature read_shape lists'},
                                               'on': {'anyOf': [{'type': 'boolean'}, {'type': 'null'}],
                                                      'default': None,
                                                      'description': 'For feature: true to turn it on, false to turn it off'},
                                               'sizes': {'anyOf': [{'additionalProperties': {'anyOf': [{'type': 'number'},
                                                                                                       {'type': 'string'}]},
                                                                    'maxProperties': 8,
                                                                    'type': 'object'},
                                                                   {'type': 'null'}],
                                                         'default': None,
                                                         'description': "For feature on: each size the feature needs (read_shape's "
                                                                        '`needs`), by key, as the engineer stated it; none is chosen for '
                                                                        'them'}},
                                'required': ['action'],
                                'type': 'object'}

# The coupon's and plate's planner's steps (ADR-0144), in the order it offers them: each carried by its plan's approval as the change of
# `setup_tools.ACTIONS` of its name, or as the run the server starts (`run`) or the answer the page gives (`answer`).
STEPS: tuple[Tool, ...] = (
    Tool(group=GROUP, name='hold', kind='changes', fits=('plate',), doors=PLANNER, carries='hold',
         words='Hold a region of the plate in the directions given; it takes the place of the hold the region had.',
         takes={'region': 'the region, by name',
                'dofs': 'the directions held, each once: 1, 2, 3 along x, y, z and 4, 5, 6 about them; clamped, fixed or built-in is all '
                        'six; pinned is 1, 2 and 3; simply supported is 3 alone, and never pinned, with 1 or 2 only where the sentence '
                        'itself also holds the edge along x or y'}),
    Tool(group=GROUP, name='move', kind='changes', fits=('plate',), doors=PLANNER, carries='move',
         words='Move a region by a set amount along one direction, or turn it about one.',
         takes={'region': 'the region, by name',
                'dof': 'the direction: 1, 2, 3 along x, y, z, or 4, 5, 6 about them',
                'value': 'the amount as the sentence writes it',
                'unit': 'the unit written beside it, or null'}),
    Tool(group=GROUP, name='force', kind='changes', fits=('plate',), doors=PLANNER, carries='force',
         words="A force on a region, the total over it; it takes the place of the region's force along that direction.",
         takes={'region': 'the region, by name',
                'sense': 'tension or compression on a straight edge, which takes its direction from the edge; null when a direction is '
                         'given',
                'dof': 'the direction, 1, 2 or 3 (x, y, z), with the value signed; null when a sense is given',
                'value': 'the force as the sentence writes it',
                'unit': 'the unit written beside it, or null'}),
    Tool(group=GROUP, name='pressure', kind='changes', fits=('plate',), doors=PLANNER, carries='pressure',
         words="A pressure on an area, positive pressing down on the plate; it takes the place of the area's pressure.",
         takes={'region': 'the area, by name',
                'value': 'the pressure as the sentence writes it, with a minus sign for suction',
                'unit': 'the unit written beside it, or null',
                'distribution': "sine when the sentence gives the pressure as a sine over the area, or as cosines of x and y measured from "
                                "the area's middle, its value at the area's middle falling as a double half-sine to nothing on its sides; "
                                'null for a uniform pressure'}),
    Tool(group=GROUP, name='free', kind='changes', fits=('plate',), doors=PLANNER, carries='free',
         words='Remove every hold and set move on a region.',
         takes={'region': 'the region, by name'}),
    Tool(group=GROUP, name='unload', kind='changes', fits=('plate',), doors=PLANNER, carries='unload',
         words='Remove every load on a region.',
         takes={'region': 'the region, by name'}),
    # the form's rows, each set by the step of the agent that owns it (ADR-0210 amendment 3, `planner.row_tool`): each is a row change
    Tool(group=GROUP, name='setting', kind='changes', fits=('coupon', 'plate'), doors=PLANNER, carries='row',
         words="Set a row of how the model is tested and meshed, by its key: the test and its standard, the loading type and its "
               "value, the grips, the strain measurement, the element size.",
         takes={'key': "the row's key, from the rows listed with this tool",
                'value': "the value as the sentence writes it, or a choice of the row's",
                'unit': 'the unit written beside it, or null'}),
    Tool(group=GROUP, name='size', kind='changes', fits=('coupon', 'plate'), doors=PLANNER, carries='row',
         words="Set a row of the coupon's or the plate's size, by its key: a length, a width, a thickness, a span, a hole's diameter, "
               "the tabs.",
         takes={'key': "the row's key, from the rows listed with this tool",
                'value': "the value as the sentence writes it, or a choice of the row's",
                'unit': 'the unit written beside it, or null'}),
    Tool(group=GROUP, name='material', kind='changes', fits=('coupon', 'plate'), doors=PLANNER, carries='row',
         words="Set a row of the ply material or of the failure check, by its key: the library material, an own material's constants, "
               "G13 and G23, the failure criterion.",
         takes={'key': "the row's key, from the rows listed with this tool",
                'value': "the value as the sentence writes it, or a choice of the row's",
                'unit': 'the unit written beside it, or null'}),
    Tool(group=GROUP, name='stack', kind='changes', fits=('coupon', 'plate'), doors=PLANNER, carries='row',
         words="Set a row of the plies, by its key: one ply's angle, whether the stack is mirrored, the ply thickness.",
         takes={'key': "the row's key, from the rows listed with this tool",
                'value': "the value as the sentence writes it, or a choice of the row's",
                'unit': 'the unit written beside it, or null'}),
    Tool(group=GROUP, name='layup', kind='changes', fits=('coupon', 'plate'), doors=PLANNER, carries='layup',
         words="Set the whole layup at once, bottom ply first: every ply's angle and whether it is mirrored about the mid-plane.",
         # a list of angles is read as the bracketed layup is (setup_tools.layup_parts); a row for each ply would crowd the plan past
         # its most steps (ADR-0144 amendment 17)
         takes={'value': 'the layup exactly as the sentence writes it, brackets and all, such as [45/0/-45/90]s or [±45/0₂]s, '
                         'or the list of its angles, bottom ply first, such as 45, -45, 0, 90, copied as written without the word '
                         'degrees'}),
    Tool(group=GROUP, name='run', kind='starts_run', fits=('coupon', 'plate'), doors=PLANNER, carries='run',
         words='Run the analysis of the model as it then stands, after every change before it.',
         takes={}),
    Tool(group=GROUP, name='answer', kind='reads', fits=('coupon', 'plate'), doors=PLANNER, carries='answer',
         words="Answer a question about the result of the run, from the result's own checks and values, after the run.",
         takes={'question': "the engineer's question about the result, in one short sentence"}),
)

# The MCP server's coupon and plate tools (ADR-0107), each written there by hand around this entry: its words are the tool's docstring with
# the whitespace made single spaces, and its input the schema the server shows, titles aside.
MCP_TOOLS: tuple[Tool, ...] = (
    Tool(group=GROUP, name='describe_coupon_form', kind='reads', fits=('coupon', 'plate'), doors=MCP, route=Route('GET', '/v1/coupon-tests'),
         words=("The rows a coupon setup is made of: each row's key, what it means, whether it is required, its choices and its default; "
                'which tests this API offers; and an example. Read it once before check_setup or solve_coupon.'),
         input={'type': 'object', 'properties': {}}),
    Tool(group=GROUP, name='check_setup', kind='checks', fits=('coupon', 'plate'), doors=MCP, route=Route('POST', '/v1/coupon-jobs/check'),
         words=('Judge a coupon setup without solving it: item by item (units, geometry, material, laminate, constraints, load, mesh), as '
                'the full run would judge it, with the rows to change where an item fails.'),
         input={'type': 'object',
                'properties': {'values': {'additionalProperties': True,
                                          'description': 'The setup: the coupon form\'s rows by key (describe_coupon_form), e.g. {"test": '
                                                         '"unnotched tension", "angles": [45, 0, -45, 90], "symmetric": "yes", ...}',
                                          'type': 'object'}},
                'required': ['values']}),
    Tool(group=GROUP, name='read_plate', kind='reads', fits=('plate',), doors=MCP, route=Route('POST', '/v1/workspace/setup'),
         words=('Read a plate as the workspace reads it: its units and size, every region it can be held and loaded on with where it lies '
                'and whether it is an end (across the width, where a pull along the plate acts) or a side (along the length), and what is '
                'held and loaded, one line each. The rows as written: nothing is computed.'),
         input={'type': 'object',
                'properties': {'setup': {'additionalProperties': True, 'description': PLATE_SETUP, 'type': 'object'}},
                'required': ['setup']}),
    Tool(group=GROUP, name='preview_plate_change', kind='checks', fits=('plate',), doors=MCP, route=Route('POST', '/v1/workspace/setup-changes'),
         words=("Preview changes to a plate's supports, loads or rows, never applied: every change is made on a copy, or none, with the "
                'reason for each refused one. Returns the lines of what changed, the setup after, and its values for check_setup and '
                'solve_coupon.'),
         input={'type': 'object',
                '$defs': {'PlateChange': PLATE_CHANGE},
                'properties': {'setup': {'additionalProperties': True, 'description': PLATE_SETUP, 'type': 'object'},
                               'changes': {'description': 'The changes, made in order',
                                           'items': {'$ref': '#/$defs/PlateChange'},
                                           'maxItems': 24,
                                           'minItems': 1,
                                           'type': 'array'}},
                'required': ['setup', 'changes']}),
    Tool(group=GROUP, name='read_shape', kind='reads', fits=('coupon', 'plate'), doors=MCP, route=Route('POST', '/v1/workspace/shape'),
         words=("Read a coupon's or a plate's shape as CAD makes it: each size with the names it is asked by, its unit and its value, or "
                'the size the standard or the software chose for a blank one with its reason; the features it may have and which it has; '
                "the zones its plies fill; the standard's own coupon sizes; and what the analysis's setup check says about the shape. "
                'Nothing is computed or kept.'),
         input={'type': 'object',
                'properties': {'setup': {'additionalProperties': True, 'description': SHAPE_SETUP, 'type': 'object'}},
                'required': ['setup']}),
    Tool(group=GROUP, name='preview_shape_change', kind='checks', fits=('coupon', 'plate'), doors=MCP, route=Route('POST', '/v1/workspace/shape-changes'),
         words=("Preview changes to a coupon's or a plate's shape, never applied: a size set, scaled or added to (the analysis works the "
                'new size out), or a feature turned on or off, every change made on a copy or none, with the reason for each refused one. '
                'Returns the lines of what changed, what the setup check says about the shape after (judged), the shape after, and the '
                'setup after.'),
         input={'type': 'object',
                '$defs': {'ShapeChange': SHAPE_CHANGE},
                'properties': {'setup': {'additionalProperties': True, 'description': SHAPE_SETUP, 'type': 'object'},
                               'changes': {'description': 'The changes, made in order',
                                           'items': {'$ref': '#/$defs/ShapeChange'},
                                           'maxItems': 24,
                                           'minItems': 1,
                                           'type': 'array'}},
                'required': ['setup', 'changes']}),
    Tool(group=GROUP, name='solve_coupon', kind='starts_run', fits=('coupon', 'plate'), doors=MCP, route=Route('POST', '/v1/coupon-jobs/live'),
         words=('Check a coupon setup and, when nothing blocks, solve it as a preview. Returns the answer (which ply fails first, by which '
                "criterion, where, and at what multiple of the applied loading), the setup as it was read, the package's own sentences, "
                'and a result_id to ask further questions with. A preview: no mesh study, no check by a second solver, no report.'),
         input={'type': 'object',
                'properties': {'values': {'additionalProperties': True,
                                          'description': "The setup: the coupon form's rows by key (describe_coupon_form)",
                                          'type': 'object'}},
                'required': ['values']}),
    Tool(group=GROUP, name='result_values', kind='reads', fits=('coupon', 'plate'), doors=MCP, route=None,
         words=("The stresses and strains of one element, ply by ply, in each ply's fibre axes, as the solve stored them, with what each "
                'failure criterion says of that ply there. S11, S22, S12: stress along the fibres, across them, and in-plane shear. E11, '
                "E22, E12: the strains. S13, S23: a shell's shear through the thickness in the fibre axes. SX, SY, SXY, SXZ, SYZ: the same "
                "ply's stress in the laminate axes x and y, which do not turn with the ply; a drawing's or a paper's τxz is SXZ, never S13 "
                'or S23.'),
         input={'type': 'object',
                'properties': {'result_id': {'description': RESULT_ID, 'type': 'string'},
                               'element': {'description': "The element's number as the model labels it, e.g. 183", 'type': 'integer'},
                               'plies': {'anyOf': [{'items': {'type': 'integer'}, 'type': 'array'}, {'type': 'null'}],
                                         'default': None,
                                         'description': 'Plies counted from the bottom face, starting at 1; leave out for every ply'},
                               'quantities': {'anyOf': [{'items': {'enum': ['S11',
                                                                            'S22',
                                                                            'S12',
                                                                            'Mises',
                                                                            'Tresca',
                                                                            'Max. Principal',
                                                                            'Mid. Principal',
                                                                            'Min. Principal',
                                                                            'Pressure',
                                                                            'E11',
                                                                            'E22',
                                                                            'E12',
                                                                            'S13',
                                                                            'S23',
                                                                            'SX',
                                                                            'SY',
                                                                            'SXY',
                                                                            'SXZ',
                                                                            'SYZ'],
                                                                   'type': 'string'},
                                                         'type': 'array'},
                                                        {'type': 'null'}],
                                              'default': None,
                                              'description': 'Leave out for every quantity'}},
                'required': ['result_id', 'element']}),
    Tool(group=GROUP, name='result_extreme', kind='reads', fits=('coupon', 'plate'), doors=MCP, route=None,
         words=("Where a stress or a strain is largest: the value, its ply and element, the plies tied at that value, and each ply's own "
                'extreme. A stored value is picked out; nothing is averaged or derived.'),
         input={'type': 'object',
                'properties': {'result_id': {'description': RESULT_ID, 'type': 'string'},
                               'quantities': {'description': 'The quantities to find the extreme of',
                                              'items': {'enum': ['S11',
                                                                 'S22',
                                                                 'S12',
                                                                 'Mises',
                                                                 'Tresca',
                                                                 'Max. Principal',
                                                                 'Mid. Principal',
                                                                 'Min. Principal',
                                                                 'Pressure',
                                                                 'E11',
                                                                 'E22',
                                                                 'E12',
                                                                 'S13',
                                                                 'S23',
                                                                 'SX',
                                                                 'SY',
                                                                 'SXY',
                                                                 'SXZ',
                                                                 'SYZ'],
                                                        'type': 'string'},
                                              'minItems': 1,
                                              'type': 'array'},
                               'sense': {'default': 'magnitude',
                                         'description': 'largest: with its sign, the most tensile; smallest: the most compressive; '
                                                        'magnitude: the largest absolute value. Shear, Mises and Tresca are always read by '
                                                        'magnitude.',
                                         'enum': ['largest', 'smallest', 'magnitude'],
                                         'type': 'string'},
                               'region': {'default': 'default',
                                          'description': 'default (the gauge section where the coupon has one, else the whole model), '
                                                         "gauge, whole, or a region's name from can_be_asked.regions",
                                          'type': 'string'},
                               'plies': {'anyOf': [{'items': {'type': 'integer'}, 'type': 'array'}, {'type': 'null'}],
                                         'default': None,
                                         'description': 'Plies counted from the bottom face, starting at 1; leave out for every ply'}},
                'required': ['result_id', 'quantities']}),
    Tool(group=GROUP, name='explain_result', kind='reads', fits=('coupon', 'plate'), doors=MCP, route=Route('POST', '/v1/workspace/theory-sections'),
         words=("What to answer a question of why from: the result's fact sheet (the numbers the engine computed), the package's own "
                "sentences, and the sections of Anisotropy's theory pages the question's words find, with their text. Answer only from "
                'these, and name the section.'),
         input={'type': 'object',
                'properties': {'result_id': {'description': RESULT_ID, 'type': 'string'},
                               'question': {'description': "The engineer's question of why, in their words",
                                            'maxLength': 2000,
                                            'minLength': 1,
                                            'type': 'string'}},
                'required': ['result_id', 'question']}),
    Tool(group=GROUP, name='show_working', kind='reads', fits=('coupon', 'plate'), doors=MCP, route=None,
         words=("The working behind the first ply to fail: each step's formula, the same formula with the result's numbers put in, and the "
                'value it gives, written by the fea package (LaTeX). Show the formulas as written; do not redo the arithmetic. With '
                '`step`, that one step of the criterion named, or of the criterion that fails first.'),
         input={'type': 'object',
                'properties': {'result_id': {'description': RESULT_ID, 'type': 'string'},
                               'criterion': {'anyOf': [{'type': 'string'}, {'type': 'null'}],
                                             'default': None,
                                             'description': 'max_stress or tsai_hill; leave out for every criterion that has its working'},
                               'step': {'anyOf': [{'enum': ['strain', 'stress', 'criterion', 'loading'], 'type': 'string'},
                                                  {'type': 'null'}],
                                        'default': None,
                                        'description': "One step alone, when the engineer names one quantity: strain (the ply's strain in "
                                                       "its fibre axes), stress (the ply's stress from its strain), criterion (the failure "
                                                       'index) or loading (the load at first ply failure); leave out for the whole '
                                                       'working'}},
                'required': ['result_id']}),
)

TOOLS: tuple[Tool, ...] = (*STEPS, *MCP_TOOLS)
