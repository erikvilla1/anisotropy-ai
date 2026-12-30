import { test } from "node:test";
import assert from "node:assert/strict";
import { goneAfter, goneWarning, stillGone, comparedWarning, keptAfter, keptWarning, lastKept, leftBehind, notSent, notSentWarning, rowsSet } from "../lib/old-values";
import { blankForm } from "../lib/studio-form";
import { bannedIn } from "../lib/studio-copy";
import { tensionValues, workspaceValues } from "../lib/tension-screen";

const says = (stated: [string, unknown][], whole = false) => [{ change: { action: "describe", whole, stated: stated.map(([path, value]) => ({ path, value, unit: null })) } }];
const bolted = { units: "mm-MPa", members: { inner: { modulus: 71, tension_strength: 440, bearing_strength: 610, material: "metal" }, outer: { modulus: 71, tension_strength: 440 } }, bolt: { diameter: 6, modulus: 200, shear_strength: 380 } };
const withInner = (inner: Record<string, unknown>) => ({ ...bolted, members: { ...bolted.members, inner: { ...bolted.members.inner, ...inner } } });

test("a plate given another stiffness keeps its strengths, and the page says so until they are stated", () => {
  const after = withInner({ modulus: 68 });
  const kept = keptAfter(bolted, after, says([["members.inner.modulus", 68], ["members.inner.material", "metal"]]));
  assert.deepEqual(kept.filter((k) => !k.also).map((k) => [k.place, k.key, k.value]), [["members.inner", "tension_strength", 440], ["members.inner", "bearing_strength", 610]]);
  const [line, beside, ...more] = keptWarning(kept, after); // the other plate's stands beside it, in case the message meant both
  assert.equal(more.length, 0);
  assert.match(beside, /^The outer or second plate still uses the tension strength/);
  assert.match(line, /tension strength \(440 MPa\) and bearing strength \(610 MPa\) from before are still used/);
  assert.deepEqual(bannedIn(line), []);
  // a later message about something else: still said
  const loaded = { ...after, applied: { load: 100 } }, later = keptAfter(after, loaded, says([["applied.load", 100]]), kept);
  assert.equal(keptWarning(later, loaded).length, 1);
  // one strength stated: the other is still said; both stated: nothing
  const one = withInner({ modulus: 68, tension_strength: 230 });
  assert.deepEqual(keptAfter(after, one, says([["members.inner.tension_strength", 230]]), kept).map((k) => k.key), ["bearing_strength"]);
  assert.deepEqual(keptAfter(after, one, says([["members.inner.tension_strength", 230], ["members.all.bearing_strength", 610]]), kept), []);
  // undone, the joint holds its own material again
  assert.deepEqual(keptWarning(kept, bolted), []);
});

test("nothing is said where no material changed, where the strengths came with it, or where the joint is stated anew", () => {
  assert.deepEqual(keptAfter(bolted, { ...bolted, bolt: { ...bolted.bolt, diameter: 8 } }, says([["bolt.diameter", 8]])), []);
  assert.deepEqual(keptAfter(bolted, bolted, says([["members.inner.modulus", 71]])), []);
  const other = withInner({ modulus: 68, tension_strength: 230, bearing_strength: 400 });
  assert.deepEqual(keptAfter(bolted, other, says([["members.inner.modulus", 68], ["members.inner.tension_strength", 230], ["members.inner.bearing_strength", 400]])).filter((k) => !k.also), []);
  assert.deepEqual(keptAfter(bolted, withInner({ modulus: 68 }), says([["members.inner.modulus", 68]], true)), []);
  assert.deepEqual(keptAfter({}, bolted, says([["members.inner.modulus", 71]])), []);
});

test("bolts, a bonded joint's adhesive and a repair's typed ply are held to the same rule", () => {
  const bolts = { ...bolted, bolt: { ...bolted.bolt, modulus: 72 } };
  assert.match(keptWarning(keptAfter(bolted, bolts, says([["bolt.modulus", 72]])), bolts)[0], /^The bolts changed, but the shear strength \(380 MPa\)/);
  const joint = { units: "US", adhesives: [{ name: "film", shear_modulus: 120, thickness: 0.005, shear_strength: 5, plastic_strain: 0.4 }] };
  const pasted = { units: "US", adhesives: [{ ...joint.adhesives[0], name: "paste", shear_modulus: 60 }] };
  assert.match(keptWarning(keptAfter(joint, pasted, says([["adhesives.1.name", "paste"], ["adhesives.1.shear_modulus", 60]])), pasted)[0], /shear strength \(5 ksi\) and plastic strain \(0\.4\)/);
  const repair = { units: "SI", parent: { name: "ply", E1: 150, F1t: 2600, F6: 90 } }, glass = { units: "SI", parent: { ...repair.parent, name: "glass ply", E1: 41 } };
  assert.match(keptWarning(keptAfter(repair, glass, says([["parent.E1", 41]])), glass)[0], /^The laminate changed, but the F1t \(2600 MPa\) and F6 \(90 MPa\)/);
  assert.equal(lastKept([{ stage: "approved", kept: keptAfter(repair, glass, says([["parent.E1", 41]])) }, { stage: "proposed" }]).length, 2);
});

