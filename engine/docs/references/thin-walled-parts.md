# Thin-walled parts

What the check of a part read from a STEP file models and what it leaves out: the shell model of its walls, the joints between them, its supports and loads, what its strength ratio means, when a static check is not enough, and the 0° direction of its layups (ADR-0167 to ADR-0175). The part's assistant answers a question of what, why or how from these sections, and takes every number from the part's own result, never from this page (ADR-0127 amendment 1).

Status: a draft of 2026-12-04, awaiting the founder's review. Written in our own words. Each section ends with its sources. A source marked UNVERIFIED was not read at its section and page for this page, or is stated from general knowledge of the field.

The page explains a model. It gives no layup, no thickness, no load and no verdict for anyone's part.

## What a shell model of a thin part is

<!-- also: shell, shells, shell model, shell element, shell elements, surface model, mid-surface, midsurface, mid-plane, midplane, mid-thickness, thin wall, thin walls, thin-walled, how thin, thick enough, 2D, 3D, solid model, solid elements, plate theory, through the thickness, interlaminar -->

A thin wall is drawn as one surface at the middle of its thickness. The layup gives that surface its thickness and its stiffness: how it stretches, how it bends, and how stretching and bending couple, the laminate's stiffness at every point. Each ply's stress is then worked out in the ply's own plane, on its two faces.

This works because a thin wall carries its load in its own plane and in bending. A line straight through the thickness stays nearly straight, and the stress across the thickness is small beside the stress along the plies. The model therefore gives no stress between two plies, the stress that peels or shears plies apart. That stress is largest at free edges, ply drops, holes, joints and under a concentrated load, so those are the places a shell model says least about.

The thinner the wall beside its width and its length, the closer the shell model is. The part's reader calls a piece of a solid a wall only when it is at least five times as wide as it is thick, so a shell can stand for it at all; that is where a wall starts, not where the model is accurate. A thick wall, a short flange, a corner radius or a filler is a solid, and is not checked as a shell.

Sources: Laminate theory, laminate stiffness and response to loads. Finite element theory, Section 15, the mesh and the plies of a part's surfaces. The limits of the shell model are stated from general knowledge of plate and shell theory: UNVERIFIED.

## Joints between walls

<!-- also: joint, joints, joined, seam, seams, tee, T-joint, corner, junction, connection, connected, attached, skin to spar, spar to skin, rib to skin, web to skin, stiffener to skin, flange, bonded joint, adhesive, fastener, fasteners, rivet, bolt, fillet, radius filler, noodle, tied, merged, shared nodes, conforming mesh, rigid joint, modelled, modeled -->

Where two walls meet, the model cuts their surfaces along the line they meet and meshes both so they share their points along it. The two walls then move together there, in every direction and every turn. That is a rigid joint: the walls are joined as if they were one piece of material along the line, meeting at their middle surfaces.

A rigid joint leaves out what a real joint adds. There is no adhesive layer, no fastener and no hole for one, no radius at the corner and no filler in it. A bolted or riveted joint slips and bends a little, and so sheds load to the stiffer path; the model shares the load as a perfectly stiff joint would. Near the line the walls overlap or miss a little of each other's thickness, since they meet at their middles.

The joint's own strength is not checked. The bond line's shear and peel, a flange bending away, a stiffener pulling off its skin and a delamination at a tee are each worked by a method of their own. A strength ratio read beside a sharp corner of the model can grow as the mesh is made finer, so it says more about the walls a little away from the line than on it.

Sources: Finite element theory, Section 15, the mesh cut where the surfaces meet. Test methods behind a strength, bearing strength, for a fastened joint. Bonded repairs, peel stress, for a bond's peel. The behaviour of real joints is stated from general knowledge of the field: UNVERIFIED.

## Supports and loads on a part

<!-- also: support, supports, boundary condition, boundary conditions, BC, BCs, restraint, constraint, held, hold, clamp, clamped, fixed, encastre, built-in, cantilever, pin, pinned, hinged, simply supported, load, loads, force, forces, edge load, line load, point load, pressure, suction, side A, side B, which side, pushes, reaction, reactions, rigid body, limit load, ultimate load -->

