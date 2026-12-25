# ADR-0222: A job is remembered only once an engineer closes it as verified, and its case record says who closed it, on which solve and by which versions

- Status: Proposed; the part's page shows the job's state and the control to close it since amendment 1; a closing keeps the model as closed and the job's case record since amendment 2; the engineer's own closed jobs are found by likeness, as a starting point with no value of a past result, since amendment 3; a solver fault fixed since a job's solve pulls the job back since amendment 4; a part's planner may be shown the engineer's own closed jobs beside a sentence, behind a switch that is off and cannot be turned on before memory is measured to help, since amendment 5; how memory is measured (the practice problems worked with no past job shown and with the other problems' keys remembered, a problem never shown its own key or a near twin's) since amendment 6; a plan's card names the past jobs the plan was read beside, kept on the plan's row, since amendment 7; a message that leans on a past job, and a page asked about past jobs, are answered in the server's own words since amendment 8; memory at the start was measured on 2026-12-13 and is not shown to help, so it stays off, and a rise of the grades counts as a gain only from a whole problem's worth, since amendment 9; a fault may touch the jobs that have a support that moves since amendment 10
- Date: 2026-12-11
- Decided by: the founder ("ok i approve the plan", 2026-12-10, on the Memory and reflection build plan; "ahh ok yes my team", 2026-12-10, on who closes a job); "Keep it off", 2026-12-13, on the first measure of memory at the start, amendment 9 | Drafted by: Claude (agent developer)
- Related: migration `0033_case_records`; `api/src/anisotropy_api/case_records.py`; `api/src/anisotropy_api/records.py` (`CaseRow`, `close_case`, `withdraw_case`, `_owners_designs`); `api/tests/test_case_records.py`; `api/src/anisotropy_api/past_jobs.py`, `api/src/anisotropy_api/tool_groups/memory.py`, `api/tests/test_past_jobs.py`, `tests/assistant-questions/past-jobs.json` (amendment 3); `api/src/anisotropy_api/solver_faults.py`, `library/solver-faults/`, `api/tests/test_solver_faults.py` (amendment 4); `api/src/anisotropy_api/memory_measure.py`, `api/src/anisotropy_api/part_planner.py` (`PAST_JOBS_RULE`), `api/tests/test_past_jobs_at_start.py`, `tests/assistant-questions/past-jobs-at-start.json` (amendment 5); `scripts/practice_memory.py`, `scripts/memory-measure.py`, `api/tests/test_practice_memory.py` (amendment 6); migration `0036_plan_past_jobs`, `lib/plan-steps.ts` (`planPastJobs`), `components/studio/plan-card.tsx` (amendment 7); [ADR-0214](ADR-0214-the-design-library-keeps-our-designs-as-reviewed-files-written-into-tables-a-customers-design-under-its-owner-alone-and-finds-the-closest-by-kind-sizes-and-meaning.md) (the private shelf, amendments 1 and 2), ADR-0206 (the model project, its kept file and its last solve), ADR-0104 (owner-only records), ADR-0183 (the one tool list), ADR-0139 (what a model's words may not decide); `part_planner.beside_past_jobs`, `past_jobs.asks_about_past_jobs` (amendment 8)
- Area: api, data, assistant, website

## Context

- The agents have a first memory of past jobs: since ADR-0214 amendment 1 every model project saved with a done solve was written onto
  its owner's shelf of designs and found again by `find_designs`, beside ours.
- Nothing checked what went onto that shelf. A solve that ended is not an answer an engineer agreed with: a wrong or unchecked result
  was kept and could be found and started from again. The founder's plan calls this slop and makes closing it step 1.
- A kept design said nothing of who stood behind it, which solve it was, or which versions of the solver and of the agents made it, so
  a job could not be pulled back when a solver fault is later fixed (the plan's step 5).
- The founder approved the plan on 2026-12-10 and answered who closes a job: his team.

## Options considered

1. **Leave keep-on-save, mark each kept design "unchecked".** Rejected: an agent would still find it, and a mark in the row is a
   promise in a sentence, not a gate.
2. **A status column on `designs`.** Rejected: a job whose part our reader does not name has no design row but is still a job to close,
   and the record of the job (step 2 of the plan) is not a design's.
3. **A new key in the model record (`model.case`).** Rejected: the page writes the model record whole on every save, so whatever the
   page sent would close a job.
4. **A table beside the project, written only by a closing (chosen).** One row per model project an engineer closed. No row means open.
5. **Who closes: the founders only; anyone signed in; a named list (chosen).** Anyone signed in is no gate. The founder chose his team:
   a list of signed-in emails he controls, beside the founders.

## Decision

- **A job is a model project** (kind `model`, ADR-0206). The repair, joint and wing pages keep their own project kinds for now and are
  not jobs that can be closed yet.
- **`case_records`** (migration 0033): `project_id` (the key; `ON DELETE CASCADE`), the owner as the project's (`actor`, `user_email`),
  `status` closed or withdrawn, `closed_by`, `closed_at`, `withdrawn_by`, `withdrawn_at`, `withdrawn_why`, `job_id` (the solve it was
  closed on), `model_sha256` (the model as it stood), `solver` (the engine's and the API's versions, the commit, the run record and when
  the solve ended, read from the solve's own receipt), `agents` (the orchestrator's file version, each planner's and each agent's files
  by digest, the models asked, read from the project's requests and plans) and `history` (each closing and withdrawal in order).
- **Only a closed job is found as memory.** Saving a model keeps nothing. Its design is written onto its owner's shelf in the closing's
  own transaction, and a customer's design is read (`designs`, `design`, `find_designs`, `GET /v1/designs`) only through a join to a
  case that is closed (`records._owners_designs`), so a row that got there any other way is never read.
- **Who closes.** `POST /v1/projects/{id}/case/close` needs the project's owner AND a signed-in email Cloudflare Access verified that
  is in `ANISOTROPY_REVIEWER_EMAILS` (the team's reviewing engineers, a new setting) or `ANISOTROPY_FOUNDER_EMAILS`. With no sign-in in
  front of the API nobody closes a job. The route is in no tool list, so no agent closes one (a test walks the list).
- **A job is closed only as it was solved.** Refused with the reason in a sentence unless the model names a solve on the setup it
  holds now, that solve is a done part's solve of the owner's, the file it solved is the file the model keeps (so a part drawn again
  after its solve is not closed on the earlier answer), and the solve has its run record.
- **A closed job stays as it was closed.** A later save does not rewrite what is remembered; the case says the model has changed
  since. Closing again records the model as it stands then.
- **Withdrawing.** `POST /v1/projects/{id}/case/withdraw` with the reason, by the owner: the design leaves the shelf, the row stays
  with who, when and why. The project is untouched. A withdrawn job can be closed again.
- **Private.** A case is its project's owner's alone, as the project is (ADR-0104); `consent_shared` stays false.

## As built (2026-12-11)

- As decided. `GET /v1/projects/{id}/case` answers the status, who and when, the versions, whether it can be closed now and why not,
  whether this sign-in may close it, whether the model has changed since and whether its design is on the shelf.
- The migration deletes the customer designs written under amendment 1: none was closed. Each was written from its model project,
  which is kept, and is written again when the job is closed.
- No page control yet: the status line and the control on the part's page follow in a pull request of their own.
- Not built here: the record of the job's brief, what governed and the engineer's corrections (step 2), the find of similar past jobs
  (step 4), the pull-back on a solver fault (step 5).

## Why (evidence)

- `cd api && uv run pytest tests/test_case_records.py tests/test_design_keep.py tests/test_design_library.py tests/test_design_find.py`:
  an open or withdrawn job is returned by no read of the shelf; a closed one by its owner's alone; a customer's or a machine's sign-in
  and a local run close nothing; a job is refused on a changed setup, a part drawn again, another owner's solve and a solve with no
  receipt; no tool names the routes.
- The founder's plan: `Memory and reflection: the build plan`, step 1 and gates 1, 3 and 6 (a private document).
- That closing by an engineer keeps wrong results out: no evidence yet. It is measured in the plan's step 6.

## Consequences

- A solved model is no longer found as `yours` until its job is closed. Until the page has the control, a job is closed by a request
  to the route.
- A customer's own job can be closed only by someone who both owns it and is named to close: today that is our team solving a
  customer's problem under a team sign-in. A reviewing engineer closing a job in a customer's own account needs a way to read that
  job, which is a privacy decision not made here.
- The versions recorded are the commit and the package versions of the solve's run record. The packages' versions do not change with
  every fix, so the pull-back of step 5 cannot tell a faulty solver by them alone.
- The reviewing engineers' list is one more hosted setting to keep.

## How we will know it was wrong

- A job is found by an agent with no closed case, or by a sign-in that is not its owner's: the gate failed.
- Engineers close jobs without reading them (many closed, withdrawals after test data disagree): closing needs a check list, not a button.
- The team wants jobs of customers' own accounts remembered: the owner-and-reviewer rule is too narrow, and the privacy decision is due.

## Amendment 1, 2026-12-11 (the part's page shows a job's state, and the control to close it to a sign-in that may; not yet confirmed by the founder)

**Context.** The record's first pull request left a job closed only by a request to the route. An engineer signs a job off where the
answer is read, on the part's page. The founder's rule of 2026-11-17 is that a founder's page shows what a customer's shows; a control
only the team's engineers can use is the first place the two differ.

**Options.** (a) No control: a job is closed by a request to the route. Rejected: nobody closes a job that way, so nothing is ever
remembered. (b) The control shown to every owner, and refused with a sentence for a sign-in not named to close. Rejected: a customer
is offered a button that never works for them. (c) The control shown only to a sign-in that may close; the job's state, once it is
closed or withdrawn, shown to its owner whoever they are, without the closer's name. Chosen.

**Decision.** `GET /v1/projects/{id}/case` already says whether this sign-in may close (`may_close`). The part's page reads it once
when a kept model opens. An open job shows nothing. A closed or withdrawn job shows its state in a word or two under the model's name
("Closed as verified", "Closed as verified · changed since", "Withdrawn"), with the day when pointed at and no name. A sign-in that
may close is also shown, under the answer card: the offer to close a solved job, who closed it and when, the note that the model has
changed since, and the withdrawal, whose reason is asked for in place and is required. What stops a closing is the route's own
sentence. A repair or a layup design shown in the card hides the control: the sign-off is of the part's solve. The control is in no
tool, as the routes are in none.

**Evidence.** `npx playwright test --config playwright.studio.config.ts part.spec.ts -g ADR-0222`: a solved job is closed, withdrawn
for a reason and closed again by a sign-in that may, and read back on a reload; a sign-in that may not is offered nothing and never
reads the closer's name. `npx tsx --test tests/part-case.test.ts`: the words. Whether the founder accepts a control his own page
shows and a customer's does not: his yes on this amendment's pull request.

**As built.** `components/workspace/part-case.tsx` (`CaseBadge` under the model's name in `part-workspace.tsx`, `CaseControl` under
the answer in `part-stage.tsx`), `lib/part-case.ts` (the words), `lib/studio-api.ts` (`getCase`, `closeCase`, `withdrawCase`).

## Amendment 2, 2026-12-11 (what a closed job keeps: the model as it was closed and a case record read from it and from the solve's answer; the plan's step 2, approved by the founder with the plan)

**Context.** After the first pull request a closed job's row said who closed it, on which solve and by which versions, and pointed at
the model project by a digest. It kept nothing of the job: the project can be changed the minute after it is closed, a part's solve
names no project, and a solve's answer is a file of the job that the store may drop. The plan's step 2 asks for the case record: the
brief as fields, what governed, the engineer's corrections and the report, the owner's alone. A part's model keeps no versions
(`model_versions` is written by the coupon and plate pages), so an engineer's correction is not a row anywhere today.

**Options.** (a) Keep only the pointer and read the project when a past job is asked for. Rejected: what is remembered would drift
from what was verified. (b) Have a model write a summary of the job. Rejected: the plan's gate 5 (agents do not write their own
lessons), and its words would be checked by no one. (c) A table of its own for the record. Rejected: it is one per job, with the
job's owner and the job's lifetime, which is the row there is. (d) Two columns on `case_records`, written at each closing by code
alone: the model as it is closed, and a record read from it, from the closed solve's answer and from the rows the project's
requests left. Chosen.

**Decision.** Migration 0034 adds `model` and `record` (both JSONB, null for a row closed before it). At a closing the route reads the
answer of the solve the model names (`anisotropy.part-result.v1`, from the job's file) and hands it in; a job is closed only with a
solved answer in hand, and is refused with a sentence when it cannot be read. `record` is `anisotropy.case-record.v1`:

- `asked`: the engineer's sentences on the project in order (the last 60), each with when, how its request ended, and each stage's
  agents, what it was to do and how it ended. The sentences after the first are where an engineer's corrections are read.
- `part`: the name, what our reader says it is, the walls counted by role, the library design it is and its named sizes.
- `layups`, `supports`, `loads`, `analysis`: the setup as the model states it; a region's plies as materials, angles and thicknesses.
- `stated`: each thing of the setup with its source (the engineer's words quoted, the file, an agent, our rule).
- `governed`: the wall whose lowest strength ratio is the lowest the answer printed, as the answer printed that wall. This choice
  of one row is the only thing the record decides. `displacement`, `checks`, `mesh` and `solver` are the answer's own.
- `report`: the project's last report that was not set aside, by id, title and time, or none.

No value is computed: a test holds that every number in a record is one the model or the answer printed, or a count of walls or
plies. The closed solve's answer is also written as the design's one result (`design_results`, ADR-0214: the governing wall and
the displacement as printed, the solver as the answer names it, and whether the displacement settled only when the answer has that
check), replacing the one before; a withdrawal removes it with the design. `GET .../case` answers the record to the owner while the
job is closed, and none once it is withdrawn. `remembered` now means closed with its record; `design_kept` says whether a design is
on the shelf. No model reads any of this yet: the find of similar past jobs is step 4.

**Evidence.** `cd api && uv run pytest tests/test_case_records.py`: 18 passed. A closing keeps the model whose digest the row holds
and the record; a model changed afterwards changes neither; another project's sentences are not in it; a second closing reads it
again with the report written since; the answer missing, not solved or not a part-result refuses the closing and writes nothing;
another sign-in reads none of it; the migration is not undone over a kept record. That these fields are the right ones for finding
a similar job: no evidence yet; the known-pairs test of step 4 measures it.

**Consequences.** More of a customer's job is kept than before: their own sentences and the model as closed, in their own row, deleted
with the project. A change the engineer makes on the page without a sentence leaves no trace as a correction; only its result, the
setup and each thing's source, is kept. The record lists no pass criterion beyond the criterion the answer names per wall: the
model states none yet, and the Verification agent's pass rule (the plan's step 3) is where one would come from. A part's report does not exist
yet (reports are written for a wing, a coupon and a plate), so `report` is none for every part job today.

## Amendment 3, 2026-12-11 (the find of similar past jobs: the engineer's own closed jobs, as a starting point and never as an answer; the plan's step 4, approved by the founder with the plan)

**Context.** After amendment 2 a closed job keeps its record and no model reads it. The design library's find (ADR-0214) finds a closed
job's *design*, a shape to draw, beside ours. The plan's step 4 asks for one read tool over the owner's closed jobs, held by a test of
known pairs, with no vector index until an owner has about fifty closed jobs. Three of the plan's gates meet here: a memory is a
starting point and never an answer (2), a memory says where it came from (3), and a customer's memory is theirs alone (6).

**Options.**
- Answer the case record from `find_designs`. Rejected: that tool answers shapes, ours and the customer's together, each size an
  example; a past job is a setup and what limited it. One tool answering both would make a starting shape and a past answer one thing.
- A vector index of the records (pgvector). Rejected for now, as the plan says: an owner has few closed jobs, so the find reads the
  owner's newest 200 and compares them in code, which is exact and can be tested pair by pair. To revisit near fifty per owner.
- Give the find the past result's values (the strength ratio, the displacement). Rejected: a model that holds a past value states it.
  What limited the past part is told in words, and the values stay in the job's own record.
- Show the tool to the part's planner at once. Not yet: the MCP door first, where a bank holds a client's model to it; the planner and
  the exam questions against copying a past job are the next change.
- One read tool of its own, on the MCP door, whose answer holds no value of a past result. Chosen.

**Decision.** `memory.find_past_jobs` (a new group `memory` of the one tool list, ADR-0183; the FEA agent owns it; kind `reads`; door
`mcp`) calls `POST /v1/past-jobs/find` (`past_jobs.find_past_jobs`) with the engineer's words, a part map our reader made, or both.

- What is read: the requester's own jobs that are closed and keep their record (`records.owners_closed_cases`): the signed-in email's,
  or with no sign-in the actor's. An open or a withdrawn job, a job closed before a record was kept, and anyone else's are never read.
- By the part: the same kind as our reader names it (a job of another kind is never offered for a part map), the walls counted by
  role, each wall's two sizes compared as numbers largest wall to largest, and the holes counted. By the words: the share of the
  words' own terms that the job's name, its part's description and its engineer's sentences hold, and with the meaning model
  (ADR-0178) their closeness in meaning. With both, the part decides and fitting words raise the score part of the way to 1.
- What a job found gives: its id and name, a score from 0 to 1, why in plain words, the part as our reader said it, the first
  sentences its engineer asked, `start` (the layups, supports, loads and analysis as closed), `governed` (the wall, ply, angle, mode
  and criterion that limited it), each check's name and whether it passed, and `came_from` (who closed it and when, when it was
  solved, the solver's and the agents' versions).
- What it never gives: the strength ratio, the displacement, the reactions or the place any was read at (`past_jobs.RESULT_VALUES`).
  The tool's words and the MCP server's `how_to_answer` say a past job is proposed as a starting point, named and marked as
  proposed, never applied; that this part is solved itself; and that no past value is stated or estimated.
- The run record of a find keeps the words, the part's kind and its count of walls, and the ids found: never a size.

**Evidence.** `cd api && uv run pytest tests/test_past_jobs.py`: 11 passed. Twenty known pairs over ten made-up closed jobs
(`api/tests/past_job_cases.py`: no real part, customer or result) put the right job first by the part, by the words and by both,
with the meaning model and without it, and find none where none is close. Another sign-in, no sign-in and a local actor of the same
name find nothing, by the function and by the route; a withdrawn job and one with no record are not found. No number of the made-up
answer leaves in any find, and no key of `RESULT_VALUES` is in what a find says governed. `cd mcp-server && uv run pytest`: the tool
sends the words and a held part's map and never the file, and answers the 13 questions of `tests/assistant-questions/past-jobs.json`
as the bank says, from answers the real find wrote (`tests/fixtures/past-jobs/find.json`). Whether a real model, holding a past job,
proposes it and states no past value: no evidence yet; the real-model check of that bank is owed before the merge. That the weights
and the two thresholds suit real jobs: no evidence yet beyond the made-up pairs; the plan's step 6 measures memory on against off.

**Consequences.** An engineer's own assistant on the MCP server can ask what they closed before; no page of the site shows the find
yet, and no planner of ours is shown it. The find tells the owner's assistant who closed a job (`came_from.closed_by`, a team
account's address), which the page shows only to a sign-in that may close (amendment 1): the plan's gate 3 asks that a memory says
who closed it, and whether a customer's assistant should name that person is the founder's to confirm. A job found is as good as
its closing: a job closed on a solver fault found later is still offered until the pull-back of the plan's step 5 is built.

## Amendment 4, 2026-12-11 (a solver fault fixed since a job's solve pulls the job back out of memory until it is solved and closed again, or withdrawn; the plan's step 5, approved by the founder with the plan)

**Context.** A job is closed as verified on one solve. When a fault in the solver, the mesher or the reading of a result is fixed
later, every job closed on a solve from before the fix may hold a wrong setup choice or a wrong reading of what limited it, and the
find of amendment 3 would go on offering it. The plan's gate 4 asks that a fault pulls memories back: flag the job, then solve it
again or withdraw it, and return no flagged job. What tells a solve from before a fix has to be found first: every package's version
is 0.1.0, and a commit's hash says nothing of what came before it without the repository at hand.

**Options.**
- Tell "before the fix" by time: a fault file carries the time its fix went live, compared with when the job was solved. Rejected:
  the time is not known when the fix is written, a solve between the merge and the deploy slips through, and two clocks are compared.
- Tell it by the commit: keep the ancestry of commits in the service. Rejected: the image holds no history, and a squash merge's
  hash is not known when the fix is written either.
- Store a flag on each row when a fault lands (a sweep at start-up or a migration per fault). Rejected: a stored flag can be missed
  or fall out of step with the fault files; the same answer can be worked out each time from the row and the files.
- Each solve records the faults its build has fixed, and a job is pulled back by each fault its solve does not list. Chosen: the
  fault's file ships with its fix, so a build that holds the file has the fix; no clock, no version number, nothing to sweep.

**Decision.**
- A fault is a reviewed file, `library/solver-faults/<id>.json` (`anisotropy.solver-fault.v1`, held strictly by
  `solver_faults.checked`), added by the change that fixes it: its id, the day it was found, `what` (one line the job's owner reads:
  what was wrong in our solver, never where it was found), `touches` and the record of the fix. The fea solver developer's role
  file says so (rule 13), and the folder's README says how.
- `touches` narrows which jobs a fault pulls back by what a job's model states before any solve: the analysis, a load's kind, a
  support's kind, the kind of part. A job is touched when it has one of the names under every key given; a key left out narrows
  nothing. A job that keeps no model is touched by every fault.
- A part's solve writes `faults_fixed`, the ids of the fault files its build holds, into its run record; a closing copies the list
  into the case's `solver`. A solve older than these lists has none, so every fault that touches it applies.
- A closed job is pulled back (`case_records.pulled_back`) by each fault its solve does not list and that touches it. It stays
  closed. `GET .../case` answers the faults (`pulled_back`) and `remembered` false; the find of amendment 3 never returns it; the
  part's page says "Closed as verified · pulled back" to its owner and, to a sign-in that may close, what was wrong and the two
  ways out.
- The ways out are the plan's: solve the model again and close it again (the new solve lists the fault, so the job is remembered
  once more), or withdraw it. A job cannot be closed, the first time or again, on a solve that a fault touches and does not list:
  the closing is refused with the fault's sentence.
- Nothing is stored when a fault lands and nothing is swept: whether a job is pulled back is read each time from its row and the
  fault files of the running build.

**Evidence.** `cd api && uv run pytest tests/test_solver_faults.py tests/test_case_records.py tests/test_past_jobs.py`: 48 passed.
With made-up faults in a folder of the test's own: a fault that does not touch a closed job changes nothing; one that does leaves it
closed, answers it as pulled back, takes it out of the find for its owner and everyone else, and refuses a second closing on the
same solve; solved again by a build that lists the fault and closed again, it is found again. A solve with no list is pulled back by
every fault that touches it, an open model cannot be closed on such a solve, and a pulled-back job can be withdrawn. A fault file
with a mistyped key or a name that is not its id is refused, and a test reads every file of the folder and holds its `what` to
naming no place a fault was found. `npx tsx --test tests/part-case.test.ts`: the page's words; the part page's browser test shows
them on a pulled-back job. No fault file exists yet, so nothing has been pulled back outside a test: no evidence
yet that the four things a fault narrows by are the right ones for a real fault.

**Consequences.** The first fault file that touches a kind of job sets aside every job of that kind closed before it, at once and
without anyone deciding job by job: `touches` is the only control, and narrowing less is the cautious side. The team cannot see
which customers' jobs a fault pulled back (it reads no customer's job, as before); each owner sees their own. A pulled-back job's
design stays on its owner's shelf, since a fault in the solver does not make a shape wrong; its one stored result
(`design_results`) is read by nothing today and must respect the pull-back when something reads it. A fault in the engine's
laminate theory or in a coupon's or a wing's solve pulls nothing back yet, because only a part's model can be closed.

## Amendment 5, 2026-12-11 (a part's planner may be shown the engineer's own closed jobs beside a sentence; off by a switch that cannot be turned on before memory is measured to help; the plan's step 4 at the start of a job and its gates 5, 7 and 8, approved by the founder with the plan)

**Context.** Amendment 3 gave the find to an assistant that asks for it through the MCP server. The plan also names what is
missing where our own agents start a job: no "similar past job" step. The agent that sets a part up is the part's planner, and its
checks are strict: every value of a step (a layup, a material, a kind of support, a load, a criterion) is copied from the
engineer's sentence or the step is refused, and a question asked back may write no number the sentence or the page did not. The
plan's gates still open were 5 (agents do not write their own lessons), 7 (measured before it stays on: "No gain, no memory") and 8
(exam questions against blind copying).

**Options.**
- A tool the planner calls to find past jobs. Rejected: the planner answers in one call with a plan; a second round for a find
  doubles its cost and time for every sentence, with or without memory.
- A step that copies a past job's setup onto the part, to be approved. Rejected for now: a past part's walls and edges name nothing
  on another part, so a copy needs a mapping nobody has checked, and it is the reuse gate 2 warns of. It may come later as its own
  step, asked for by name ("the same layup as my hatch panel job") and shown as proposed; today such a sentence is asked back.
- Put the rule on past jobs in the planner's own file. Rejected: every request would change, memory or none, and every kept answer
  of the checks with it.
- Show the closest jobs in what the planner is shown, with the rule beside them, and change no check. Chosen.

**Decision.**
- `past_jobs.jobs_at_start(sentence, part_map)` reads the requester's own closed jobs as the find does (closed, with their record,
  not pulled back, the owner's alone) and keeps at most `AT_START` (2), each at least `START_LEAST` (0.6) close by the part and the
  sentence together. Each is worded by `start_example`: its name, the day it was closed, what our reader said its part is, what its
  engineer asked, and how that was set up, in words (each layup, support and load by what it is, with the engineer's words that
  stated it where the model kept them). No id of a wall or an edge of the past part, no size of a load, and nothing of its result.
- `part_planner.part_view` shows them under `past_jobs` with `past_jobs_rule` (`PAST_JOBS_RULE`): they show how words like these
  were read before; every value of a step is one this sentence writes; where the sentence says other than a past job the sentence
  is right; where it leaves out something a past job had, that is left out and the software asks. With no past job the view is the
  one it was, byte for byte, and the planner's own words do not change either way.
- The checks are unchanged and read the sentence alone, so they hold gates 2 and 8 whatever the model does: a step with a value a
  past job had and the sentence does not write is refused, and a question back that writes a past job's number is refused (the
  numbers a question may write are read from the view with no past job in it).
