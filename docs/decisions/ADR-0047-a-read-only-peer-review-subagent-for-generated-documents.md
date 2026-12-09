# ADR-0047: A read-only subagent peer-reviews each generated document before it is sent, defined in the docs vault beside the skills

- Status: Proposed; the development roles are subagent files too, with the loops between them beside them, since amendment 2; the developer roles carry the rule that an engineer asks and is told, since amendment 3
- Date: 2026-10-25
- Decided by: Founder, 2026-10-25 ("ok let's do it", on the plan "a read-only peer-review subagent for the coupon package PDF") and 2026-12-08 ("we should definilty have a good docuemntation structure for the agents, loops, skills, instructions", on amendment 2) and 2026-12-08 ("it needs to solve the question ... in our software it is fast, easy and accurate it just tells you what you want", on amendment 3) | Drafted by: Claude Code
- Related: `docs/agents/subagents/document-reviewer.md`, `scripts/link-agent-dirs.ps1`, [ADR-0023](ADR-0023-agent-skills-in-the-docs-vault.md), [ADR-0041](ADR-0041-one-document-per-coupon-in-chapters.md), [ADR-0043](ADR-0043-coupon-audit-scored-by-a-fixed-rubric-delivered-as-one-package-folder.md), [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0039](ADR-0039-case-pages-attempt-history-and-one-index.md)
- Area: process

## Context

