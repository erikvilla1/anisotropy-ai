# ADR-0047: A read-only subagent peer-reviews each generated document before it is sent, defined in the docs vault beside the skills

- Status: Accepted; the development roles are subagent files too, with the loops between them beside them, since amendment 2; the developer roles carry the rule that an engineer asks and is told, since amendment 3; three roles look for what is wrong, and a change that can move a number is reviewed before it merges, since amendment 4; a thread is told to hand over at 400,000 tokens, since amendment 6; the founder's merge rule is in `AGENTS.md`, every role runs at medium effort, how a thread starts and ends is written down, and every loop stops after three fixes that did not mend one fault, since amendment 7
- Date: 2026-10-25
- Decided by: Founder, 2026-10-25 ("ok let's do it", on the plan "a read-only peer-review subagent for the coupon package PDF") and 2026-12-08 ("we should definilty have a good docuemntation structure for the agents, loops, skills, instructions", on amendment 2) and 2026-12-08 ("it needs to solve the question ... in our software it is fast, easy and accurate it just tells you what you want", on amendment 3) and 2026-12-26 ("i like everything", then his go on the brief "Strengthen our development agents", on amendment 4) and 2026-12-27 ("yes", to raising the thread size alert to 400,000, on amendment 6) and 2026-12-30 ("Yes and yes", to a list that asked whether to fix the gaps between the files and how we work, and "Three", to how many failed fixes of one problem before a thread stops and asks, on amendment 7) | Drafted by: Claude Code
- Related: `docs/agents/subagents/document-reviewer.md`, `docs/agents/skills/solver-review/SKILL.md`, `docs/agents/skills/unseen-problems/SKILL.md`, `scripts/solver-review-check.mjs`, `scripts/link-agent-dirs.ps1`, [ADR-0023](ADR-0023-agent-skills-in-the-docs-vault.md), [ADR-0041](ADR-0041-one-document-per-coupon-in-chapters.md), [ADR-0043](ADR-0043-coupon-audit-scored-by-a-fixed-rubric-delivered-as-one-package-folder.md), [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0039](ADR-0039-case-pages-attempt-history-and-one-index.md)
- Area: process
- Index: A read-only subagent, `document-reviewer`, peer-reviews each generated document before it is sent, today the coupon package PDF; defined in `docs/agents/subagents/` and linked into `.claude/agents/` like the skills (accepted; the first trial, four rounds on three packages, and the whole PDF read in one call, amendment 1; the development roles as subagent files with their model and effort, the loops between them in `docs/agents/loops/`, and the rule that nothing is hard-coded for one benchmark, amendment 2; the developer roles' rule that an engineer asks and is told, and when to add a tool, an agent, a skill, a role, a loop or a plugin, amendment 3; the roles that review a solver change, break the product and collect its mistakes, and the review line a solver change carries, amendment 4; small fixes merged up to four together, amendment 5; the thread size alert at 400,000 tokens, amendment 6; the merge rule in `AGENTS.md`, every role at medium effort, the page on threads, and a stop after three failed fixes in every loop, amendment 7)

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

## Amendment 4, 2026-12-26 (three roles that look for what is wrong, and a solver change is reviewed before it merges; asked for by the founder)

**Context.** The founder asked what our development agents lack. Seven roles built, ran, checked wording and merged; none had the job of proving a solver wrong, of asking the product what nobody who built it had asked, or of keeping one list of the mistakes already made. A fault that made repairs with a thin or brittle bond read too strong had been on the live site for a month with every test passing, and was found only by comparing with tests in a laboratory. Its author had tried the solver on the bond it was built with.

**Options.**

1. *Ask each building role to try harder to break its own work.* No new file. An author tries the cases an author thinks of, which is how the fault above stayed hidden. Kept as advice in the skill, not enough alone.
2. *A review bot on every pull request.* It comments on the code of all of them. The faults that matter here are not in the code's form but in the numbers, which have to be computed on inputs the author did not try. Rejected.
3. *A role that reviews solver changes, a role that breaks the product, a role that collects mistakes, and a check that holds a solver change until its review is written down.* Chosen.

**Decision.** Option 3.

- `solver-reviewer` tries to prove one change wrong with made-up cases, by the checklist in `skills/solver-review/`. It fixes nothing.
- `test-breaker` writes sealed problems worked by a route that is not ours, and tries to fool the product, by `skills/unseen-problems/`. It never builds. What a sealed set proves, its size and its pass mark stay with the validation program; the skill does not repeat them, so there is one set of rules.
- `mistake-collector` keeps one private, ranked list, one row for each cause. It keeps the kind of mistake and never a customer's words.
- A pull request that changes a file that computes a result carries one line: `Solver review: clear at <commit>`, or `Solver review: not needed - <reason>`. `scripts/solver-review-check.mjs` reads it in the workflow `Solver review`. It compares the content of the computing files and not the commit alone, so taking `main` in keeps a review valid, and a later change to those files does not. The merge desk starts the review when the pull request arrives, beside the tests.
- Long threads: `scripts/thread-size.py` says when a session is due for a fresh start, and `loops/build-and-ship.md` has a building role run it at each hand-off.
- `docs/agents/README.md`, "Who looks for what is wrong", says which role looks where, so that none does another's work.

**Evidence.**

- The first trial, blind: a reviewer was given the repair solver as it stood before its fix, and told only to review it. In 34 minutes, on made-up parts, it found the fault it was tried on, with the same cause and the size of the error, and further faults nobody had written down. They are kept privately and have gone to their owners.
- The first review of a real pull request took 11 minutes and found two faults on the unsafe side, in inputs the change newly answered and its author had not tried. The pull request had merged minutes before, without a review, which is what the check is for. Three lines of the checklist and the bound on time come from these two reviews.
- The first sealed set: working its answers by another route, and giving the product's own checks right and wrong readings of ordinary messages, found faults in one sitting, with no paid model, that no test had held. The worst came from right readings, so the skill now starts there. The faults and counts are private.
- The first list of mistakes brought the findings, the scores and the live site's robot to one place and found a fix that had been written and approved and never merged. The list and its counts are private.
- Of the last 50 merges to `main`, 22 touched a file that computes. That is about how often a review is asked for, some of them answered with "not needed".
- `npx tsx --test tests/solver-review.test.ts tests/agent-files.test.ts tests/thread-size.test.ts`: 13 passed (2026-12-26).

**What we do not know.** The checklist was written by a session that knew the thin-bond fault, from older faults and general practice; so the first trial is not a fair measure of how often a fault is found. The other faults of both reviews were known to nobody here. How often a review blocks a change wrongly: no evidence yet.

**How we will know it was wrong.** A solver fault that a made-up case at the end of an input's range would have shown reaches the live site after a review said "clear". Reviews hold changes for longer than the tests take, week after week, and find nothing. The line is written as "not needed" for changes that did move a number. Or a mistake marked as held comes back.

## Amendment 5, 2026-12-26 (small fixes go to `main` up to four together; confirmed by the founder)

**Context.** Each merge to `main` starts a full run of the tests and a deploy, and a merge during a run leaves the one before it undeployed, since only the newest commit goes out. Of the 80 pull requests merged from 20 to 26 December 2026, 29 were small fixes, tests or words, each its own trip. Grouped where they were ready within three hours of each other they would have been 18 trips.

**Options.** (1) One pull request that holds several fixes: rejected, because a bad one can no longer be taken out alone, and its owner loses sight of it. (2) A branch that joins the waiting fixes, tested before they are merged: rejected, because it adds a full run before the merge to save the one after it. (3) Merged one right after the other, each its own commit, and `main` tested once: chosen. (4) A merge queue: GitHub offers it only for repositories an organisation owns.

**Decision.** The merge desk's rule 11. Up to four fixes that `scripts/small-fixes.mjs` lets go together, and that need no yes of the founder's, are merged in a row when no run on `main` is under way. The founder's words: "Yes, all four steps", 2026-12-26, on the merge line proposal, which listed what may join a group.

**What this gives up.** The fixes of a group are first tested together on `main`, as any two pull requests merged close together already were. A red run stops the deploy of all four until the bad one is reverted. A small fix may wait up to one run of `main`.

**Evidence.** The counts above, from the pull requests of that week. `tests/small-fixes.test.ts` tries what goes alone and what goes together. How much time it saves is not known; the four numbers kept for a month will show it, or not.

**How we will know it was wrong.** Two red runs on `main` in a month from fixes that were green alone, or no shorter time from finished to live.

## Amendment 6, 2026-12-27 (a thread is told to hand over at 400,000 tokens, not 200,000; confirmed by the founder)

**Context.** `scripts/thread-size.py` (amendment 4) told a session to hand over at 200,000 tokens. A new thread holds about 95,000 before its first step, so about 105,000 were left for the work, and building and reviewing threads handed over too often.

**Options.** (1) Keep 200,000: rejected, for the reason above. (2) A limit for each role: rejected, because the hook cannot tell which role a session holds. (3) 400,000 for every session: chosen. It leaves about 305,000 for the work, about three times as much.

**Decision.** The limit is 400,000, and the reminder still comes again for every 50,000 after it. The founder's word: "yes", 2026-12-27, to "Shall I switch those to 400,000?" for building and reviewing. Threads that only merge or close out work are kept short by their briefs.

**What this gives up.** Every step reads the whole thread again, so the steps of a long thread use more of the plan. Threads over 200,000 tokens made up 89% of the usage measured on 2026-12-19.

**Evidence.** The 95,000 was measured on 2026-12-26. That there will be about a third of the handovers is worked out from the room left, not measured.

**How we will know it was wrong.** The plan's usage runs out sooner with no fewer handovers, or long threads act on old states that a fresh one would not have held.

## Amendment 7, 2026-12-30 (the files say what we do: the merge rule, medium effort, threads, a stop after three failed fixes, and this record accepted; asked for by the founder)

**Context.** On 2026-12-29 the files were compared with how we work, for a description of our development. Six places where they disagreed or said nothing are settled here. (1) Seven role files said high effort, and `document-reviewer` said none, though the founder set medium for every role on 2026-12-27. (2) `AGENTS.md` said every pull request needs the founder's approval, while the merge desk has merged fixes and tests under his standing rule since 2026-12-02; and `AGENTS.md` wins where the two disagree. (3) `AGENTS.md` left the librarian out of the roles. (4) This record still said "Proposed", though everything in it is in use. (5) Nothing here said what a thread, the coordinator or a brief is. (6) No loop said how many tries it may take, and only the answer check named a spend limit.

**Options.** For the merge rule: (1) go back to the founder's yes on every pull request: rejected, because he replaced that rule on 2026-12-02 so that building does not wait. (2) Leave it in the merge desk's file alone: rejected, because every other session reads the opposite in `AGENTS.md`. (3) State it in `AGENTS.md`, with the merge desk's file for the detail: chosen. For threads: (1) a loop file: rejected, because a loop is how work passes between roles, and this is how any of them starts and ends. (2) One page beside the map, `docs/agents/threads.md`: chosen. For the tries: three, five, or no number; the founder chose three.

**Decision.** By the founder's "Yes and yes", 2026-12-30, to a list that held "Fix the eight gaps in the architecture document", with the fix for each suggested there.

- Every role's file says `effort: medium`. The models stay as they were.
- `AGENTS.md`, Changes, holds the merge rule. A change that stores something new or turns a live switch needs the founder's yes in every stream, which the private release procedure already said and the merge desk's file did not. `project-rules`, `docs/brain/README.md`, `.github/CODEOWNERS` and `.github/dependabot.yml` point to it. The sentence of [ADR-0057](ADR-0057-a-shared-brain-for-the-teams-agents-lives-in-docs-brain-the-one-folder-written-to-main-without-a-pull-request.md) that every other change needs the founder's approval is replaced by it; the shared brain's own rule stays.
- `docs/agents/threads.md` says how a request becomes a brief and a thread, what the coordinator does, and how a thread ends.
- Each loop stops on a fault that three fixes did not mend, and the founder is told what was tried (his choice, "Three", 2026-12-30). The benchmark loop also names the spend limits it already kept to.
- This record is accepted.

**Evidence.** `tests/agent-files.test.ts` holds each role's effort to the map's table, and now checks the page on threads like the loops. GitHub does not enforce an approval: the API reports `main` as not protected (2026-12-30), so the rule holds only because the sessions follow it.

**What we do not know.** Whether medium effort is enough for the solver roles: no evidence yet. That three is the right number is a judgment, not a measurement.

**How we will know it was wrong.** The solver reviews find more faults in new work than before the change of effort, or a feature reaches `main` without the founder's yes.
