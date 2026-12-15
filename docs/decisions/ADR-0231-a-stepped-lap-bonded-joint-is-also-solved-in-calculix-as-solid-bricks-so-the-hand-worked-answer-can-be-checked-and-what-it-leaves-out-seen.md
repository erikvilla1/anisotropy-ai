# ADR-0231: A stepped-lap bonded joint is also solved in CalculiX as solid bricks, so the hand-worked answer can be checked and what it leaves out seen

- Status: Proposed
- Date: 2026-12-15
- Decided by: Founder, 2026-12-15 ("yes please" to a finite element check of the joint's hand answer; "I think engineers and investors and AI companies would like a 3D model of this, the mesh doesn't have to be millions of elements"; "now build the plan with the slices"). The model's form, supports, mesh rule and checks are the drafter's | Drafted by: Claude Code
- Related: [ADR-0184](ADR-0184-a-bonded-joint-is-an-analysis-of-its-own-worked-by-hand-on-the-stepped-laps-shear-lag-model-two-adherends-of-any-material-steps-of-their-own-and-each-adhesive-answered.md), [ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md), [ADR-0194](ADR-0194-a-bonded-single-lap-joint-is-solved-in-calculix-as-two-shells-tied-through-a-solid-adhesive-followed-as-it-turns-with-peel-and-shear-read-along-the-bond.md), [ADR-0003](ADR-0003-reject-invalid-input.md), `fea/src/anisotropy_fea/joint_solid.py`, `fea/tests/test_joint_solid.py`, `fea/docs/theory.md` Section 24
- Area: fea

## Context

- The bonded joint's page (ADR-0184) answers a stepped lap by hand on the shear-lag model: the adhesive only shears, evenly through its thickness, and the adherends only stretch. The page says first what that leaves out: peel, bending, yielding, the stress peaks at the bondline's ends and anything across the width.
- The page has no finite element model. Its assistant can describe the joint and answer from the hand result, and cannot check that result against anything.
- The single-lap model of ADR-0194 is two shells and one flat adhesive layer. A stepped lap's adherends change thickness step by step, which a shell on one mid-surface does not hold.
- The founder asked for a finite element check the product's assistant can run on its own joint answer, as a model in three dimensions that an engineer can look at, of tens of thousands of elements at most.

## Options considered

1. A plane-strain slice through the joint's thickness. Cheapest, and the hand model has nothing across the width either. Rejected by the founder: it is not the model an engineer expects to see, and it cannot show the free edges.
2. Shells for the adherends with a solid adhesive, as ADR-0194. Rejected: every step would need its own shell and offset, and the ply ends at the risers have no place in it.
3. Solid bricks throughout on one structured lattice, three regions sharing nodes. Chosen: the steps, the bondline and the open step faces are exact in it, the bond needs no tie, and a strip of the joint's width is 5,000 to 30,000 bricks.

## Decision

- `anisotropy_fea.joint_solid` builds the joint a table of ADR-0184 states, for one of its adhesives and a load per unit width, as a strip of a stated width in twenty-node bricks with reduced integration: the load-out adherend from its lower face, the adhesive on every tread with a stated number of bricks through it, and the load-in adherend above, each adherend running on alone beyond the joint. The regions share their nodes.
- A ply end stops one bondline's thickness short of the riser it faces. The step faces carry nothing, as in the hand model.
- The load-out adherend's lower face is held through the thickness: half of a joint that is the same on both sides, or one backed against bending. Its far end face is held along the joint. The load-in adherend's end face is pulled by a uniform traction.
- Bricks are a stated length at both ends of every step and grow from there; the adhesive's thickness when the length is not stated.
- The answer is the held end's force and, column by column along the bond, the shear and peel averaged through the bondline and across the width with the extremes at any point, the largest of each in the adhesive, and how nearly the bond's shear adds up to the load.
- The table states no Poisson's ratio, so each of the three is an input of this model and none is guessed (ADR-0003). A joint whose load-out adherend thins along it, or whose step states a modulus of its own, is refused in words until it can be built.
- This is the solver piece only. Nothing a customer sees changes: the switch that reproduces the hand model's assumptions, the rule for when the values have settled, the assistant's step and the page's view follow as their own changes.

## Why (evidence)

- `fea/tests/test_joint_solid.py`, 16 tests, on a made-up joint of three steps: the held end carries the load to 1e-6; the bond's mean shear adds up to the load within 4 %; inside every step the shear is the hand-worked answer's within 5 % of the largest hand shear; peel is largest at a step's end; a mesh twice as fine leaves the shear inside the steps within 3 %.
- The solve of that joint's coarse mesh (1,112 bricks) takes under a second and a finer one (5,424 bricks) nine seconds on one thread.
- No evidence yet that the largest value at a point settles: at a square corner it rises with refinement, which the settle rule to come must report.

## Consequences

- The joint's hand answer has an independent model to be checked against, built from the same table.
- The model depends on CalculiX with the SPOOLES solver on one thread; the brick count is capped at 40,000.
- Adherends are one isotropic material each. A laminate adherend ply by ply needs its own change.

## How we will know it was wrong

- The bond's shear fails to add up to the load within 5 % on a joint the model accepts, or the held end's force is not the load.
- Inside a long step, away from both ends, the shear differs from the hand answer by more than a tenth of the largest hand shear on a joint with stiff adherends, where the hand model's assumptions hold.
