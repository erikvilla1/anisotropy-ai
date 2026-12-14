# ADR-0215: A part is matched to a library design by fitting the design's named sizes to it, and its sizes change only when the redrawn part is the same part

- Status: Proposed; a design built with any moves is fitted by drawing it since amendment 1; a solid file is matched at its mid-surface and a part no design is rebuilt from its file (ADR-0226) since amendment 2; a matched file taken moves onto its drawing with its setup by [ADR-0226](ADR-0226-any-flat-part-read-from-a-file-is-rebuilt-as-named-sizes-and-drawn-again-to-prove-it.md) amendment 1; a sentence with no part yet shows the list of stages the library's designs since amendment 3; a NACA airfoil named in a statement sizes a design's airfoil, and a part made before a design named more sizes keeps its own, since amendment 4; the FEA start starts a part of the library its statement names since amendment 5
- Date: 2026-12-10
- Decided by: Founder, 2026-12-10 ("ok let's create the plan and i want it done fast so parallel agents deployed etc, make no mistakes" and "everything should be on and i approve the plan", on the design library build plan) | Drafted by: Claude Code
- Related: [ADR-0206](ADR-0206-the-model-tree-is-built-by-the-agents-on-one-general-model-no-template-is-picked-first-and-a-part-stated-in-words-is-drawn-as-the-file-a-part-brought-in-is-read-from.md), [ADR-0167](ADR-0167-any-part-is-read-from-a-step-file-into-a-part-map-of-bodies-and-thin-walls-found-by-faces-that-face-each-other-across-the-material-thinnest-first-and-what-is-not-understood-is-listed-not-guessed.md), `fea/src/anisotropy_fea/part_fit.py`, `fea/tests/test_part_fit.py`, `api/src/anisotropy_api/schemas.py` (`model_problem`), `lib/studio-api.ts` (`readKeptModel`)
- Area: fea, api, website, assistant

## Context

The design library build gives the product designs: a part described once with named sizes (`anisotropy.drawn-part.v2`, ADR-0213) and
kept on a shelf (ADR-0214). This record is the third stream of that build: the library in the part flow. A customer reaches a design
through two doors. They bring a STEP file that is a design at other sizes, or they state a part in words.

A file brought in is read into a part map (ADR-0167). The map holds no named size: it holds walls, edges and holes, each with a place.
The file lies in any position. A model's record (`anisotropy.model.v1`, ADR-0206 amendment 6) keeps a map, a setup, sources and the
description a part was drawn from; it refuses a key it does not know.

Every number of a design's move is a plain number or a reference to named sizes, value = sum of times x size + plus. That is linear in
the sizes.

## Options considered

1. Ask the model which design a file is and what its sizes are. Rejected: a size is a measurement, and a measurement read off a file
   by a model is a number nobody computed (ADR-0001). It also costs a request for every file opened.
2. Measure each size by a rule written for each design (a rib's chord, a bracket's leg). Rejected: a rule per design is a planner per
   kind of part, which the build forbids; a new design would need new code.
3. Search the sizes by redrawing: draw the design at trial sizes with the CAD kernel until its map equals the file's. General, but
   each trial is a kernel run, the map is not smooth in the sizes, and a count is whole.
