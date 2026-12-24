# ADR-0232: A stated plate problem is read into fields that code checks and an engineer confirms, before anything is solved

- Status: Proposed; since amendment 1 an edge that may slide along itself is asked about
- Date: 2026-12-22
- Decided by: Founder, 2026-12-21 (study how engineers word plate problems, then build the reader, then a card that shows the reading before it solves) and 2026-12-22 ("pause them until rebuilt notify me when ready", of the live plate problems) | Drafted by: Claude Code
- Related: [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md), [ADR-0163](ADR-0163-a-first-draft-of-a-part-is-made-from-one-sentence-the-model-picks-a-template-and-writes-its-sizes-as-typed-shape-changes-the-cad-page-shows-them-and-apply-sends-the-part-and-the-rest-of-the-sentence-to-fea.md), [ADR-0088](ADR-0088-the-model-proposes-rows-from-the-engineers-words-a-source-guard-keeps-what-the-message-writes-and-the-engineer-ticks-what-enters.md), [ADR-0185](ADR-0185-each-agent-the-api-asks-a-model-through-is-a-folder-of-files-its-instructions-and-tools-in-a-specialist-md-read-by-one-harness-narrowing-the-one-tool-list-never-adding-to-it.md), [ADR-0003](ADR-0003-reject-invalid-input.md), [ADR-0001](ADR-0001-deterministic-engine.md), `api/src/anisotropy_api/statement_reader.py`, `api/specialists/reader/`, `tests/assistant-questions/plate-reading.json`
- Area: api, assistant

## Context

A plate problem typed at the start box is read twice: by patterns that draft the part, and by a planner whose steps are held to
patterns of the sentence. Each pattern was added for a wording that failed. A wording none of them had met was refused, or drafted
the wrong way round, and each fix served the last wording only.

A study of 50 plate and laminate problems from public reports, course work and solver manuals (2026-12-21) showed what such a
statement holds and leaves out. About four in five do not say what 0° is measured from. Nearly every "simply supported" or "clamped"
leaves the movement in the plane unsaid. One in three keeps a size, a point or a property in a figure or a table. Counts lose their
subscripts and powers of ten their marks when they are copied. Some sources hold a slip of their own.

## Options considered

1. Keep adding patterns to the drafter and the planner's guards. Each is cheap; the next wording fails all the same.
2. Let the model state the finished setup, with no check of its words. No wording is refused, and a wrong value looks like a right one.
3. The model copies what the words say into typed fields, each with its quote, and says what they leave out. Code holds the quotes and
   numbers to the statement and does every expansion, conversion and comparison. The engineer sees the reading, with what is assumed,
   missing or in doubt marked, and confirms it before anything is solved.

## Decision

Option 3.

- **One agent, one call.** The Reader (`api/specialists/reader/`) has a call of its own, `statement`, and no tool: it changes nothing.
  The harness takes an agent with no tool when it has a call of its own.
- **Eight fields and the material**: size, plies, 0° direction, supports, loads, units, places, what is asked. A support is four
  answers, each held, free or not said: deflection, rotation, and movement in the plane across and along the edge.
- **Code judges the fields, never the sentence** (`statement_reader.judge`). A quote or a number the statement does not write is sent
  back once with the reason; after that the field is shown and marked. The layup is expanded by its structure
  (`layup_code.py`: groups, counts, ± pairs, the mirror, a mark that is no ply). A number and a unit are read by their parts
  (`statement_words.py`), so a new spelling needs no row in a table. A second unit, a ply count and a thickness are compared with
  the first printing and shown when they are more than 3 % apart.
- **Four states**: read, assumed, check, missing. A flag says what is unsure in one sentence and, where one choice settles it, offers
  the choices. A choice is judged again by code, with no call to the model.
- **What is usual is shown as assumed, never as read**: 0° along x, x along the first side given, the first ply at the bottom of an
  unsymmetric list, + counter-clockwise, x and y from a corner and z from the middle of the thickness, an edge held along itself
  held over the whole thickness, and G13 = G12 and G23 = E2/3. A material given by name alone is the library's of that name.
- **What the plate's setup cannot hold is still read**: a sandwich's face sheets and core, and plies of more than one material, each keep
  their own fields, so a core is never taken for a ply.
- **A test that asks for nothing** has what it reports offered as the question, marked as assumed.
- **A question is asked only where its answer matters.** Movement in the plane that is not stated is a question for an unsymmetric
  layup or a load in the plane. With symmetric plies and a load across the plate it changes nothing in a linear analysis, and is
  shown as assumed.
