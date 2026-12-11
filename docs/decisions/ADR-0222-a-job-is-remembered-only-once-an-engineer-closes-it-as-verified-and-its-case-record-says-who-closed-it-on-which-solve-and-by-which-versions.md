# ADR-0222: A job is remembered only once an engineer closes it as verified, and its case record says who closed it, on which solve and by which versions

- Status: Proposed; the part's page shows the job's state and the control to close it since amendment 1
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