4. Fit the sizes by algebra, then check by one redraw. Read what the map measures (a hole's centre and diameter, a straight edge's
   centre, a wall's two spans), pair each with the number of the description it is, and solve the linear equations for the sizes and
   the motion that lays the file in the description's axes. Then draw the description once at the fitted sizes and compare maps.
   Chosen.

For where the match is kept: a new table beside the model (rejected, a second record of one model to keep in step), or one additive
key on the model's record (chosen).

## Decision

1. **The fit is algebra and proposes; the redraw decides.** `part_fit.fit_sizes(description, part_map)` answers the design's sizes at
   which its description is the read part, which sizes the file's shape gave (`measured`) and which were left at the design's value
   (`kept`), the motion from the file to the description's axes, and the largest misfit; or no sizes and the reason in one sentence.
   A size the map does not measure (an angle, a notch's size) stays at the design's value. Whether the sizes may be changed is decided
   by drawing the description at the fitted sizes and comparing that drawing's map with the file's within tolerance
   (`part_recipe.same_part`). A part that fits but does not redraw as the same part is shown its match and its sizes as read, and is
   told a direct edit of the file is needed to change them.
2. **What the fit covers.** A design of one flat sheet (rectangle, polygon or airfoil outline) and its cutouts, on a part of one flat
   wall. The file may lie anywhere, turned or with side A down: eight starting turns are tried, holes and edges are paired by least
   summed distance, and the pairing and the solve are repeated until the pairing stays. One count of a repeat is solved from the
   part's number of holes. Any other design answers the reason, never a guess. Other moves (flange, profile, tube) are added by
   stating what the map measures of them, not by a rule for a kind of part.
3. **A weak pull to the design's own sizes** (weight 1e-4 against 1 for a measurement) decides only what the file leaves open, and
   between turns that fit equally (a rectangle with no holes fits both ways round) the one nearest the design's sizes is taken.
4. **The model's record gains `design`**: null, or `{id, sizes}`, the library design's id and its named sizes as this part has them,
   each a finite number under a name ending in `_mm`, `_count` or `_degrees`. Nothing else is kept under it. The sizes can be changed
   only while `drawn` holds the description that draws the part.
5. **Always on.** The founder approved the plan with everything on, so nothing here reads a switch.

## As built (2026-12-10)

**Door 1, a file brought in.** `fea/src/anisotropy_fea/part_fit.py` (`fit_sizes`, `fit_all`, `match_design`, `form_of`, `value_of`,
`Fit`); `studio_tool.py part-match` (every design fitted by algebra, the first three that fit drawn); `LiveSolver.match_part`;
`POST /v1/part-matches` {part_map}, which holds the part against the designs the requester may see, the closest by the library's
find first, and answers `matched` only with a design whose redrawn part is the same part; the `design` key in
`schemas.model_problem` and in the page's `readKeptModel` and `saveModel`; on the part's page a Design group in the tree
(`lib/one-tree.ts` `designRows`), the match offered dashed under it with "Use these named sizes" and "Not this design"
(`part-context.tsx` `takeDesign`, `leaveDesign`). No model is asked.

**Door 2, a part stated in words.** The planner of a part's shape (`part_start.py`, the CAD stage's) is shown at most three designs
the library's find answers for the statement's words (`library_for`), with the step `use_design` {design, sizes: each a name, the
value and unit as written, and its quote} and one rule for it; with no design found it is shown exactly what it was shown before.
Code keeps the step only when the design was shown, each size is the design's own and given once, each value is a number the
statement writes with a unit its quote writes, no number of a size's quote is left out, and a number written only as a length is not
taken as a count. Code then copies the design's description, puts the sizes in, has it drawn once, and keeps on the step the
description, the design {id, sizes}, where each size came from (`said` with its quote, or `agent`) and the sizes proposed. Where the
design's own lengths do not fit a part of the size given and the statement gives the design's largest length, the lengths not given
follow it in proportion and stay proposals (`_scaled`); the design's own values are always tried first. The stage's draw route draws
that description; the page names the design on the model as the drawn file is read (`statedDesign`, `open(file, stated)`), and a
size whose source is the agent stays drawn as a proposal in the tree. In the start box, on deployments that work in stages, a
statement the library names a design in, before any word of another kind of work, goes to the part's page whatever other page a
word of it would open (`namedDesignStarts`; "a wing rib with a 450 mm chord" is a rib, "a 2 m wing with ribs every 200 mm" a wing).
The orchestrator's view of the CAD agent names `use_design` among its tools.

**A named size changed by a sentence.** On a part whose model names a library design and holds the description that draws it, the
page sends the design {id, sizes, description} with each request. The orchestrator then offers the CAD agent with the one step
`change_size` (`orchestrator.offer(kind, part_held, sized)`; `sized` without a held part is refused in code; with `sized` false the
request sent to the model is what it was). A CAD stage stands alone, its words are quotes of the sentence, and it waits for the
engineer; the stage after it is planned only once the part is drawn again, on the map and the setup the page then sends. The stage's
planner (`part_start.make_resize`) is shown the design with each size at the part's value and states one step a size changed:
{name, value, unit, how: to, more or less}. Code keeps a step only when the size is the design's and changed once, the value is a
number the sentence writes with the unit its quote writes, and a number written only as a length is no count; the sum for "more"
and "less" is done by code; a count stays a whole number of 1 or more and a length above zero; and the part must draw at the new
sizes. Approved, the draw route (`POST /v1/part-requests/{id}/stages/{n}/draw` with {part_map, setup}) has the fea tool
`part-resize` draw the new description and carry the setup over (`part_replace.replace_setup`,
[ADR-0213](ADR-0213-a-part-is-described-by-named-sizes-and-building-moves-and-every-drawing-is-read-back-by-the-part-reader-before-it-is-answered.md)).
A setup that holds anything is carried only after the old description is drawn and the page's map is shown to be that drawing's, by
ids and centres within 0.01 mm; otherwise nothing is changed and the reason is said. The page reads the new file in place of the old
on the same model (`part-context.tsx` `redraw`): the model keeps its id and its sources, the changed sizes take the source `said`
with the sentence's words, the kept file and the saved record are replaced, the old result is put away, and what could not be
carried is listed in the conversation under "Not carried over to the part drawn again". Each model call is counted under the
request's trace as every stage's is.

The match is also said in the conversation, in the card that says what the part reads as (`lib/one-tree.ts` `designWords`,
`part-chat.tsx`): proposed, with how many of its named sizes the file's shape gave and the same two answers as the tree; taken, that
a sentence can change a size. A request's own stage card shows a design only through its steps (`use_design`, `change_size`), since
a file's match is proposed before any request is asked. (Designs of several walls are fitted since amendment 1.) The start box's own plan (deployments that do not work in stages) draws a design's description
and does not name the design on the model. A size is changed only on a part whose model names a design: a part read from a file
with no design taken answers as before, and a change that no named size makes is listed as not read.

Three things the build found that the plan did not state:

- **A part's holes and edges can leave its place open.** In a design whose every hole place is a named size (the library's wing rib),
  sliding the whole part along its chord fits as well. `match_design` therefore takes the part's place from its first drawing: the
  centre of the outline with its holes filled (from the wall's centre and area and each round hole's) depends on the outline alone,
  so the file's is laid on the drawing's and the sizes are solved again. With a hole of no stated area the walls' own centres stand
  in and the place is taken again from the next drawing, at most three times.