- **A bank graded by field** (`tests/assistant-questions/plate-reading.json`, `scripts/plate_reading_bank.py`): a value with no mark
  where a mark is wanted is a miss. Further statements, never shown to whoever writes the reader, are kept apart and scored by
  another person or thread; the mark to pass is 95 % of fields.

The card that shows a reading and takes the engineer's yes is [ADR-0233](ADR-0233-a-confirmed-reading-is-set-up-by-code-and-one-yes-on-its-card-approves-the-plan-that-solves-it.md).

## Why (evidence)

The wording study above. The code layer holds on hand-written readings (`api/tests/test_statement_reader.py`). With the
real model, over the bank's 37 statements asked once each (2026-12-22, Assistant check runs 51121757807 and 51124125289): 243 of 247
fields right, 98.4 %, for $0.75. The four misses were fixed in code afterwards and have not been asked again. These statements were
written by whoever wrote the reader.

The 15 statements kept apart were scored once by another thread, on the same day: 106 of 114 fields right, 93.0 %, under the mark of
95 %; 8 of 15 with no miss. One miss was a fault of the code: a 1 and a 0 side by side inside a decimal were read as a power of ten that
had lost its mark, so the setup held another number than the card showed. The others: a sandwich's face sheet or core taken for the
plate or a ply, a percentage said to be no unit, one load listed twice, a letter that names a ply's material read as a count, and a test
that asks nothing but reports what it measured. Each is now read in general, with a unit test and five more statements in the bank, which
the real model read with 27 of 27 fields right (run 51136624009).

The same thread scored the 15 again on 2026-12-23 with those fixes in: 109 of 114 fields right, 95.6 %, over the mark; 10 of 15 with
no miss. By field: size, 0° direction, loads and units 15 of 15 each, layup 14, supports 13, what is asked 14, stated places 2 of 2,
material 6 of 7. The 15 had been used once by then, so this shows that the fixes work and is not a score on statements never seen. What
was still missed: a clamping fixture's in-plane movement or its rotation left as not said (twice, shown as in doubt), a list of
directions for a thin fabric face taken as the ply order without a doubt shown, and a strength test whose proposed answer was another
quantity. The fifth is a modulus given apart for tension and compression, where the card shows both and asks; the scorer holds that
right by hand, and it is counted as a miss here. One supports field was right in the first score and not in the second, so a reading
can differ between two runs. That is why the engineer confirms it.

## Consequences

- A new way to word a plate problem needs no new pattern. The planner's guards are not asked about a statement that was confirmed
  field by field.
- A statement costs one longer call before the plan, and the engineer reads one card.
- Flat, rectangular plates and laminates only. A reading of another part is refused in words, and the other start routes stand.

## How we will know it was wrong

The held-apart statements score under 95 % of fields after the general rules have been revised twice, or engineers confirm cards that
turn out misread.

## Amendment 1, 2026-12-23 (whether a simply supported edge can slide along itself is asked; not yet confirmed by the founder)

**Context.** The record says that movement in the plane changes nothing with symmetric plies and a load across the plate. The first plate
driven through the live card, a trial of our own, had its supports read as simply supported with that said on the card. The deflection
and the ply stresses matched the exact answer to 0.1 %, and the shear through the thickness at two edges was 1.3 % and 3.6 % high.

**Evidence.** Our plate solver, a square [0/90/90/0] plate under an even pressure and under a half sine wave each way:

- A clamped edge, and movement across an edge: free or held give the same deflection and stresses to every digit printed. The words hold.
- A simply supported edge that is free to slide along itself lets the plate twist there. Against an edge held along itself, the deflection
  in the middle grows by 2.2 to 2.4 % at a side of 10 times the thickness, 1.3 to 1.4 % at 20, 0.5 % at 50, 0.2 % at 100, and the twisting stress at
  the corner falls by 101, 89, 52 and 22 %. The words do not hold.

**Options.** Keep assuming it free and say what it moves: the engineer may not see that an answer asked for depends on it. Assume it held,
as textbook solutions do: this matches a textbook and may not match the engineer's part. Ask: one more click.

**Decision.** Ask, where the statement does not say it, with two answers: held along its length (over the whole thickness), or free to
slide. It is assumed free only where the shorter side is at least 100 times the thickness and all that is asked is a deflection, or a stress or strain
along or across the axes or the fibres; the card then says that it moves these by about 1 % at most. The words for a clamped edge and for
movement across an edge stay. What the model is told and the form it fills are unchanged.

**Limits.** The figures are for one layup and one shape. A stress asked beside a corner of a thin plate can move by more than 1 %.

