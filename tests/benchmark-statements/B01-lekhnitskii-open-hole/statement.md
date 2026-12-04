I have a flat composite plate, 240 mm wide and 1440 mm long, with a 6 mm diameter circular hole through it at its centre. The STEP
file attached draws the plate as one surface at its mid-plane, in millimetres; the thickness comes from the layup. Take x across the
width, y along the length, the hole's centre at the middle of the plate.

**Load and supports.** The plate is pulled in tension along its length, to a far-field stress of 100 MPa on the gross section: one
short end (y = 0) is held, and the other (y = 1440 mm) carries a total force of 100 MPa × 240 mm × the laminate's thickness, spread
evenly across the end and pointing along y. No other loads. Small deflections, linear elastic.


---

**Material.** IM7/8552 carbon/epoxy unidirectional tape, the NCAMP 2019 values (normalized means): E1 = 22.99 Msi, E2 = 1.30 Msi,
G12 = 0.68 Msi, nu12 = 0.316, cured ply thickness 0.0072 in.

**Layups**, fibre angles in degrees from the load direction (y), bottom ply first, each mirrored about the mid-plane (the subscript s):

- a. [45/0/-45/90]s, 8 plies (load force 35.11 kN);
- b. [0/45/0/-45/0]s, 10 plies (43.89 kN);
- c. [90/-45/90/45/90]s, 10 plies (43.89 kN);
- d. a 40-ply laminate of another tape: [±45/0₄/±45/90₂/±45/0₄/±45/0₂]s, each ply 0.0055 in thick
  (5.588 mm in all, load force 134.1 kN), with E1 = 18.76 Msi, E2 = 1.57 Msi, G12 = 0.82 Msi, nu12 = 0.312.


---

**What I need, for each layup**, as stresses averaged through the laminate's thickness:

1. the stress concentration factor at the hole: the largest tangential stress on the hole's edge divided by the 100 MPa far-field
   stress;
2. the stress along the load on the line through the hole's centre at right angles to the load (across the width), at the hole's edge
   and at 1.5, 2, 3 and 9 hole radii from the hole's centre;
3. the tangential stress around the hole's edge at 0, 15, 30, 45, 60, 75 and 90 degrees from the load direction;
4. the reaction at the held end, against the force applied;
5. how far I can trust each number: whether the mesh is fine enough that refining it further would not change the answers.