- **A part can fit more than one way round.** Every turn that fits is tried, the one nearest the design's own sizes first, until a
  drawing is the same part; at most ten drawings for one design.
- **Two outlines of one area and size can be two shapes.** `same_part` compares a wall's edges by their count. An airfoil turned end
  for end has the same centre, area, size and count. `match_design` also compares each edge's centre and length
  (`_edges_agree`) until `same_part` does.

## Why (evidence)

- `cd fea && uv run pytest -q tests/test_part_fit.py`: 16 passed. Parts are drawn by `drawn_part` or `part_recipe` and read by
  `part_map`, so the fit is given what a file gives. The design's own part gives the design's own sizes exactly. A panel of other
  sizes with five holes at another pitch gives its six sizes exactly, the count included. The same map turned in its plane, laid side
  A down, or turned 37 degrees about a skew axis and shifted gives the same sizes, and the answered motion lays each hole within
  0.0001 mm of where the fitted description draws it. Scattered holes, no holes, two repeats and a design with a flange each answer
  their reason.
- The same file: the library's two flat designs (`library/designs/flat-wing-rib.json`, `lightened-plate.json`), each drawn at its
  own sizes and with every length 1.3 times larger, turned and laid side A down, are matched, their sizes read to 0.002 mm, and
  found changeable. A slot where the design has a round hole fits and is not changeable, with the difference said. Five holes in a
  line fit a rib's hole places and are not changeable: the fit proposes, the drawing decides.
