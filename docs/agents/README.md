# Agents: instructions, skills, roles and loops

This folder holds what an AI coding agent reads to work in this repository; today that is Claude Code. It is the documentation of how we develop, not of the product. The product's own agents, the ones an engineer talks to in the workspace, are described in `api/specialists/` (ADR-0185) and are built by the role `agent-developer` below.

The `docs/` folder is also the Obsidian vault, so these files can be read and edited in Obsidian (ADR-0023).

## The map

| Kind | Where | What it answers | Read when |
| --- | --- | --- | --- |
| Instructions | `AGENTS.md`, at the root | What every agent and person follows here | First, in every session |
| Skills | `skills/<name>/SKILL.md` | How one kind of task is done | When that task comes up |
| Roles | `subagents/<name>.md` | Who the session is: its job, what it reads first, its rules, how its work leaves, what it does not do | When a session is given that role |
| Loops | `loops/<name>.md` | How work moves from one role to the next, and when it stops | With the role, before the first step |
| Threads | `threads.md` | How a request becomes a thread, who holds which part, and how a thread ends | Before starting a thread, or when one ends |
| Shared brain | `docs/brain/` | What every agent should know about the company (ADR-0057) | First, in every session |

`AGENTS.md` is the authority. A role adds to it for one job and never overrides it; if a role or a skill disagrees with `AGENTS.md`, `AGENTS.md` wins and the disagreement is reported.

## Skills