test("a design's named plates, and a plate beside one given a new material, are said to use the strengths from before", () => {
  const design = (name: string | null, stated: [string, unknown][]) => [{ change: { action: "design", held: [], options: [{ name, stated: stated.map(([path, value]) => ({ path, value, unit: null })) }] } }];
  const thin = { ...bolted, members: { ...bolted.members, outer: { ...bolted.members.outer, thickness: 1.4 } } };
  const like = keptWarning(keptAfter(bolted, thin, design("covers of the plate's own material", [["members.outer.thickness", 1.4]])), thin);
  assert.equal(like.length, 2);
  assert.match(like[1], /^The outer or second plate still uses the tension strength \(440 MPa\) and stiffness \(71 MPa\) from before\. If the material there is another one too/);
  assert.deepEqual(like.flatMap((line) => bannedIn(line)), []);
  assert.deepEqual(keptAfter(bolted, thin, design(null, [["members.outer.thickness", 1.4]])), []); // no choice is named and no material stated
  const outer: [string, unknown][] = [["members.outer.modulus", 104], ["members.outer.tension_strength", 310]];
  const other = { ...bolted, members: { ...bolted.members, outer: { modulus: 104, tension_strength: 310 } } };
  for (const steps of [design("bronze covers", outer), says(outer)]) {
    const kept = keptAfter(bolted, other, steps);
    assert.deepEqual(kept.map((k) => [k.place, k.key]), [["members.inner", "tension_strength"], ["members.inner", "bearing_strength"], ["members.inner", "modulus"]]);
    assert.equal(keptWarning(kept, other).length, 1);
    assert.deepEqual(keptAfter(other, { ...other, applied: { load: 90 } }, says([["applied.load", 90]]), kept), []); // said with its own answer only
  }
  assert.deepEqual(keptAfter(bolted, other, says([...outer, ["members.inner.tension_strength", 440], ["members.inner.bearing_strength", 610], ["members.inner.modulus", 71]])), []);
});

test("several materials compared by stiffness are said to share the strength the joint already had, unless each states its own", () => {
  const joint = { units: "mm-MPa", adhesives: [{ name: "film", shear_modulus: 800, thickness: 0.2, shear_strength: 33 }] };
  const [line, ...more] = comparedWarning(joint, [["adhesives.1.shear_modulus"], ["adhesives.1.shear_modulus"], ["adhesives.1.shear_modulus", "adhesives.1.name"]]);
  assert.equal(more.length, 0);
  assert.match(line, /varies adhesive 1, but uses the shear strength \(33 MPa\) already in the joint/);
  assert.deepEqual(bannedIn(line), []);
  assert.equal(comparedWarning(joint, [["adhesives.1.shear_modulus", "adhesives.1.shear_strength"], ["adhesives.all.shear_modulus"]]).length, 1); // one row does not state it
  assert.deepEqual(comparedWarning(joint, [["adhesives.1.shear_modulus", "adhesives.1.shear_strength"], ["adhesives.all.shear_modulus", "adhesives.all.shear_strength"]]), []);
  assert.deepEqual(comparedWarning(joint, [["adhesives.1.thickness"], ["steps.1.length"]]), []);
  assert.equal(comparedWarning(bolted, [["members.all.modulus"]]).length, 2);
  assert.deepEqual(comparedWarning(bolted, [["bolt.diameter"]]), []);
});

test("a second joint told in the same message is said to use the first one's stiffness where it states none", () => {
  const joint = { units: "mm-MPa", adherends: { load_in: { name: "steel plate", modulus: 205000, tension_strength: 620 }, load_out: { name: "steel strap", modulus: 205000, tension_strength: 620 } }, adhesives: [{ shear_modulus: 800, thickness: 0.2, shear_strength: 33 }] };
  assert.deepEqual(comparedWarning(joint, [["adherends.load_out.tension_strength"]], true).map((line) => /uses the stiffness \(205000 MPa\) already in the joint/.test(line)), [true]);
  assert.deepEqual(comparedWarning(joint, [["applied.load"], ["adherends.load_out.modulus", "adherends.load_out.tension_strength"]], true), []);
  // a joint of another material that left the old strengths behind uses none of them; one that has them still is warned of (ADR-0184 amendment 49)
  const other = { ...joint, adherends: { ...joint.adherends, load_out: { modulus: 45000 } } }, paths = leftBehind(joint, other);
  assert.deepEqual(comparedWarning(joint, [["adherends.load_out.modulus", ...paths]], true), []);
  assert.equal(comparedWarning(joint, [["adherends.load_out.modulus", ...leftBehind(joint, joint)]], true).length, 1);
  assert.deepEqual(leftBehind(joint, null), []);
  const told = [...says([["members.inner.modulus", 71]], true), { change: { action: "design", held: [], options: [{ name: "bronze covers", stated: [{ path: "members.outer.tension_strength", value: 310, unit: "MPa" }] }] } }];
  assert.ok(keptWarning(keptAfter({}, bolted, told), bolted).some((line) => /^The outer or second plate still uses the stiffness \(71 MPa\)/.test(line)));
});

