# ADR-0254: A whole repair message is read once into a form that code checks, sets up and answers

- Status: Proposed
- Date: 2026-12-30
- Decided by: Founder, 2026-12-30 ("Go, build it as written", on the brief of one shared message reader tried on repairs first) | Drafted by: Claude Code
- Related: [ADR-0232](ADR-0232-a-stated-plate-problem-is-read-into-fields-that-code-checks-and-an-engineer-confirms-before-anything-is-solved.md), [ADR-0233](ADR-0233-a-confirmed-reading-is-set-up-by-code-and-one-yes-on-its-card-approves-the-plan-that-solves-it.md), [ADR-0136](ADR-0136-a-repairs-chat-reads-one-change-into-the-engines-form-and-previews-it-on-a-copy-and-a-sweep-names-the-smallest-repair-whose-adhesive-stays-elastic-at-a-load-with-that-pick-solved-as-a-slice.md), [ADR-0243](ADR-0243-a-flush-scarf-is-a-lap-along-a-taper-worked-ply-by-ply-and-the-length-a-load-needs-is-searched-for.md), [ADR-0240](ADR-0240-a-repair-opens-the-page-that-works-it-by-what-holds-its-parts-and-a-published-typical-value-is-used-only-when-the-engineer-asks-for-one-by-its-library-record.md), [ADR-0185](ADR-0185-each-agent-the-api-asks-a-model-through-is-a-folder-of-files-its-instructions-and-tools-in-a-specialist-md-read-by-one-harness-narrowing-the-one-tool-list-never-adding-to-it.md); `api/src/anisotropy_api/reading_core.py`, `repair_reader.py`, `repair_setup.py`, `api/specialists/reader/specialist.md`
- Area: api, assistant
- Index: A whole repair written once in an engineer's own words is read by one call into a form, each value with its words; code decides the kind of repair, checks and converts, asks for all that is missing in one go and answers each question in order; it shares its core with the plate's reader, and no page uses it until a sealed test passes (proposed; on the repair's and the scarf's own pages, amendment 2; each question held to what its own answer needs, amendment 3; a scarf with no stiffness by its average shear, amendment 4)

## Context

An engineer often writes a repair whole: the laminate, the damage, the patch, the glue, the load and several questions in one message. The repair page's planners read a sentence into steps of tools and hold it by checks on its wording. Each new way to write a repair has needed a new check, and a set of unseen messages did not pass on 2026-12-26. The plate's reader (ADR-0232) works another way: the model fills a typed form with quotes, and code judges the form and never the wording.

## Options considered

1. Go on adding checks to the repair's planners. Each check holds one wording; the next message brings another.
2. One large form for every kind of problem. The form grows with every kind, each call pays for all of it, and a change for one kind can break another.
3. One shared core, and a form of its own for each kind of problem, repairs first. The rules that hold a form to a message are written once; a form says only what its kind of problem has.

## Decision

Option 3.

- **The core.** `reading_core.py` holds what the plate's reader and the repair's share: quotes and numbers held to the message, units, a second printing compared with the first, the library's names, the one more try. It was moved out of `statement_reader.py`, which reads as before. New in it: the numbers of a message that no field took (`left_over`). Only numbers are looked for; loose words are never called unused.
- **The form.** One call, `repair`, of the Reader's own file. It copies what was done to the laminate (laid on top, or cut in; in steps, or on a slope), each member's material and plies, each value with what it is of, the load, the questions in order and what each would have otherwise. The model derives nothing.
- **Code decides the kind.** A patch on top, flush in steps, or a flush scarf, from what the words say was done. Steps alone say neither: then the card asks. A bolted patch or a joint is not of this form, and the page goes on as today.
- **Set up by the repair's own tools.** The values go to `describe_repair` or `describe_scarf`, so every check they make is made. A size, a load over its width, a stress or a strain is turned by arithmetic that the card shows.
- **Asked in one go, and only what the questions need.** The engine's own list of what is missing, made shorter or longer by the questions: a size needs no glue, a margin needs a load and a strength, and a size that is asked for is looked for and not asked back.
- **Where the kind of repair is open,** the card asks for it and, in the same go, for what each kind would still need.
- **What is assumed is shown** with its choice: the direction of 0°, a pull, one ply a step.
- **Temperatures with no thermal expansion** give no strain, so they are left out, and the card and each answer say so. One expansion stated asks for the other.
- **Published values** are taken for a ply material the message names, and for a glue only where the engineer asks or says yes on the card; never one chosen for them (ADR-0240).
- **Every question has its answer or its reason,** in the order asked, each other value as a case of its own from the repair as it stands.
- **Off.** No route and no page uses the reading yet. They come behind a switch that stays off until 20 sealed messages by another writer are passed and the founder says yes.

The marks, set before the run: at least 95 % of the values right; at least 18 of 20 answered in full or with one fair question first; no wrong value shown as sure; better than the page as it is, with nothing it could do lost; the plate's checks the same as before.

## Why (evidence)