- `cd api && uv run pytest -q tests/test_projects.py`: 21 passed; a model keeps its design and refuses seven malformed ones.

## Consequences

A new design needs no code to be recognised when it is a sheet with cutouts. A file is matched without a model request. The fit
depends on the map stating holes, edges and spans as it does today (ADR-0167); a change there is caught by the tests above. A part of
several walls is not fitted yet and says so.

## How we will know it was wrong

A file that is a library design at other sizes is answered "no fit", or is fitted to sizes whose redraw is another part, in more than
one of twenty such files tried; or a fit takes longer than a second on a part of fifty holes.

## Amendment 1, 2026-12-10 (a design built with any moves is fitted by drawing it; within the plan the founder approved, not put to him as its own choice)

**Context.** Decision 2 fits a design of one flat sheet and its cutouts. Six of the library's eight designs are built with other
moves (a profile, a tube, a flange) and read as several walls or a curved one, so a customer's channel, stringer, spar or bracket
was never proposed from a file. Decision 2 said other moves would be added "by stating what the map measures of them".

**Options.** (a) Write, for each move, the linear form of every number the map measures of it, as the flat fit does for a sheet:
exact and draws nothing, but each new move needs its own algebra kept in step with how `part_recipe` builds it, and a flange's
angle is not linear. (b) Fit by drawing: draw the description at its own sizes and once more with each size moved by 1 mm or 1
degree, read every drawing with the part reader, and take from the differences how each measured number moves with each size;
then solve as the flat fit solves. No rule for any move, present or future; costs one drawing a size, each a fraction of a second.
(c) A general optimiser over the sizes with the redrawn part's distance as its cost: no structure to rely on, hundreds of drawings.

