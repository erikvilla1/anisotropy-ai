# ADR-0219: A strip's grips, its gauge and a ply's weave stated in a sentence are typed steps of the repair's tool list, and the repair chat never runs without them

- Status: Proposed
- Date: 2026-12-10
- Decided by: Founder, 2026-12-10 ("now fo rthe joint and repair, we might need to create a repair agent that undeerstand everythign about repair ... and be able to solve the problems"); the model tree thread agreed the same day that this slice is the repair's, and asked that the three be typed steps of the repair's tool records so the one model can call them later
- Related: [ADR-0195](ADR-0195-a-strip-gripped-at-its-ends-is-solved-free-to-bend-by-our-own-plane-elements-stiffened-by-its-pull-with-calculixs-large-rotation-solve-as-its-twin.md) (the grips), [ADR-0196](ADR-0196-a-gripped-strip-is-read-as-its-test-reads-it-a-stated-gauge-on-one-face-its-strain-and-chord-modulus-the-load-against-its-strain-and-the-load-over-the-strips-width.md) (the gauge), [ADR-0197](ADR-0197-a-repairs-ply-may-be-woven-its-weft-breaks-as-its-warp-does-at-its-own-strength-and-energy-and-its-crack-between-the-two-only-slides.md) (the weave), [ADR-0136](ADR-0136-a-repairs-chat-reads-one-change-into-the-engines-form-and-previews-it-on-a-copy-and-a-sweep-names-the-smallest-repair-whose-adhesive-stays-elastic-at-a-load-with-that-pick-solved-as-a-slice.md) amendment 2 (a description in values), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) (the planner), [ADR-0183](ADR-0183-every-tool-a-model-may-be-offered-is-defined-once-in-one-list-in-the-api-with-the-words-each-door-shows-the-kinds-of-project-it-fits-and-the-route-or-typed-change-that-carries-it.md) (one tool list), [ADR-0217](ADR-0217-each-kind-of-bonded-repair-and-joint-is-explained-by-one-reviewed-entry-its-example-read-by-the-engines-own-reader-and-found-by-the-repairs-search-and-the-one-search.md) (its gap "repair-gauge-grips-weave-in-chat")
- Area: engine, api, assistant, website

## Context

- A repair file states a strip gripped at its ends (ADR-0195), a gauge centred on the repair (ADR-0196) and a woven ply (ADR-0197), and the page sets each. The repair chat could not read any of them from a sentence (found 2026-12-08, project note "repair-chat-gaps"):
  - "read the strain over a 25 mm gauge on the front face" was "Not a message I can read yet", with a model too: no gauge sentence reached the planner.
  - A sentence stating grips and a gauge and asking to carry the repair until it cannot hold the load started the plies' run and dropped the grips and the gauge without a word: a command word beat the stated values.
  - "make the patch plies a woven fabric" was refused or unread; a description had no path for a weave.
- Knowledge alone (ADR-0217) does not fix this: it is routing and a missing path.

## Options considered

1. **Three typed steps in the one tool list, each the engine's own description of its paths, and the chat sends any sentence that states them to the planner (chosen).**
2. **Only the describe step, with `panel.held`, `panel.gauge` and a new weave path.** It already states grips and a gauge, yet the model was never given a sentence; a typed step names the act in the engineer's words ("grip", "gauge", "weave"), and the one model can call the same three steps later (the model tree thread's ask).
3. **The page's own patterns read the three with no model.** Rejected for now: a gauge needs a strip gripped at its ends, and a weave a typed ply; a pattern would have to state those rules again. With no model the page now says where each is set and starts nothing.

## Decision

- **Engine** (`repair/changes.py`): a description may state `parent.weave`, `patch.weave` and `cover.weave` ("tape" or "woven"), apart from the material. As the page's `withWeave`: a typed ply writes "woven" and leaves the key out for a tape; the fracture energies only the other weave has leave the table. A weave belongs to a material, so two are refused in plain words (amended after the first real-model check, below): plies made of another table's ply (the example's patch is the laminate's ply: "The patch's plies are the laminate's ply, so their weave is that ply's ..."), and a library material whose record says the other weave ("The laminate is the library's IM7 / 8552, a unidirectional tape by its record: a woven fabric is another material ..."). Its words: "a woven fabric, its fibres running both ways" or "a unidirectional tape, its fibres all along 1". A description that holds the panel flat again takes its gauge with it, unless it states one, as the page does.
- **Tool list** (`tool_groups/repair.py`): three planner steps after `regroup_steps`, each carried as the engine's `describe`:
  - `hold`: `choice` ends or flat, and the length free between the grips (`value`, `unit`) or null.
  - `gauge`: its length (`value`, `unit`, required) and the face it reads (`choice` back or front, or null).
  - `weave`: `table` parent, patch or cover, and `choice` tape or woven.
  One `choice` argument serves all three, as the API's structured outputs take at most 16 parameters of a union type.