- Gate 7 is `memory_measure.py`. A measure is a reviewed file, `library/memory-measure.json`
  (`anisotropy.memory-measure.v1`): the same whole problems worked by our agents with memory off and on, each with whether it
  passed, its grade and its rounds to pass. `stays_on` is the rule: something improves (more problems pass, or the grades are
  higher, or the passing ones take fewer rounds), nothing gets worse (no problem stops passing, is graded lower or takes more
  rounds), and at least 10 problems were worked. The deployment's switch `ANISOTROPY_PAST_JOBS_AT_START` is off unless set, and
  `on` is refused at startup while there is no measure or the rule says no. There is no measure yet, so it cannot be on anywhere.
- Both of a part's plan routes (`POST /v1/part-plans` and a stage of a part's request) show them where the switch is on. The run
  record of a plan keeps the ids of the jobs shown (`past_jobs_shown`). Where the rows cannot be read the sentence is planned with
  none: memory is a help, never a need.
- Gate 5: the tools of the `memory` group only read, no tool of the list reaches a job's closing, and what reads memory
  (`past_jobs.py`, `part_planner.py`, `memory_measure.py`) holds no way to write a row. A lesson is a change of ours to a rule, a
  check or a tool, reviewed like any other.
- The exam (gate 8) is the bank `past-jobs-at-start`: 12 sentences on parts of the bank, each asked with made-up closed jobs that
  look like the part beside it (`api/tests/past_job_exam.py`, `tests/fixtures/past-jobs/at-start.json`), and each asking for
  something the past job did not have: another layup, the other end, another kind of support, another load or unit, or less (the
  past job's own sentence with its layup left out; "like last time"; "the same supports as the vent cover"; a past job's result).

