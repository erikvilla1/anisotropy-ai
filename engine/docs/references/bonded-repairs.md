# Bonded repairs

How a bonded patch takes up load, why its numbers move as they do when a repair is changed, and what the repair's page does and does not say (ADR-0130, ADR-0131, ADR-0132, ADR-0136, ADR-0140, ADR-0141). The repair's assistant answers a question of why, how or what a thing is from these sections, and takes every number from the repair's own report, its solved slice, its followed bond or the repair carried with its plies damaging, never from this page.

Status: a draft of 2026-11-21, with the two sections on the followed bond added on 2026-11-24 and the section on the plies' damage on 2026-11-25, awaiting the founder's review. Written in our own words. Each section ends with its sources. The three NASA contractor reports of Hart-Smith (1973) are public and were found in NASA's report server under the numbers given; a source marked UNVERIFIED was seen only in a search excerpt or is stated from general knowledge of the field, not read at its section and page.

The page explains a model. The hand calculation is elastic and holds shear in the adhesive only; the solved slice is elastic and adds the peel stress and every ply's stresses; the followed bond lets the adhesive soften and part while every ply stays elastic; the repair carried until it cannot hold the load lets the plies break and crack as well. None of the four gives the repair's strength.

## Why the shear stress peaks at the ends of a step

<!-- also: shear lag, stress concentration, peak shear, largest shear, highest, end of the step, ends, edge, why at the end, where is the shear, middle of the step, trough, load transfer -->

The adhesive moves load from the laminate into the patch. It can only do that where the two stretch by different amounts, since the adhesive shears by the difference of their displacements. At the end of a step one side has just changed: a ply has ended, so the stack on that side is suddenly less stiff and stretches more than the stack across the bondline. The difference is largest right there, and so is the adhesive's shear stress.

Moving into the step, the load passed across evens the two strains out, and the shear stress falls away. In the model it falls like a hanging chain between the two ends: high at each end, low in the middle. That is why the largest value is always at an end of a step and never inside one, and why the page names the step and the end with the number.

How quickly the stress falls away is set by one length, which grows with the adhesive's thickness and with the stiffness of the two stacks, and shrinks as the adhesive's shear modulus rises. A stiff, thin adhesive between soft stacks moves its load over a very short distance at each end.

Sources: Laminate theory, stepped lap bond. Volkersen, O. (1938), Luftfahrtforschung 15, from p. 41: the shear-lag model of a lap, in which the adherends only stretch and the adhesive only shears. Hart-Smith, L. J. (1973), Adhesive-bonded scarf and stepped-lap joints, NASA CR-112237, public release: the model applied step by step.

## Why a longer step stops helping

<!-- also: step length, longer step, long step, overlap length, longer overlap, how long should a step be, plateau, flat, levels off, no longer changes, stops mattering, short step, minimum step length -->

A step moves its load near its two ends, over a short length set by the adhesive and the two stacks it joins. Once a step is several of those lengths long, its middle carries almost no shear, and the two ends no longer feel each other. Making the step longer then only makes the quiet middle longer: the stresses at the ends stay as they were, and so does the load at which the adhesive reaches its elastic limit. A sweep of the step length shows it as a curve that rises and goes flat, and the page says from which value on it stays within one percent.

A shorter step than that does raise the peak, because the two ends overlap and the middle is still loaded.

This is the elastic model's answer, and it is not a rule for choosing a step length. A repair is given longer steps than the model asks for, for reasons the model does not hold: the adhesive yields at the ends before it fails and needs room to do so; a lightly loaded middle resists creep under a sustained load; a step cut by hand is never exactly its drawn length; and a bond may hold a flaw. The step length of a real repair comes from the repair's design data or the structure's repair manual.

Sources: Laminate theory, stepped lap bond. Hart-Smith, L. J. (1973), Adhesive-bonded double-lap joints, NASA CR-112235, public release: beyond a certain overlap the strength of a lap between uniform adherends no longer grows. The reasons of practice in the last paragraph are stated from general knowledge of the field: UNVERIFIED.

