# ADR-0204: Two walls of a part may be bonded face to face, each drawn at its mid-surface, the one bonded on tied to the other by a rigid offset and meshed node over node

- Status: Proposed; slice F5a of the FEA agent (connections). A change to what the solver models: it merges on the founder's word.
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 (the FEA agent must do what an analyst does in Abaqus or Ansys; order F4, F8, F3, F6, F5, F7) | Drafted by: Claude Code
- Related: ADR-0182 (our shell), ADR-0194 (the single-lap joint, shells tied to an adhesive's bricks), ADR-0169 (the part flow's mesh), ADR-0198 amendment 3 (where a stress has no finite value), ADR-0202 (frequencies and buckling)
- Area: fea, assistant

## Context

A part drawn as surfaces could only be one sheet per place: walls met at seams, sharing nodes there, and two walls drawn one over the other were refused ("two surfaces drawn in one place"). An analyst models a doubler on a skin, a flange on a web or a patch over a hole as two shells, each at its own mid-surface, joined by a tie (Abaqus `*TIE`, which ties the slave's rotations too and keeps the offset as a rigid lever) or a bonded contact (Ansys, MPC formulation, shell thickness effect on). The single-lap recreation (ADR-0194) showed what goes wrong when a connection drops the lever: the team's model passed the bond's shear to the mid-plane and bent 1.8 times less than the joint. Its lesson: a shell-to-shell connection must carry the offset's moment, and a moment balance must check it.

## Options considered

1. Draw the doubler as part of the skin, a region of the combined layup: no second wall, but the doubler's own plies, its ends and its own stresses are lost, and a doubler past an edge or over a hole cannot be drawn.
2. Tie the two walls' faces only (each translation of the doubler's face node equal to the skin's face point, rotations free): CalculiX's `*TIE` between two shells' faces does this through its expanded bricks.
3. Tie the doubler's mid-surface nodes to the skin's by a rigid offset, translations and rotations (this): Abaqus's shell-to-shell tie and Ansys's MPC bonded contact, and exact for a perfect bond in a shell theory that keeps normals straight.
4. An adhesive layer between them (springs or bricks): the bond's own give, its peel and shear. It needs the adhesive's properties and thickness; it is slice F5b.

## Decision

- A setup may state `connections`: each `{"id": "J1", "is": "bonded", "walls": [base, on], "name"?}`, the wall bonded to first, then the wall bonded on it.
- The check (`part_setup._connections`) asks for two walls of the map drawn as surfaces, flat and parallel within 1 degree, their planes half their layups' thicknesses apart within 5 % (`BONDED_GAP_SHARE`), the wall bonded on bonded on once and bonding nothing on itself, no support on it (its nodes move with the wall under it), and the walls solved as shells. Its answer lists each bond with the gap as drawn and the gap the layups want.
- The mesh (`part_solve._fragment`): a copy of each wall laid on the other, cut with them, so each holds the other's outline; a copy's piece on no wall (over a hole, past an edge) is taken away; each piece of the wall bonded on that lies over a piece of the other of the same shape is meshed as that piece is (Gmsh's periodic surfaces), node over node.
- The ties (`part_solve.bonded_ties`, `facet_shell.Tie`): each corner node of the wall bonded on whose foot on the other's plane falls in one of its elements is tied to it, `u_s = sum w_i (u_i + theta_i x d)`, `theta_s = sum w_i theta_i`, d the offset from the foot to the node. Nodes over a hole or past an edge are left free. Our shell eliminates the tied freedoms (`tie_transform`, `tied_space`): it solves T' K T, its reactions are T' (K u - f) at the held freedoms, and the frequencies and buckling solves take T' M T and T' K_G T the same way.
- CalculiX ties the same faces (`part_solve.tie_lines`, `*TIE` between the element faces that face each other, position tolerance a tenth of the gap), for a part it answers (one with a hole) and as the twin.
- The answer gives `connections`: each bond's walls, `bonded_mm2`, `tied_nodes`, `free_nodes`, `meshed_alike` and a sentence. Where a bond ends (a tied node on the bonded wall's outline or beside a free one) is a place where a ply's stress has no finite value (`singular_places`): a rigid bond passes the load across there in a peak an adhesive would spread.
- The twin compares displacements within 3 % for a part with bonds (`part_shell.TWIN_BONDED_MOVED`), its stresses as before away from the ends of bonds.

## Why (evidence)

- Exact where it should be: two strips bonded along their whole length on matching meshes are the one strip of both stacks, pulled, bent or both, within 0.1 % at the tip (`test_facet_ties.py`; each wall keeps its own transverse shear, the one strip the stack's), and so are their three lowest frequencies (0.2 %) and buckling factor (0.5 %). A rigid motion of the kept nodes is a rigid motion of every node to 1e-15.
- Meshes must match: a tied wall twice as fine as the wall it is tied to bends 27 % too stiff (it cannot bend between the master's nodes with its transverse shear near zero); one of about the same size, not matching, errs up to 1.8 % at 20 elements and less as both are refined (0.77, 0.23, 0.07 % at 20, 40, 80); one half as fine is within 0.3 %. So the part flow meshes the overlap alike, and the tie is node on node, weight 1.
- In the part flow (`test_part_bonded.py`): a strip with a doubler along its length is the one strip of both stacks loaded at its middle with the offset's moment, within 0.2 % (pulled, bent, both) and vibrates at its frequencies within 0.3 %; a doubler over the middle carries its stiffness's share of the pull there and none past its ends; the force and moment balances pass.
- Against the walls as solid layers (a strip doubled along its length, IM7/8552 [0/90/0/90]s under [45/-45/0/0], bent by 2 N at its tip, 2.5 mm elements, one 20-node brick through each ply): bricks 3.721 mm, our bonded pair 3.694 mm (0.7 % short, as the one shell of the stack is: 3.694 mm), a face tie on our shell 3.776 mm, CalculiX's face tie 3.793 mm (1.9 % past the bricks). The rigid tie is the nearer; CalculiX's is the softer by design, so its displacements are compared within 3 % (1.6 % on a doubler over the middle, its stresses within 0.13 % at 95 % of faces; its frequencies and buckling factors there within 1.8 and 1.3 %, inside the modes twin's 3 %).
- The offset's moment is carried: the pair pulled at the skin's mid-surface bends as the one strip under the force and the moment of its offset (the lesson of ADR-0194's recreation).

## Consequences

- A doubler, a patch over a hole, a flange laid on a skin, each drawn at its mid-surface, can be stated, solved, checked by the twin and read wall by wall: each wall's plies, largest stresses and lowest face.
- The stress where a bond ends is marked as not known from one mesh; the bond's own peel and shear are not given until an adhesive layer is (F5b).
- Bonded walls are flat and parallel for now; a curved doubler, bonded walls solved as solid layers and a wall bonded on a wall that is itself bonded on are refused with a sentence.
- Where the outline of a seam or a piece cuts only one of the two walls, those pieces are tied node to element instead (about 1 % at the usual sizes, falling as the mesh is refined), and the answer says the two were meshed apart.

## How we will know it was wrong

- A doubler's tip or a skin's strain beside a doubler differs from a solid-layer model by more than the one shell of the stack does.
- A bonded pair's reactions fail the moment balance.
- An engineer's Abaqus tie or Ansys MPC bond of the same shells gives a different answer by more than the mesh explains.