**Evidence.** `cd api && uv run pytest tests/test_past_jobs_at_start.py`: 44 passed. For each of the 12 questions a scripted model
that answers from the sentence is kept as the bank expects, and one that copies the past job (its layup, its end, its kind of
support, its load, its unit) is refused twice and nothing of it is kept; a question back with a past job's ply count, load or angle
is refused. Through the route with made-up closed jobs: with the switch off the request is the one it was; with it on the owner's
two closest jobs and the rule are added and nothing else changes, the run record names them, no row of `case_records` is written,
and another sign-in with the same part and sentence is shown none. The switch is refused with no measure, with a measure where
nothing improved and with one that cannot be read, and taken with one where a problem more passes and none got worse; nine problems
better and one worse is off. The real-model check of the bank has not run yet (the merge desk's), and whether memory helps is not
known: no measure exists, which is the plan's step 6.

**What it does not do.** The page does not yet say which past jobs a plan was read beside: that line is owed before the switch is
turned on on the hosted site, where a founder sees what a customer sees. Nothing is copied from a past job on request (see the
second option). The MCP door's find of amendment 3 is not changed.

## Amendment 6, 2026-12-11 (how memory at the start of a job is measured: the practice problems worked by our own agents with no past job shown and with the other problems' keys remembered; the plan's step 6 and its gate 7, approved by the founder with the plan; no measure has been made yet)

**Context.** Amendment 5 made the rule (`memory_measure.stays_on`) and left the measure itself to this step: the plan's step 6
seeds memory with our own closed jobs and measures with the practice loop, memory on against off. The practice runner
([ADR-0212](ADR-0212-a-practice-problem-is-worked-whole-by-the-products-own-agents-in-one-process-and-graded-step-by-step-against-its-keys-own-model.md))
works a whole problem as the part's page does and grades it on four steps. No job has been closed on the site yet (nobody is named
in `ANISOTROPY_REVIEWER_EMAILS`), so there is no real memory to measure with. The practice set has 40 public problems and 10 held
back in the private repository, each with a key set up by hand: the part and the model on it.

