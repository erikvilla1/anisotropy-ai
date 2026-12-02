import { test } from "node:test";
import assert from "node:assert/strict";
import { blankForm, DOGBONE_TEST, OPEN_HOLE_TEST } from "../lib/studio-form";
import { sketchOf } from "../lib/studio-sketch";
import { dragged, handlesOf, keyed, sizeText, stepOf, withDragged, type Handle } from "../lib/cad-drag";

// The coupon's drag handles on the CAD page (ADR-0155): where each dot sits on the part, the sizes it is held between, the size a drag or a
// key moves it to, snapped to the part unit's step, and the rows the part is redrawn from while it moves.

const coupon = (rows: Record<string, string>) => sketchOf({ ...blankForm(), units: "mm-MPa", test: DOGBONE_TEST, ...rows })!;
const one = (handles: Handle[], key: string) => handles.find((h) => h.key === key)!;

test("a D3039 coupon has a dot at its end for the length, on its side for the width and on a tab line for the tab length", () => {
  const handles = handlesOf(coupon({ length: "250", width: "15", tab_length: "56" }), "mm");
  assert.deepEqual(handles.map((h) => h.key), ["length", "width", "tab_length"]);
  const [length, width, tab] = handles;
  assert.deepEqual([length.at, length.axis, length.value, length.min, length.max, length.step], [[7.5, 250], 1, 250, 113, 1000, 1]); // longer than both tabs
  assert.deepEqual([width.at, width.axis, width.value, width.min, width.max], [[15, 125], 0, 15, 1, 60]);
  assert.deepEqual([tab.at, tab.axis, tab.value, tab.min, tab.max], [[7.5, 56], 1, 56, 1, 124]); // the two tabs leave a gauge section
  assert.equal(length.label, "Length");
  assert.equal(handlesOf(coupon({ length: "250", width: "15", tab_length: "56" }), "mm", { length: "Overall length" })[0].label, "Overall length");
});

test("an open-hole coupon's hole has a dot on its edge that moves the diameter twice as far, and the width's dot moves up out of its way", () => {
  const handles = handlesOf(coupon({ test: OPEN_HOLE_TEST, length: "300", width: "36", tab_length: "", hole_diameter: "6" }), "mm");
  assert.deepEqual(handles.map((h) => h.key), ["length", "width", "hole_diameter"]);
  const hole = one(handles, "hole_diameter"), width = one(handles, "width");
  assert.deepEqual([hole.at, hole.rate, hole.step, hole.min, hole.max], [[21, 150], 2, 0.5, 0.5, 35.5]); // within the width
  assert.deepEqual([width.at, width.min], [[36, 187.5], 7]); // wider than the hole
  assert.equal(dragged(hole, 1.5), 9); // the edge 1.5 mm out: the diameter 3 mm more
});

test("a dog-bone has no dots: its outline is drawn from sizes no dot stands for", () => {
  const bone = coupon({ length: "165", width: "19", narrow_width: "13", narrow_length: "57", radius: "76", thickness: "3.2", material_kind: "isotropic" });
  assert.notEqual(bone.dogbone, null);
  assert.deepEqual(handlesOf(bone, "mm"), []);
});

test("a drag snaps to the unit's step, stays between the least and greatest size, and a touch under half a step changes nothing", () => {
  const [length] = handlesOf(coupon({ length: "250", width: "15", tab_length: "56" }), "mm");
  assert.equal(dragged(length, 12.4), 262);
  assert.equal(dragged(length, 12.6), 263);
  assert.equal(dragged(length, -500), 113); // never shorter than both tabs and a step
  assert.equal(dragged(length, 5000), 1000);
  assert.equal(dragged(length, Number.NaN), 250);
  const [odd] = handlesOf(coupon({ length: "250.4", width: "15" }), "mm");
  assert.equal(dragged(odd, 0.3), 250.4); // taken and let go: the size as typed
  assert.equal(dragged(odd, 0.7), 251);
  const [inches] = handlesOf(coupon({ units: "in-ksi", length: "10", width: "1" }), "in");
  assert.equal(inches.step, 0.05);
  assert.equal(dragged(inches, 0.33), 10.35);
  assert.equal(sizeText(10.35, 0.05), "10.35");
  assert.equal(sizeText(262, 1), "262");
  assert.equal(sizeText(6.5, 0.5), "6.5");
  assert.equal(sizeText(0.25, 0.0005), "0.25");
  assert.equal(stepOf("hole_diameter", "m"), 0.0005);
});

test("a focused dot steps by its step with the arrow keys, by ten with Shift or Page keys, and other keys move nothing", () => {
  const width = one(handlesOf(coupon({ length: "250", width: "15", tab_length: "56" }), "mm"), "width");
  assert.equal(keyed(width, "ArrowRight"), 16);
  assert.equal(keyed(width, "ArrowDown"), 14);
  assert.equal(keyed(width, "ArrowUp", true), 25);
  assert.equal(keyed(width, "PageDown"), 5);
  assert.equal(keyed({ ...width, value: 2 }, "PageDown"), 1); // held at the least
  assert.equal(keyed({ ...width, value: 15.4 }, "ArrowRight"), 16); // from the size snapped to its step
  assert.equal(keyed(width, "a"), null);
  assert.equal(keyed(width, "Enter"), null);
});

test("while a dot moves, the part is drawn from the rows shown with the size dragged to, written as a typed size", () => {
  const form = { ...blankForm(), length: "250", width: "15", tab_length: "" };
  const moved = withDragged(form, "tab_length", 60, "mm");
  assert.deepEqual([moved.length, moved.width, moved.tab_length], ["250", "15", "60"]);
  assert.equal(form.tab_length, ""); // the rows shown are not changed
  assert.equal(withDragged(form, "hole_diameter", 6.5, "mm").hole_diameter, "6.5");
});
