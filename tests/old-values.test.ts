import { test } from "node:test";
import assert from "node:assert/strict";
import { comparedWarning, keptAfter, keptWarning, lastKept, notSent, notSentWarning, rowsSet } from "../lib/old-values";
import { blankForm } from "../lib/studio-form";
import { bannedIn } from "../lib/studio-copy";
import { tensionValues, workspaceValues } from "../lib/tension-screen";

const says = (stated: [string, unknown][], whole = false) => [{ change: { action: "describe", whole, stated: stated.map(([path, value]) => ({ path, value, unit: null })) } }];
const bolted = { units: "mm-MPa", members: { inner: { modulus: 71, tension_strength: 440, bearing_strength: 610, material: "metal" }, outer: { modulus: 71, tension_strength: 440 } }, bolt: { diameter: 6, modulus: 200, shear_strength: 380 } };
const withInner = (inner: Record<string, unknown>) => ({ ...bolted, members: { ...bolted.members, inner: { ...bolted.members.inner, ...inner } } });

test("a plate given another stiffness keeps its strengths, and the page says so until they are stated", () => {
  const after = withInner({ modulus: 68 });
  const kept = keptAfter(bolted, after, says([["members.inner.modulus", 68], ["members.inner.material", "metal"]]));
  assert.deepEqual(kept.map((k) => [k.place, k.key, k.value]), [["members.inner", "tension_strength", 440], ["members.inner", "bearing_strength", 610]]);
  const [line, ...more] = keptWarning(kept, after);
  assert.equal(more.length, 0);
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
  assert.deepEqual(keptAfter(bolted, other, says([["members.inner.modulus", 68], ["members.inner.tension_strength", 230], ["members.inner.bearing_strength", 400]])), []);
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
