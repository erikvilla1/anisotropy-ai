# ADR-0178: A search's sections are ranked by words and meaning together, by a small open model in our own API, only where the scored questions find the right section first as often and lose none of the first three

- Status: Proposed
- Date: 2026-12-04
- Decided by: Founder, 2026-12-04 ("ok lets do it", on finding the shelf's sections by meaning as well as words, with a small open model in our own API) | Drafted by: Claude Code
- Related: [ADR-0102](ADR-0102-a-question-of-why-about-a-result-is-answered-in-words-from-the-results-fact-sheet-and-the-matching-sections-of-our-own-theory-pages-named-under-the-answer.md) (the search, amendment 8), [ADR-0127](ADR-0127-the-wings-references-are-three-pages-in-our-own-words-design-rules-test-methods-and-allowables-searched-by-subject-with-the-wings-theory-each-section-with-the-other-words-it-is-asked-by.md) (the reference pages and their other words; the part's shelf, amendment 1), [ADR-0136](ADR-0136-a-repairs-chat-reads-one-change-into-the-engines-form-and-previews-it-on-a-copy-and-a-sweep-names-the-smallest-repair-whose-adhesive-stays-elastic-at-a-load-with-that-pick-solved-as-a-slice.md), [ADR-0056](ADR-0056-the-hosted-tier-runs-on-cloudflare-with-one-solver-image-r2-access-and-neon-postgres-invite-only.md) (the image, amendment 12), [ADR-0107](ADR-0107-an-mcp-client-reaches-anisotropy-through-a-local-server-over-stdio-that-calls-the-api-it-solves-a-preview-and-starts-no-full-run-and-the-clients-model-writes-the-words.md), [ADR-0003](ADR-0003-reject-invalid-input.md); `api/src/anisotropy_api/meaning.py`, `api/src/anisotropy_api/theory.py` (`fused`, `MEANING_SUBJECTS`), `api/embedding-model.json`, `scripts/fetch-embedding-model.py`, `api/tests/reference_questions.py`, `api/tests/fixtures/theory-reference-questions.json`, `api/tests/fixtures/part-reference-questions.json` (slice 7a), `Dockerfile`, `.github/workflows/tests.yml`
- Area: api, assistant, hosting

## Context

- The API finds sections of our own pages for a question by the words they share (BM25, ADR-0102), within a subject: a coupon's search holds 59 sections, the wing's 44 (its theory and the three reference pages, ADR-0127), the repair's 36 (its theory and "Bonded repairs", ADR-0136), the part's 72 (its theory, "Thin-walled parts" and the references it shares, ADR-0127 amendment 1). A question worded with none of a section's words misses it; ADR-0102 option 5 and ADR-0127 option 3 kept a search by meaning for when that happens.
- The founder asked on 2026-12-03 "so should we do embedding? what would be needed". The answer: words and meaning together, a small open model inside our API (free, customer questions never leave our servers), one search call ranking by both, kept only if a scored question set finds the right section first more often. He answered "ok lets do it". The plan of 2026-11-16 had named pgvector on Neon and one embedding account; he was told on 2026-12-03 that a model in our own process needs no account.
- Tests pin which section more than 70 questions find, by subject (`api/tests/test_theory.py`, the question banks through `api/tests/test_assistant_questions.py`); a section never supplies a number.
- The API runs in one image on Cloudflare Containers, `standard-3` (`wrangler.jsonc`), and `docker/check-image.py` runs a job in it with the network off (ADR-0056).

## Options considered

How a search ranks:

1. **Words alone** (as before). Exact and testable; misses a question in other words.
2. **Meaning alone.** On our questions every model measured finds the right section first less often than the words do (for example 31 of 47 against 38 in the wing's search, `potion-retrieval-32M`).
3. **Words and meaning fused, as equals**: the sections the words find, ranked again by reciprocal rank fusion, `1 / (60 + words rank) + 1 / (60 + meaning rank)`.
4. **Words and meaning fused, the words weighted twice** (chosen): `2 / (60 + words rank) + 1 / (60 + meaning rank)`. Like 3, a section that shares no word with the question is never added, so a question of no shared word still finds nothing.
5. **The words' first kept when it is clearly ahead**: as 3, except that the words' first stays first when its score is at least 1.5 times the second's.
6. **A provider's embedding API.** An account, a charge per use, and every customer question sent out. Rejected.
7. **pgvector in Postgres.** Stored vectors to rebuild when a page changes, for 162 sections that fit in memory. Rejected now; reconsidered for customers' own documents.
8. **A hosted vector database.** Another vendor and account, questions sent out. Rejected.

The weights of 4 and the ratio of 5 were fixed before they were scored, so they are not fitted to the questions. Options 3 to 5 were each used in a search only where the rule below holds.

Which model and runtime, as equals (option 3), measured on the scored questions before slice 7a's part questions were joined: found first / among the first three, against words alone coupon 28/38 of 47, wing 38/46 of 47, repair 54/57 of 60; one process per model on this container (4 cores), one thread:

| Model (licence, revision) | Runtime and new packages | Weights | Section text | Coupon | Wing | Repair | Load; all 162 sections; a question | Memory after load and the sections |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `BAAI/bge-small-en-v1.5` (MIT, `5c38ec7c`) | onnxruntime 1.32 and tokenizers 0.23: onnxruntime, flatbuffers, protobuf, tokenizers, huggingface-hub and its 7 (about 95 MB installed) | 133 MB | title, other words and text | 26/37 | 40/47 | 53/56 | 0.5 s; 31 s; 9 ms | +273 MB |
| the same | the same | | title and other words | 28/37 | 37/44 | 50/52 | 0.4 s; 2.4 s; 7 ms | +221 MB |
| its int8 export `Qdrant/bge-small-en-v1.5-onnx-Q` (MIT, `aa8f8b06`) | the same | 66 MB | title, other words and text | 26/37 | 40/47 | 53/56 | 0.3 s; 41 s; 12 ms | +223 MB |
| the same through fastembed 0.8.1 | fastembed and the above, with loguru, mmh3, pillow, py-rust-stemmers, requests | 66 MB | title, other words and text | 26/37 | 40/47 | 53/56 | 2.4 s; 75 s; 9 ms | 3.3 GB peak (a padded batch) |
| `sentence-transformers/all-MiniLM-L6-v2` (Apache-2.0, `1110a243`) | onnxruntime and tokenizers | 90 MB | title, other words and text | 26/33 | 33/42 | 41/49 | 0.3 s; 19 s; 37 ms | +209 MB |
| the same | | | title and other words | 28/40 | 33/40 | 36/42 | | |
| `minishlab/potion-base-8M` (MIT, `bf8b0566`) | static: model2vec 0.11 measured; numpy alone as built | 30 MB | title and other words | 32/38 | 36/45 | 52/55 | 0.3 s; 0.1 s; 0.05 ms | +94 MB |
| `minishlab/potion-base-32M` (MIT, `1e5a03f8`) | static | 129 MB | title and other words | 34/40 | 40/46 | 54/56 | 0.5 s; 0.3 s; 0.05 ms | +219 MB with model2vec; +14 MB, then up to +102 MB of the mapped file, as built |
| the same | | | title, other words and text | 30/34 | 33/44 | 50/53 | | |
| `minishlab/potion-retrieval-32M` (MIT, `6fc8051f`) | static | 129 MB | title and other words | 26/40 | 39/47 | 53/56 | as `potion-base-32M` | as `potion-base-32M` |
| the same | | | title, other words and text | 26/34 | 34/43 | 51/53 | | |

The static models through `meaning.py` (as built), each fusion, on the final set of 176 questions (slice 7a's 17 part questions joined; words alone: part 13/22, coupon 28/38, wing 38/46, repair 54/57), with what the rule says of each search:

| Model | Fusion | Part (22) | Coupon (47) | Wing (47) | Repair (60) |
| --- | --- | --- | --- | --- | --- |
| `potion-base-8M` | as equals | 15/21: fails, one leaves the three | 32/38: fails, 4 leave | 36/45: fails | 52/55: fails |
| `potion-base-8M` | words twice | 15/21: fails, one leaves the three | 33/41: fails, 1 leaves | 40/46: holds | 54/57: shares hold; the pinned peel question changes |
| **`potion-base-32M`** | **words twice** | **15/22: holds** | **35/40: fails, 2 leave** | **40/46: holds** | **54/57: shares hold; the pinned peel question changes** |
| `potion-base-32M` | as equals | 15/22: holds | 34/40: fails, 2 leave | 40/46 by its shares, but the pinned "what allowables are you using for the spar caps?" finds "Spar caps and webs" first | 54/56: fails |
| `potion-retrieval-32M` | as equals | 13/22: holds, no gain | 26/40: fails, 3 leave | 39/47: holds | 53/56: fails, the pinned peel question leaves the three |
| `potion-retrieval-32M` | words twice | 14/22: holds | 31/40: fails, 2 leave | 39/46: holds | 53/57: fails |

- The words' first kept when clearly ahead (option 5), scored on the set before the part's questions: no model found more first with it than with the words weighted twice in any search (`potion-retrieval-32M`: wing 38/47, as the words; `potion-base-32M`: wing 40/46 with the pinned allowables question changed); not taken further.
- `bge-small-en-v1.5` with the words weighted twice: wing 40/47, with the pinned allowables question changed; coupon and repair fail. `all-MiniLM-L6-v2` fails in every search with either fusion. Both would also add the ten packages above.
- The pinned allowables question: "Spar caps and webs" is not the better answer to a question of which allowables a check uses ("Which strengths a wing used" is), so a variant that moves it is not used in the wing's search.
- The pinned peel question, "why is the peel stress read as a mean over a square of adhesive?": weighted, it finds "Peel stress" of "Bonded repairs" first instead of "11.2 What is read back" of the finite element theory. Both say why; the theory's gives the mean through the bondline it is read as and the corner's values on finer meshes, and `test_theory.py` pins it with "a question the theory answers better still finds the theory". The new section is not clearly the better answer, so by the rule the repair's search stays words alone.

## Decision

- **The model**: `minishlab/potion-base-32M` at revision `1e5a03f8eeb2c98b928fbbd846f22f816360919f`, MIT on its model card, a static model distilled from `BAAI/bge-base-en-v1.5` (MIT). Its three files are pinned by SHA-256 in `api/embedding-model.json`: `model.safetensors` (129 210 456 bytes, a 63 091 by 512 float32 table), `tokenizer.json` and the card `README.md`, which carries the licence with the weights. Under it, with the words weighted twice, two searches pass the rule, the most of any model and fusion, and each finds two more questions' sections first; it needs no package the API does not have; a question costs about 0.05 ms of it. `potion-base-8M` (30 MB) passes in the wing's search alone.
- **The fusion** (option 4): `theory.fused`, `WORDS_WEIGHT = 2`, `FUSION_K = 60`, both fixed before they were scored. Deterministic: a cosine is ranked at six decimals, ties by id, and the fusion's ties by the words rank.
- **The runtime**: `meaning.py` reads the table from its file (memory-mapped, read-only) and cuts a text as the model's `tokenizer.json` says (BERT's word pieces, lower case, accents dropped), in the standard library: the same ids as the tokenizers library on all 804 texts of the pages and the questions, and vectors within 3e-8 of model2vec's. A text's vector is the mean of its pieces' rows, of length one.
- **A section's meaning** is read from its title and the other words it is asked by (`<!-- also: -->`), in memory on first use and keyed by that text, so it can never be stale; its body stays the words ranking's. Each model was measured with both texts; for the static models the body's many words blurred the mean.
- **Where**: `theory.MEANING_SUBJECTS = {"wing", "references", "part", "part-references", "repair-references"}`, so that a search ranks by meaning when every section it holds is of these: the wing's search (its chat and `search_wing_references`) and the part's (its chat, `about="part"`). A coupon's search and a repair's stay words alone: "repair-references" is in the set for the part's search, which holds that page, and the repair's search also holds "repair".
- **The rule**, per search, on every file `api/tests/fixtures/*-reference-questions.json` (`{"question", "subject", "section"}`, subject as `theory.py` names it): meaning is used only where the share found first is at least the words' and no question leaves the first three, and no section a test pins changes unless the new one is the better answer. `api/tests/test_reference_questions.py` holds the first part for every search that uses meaning; the pinned tests hold the second.
- **Fetched, never downloaded at run time**: `scripts/fetch-embedding-model.py` (standard library) fetches the pinned files by `https://huggingface.co/<repository>/resolve/<revision>/<file>` and keeps each only when its checksum is the pinned one, into `ANISOTROPY_EMBEDDING_DIR` (default `~/.cache/anisotropy/embedding`, outside the repository), a folder per model and revision. The image runs it at build into `/opt/anisotropy/embedding`; CI's api job runs it with a cache keyed by the pin file.
- **Without the model** the search ranks by words alone and the API says so once ("meaning is off, ..."); with `ANISOTROPY_EMBEDDING_REQUIRED=1`, set in the image and in CI's api job, a missing or altered file is an error: the API does not start, and a test that needs the model fails where a laptop skips it. Any other value of the variable is refused (ADR-0003).

## As built (2026-12-04)

- `api/src/anisotropy_api/meaning.py`: `pins`, `folder`, `required`, `read` (checksums, the tokenizer's settings, the table), `words`, `word_pieces`, `Model.pieces`, `Model.vector`, `model` (read once, said once when off), `ranked`, `text_of`.
- `api/src/anisotropy_api/theory.py`: `find` unchanged up to its words ranking, then `fused`; `MEANING_SUBJECTS`, `FUSION_K`, `WORDS_WEIGHT`. The import of `meaning` is skipped when the file is loaded alone by its path, as `mcp-server/tests/conftest.py` loads it, so the MCP server's stand-in ranks by words alone.
- `api/src/anisotropy_api/main.py`: the lifespan reads the model once at start.
- `api/embedding-model.json`, `scripts/fetch-embedding-model.py`, `Dockerfile` (the fetch before the dependencies, so a code change does not fetch again), `.dockerignore` (the script let in), `.github/workflows/tests.yml` (the api job), `.github/workflows/assistant-live.yml` (the real-model check fetches it too, so it asks of the fused ranking), `docker/README.md`.
- `api/tests/fixtures/theory-reference-questions.json`: 159 questions, 64 written for this record as an engineer types them (some sharing few words with their section) and every question another test pins to a section; the pages' other words were not changed for them. Slice 7a's `part-reference-questions.json` adds 17. `api/tests/reference_questions.py` scores every file (`cd api && uv run python tests/reference_questions.py`); `api/tests/test_reference_questions.py`, `api/tests/test_meaning.py`.

## Why (evidence)

- The scored questions with the model as built, `cd api && uv run python tests/reference_questions.py`, 2026-12-04:

| Search | Questions | First, words | First, fused | First three, words | First three, fused | Rule | Ranks by |
| --- | --- | --- | --- | --- | --- | --- | --- |
| part: "Thin-walled parts" and the references | 19 | 10 | 12 | 19 | 19 | | |
| part: its theory | 3 | 3 | 3 | 3 | 3 | | |
| part | 22 | 13 (59 %) | 15 (68 %) | 22 (100 %) | 22 (100 %) | holds | words and meaning |
| coupon | 47 | 28 (60 %) | 35 (74 %) | 38 (81 %) | 40 (85 %) | fails: "What is a mesh convergence study?" and "explain why the coupon holds", asked by the why-answers and sections banks, leave the first three | words |
| wing: its theory | 14 | 10 | 12 | 14 | 14 | | |
| wing: the references | 33 | 28 | 28 | 32 | 32 | | |
| wing | 47 | 38 (81 %) | 40 (85 %) | 46 (98 %) | 46 (98 %) | holds; no pinned section changes | words and meaning |
| repair: its theory | 11 | 5 | 5 | 8 | 8 | | |
| repair: "Bonded repairs" | 49 | 49 | 49 | 49 | 49 | | |
| repair | 60 | 54 (90 %) | 54 (90 %) | 57 (95 %) | 57 (95 %) | shares hold; the pinned peel question changes (above) | words |

- Slice 7a's 17 part questions alone: found first 8 (47 %) by words, 10 (59 %) fused; among the first three 17 by both. Of the two it left out as misses for words, "what does the 10% rule mean for my layup" finds "The 10% rule" third, fourth by words; "how does the layup design pick how many plies a region gets" still misses "16.4 A region's choice", which the words do not find in their first five and the fusion never adds.
- In the wing's search the fusion changes the first section of 5 questions: 3 to the right one ("could the ailerons reverse at high speed", "how is the tip twist measured in the model", "can the layup get thinner towards the tip"), 1 from the right one to another ("how is the torsional stiffness GJ found from the model", not pinned), and one wrong to another wrong ("can I put a 0 right next to a 90"). In the part's, 5: "why is my part drawn as surfaces and not as a solid", "whats the difference between clamped and pinned" and "which side does the pressure push on?" to a section of "Thin-walled parts"; "should my loads be limit or ultimate" from one wrong section to another; "does it account for a tool drop or hail impact" from the page's section to the test method's. The gain is two questions in each search: small, and within what another set of questions could reverse.
- Tests, 2026-12-04, with the model fetched: `cd api && uv run pytest -q tests/test_theory.py tests/test_assistant_questions.py tests/test_wings_api.py tests/test_result_answers.py tests/test_general_answers.py tests/test_meaning.py tests/test_reference_questions.py tests/test_part_reference_scores.py tests/test_part_plan_questions.py`: 187 passed, 1 skipped, every pinned section unchanged. With the folder empty: `tests/test_meaning.py tests/test_reference_questions.py` 8 passed, 5 skipped; `tests/test_theory.py tests/test_assistant_questions.py tests/test_part_reference_scores.py tests/test_wings_api.py` 88 passed, 1 skipped; with the folder empty and `ANISOTROPY_EMBEDDING_REQUIRED=1`, `tests/test_meaning.py tests/test_reference_questions.py` 5 failed and 8 passed, as CI would. `cd mcp-server && uv run pytest -q`: 180 passed.
- The API's own process, `uvicorn` on this container with run records off: 101 MB resident after start without the model, 114 MB with it (the vocabulary); after the first wing search 104 MB without and 204 MB with, the 100 MB more being pages of the mapped table file, which the system may drop and read again. The first wing search over HTTP took 35 ms with the model (the 44 sections' vectors) and 24 ms without; later ones 6 to 7 ms against 7 to 10 ms. In one process: the model read in 151 to 153 ms, checksums included; a fused search 4.2 to 5.7 ms (median) against 3.7 to 4.5 ms by words alone.
- The image, built on this container from a copy of the `Dockerfile` that takes uv from its PyPI wheel and has no Tectonic (their hosts are not reachable here): the fetch layer is 131 MB, the image 2.32 GB unpacked. Run with `--network none`, the API started with `ANISOTROPY_EMBEDDING_REQUIRED=1`, read the model from `/opt/anisotropy/embedding` and ranked the wing's search by both; with `ANISOTROPY_EMBEDDING_DIR` pointed at an empty folder it did not start ("... is not there; fetch it with scripts/fetch-embedding-model.py"). `docker/check-image.py` ran the public coupon's job through to its package (57 of 57 values agree with CalculiX) and stopped at the PDF, as a copy without Tectonic must: the PDF in the image is UNVERIFIED here.
- The licences: MIT on each card's `license` line at the pinned revision (`README.md` fetched with the weights). `potion-base-32M`'s card names the data it was trained on (`minishlab/tokenlearn-c4-en-bge-base-v1.5`, vectors of C4 text), whose own terms were not read (UNVERIFIED).

## Consequences

- The wing's chat, the part's chat and an MCP client's `search_wing_references` may hand a model a different first section than before, for about one question in seven of their scored questions; the coupon's and the repair's are as before.
- The image carries 131 MB more, and the API reads 129 MB at start to check it. No new Python package; numpy is the API's already.
- A new subject, or a new question file, is scored the same way before it ranks by meaning.
- The MCP server's tests rank by words alone, so for a wing question its stand-in may differ from the API's answer.

## How we will know it was wrong

- A pinned or banked wing or part question finds another section first in a real run, or a search's share found first falls below the words' on a larger set: then that search goes back to words alone.
- Engineers' questions to the coupon's or the repair's chat miss their section by words more than rarely, and a better model passes the rule there: then that model, measured the same way.
- The shelf grows past a few thousand sections, or holds customers' own documents: then stored vectors (option 7).