**Decision.** (b), for every design that is not one flat sheet and its cutouts; the flat fit stays as it is. `part_fit.fit_drawn`
measures of each wall its centre (a flat wall's with its round holes filled, which the outline alone moves), each edge's and hole's
centre, each round hole's diameter and a curved wall's radii. The file is laid in the description's axes by laying the design's
largest flat wall on each flat wall of the file, each of the eight ways round (a part with no flat wall: its run along the
file's, both ways). The sizes found are then drawn; where that drawing is further than 0.001 mm from what the sums foretold (an
angle), the sizes are solved again from it, at most six times. A count is the one that gives the part's number of holes; where the
description cannot be drawn with that count at the design's other sizes, the copies' places are counted from the drawing's first
two, since a repeat is copies one step apart. As before, the fit only proposes: `match_design` draws the description at the
fitted sizes and `same_part` decides. The tool draws at most three designs a part; the route holds a part against every design the
requester may see, the closest by the library's find first.

**Evidence.** `fea/tests/test_part_fit.py`: each of the six designs matched and changeable at its own sizes and at 1.3 times them,
turned and moved anywhere (12 cases); the bracket with three bolts at another pitch and its flange at 100 degrees read to 0.001
(mm and degrees); a Z against a channel, a hat against a channel, a channel against a flat panel and a bracket with one more hole
each answered with why not. `api/tests/test_part_match_api.py`: four of them through the real tool and the route. One fit took
0.3 to 3 seconds on the build machine (the bracket, with its angle, the longest). No evidence yet on files written by another CAD
program.

## Amendment 2, 2026-12-11 (a solid file is matched at its mid-surface; a part no design is, rebuilt from its file, ADR-0226; within the plan the founder asked to deploy)

**Context.** A description draws its sheets at their mid-surface; a CAD program usually writes a plate as a solid, whose holes the
reader states on a face and whose body is a solid. `same_part` then found "1 solid bodies against 0" and every hole half a thickness
away: a solid file of a library design was never matched. And a file that is no design got no sizes at all.

**Options.** (1) Draw each design as a solid of the file's thickness: the thickness is the layup's, not the shape's. (2) Compare the
file read at its mid-surface (`part_recipe.as_mid_surface`): chosen. For a file no design is: say "none" (as before), or rebuild it as
its own named sizes (ADR-0226): chosen.

**Decision.** `match_design` and `studio_tool.py part-match` read the part's map at its mid-surface. `POST /v1/part-matches` asks the
tool to rebuild a part no design held is; the match then says `source` `file`, its design `rebuilt-from-your-file`, and `change_size`
works on it as on a library design (ADR-0226).

**Evidence.** `test_a_solid_file_of_a_library_design_is_matched_to_it_at_its_mid_surface` (fea/tests/test_part_rebuild.py): the
lightened plate as a 3 mm solid is matched and changeable; it was not before.


## Amendment 3, 2026-12-13 (a sentence with no part yet: the list of stages is shown the library's designs; within the plan the founder approved, found by its walkthrough on the live site)

**Context.** The design library's last step walks a rib from one sentence to a solved result on the live site. "Create a composite UAV
wing rib with a 450 mm chord, three holes and interfaces for two spars." found the library's flat wing rib (`designs/find`, score 0.83),
yet the request ended in a question before any stage: "The rib can be drawn as a flat panel 450 mm long with round holes, but its depth
is not given: how deep is the rib across the chord, in mm?" The model that lists the stages is told only what the cad agent's planner
says of itself ("a flat panel and its round holes") and that `use_design` serves "one of the designs shown", but it is shown none: the
designs reach only the cad agent's own stage, which the question kept from running. Told "use the library's flat wing rib", the same
request drew the rib from the design with six sizes proposed, as the decision intends.

**Options.** (1) Change the planner's line to name the library: it would claim designs for every sentence, found or not. (2) Have code
refuse a question when a design was found: a sentence that names a rib and no size may rightly be asked for its chord. (3) Show the model
that lists the stages the designs found for the sentence, by name and what each is, with the rule that the cad agent's stage draws one
and proposes the sizes the sentence leaves out: chosen.

**Decision.** Before a part is held, `POST /v1/part-requests` finds the designs as the cad agent's stage does (`_designs_for`, the
requester's own and the library's) and `orchestrator.stages_view` shows them as `library_designs`: each design's name and what it is,
nothing of its sizes, with `LIBRARY_DESIGNS_RULE` ("A size the sentence leaves out is then no reason to ask: list the cad agent's
stage."). None found, or a part held, and the view is as before. The practice runner and the bank's live runner show the same designs
(`part_start.library_for`), so a practice run and a bank check see what the route shows.

**Evidence.** `test_before_a_part_is_held_the_library_designs_close_to_the_sentence_are_shown_by_name_with_the_rule_that_the_cad_stage_draws_one`
and `test_a_statement_with_no_part_shows_the_list_the_library_designs_its_words_find_and_a_held_part_does_not_look`
(api/tests/test_orchestrator.py). Two questions in the orchestrator's bank: the rib sentence above (one stage, cad alone, no question
back) and "Make me a rib for my wing." (cad alone, or a question for the chord or the airfoil). A real-model check of those two is owed
before the change is trusted.

## Amendment 4, 2026-12-13 (a NACA airfoil named in a statement sizes the library's rib; a part made before a design named more sizes keeps its own; within the plan the founder approved)

**Context.** The library's rib now names its airfoil as three shares of its chord (ADR-0214 amendment 6). A statement names an
airfoil by its digits ("NACA 2412"), not by its shares. The `use_design` step took lengths, counts and angles only. The size check
(`check_resize`) already read a designation for a part already drawn (ADR-0226 amendment 14). A part drawn from the rib before the
change holds the rib's eight earlier sizes, and the planner of sizes refused it because the design now names eleven.

**Decision.**
- `use_design` takes a size in percent (`part_start._design_size`) as written, or as given by a NACA four-digit designation its
  quote writes (`naca_share`: NACA 2412 gives 2, 40 and 12). The share must be from 0 to 100 %.