- The plate's reader after the move gives the same result as before it: every result of its judge and its check in the tests of the reader, its setup, its bank and its practice card is the same, 212 of 212 compared byte for byte, and so is the digest of its words and form.
- `api/tests/test_repair_reader.py` and `test_repair_reading_bank.py` hold the judge, the setup and the answers with readings written by hand; the values of the answers are compared with the engine's own reports.
- The first try of the bank `repair-reading.json` with the real model, 2026-12-31, run 52868092348: 101 of 106 values right by its marks, and 10 of 14 messages with no miss. The misses that were faults of the code are mended here: a cut's flat bottom that was read and asked for again, expansions asked for because two temperatures were named, and too little asked for where the kind of repair is open.
- The sealed test has not been run.

## Consequences

- A new kind of problem needs a form and a setup, not a new set of rules for quotes and units.
- The Reader's words are one file for two calls, so a change to either gives the agent a new version. A kept plate reading is told by its own call's words and form, which have not changed.
- Changes to a repair that is already set up still go through the repair's planner. So do bolted patches and joints.
- The hand calculation of a stepped patch works the glue alone. The answers say so, and give no peel, no first failure among the plies and no share of the undamaged strength.

## How we will know it was wrong

The sealed test misses a mark; or, once it is on, a card shows a wrong value with no mark on it; or a new wording needs a rule about words in the code.

## Amendment 1, 2026-12-30 (the card, one yes and the switch; as the approved brief says)

**Context.** The reader gives a form that nothing shows. The brief asks for one card with the repair drawn, one yes, and an answer for each question.

**Options.** (1) Plan steps an engineer approves, as the plate's card makes (ADR-0233): a repair has no run to wait for, since code answers it in a fraction of a second, so a plan would add a step and hold nothing. (2) The table put on the page with no card: a value read wrong would be worked unseen. (3) The plate's card with another picture, and the answers in its place once confirmed.

**Decision.** Option 3. `repair_card.py` makes the card and works what is confirmed; the routes are `/v1/workspace/repair-readings`, its `/choices` and its `/confirm`, and a reading is kept as a draft of one step, as a plate's is. The repair is drawn by the drawings its own page uses, from the engine's report. A message goes to the reader when it gives at least three numbers and speaks of something mended; the reader says the rest, and a message with no card goes on as before. `ANISOTROPY_REPAIR_READINGS` switches it on; no line in `wrangler.jsonc` sets it, so it is off, and it stays off until the sealed test passes and the founder says yes. The main chat shows the card; the repair's and the scarf's pages take a confirmed repair in a later step, before the switch can go on.

**Evidence.** `api/tests/test_repair_card.py` (the card, one yes, the routes, the switch), `tests/repair-reading.test.ts` and `tests/browser/repair-reading.spec.ts`, played from the API's own answers. The bank's second try with the real model, 2026-12-31, run 52877876819: the four messages that missed and one new one, five of five. The other ten were not asked again. No evidence yet from an engineer, and the sealed test has not been run.

## Amendment 2, 2026-12-31 (the repair's and the scarf's own pages)

**Context.** Amendment 1 left both pages without the reader: a repair confirmed in the main chat opened a page that did not know it, and a first message on either page was read the old way.

**Options.** (1) Send a first message on these pages back to the main chat: the engineer would leave the page they are on. (2) Put the reading through each page's planner: two readers for one message, which the brief ends. (3) The same card in the page's own conversation.

**Decision.** Option 3, with the same switch, off. It reads only the first repair of an empty page; a change to a repair already set up goes to that page's planner as before, and so does a message the reader has no card for. While the card is open, what is typed in the page's box goes to the card: a yes confirms it if nothing is missing, and any other words are read with the message. The yes puts the repair on the page, and the answers stand in the conversation. If the message turns out to be the other page's kind, its answers are given where it was asked, with a button that opens that page. The words added on the card are kept with the message, so a factor of safety said there counts from then on. A page closed before the yes says so and reads nothing again. After the yes the card is gone, so the answers themselves name what was not used, and the caution about a load worked by hand stands open under them and not in the folded limits.

**Evidence.** `tests/browser/repair-reading.spec.ts`, played from the API's own answers on both pages, with the switch on and off. No evidence yet from an engineer, and the sealed test has not been run.

## Amendment 3, 2026-12-31 (each question is held to what its own answer needs; the first sealed test was not passed)

**Context.** The first sealed test, 20 messages by another writer, was not passed: 3 of 20 were answered in full or with one fair question, against a mark of 18; 91.0 % of the values were right, against 95 %; and two answers were wrong or one-sided and shown as sure. The model's reading was nearly always right. The code after it asked for values no answer needed, asked for sizes the message offered to compare, could not work a list with a length for each step, and left out part of what was asked. The founder chose on 2026-12-31 to mend the kinds of fault and to try 20 new messages.

**Options.** (1) A rule for each message that missed: it would pass those 20 and no others. (2) Ask the model to say what each question needs: a second judgment that code cannot check. (3) General rules in the code, one for each kind of fault, held by messages of our own.