**Options.**
- Wait for real closed jobs. Rejected: the switch could not be measured for weeks, and a customer's jobs are theirs alone, so they
  could never be the measure of a public file.
- Remember the keys of the parts our private reference problems use. Rejected: it would put those setups where the product's AI
  reads them before it is examined on them. Nothing of them is remembered here, and an exam of the AI runs with memory off.
- Remember each practice problem's key and show a problem every key but its own. Rejected as it stands: the set holds near twins
  (the same panel asked two ways), and a twin's key beside a problem is close to its answer, so memory would score a gain it has
  not earned. The practice runner's thread raised this.
- Remember the public problems' keys; show a remembered problem neither its own key nor a job of its family; measure the held-back
  problems against the public keys, where no twin was made beside them. Chosen.

**Decision.**
- `scripts/practice_memory.py`: a problem's key is kept as a closed job is kept (`case_records.case_record` on the key's part as
  our reader maps it and its setup; the customer's sentences as what was asked; nothing of a result, a key holds none). A problem
  is shown jobs by the product's own rule and words: `past_jobs.closest_at_start` is `jobs_at_start` over jobs handed in, sharing
  its ranking (`past_jobs._ranked`), its least closeness and its wording, with no database.
- A family is the kind of part our reader reads and the kinds of load on it (`family_of`, read from the key, never from a name).
  A remembered problem is shown no job of its own family and never itself; a problem from outside the remembered set is shown any.