## Why more steps lower the peak

<!-- also: number of steps, how many steps, more steps, fewer steps, one step, plies per step, ply per step, regroup, stiffness jump, scarf, taper, more steps lower the shear, steps and shear -->

Each end of a step is a place where a ply, or a group of plies, ends. The load the adhesive must move there grows with the jump in stiffness: how much the stack on one side changes at that end. Cut the same plies in more steps, with fewer plies ending at each, and every jump is smaller. The same total load crosses the bondline, but it is handed over at more places, a little at each, and the largest shear stress falls.

One step with every ply ending together is the bluntest case. One ply a step is the gentlest a stepped repair can be. A scarf, a smooth taper with no ledges, is where ever more and ever shorter steps lead, which is why a stepped lap behaves partly like a scarf and partly like a plain lap.

More steps also make the repair wider, since each step adds a ledge all round, so more sound laminate is cut away. That is the trade a sweep of the number of steps shows.

Sources: Laminate theory, stepped lap bond and stepped patch repair. Hart-Smith, L. J. (1973), Adhesive-bonded scarf and stepped-lap joints, NASA CR-112237, public release: the stepped lap between the scarf joint and the double lap.

## Why a thicker bondline lowers the peak shear

<!-- also: bondline thickness, adhesive thickness, glue line, thicker adhesive, thinner adhesive, thick bondline, thin bondline, bond line -->

The adhesive's shear stress is its shear modulus times its shear strain, and the strain is the difference of the two stacks' displacements divided by the adhesive's thickness. A thicker layer shears less for the same difference, so it is a softer spring between the two. A softer spring spreads the handing over of load along a longer stretch of each step, and the peak at the ends falls. In the model the peak falls roughly with the square root of the thickness.

The model stops there, and practice does not follow it far. A thick bondline is harder to make without voids, it bends the load path more and so raises the peel stress, and adhesives are qualified at the thickness they are tested at. A bondline thicker than the plies of one step is refused by the repair's reader, since the slice's ledges could not be drawn.

Sources: Laminate theory, stepped lap bond. The limits of practice are stated from general knowledge of the field: UNVERIFIED.

## Peel stress

<!-- also: peel, peeling, through the thickness, through-thickness, normal stress, cleavage, lifts, edge of the patch, tip of the patch, bending, eccentric, no peel in the hand calculation, peel by hand, hand calculation has no peel, why no peel -->

Peel is the adhesive pulled apart across its thickness, not sheared along it. It arises because the load does not run in a straight line through a repair: it steps from the laminate up into the patch, and that offset bends the patch and the laminate. The bending pulls the bondline open near the ends of the patch and of each step. Adhesives carry far less in peel than in shear, and so does a laminate between its plies, so a bond can open in peel at a load the shear stress alone would allow.

The hand calculation has no peel stress: its adherends only stretch and its adhesive only shears. The solved slice does, and reports the largest peel stress and where it is, as a mean over a small square of adhesive, since the stress at a sharp corner of the model grows without limit as the mesh is refined. Where the adhesive's peel strength is stated, the slice also gives the load at which the peel stress reaches it, and says which comes first.

Thin ends lower peel: plies that end one at a time, a patch whose outer plies are its shortest, and cover plies that end alone on the laminate.

Sources: Finite element theory, the repair's slice, what is read back. Goland, M. and Reissner, E. (1944), The stresses in cemented joints, Journal of Applied Mechanics 11, pp. A17 to A27: the bending of a lap whose load path is offset, and the stress across the bond it brings. MIL-HDBK-17-3F, Volume 3 (2002), public release, Chapter 6, adhesive joints: tapering the adherends to lower peel; seen in a search excerpt: UNVERIFIED.

## The load at the adhesive's elastic limit is not the strength

<!-- also: strength, strong enough, failure load, ultimate, how strong, will it fail, fail, break, yield, plastic, ductile, capacity, margin, margin of safety, safe, allowable, restore, restores, design load, limit load, elastic limit -->

