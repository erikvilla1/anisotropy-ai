# Practice problems

Whole problems for the product's AI to practise on: a customer's statement, the answers it asks for, and the model set
up by hand that the answers are checked against. One JSON file per problem, schema `anisotropy.practice-problem.v1`
(the practice runner's format: what each field means and how a problem is scored are in the runner's documentation).

- `ask` is sent whole as the customer's first message; `replies` answer the AI's questions back, in order; `step` names
  a STEP file in this folder that the customer brings.
- `key.part` is the panel as `anisotropy.drawn-part.v1`; `key.setup` is the model set up by hand on it as
  `anisotropy.part-setup.v1`, its places named by a point on the part (`{"wall": "W1", "edge": {"at_mm": [x, y, z]}}`)
  so no id matters.
- No number is typed in a key. The runner solves `key.setup` with the same part job the site runs, and that solve is the
  reference.
- `key.same_as` lists other supports and loads (`{"supports": [...], "loads": [...]}`) that set up the same problem with the
  same answers, such as a strip pulled at both ends and held only against moving as a whole; a model built either way passes.
  Name one only where every answer asked is the same both ways.
- `tags` name what the wording tests (imperial units, a vague ask, a question the AI must ask back), so scores can be
  grouped by them.

Rules for this folder:

- Every problem is invented for practice. Nothing from a benchmark (its statement, shape, numbers or wording) goes here,
  and each batch is checked for overlap with the benchmarks before it lands.
- No customer's data. A problem drawn from a consulting job is rewritten in our own words with invented values, and only
  with the customer's consent.
- About a fifth of the set is held back in a private repository so that a score on it shows what the AI has not seen.
- Materials are the library's (cited there) or values stated in the problem.

Batch 1 (2026-12-10): nine flat panels and one C-channel, `c-channel.step` (a copy of `public/examples/c-channel.step`).

Batch E1 (2026-12-11): seven flat panels: a bracket under 9 g with a sensor's mass, a strip under an end moment in in-lb, a
deck panel the customer offers to quarter, a tie strip whose failing pull is asked with no load given, a plate with a hole
near a free edge, a panel's buckling with mixed edges and decimal commas, and a fabric cover whose wind load must be asked
for. Three more of the batch are held back.

Batch E2 (2026-12-11): a fan panel's lowest natural frequency against 3000 rpm, a fin's first frequency in inches, a shear
web's buckling shear flow, a panel with a central hole asked what it takes before it buckles, a margin at a factor of safety
of 1.5, a splice plate's first and last ply (progressive failure), and a cover's deflection at three thicknesses (a sweep).
Three more of the batch are held back.

Batch E3 (2026-12-11): seven parts brought as STEP files, each drawn with the product's own building moves (ADR-0213):
a Z stringer, a box beam under a torque, a strip bent through 120 degrees, a round tube at three wall thicknesses, a strap with a
row of slots, a tray's first frequency against a requirement and a hat beam under crown pressure; and a plate with a hole whose
mesh study is asked in words. Two more of the batch are held back.

Batch E4 (2026-12-11): three questions the AI must ask back (no material, "our usual layup", ply sizes that contradict
the total), a half model offered on a two-hole plate, a strip twisted by a moment in N·m, an in-plane load swept in kN, a
walkway that rests on rails with latched ends, and a skin squeezed edge-on asked "is that OK?". Two more of the batch are
held back. With step E the set holds 50 problems, 40 public here and 10 held back.
