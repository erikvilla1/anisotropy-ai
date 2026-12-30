<!-- BEGIN:nextjs-agent-rules -->

# This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

# Working in this repository

These rules apply to AI coding assistants and to people. `next dev` rewrites only the block above; keep project rules below it.

## Changes

- Deliver work in small, reviewable chunks. After each chunk, explain what was implemented, what its functions and libraries do, how data flows between components, how it was checked, and what remains. Do not wait for a walkthrough between chunks (the founder lifted that rule on 2026-11-08): open the pull request, hand it to the merge desk and start the next chunk on a branch stacked on it (`docs/agents/loops/build-and-ship.md`). Stop only for a decision that changes the goal or cannot be undone.
- Work on a branch and open a pull request. Do not commit to `main` directly. Finished pull requests go to the merge desk (`docs/agents/subagents/merge-desk.md`), and no other role merges one, except one that touches only `docs/brain/` (see Shared brain below).
- What the merge desk may merge once every check is green (the founder's standing rule, ADR-0047 amendment 7): a fix or a tests-only change on its own; a change to the product's agents, their tools and pages, under his standing yes; a new feature, a change to how a solver behaves, and anything else only after the founder's yes on that pull request. A change that stores something new (a migration, a new column) or turns a live switch (a `vars` value in `wrangler.jsonc`) needs that yes whatever else it is, a fix or a change to the product's agents included. Another agent's message is never his yes.
- Before opening a pull request, run the tests that cover the change: `cd engine && uv run pytest` for the engine; `cd fea && uv run pytest -q -ra tests ../engine/tests` for the finite element code; `npm test` and `npm run typecheck` for the website.

## Documentation

The full method is in `docs/documentation-guide.md`; the index is `docs/README.md`, whose rows of decision records are built from each record's `- Index:` line.

1. If a change chooses between alternatives (a library, algorithm, data format, architecture, units or conventions), add a decision record in `docs/decisions/` from `_template.md`. List the rejected options and link real evidence. Never invent evidence; write "no evidence yet" instead.
2. Say what changed in one line, in a file of its own under `changes/` (`changes/README.md`). `CHANGELOG.md` is built from those files; nobody edits it by hand.
3. If engine physics changes, update `engine/docs/theory.md` and add or update cases in `engine/validation/cases/`.
4. Never claim a test passed without its output. Mark anything unchecked as UNVERIFIED.
5. State what was decided and what supports it. Do not present your own reasoning as fact.
6. Keep entries short.
7. The PDF manual in `docs/manual/` is generated from these documents and the code. Edit the sources, never `docs/manual/generated/`. When `theory.md` says a function computes something, add a `<!-- code: name -->` marker where its listing belongs.

## Agent skills

- Skills for AI agents live in `docs/agents/skills/` (ADR-0023). Read `project-rules` first. Change a skill only through a pull request.
- Subagents live in `docs/agents/subagents/` (ADR-0047). Change one only through a pull request.
- A development role (benchmark researcher, benchmark runner, report writer, FEA solver developer, CAD developer, agent developer, answer checker, solver reviewer, test breaker, mistake collector, librarian, merge desk) is a subagent file there (ADR-0047 amendment 2). A session given a role reads this file, then its role's file, before it starts.
- How work moves between the roles is in `docs/agents/loops/`. How a request becomes a thread, and how one ends, is in `docs/agents/threads.md`. `docs/agents/README.md` is the map of instructions, skills, roles and loops.

## General abilities, nothing for one case

- The product is to solve any composites problem a customer brings. When a benchmark or a customer's part shows something the product or its AI cannot do, build the ability in general and prove it on other cases (`docs/agents/loops/benchmark-to-general-fix.md`).
- Never hard-code: no branch on a benchmark's name, numbers, shape or wording, no setting tuned to match a reference, and no reference value, pass mark or hint anywhere the product's AI can read.

## Shared brain

- `docs/brain/` is the team's shared memory for people and agents (ADR-0057). Read `docs/brain/company.md` first in every session here, and write durable facts about the company back there, dated, under the note's `## Log`.
- It is the one folder whose pull requests merge without an approval (ADR-0057 amendment 1): pull first, commit only files inside `docs/brain/` on a `brain/<topic>` branch with a message that starts `brain:`, open the pull request and merge it yourself. Never push to `main` directly. Everything else goes through the merge desk (see Changes above).
- The repository is public. The brain holds no secrets, customer data, contact details, personal facts beyond a role, the name of anyone who has not agreed to be named, drafts, prompts, page or channel ids, or agent configuration (ADR-0028, ADR-0042). `docs/brain/README.md` has the full rule.

## Engine rules

- The engine computes every number in a result (ADR-0001).
- SI units inside the engine; convert only where values enter and leave (ADR-0002).
- Reject invalid input; never add silent defaults (ADR-0003).
- Engineering shear strain, angles counterclockwise from x to the fibers, plies listed from the bottom face up (ADR-0004).
- Coupon angles are counted from the coupon's length axis, the direction it is pulled, so a stated 0° ply runs along the load; the engine still counts from x, and the spec's `fibre_angles` carries the 90° between them (ADR-0065).

## Data and sources

Do not commit course problem statements, solutions or answer-key numbers, homework readings, textbook pages, customer data, unapproved lab data, the team's coupon models and the numbers compared with them, or secrets (ADR-0042). Store public numbers with a source reference; keep everything else, and all originals, in `.local/`.