The model is linear, so every stress grows in step with the load. The load at the adhesive's elastic limit is the applied load times the adhesive's shear strength over the largest shear stress: the load at which the most stressed point of the bondline first reaches the stress the adhesive yields at.

That is where yielding starts, not where the bond fails. A structural adhesive is ductile in shear. Past its elastic limit the end of the step goes on straining at about the same stress, the yielded zone spreads inward, and the bond keeps taking more load until the adhesive at the end has no strain left to give. The failure load of the bond is therefore higher than this number, and it depends on the adhesive's strain to failure, which the elastic model does not hold.

Nor is the adhesive's shear the only way a repair can fail. The bond can open in peel, a ply of the patch or the laminate can fail, and the laminate can fail between its plies at a ledge. The solved slice reports which of the limits the repair states is reached first as the load grows.

So the page gives the largest bondline shear, the load at the adhesive's elastic limit and what comes first in the slice, and no strength, verdict or margin. A sweep's pick is worded the same way: the adhesive is still elastic at the load named.

Sources: Laminate theory, stepped lap bond. Hart-Smith, L. J. (1973), Adhesive-bonded double-lap joints, NASA CR-112235, public release: the strength of a bond whose adhesive yields, from its elastic and plastic shear strains.

## Cover plies

<!-- also: cover ply, overply, over-ply, extra ply, extra plies, sealing ply, cover overlap, overlap of the cover, doubler -->

Cover plies are laid over a flush patch and run past the repair's edge onto the sound laminate by the cover's overlap. They close the top of the bondline against the weather and against handling, and they give the load a first, gentle step into the repair: under the overlap only the thin cover is bonded to the whole laminate, so little load moves there.

In the model the overlap is one more step of the lap, the outermost. Its end on the laminate is a thin end, which keeps the shear there low, but it is also where the cover lifts: in the example repair the slice finds its largest peel stress in the adhesive under the cover plies. A longer overlap moves that end outward and makes the repair wider. In the hand calculation of the example repair it does not change the largest shear at all over the range a sweep tries, since that peak sits on the ledges and not under the cover.

A patch bonded on top of the laminate has no cover plies in the repair's description.

Sources: Laminate theory, stepped patch repair. Finite element theory, the repair's slice. What cover plies are for in practice is stated from general knowledge of the field: UNVERIFIED.

## Flush and external patches

<!-- also: flush, flush repair, external patch, patch on top, bonded on top, doubler, scarf repair, stepped repair, which kind, kind of repair, hole -->

A flush repair cuts the damage out in steps and lays the patch into the cut, ply for ply, so the surface is restored and each patch ply sits level with the laminate ply it replaces. The load passes across the ledges with only a small offset, so bending and peel stay low. It is the repair for a surface that must stay smooth and for a laminate that carries real load, and it costs the most sound material and work.

An external patch is made flat and bonded on top, over a hole cut through the damage. Nothing is cut in steps; the patch's own plies end in steps on its outside, longest on the bondline. It is quicker and removes less, but the whole load must climb out of the laminate into a patch that sits above it. That offset bends the patch and raises the peel stress at its edges, and beside the hole the laminate carries nothing.

In the description the two differ in what is stated. A flush patch takes the angles of the plies removed unless its own layup is listed; an external patch's layup is always listed, from the laminate upward, with its overlap past the hole's edge.

Sources: Laminate theory, stepped patch repair. Goland, M. and Reissner, E. (1944), The stresses in cemented joints, Journal of Applied Mechanics 11, pp. A17 to A27: the bending an offset load path brings. Where each kind is used is stated from general knowledge of the field: UNVERIFIED.

## A patch as stiff as the laminate

<!-- also: stiffness, patch stiffness, stiffness of the patch, laminate stiffness, same stiffness, need the same stiffness, stiffness match, stiffness mismatch, matching, match the laminate, as stiff as, stiff patch, soft patch, stiffer, softer, patch layup, patch angles, own layup, imbalance, unbalanced, balanced -->

