# ADR-0166: A benchmark test solves a public case as a customer sets it up, on every change, and holds the value it gave and the source's pass mark

- Status: Proposed
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01 ("the software should be able to solve the benchmark", on the benchmark plan); the test's form and its 0.1 % proposed after the B02 tension benchmark passed in the product on 2026-12-02, not yet confirmed by the founder | Drafted by: Claude Code
- Related: [ADR-0007](ADR-0007-validation-cases-store-numbers-only.md), [ADR-0042](ADR-0042-course-keys-and-team-models-stay-off-the-repository.md), [ADR-0072](ADR-0072-a-coupons-test-standard-is-a-profile-of-clause-tagged-requirements-the-specimen-is-checked-against-and-a-deviation-is-reported-never-refused.md), [ADR-0090](ADR-0090-a-tension-coupon-is-built-from-its-material-and-layup-and-the-standard-and-the-software-choose-the-rest-and-say-so.md), [ADR-0133](ADR-0133-the-public-record-states-no-result-of-a-run-in-abaqus-or-ansys-and-names-no-licence-the-numbers-of-such-comparisons-are-kept-privately.md), [ADR-0164](ADR-0164-im7-8552-defaults-to-ncamps-normalized-means-fibre-dominated-values-normalized-to-the-nominal-ply-the-measured-means-kept-as-a-dataset.md), `fea/checks/benchmarks/`, `fea/tests/test_benchmarks.py`, `fea/src/anisotropy_fea/paths.py`
- Area: fea, process

## Context

The founder's benchmark plan runs published benchmarks in the product, set up as a customer would. The first to pass was B02, NCAMP's unnotched tension laminates UNT1 to UNT3 of Hexcel 8552 IM7, on 2026-12-02 on the library's normalized means (ADR-0164). The product's chord modulus was 3.74 %, 3.56 % and 1.54 % above NCAMP's as-measured means, against a 5 % pass mark fixed before the first run.

Nothing in the repository solved those coupons again. A change to the tension screen's completion (ADR-0090), the mesher, the kernel, the test method's reduction (ADR-0072) or the library could move the numbers without a test noticing. The validation cases (ADR-0007) and the check records solve decks and specs we wrote, not the values a customer types.

## Options considered

1. Run the whole product job in CI: the API, CalculiX and the package. This is the closest to a customer, but it adds minutes for every case on every change, for steps that do not make the number. Rejected.
2. Hold only the 5 % pass mark. This says the benchmark still passes, not that nothing changed. UNT3 could move 3 % unnoticed. Rejected.
3. Hold the value exactly. Floating point differs in the last digits between machines. Rejected.
4. Solve each case in the test process by the product's own path, and hold the value within a small share of the value set and the source's mean within the pass mark. The product's path is the values file the screen sends, `intake`, the deck, the kernel, and the fields with the test method. Chosen.

## Decision

A benchmark test is one TOML file in `fea/checks/benchmarks/`, named for its source, and `fea/tests/test_benchmarks.py` reads every file there.

**The file.**
- The source, its URL, and where the cases' inputs come from.
- The quantity, and where a run's summary holds it.
- The library dataset.
- The pass mark fixed before the first run.
- The share the value may move (`held_to`).
- The date and commit the values were set at.

**Each case.**
- The values the workspace sends, exactly what a customer types, and the loadings it is run under.
- The source's means as printed, with their table and page. The as-measured mean decides; the normalized mean is shown beside it.
- The value our engine gave.

**The test.**
- It solves every case under every loading on every change, in the fea job.
- It fails if the value moves more than `held_to` from the value set, or leaves the pass mark.
- Its message gives the value, the value set, the source's means and the mark.

**What the file holds.** Only public sources: a published table and page. It holds no other program's result (ADR-0133) and no course or team data (ADR-0042).

**When a value changes.** A change that moves a value on purpose, such as a founder's library decision, sets the new value, `set_on` and `set_at` in the same pull request and says why. The pass mark and the source's means never change.

**The first file.** `ncamp-im7-8552-unnotched-tension.toml` holds UNT1 to UNT3, each by a 1 mm pull and by a force, held to 0.1 %.

## Why (evidence)

- `cd fea && uv run pytest -q tests/test_benchmarks.py -rA` gave 7 passed in 5.21 s on 2026-12-02, on main at fca74e3c.
  - The values set, 59.654219853737665, 37.34457578282632 and 92.40858393557153 GPa, equal to every digit the fields files that the product's own runs of the same coupons wrote on 2026-12-02 at 702c6b1a.
  - The force pull gives the same modulus as the displacement pull within 2e-12.
- With UNT1's value set to 59.53 GPa, the test fails: "our engine gives 59.6542 GPa, +0.2087% from the 59.53 set on 2026-12-02 at fca74e3c", followed by NCAMP's means and the mark.
- The 0.1 % threshold sits well clear of the mesh's own effect. On these coupons, elements of 2, 3 and 4 mm move the chord modulus by 0.0001 % to 0.002 %, because the gauge stress is uniform. The smallest room to the mark is 1.26 %, on UNT1.
- NCAMP's means: statistical analysis report NCP-RP-2009-028 Rev B, Tables 5-2, 5-4 and 5-6, pp. 59, 61 and 63, as ADR-0164 cites them. The layups: data report CAM-RP-2009-015 Rev B, Table 1-2, p. 19.

## Consequences

- A change that moves a benchmarked number fails in CI, with the number and its source beside it.
- A founder-approved change of the library's IM7/8552 also updates this file in the same pull request.
- Each case costs under a second in the fea job.
- The next benchmark that passes in the product adds its own file:
  - another quantity adds its `read` path;
  - a screen other than tension adds its values as that screen sends them.

## How we will know it was wrong

- A change moves a customer's chord modulus on one of these coupons and the test passes. That would mean the test's path is no longer the product's.
- The test fails on a machine with no change to the code or the library. That would mean 0.1 % is too tight.
- A benchmark's pass rests on a quantity a run's summary does not hold.