- **Planner** (`planner_kinds._typed_description`): each typed step's arguments become a describe step's entries and are read as a description's are (every number the sentence's, with its unit). A gauge with no length is refused ("asked for in one question"). The engine refuses a grip on a round repair, a gauge on a panel held flat and a weave against a library record in its own words. The Repair agent's instructions say the three come after the describe step and before every run, and a run never leaves them out.
- **Repair chat** (`lib/repair-chat.ts`, `setupOf`):
  - A statement that names grips (grips, held at its ends, a test machine), a gauge (with a length, or put on a face, or reading the strain) or a weave (woven, fabric, a weave, unidirectional tape) is a plan where a model reads.
  - With no model it is "repair-unread" with what it states. It answers where each is set ("Grips and a gauge are set in the steps", pointing at Load, or the material's step for a weave) and "Nothing was changed or started from this message". It never starts the plies' run without them.
  - A question of them ("what is a gauge length", "is the laminate woven?") is asked, never planned.
- The gap entry `repair-gauge-grips-weave-in-chat` (ADR-0217) now says what remains: with no model, the page's patterns cannot state them.
- `tests/fixtures/tool-list/repair-planner-tools.json` and `tests/fixtures/specialists/words.json` are written again on purpose with the three steps and the instructions' new paragraph.

- **After the first real-model check** (5 new questions, 2026-12-11: 0 hold, 3 weak, 2 fail): both weave questions got a plan refused with no plain reason and no question. The model is now shown each table's weave (`materials[...].weave`: the record's, the table's, or none for plies of another's ply) and the panel's shape, hold and gauge (`panel`); the Repair agent asks one question rather than planning a weave where it cannot belong, or a grip on a round repair (never making it a strip unasked), and a gauge question asks for the length and the face.

## Why (evidence)

- Engine tests (`engine/tests/test_repair_changes.py`):
  - A typed ply made woven writes the key, drops `matrix_tension_energy` and keeps the shared energies; made tape again, it drops the weft's.
  - A woven im7-8552 is refused by the reader in its words.
  - Held flat again, the gauge goes.
- Planner tests (`api/tests/test_planner_kinds.py`):
  - A strip's "Grip the strip at its ends 200 mm apart, read the strain over a 40 mm gauge on the back face, and carry it until it cannot hold the load" plans hold, gauge and the plies' run. The engine reads the result as gripped, 200 mm free and a 40 mm back-face gauge.
  - A made-up 45 mm, a gauge with no length and a face that is no face are refused.
  - On the round example the grip is refused for "strip".
  - The weave step on a library ply is refused; on a typed ply it is planned.
- Site tests (`tests/repair-chat.test.ts`): the same sentences route as above, the questions are not planned, and "carry it until it cannot hold the load" alone is still the plies' command.
- Bank: five new questions in `tests/assistant-questions/repair.json` (plain, loose, typo, jargon), each `route: repair-plan` with the no-model answer checked offline. Their live judges need the real model; that check is pending at the merge desk.
- Every example is made up (a 200 mm strip, a 40 mm gauge, the page's own example). Nothing is taken from a benchmark, its brief or runs, or the practice set.

## Consequences

- The one model can call `repair.hold`, `repair.gauge` and `repair.weave` once repair moves onto it; that move stays with the model tree thread.
- Not yet: the page's own patterns with no model read none of the three; a weave stated for a library material is refused rather than offered a woven record; the planner does not make a round repair a strip on its own when a sentence grips "the strip".

## How we will know it was wrong

- The real-model check of the five new repair questions shows the model leaving out the grips or the gauge before a run, or calling a weave set when the engine refused it: then the typed steps' words or the Repair agent's paragraph are not enough, and the planner itself should refuse a run planned after such a sentence without them.
- Engineers state grips, a gauge or a weave in words `setupOf` does not catch, and the run starts without them again: the patterns are too narrow, and the bank gets those sentences.
- A statement caught as setup that names none of the three (a "gauge" or a "tape" in another sense) is sent to a plan the engineer did not mean: the patterns are too wide.
