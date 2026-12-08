# ADR-0192: A project's report is written by a Report agent from a record code makes of its runs: the model writes the words and chooses theory and rows by id, code places every number, equation and the verdict

- Status: Proposed; slice 4a (the API's side, wing projects, behind the orchestrator's switch, which is off; nothing on any page)
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 ("start it now", on building the orchestrator and agents plan; the Report agent moved up to slice 4 the same evening, consulting-first: the report is the deliverable, every number checked against the run record; "Yes, as proposed", on the workspace proposal whose slice 4 is "Report as the tree's last row and the last stage; report view in the middle of the page with Download PDF") | Drafted by: Claude Code
- Related: [ADR-0191](ADR-0191-an-orchestrator-lists-a-sentences-work-as-stages-of-agents-each-stage-a-plan-of-the-projects-planner-on-words-quoted-from-the-sentence-or-from-what-an-earlier-stage-found.md) (the orchestrator, whose last stage the report becomes in slice 4b), [ADR-0185](ADR-0185-each-agent-the-api-asks-a-model-through-is-a-folder-of-files-its-instructions-and-tools-in-a-specialist-md-read-by-one-harness-narrowing-the-one-tool-list-never-adding-to-it.md) (agents as files), [ADR-0183](ADR-0183-every-tool-a-model-may-be-offered-is-defined-once-in-one-list-in-the-api-with-the-words-each-door-shows-the-kinds-of-project-it-fits-and-the-route-or-typed-change-that-carries-it.md) (the one tool list), [ADR-0102](ADR-0102-a-question-of-why-about-a-result-is-answered-in-words-from-the-results-fact-sheet-and-the-matching-sections-of-our-own-theory-pages-named-under-the-answer.md) (a number guard over the model's prose), [ADR-0135](ADR-0135-a-stepped-patch-repair-is-worked-on-a-page-of-its-own-under-fea-by-hand-on-every-change-and-as-a-solved-slice-on-request-and-its-report-is-a-page-laid-out-for-paper.md) (the repair's report, printed by the browser), [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md) (the model never decides), [ADR-0120](ADR-0120-each-call-to-the-language-model-is-kept-as-a-row-with-who-asked-what-for-the-tokens-billed-and-their-cost-read-through-three-views.md) (a call's cost), `api/src/anisotropy_api/report.py`, `api/specialists/report/specialist.md`, `api/tests/test_report.py`, `tests/assistant-questions/report.json`
- Area: api, assistant

## Context

- The company starts as composite engineering consulting: what a customer receives is a report of how their part was analysed. The orchestrator plan's Report agent "reads the run's record, theory pages, material sources and covering benchmarks; writes problem, method (equations and assumptions), results (where read), checks, limits; changes nothing; never prints a number not in the record (a checker refuses), never writes equations from memory, never rewords the server's verdict, never shows source code".
- A wing project keeps its description; the engine works its hand calculation in well under a second and gives the same numbers for the same description; its finite element check is a job of the project whose report is read from the job's file (ADR-0119), never cheap to run again.
- The theory pages are split into sections with ids (`theory.sections()`), each with its equations in ```math blocks.
- The guards that exist read a model's prose for numbers (ADR-0102) and for approval words (ADR-0139). The shared number pattern did not read a number just before a sentence's full stop; PR 473 fixes it for the chat.

## Options considered

1. **The model writes the whole report from the record, and a checker reads it.** Every number, equation and verdict in the model's text would have to be parsed back and matched; an equation written from memory cannot be told from the page's by a check of numbers. Rejected: the checks would be weaker than the plan's rules.
2. **Code writes the whole report (a template), no model.** Every number is right, but nothing explains what the numbers mean or what the method assumes for this run; the plan's "the Report agent chooses and explains" is not met. Kept as the fallback.
3. **The model writes only the words and chooses by id; code places the rest (chosen).** The model writes at most three short paragraphs per section, chooses one to four theory sections for the method and the facts each section shows as a table, all by id from enums in the schema. Code prints each row's value from the record, each chosen section's equations from its page, and the engine's verdict at the head of the results. The checks then only need to read the words.
4. **Store only the record and fill a report again when it is read.** A report would change when a theory page changes. Rejected: a report the engineer handed a customer must read as it was written.

## Decision

Option 3, for wing projects first:

- **The record** (`report.wing_record`): the description as the project keeps it, the hand calculation worked again by the engine, and the project's latest finite element check of this same description (by digest) that ended done, read from its job. Each value is a fact with an id, a part (problem, results, checks), a label, the value as the wing page prints it and its unit; the key facts (lowest margin and where, mass, the model's and the hand calculation's margins away from the clamped root) must be in the results. The verdict is the engine's in the wing page's words (`answerWords`); the limits are code's sentences. The theory on offer is the wing's sections, the finite element model's only with a check.
- **The call**: one call (`write_report`), effort low, the site's model; the Report agent's words in `api/specialists/report/specialist.md` under `## write`, then the shared rules. The model is shown the facts, the verdict, the limits, the theory on offer (id, name and opening) and what the engineer asked of the report, if anything; nothing of who asked, the project's name or the model's title.
- **The checks** (`report.check_report`): five sections in order; at most three paragraphs of at most 600 characters; every number a fact's at the precision written (a negative fact may be written by its size); no equals sign, TeX, power, index or fraction of symbols; no file, path, name with underscores or decision record; no program's name; none of the page's banned words (`BANNED_TERMS`); no sentence that passes, fails, holds or calls the design adequate in words of its own (a sentence of the verdict or the limits quoted exactly is allowed), and none that calls it safe; theory only in the method, one to four, on offer; rows only of the record's facts, each once. Refused once, the model is asked again with the reasons; refused twice or with no model, the template's report stands, kept as set aside with the reasons.
- **Kept**: a new row of `agent_reports` (migration 0025) per report, holding the record and its digest, the sections as shown (equations and values as printed then), the writer, the model, why a model's words were set aside, the Report agent's version and, inside a request, its trace. A report whose words show a number the record does not hold is never kept, whoever wrote it.
- **Routes**: `POST /v1/projects/{id}/reports` (with `ask`, optional), `GET .../reports` and `GET .../reports/{rid}`, the project owner's only, 404 unless the orchestrator's switch is on. The one tool list gains `report.write_report` and `report.read_report`, the Report agent's tools.

## As built (2026-12-08)

- `api/src/anisotropy_api/report.py` (record, theory, view, schema, checks, template, write, shown); `api/specialists/report/specialist.md` and `bank.json`; `specialists.AGENT_CALLS` (an agent may hold words for a call of its own, `## write`); `tool_groups/report.py`; the routes in `main.py`; `AgentReportRow` and `alembic/versions/0025_agent_reports.py`; `write_report` among the billed features.
- The number pattern of the checks is the report's own (`report.WRITTEN`), which reads a number before a full stop and the second number of a range.
- Question bank `tests/assistant-questions/report.json` (7 questions, waiting until a page asks for a report), graded by `scripts/report_bank.py`, held to the checks with no model by `api/tests/test_report_bank.py`, asked of the real model by `scripts/assistant-live.py --features report`.
- Not yet: the report as the orchestrator's last stage (slice 4b), coupon and plate records (4c), the page and its PDF (4d).
- After the bank's first real-model run (2026-12-08, run 48026729865: 1 of 7 held, 3 weak, 3 failed, every first report refused): the model quoted the verdict inside a sentence of its own (The analysis states: “Passes the 34 cases run.”) and the check refused the whole sentence though its reason said a sentence may quote it. A span in quotation marks of at least three words that is word for word in the verdict or a limit now counts as a quote (`report.unquoted`); a lone verdict word in quotation marks does not. Each design rule not met is a limit once, naming the layups it is not met by and how often (the writer had said the spar caps lacked 0° plies, where they lack 90°); the strength ratio's label says the margin is it over the ultimate factor, less one.

## Why (evidence)

- `api/tests/test_report.py`: the template's report and a careful one pass the checks on the example wing with and without its check; an invented number, a difference of two facts, an equation, a file name, a program, "our engine", "passes", "holds up", "safe" and an empty paragraph are each refused by name; the verdict quoted exactly passes and reworded fails; a report refused twice gives way to the template's with the reasons; the routes write, keep, list and read reports, read the latest check of the same wing only, and refuse another's project and a plate. Run: `cd api && TEST_DATABASE_URL=... uv run pytest -q tests/test_report.py tests/test_report_bank.py`.
- The bank's first real-model run (48026729865, $0.42): 1 of 7 held, 3 weak, 3 failed, every first report refused by the quote rule above. The fix is UNVERIFIED until the bank's next run.

## Consequences

- Every report can be traced to the record it was written from (digest) and the Report agent's version; a report reads the same later.
- The model can never put a wrong number in a table or an equation on the page; its words are held to the record's numbers and to the voice rules.
- A coupon's and a plate's record need their own builders (4c); a part's later.
- The checks refuse some honest sentences ("the load path passes through the spar"); the second call carries the reason.

## How we will know it was wrong

- The bank's real-model run sets aside more than one report in seven, or the judge finds the words weak on most questions: the checks are too strict or the record too thin.
- An engineer edits most of a report's words before sending it: the words do not serve the customer, and the record or the instructions must change.

## Amendment 1, 2026-12-08 (the report as a request's last stage)

**Context.** The workspace proposal the founder accepted makes the report the last stage of a request (ADR-0191). The orchestrator offers a read-only agent's stage through `orchestrator.READS`, and a read runs at once with no approval; until now no read called the model.

**Options.** (a) Code adds a Report stage after every request that runs the model: every such request would pay for a report nobody asked for. (b) The orchestrator lists the Report agent only when the sentence asks for a report, always as the last stage and alone (chosen). (c) No stage: the report only from the page's Report row; a sentence such as "add two plies, check it and write the report" would then need two acts.

**Decision.** (b). `READS["wing"]["report"] = "report.write_report"`; `orchestrator.LAST` makes the check refuse a list whose Report stage is not the last; the orchestrator's words say when to list it. The stage runs the reports route as its own run of the stage, with the stage's quotes as what the engineer asked of the report; the report's row names the request and the stage. A read that calls the model (`orchestrator.CALLS_MODEL`) is capped by the request's calls and cost before it runs, as a plan is. The stage keeps which report, who wrote it and the verdict, never its words; the stage card says "The report is written." with the verdict's first sentence. Three questions join the orchestrator's bank.

**Evidence.** `api/tests/test_report.py` (the report stage last and alone; a request whose one stage is the report ends done, the report a run of the stage under the request's trace; past the cost cap nothing is written), `api/tests/test_orchestrator_bank.py` (the three questions' plainest lists pass the checks), `tests/agent-requests.test.ts`. The real model has not listed a Report stage yet: UNVERIFIED until the orchestrator bank's run.

