# ADR-0240: A repair opens the page that works it, by what holds its parts, and a published typical value is used only when the engineer asks for one, by its library record

- Status: Proposed
- Date: 2026-12-25
- Decided by: Founder, 2026-12-25 ("Go", on the brief "send each repair to the page that can work it; when you say to use a typical value, use a published one, name its source and label it as typical; add T300/5208 plies and two adhesives to our material library"). How a page is chosen, how a value is asked for and how it is said are the drafter's | Drafted by: Claude Code
- Related: [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0020](ADR-0020-material-library-as-engine-input.md), [ADR-0124](ADR-0124-the-workspace-has-three-sections-fea-cad-and-laminate-fea-opens-blank-and-the-chat-sets-it-up-for-the-work-asked-for.md), [ADR-0136](ADR-0136-a-repairs-chat-reads-one-change-into-the-engines-form-and-previews-it-on-a-copy-and-a-sweep-names-the-smallest-repair-whose-adhesive-stays-elastic-at-a-load-with-that-pick-solved-as-a-slice.md), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md), [ADR-0163](ADR-0163-a-first-draft-of-a-part-is-made-from-one-sentence-the-model-picks-a-template-and-writes-its-sizes-as-typed-shape-changes-the-cad-page-shows-them-and-apply-sends-the-part-and-the-rest-of-the-sentence-to-fea.md), [ADR-0184](ADR-0184-a-bonded-joint-is-an-analysis-of-its-own-worked-by-hand-on-the-stepped-laps-shear-lag-model-two-adherends-of-any-material-steps-of-their-own-and-each-adhesive-answered.md), [ADR-0230](ADR-0230-structural-adhesives-are-library-materials-of-their-own-with-the-faa-reports-thick-adherend-shear-modulus-and-strength-and-never-a-plys-elastic-input.md) (which left "reading a library adhesive there" for later), [ADR-0236](ADR-0236-a-bolted-joint-or-patch-is-an-analysis-of-its-own-each-bolt-a-spring-by-huths-formula-on-the-whole-joint-and-the-first-bolt-or-hole-to-fail-its-strength.md), `lib/work-intent.ts`, `lib/draft.ts`, `api/src/anisotropy_api/typical_values.py`, `engine/src/anisotropy_engine/library.py`, `lib/nasa-report-materials.ts`
- Area: assistant, api, engine, data, website

## Context

- The start box chooses a page by fixed words. A single word could decide it: a bonded strap was sent to the bolted joint's page because a row of bolts was named as a place near it; plates spliced with fasteners were not, because the cut part was a spar's or a flange; and a repair stated with sizes no template draws was read as a part and set up as the coupon it was tested as.
- The part page's orchestrator said that fastened plates could not be worked here, though the bolted joint's page works them (ADR-0236).
- Engineers often leave out an adhesive's or a ply's constants and say "use typical values". Every number must come from the sentence or a checked source, so the planners asked back even then. The library holds cited values for plies and, since ADR-0230, for adhesives, and no page could take an adhesive's.

## Options considered

Which page:

1. **A word more in each list for each sentence that went wrong.** Rejected: it fixes sentences, not the rule.
2. **A model chooses the page.** Rejected for now: a paid call before every start, for a choice the statement's words settle.
3. **What holds the parts together decides (chosen).** A bond stated by its own words is a bonded joint or a repair, and a fastener named only as a place does not change that. Fasteners that are said to hold the parts, or are counted on a patch, strap or splice, are a bolted joint, whatever part was cut.

Typical values:

1. **The model's own typical number, labelled.** Rejected: it has no source to check (ADR-0001).
2. **A table of typical constants for each kind of material.** Rejected: a mean over products is no product's value and has no page.
3. **Always offered where a value is missing.** Rejected: an engineer who forgot a value would get an answer for another adhesive.
4. **One library record, when the sentence asks for typical or published values (chosen).** The model names the record; code fills the values in.

## Decision

- **The page.** `saysBolted` reads what holds the parts, as above. A doubler or strap bonded with an adhesive is a bonded joint, or a repair where the statement says what it mends. A repair stated by its own words that no template draws opens the repair's page (`withoutDraft`), sizes or not. The orchestrator names the page for a fastened joint, a bond or a patch, and does not say that the workspace cannot work it.
- **Typical values, only when asked.** `typical_values.asked` reads the sentence. Only then is the model shown the library's adhesives and plies, by id, name and kind and with no value, and given a path to name one: `adhesive.library` on a repair, `adhesives.<n>.library` and `adherends.<side>.library` on a joint, and the ply `library` paths a repair had.
- **What fills in.** Code takes the record's published values for what the sentence leaves out: an adhesive's shear modulus, its ultimate shear strength (or the apparent one, by that name) and its tested bond line; a ply's four constants, thickness and five strengths. A value the sentence states wins. A tested bond line too thick for a repair's steps is not used: the thickness is asked for.
- **How it is said.** The step that takes the values says "Typical published values, not design values", the material, that it was picked where none is named, each value as printed, the source, its page and its test condition. The answer repeats that it is worked with typical values; a comparison or joints side by side have it on the step alone.
- **What is not held.** Where the sentence names a product the library does not hold, no other product's values are used in its place: the question back says so and asks for them. For a metal or a fastener it says that the library holds none.
- **Materials.** T300/5208 from NASA/TP-1999-209107 Table 13 (printed p. 35), with a note that a NASA test report measured a lower transverse tensile strength; and Metlbond 329 from NASA report 19740022823 (printed p. 3). EA 9330 is left out: no public source with a page could be read.

## As built (2026-12-25)

- Routing: `lib/work-intent.ts`, `lib/draft.ts`, `components/workspace/use-start.tsx`, `api/specialists/orchestrator/specialist.md`.
- Values: `library_adhesive`, `list_adhesives` and `list_plies` in the engine; `adhesive.library` in a repair's file and description; `from_library` for a repair's answer; `typical_values.py` for both planners; the repair's and the joint's planner words.
- A film's thickness is the tested specimen's, which can be thicker than a repair's cured bond line, so the line says "bond line as tested".
- Library export: 50 materials, 126 datasets.
- No solver or calculation is changed. No migration.
- Not built: a typical value on the bolted joint's page, where the library holds no metal and no fastener.

## Why (evidence)

- Over the 12,200 sentences of the question banks and the tests, 8 change page; each is a bonded strap or doubler that now opens the joint's or the repair's page (compared by script, 2026-12-25).
- `api/tests/test_typical_values.py`, `engine/tests/test_library.py`, `engine/tests/test_repair_changes.py` and `tests/work-intent.test.ts` hold the rules above on made-up statements. Results are in the pull request.
- Eight bank questions, in `sections.json`, `joint.json`, `repair.json` and `orchestrator.json`. Five of them need the model: no evidence yet.

## Consequences

- A repair or a joint with an unstated adhesive can be worked in one message, and the engineer sees whose values it was worked with.
- A library record's strength is what a test reported, at that test's condition. It is not an allowable, and the answer says so.
- The rule for asking is a list of words. A new way to ask for typical values is asked back until its words are added.

## How we will know it was wrong

- An answer worked with a library value whose step or answer does not say so.
- A sentence that did not ask for typical values gets one, or a joint is opened on a page that cannot work it.