- The PDF of a coupon package (ADR-0041, ADR-0043) goes to the team, who build in Abaqus/CAE and do not read our code. The founder asked for a reviewer that reads it the way they will and says what is wrong before it is sent.
- The tests check the document's structure: chapters, labels, the coupon's name, the package's folders (`fea/tests/test_coupon_document.py`). No test reads the text, figures or tables as a reader does: whether a sentence agrees with the table beside it, whether a figure has units, whether an engineer can follow a chapter.
- The session that builds a document would review it with the builder's assumptions, and a whole PDF takes much of that session's context.
- Claude Code runs subagents. A subagent is defined in one Markdown file (name, description, tools, model, skills to preload, then its instructions), starts with an empty context and returns one reply. Claude Code reads them from `.claude/agents/` and loads a new folder there after a restart of the session ([Claude Code subagents](https://code.claude.com/docs/en/sub-agents), read 2026-10-25).

## Options considered

1. **A read-only subagent defined in `docs/agents/subagents/` and linked into `.claude/agents/` by a junction, as the skills are (ADR-0023).** It reads the document fresh, in its own context, with the same checklist every time, and it changes through pull requests and is visible in the vault. It costs a second junction and one restart. Chosen.
2. **A skill run in the main session.** No new folder, but the session that built the document would review it, and the PDF would fill its context.
3. **A subagent in the founder's `~/.claude/agents/`.** No repository change, but it would change outside pull requests and the vault, on one machine only.
4. **Tests only.** Deterministic, and they stay: they check structure. They cannot judge the text or whether a reader can follow it, so the reviewer adds to them rather than replacing them.

## Decision

Option 1.

- `docs/agents/subagents/document-reviewer.md` defines `document-reviewer`: tools Read, Grep and Glob only; model `opus`, so every review runs on the same model; the `project-rules` and `workspace-layout` skills preloaded.
- It reads the whole PDF of a coupon package, its figures and its `README.txt`, and checks seven things: the text against its own tables and figures, claims, conventions, figures and tables, the reader, the package's files, and typesetting. It lists the questions a peer would ask about the engineering apart from the findings.
- It returns at most 20 findings, most serious first. Each has its page and section, a severity (Must fix, Should fix, Minor) and the code in `docs/models/` where the fix goes. The review ends with a readiness: Ready to send, Send after fixes or Not ready. These words differ from the audit's Pass and Fail on purpose; this review is not the audit.
- It never computes a number or checks one against a record (ADR-0001). It never writes a file: the review is its reply, with no per-run notes (ADR-0039). It never proposes editing the generated `.tex` or PDF.
- It runs only when the founder asks; its description does not invite automatic delegation. Its findings are input to the founder's reading, not a gate.
- `scripts/link-agent-dirs.ps1` links `.claude/agents/` to `docs/agents/subagents/` beside the skills; git ignores both junctions.
- Coupon packages come first. The engine manual and the homework documents follow, each when asked.

## Why (evidence)

- The format, read on 2026-10-25 in [Claude Code subagents](https://code.claude.com/docs/en/sub-agents): the fields used here (`name`, `description`, `tools` as a comma-separated string, `model`, `skills` as a YAML list), `.claude/agents/` as the project folder, a restart after the first file in a new folder, and an `@` mention to run a named subagent.
- The link script in a new worktree, 2026-10-25: the first run printed `created  .claude\skills -> docs\agents\skills` and `created  .claude\agents -> docs\agents\subagents`, and the second `ok` for both; `.claude\agents` listed `document-reviewer.md`; `git status` showed neither junction.
- The trial on one local coupon package: UNVERIFIED until the founder runs it. Then the counts of findings by kind, and how many the founder judged real, go here. The coupon's numbers and text stay out of this record (ADR-0042).
- Whether the Read tool in a subagent shows the figures of a PDF: UNVERIFIED until the trial.

## Consequences

- Easier: every package gets a second reading before it goes out, at the cost of one request, and the checklist changes through a pull request like code.
- Harder: each clone and each worktree needs the link script, and a session started before the folder existed sees no subagent until it is restarted. A review costs tokens on the largest model. The findings can be wrong or incomplete, so the founder still reads the package.
- We now depend on Claude Code's subagent format; if it changes, one file changes.

## How we will know it was wrong

- In two reviews running, the founder judges fewer than half of the findings real.
- The team reports a problem in a document that the reviewer read and did not flag.
- The founder stops asking for a review before sending a package.

## Amendment 1, 2026-10-25 (the first trial: four rounds on the three X840 packages; the reviewer reads the whole PDF in one call)

**Context.** The founder asked for the trial on 2026-10-25 ("launch the agents to review the document"), then for every finding to be fixed ("fix it all ... no need for walkthroughs ... no mistakes"). Claude Code ran the reviewer on the three X840 coupon packages, fixed the findings in the generators and the local readings, rebuilt the packages and ran it again, four rounds in all, twelve reviews. The coupons' numbers and text stay out of this record (ADR-0042); the findings are counted here by severity.

**Evidence.**
- Findings per round, the three packages together, Must fix / Should fix / Minor: round 1, 14 / 44 / 38; round 2, 6 / 39 / 41; round 3, 4 / 23 / 39; round 4, 0 / 20 / 33. Readiness was Not ready for all three packages in rounds 1 to 3 and Send after fixes for all three in round 4.
- Real or not: Claude Code checked the nine most serious round-1 findings against the code and the figures, and all nine were real; every Must fix of the later rounds was examined while fixing it, and all were real. Two of them were Claude Code's own: an explanation in a reading it had carried over, and a cover that led with a value without the caveat the chapter gave it. One round-1 finding was partly not real (a sheet named as missing exists). The founder's own count of real findings: no evidence yet.
- Left as they are, for the founder to decide: tables are not numbered or captioned; the physics chapter and Appendix A print code, as ADR-0041 decided; files and code printed as they are keep their decision-record numbers, now explained in one sentence; the library's citation links are search links; the source of two out-of-plane constants, which the library record does not hold, is marked UNVERIFIED; the comparison settings a rubric row names stay with us. A package built from uncommitted code says so on its cover; the packages are to be rebuilt from main after the merge.
- The figures: in all twelve reviews the reviewer saw the figures in the page images that a Read of the whole PDF returns; it also read the PNGs at full size. A Read with a page range failed every time ("pdftoppm is not installed"). Each review took 6.5 to 11.5 minutes and 290 to 370 thousand tokens.

**Decision.** The reviewer reads the whole PDF in one call and uses page ranges only if that fails (`docs/agents/subagents/document-reviewer.md`, procedure step 2). The status stays Proposed until the founder has judged a review's findings.

## Amendment 2, 2026-12-08 (the development roles are subagent files, and the loops between them are written beside them; asked for by the founder)

**Context.** The work in this repository is now done by sessions with standing jobs: benchmarks are researched, run and reported; the solvers, the shapes and the product's own AI are built; the AI's answers are checked; pull requests are merged and shipped. Each job's rules lived in a session's brief and in private notes. The repository held `AGENTS.md`, four skills and one subagent, so a new session learned its role from notes that no pull request had reviewed, and a rule the founder gave one session did not reach the next. The founder asked on 2026-12-08 whether the roles had agent files ("do we have that in place for what we have going on"), and then: "for our structure for development we should definilty have a good docuemntation structure for the agents, loops, skills, instructions especcially for our benchamrks if our benchamrk ageents can't solve it thorugh our anisotropy AI then development code needs to happen to be able to solve the benchmark, shouldn't be hard coded as well rememebr we are creating a dynamic AI system where we are able to solve any cusotmer needs within composites". The product's own agents already have files of their own, in `api/specialists/` (ADR-0185); this amendment is about the agents that develop the product.

**Options.**
1. *Leave the roles in briefs and notes.* No change, but the rules drift between sessions, are not reviewed, and can contradict `AGENTS.md` unseen. Rejected by the founder's words.
2. *One skill per role.* A skill is a procedure loaded for a task; a role is what the session is for its whole life, and a skill cannot be started as the session's agent or carry its model. Rejected.
3. *A section per role in `AGENTS.md`.* Every session would load every role's rules, and the file every agent reads first would grow with each job. Rejected.
4. *One subagent file per role in `docs/agents/subagents/`, in the format this record already chose, and a folder `docs/agents/loops/` for how work moves between roles.* Chosen. The same file serves a session whose brief names it, a session started as the role (`claude --agent <name>`), and a task handed to the role. A loop is its own document because it belongs to no single role: it names the roles that take part, the steps in order, and when it stops.

**Decision.** Option 4.

- Eight roles: `benchmark-researcher`, `benchmark-runner`, `report-writer`, `fea-solver-developer`, `cad-developer`, `agent-developer`, `answer-checker` and `merge-desk`. Each file has the same parts: the job, what to read first (`AGENTS.md` always first), what it owns, its rules, how its work leaves, and what it does not do. `document-reviewer` is unchanged.
- Each role's frontmatter states its `model` and `effort`. Claude Code applies them when it starts the role; a session started another way is set to match by whoever starts it. The values are the founder's: the benchmark runners and the report writer as he chose on 2026-12-04, and the rest from a table put to him on 2026-12-08, which he accepted with one change ("Benchamrk Resarcher have Fable 5.2 medium, eveyrthing else i agree").
- Three loops: `benchmark-to-general-fix`, `build-and-ship` and `answer-check`.
- The founder's rule is written into the benchmark loop, every developer role and `AGENTS.md`: a benchmark the product's AI cannot solve is a development job, the ability is built in general for every customer's part, and nothing is hard-coded. No branch on a benchmark's name, numbers, shape or wording; no setting tuned to a reference; no reference value, pass mark or hint anywhere the product's AI can read.
- The repository is public, so these files hold rules only. A benchmark's source, values, marks, records and reports, the findings list and anything from a run in a licensed program stay in the project's private files and are named by path (ADR-0133, ADR-0042).
- `docs/agents/README.md` becomes the map of instructions, skills, roles and loops. `AGENTS.md` names the roles and the loops, states the rule above, and no longer says to stop for a walkthrough after each chunk, which the founder lifted on 2026-11-08 ("no need for the rule anymore because it takes time, but yes go with what you need to do").

**Evidence.**
- `npx tsx --test tests/agent-files.test.ts`: 6 passed (2026-12-08). It holds every role to the format (name as the file's, a known model and effort, skills that exist, the same headings, `AGENTS.md` read first), the map to the files, every named file and record to one that exists, the public files to no benchmark id, session id or address, and everything the product's AI reads (the API's modules, the agents' files, the MCP server, the question banks) to naming no benchmark. A bank file made to hold a benchmark's id failed the last test and was removed.
- Claude Code 2.1.339, started in the repository with the links in place as `claude --agent merge-desk`, answered that its role is the merge desk and that it reads `AGENTS.md` first, and its debug log reported no invalid agent file. An agent file with an effort outside the list is reported there as invalid, "Valid options: low, medium, high, xhigh, max or an integer".
- Started in the repository with no `CLAUDE.md`, the same version answered a question from `AGENTS.md`. A session started in a folder above the repository does not load it, which is why each role reads it by hand.
- Whether the roles work better from these files than from briefs: no evidence yet.

**How we will know it was wrong.** A session given a role still has to be told its rules in its brief. A role's file and what its sessions do drift apart within a month. A fix written for one benchmark reaches `main` past the roles and the test.

## Amendment 3, 2026-12-08 (the developer roles carry the rule that an engineer asks and is told; the map says when to add what; asked for by the founder)

**Context.** The same day as amendment 2 the founder asked two things of the roles. First, how anyone knows when to add a tool, an agent, a skill, a role, a loop or a plugin, and who decides. Second, on the product: in other analysis programs he has to work the result tools to find where a ply fails, what a criterion's value is or where the largest stress is, and of ours he said "it needs to solve the question ... in our software it is fast, easy and accurate it just tells you what you want". No role's file said that an analysis is unfinished while the engineer still has to search its result.

**Options.**

1. Leave both as things said in a conversation. Rejected: the next session does not have the conversation.
2. Put the rule in `AGENTS.md` for everyone. Rejected for now: it binds the two roles that build what answers, and a rule every session reads but two can act on is noise for the rest.
3. Put the rule in the two developer roles that build what an answer is made of, and the "when to add what" table in the map. Chosen.

**Decision.** Option 3.

- `docs/agents/subagents/agent-developer.md` rule 11, "The engineer asks and is told": a kind of analysis is finished when a question in plain words gets one short answer with the value, the ply, the place on the part and the criterion, and the place marked on the model. It names the questions every kind answers: where it fails first and in which ply; by which criterion and its value there; where the largest stress is and how large; the margin and the load that fails it. A kind that cannot answer one has a gap to build, and its bank holds these questions.
- `docs/agents/subagents/fea-solver-developer.md` rule 12, "A result can be asked of": every result holds those values readable by name, so the product's AI answers from stored values. A result that only a picture shows is not finished.
- `docs/agents/README.md`, "When to add what": one row each for a tool, an agent of the product, a skill, a role, a loop and a plugin, with when, who notices and where it goes. A session proposes the file in a pull request and a person merges it; no agent adds one unseen.

**Evidence.** `npx tsx --test tests/agent-files.test.ts`: 6 pass, 0 fail, with the two rules and the table in place (2026-12-08). No evidence yet that the rule changes what is built: the first work under it, the fixed set of questions for every kind of analysis, started the same day and has reported nothing.

**How we will know it was wrong.** A kind of analysis ships and its bank holds none of the four questions. Or the questions are in the banks and an engineer still opens a result view to find the ply that fails. Then the rule is words without a check, and it becomes a test that every kind's bank holds them.