A bond works best when the two sides stretch alike. Where the patch and the laminate under it are equally stiff, the two ends of a step share its load evenly. Where one is stiffer, the load crowds to one end, the end where the softer side carries the most, and the peak there rises above what an even bond would see.

A flush patch that takes the angles of the plies removed puts back, ledge by ledge, the stiffness that was cut away, which is the even case. A patch with its own layup, softer or stiffer than what it replaces, shifts the peak. A much stiffer patch also draws load toward the repair from the laminate around it, which the slice, one line through the repair, does not see.

A ply at an angle counts in these stiffnesses for what it carries inside the bonded stack, held from shearing by the plies around it, not for what it would carry alone.

Sources: Laminate theory, stepped patch repair. Hart-Smith, L. J. (1973), Adhesive-bonded double-lap joints, NASA CR-112235, public release: the loss a stiffness imbalance between the adherends brings. That a stiffer patch draws load from the laminate around it is stated from general knowledge of the field: UNVERIFIED.

## The hand calculation and the solved slice

<!-- also: hand calculation, by hand, how does the hand calculation work, how is it calculated, solved slice, slice, finite element, two answers, two numbers, differ, different, difference between the two, which is right, why is the slice lower, lower than by hand, agree -->

The page gives two answers for one repair. The hand calculation treats the bond as a row of steps. On each step the patch's plies and the laminate's plies are two bars that only stretch, each straining alike through its thickness, and the adhesive between them only shears. That is solved exactly, step by step, in a fraction of a second. It gives the shear stress along the whole bondline, its largest value and where, and the force the patch has taken up at the end of each step.

The solved slice is a cut through the repair's middle, with every ply and every layer of adhesive modelled in its thickness. There the plies can also shear through their thickness and the patch can bend, which two bars cannot. That spreads the handing over of load, and in both example repairs the slice's largest shear stress is lower than the hand calculation's. The slice also brings what the hand calculation has none of: the peel stress, and each ply's own stresses.

Where the two agree, as on the force in the patch at each step, each is a check on the other. Where they differ, the slice holds more of the physics, and the hand calculation is the one that is worked again at every change. Both are elastic, and neither gives the repair's strength.

Sources: Laminate theory, stepped lap bond. Finite element theory, the repair's slice against the hand calculation.

## What a sweep and its pick mean

<!-- also: sweep, smallest repair, pick, picked, optimise, optimize, best, best step length, vary, range, try values, compare values, table of values, what if -->

A sweep changes one quantity of the repair over a range, the step length, the number of steps the same plies are cut in, the bondline's thickness or an overlap, and works the whole repair by hand at every value. Each row is a complete repair: its width, its largest bondline shear and where, and the load at its adhesive's elastic limit. Values the repair cannot take are listed as refused, with the reason.

With a load named, the sweep marks the rows whose adhesive is still elastic at that load, and picks the smallest repair among them: the narrowest, and among equally wide ones the nearest to the repair as it stands. The pick is then solved as a slice, which adds the peel stress and the plies, and the page says whether the slice holds it: whether the first limit reached there is at or above the load named.

The pick is not a strength and not a design. It is the smallest repair in that table for which this elastic model finds no yielding of the adhesive at that load. For the step length in particular the model can pick a step far shorter than any repair is given, since it leaves out why steps are made long: room for the adhesive to yield, a step that is never cut exactly to its drawn length, and a bond that may hold a flaw.

Sources: Laminate theory, stepped lap bond and stepped patch repair. Finite element theory, the repair's slice.

## How a bond softens and lets go

<!-- also: soften, softens, softening, lets go, let go, letting go, debond, debonding, disbond, come off, comes off, detach, part, parted, parts, progressive failure, progressive damage, damage, cohesive, cohesive zone, traction separation, follow the bond, followed bond, bond followed, why does the load keep rising, keeps carrying, after it softens, first softens, unzip, peak load, snap back, pressed together, not the strength of the repair -->

