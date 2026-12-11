# ADR-0222: A job is remembered only once an engineer closes it as verified, and its case record says who closed it, on which solve and by which versions

- Status: Proposed; the part's page shows the job's state and the control to close it since amendment 1; a closing keeps the model as closed and the job's case record since amendment 2
- Date: 2026-12-11
- Decided by: the founder ("ok i approve the plan", 2026-12-10, on the Memory and reflection build plan; "ahh ok yes my team", 2026-12-10, on who closes a job) | Drafted by: Claude (agent developer)
- Related: migration `0033_case_records`; `api/src/anisotropy_api/case_records.py`; `api/src/anisotropy_api/records.py` (`CaseRow`, `close_case`, `withdraw_case`, `_owners_designs`); `api/tests/test_case_records.py`; [ADR-0214](ADR-0214-the-design-library-keeps-our-designs-as-reviewed-files-written-into-tables-a-customers-design-under-its-owner-alone-and-finds-the-closest-by-kind-sizes-and-meaning.md) (the private shelf, amendments 1 and 2), ADR-0206 (the model project, its kept file and its last solve), ADR-0104 (owner-only records), ADR-0183 (the one tool list), ADR-0139 (what a model's words may not decide)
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
