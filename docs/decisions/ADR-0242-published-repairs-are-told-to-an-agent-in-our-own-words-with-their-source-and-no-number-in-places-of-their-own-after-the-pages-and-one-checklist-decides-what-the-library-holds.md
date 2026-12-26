# ADR-0242: Published repairs are told to an agent in our own words with their source and no number, in places of their own after the pages, and one checklist decides what the library holds

- Status: Proposed
- Date: 2026-12-26
- Decided by: Founder, 2026-12-26 ("lets go with the brief that you have up top", on the brief for the reference library: a checklist, a librarian that works when called, twenty repair examples in our own words with source and page, the site chat's search, a list of what was missed and a free check; his own yes before the examples go live) | Drafted by: Claude Code
- Related: [ADR-0211](ADR-0211-every-agent-searches-one-shelf-our-pages-the-librarys-materials-in-words-and-our-own-worked-examples-ranked-by-words-each-result-with-its-source.md), [ADR-0217](ADR-0217-each-kind-of-bonded-repair-and-joint-is-explained-by-one-reviewed-entry-its-example-read-by-the-engines-own-reader-and-found-by-the-repairs-search-and-the-one-search.md), [ADR-0001](ADR-0001-deterministic-engine.md), `library/worked-repairs/`, `api/src/anisotropy_api/theory.py`, `scripts/check-reference-library.py`, `docs/agents/skills/reference-library/SKILL.md`, `docs/agents/subagents/librarian.md`
- Area: assistant, api, data, docs, process

## Context

Our agents search one shelf (ADR-0211). It says what a repair is and how our own examples were worked, and holds nothing about repairs that others worked out or tested. Twenty such repairs and joints from public reports (NASA, the FAA, a public handbook) had been worked again and checked row by row against the printed pages, and stood in no place an agent could read.

Two risks come with them. An agent that reads a report's strength may say it as the project's. And an example is long and holds many of a question's words, so it can push a page that answers the question out of what a model is shown.

Nothing said in one place how a source is judged before it goes into the library.

## Options considered

1. The examples among the shelf's sections, as the finite element examples are. Built and measured: of 280 older questions, 247 had the right section in the first three; with the examples among them 241 had. Rejected.
2. A search of their own behind a tool of its own. An agent then has to know which of two searches to call, which ADR-0211 did away with. Rejected.
3. A vector database. The shelf is about four hundred sections, and words find most of them (ADR-0178 and ADR-0211 hold the scores). Rejected for now.
4. The examples with their numbers and a warning not to use them. The warning is a sentence a model may miss. Rejected.
5. The one search, the shelf ranked as it was, and up to three examples after it in places of their own, told in words that hold no digit. Chosen.

## Decision

1. **An example is one reviewed file**, `library/worked-repairs/<id>.json`: the case, the method, what came out, what to take from it, the words engineers use, its source (report, title, authors, year, where in it, printed pages, link, terms, and a label when it is no longer in force), its numbers each with its page, and the slips found in the source. All of it is in our own words.
2. **An agent is told the words and the source, never the numbers.** The words hold no digit, held by a test, so there is nothing to copy. The numbers stay in the file for a person. Our own calculation gives a project's (ADR-0001).
3. **Examples have places of their own.** `theory.find_on_shelf` ranks the shelf as before and adds up to three examples after its sections. An example is added only when its score, by the shelf's own word counts, is at least 0.6 of the best section's and it shares two words with the question. So no page can lose its place to one.
4. **One checklist** (the skill `reference-library`) asks of every source, in this order: may we use it, where does it belong, is it correct, can the search find it. What our AI is examined on stays out, with the passages it rests on.
5. **A librarian** (`docs/agents/subagents/librarian.md`) follows the checklist when called. Nothing is added automatically or on a schedule.
6. **A free check** (`scripts/check-reference-library.py`), with no AI call, finds a missing source or page, a number in the words, a thing held twice, a report withdrawn and not said to be, a dead link, and a value that is not our checked copy's. Its offline part runs in the tests.

## Why (evidence)

- Older questions, all 280 of the scored set, before and after: the right section first for 196 and in the first three for 247 on the one shelf, and 231 and 264 in each kind's own search. The four counts are the same. `api/tests/test_worked_repairs.py` holds that the shelf's sections come first and as before.
- Twenty questions by someone who had not seen the search or its settings, scored once after the settings were fixed: the right example is found first for 19 and in the first three for 20. Our own twenty find it first for 20 of 20. Both sets are in `api/tests/fixtures/worked-repair-questions.json`, with a floor of 18 of 20 each.
- "In the first three" means of the examples' own places. In one ranking with every page, 19 of the 20 would be in the first three.
- Every value in the files is its checked copy's: the free check with `--against` prints 0 wrong.
- The check's first run found a real fault: the FAA handbook's page we linked is gone, and a newer edition is in force. The link is now the document's own and the label names the newer edition.
- Of the 280 older questions, 55 also bring an example. An example adds about 1,800 characters to what is read.
- How a real model uses the examples: no evidence yet. The two questions added to `tests/assistant-questions/reference-search.json` ask it, once, when this ships.

## Consequences

An agent can say how others have repaired a like part, and where to read it. It cannot give the report's numbers; it names the page where they stand. A new example needs its source checked, its questions written and the scores run, which is slow on purpose. The library depends on links that others keep.

## How we will know it was wrong

An answer states a published example's number as the project's; an older question loses its page; fewer than 18 of 20 new questions, written the same way for a later batch, find their example; or engineers ask for the examples' numbers so often that a person has to open the files for them.