The elastic models stop where the adhesive first reaches its strength. A followed bond goes on. Each point of the bond is given a simple law between the stress it carries and how far its two faces have moved apart or slid: the stress rises in a straight line up to the adhesive's strength, then falls in a straight line to nothing as the faces move further, and from there the point has parted and carries no more. A point that has begun to fall is softening. It never heals: unloaded, it comes back along a softer line, not the one it went up.

The first point reaches its strength at a low load, usually at the end of a step, where the elastic stress peaks. That is the load at which the bond first softens, and nothing lets go there. The softening point still carries most of its stress, and the points next to it take up what it sheds. As the load grows the softening zone spreads along the bond from the ends of the steps. The load keeps rising for as long as the bond still has unsoftened length to pass load to. It peaks when the softening zones have spread so far that any further movement sheds more than the rest can take up. That peak is the load at which the bond lets go in the model. Past it the bond parts for good and the load it can hold falls, so the run is followed by the energy the bond spends, not by the load, which lets it pass the peak and go on.

Peel and shear act together. A point starts to soften when its peel stress and its shear stress, each as a share of its own strength and squared, add to one, so a point pulled open softens at a lower shear stress. A point pressed together carries the pressure without damage and softens by its shear alone.

What the answer is not: every ply stays elastic in this run, so a ply that would break first, or a laminate that would split between its plies at a ledge, is not seen. The load at which the bond lets go is the bond's own answer in a model whose plies cannot fail, and it moves with the strengths and fracture energies stated. It is not the repair's strength. The solved slice says at what load the first ply reaches a strength, and the page sets the two loads side by side.

Sources: Finite element theory, a bond followed to failure. Camanho, P. P. and Dávila, C. G. (2002), Mixed-mode decohesion finite elements for the simulation of delamination in composite materials, NASA/TM-2002-211737, public release: the law that rises to a strength and falls to nothing, with the stresses squared for its start and the energies summed for its end; not read at its section and page: UNVERIFIED. Gutiérrez, M. A. (2004), Energy release control for numerical simulations of failure in quasi-brittle solids, Communications in Numerical Methods in Engineering 20, pp. 19 to 29: following a run by the energy spent; not read at its section and page: UNVERIFIED.

## Fracture energy

<!-- also: fracture energy, fracture toughness, toughness, energy, energies, critical energy release rate, energy release rate, gic, giic, g1c, g2c, mode i, mode ii, mode 1, mode 2, opening mode, sliding mode, n/mm, kj/m2, j/m2, in-lb/in2, what is fracture energy, where do i get the fracture energy, which energy matters, six numbers, what the bond needs, dcb, enf, double cantilever beam, end notched flexure -->

The fracture energy of an adhesive is the energy it takes to part a unit area of the bond, from whole to open. It is a property measured in a test, separate from the strength: the strength says at what stress a point starts to give, and the fracture energy says how much work it then takes to finish parting it. In the bond's law it is the area under the line that rises to the strength and falls to nothing, so a tougher adhesive of the same strength goes on carrying stress over a longer movement before it parts.

An adhesive has two: one for being pulled open, which is called peel or mode I, and one for being slid, which is called shear or mode II. The shear value is usually several times the peel value. Where a point of the bond is loaded both ways, it parts when the share of each energy spent adds to one.

The unit is a force per length, since an energy per area is the same thing: 1 N/mm is 1 kJ/m². That is the same unit the page uses for the load per unit width, and the two are different things.

To follow a bond the repair states six numbers for its adhesive: the shear modulus and Poisson's ratio, which the elastic models already use, the shear strength and the peel strength, and the two fracture energies. The energies come from the adhesive's own fracture tests, for the bondline thickness, surface preparation, temperature and moisture of the repair, since each of those moves them. A value taken from another adhesive or another thickness gives an answer for that other bond.

Which matters more depends on the size of the softening zone against the length of the bond. Where the zone is short against the bond, the load at which the bond lets go follows the energies and hardly notices the strengths. Where the zone would be as long as the bond, the whole bond reaches its strength before any of it parts, and the load follows the strengths. A stepped repair with short steps sits between the two, so both are stated.