- The rule that every number a size's quote writes is taken counts the designation as taken by the shares it gives, so "NACA 2412"
  quoted for the three is complete.
- `DESIGNS_RULE` tells the model so, with NACA 2412 as its example.
- The plan's line says a share in percent. Only lengths follow the statement's largest length when the design's own do not fit
  (`_scaled`); a share stays.
- A part held as a design whose sizes are some of the design's, all of them named in its own description, is a part made before the
  design named more. The planner of sizes is shown it with the sizes it has, and its own description is changed (`main._sized_part`),
  where before it was refused as naming no design.
- A kept model's design may name a share in percent (`schemas.MODEL_SIZE_ENDINGS`, the page's `readModelDesign`), and the page
  writes it with a % sign (`size-limits.ts`, `part-size-study.ts`). A size study still takes lengths and angles only.

**Evidence.**
- `api/tests/test_size_study.py`: the rib, with its shares, is kept with a model and sent with what may change.
- `tests/size-limits.test.ts`: a kept design with the three shares reads; a size of no known ending does not.
- `api/tests/test_part_start.py`:
  - NACA 2412 quoted for the three shares, or for two of them with 12 left as the design's own, starts from the rib with those
    shares.
  - A share the designation does not give (4), a designation given as a share (2412) and a share quoted from a length are each
    refused.
  - A rib scaled to a 300 mm chord keeps its 12 % thickness.
- `tests/assistant-questions/part-start.json` gains the founder's rib sentence with "NACA 2412" (81 questions). The rib parts its
  questions hold name the three shares at the rib's own values. The real-model check of the new question is owed.

## Amendment 5, 2026-12-14 (the FEA assistant of a blank project starts a part of the library its statement names, as the workspace's start does; within the plan the founder approved, found by the live site check)

**Context.** The workspace's start box sends a statement that names a design of the library to the part's page, whatever other
flow a word of it would open (`namedDesignStarts`). The FEA assistant of a blank project routes by fixed words alone
(`routeStart`, ADR-0124), and "wing" is a wing analysis's word. The live site check of 2026-12-13 (issue #275) asked the rib
sentence there: "Create a composite UAV wing rib with a 450 mm chord, three holes and interfaces for two spars." opened the wing
analysis, and so did three more rib statements. A rib is a part, not a wing analysis.

**Decision.**
- Before it routes a statement, the FEA start asks the library's find for the name it calls its closest design by
  (`designNamed`), where the deployment works sentences as stages with a model reading, as the start box asks it.
- `routeStart(text, named)` gives a new route, `library-part`, to a statement the words would set up or open elsewhere (a coupon,
  a wing, CAD, Laminate) whose words before that name ask for no other kind of work (`namesALibraryPart`). The page hands the
  statement to the part's page as the start box does (`putPartStart`), where the agents start from the design.
- A question, a search of the library or of past jobs, and a repair or a bonded joint are answered where they were. "A 2 m wing
  with ribs every 200 mm" stays a wing; "I have a step file of a bracket" still opens CAD.
- The name finder is shared with the start box (`work-intent.nameAt`). The part's page is titled `PART_TITLE` ("Part analysis"),
  and the live check knows an answer that opens it ("Opens Part analysis").
- The live check's judge holds an answer that opened another page to the page the bank names, since that page works the sentence
  (`scripts/site-check-judge.py`).

**Evidence.**
- `tests/work-intent.test.ts`: the rib statements become `library-part` with the find's name and stay a wing without it; a wing
  with ribs, a step file of a bracket, a question, a search, past jobs and a repair keep their routes.
- The four rib statements of the banks (design-library 1, 10 and 11; reference-search 16) say the name the find gives (`named`)
  and expect "Opens Part analysis". `api/tests/test_design_find.py` holds every `named` of the banks to the real find.
- Every statement on page "start" across the banks was asked of the real find: 15 of 53 name a design, and only these four change
  route.