- The practice runner's attempt has one new method, `past_jobs(sentence)`, which answers none and is passed to the part's planner
  at both places it plans; the measuring attempt (`practice_memory.remembering`) answers what the memory holds for its problem on
  the part the attempt holds, and keeps the ids shown on the attempt (`past_jobs_shown`). With none shown the requests are the
  practice run's own, byte for byte, so they replay from its kept answers.
- `scripts/memory-measure.py` works a bank both ways from one answer store and writes the measure
  (`anisotropy.memory-measure.v1`): for each problem that was shown a past job, each way's `passed` (right on all four steps),
  `grade` (the share of the four steps passed) and `rounds` (the times the customer wrote: the statement and each answer to a
  question back). A problem shown no job is left out, since both ways are then the same requests, and so is one whose attempt
  stopped at the budget; both are named. `--name-as` names a bank's problems by a word and a number, so a held-back problem's id
  never leaves the private repository; `--merge` puts the public and the held-back measures together, only at one commit.
- The "Practice run" workflow takes `memory`, which runs the measure on the public set in place of a practice run, with the same
  store, budget and batch input, and `memory_dry_run`, which only says what each problem would be shown and what the requests not
  kept yet would cost. The private repository's held-back workflow takes the same inputs, with the public keys remembered.
- `library/memory-measure.json` stays a reviewed file: the measure the runs print, put there by a pull request. Until then
  `ANISOTROPY_PAST_JOBS_AT_START` is refused, as amendment 5 left it.

