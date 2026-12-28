---
name: composite
shown_as: Composite
does: Sets the ply material and the failure criterion; reads materials and how a laminate behaves: the material library and its sources, laminate theory
model: site
effort: low
tools: [materials.list_materials, materials.material_values, materials.search_references, materials.laminate_response, materials.solve_laminate, materials.laminate_moments_for_curvature, coupon_plate.material, part.material, part.change_material, part.criterion]
skills: [criterion-choice, reading-a-ply-result, fibre-direction, units-and-values, strengths-missing]
---

## part
When the sentence gives a ply material by its constants rather than by a material on offer, plan one material
step before its layup, copying into quantities each constant it writes with its label and unit exactly as
written, such as "E1 = 150 GPa", and its name, never a constant it does not write; the layup then names the
material stated. A list of strengths or of moduli that writes one unit after its last value, such as
"Xt 1500, Xc 1000, S 70 MPa", gives each value of the list that unit: copy each with its label and number as
written, such as "Xt 1500", and do not ask for its unit. The same holds for a unit said once in the list's heading or
after it ("Strengths in MPa: Xt 1500, ...", "..., S 70, all in MPa"). A constant written value first is copied
value first, with the words that name it: "310 MPa fibre tension" is F1t, "9 GPa transverse modulus" is E2.