A support holds an edge. A clamped edge holds every movement and every turn. A pinned edge holds every movement and lets the edge turn freely. A real fixture is neither: a root bolted to a frame turns and gives a little. A clamp is stiffer than any real fixture, so it gives a smaller deflection and larger stresses at the edge it holds than the part will see; a pin errs the other way. What a clamp does to the strength read there has a section of its own, below.

A force on an edge is spread evenly along the edges it is put on. A force at one point of a shell would put an unbounded stress under it, so a load is always spread over a length or an area. A pressure pushes on the side of a wall it names, side A or side B as the part map names them, toward the other side; a suction is a negative pressure.

The part must be held so it cannot move or turn as a whole, or no answer exists, and the solve says so. The supports' reactions are given with the answer and must balance the loads. Loads are taken as stated, with no factor added: whether they are limit loads, the largest expected in service, or ultimate loads, limit loads times the factor of safety the rules set, is for the engineer to say.

Sources: Finite element theory, Section 15, supports and loads, and the supports' reactions. Limit and ultimate loads and the factor of safety of the airworthiness rules for transport aeroplanes are 14 CFR 25.301 and 14 CFR 25.303: UNVERIFIED (not read here).

## The strength at a clamped edge or hole

<!-- also: clamped hole, held edge, held hole, wing root, less certain, uncertain, not known from this model, rigid clamp, how firmly held, singular, keeps rising with the mesh, corner of a clamp, end of a clamp -->

A strength ratio read right at a clamped edge or hole is less certain than one read away from it. The model's clamp is perfectly rigid, and a real support gives a little: how firmly it holds the part changes the stress right there. The number and the verdict are kept, with a line beside them that says so. Where it decides a design, judge it from how the part is really held, or model the part it is fixed to.

At the corner or the end of a clamped edge, and where another wall meets it, as a spar meets a skin at a wing's root, the stress has no finite value in the model: it keeps rising as the mesh is made finer. A lowest strength ratio read there is said to be not known from this model, and the lowest read away from it is given beside it.

Sources: Finite element theory, Section 20, the stress at a clamped edge.

## The first-ply strength ratio of a part

<!-- also: strength ratio, ratio, reserve factor, RF, safety factor, factor of safety, margin, margin of safety, first-ply failure, first ply failure, FPF, failure index, below 1, above 1, what does it mean, how strong, strong enough, will it break, will it fail, is it safe, ultimate strength, criterion, Tsai-Hill, maximum stress, weakest wall, lowest ratio -->

The check gives each wall its lowest strength ratio: the factor on all the loads together at which the first ply of that wall reaches its strength by the criterion chosen, maximum stress or Tsai-Hill. The model is linear, so every stress grows in step with the loads, and the ratio is a factor on the loads as stated. A ratio of one means the loads as stated just bring the first ply to its strength. A ratio of two means twice those loads would. Below one, a ply fails under the loads as stated. The failure index is one over the ratio.

The ratio is not the part's strength. The first ply to fail usually cracks in its matrix, often a ply at 90° or 45° to the load, and the part goes on carrying more. Nor is it a verdict. It rests on the strengths in the material record, which may be mean values or basis values, at the environment they were tested in; on the loads, limit or ultimate; and on a model that leaves out buckling, fatigue, impact, the joints' own strength and the stress between plies. The margin of safety in the usual sense is the ratio less one, when the ratio is taken on ultimate loads with design values for the strengths.

The ratio is read on each ply's faces at points a little inside each element, and at a free or a clamped edge at the edge itself. Beside the end or the corner of a clamped edge, a sharp corner, a joint or a load on a short length, it depends on the mesh, and the wall's lowest ratio may sit there for that reason alone.

Sources: Laminate theory, failure, the strength ratio of a ply by each criterion. Finite element theory, Section 15, the stress on a ply's faces and its strength ratio. Allowables and design values, mean, B-basis and A-basis, and design values and the margin of safety. FAA AC 20-107B, paragraph 7.a(2) (p. 8), margins shown with design values that include the environment.

## When a static check is not enough

<!-- also: static, linear, linear static, include, included, not included, not checked, leaves out, limitations, what else, other checks, nonlinear, dynamic -->

The part's check is linear and static. The loads come on slowly and once, the shape barely changes under them, and every stress grows in step with the loads. A strength ratio from it says nothing of what that leaves out: buckling, large displacement, fatigue, impact, heat and moisture, vibration and crash. One of these is looked at beside the answer: the lowest factor on the loads that buckles the part is found and set against the load its plies carry, and the answer leads with it where it comes first.

