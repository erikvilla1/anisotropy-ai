# ADR-0252: Solves of our own parts are made in number and kept as rows, beside the places of a part and the requests that name them

- Status: Proposed
- Date: 2026-12-30
- Decided by: Founder, 2026-12-30 (go on the brief "Clicks that count, and composite runs saved in our database"; the tables wait for his yes before they go live) | Drafted by: Claude Code
- Related: [ADR-0214](ADR-0214-the-design-library-keeps-our-designs-as-reviewed-files-written-into-tables-a-customers-design-under-its-owner-alone-and-finds-the-closest-by-kind-sizes-and-meaning.md), [ADR-0222](ADR-0222-a-job-is-remembered-only-once-an-engineer-closes-it-as-verified-and-its-case-record-says-who-closed-it-on-which-solve-and-by-which-versions.md), `fea/src/anisotropy_fea/made_runs.py`, `api/src/anisotropy_api/solver_data.py`, migration 0047
- Area: fea, api, data
- Index: Solves of our library's parts, their sizes, layups, supports and loads varied by a seed, are made in number and kept one row each in `solver_runs`, refused ones too, a strength only for an even stress, or read away from every hold, joint and corner; `places` holds a part's walls, edges and holes, and `place_requests` what was asked of them, a customer's only with a recorded yes (proposed)

## Context

- A solved part keeps its result file, but its job row keeps only digests of the file and the setup, so past solves cannot be turned into rows of inputs and results.
- Nothing says in rows which places a part has, or which one an engineer meant.
- A trial of 65 solves of our own library parts on 2026-12-30 gave sound movements, and a strength the solver called known in 18 of the 50 that ran: the clamped ends held a peak that grows with the mesh.

## Options considered

1. Keep the runs in `runs` or `design_results`. No migration, but `runs` is the receipt of a request and is never deleted, `design_results` is what a reviewer closed, and made-up runs would stand among customers' work.
2. Files only, a record a line. Cheapest, but nothing can be asked of them beside the designs and their sizes.
3. Three tables of their own, with the made runs also as files to load from. Chosen.

For the strength: (a) keep what the solver reads, with its flags; (b) keep it where two meshes agree; (c) keep it only where every statement the solver makes trusts it and two meshes agree; (d) keep the part's own only where its stress is even, and beside it one read away from every place that has no settled value. (c) was built first and was wrong (below); (d) is chosen.

## Decision

- **`places`**: a wall, an edge, a hole or a corner, its one size with its unit and its centre. Of a library design or of a project, one of the two, and gone with it. An id alone is never trusted, because walls are numbered by area and can swap when a size changes.
- **`place_requests`**: the words, the places clicked, the plan and whether it was approved. Our team's, or a customer's with the time of a recorded yes. The writing function saves nothing without one, and the table refuses such a row. Gone with its project. No route calls it yet, and no customer's yes is recorded anywhere yet, so today only the team's could be saved.
- **`solver_runs`**: one row a made run: the part and every size, each ply, the material, the places held and loaded, the setup, both meshes, the result, the solver's version and the commit. Refused and stopped runs are rows with their reason. Its id is the digest of what was asked and the code that answered.
- **How a run is made.** Its seed and number alone fix it. A design's lengths are multiplied by 0.85 to 1.20; a unidirectional tape of the library, one of three ply thicknesses and one of six symmetric layups are drawn by chance; the part is pulled with both ends free to narrow, bent by its end, pressed, or held at its holes, by where its edges lie and never by its name. Straight parts are pulled in one of three of their runs, since a hand formula answers those.
- **Settled** means the movement on a mesh 1.5 times finer is within 3 %.
- **The part's strength ratio** is kept for a straight pull alone, whose stress is even on both meshes. Any other part's lowest ratio may lie at a held edge, a joint or a corner, and the row says so in place of a number.
- **A strength ratio away from the peaks**, `strength_away_ratio`, is a value of its own and never called the part's strength: the lowest ratio farther than three wall thicknesses from every held or loaded edge, joint of walls, support's end, inward corner and rim of a cutout that is not round. A rounded inward corner of the outline itself is not among them: no part here has one. A part whose third mesh is estimated to take over 30,000 elements, a long tube for one, has none. It is kept where the lowest farther than six agrees with it within 1 % on both meshes, a third mesh, 1.5 times finer again, agrees within 3 % as the first two do, and neither the solver's check of its holes nor of its mesh leaves a wall untrusted. On a part with holes the finer answer is the end of the solver's own study of them, and a ratio above the one value that study follows is not kept.
- **A movement is small** where it stays under 2 % of the part's length and, on a part held in two places or all round, under half its thickness. Past that the row keeps the linear movement marked as not small, and no strength ratio. A second mark says whether the movement would still be small at the load a kept ratio speaks of.
- **A hole is clamped** round its edge only where it is at least 10 times as wide as its wall is thick.
- **A part too thick for a shell** keeps no result, and its row says so: where the shear through its walls' thickness stores more than 15 % of the energy its bending does, or a wall curves at a radius under 5 times its thickness.
- What `made_runs.py` works out itself is kept at six significant digits.
- No model is trained here, and no language model is asked.

## Why (evidence)