## Amendment 2, 2026-12-23 (how far a result can be trusted is a kind of its own; not yet confirmed by the founder)

**Context.** A question such as "is this theory good enough here?" was read as "other" and passed on in the statement's words. The page
then had to know it by a pattern of those words (`asksTrust`), and a wording outside the pattern got an ordinary answer.

**Options.** Add wordings to the pattern: each new wording needs another. Let the reader, which has understood the question, say so.

**Decision.** What is asked gains the kind `reliability`. Code gives its answer step one of two fixed questions the page knows, "How far
can this result be trusted?" or, for a yes or no, "Can this result be trusted?", with the statement's words as its quote. The page's
answer is unchanged, and no model is asked for it. Such a question asks for no value, so it does not decide whether a support is asked about (amendment 1).

**Evidence.** Two statements added to the reader's bank. The real model read both as meant, and ten older ones as before: 79 of 79 fields
right for $0.27 (2026-12-23, Assistant check run 51450000133).

## Amendment 3, 2026-12-24 (nothing stated is dropped on the way to the setup; not yet confirmed by the founder)

**Context.** A check of the card against published practice problems, and a reading of the code, found stated things that reached
neither the card's questions nor the setup. A hole's place and the number of holes had no field, so an off-centre hole, or two equal
ones, became one hole in the middle with nothing said. Two loads in one direction on one edge became the last of them. A named failure
criterion, Tsai-Wu's interaction term and a factor of safety were left out. A library material's own ply thickness was asked for, and a
force across the plate on an edge could not be settled on the card.

**Options.** For what the page cannot take: set up the nearest thing it can and say so, which gives an answer to another problem; or
say on the card that the page does not take it, and set nothing up. For what the words leave out: the usual value, or a question.

**Decision.** The form gains `holes` (how many, and each one's place), the edge a load across the plate acts on, the criterion and the
factor of safety an ask names, the role `F12`, and a mark for a ply thickness given only as the material's usual one.

- More than one hole, or a hole away from the middle, is said on the card and nothing is set up. A hole whose place is not said is
  asked about, and the pick fills only what the words leave out.
- Two different loads in one direction on one place are said, and nothing is set up. One load read twice is one.
- The question asked of the result names the criterion and the factor of safety. A criterion the page does not work is said to be left
  out, never answered by another. Where Tsai-Wu is named with no term, f12* = -0.5 is shown as assumed, with 0 a click away; a term
  with a unit, or outside -1 to 1, is asked about.
- The library's ply thickness is taken when the words call for the material's usual one, and offered as a pick when they give none.
- A ply named by its order ("the third ply", "the 2nd ply counted from the top") is its number, counted from the face the words or the
  layup name. A height given with it picks that ply's own face; a height outside that ply is asked about.
- A material whose words say it is woven is matched with the library's fabrics alone, one said to be a tape with its tapes alone; a name
  that fits both is asked about, and so is one where only the rest of the statement speaks of a weave. Before, a fabric's name was taken
  for the tape of the same fibre and resin, and its answer was wrong with nothing said. A row is woven when its E2 is near its E1.
- A side given as so many times the thickness is worked out from the plies, or asked for. Before, it broke the setup.
- `supports` can say one long or one short edge, an edge's own length, the edge that faces another, and all the others. Of two facing
  edges alike either is taken, since the plate turned half round is the same plate; it is asked with a pick where something else is
  placed along the plate, or where the words fit more edges.
- A mass hung from the plate is a force, its weight at 9.80665 m/s², and the card shows it.
- A plate that nothing holds up under a force across it is asked about, as under a pressure, and never held by its corners.
- A force across the plate goes on the edge the words name, or the only free one; otherwise the card asks which. A load whose
  direction is not said is asked about with the directions that its words allow.

**Limits.** The page still takes one hole at the middle and one load a direction on each edge. The form is longer, so a reading costs a
little more.

**Evidence.** A paid run of 17 practice problems on the live card (2026-12-24) showed the last faults. Unit tests of each rule; a strip with a force on its free edge, read, set up by code and solved, gives the cantilever's
closed form within 1 % (`fea/tests/test_confirmed_reading.py`). Ten statements added to the reader's
bank. The real model read the first eight as meant, 25 of 25 fields for $0.13 (2026-12-24, Assistant check run 51504197753), before the
form gained the supports' new words. Reading its answers
by hand showed one needless question, which edges "the other three edges are free" means: edges with nothing held are no longer asked about.
On the form as it now stands it read thirteen, nine of the ten new ones and four older ones, as meant: 58 of 58
fields for $0.18 (run 51558020409).