Sources: each part below names its own. Finite element theory, Section 15, what it leaves out.

### Buckling

<!-- also: buckling, buckle, buckles, buckled, stability, unstable, instability, wrinkling, crippling, knockdown factor, skin buckling, web buckling, panel buckling, bow out -->

A thin wall in compression or in shear can bow out sideways at a load far below the one that breaks its plies, and its plies' strength does not show it: a wall can show a strength ratio well above one and still buckle. So the check also finds the lowest factor on the loads that buckles the part as drawn, and says whether that comes before its first ply fails; ask for the load it buckles at to have the factor refined until it settles and checked by a second solver. A skin in compression, a web in shear and a long thin flange are the walls to check for it.

Thin curved shells are sensitive to small departures from their drawn shape and buckle below what the classical formulas predict, which is why their design uses knockdown factors. ±45° plies on the outside raise a wall's resistance to buckling in shear and compression.

Sources: Laminate theory, plate buckling, for a flat plate. MIL-HDBK-17-3F, Volume 3 (2002), public release: 90° and ±45° plies towards the outside where buckling is critical, section 12.3.1 lesson A-14 (p. 12-12). NASA SP-8007, Buckling of thin-walled circular cylinders (public), on knockdown factors for imperfect shells: UNVERIFIED (not read here).

### Large displacement

<!-- also: large displacement, large displacements, large deflection, big deflection, deflects a lot, geometric nonlinearity, nonlinear geometry, membrane, stiffening, softening -->

When a wall deflects by about its own thickness or more, its shape changes the answer. A plate under pressure stiffens as it stretches like a membrane, and a compressed wall softens. The linear answer is then wrong in a way the answer itself does not show, so a large deflection in the result is a sign to check it with its shape followed.

Sources: Finite element theory, Section 14, a plate followed as its shape changes. Stated from general knowledge of the field: UNVERIFIED.

### Fatigue, impact and the environment

<!-- also: fatigue, cyclic, cycles, repeated loads, durability, impact, dent, damage, damage tolerance, barely visible, BVID, compression after impact, temperature, thermal, heat, moisture, hot wet, creep, vibration, frequency, natural frequency, modes, resonance, flutter, crash -->

Repeated loads grow matrix cracks and delaminations at joints, ply drops and holes. A blow from a dropped tool can leave a delamination with little mark on the surface and lower the compressive strength a lot, so designs limit their strains to carry the loads with damage the inspections may miss. Heat and moisture lower the strengths that the matrix governs. Vibration, flutter and crash loads are not in a static check at all.

Sources: FAA AC 20-107B, paragraph 6.g (p. 7), limiting design strains for impact damage, and paragraph 7.f (p. 10), damage up to what the planned inspection can find. Allowables and design values, environment: hot, wet and cold. Fatigue and vibration are stated from general knowledge of the field: UNVERIFIED.

## Choosing a part's 0° direction

<!-- also: 0 degree direction, 0 degrees, zero degree, zero degrees, 0°, fibre direction, fiber direction, fibre angle, ply angle, ply angles, orientation, material orientation, material axes, which way the fibres run, reference direction, rosette, angles measured from, along the span, layup direction, curved wall, rotate the layup -->

A layup's angles are counted on each wall from one direction, its 0° direction. A ply at 45° turns 45° from it about the wall's normal out of side A, the side the part map names. The same plies with another 0° direction are another laminate, with other stiffnesses and other stresses.

The usual choice puts 0° along the main load: the span of a wing or a beam, the length of a stiffener, a spar cap or a strut. The 0° plies then carry the main tension and compression, ±45° plies the shear of a web or a twisted box, and 90° plies the load across. With no direction named, the part takes its own rule: 0° along its longest axis, and on a flat wall that stands across that axis, such as a rib, along the wall's own length.

On a curved wall the 0° direction is laid flat onto the wall at every point. A direction almost square to the wall gives no fibre direction there and is refused. The answer names the ply and its angle where each wall's lowest ratio lies, which shows whether the plies carry the load the way the 0° direction meant.

Sources: Laminate theory, rotation of a ply's stiffness. Finite element theory, Section 15, the fibre directions. Design rules for laminates, spar caps and webs.
