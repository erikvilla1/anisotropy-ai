# ADR-0089: Only unnotched tension, under ASTM D3039 or no standard, is offered until its comparison with Abaqus is validated

- Status: Proposed (parts 1 and 2 built); round (a) run and compared, amendment 1; S4 for the tension deck and its CAE build, amendment 2; the team's engineers verify from the package, amendment 3; "verified" against Abaqus, "validated" kept for physical tests, confirmed by the founder; an unsymmetric tension layup waits, amendment 4; a founder's sign-in is offered every test on the hosted tier, amendment 5, confirmed by the founder; the zip is offered only in the development view since [ADR-0091](ADR-0091-the-workspace-speaks-to-the-customer-in-the-products-own-words-mapped-in-the-page-and-guarded-by-a-test.md) amendment 2; a founder's sign-in is offered the import of a model and no longer every test, amendment 6; a founder's sign-in is offered the plate on the model tree, amendment 7 (proposed); the plate on the model tree is offered to everyone and completed by the package, amendment 8 (drafted); open-hole tension is offered to everyone under no standard, picked on the model tree or made by a hole in CAD, amendment 9 (chosen by the founder, drafted)
- Date: 2026-11-11
- Decided by: Founder, 2026-11-11 ("we are going to take a step back and focus on one workflow ... we will need to hide not delete all the other type of tests until we have established the first workflow and have validated so that we scale with the same workflow"; in answer to the plan's questions: the reference coupon is the D3039 IM7/8552 check, hidden "everywhere, with a switch", tension keeps "D3039 + No standard"); 2026-11-16 ("The plate, only you see it live", on the card asking where holding and loading by talking should work first, and "Every hidden test", on the card asking what founder sign-ins see on the live site: amendment 5; 2026-11-17 ("i'd rather have it how it was before" and "no take it off for the founders", on the list of every test a founder's sign-in was shown: amendment 6); 2026-12-02 ("Offer it once the fixes pass", on the card asking when open-hole tension should be offered after the open-hole benchmark, and "Its own test, in the tree and CAD", on the card asking how: amendment 9) | Drafted by: Claude Code
- Related: [ADR-0066](ADR-0066-solver-results-are-compared-as-one-set-of-quantities-in-the-ply-axes-at-stated-places-and-peaks-are-reported-apart.md) (the quantities compared), [ADR-0072](ADR-0072-a-coupons-test-standard-is-a-profile-of-clause-tagged-requirements-the-specimen-is-checked-against-and-a-deviation-is-reported-never-refused.md) (standard profiles), [ADR-0075](ADR-0075-a-plastic-coupon-is-one-isotropic-material-with-no-plies-cut-as-a-dog-bone-the-structured-mesh-follows-and-astm-d638-is-its-profile.md) (D638, the dog-bone), [ADR-0062](ADR-0062-the-chat-becomes-a-workspace-product-a-solver-independent-project-three-columns-one-panel-per-step-the-assistant-beside-it.md) (the workspace), [ADR-0056](ADR-0056-the-hosted-tier-runs-on-cloudflare-with-one-solver-image-r2-access-and-neon-postgres-invite-only.md) (hosted tier); `fea/src/anisotropy_fea/enabled.py`, `lib/enabled-tests.ts`, `api/src/anisotropy_api/settings.py`, `fea/checks/d3039-im7-8552/`
- Area: fea

## Context

On 2026-11-11 the studio offered eight tests (unnotched tension, unnotched compression, open-hole tension, in-plane shear, three- and four-point bending, a plate, and the fibre tow of ASTM D4018) and four standard profiles (D3039, D638, C1869, D4018). None of them had been closed end to end against an Abaqus model with every output compared. The founder asked to step back: one test first, every FEA output (S11, S22, S12, S13, S23, von Mises, Tresca, "all of the FEA analysis") compared with Abaqus until they match, then the same workflow for each next test.

What a test list looked like before this record:

- The page's lists come from `lib/coupon-form-definition.json`, which `fea/tools/export_form_definition.py` writes from `intake.TESTS` and `standards.PROFILES`; about twenty places on the page also name tests (the chat's test buttons, its message reader, the model's offered rows, the reopen lists, the project list).
- There was no switch. A test was offered when it was on the Test row and a standard when it was in `PROFILES` (ADR-0075 kept D638 out of `PROFILES` until it was ready).
- D638 shares the kind `unnotched_tension` with D3039, so hiding by kind alone would still offer the plastic dog-bone.
- The API cannot import the fea package; every fea call is a subprocess that inherits the API's environment.

## Options considered

1. **Delete or move the other tests.** Rejected: the founder said hide, not delete; their code, checks and records are the starting point when each comes back.
2. **Hide them on the page only.** Rejected for the end state: a stored coupon, a server project, an Excel form or a direct API call would still run them. Kept as the first step (part 1), with the server's gate as part 2.
3. **A build-time flag on the site (`NEXT_PUBLIC_*`).** Rejected: the site is a static export, so both states need two builds to test, and a page could be built "all" against an API that refuses.
4. **One list in the fea package, carried to the page by the form's definition, and one switch read by the API and the fea processes, which the page asks for at run time (chosen).**

## Decision

**The list.** `anisotropy_fea.enabled` holds it: the test `unnotched tension`; the standards ASTM D3039 and no standard; the material kind `plies`; no dog-bone. D638, the isotropic material and the dog-bone rows wait with the other tests.

**The switch.** `ANISOTROPY_ALL_TESTS=on` offers every test again, for development. Unset, blank or `off` keeps the list; any other word is refused (ADR-0003). The API reads it at startup; the fea package reads it from the environment its processes inherit. The hosted tier never passes it to its containers, so it always offers tension only.

**The page.** The form's definition carries the list (its `enabled` block), never the switch, so the file is the same however it was made. The page asks `GET /v1/coupon-tests` once (`{"all": bool}`) and offers the list until the API says all: before the answer, without an answer, and without an API. The shared helpers stay as they are; the places that offer a test filter through `lib/enabled-tests.ts`.

**Kept, not offered.** A project or stored coupon of a hidden test stays listed, says "not available yet" and is not sent for a check, a live solve or a run. Every hidden test's code, specs, committed checks and records stay and keep being tested.

**The server's gate (part 2).** The setup check refuses a hidden test, standard, material kind or dog-bone by row, with the switch off; so do the tow calculation, reopening a stored coupon and a run by name. Specs, decks, records and naming read every kind.

**Validated, and what comes back next.** The unnotched tension coupon is validated when, for the D3039 IM7/8552 check, both rounds agree with Abaqus: (a) our generated deck run in Abaqus, compared element by element; (b) the coupon built by hand in Abaqus/CAE with the same seeds. Proposed acceptance: reaction within 1 %; in the gauge zone every compared quantity, every ply and every section point within 1 % (or 2 % of the group's largest for a small component); along the free length within 3 %; at the tab lines reported, not judged (ADR-0066). The founder says when it is validated. Then the next test is enabled and goes through the same steps; which one is the founder's choice.

## As built (2026-11-11, part 1)

- `fea/src/anisotropy_fea/enabled.py`: the list, `all_tests()` (the switch, read per call), `is_test_enabled`, `is_standard_enabled`, `is_material_kind_enabled`, `definition()`; `fea/tools/export_form_definition.py` writes the `enabled` block; `fea/tests/test_enabled.py`.
- API: `ALL_TESTS_VARIABLE` and `Settings.all_tests` in `settings.py`, `GET /v1/coupon-tests` in `main.py`, `CouponTests` in `schemas.py`, `api/tests/test_coupon_tests.py`; `.env.example`.
- Page: `lib/enabled-tests.ts`; `allCouponTests` in `lib/studio-api.ts`; `allTests` in the project context (`useAllTests`); filtered at the Test step and its standards, the standard card, the rail's rows and reopen list, the tow rail, the chat's test buttons, its message reader (a hidden test is answered "not available yet") and the rows offered to the model (`couponOffer(form, all)`), the check's fix-in selects, the project list, and the live solve.
- Tests: `tests/enabled-tests.test.ts`; `tests/worker-routing.test.ts` (the hosted container never gets the switch); a browser scenario of the closed list in `tests/browser/studio.spec.ts`; the nine scenarios of hidden tests turn the switch on in their stand-in API; `tests/browser/workspace.spec.ts` sees the server's open-hole project listed as not available yet.

## As built (2026-11-11, part 2)

- The setup check (`intake.check_form`) refuses, with the switch off, a hidden test on the Test row, a standard other than D3039 on the
  Standard row, one isotropic material on the Material kind row and a dog-bone on its rows, each "... is not available yet: the studio
  offers the unnotched tension coupon, under ASTM D3039 or no standard, until its comparison with Abaqus is validated". Every input passes
  through it (the Excel form, a values file, the studio's check, live solve and warm workers, `run_coupon` on a form or values file), so a
  hidden test is a blocked checklist with the row named, as any other refusal is.
- The paths that never reach the check refuse the same way: the tow calculation (`tow_test.tow_answer`, a blocked checklist),
  reopening a stored coupon (`studio_tool.py values`, which the API answers with a 422 through `coupon_jobs.NotOffered`) and a run by
  name (`run_coupon.refuse_hidden`, before anything is written). `enabled.refuse_hidden_kind` and `enabled.NotOffered` carry the rule.
- The blank Excel form lists the offered tests, standards and material kinds only (`enabled.offered_words`).
- Not gated, on purpose: `load_spec`, `spec_from_values`, the coupon names, `build_model` and `regenerate_decks`, so the committed checks,
  records and stored coupons of every kind keep loading.
- `fea/tests/conftest.py` turns the switch on for every fea test, so the hidden tests stay tested; `fea/tests/test_enabled.py` turns it off
  for the refusals. The studio's fixtures of hidden tests (`studio_tool.py fixtures`) are written with `ANISOTROPY_ALL_TESTS=on`.

## Why (evidence)

- The inventory of 2026-11-11 (the Context above): no switch existed, D638 shares the tension kind, the API runs the fea package as subprocesses (`api/src/anisotropy_api/coupon_jobs.py`, `live.py`).
- The tests of part 1 and their output are in its pull request.

## Consequences

- The studio shows one test. The hidden tests' browser scenarios keep running with the switch on, so their code stays healthy while hidden.
- A change of the switch needs an API restart: its warm workers keep the environment they started with.
- Two places hold the switch's rule (the API's settings and `anisotropy_fea.enabled`), each tested against the same words.

## How we will know it was wrong

- A hidden test reaches a check, a live solve or a run with the switch off (a test of part 2 fails, or a run record names one).
- The founder needs a hidden test before the tension comparison is validated: then the list grows by that test, through this record.

## Amendment 1, 2026-11-11 (round (a): our deck in Abaqus, every output compared)

**Context.** The founder asked for the parts to go on. Before our deck asked Abaqus for more, `fea/tools/abaqus_detect.py` tried one deck per candidate request: every one was accepted, and what Abaqus prints is in `fea/checks/abaqus-conventions.toml` (the section points listed under `*Element Output`; S of a shell layer is S11, S22, S33 = 0, S12, with the transverse shear as TSHR13, TSHR23; the principal stresses ordered with the zero among them; E12 the engineering shear strain; CFAILURE's indices 1/R; Tsai-Wu's f12* 0 when `*Fail Stress` gives none).

**Decision.** The deck of a tension coupon asks for every layer's middle section point in the ODB (`output.abaqus.every_layer`, written by the studio for unnotched tension and set in the D3039 check), so CAE shows every ply and the comparison reads every element. `fea/tools/abaqus_every_output.py` (under Abaqus's Python) writes, per element and layer, S11, S22, S12, Mises, Tresca, the pressure, the three principal stresses and E11, E22, E12 at the centroid with no averaging, and the reactions; `fea/tools/abaqus_compare.py` puts our kernel beside them by zone. The `.dat` reader takes Fortran's short exponent ("1.5633561-189"), which Abaqus printed; `tools/regenerate_decks.py` counts `*Element Output` and comment lines as output only when it refreshes a record's digests.

**Evidence (round (a), `fea/checks/d3039-im7-8552/README.md`).** With the deck's S4R the gauge met the acceptance and the free length did not everywhere; with the same deck in S4, a check of the cause, every zone met it. The numbers of the comparison are kept privately. The S4R differences outside the gauge are its reduced integration's, not our code's. Round (b), the hand-built CAE model, is the founder's next step; whether our deck writes S4R or S4 is his decision.

## Amendment 2, 2026-11-11 (the tension coupon's deck and its CAE build use S4; decided by the founder)

**Context.** Round (a) with our deck's S4R left small components off from our kernel along the free length; the same deck in S4 met the acceptance everywhere (amendment 1).

**Options.** (1) Keep S4R, CAE's default, and explain the differences as its reduced integration's: rejected, every comparison would need that explanation. (2) **Write S4, full integration as our kernel's element is, and build the CAE model with S4 (chosen).**

**Decision.** The founder, 2026-11-11: "ok lets do the switch". The spec key `output.abaqus.element` (S4R unless a spec says S4) sets the deck's element for a mesh of order 1; the studio writes S4 for the tension coupon, and the D3039 check says S4. The runbook's round (b) builds with S4 (Reduced integration unticked in CAE). The odb extractor reads every value at the element's centroid, S4R's one point or S4's four brought there by Abaqus, and takes a layer's middle section point from its place in the section; `tools/run_abaqus.py` names the deck's element. Every other deck keeps S4R.

**Evidence.** The committed D3039 deck in S4 meets round (a)'s acceptance in every zone (`fea/checks/d3039-im7-8552/README.md`). The CalculiX record was re-pinned on its run of the same day: its values are unchanged, only the Abaqus deck's digest.

## Amendment 3, 2026-11-11 (the team's engineers verify, from the package the founder builds in the studio; decided by the founder)

**Context.** The Decision had the founder check both rounds himself, and amendment 1 ran round (a). On 2026-11-11 he set the roles: "i will create a model through anisotropy in the browser/software then i will be exporting everything, then this will be put inside the one drive for the engineers to go and verify, my job isn't to verify it is the engineers in the team job to verify, we are the ones improving the software and getting their feedback". He also set the order: the comparison with Abaqus under the aerospace standard first, physical tests in person after. The package (ADR-0043) held our deck, the document with the steps in Abaqus/CAE, the audit form, and our S11, S22, S12 and Mises per ply. Nothing in it let an engineer compare every output Abaqus shows. Its README and audit form also named the case page's accepted attempt, which on a new coupon is attempt 01, the reading of its input, not the run that built the package.

**Options.** (1) The engineers export field reports by hand, one CSV per quantity (the document's old step), and we compare them: rejected, since the comparison would then be ours, and twelve quantities for every ply of 1488 elements by hand invite mistakes. (2) The engineers send back their ODB and we run our tools: rejected for the same reason. (3) **The package carries every output of ours and two scripts the engineer runs with Abaqus's own Python. One reads the job's ODB into the same columns. The other pairs it with ours, by element number for our deck or by position for a coupon built in CAE, and gives the verdict against this record's acceptance (chosen).**

**Decision.**
- **Words (confirmed by the founder, 2026-11-11: "the ADR yes i confirm").** "Verified" means our engine agrees with Abaqus on the same model: this record's two rounds, now run by the team's engineers. "Validated" is kept for agreement with physical test data, the step after; this is the coupon document's own definition. Where this record says the Abaqus comparison is "validated", read "verified".
- **What the package carries.** For a coupon whose deck asks Abaqus for every ply's middle, which is every tension coupon of the studio and the D3039 check:
  - `4-results/ours-every-output.csv`, in the columns of `tools/abaqus_every_output.py` plus the zone;
  - `ours-every-output.json`, with the zones, our reaction at the top grip and the acceptance;
  - `5-verify/` with `abaqus_every_output.py`, `abaqus_extract_fields.py` and `compare_every_output.py`, the standard library only.
- **What the engineer reads.** The README gives the four steps: run, read the ODB, compare, send back. The document's steps in CAE say S4 with Reduced integration unticked, and the field output request lists the middle section point of every ply. The scripts replace the export by hand.
- **The attempt.** The package and its audit form name the attempt that built them.
- **OneDrive.** The founder takes the zip from the studio's Files to the team's OneDrive by hand; nothing here writes to OneDrive.
- **The audit form is unchanged** (rubric 0.3). Its rows C2 and C3 name S11, S22, S12 and Mises. Rows for the other quantities would raise the rubric's version, which needs the founder. The founder asked for them the same day ("update the form"): rubric 0.4 adds row C8, judged by the engineer from the comparison's printout ([ADR-0043](ADR-0043-coupon-audit-scored-by-a-fixed-rubric-delivered-as-one-package-folder.md) amendment 7).

**Evidence.**
- **Round (a), from the team's script.** `compare_every_output.py` on round (a)'s output, beside our file for the D3039 check, gives amendment 2's verdict and meets all three criteria.
- **A part built in CAE.** The same run renumbered and moved by (-12.5, -125) mm, as a part sketched about its centre, is paired by position and gets the same verdict.
- **Tests.** `fea/tests/test_every_output.py` runs the script under a Python without site packages. `fea/tests/test_coupon_document.py` and `fea/tests/test_run_coupon.py` cover the package and the attempt it names.

## Amendment 4, 2026-11-11 (a tension coupon's layup reads the same from both faces until an unsymmetric one is compared; decided by the founder)

**Context.** Asked whether a coupon can be built from any material and layup, the setup check and the coupon run were tried on the studio's tension input with several of each. Two failures came out of the trial:
- **An unsymmetric layup**, such as [0/45/-45/90] listed once, is solved by the flat shell kernel, because it bends as it is pulled. Its CalculiX record held no value ("0 of 0 recorded values"), and the document then stopped the whole run with a bare `ValueError` from its differences figure, so no outcome was written. The same input failed the same way before amendment 3. The package's every-output file and the comparison with Abaqus are built for a layup that only stretches, one value per ply.
- **Nine of the library's eighteen records**, AS4/8552 among them, give no ply thickness. The tension screen shows a thickness box only for the engineer's own material, so the setup tool stopped with "has no ply thickness" instead of asking for it on its row.

**Options.**
1. **Refuse an unsymmetric layup for the tension coupon while the switch is off, with a sentence on its Symmetric row (chosen by the founder, "do a for right now").** ASTM D3039 is written for balanced and symmetric laminates, and the comparison was built for them.
2. Build the unsymmetric case through: the CalculiX record and the every-output file from the flat shell's faces, then a round of its own against Abaqus. Left for later.

**Decision.**
- **The rule.** `enabled.SYMMETRIC_ONLY` and `enabled.is_layup_enabled` read the whole layup, every ply bottom first: a layup that reads the same from both faces is offered, whether it is written with "s" or listed in full. With `ANISOTROPY_ALL_TESTS=on` every layup is judged as before.
- **Where it is checked.** `intake.check_form` puts the refusal on the Symmetric row of an unnotched tension coupon, so the page, the chat, the API and the Excel form say it alike. The form's definition carries the rule and its sentence.
- **Ply thickness.** The setup check asks for it on its row when the library's record gives none, and the tension screen shows the box for such a material (`needsPlyThickness`), as the chat already asked.
- **Package failures.** `tools/run_coupon.py` turns any failure of the document into a failed package step that names the error, so the result stands and the outcome is written (ADR-0064).

**Evidence.** The trial on 2026-11-11 through `tools/studio_tool.py check`, on the tension input:
- **Ready, with the size from D3039's Table 2:** T650/5320-1 [0]4s and [90]4s, IM7/8552 [30/-30]s, T1100GC/TC380 [45/0/-45/90]s, and AS4/8552 [0/90]s with its ply thickness given.
- **Asking for width, length and tab length (no class):** an unbalanced layup, such as [0/30]s or [0/45]s.
- **Full run.** T1100GC/TC380's package, built through `run_coupon.py`, carries the every-output file and the scripts, with 61 of 61 CalculiX values agreeing.
- **Tests.** `fea/tests/test_enabled.py` pins the refusal with the switch off, an unsymmetric layup judged as before with it on, a symmetric layup listed in full, and the ply thickness row. `fea/tests/test_run_coupon.py` pins the failed package step. `tests/tension-screen.test.ts` and the tension screen's browser scenario pin the box.

## Amendment 5, 2026-11-16 (a founder's sign-in is offered every test on the hosted tier; confirmed by the founder)

**Context.**
- Holding and loading a plate by talking was built ([ADR-0101](ADR-0101-on-a-plate-the-model-proposes-supports-and-loads-from-the-engineers-words-and-the-element-clicked-and-a-guard-keeps-what-the-words-or-the-click-hold.md)). The plate is a hidden test, so on the live site nobody could try it. Asked where it should work first, the founder chose "The plate, only you see it live".
- The switch is one word in a machine's environment, read by the fea package (`enabled.all_tests()`). The hosted containers never get it (`worker/routing.ts`), so it is off for everyone there.
- The fea package is reached from the API by five paths: the setup check, the tow calculation and a stored coupon's values (`studio_tool.py`, a fresh process each), the live solve (a warm `studio_tool.py serve` worker that answers many people), and a job (`run_coupon.py`, on the hosted tier in a solver container that takes the job from a queue and is not told who the founders are).
- The API already knows a founder: the email Cloudflare Access verified, compared with `ANISOTROPY_FOUNDER_EMAILS` (ADR-0094 step 5; set on the hosted Worker since 2026-11-13).

**Options.**
1. **The API tells the tools, request by request, that every test is offered, when the signed-in email is a founder's (chosen).** One option, `--every-test`, that only the API writes.
2. Turn the machine's switch on for the hosted tier. Rejected: every customer would be offered every test, which this record exists to prevent.
3. A second hosted deployment with the switch on, for founders. Rejected: a second Worker, database and bucket to keep, for one test.
4. Offer a founder the plate alone, by a list of tests in place of the one switch. Not built: the switch is read as on or off in every place that judges a test, a standard, a material kind and a layup, and the plate needs more than its own name (the public plate check is one isotropic material, itself hidden). The founder was offered it and chose every hidden test.
5. Hide the plate in the page only and let the API judge it for anyone. Rejected: part 2 of this record has the software refuse a hidden test, not only the page.

**Decision.**
- **Who.** A request is offered every test when the machine's switch is on, as before, or when its signed-in email, as Access verified it, is in `ANISOTROPY_FOUNDER_EMAILS` (`main._every_test`). Nothing the request itself says turns it on. Without Access there is no email, so a local machine follows its own switch alone.
- **How it reaches the tools.** `studio_tool.py --every-test <command>` and `run_coupon.py --every-test` offer every test for that call or that run (`enabled.every_test`), and the steps a run starts inherit it. A warm live worker is told per request (`"every": true`) and puts the switch back after each one, so the next person's request is judged on its own. A founder's job keeps the option among its stored options, which is how it reaches a solver container.
- **What a founder sees.** `GET /v1/coupon-tests` answers `all: true` for a founder's sign-in, so the page offers every test as it does in development, the plate among them. Everyone else sees and can run the unnotched tension coupon only, as before.
- **The reach.** It is every hidden test, standard and material kind, not the plate alone (option 4). Asked on 2026-11-16 to choose between "Every hidden test" and "Only the plate" for founder sign-ins on the live site, the founder chose "Every hidden test".

**Evidence.**
- `cd fea && uv run pytest -q tests/test_enabled.py`: 40 passed. With the machine's switch off, `every_test(True)` lets a hidden test be judged and puts the switch back, also when the request fails and when the switch was unset; `studio_tool.py check` started as its own process refuses open-hole tension without the option and judges it with the option before the command; one `serve` worker given three requests offers the hidden test to the one that says `"every": true` and refuses the two after it; `run_coupon.py` reads the switch as on during its run only with the option.
- `cd api && TEST_DATABASE_URL=... uv run pytest -q tests/test_coupon_tests.py`: 19 passed. `_every_test` for a founder's email, another email, no email and the machine's switch; the option is placed before the tool's command for a founder and not otherwise; a coupon's name, the runner's name and a form's name cannot carry it in; a founder's job stores the option; behind Access a founder's sign-in gets `all: true` and another sign-in gets `all: false`.
- By hand on 2026-11-16, the real tools with the switch off: a plate's check is refused without the option ("Test: plate is not offered yet") and writes a preview with it; a warm worker solved a plate sent with `"every": true` and refused the next one sent without.
- UNVERIFIED: nothing of this is deployed. On the live site, a founder's sign-in seeing the plate, another sign-in not seeing it, and a founder's job run by a solver container have not been tried. `run_coupon.py --every-test` was not run to the end here (CalculiX is not on this machine); its test replaces the run.

## Amendment 6, 2026-11-17 (a founder's sign-in is offered the import of a model and no longer every test; asked for by the founder)

**Context.** Amendment 5 was built on 2026-11-16 and first took effect on the hosted site on 2026-11-17, when the founders' emails were set. The founder then saw the list of eight tests in place of the tension screen and asked why ("why are these coming out?"). Told that it was the setting and that only founders see it, he asked for it to go: "i'd rather have it how it was before", then "no take it off for the founders". One thing else hung on the same answer: "Import a model" ([ADR-0105](ADR-0105-a-model-built-elsewhere-is-brought-in-as-an-abaqus-input-file-read-by-the-existing-reader-solved-as-it-stands-and-shown-with-what-was-read-and-what-was-not.md)) is offered where every test is, and on the hosted site that was a founder's sign-in alone.

**Options.**
1. Take the founders' emails off the Worker. Rejected: the import would then be offered to nobody on the hosted site, the day after the founder asked for it to read more models, and the founders would stop seeing every upload from Abaqus (ADR-0094).
2. Keep amendment 5 and hide the list in the page for a founder. Rejected: the API would still judge and run a hidden test for a founder, a rule with nothing on the page to show for it.
3. *A founder's sign-in is offered the import alone* (chosen). The product a founder sees is the product a customer sees, plus the one thing only founders are meant to try.

**Decision.** Every test is offered by the machine's switch alone, as before amendment 5 (`main._every_test`); a founder's sign-in no longer turns it on, so a founder gets the tension screen, and the API refuses a hidden test from a founder as from anyone. Bringing a model in as a file is offered where the switch is on or the signed-in email is a founder's (`main._imports`). `GET /v1/coupon-tests` answers both, `all` and `imports`, and the tension screen shows "Import a model" beside "Run analysis" when `imports` is so. The option `--every-test`, and how it reaches the tools request by request, stay as amendment 5 built them: they follow the switch. Trying a hidden test on the hosted site again needs a new decision; on a founder's own machine the switch does it.

**Evidence.** `api/tests/test_coupon_tests.py`: every test is not offered to a founder's email, the import is, another email and no email get neither, and behind Access a founder's sign-in is answered `{"all": false, "imports": true}`. `api/tests/test_imported_models_api.py`: a model is imported where the import is offered and every test is not. `tests/browser/import.spec.ts`: with `all` false and `imports` true the page shows the tension screen, opens the import from it, solves a model and returns to the same screen; with both false there is no import. UNVERIFIED on the hosted site.

## Amendment 7, 2026-11-18 (a founder's sign-in is offered the plate on the model tree, and every row for a plate's own calls; proposed, the founder's choice is asked)

**Context.** The founder asked on 2026-11-17 for boundary conditions and loads to be set on any side or face, with the assistant's help, on the model tree of [ADR-0111](ADR-0111-the-fea-workspace-sets-a-model-up-in-a-model-tree-on-the-left-in-the-words-of-any-finite-element-program-and-the-chat-changes-the-same-tabs.md), and on 2026-11-18 called it "very important because it enables the user to interact with the model". Holding and loading any edge or face is the plate of [ADR-0101](ADR-0101-on-a-plate-the-model-proposes-supports-and-loads-from-the-engineers-words-and-the-element-clicked-and-a-guard-keeps-what-the-words-or-the-click-hold.md), a hidden test; amendment 6 offers a founder the tension screen and the import, and refuses a hidden test from a founder as from anyone. Amendment 5's option 4 (the plate alone) was not built then because the switch is read as on or off everywhere a test is judged.

**Options.**
1. *Offer the plate to a founder's sign-in on the tree, and pass the option for every test to the tools on the calls whose values name the plate (chosen, recommended on the card).* A founder can set up and solve a plate on the product's own screen; a customer sees nothing new; the founder's other calls are judged as a customer's.
2. Offer the plate to everyone. Not chosen without the founder: the plate's results have not been compared with a second program the way the tension coupon's were (this record's part 1).
3. Keep the plate in the development view only. Rejected unless the founder chooses it: the founder asked to set boundary conditions on the product's screen.

**Decision (proposed).** `GET /v1/coupon-tests` answers a third flag, `plates`, where the import is offered (`main._plates`: the switch, or a founder's sign-in). The tree then offers "Plate" beside "Tension coupon" under Test, says "Founders only, until it is validated", and sends every row of a plate (`buildValues` with the plate's lists), not the tension screen's own (`offersAll` in the project context). The API passes `--every-test` for a check, a live solve or a job when the switch is on, or when a founder's values name the test "plate" (`main._every_for`); a founder's open-hole coupon, and anyone else's plate, are judged as before and refused. The fea package is unchanged: the option already reaches every tool (amendment 5). The founder was asked on 2026-11-17 ("Tree, plate for founders" recommended) and has not answered; if another option is chosen this amendment changes with it.

**Evidence.** `cd api && uv run pytest -q tests/test_coupon_tests.py`: 20 passed, 1 skipped; a founder's plate is offered every test for its call and nothing else of theirs or anyone else's is; a founder's plate reaches the tool with the option and a founder's open-hole coupon does not; `GET /v1/coupon-tests` answers `plates` beside `all` and `imports`. Browser (`tests/browser/studio.spec.ts`, "the model tree"): a founder sets up a plate on the tree, held and loaded by the chat, by a click on the model and on its tabs, and every row is sent; a customer's tree offers no plate. UNVERIFIED: not deployed; no founder has solved a plate on the hosted site.

## Amendment 8, 2026-11-25 (the plate on the model tree is offered to everyone, and the package completes a plate the tree sends; asked for by the founder, drafted, not yet confirmed by the founder)

**Context.** The founder's team, engineers who use other finite element programs, asked for boundary conditions and loads to be applied on any edge or face (a fixed support, symmetry, a frictionless support, a pressure, a force, a prescribed displacement or rotation, and more). Amendment 7 offered the plate, which is that model, to a founder's sign-in only. The founder, 2026-11-25: "based off our teams feedback need to follow them" and "it's not about grip its about being able to apply boundary conditions". A plate sent with the tension screen's few rows was also refused, because the rows a plate needs beyond them (who filled it, the date, where the size comes from, the element size, G13 and G23, the criteria) were asked of the person.

**Options.**
1. *Offer the plate to everyone on the tree, and let the package choose the rows a person does not set (chosen, on the founder's words).* The tree sends a plate's values with `"input": "plate"` and the package completes them as it does a tension coupon's.
2. Keep the plate for founders until it is compared with a second program by hand, as the tension coupon was (this record's part 1). Not chosen: the founder asked for it now. What stands in its place is said under Evidence and in the pull request: every full run still compares with CalculiX, and that comparison is the run's own, not a study by the team.
3. Offer every hidden test. Rejected: nobody asked, and the other coupon tests are not compared.

**Decision.** `main._plates` answers yes for everyone, so `GET /v1/coupon-tests` says `plates` to every sign-in and the tree offers "Plate" beside "Tension coupon" with no "Founders only". `_every_for` passes the option for every test on a call whose values name the plate, for anyone; any other hidden test is refused as before. A saved plate is opened again: `GET /v1/coupons/{id}/values` reads it with the option when the first reading refuses it, and keeps the answer only if the test is the plate. The values file takes a third word, `"input": "plate"` (`intake.read_values`), completed by `tension_input.complete_plate`: who filled it, the date, "the dimensions you gave", an element size from the plate's size (50 along the longer side or 12 across the shorter, whichever is smaller, at most about 20,000 elements, two significant figures), a library material's G13 and G23 by the estimates of [ADR-0111](ADR-0111-the-fea-workspace-sets-a-model-up-in-a-model-tree-on-the-left-in-the-words-of-any-finite-element-program-and-the-chat-changes-the-same-tabs.md) amendment 5, and the criteria. Each chosen row carries its reason, as a tension coupon's does. A row the person sets is kept.

**Evidence.** `cd fea && uv run pytest -q tests/test_tension_input.py tests/test_checks.py tests/test_plate_kind.py tests/test_plate_shape.py tests/test_intake.py tests/test_studio_tool.py`: 143 passed (2026-11-25). `cd api && uv run pytest -q tests/test_coupon_tests.py`: 21 passed, 1 skipped; anyone's plate reaches the tool with the option and is reopened, and no other hidden test is. Browser (`tests/browser/studio.spec.ts`, chromium): a customer sets up a plate on the tree and the request carries `"input": "plate"` and no element size. A plate of the library's IM7/8552 sent this way was checked, solved live and run in full by the package's tools in a cloud container. Not done: the plate has not been compared with a second program by hand, as part 1 asked of the tension coupon. Known limit, older than this amendment: the report package is not written for a plate that bends (`docs/models/coupon.py` stops on the plies' stresses), so the page shows the results and says the report was not written. UNVERIFIED: not deployed; no customer has run a plate on the hosted site.

## Amendment 9, 2026-12-02 (open-hole tension is offered to everyone under no standard, picked on the model tree or made by a hole in CAD; chosen by the founder, drafted)

**Context.** Part 1 hid open-hole tension until it came back through the same workflow as the unnotched coupon. The founder's benchmark plan (2026-12-01) set an open-hole benchmark, B01: the product's stress at the edge of a hole in a laminate against Lekhnitskii's closed form for an orthotropic plate. Its first run read the peak at the elements' centres, short of the hole's edge; [ADR-0085](ADR-0085-a-coupons-answer-is-given-per-criterion-in-its-gauge-section-fails-or-holds-the-loading-at-first-ply-failure-and-where-with-the-clamped-edge-reported-apart.md) amendment 2 now reads a coupon's answer at the edge, and [ADR-0030](ADR-0030-models-from-a-spec-calculix-as-reference-solver.md) amendment 10 meshes every hole with the rows that resolve it. The second run passed, the check of the exported files included (the benchmark thread, 2026-12-02). The benchmark's numbers stay in the project's private files ([ADR-0133](ADR-0133-the-public-record-states-no-result-of-a-run-in-abaqus-or-ansys-and-names-no-licence-the-numbers-of-such-comparisons-are-kept-privately.md)); this record holds only a public model of our own, below. The founder chose "Offer it once the fixes pass" on 2026-12-02, and then, on the card asking how, "Its own test, in the tree and CAD". ASTM D5766, the open-hole tension standard, is not among the workspace's standard profiles ([ADR-0072](ADR-0072-a-coupons-test-standard-is-a-profile-of-clause-tagged-requirements-the-specimen-is-checked-against-and-a-deviation-is-reported-never-refused.md)).

**Options.**
1. *Its own test, in the tree and CAD (chosen by the founder, recommended on the card).* The model tree's Test offers Open-hole tension beside Tension coupon and Plate, and in CAD a centre hole can be added to the coupon. It runs under no standard. It is the coupon the benchmark passed and the design the code already has, and a hole added in CAD carries straight into FEA.
2. Through the plate only. Not chosen: customers would analyse a hole with the plate of amendment 8, with no new choice, and the open-hole coupon would stay hidden.
3. Add ASTM D5766 first, offered with its sizes and rules as D3039 is for tension. Not chosen now: it needs a standard profile first, so it comes later.

**Decision.**
- `anisotropy_fea.enabled.TESTS` names "open-hole tension" beside "unnotched tension"; the standards stay D3039 and no standard, so an open-hole coupon runs under no standard, and every other hidden test, standard and material stays hidden. The form's definition carries the list to the page and the API (`lib/coupon-form-definition.json`, `enabled`), and the words a customer reads when a test is held back say both coupons.
- The tension screen's values file (`"input": "tension"`) may name the open-hole test. `tension_input.complete_tension` completes it as [ADR-0090](ADR-0090-a-tension-coupon-is-built-from-its-material-and-layup-and-the-standard-and-the-software-choose-the-rest-and-say-so.md) completes a tension coupon, with three differences, each with its reason: no standard ("ASTM D5766 ... is not among this workspace's standards yet"), the extensometer centred on the hole, and the element size the size away from the hole, which the package's rings refine. The length, width, tab length and hole are the engineer's.
- The model tree's Test offers "Open-hole tension", "The same coupon with a hole at its centre". Picked, the tree says "Open-hole tension, no standard" and why, in place of the standard's choice; the Geometry tab from CAD ([ADR-0154](ADR-0154-the-coupon-goes-from-cad-to-fea-on-one-project-feas-geometry-tab-shows-the-sizes-cad-holds-and-edit-in-cad-goes-back-to-the-same-part.md)) lists the hole with the sizes, and the size line reads "300 × 36 mm, 50 mm tabs, 6 mm hole". The screen sends the test and the hole (`buildValues`), as does a setup the chat's model proposes (`planner.tension_values`). The chat's size chip for an open-hole coupon offers the proportions of ASTM D5766, stated as such.
- In CAD ([ADR-0148](ADR-0148-cad-reads-and-changes-a-coupons-or-a-plates-shape-through-its-size-rows-by-typed-shape-changes-that-the-fea-setup-check-judges.md), [ADR-0149](ADR-0149-the-cad-page-edits-the-project-fea-opens-shows-each-typed-shape-change-over-the-part-and-keeps-it-only-on-apply.md)) a customer's tension coupon has a hole feature, off. Turned on, the coupon becomes the open-hole coupon under no standard, and the length, width and tab length the standard had chosen are written as its own, so the hole lands on the part that was shown; turned off, it is the tension coupon again, its sizes kept. The change lists the switch first ("Test: unnotched tension → open-hole tension"). With the development switch on, the open-hole coupon's hole stays fixed, as before. The CAD assistant reads "add a 6 mm hole", asks the size of a hole given none, and answers a relative change to a hole the coupon does not have with how to add one.
- The FEA chat answers a question whether an open-hole coupon can be run or a hole added ("can I run an open-hole coupon?", "can I add a hole to it?", "is OHT offered?") in fixed words that open with Yes and say where it is done, and changes nothing: the real-model check of 2026-12-02 found the model reading these questions as the test to change, once the test was on offer. A message that names a standard not in our list ("use ASTM D5766") is told so beside what was read.

**Evidence.**
- A public model of our own, `fea/tests/test_lekhnitskii_hole.py`: nominal constants (E1 60000, E2 20000, G12 8000 MPa, ν12 0.3; no dataset), one ply of 1 mm, 100 × 300 mm with 50 mm tabs and a 5 mm hole, its axis 1 along the pull (Kt 4.2193) or across it (Kt 2.8587), set up as the tension screen sends it and solved by the product's path. The stress at the hole's edge is within 2 % of Lekhnitskii's closed form for an infinite plate (Yeh, NASA CR-179435, Eqs. (1) to (5); `fea/tools/lekhnitskii_hole.py`, which imports nothing from the package) and is held to 0.1 % of the value set. On the product's 2 mm elements it reads 1.91 % and 0.57 % below Kt S; the finest meshes settle about 1 % and 0.5 % above it, which is what a finite plate gripped at its ends adds. The margin with axis 1 along the pull is thin.
- `cd fea && uv run pytest -q tests/test_enabled.py tests/test_tension_input.py tests/test_lekhnitskii_hole.py tests/test_coupon_document.py`: 111 passed, 2 skipped (2026-12-02).
- `cd api && uv run pytest -q tests/test_shape_tools.py tests/test_assistant_questions.py`: 60 passed, 2 skipped; `cd mcp-server && uv run pytest -q`: 180 passed.
- `npm test`: 811 tests, 810 passed, 1 skipped; `npm run typecheck`: clean. `npx tsx --test tests/assistant-questions.test.ts`: 33 passed, with a new bank, `open-hole`, of 20 questions ([ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md)).
- Browser (`tests/browser/studio.spec.ts`, "the model tree", chromium): a customer picks Open-hole tension on the tree and the run is sent its test, no standard and the hole; a coupon sent from CAD shows its hole among the sizes.
- The real-model Assistant check (`open-hole` and `cad-shape`, 2026-12-02) failed three answers of the setup page's model reader: two questions read as the test to change, and "use ASTM D5766", which the reader rightly proposes nothing for. The fixed-word answers and the bank's expectation above follow from it; the check is to be run again.
- UNVERIFIED: not deployed; no customer has run an open-hole coupon on the hosted site.