- The Z stiffener, C channel, hat, I beam, T stiffener and box spar pulled with free ends: stretch and strength ratio within 0.1 % of laminate theory (`fea/tests/test_made_runs.py` holds one).
- Two meshes that agree are not enough at a hole. The lightened plate under pressure read 26.56 and 26.65 on two meshes, 0.3 % apart, while the solver's check said its peak was too sharp for the elements round the hole and the ratio could read high.
- The solver's flag for a held edge goes by where a value lies, not by what it is, so it calls a pulled strip's even stress unknown. The rule for an even stress changes nothing in the solver.
- Of 15 runs solved again by CalculiX, an angle bracket clamped at two 6.33 mm holes in a 2.2 mm wall moved 3.1 % less there, on every mesh. The cause is the shear through the thickness: our shell takes the plies' in series, from their equilibrium, and CalculiX's one brick adds them side by side. With the second rule put into our shell the bracket moved as in CalculiX, within 0.13 %. Plates clamped at two holes and pushed across, against the same plates with every ply solid bricks:

  | Hole's width over the wall's thickness | Our shell moves | CalculiX's shell moves |
  |---|---|---|
  | 10 | 0.6 % less | 2.2 % less |
  | 5 | 2.2 % less | 7.1 % less |
  | 2.9 (two plates) | 5.8 and 6.0 % less | 15.4 and 13.5 % less |

  Ours is the nearer one, but neither shell is right beside a hole that narrow, so such runs are not made.
- The same shear shows elsewhere. In 44 runs solved by both, CalculiX moved up to 2.1 % less where the shear's share of the bending energy was under 0.15, and 3.2 % less for a pressed rib at 0.23. On the plates above the share was 0.08, 0.25 and 0.57 at 10, 5 and 2.9 times. A tube at 3.2 times its thickness in radius could not be solved by CalculiX at all: the bricks it makes of its shells turned inside out. The 5 times is a rule of thumb.
- A rib's first mesh moved 4.0 % less than CalculiX's on the same mesh and its finer one within 0.4 %. The second solver is therefore compared with the movement the run keeps; the first mesh's difference is written beside it.
- At a clamp the solver's shell gives plate theory's value and calls it known. With every ply solid there is no such value: beside a straight clamped edge of a 3 mm plate the lowest ratio was 91.6 on 12 mm elements and 72.2 on 8 mm, and the shell's 114.5 and 114.1. How a real clamp holds decides the stress there. Three thicknesses is a rule of thumb for how far a clamp is felt, not a measured length.
- Two meshes that agree, both called known by the solver, are not enough either. A hat stringer bent by its end read 78.1 and 77.9, and 67.5 on a third mesh 1.5 times finer: its clamp, 0.1 % above the kept value on the second mesh, had fallen below it. A box spar's fell 8 % the same way, at a joint. The solver review found both.
- The rule that took its place was tried on a third mesh before it was built: of 62 bent, pressed and pulled runs it kept 20, and the third mesh moved the worst by 0.9 %. With two thicknesses in place of three, one box spar moved by 8 %.
- Two meshes were still not enough. Of 278 strengths kept on two, nearly all of a full set, a third mesh moved four by more than 3 %: a bracket's at a hole's rim (5.7 % too high), a box spar's at its loaded edge (3.1 % too high), a rib's at the rounded corner of a box cutout and a tube's beside its clamp (9.2 and 6.4 % too low). A sample of 35 had found none. So the third mesh is now part of the rule, and loaded edges and such cutouts are among the places kept away from.
- A linear answer reads a flat plate held all round far too soft once it moves past half its thickness. An L-shaped plate 1.12 mm thick under pressure moved 6.31 mm on our shell and 2.50 mm in CalculiX with large movements on, where the first rule, 2 % of the length alone, called it small. Both shells are linear, so the second solver could not show it; the solver review did.
- Three of ten runs made again differed from the eleventh digit on, on one processor too, hence the six digits. One of ten more still differed, 775.369 against 775.368: the mesher numbers nodes by where they fall in memory, which changed the ninth digit and here the rounding. Started with its memory laid out alike, the same run gave the same bits three times. Run 962 of the last set still read 55.2311 and then 55.2315: the shell's variables lie in that memory too, so each run is now given the same few. On another machine, from another folder or before the code is compiled, the fifth digit may differ: 0.001 % at most in the solver review.
- The set made with these rules, 1,000 runs, met every mark written before it: 156 straight pulls within 0.0005 % of laminate theory, 50 random runs within 2.2 % of CalculiX, 20 made again to the same digits, and 43 strengths within 1.5 % on a mesh finer than any the row used. 852 were solved and 266 have a strength. In the database they take 2.5 MB.

## Consequences

- A bracket bolted through holes about as wide as its wall is thick is not in these runs. It needs solid plies, which the solver builds only for flat walls that meet no other.

- The rows can be asked by part, size, layup and load, and each says what it does not know.
- Most rows have no strength of either kind. A bent or pressed part's peak lies at a fold or a clamp, and what is left farther away often still changes with the distance.
- A hole drawn by several curves cannot be held whole by the solver yet, so the rib with a box spar is held at its round holes.
- No ratio speaks of the plies parting: the shear between them is in none.
- Under half a thickness is small, not exact: a plate held all round that moved 0.48 of its thickness read 8 % too far against large movements.
- The checks beside holes look where the whole part's lowest ratio is, not where the ratio away from the peaks is read; where the two are apart no ratio is kept. On four rows it was at most 0.3 % high, but a pressed rib's, read at a hole's rim while the study followed its held edge, moved by 3.9 % on a third mesh.
- The limit on shear looks at the whole part. Two walls of a hat can pass it where the part does not; their movements agreed with CalculiX within 0.4 %, and their strengths were not checked against solid plies.
- A tube too thick for its radius is refused even where it is only pulled, which laminate theory answers.
- The runs hold small movements only, no buckling and no damage. A pushed part says that its buckling was not checked, and every check that did not pass is listed in the row.

## How we will know it was wrong

A run solved again by CalculiX differs by more than 3 % in movement, a straight pull by more than 1 % from laminate theory, the same run made twice gives two answers, or a third, finer mesh moves a kept strength by more than 3 %.
