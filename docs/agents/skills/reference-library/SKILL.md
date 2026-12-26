---
name: reference-library
description: The checklist for adding, changing or checking anything our agents search in the Anisotropy AI repository, such as a worked repair example, a repair or joint entry, a support or load, a material description or a reference page (ADR-0211, ADR-0242). Load before adding a source to the library, before editing an entry, when a customer's question finds nothing, and before running the library's free check. Asks four questions in order, may we use it, where does it belong, is it correct, can the search find it, and says what never goes in.
version: 0.1.0
---

# The reference library's checklist

## When to use

Before anything is added to what our agents search, before an entry is changed, and when the free check or the missed list names one. Read `project-rules` first. Nothing is added by a program or by an agent unseen: every entry is a file in a pull request that a person merges.

What the library is for: an agent reads an entry to explain a method, a rule or a case, and names its source. It never takes a project's number from an entry. Our own calculation gives every number of a project (ADR-0001).

## The four questions

Ask them in this order. A source that fails one stops there, and the pull request or the note to the founder says which.

### 1. May we use it?

1. Find the source's terms in the source itself or on its publisher's page, not in a summary of it.
2. Tell it in our own words. Copy no passage, table or picture, whatever the terms are.
3. Use these without asking: work of the U.S. Government, reports approved for public release, NASA reports marked for public use, FAA reports with no copyright notice. For any other terms, ask the founder first.
4. Never add these: a customer's document or wording, class material, a textbook's problem or solution, a paper whose publisher keeps the rights, a run in a licensed program, a colleague's unpublished data.
5. Check the source against the private list of what is kept out: the problems our AI is examined on, and the passages they rest on. A passage on it stays out even when its report is public. Name the overlap in your private notes, never in this repository, and do not open the sealed files to check.

### 2. Where does it belong?

| What it is | Where |
| --- | --- |
| A repair or a joint that a public report works out, tests or lays down step by step | `library/worked-repairs/`, one file an example |
| What a kind of repair, joint, damage or check is, and its usual mistake | `library/repairs-joints/` (ADR-0217) |
| What a support or a load means and how a part's setup states it | `library/supports-loads/` (ADR-0216) |
| A published finite element example set up in our form | `library/fe-examples/` (ADR-0211 amendment 1) |
| A rule, a method or a test, told at length | A page in `engine/docs/references/` |
| A material's values | The material library, by the `project-rules` table (ADR-0018). Its description in the search is written from the record |
| An example we made ourselves, with a closed form | `engine/validation/cases/` (ADR-0042) |
| A number a project needs | Nowhere here. It is computed |

If the library already holds the same thing, improve that entry. Two entries that say one thing split the search between them.

### 3. Is it correct?

1. Work from the source's own page, open in front of you, and never from memory or from another entry.
2. Write down the page as the report prints it, and where on it: a section, a table, a figure.
3. Work the example again by a second way where it can be worked. Where the source has a slip, keep its number as printed and say in `slips` what is wrong.
4. Say what the source supports and no more. "Tested once" is not "proven", and "not stated" is a good answer.
5. Say when a source is no longer in force, was withdrawn or was replaced, in its `label`.
6. Give every link and open it. Link the document itself or its record, not a page that lists it, where there is one.
7. For a worked repair example, keep the source's numbers in `values`, each with its unit as printed, its page and whether it is given or a result. The words hold no digit at all: an agent is shown the words alone, so it has no number to copy.

### 4. Can the search find it?

1. The search matches words (ADR-0211). Write the words an engineer would type, in the name and in `words`: the everyday word beside the technical one (glue and adhesive, skin and parent laminate).
2. Write at least two questions for the entry as an engineer would type them, without copying its sentences. Add them to a file of scored questions in `api/tests/fixtures/`.
3. Score the old questions before and after. None may lose its right section from the first three. If one does, the entry is too broad: narrow its words, never the old question.
4. For a batch of ten or more, have someone who has not seen the entries' words write one question for each, and set how the entries are ranked before you see how those questions do. Report both sets apart.

## Procedure: a worked repair example

1. Copy an entry of `library/worked-repairs/` and give it a new `id`, which is its file's name.
2. Fill `name`, `kind` (calculation, tested repair or procedure), `means` (the case), `method` (the steps), `came_out`, `lesson` and `words`, with no digit in any of them.
3. Fill `source`: `report`, `title`, `authors`, `year`, `where`, `pages`, `url`, `rights`, and `label` if it is no longer in force.
4. Fill `values`, `slips` and `checked`.
5. Add its questions to `api/tests/fixtures/worked-repair-questions.json`.
6. Run the checks below, then add a CHANGELOG line and open the pull request. New examples go live only with the founder's yes.

## The free check

It calls no AI. It reads what an agent is handed and reports what is missing, twice there, withdrawn, gone or no longer our checked copy's. It changes nothing.

```sh
uv run --project api python scripts/check-reference-library.py
uv run --project api python scripts/check-reference-library.py --links
uv run --project api python scripts/check-reference-library.py --against <the private folder of checked copies>
```

The first is part of the tests, so a wrong entry cannot merge. Run the other two by hand each month and before a batch. "Not checked" means that a site refused a program or the network did not allow it: open those in a browser before you call one broken.

## The missed list

`uv run --project api python scripts/missed-topics.py` counts the topics of our own test questions whose section a chat would not be shown; `--write` keeps the list in `library/missed-topics.json`. With `--live` and the database's address it counts the site's, by topic alone. Work it from the top, and write your own question for a topic: a customer's words are never on the list or in your notes. A topic that is missed often may need a new entry, or only the everyday words added to one we have.

## Pitfalls

- A page that answers a question must not be pushed down by an example of it. Worked repair examples have places of their own after the pages for that reason (ADR-0242).
- An entry that copies a report's sentence is a rights problem even when the report is public, and a search problem too: nobody types a report's sentence.
- A handbook's number changes from one edition to the next. Name the edition you read.
- Never write in a public file which problems are held back or which passages overlap them.
- A word added so that one known question finds an entry is written for that question alone. Add a word because engineers use it.

## Verification

- `cd api && uv run pytest -q tests/test_worked_repairs.py tests/test_theory.py tests/test_reference_questions.py` passes.
- The free check prints `0 wrong`.
- `cd api && uv run python tests/reference_questions.py` prints a table no lower than the one on `main`.