A skill is a folder with a `SKILL.md` file in the [agentskills.io](https://agentskills.io) format: a short frontmatter with `name` and `description`, then instructions.

| Path | Contents |
| --- | --- |
| `skills/project-rules/` | The repository's rules and where each kind of content goes. Every agent loads it first. |
| `skills/workspace-layout/` | Where the team's and our finite element files go, test by test under each tool, and where course homework and the code that solves it go (ADR-0032). |
| `skills/decision-records/` | How to write and amend a decision record: new record or amendment, numbering, the header lines, the amendment heading, evidence, the Index line and the line in `changes/`. |
| `skills/chat-answer-quality/` | How to judge an answer of the workspace chat to an engineer's question: eleven criteria, the procedure for reviewing questions asked on the live site, how to check the numbers without the engine, and worked examples. |
| `skills/solver-review/` | How to try to prove a solver change wrong: the order of work, the checklist, how to build a case its author did not try, the grades and the form of a finding. |
| `skills/unseen-problems/` | How to write sealed problems worked by a route that is not ours, the traps an engineer's message can hold, how to try one without paying for a model, and how replies are marked. |
| `skills/reference-library/` | The checklist for what our agents search: may we use a source, where does it belong, is it correct, can the search find it, and the free check for old or wrong entries (ADR-0242). |
| `skills/<name>/` | One folder per workflow skill. |

## Roles

A role is one Markdown file in [Claude Code's subagent format](https://code.claude.com/docs/en/sub-agents): a frontmatter with `name`, `description`, `model`, `effort` and the skills it preloads, then its instructions (ADR-0047). Every role file has the same parts: the job, what to read first, what it owns, its rules, how its work leaves, and what it does not do.

| Role | Its job |
| --- | --- |
| `subagents/benchmark-researcher.md` | Keeps the benchmark programme: chooses and freezes each problem, checks each record and report, keeps the findings list, sends each gap to the role that owns it. |
| `subagents/benchmark-runner.md` | Examines the product on one benchmark: gives the problem to the product's own AI as a customer would, runs the controls, writes the run record. The examiner, never the solver. |
| `subagents/report-writer.md` | Writes the private report of a benchmark run from its record. Never computes or judges. |
| `subagents/fea-solver-developer.md` | Builds what computes a result: the engine, our shell kernels, the meshers, the decks, the reading of results, the settle rules. |
| `subagents/cad-developer.md` | Builds how a shape is made, read and changed: templates, STEP files, the part map, typed shape changes, the CAD pages. |
| `subagents/agent-developer.md` | Builds the product's own AI: the orchestrator, the agents and planners, their tools, the MCP server, the question banks. |
| `subagents/answer-checker.md` | Holds the product's AI to its question banks: runs the real-model check a change needs, finds the cause of each failure and fixes it. |
| `subagents/solver-reviewer.md` | Tries to prove a change to a solver wrong before it merges, with made-up cases its author did not try. Fixes nothing. |
| `subagents/test-breaker.md` | Writes sealed problems the product has never seen, worked by a route that is not ours, and tries to fool the product. Never builds. |
| `subagents/mistake-collector.md` | Keeps the one private, ranked list of the ways the product has been wrong, by kind and never by a customer's words, and closes one only when a permanent test holds it. |
| `subagents/librarian.md` | Keeps the library the product's AI searches: decides with the checklist what goes in, keeps every entry true, works the list of topics the search missed. Works when called. |
| `subagents/merge-desk.md` | Merges and ships finished pull requests under the founder's merge rule, and watches the deploy. |
| `subagents/document-reviewer.md` | A read-only peer reviewer for a generated document, today the coupon package PDF. It returns findings by page and section with where each fix goes; it never edits a file or computes a number. |

### Model and effort

Each role's frontmatter states the model and the reasoning effort the founder chose for that job, so one place says which model does which work and a role is started the same way every time.

| Role | `model` | `effort` |
| --- | --- | --- |
| `benchmark-researcher` | `fable` | `medium` |
| `benchmark-runner` | `opus` | `medium` |
| `report-writer` | `sonnet` | `medium` |
| `fea-solver-developer` | `opus` | `medium` |
| `cad-developer` | `opus` | `medium` |
| `agent-developer` | `opus` | `medium` |
| `answer-checker` | `sonnet` | `medium` |
| `solver-reviewer` | `opus` | `medium` |
| `test-breaker` | `opus` | `medium` |
| `mistake-collector` | `opus` | `medium` |
| `librarian` | `opus` | `medium` |
| `merge-desk` | `sonnet` | `medium` |
| `document-reviewer` | `opus` | `medium` |

Claude Code applies both lines when it starts the role (`claude --agent <name>`, or a task handed to it). A session that is started some other way and only reads the file is not switched by it: whoever starts that session sets its model and effort to match the file. `effort` takes `low`, `medium`, `high`, `xhigh` or `max`. The roles do not limit tools, except `document-reviewer`, which is read-only.

### Who looks for what is wrong

Six roles look for mistakes, each in its own place, so that none does another's work.

| Role | Looks at | Before or after it is live |
| --- | --- | --- |
| `solver-reviewer` | The code of one solver change | Before it merges |
| `answer-checker` | The product's AI on its known question banks | Before it merges, once |
| `test-breaker` | The whole product on problems nobody here has seen, and on traps | Before a feature is released, and again when a set is used up |
| `benchmark-runner` | The whole product on one published problem | After, on the live site |
| `document-reviewer` | One generated document | Before it is sent |
| `mistake-collector` | What all of the above, and the live site, have already found | After, once a week |

## Loops

A loop names the roles that take part, the steps in order, when it stops, and the rules that hold throughout.

| Loop | What moves through it |
| --- | --- |
| `loops/benchmark-to-general-fix.md` | A benchmark the product's AI cannot solve becomes a general ability, built for every customer's part, and is examined again. Holds the rule that nothing is hard-coded. |
| `loops/build-and-ship.md` | A slice of work goes from a building role to the merge desk to the live site, and building never waits. |
| `loops/answer-check.md` | A change to what a model is shown is held to the question banks, at the lowest cost that answers the question. |

## Threads

The work is done in threads, one long session for one goal, started by a coordinator from a brief the founder has approved. `threads.md` says how one starts, runs, hands over and ends.

## Many problems are given at once

A role with more than one problem to give the product gives them together, not one after another: `scripts/batch` solves a set at the same time on the site and answers with one list of faults, those with the same cause together ([its README](../../scripts/batch/README.md), ADR-0241). Fix the list in one go, then ask only the misses again. A sealed problem never goes into a set.

## Nothing is written for one case

The product is meant to solve any composites problem a customer brings. So no role writes anything for one benchmark: no branch on its name, numbers, shape or wording, and no reference value, pass mark or hint anywhere the product's AI can read. A benchmark that fails shows an ability that is missing; the ability is built in general and proved on other cases. `loops/benchmark-to-general-fix.md` has the full rule, and `tests/agent-files.test.ts` guards the files the product's AI reads.

## What stays private

This repository is public. These files hold rules only. A benchmark's source, reference values, pass marks, records and reports, the findings list, anything from a run in a licensed program (ADR-0133), and the briefs and notes of a session stay in the project's private files; a role names them by path and never quotes them. No file here holds a secret, customer data, a person's contact details, or a session's or a channel's id (ADR-0028, ADR-0042).

## How the agent finds them

Claude Code scans `.claude/skills/` for skills and `.claude/agents/` for subagents. A setup script points them at `skills/` and `subagents/` here with local links that git ignores: junctions on Windows, symlinks on macOS and Linux. Run the one for your machine once after cloning and in every new worktree.

On Windows:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/link-agent-dirs.ps1
```

On macOS and Linux:

```sh
sh scripts/link-agent-dirs.sh
```

Either way `git status` shows neither link. A session started before a file was added to `.claude/agents/` does not list it; start a new session once.

Claude Code started inside the repository reads `AGENTS.md` without a `CLAUDE.md`. A session started in a folder above the repository does not: it reads `AGENTS.md` by hand, which is why every role's "Read first" begins with it.

## Using a role

There are three ways, and the file is the same for each.

- **A session given the role by its brief.** The brief names the file, for example "your role is `docs/agents/subagents/fea-solver-developer.md`; read it first". The session reads `AGENTS.md`, the role, the loops it names and the skills in its frontmatter, then starts.
- **A whole session as the role.** `claude --agent fea-solver-developer` starts Claude Code with the role's instructions.
- **One task handed to the role.** Name it in a request, for example `@document-reviewer review <package folder>`. It starts with an empty context and its reply comes back in the session.

## Changing a skill, a role or a loop

They change through pull requests, like code. An agent may draft a new or changed one, and a person reviews and merges it. When the founder gives a rule that changes how a role works, the role's file changes in the same piece of work, so the file and the practice do not drift apart.

### When to add what

The work gives the signal. Nothing here is written by an agent unseen: a session proposes the new file in a pull request and a person merges it.

| Add a | When | Who notices | Where it goes |
| --- | --- | --- | --- |
| Tool for the product's AI | The product's AI cannot do something a customer or a benchmark asks | The benchmark runner or the answer checker, through `loops/benchmark-to-general-fix.md` | The one tool list in the API, built by `agent-developer` |
| Agent of the product | A field has its own tools and its own words, and the orchestrator needs to give it a stage | `agent-developer` | `api/specialists/` (ADR-0185) |
| Skill | The same procedure of several steps is explained or done by hand a third time, or a mistake repeats because the procedure was never written | Any session, at the end of a piece of work | `skills/<name>/SKILL.md` |
| Role | A kind of work keeps recurring, has its own rules, and should not share a session with another role (the examiner and the one who fixes, for example) or needs another model or effort | The founder, or whoever starts the sessions | `subagents/<name>.md` and its rows above |
| Loop | Work passes between the same roles in the same order more than once | Whoever sees the hand-offs repeat | `loops/<name>.md` and its row above |
| Plugin | A set of skills and roles must be shared across several repositories or teams | Not needed while there is one repository | Outside this folder |

Add the row to the tables above; `tests/agent-files.test.ts` fails if a file and its row do not match.

## What does not live here

Tooling that is not part of the product, such as the founder's agent that drafts posts about simulations, lives outside this repository and reaches the engine the way any outside client does: HTTP requests to the API with an actor header (ADR-0028). What every agent should know about the company, whichever tool runs it, is the shared brain in `docs/brain/` (ADR-0057).
