# ADR-0242: Published repairs are told to an agent in our own words with their source and no number, in places of their own after the pages, and one checklist decides what the library holds

- Status: Proposed
- Date: 2026-12-26
- Decided by: Founder, 2026-12-26 ("lets go with the brief that you have up top", on the brief for the reference library: a checklist, a librarian that works when called, twenty repair examples in our own words with source and page, the site chat's search, a list of what was missed and a free check; his own yes before the examples go live) | Drafted by: Claude Code
- Related: [ADR-0211](ADR-0211-every-agent-searches-one-shelf-our-pages-the-librarys-materials-in-words-and-our-own-worked-examples-ranked-by-words-each-result-with-its-source.md), [ADR-0217](ADR-0217-each-kind-of-bonded-repair-and-joint-is-explained-by-one-reviewed-entry-its-example-read-by-the-engines-own-reader-and-found-by-the-repairs-search-and-the-one-search.md), [ADR-0001](ADR-0001-deterministic-engine.md), `library/worked-repairs/`, `api/src/anisotropy_api/theory.py`, `api/src/anisotropy_api/missed.py`, `scripts/check-reference-library.py`, `scripts/missed-topics.py`, [ADR-0124](ADR-0124-the-workspace-has-three-sections-fea-cad-and-laminate-fea-opens-blank-and-the-chat-sets-it-up-for-the-work-asked-for.md), `docs/agents/skills/reference-library/SKILL.md`, `docs/agents/subagents/librarian.md`
- Area: assistant, api, website, data, docs, process
- Index: Published repairs are told to an agent in our own words with their report and page and no number (`library/worked-repairs/`, twenty of them), in up to three places of their own after the one search's sections so no page loses its place; the skill `reference-library` is the checklist for what the library holds, the role `librarian` follows it when called, and `scripts/check-reference-library.py` finds old or wrong entries with no AI call (proposed)

## Context

Our agents search one shelf (ADR-0211). It says what a repair is and how our own examples were worked, and holds nothing about repairs that others worked out or tested. Twenty such repairs and joints from public reports (NASA, the FAA, a public handbook) had been worked again and checked row by row against the printed pages, and stood in no place an agent could read.

Two risks come with them. An agent that reads a report's strength may say it as the project's. And an example is long and holds many of a question's words, so it can push a page that answers the question out of what a model is shown.

The site's own chat did not search the shelf at all. A question in words (ADR-0124) was answered from the pages of no one subject, so it could find no material, no worked example and no page of a wing, a repair or a part.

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

7. **The site's chat searches the whole library.** A question in words is shown what its pages found, all of it and first; then up to two sections of the shelf that match it better than those; then the published repairs (`theory.find_for_chat`). The guard stays as it was: an answer with any number that is not in the question is set aside. A material's or an airfoil's name is read past, because the figures of a name are no value. So are two conditions, each only with its unit and as its section prints it: the temperature a material shown was tested at, which is what a dataset is chosen by, and what a shown airfoil's name says of its shape. So are the year and the document number that name a source shown ("NCAMP 2019", "CR-159056"), read from its source line and never from its text. An answer that rests on a published repair names its report and printed page and links the report. The repair page's own search shows them too. A question about a result is still answered from the result and the theory pages alone.
8. **A material is found by its whole name.** A name's figures were no words to the search, so one adhesive of a maker's numbers was any other.
9. **The missed list holds topics alone.** When the library covers nothing for a question, its record keeps one topic of a fixed list (`missed.py`). `scripts/missed-topics.py` counts topics, and reads nothing else. The list starts with our own test questions (`library/missed-topics.json`).

## Why (evidence)

- Older questions, all 280 of the scored set, before and after: the right section first for 196 and in the first three for 247 on the one shelf, and 231 and 264 in each kind's own search. The four counts are the same. `api/tests/test_worked_repairs.py` holds that the shelf's sections come first and as before.
- Twenty questions by someone who had not seen the search or its settings, scored once after the settings were fixed: the right example is found first for 19 and in the first three for 20. Our own twenty find it first for 20 of 20. Both sets are in `api/tests/fixtures/worked-repair-questions.json`, with a floor of 18 of 20 each.
- "In the first three" means of the examples' own places. In one ranking with every page, 19 of the 20 would be in the first three.
- Every value in the files is its checked copy's: the free check with `--against` prints 0 wrong.
- The check's first run found a real fault: the FAA handbook's page we linked is gone, and a newer edition is in force. The link is now the document's own and the label names the newer edition.
- What the chat is shown holds the right section for 239 of the 280 older questions, where its pages alone held it for 47. It never loses one that its pages found, held by a test. Many of the 280 are asked on a page with a search of its own, so 47 is the start chat's score and not the whole site's.
- Asked for by its whole name in two wordings, 31 of the library's questions of that kind did not find their material first; now 3 do not, and those find it second. No older question moved down, and one moved up.
- The missed list from our own questions: 41 of 320, most often loads and supports, adhesives, laminate theory and the mesh.
- Of the 280 older questions, 55 also bring an example. An example adds about 1,800 characters to what is read.
- How a real model uses the examples: the three questions added to `tests/assistant-questions/reference-search.json` were each answered with the right example, its report and pages, and no number of it. The same check found that an answer said the library does not state a test temperature it does state, because the temperature was left out of the material's text, and that two sound answers were set aside for a name's figures ("5052", "3501-6"). Both causes are mended in the rule above. Asked again after that, four of the five changed answers were right, and one was still set aside, for the year of its source ("2019"); the rule now reads past it.

## Consequences

An agent can say how others have repaired a like part, and where to read it. It cannot give the report's numbers; it names the page where they stand. A new example needs its source checked, its questions written and the scores run, which is slow on purpose. A question in the chat hands the model more to read: five sections on average before the published repairs, where it was between three and four. The library depends on links that others keep.

## How we will know it was wrong

An answer states a published example's number as the project's; an older question loses its page; fewer than 18 of 20 new questions, written the same way for a later batch, find their example; or engineers ask for the examples' numbers so often that a person has to open the files for them.