**Decision.** Option 3.

- **Each question is worked by itself** (`plan` in `repair_setup.py`): it is held to the values its own answer takes. A size that no answer changes with is stood in for, the card says so, and no repair is drawn from it. For a cut whose bottom is not stated, that is done only when lengths of 25 mm and 100 mm give the same answer within 0.5 %.
- **Sizes offered to compare** are the cases of every question that lacks that size. A size one question looks for is the size the others are worked with. A range is one choice between its two ends.
- **What follows is worked out and not asked:** the hole from the patch and its reach, the reach from the patch and the hole, the steps from the plies, the thickness from a slope and its length, the kind of repair from a size only one kind has. A length listed for each step keeps equal ones, and the deepest is the bottom of the cut.
- **A bonded scarf joint** is worked as a scarf, and a part bonded over a hole as a patch, whatever the message calls them. Plain laps and stepped laps go on to the joints' own page.
- **Taken and said, with no question:** the face sheet of a sandwich alone; a metal's Poisson's ratio of 0.3, which moves the glue's stress by a few percent; one temperature as no change of temperature.
- **Two values that disagree block the yes** until one is picked, each with what it comes to.
- **An answer holds all that was asked:** where the peak is, a load also as a stress, over the stated width or as a strain, a factor beside a margin, the size a repair has before the size it needs, and whether a peak is past the glue's strength.
- **The Reader's words** change in three places: sizes offered to compare belong to the question, a size as described is told from a size that is needed, and each step of a list is an entry.

**Evidence.** `api/tests/test_repair_reading_faults.py` holds ten new messages of our own (`repair-reading.json`, 16 to 25), each kind of fault among them, and the card with each value left out in turn. The effect of Poisson's ratio was worked by hand for one metal pair: 366 to 387 N/mm from 0.05 to 0.5. A check of those ten and message 14 with the real model, 2026-12-31, run 53008342265: every value of all eleven right and no needless question, read by hand; two answers left out part of what was asked (a second place where the shear is as high, and which side of the yield load the stated load is on), mended after it and tried with no model. The 20 messages of the first test are spent and are not scored again. The new sealed test has not been run, and the switch stays off.

## Amendment 4, 2027-01-02 (a scarf is worked with what the message gives; the second sealed test was not passed)

**Context.** The second sealed test, 20 new messages, was not passed: at most 8 of 20 were answered in full or with one fair question, against a mark of 18. The values were 96.7 % right, which meets its mark of 95 %, and two were wrong and shown as sure. Scarfs were the largest part, 1 of 7: the card asked for stiffnesses, ply data or the order of the plies where the question asked can be answered without them. The founder chose on 2027-01-02 to keep working, as one last round with a new unseen 20.

**Options.** (1) Keep asking for what the full method needs: right, and an engineer with a thickness, a slope, a load and two strengths gets no answer. (2) Stand typical stiffnesses in: a value the engineer never gave, in an answer that looks exact. (3) Work the average shear where the full method lacks a stiffness, and say what that leaves out.

**Decision.** Option 3, and six more general rules.

- **A scarf with no stiffness stated is worked by its average shear:** the load over the length of the slope, each member's own strength over its thickness, and the smaller gives out first. Where every value is stated, the full method is used as before. Where only the order of the plies lacks, that one thing is asked for.
- **An average is never called a peak.** The card says that the shear peaks above it where stiffer plies end. It says there is no peak only where both sides are alike and their plies all run one way, or the laminate is stated by one modulus.
- **Plies said to run all one way** need no order, and the ply's modulus along the load is then the laminate's. A name of a tape alone says nothing of a direction.
- **"The same as the other"** is carried from either side, for a material, a lay-up or a thickness.
- **Two whole plans**, each with several values, are two cases and not a list of single changes.
- **"Which is better" and "does it matter"** are a question of their own: the cases are compared by the load carried, or by the peak shear where no strength is stated, with how much lies between them.
- **A glue line thicker than one step's plies** is worked by hand, where only the ratio of its shear modulus to its thickness counts. No drawing and no solved slice is made of it.
- **A length that can be read two ways is a question:** steps told by the width at the top and at the bottom may count the bottom as a step or not. A load that two alike sides share is halved and the card says so; a share with no size is asked for.

**Evidence.** `api/tests/test_repair_reading_faults.py` holds twelve new messages of our own (`repair-reading.json`, 26 to 37), with the averages checked against numbers worked by hand, a glue line taken past the thickness of a step on one unbroken curve, and the card with each value left out in turn. A check of the twelve with the real model, 2027-01-02, run 53287246604: 99 of 99 values right and nothing needless asked, read by hand with every shear and load worked again outside the code; what it found was wording, mended after it and tried with no model. The 20 messages of the second test are spent and are not scored again. The third sealed test, 2027-01-02, was not passed: at most 9 of 20 against a mark of 18, with 97.7 % of the values right and one answer wrong and shown as sure. Work on the reader stops there, as agreed before the test, and the switch stays off.