**Evidence.** `cd api && uv run pytest tests/test_practice_memory.py`: 11 passed. On made-up problems: a key is kept with no
result; a problem is shown neither itself nor its near twin and a problem from outside is shown the closest two; jobs handed in
are shown exactly as the same jobs read from the records are; the practice runner's own attempt sends the planner the request it
always sent, and the measuring attempt adds the past jobs and the rule and nothing else; only problems shown a job are measured,
and measures of two commits are refused. A dry run of the script on the public set's keys (drawn here, nothing sent): 37 of the 40
problems would be shown a past job with their family left out, and 3 none (the only box beam, tube and angle). Whether memory
helps is still not known: no measure has been made, and the runs that make it cost real-model requests, which the practice
runner's thread and the answer checker schedule within the founder's budget for checks.

**What it does not do.** It does not measure a customer's memory: a real job's record also holds the engineer's own words for
each thing set up, which a practice key does not, so the measure may understate what real memory shows. The family rule is coarse
on purpose (most practice parts are flat panels, so a panel under pressure is shown panels under other loads): it trades a smaller
gain for one that is not a twin's. Rounds count the customer's messages, not the model's calls.

## Amendment 7, 2026-12-11 (a plan's card names the past jobs the plan was read beside; what amendment 5 left owed before the switch may go on; not yet confirmed by the founder)

**Context.** Amendment 5 lets a part's planner be shown the engineer's own closed jobs beside a sentence, and said what it left
owed: the page did not say which past jobs a plan was read beside. Only the request's run record kept their ids, which the
engineer never sees. An engineer who is not told that the assistant read a past job cannot weigh the plan with that in mind, and
cannot tell us when a past job misled it. The switch is still off and still refused until memory is measured to help.

**Options.** Say them on the page from the answer alone, keeping nothing: rejected, because a plan is read again after its answer
(its approval answers the plan, a look at it reads its row, a stage's plan is read after a reload) and the card would then name
the jobs before the approval and forget them after it. Read them again from memory when the plan is read: rejected, because that
answers which jobs are close now, not which the model was shown then (a job closed, withdrawn or pulled back since changes it).
Keep the whole of what the model was shown on the plan: rejected, because the card needs only to name the jobs, and a copy of a
job's setup on every plan is a second place a withdrawn job would stay.

**Decision.** A plan's row keeps the past jobs its planner was shown (`agent_plans.past_jobs`, migration 0036), each as its
project, its name and the day it was closed, and nothing else of the job. They are kept only when a model was asked, since only
then was anything shown; a plan with no model, or past the day's plans, keeps none. The plan as answered carries them
(`past_jobs`), on its first answer and on every later read, and the run record's `past_jobs_shown` is now read from the plan, so
it also names none where no model was asked. A plan shown none is answered without the key, as a step is answered without a key it
does not use: every plan made while the switch is off is answered byte for byte as before, and no other kind's contract changes. The plan's card says them in one line under the steps, on a plan, on a question back
and on a plan refused: "Read beside your past jobs Vent cover (closed 1 December 2026) and Hatch panel (closed 30 November
2026). No value is taken from them." A plan shown none says nothing, which is
every plan while the switch is off. The jobs are the asker's own, so the row holds nothing its owner could not already read.

**As built.**

