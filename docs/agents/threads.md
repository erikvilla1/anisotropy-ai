# Threads: how a request becomes finished work

A thread is one long session of an AI agent with one goal. This page says how a thread starts, who holds it and how it ends. What a thread does inside is in its role (`subagents/<name>.md`) and its loop (`loops/<name>.md`).

## Who takes part

| Who | Part |
| --- | --- |
| The founder | Asks, approves the brief, decides what only he can: a new feature going live, a change of goal, a step that cannot be undone |
| The coordinator | The session the founder talks to. It writes the brief, starts the thread, passes the founder's words on and tells him what came back. It builds nothing itself, and its own words are never his approval |
| The thread | Does the work of one goal, in one role |
| The merge desk | The only way to `main` and the live site (`subagents/merge-desk.md`) |

## From a request to a thread

1. **The brief.** Each request to build or change something is first written as a brief: the goal, what is in and out of scope, how it will be built, the risks, the checks and when it is done, a drawing where the work has a flow, the role with its model and effort, the most that paid tests may cost, and the rules that apply. Its length follows the size of the request. A question or a lookup needs none.
2. **The founder's go.** Nothing starts before it. If he corrects the brief, it is shown again.
3. **One thread, one goal.** The coordinator starts one thread and sends the brief as its first message, with the founder's own words. The brief names the role, and the thread starts at the model and effort of that role's file. Helpers inside a thread only where the brief names them.
4. **Separate work gets a separate thread.** A thread that meets another task reports it to the coordinator and stays on its own.

## While it runs

- The thread reads `AGENTS.md`, then its role, then the loops its role names.
- A building thread opens its pull request, hands it to the merge desk and goes on with the next slice (`loops/build-and-ship.md`).
- A question goes to the founder once, with a recommendation, and work that does not depend on the answer goes on.
- Threads do not remember each other. What must last goes into this repository when it is a rule, a procedure or a decision, and into the project's private notes when it is private.
- A thread that waits is not woken only to ask how it stands: each wake reads the whole thread again.

## How it ends

- **Done.** The goal is met and its pull requests are merged. The thread says so and is closed.
- **Handed over.** `python3 scripts/thread-size.py` says when a thread has grown past 400,000 tokens (ADR-0047 amendment 6). It finishes the step it is in and writes a handoff note: the state, open pull requests, decisions, lessons, the next step. A new thread starts from the note.

## Standing jobs

Some jobs have no end, so there is always one thread that holds them, and it is replaced from a handoff note when it grows long: the merge desk, the solver reviewer and the answer checker. The benchmark researcher's thread is started again when there is benchmark work. The weekly check of our written procedures and the monthly report of what the models cost run on a schedule. Which thread holds a job today changes often, so that list is in the project's private notes.