test("a coupon's row set in words that the run leaves out is named, and one it takes is not", () => {
  const coupon = { ...blankForm(), library: "im7-8552", ply_1: "0", ply_2: "90", symmetric: "yes" };
  const row = (key: string, value: string) => ({ change: { action: "row", key, value } });
  const set = rowsSet([row("own_F1t", "1750"), row("width", "20"), row("narrow_width", "13"), row("ply_thickness", "0.14")]), form = { ...coupon, ...set };
  const left = notSent(set, form, workspaceValues(form, { supports: [], loads: [], regions: [] }, false));
  assert.deepEqual(left, ["own_F1t", "narrow_width"]);
  const line = notSentWarning(left, form)!;
  assert.match(line, /F1t \(1750\)/);
  assert.match(line, /library's own values for IM7/);
  assert.deepEqual(bannedIn(line), []);
  // taken back, or sent with an own material: nothing to say
  assert.deepEqual(notSent({ own_F1t: "1750" }, coupon, tensionValues(coupon)), []);
  const own = { ...coupon, library: "", own_F1t: "1750" };
  assert.deepEqual(notSent({ own_F1t: "1750" }, own, tensionValues(own)), []);
  assert.deepEqual(notSent({ test: "unnotched tension", material_kind: "" }, { ...coupon, test: "unnotched tension" }, tensionValues({ ...coupon, test: "unnotched tension" })), []);
  assert.equal(notSentWarning([], coupon), null);
});

test("what a repair's change took out for a new material is said with its numbers until the new ones are stated, or the change is undone", () => {
  const parent = { name: "carbon", E1: 151000, E2: 8700, G12: 4600, nu12: 0.31, ply_thickness: 0.19, F1t: 2450, F6: 93, matrix_tension_energy: 0.27 };
  const before = { units: "mm-MPa", parent, patch: { ...parent }, delamination: { between: "plies", peel_strength: 52, shear_energy: 0.8 } };
  const glass = { name: "The laminate ply as described", E1: 43000, E2: 8700, G12: 4600, nu12: 0.31, ply_thickness: 0.19 };
  const after = { ...before, parent: glass }, gone = goneAfter(before, after);
  const [line, ...more] = goneWarning(gone, after);
  assert.equal(more.length, 0);
  assert.equal(line, "The material of the laminate changed, so the F1t (2450 MPa), F6 (93 MPa) and matrix tension energy (0.27 N/mm), given for the one before, were taken out. "
    + "State the new material's under Plies: no load to failure is worked without its strengths and fracture energies.");
  assert.deepEqual(bannedIn(line), []);
  assert.deepEqual(goneWarning(gone, before), []); // undone
  assert.match(goneWarning(gone, { ...after, parent: { ...glass, F1t: 1100, F6: 70 } })[0], /so the matrix tension energy \(0\.27 N\/mm\), given for the one before, was taken out/);
  assert.deepEqual(goneWarning(gone, { ...after, parent: { library: "im7-8552" } }), []); // another material again, chosen on the page
  const later = goneAfter(after, { ...after, applied: { load: 90 } }, gone);
  assert.deepEqual(later, gone); // carried on by a change of something else
  const corrected = { ...after, parent: { ...glass, E2: 9100 } }, psi = { ...after, units: "psi", parent: { ...glass, E1: 6.24e6 } };
  for (const table of [corrected, psi]) assert.deepEqual(goneWarning(goneAfter(after, table, gone), table), [line]); // the new strengths are still not stated
  assert.deepEqual(goneWarning(goneAfter(after, before, gone), before), []);
  const patch = goneAfter(before, { units: "mm-MPa", parent, patch: glass });
  assert.deepEqual([...new Set(patch.map((g) => g.place))], ["patch", "delamination"]);
  assert.match(goneWarning(patch, { units: "mm-MPa", parent, patch: glass })[1], /peel strength \(52 MPa\) and fracture energy in shear \(0\.8 N\/mm\) between them.*one solid that cannot part/);
  assert.deepEqual(stillGone(goneAfter(before, { units: "mm-MPa", parent: { library: "im7-8552" }, patch: before.patch }), { units: "mm-MPa", parent: { library: "im7-8552" } }).map((g) => g.key), ["matrix_tension_energy"]);
});