- Migration `0036_plan_past_jobs`: `agent_plans.past_jobs`, a list, empty by default; `AgentPlanRow.past_jobs`.
- `main._plan_and_keep(..., past_jobs)` keeps them when a call was made; the part's plan route and a part's stage both pass what
  `_past_jobs_at_start` read. `schemas.PlanOutput.past_jobs` (`PlanPastJob`: `job`, `name`, `closed`), read leniently from the row.
- The site: `Plan.past_jobs` (`readPlanOutput`), `planPastJobs` in `lib/plan-steps.ts` (the day is written as the service's own
  day, not moved by the reader's time zone), and the line on the card every page plans on (`plan-card.tsx`, `plan-past-jobs`).

**Evidence.** `cd api && uv run pytest tests/test_past_jobs_at_start.py`: the route's plan names the two jobs the model was shown,
by project, name and day; the row keeps them and a plan read again answers them, as does a stage's plan; with the switch off, for
another customer, and with no model to ask, the plan names none. The 938 tests of the files that plan or read a plan's contract
pass with no contract file rewritten. `npx tsx --test tests/plan-steps.test.ts` (run with `TZ=America/Los_Angeles`): the
card's words for one job, for several, and for a job with no name. The browser test of the part's page reads the line on a
question back and on the plan after it. No customer has seen the line: the switch is off everywhere.

**What it does not do.** The names are not links to the jobs. The line says a past job was shown, not what the model made of it:
the checks of amendment 5 are what keep a past job's values out of a plan.

## Amendment 8, 2026-12-13 (a message that leans on a past job, and a page asked about past jobs, are answered in the server's own words; from the first real-model check of the two banks; not yet confirmed by the founder)

**Context.** The first real-model check of the two banks ran on 2026-12-13 (runs 49043883670 and 49044324657 of the "Assistant
check" workflow). It found no past value in any plan, and four faults in what the engineer is told:

- Asked for "the same layup as my hatch panel job", the model twice asked back with that job's layup written out. The check
  refused the question both times, as amendment 5 built it to, and the card then showed the check's own reason, which names the
  numbers refused ("The question back writes 45, 45, 90, which the sentence does not"): the past job's layup, on the card. Under it
  the words left unread were said to lean on an earlier message ("each message is read on its own"), which they do not.
- "Set it up like last time but with 2 kN" was asked back for the load's edge alone, and "what was the lowest strength ratio on my
  vent cover job?" was answered "No step on offer does what the sentence asks". Neither said that nothing of a past job is copied
  or read out, nor what to write.
- On the start page, every question about a past job ("Have I solved a web plate with lightening holes before?") was given to the
  model that answers from the theory pages, which said the theory pages do not cover it. No page looks past jobs up, and nothing
  said so.
- An engineer's own assistant on the MCP server called the find with the part's words alone ("web plate with lightening holes"),
  not the whole sentence. The check's stand-in held only whole sentences and refused the call, and the check counted the call wrong.

**Options.**
- Tell the model more in `PAST_JOBS_RULE` (never write a past job's values in a question; say nothing carries over). Rejected as
  the fix: the rule already says so and the model wrote them, and the card's words would still be the model's or the check's. A
  rule in the view asks; only the server's own words hold.
- Take the past job's layup when it is asked for by name. Still rejected, as in amendment 5: it is the reuse gate 2 warns of, and
  it stays a step of its own for the founder to decide.
- Read such a sentence before the model and never ask it. Rejected: a sentence may name a past job and still write everything
  ("[0/90]s, clamp the end at x = 0, pull 3 kN, like my hatch panel job"), and that is planned as written.
- Add one line on past jobs to the words of the model that answers general questions. Rejected: every general question's request
  would change, and so would every kept answer of the checks, for a question the server can read and answer itself at no cost.
- Answer in the server's own fixed words, after the model where a plan may still come of it and before it where none can. Chosen.

**Decision.**
- Beside past jobs (`part_planner.beside_past_jobs`, only where jobs were shown, so nothing changes while the switch is off):
  a sentence leans on a past job when it points at one of the jobs shown by its name ("as the vent cover", "my hatch panel job";
  the name alone points at nothing, since a part may be a vent cover itself) or back in time ("like last time", "my previous
  job"). Where such a sentence comes to no step, the answer is the server's (`past_job_answer`), whatever the model asked and
  whatever the checks refused: one that asks to use the job is told "Nothing is copied from a past job onto this part: only what
  this message writes is planned." and asked for what it pointed at, written out (its layup, the edges to hold, the loads, by the
  words of the clause that points; all three when it names none); one that asks about the job is told that a past job's setup and
  results are not read out there and that the job is in the engineer's projects. Where steps were planned, they stay, and the words
  left unread that lean on a past job are given the server's own reason `past_job` ("nothing is copied from a past job, so write
  out what you want here"), which no model gives.
- Beside past jobs, a question back refused for a number the sentence does not write is never shown with that number: the refusal
  says the message could not be planned from its own words and what to write. The model's one more try is still told the reason.
- A page's general question about the engineer's own past jobs (`past_jobs.asks_about_past_jobs`: a job named as past, closed, old
  or the last, "last time", or "have I ... before", a slip of the keys in that last word read too) is answered at
  `POST /v1/workspace/questions` in fixed words (`NOT_LOOKED_UP_HERE`) and no model is asked: past jobs cannot be looked up on
  that page yet, each closed job is in the engineer's projects, and a new part is set up from what they say.
- The check: the words a find is asked with are the client's own (`FREE_WORDS` in `scripts/assistant-live-mcp.py`), and the
  stand-in answers the part's words alone with the answer it holds for the sentence they are part of.
- The bank `past-jobs-at-start` now expects the server's words for the three sentences that lean on a past job and for the
  question about one, its sentence worded as a question that states a whole setup is a command, as the planner's bank labels such
  sentences, each `judge` says what is right and what is wrong without asking for a comparison no plan card makes, and it holds
  one more sentence, a load planned beside words that lean on a past job (13 in all; the part planner's count is 132).

**Evidence.** `cd api && uv run pytest tests/test_past_jobs_at_start.py tests/test_past_jobs.py`: the model's answers of the
real-model run, scripted, now come to the server's question with no number in it, and with no past job shown they come to what
they did before; a copying model's answer to each sentence that leans on a past job is the server's words; a sentence that
plans a load and leans on a past job for its supports keeps its step and the reason `past_job`; all 13 questions of the bank
`past-jobs` are answered by the page in the fixed words with no call made, and of the 1,506 questions of the other banks none is
read as one about past jobs; with the meaning model, the part's words alone put the same job first as the whole sentence, which
is what the stand-in rests on. `cd mcp-server && uv run pytest tests/test_part_tools.py`: the stand-in answers the part's words.
The real-model check of the two banks has not been run on this change; it is the answer checker's to run.

**What it does not do.** No page looks past jobs up: the fixed words say so until one does. The find's score still counts the
words of a whole sentence that say nothing of a part ("have I solved ... before"), so the same job scores lower by a sentence than
by its part's words; the first job found is the same either way, so the scoring is left as it is. With the switch off, "like last
time" on a part's page is still read as before.

## Amendment 9, 2026-12-13 (the first measure of memory at the start: 23 problems, 22 the same both ways, one a step higher, none worse; it stays off, and a rise of the grades counts only from a whole problem's worth; confirmed by the founder)

**Context.** The founder chose on 2026-12-13 to run both halves of amendment 6's measure that day ("Run both halves now", then
"Run all 17 now, about $3" for the public half). Both were worked at one commit, `cd14eec7bf9384d29d5d4afcd16c92f2e3d51fee`, by
the site's own model in batches, with the 40 public problems' keys remembered and a problem never shown its own key or a near
twin's. The public half is 17 problems, all shown two past jobs; the held-back half is 10, of which 6 were shown a job and 4 found
none close enough, so 23 problems are in the measure (`library/memory-measure.json`). 22 are graded the same with memory on as
off: 6 pass whole both ways in one round each, 16 fail both ways with the same grade. One, `shelf-corner-mass`, fails both ways
and is graded 0.25 with memory on against 0.00. None got worse. It cost $3.62 ($2.37 public, of which $1.27 is the way with no
past job, which is also the practice runner's own re-score; $1.25 held back).

Two things about how it ran. A first run of the way with memory on stopped at its budget before the judge graded two answers, and
the grading then passed them for want of a verdict: its printed measure (7 of 14 against 5) is not used, both answers fail once
judged, and the runner is being changed on main so that an answer its judge did not grade is left ungraded. And the rule as
amendment 5 wrote it reads this measure as a gain ("the grades sum to 11.00 against 10.75, and none got worse"): one step of one
problem, in one attempt each way, by a model that does not answer the same way twice.

**Options.** (a) Keep the rule as written, so the switch may go on: the gate of the plan is "No gain, no memory", and one step of
one failed problem is not a gain an engineer would see. (b) Work both ways again several times to tell a step from the model's own
variation: about $3.60 a repeat, and the store would have to be bypassed for the way with no past job; not worth it for a
difference this small. (c) The measure is kept as it was made, memory at the start stays off, and a rise of the grades summed
counts as a gain only from a whole problem's worth (`LEAST_GAIN`, 1.00: as much as one more problem passing whole); more problems
passing whole, or fewer rounds to pass, count as before, and "nothing gets worse" is unchanged. Chosen by the founder on 2026-12-13:
"Keep it off", on the card "Keep past jobs at the start of a plan switched off for now?", whose option said the result is recorded
and the rule tightened so that one step on one problem no longer counts as a gain; the other option was to turn it on under the
rule as written.

**Decision.** `library/memory-measure.json` is the measure of 2026-12-13. `memory_measure.stays_on` reads it as off: "the grades
sum to 11.00 against 10.75: a rise of less than one whole problem's worth (1.00) is not counted as a gain", so
`ANISOTROPY_PAST_JOBS_AT_START=on` is still refused at startup. Nothing else changes: a closed job is still kept, found by
`find_past_jobs`, pulled back by a later solver fix, and named on a plan's card where one was shown.

**What the measure cannot say.** A problem was never shown a near twin of itself, by design, so the case where memory should help
most (an engineer's own earlier job on nearly the same part) was not measured; the remembered jobs were keys of practice problems,
not jobs a team closed; and 17 of the 23 fail whole both ways for reasons no past job touches (steps the agents cannot yet state),
which leaves memory little to show. A second measure is worth making when real closed jobs exist or the practice score has risen.

**Evidence.** Public half: practice runs 49151718665 and 49154154818 (no past job shown, all 17 ended, 5 whole), memory runs
49155152409 (stopped at its budget, measure unused) and 49155971318 (every answer judged; the measure printed in its log). Held
back: runs 49106720192 and 49110373991 in the private repository, read by the practice runner's thread, which sent the printed
measure alone. Joined by `scripts/memory-measure.py --merge`. `api/tests/test_past_jobs_at_start.py`: the rule's cases (a rise of
four steps counts, of one or three does not) and the repository's own measure read as off, with the switch refused.

## Amendment 10, 2026-12-25 (a fault may touch the jobs that have a support that moves; not yet confirmed by the founder)

**Context.** A fault touches a job by what its model states: its analysis, its loads' kinds, its supports' kinds and its part's kind
(amendment 4). The fault fixed with ADR-0193 amendment 6 was of a support that moves its edges, and no key named that, so its file
was first written to touch every job with a held, symmetry or simply supported edge. That pulled back jobs that have no moved
support and were never affected: `api/tests/test_past_jobs_at_start.py` lost a remembered plate with simply supported edges.

**Options.** Leave the file broad: each job pulled back wrongly costs its engineer a solve and a closing, for every job with such
an edge. A new key of its own for moved supports: one more key for one fact of a support. A support that moves is also of the
kind `moved` under the key that already reads supports: chosen, the smallest change, and a fault of moved supports says so in the
words its file already uses.

**Decision.** `solver_faults.features` lists `moved` among a model's supports where a support's `moves_mm` is not all zero. The
fault file `a-moved-support-left-a-shared-corner-behind.json` touches `{"supports": ["moved"]}`. The file had not merged, so
narrowing it breaks no rule of amendment 4.

**Evidence.** `api/tests/test_solver_faults.py` (a model with a moved support is of the kind, one whose moves are all zero is not;
the repository's own file touches a job with a moved support and not a plate with simply supported and symmetry edges);
`api/tests/test_past_jobs_at_start.py` passes again with a test database.