Sources: Finite element theory, a bond followed to failure. ASTM D5528, the double cantilever beam test for the opening mode, and ASTM D7905, the end-notched flexure test for the sliding mode: both are written for laminates and are named here as the kind of test, not read: UNVERIFIED. That the shear value is usually several times the peel value, and what moves the energies, are stated from general knowledge of the field: UNVERIFIED.

## How the plies damage and what the load a repair carries means

<!-- also: ply damage, plies damage, plies damaging, damage in the plies, fibre break, fiber break, fibres break, fibers break, broken across the fibres, matrix crack, matrix cracks, matrix cracking, cracked along the fibres, transverse crack, transverse cracking, why do the 90 plies crack first, 90 degree plies, crack band, largest load, maximum load, max load, ultimate load, failure load, collapse load, load it carries, carries, carry the repair, cannot hold, does not hold, holds, between two loads, bracket, what gives, hashin, damage evolution, ply fracture energy, fracture energy of a ply, finer mesh, why does the load move with the mesh, mesh dependence, element length, first ply failure is not the end, after first ply failure, delamination, not the strength of the repair -->

The followed bond keeps every ply whole. This run lets the plies fail too, in the same slice. A ply can fail in two ways. It can break across its fibres, where the stress along the fibres reaches the ply's strength that way, pulled or pressed. Or it can crack along its fibres, through the matrix, where the stress across the fibres and the shear together reach their strengths. Each works as the bond's law does: the ply carries its stress up to the strength, then sheds it in a straight line as it stretches further, and the work that takes, per unit area of crack, is that crack's fracture energy. So a ply material states four energies beside its strengths: a fibre break pulled and pressed, a matrix crack opened and slid. A crack pressed shut still carries the pressure.

Cracks along the fibres come early and cost little. In a laminate pulled along its 0° plies the 90° plies have their weak direction along the load, so they crack at a small share of the load the fibres can take, and the 0° plies pick up what they shed. That is why the load at which the first ply reaches a strength, in the solved slice, sits far below the load the slice carries here: the first crack is the start of the damage, and the laminate goes on carrying on its fibres. The slice runs out when fibres break and the plies beside them cannot take what is shed, or when the bond parts.

The answer is two loads. The run holds a load and lets the damage grow until it stops; if it stops, the slice carries that load. It raises the load and tries again, and closes in until the largest load held and the smallest not held are half a percent apart. The load the repair carries in this model lies between the two. Beside them the page says what had failed at the largest load held: the length of bond past its strength, the count of ply elements broken or cracked, and where the worst is.

The mesh matters more here than in the elastic models. A crack softens in a band one element wide, and the energy it spends is held fixed by letting a longer element soften over less strain. An element that is too long cannot soften at all, so the fracture energies set how short the elements must be, and the run makes its own mesh to suit. The page carries the repair on one mesh, and on a finer one when asked; the load is to be read with how far it moved between the two. The count of cracked elements grows with the mesh and is no measure of anything by itself.

What the answer is not: plies parting from each other, which is called delamination, are not followed, so a laminate that splits between its plies at a ledge is not seen. A ply crushed across its fibres is not followed. Cracks along the fibres go on multiplying in the model where a real laminate's stop. The slice is still held flat, with its cut faces carrying nothing and no load flowing round the repair. And the load follows the strengths and the four energies stated, which are harder to measure than a strength. It is the load this model carries, not the repair's strength; no test of a repair has been compared with it.

Sources: Finite element theory, a repair's plies damaged beside its bond. Bažant, Z. P. and Oh, B. H. (1983), Crack band theory for fracture of concrete, Materials and Structures 16, pp. 155 to 177: the band whose width sets the strain over which a crack softens; not read at its section and page: UNVERIFIED. Hashin, Z. (1980), Failure criteria for unidirectional fiber composites, Journal of Applied Mechanics 47, pp. 329 to 334: a ply's failure split into a fibre mode and a matrix mode; named as the idea, not read: UNVERIFIED. That cracks along the fibres come first in the plies across the load and the laminate carries on is stated from general knowledge of the field: UNVERIFIED.
