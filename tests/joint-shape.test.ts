import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { EMPTY_JOINT, EXAMPLE_JOINT, withValue, type JointReport, type JointTable } from "../lib/joint";
import { changedSizes, changeSaid, goneEdges, jointShape, jointSizes, longerAsk, partName, shapeKind, shapeRows, sliderOf, typedSize, widthOf } from "../lib/joint-shape";

// A bonded joint in CAD (ADR-0184 amendment 35): the table's sizes, the shape they make and the words said of a change. The double lap and its
// answers are the engine's own (tests/fixtures/planner/joint-double.json, written by api/tests/test_joint_planner.py).
type Turn = { approved: { joint: JointTable; report: JointReport } };
const DOUBLE = JSON.parse(readFileSync(new URL("./fixtures/planner/joint-double.json", import.meta.url), "utf8")) as Record<"stated" | "longer", Turn>;
const LAP = DOUBLE.stated.approved.joint;
const close = (a: number, b: number) => assert.ok(Math.abs(a - b) < 1e-9 * Math.max(1, Math.abs(b)), `${a} is not ${b}`);

test("a double lap's sizes are named as the engineer named its parts, with two of each outer one and bond", () => {
  assert.deepEqual(jointSizes(LAP).map((s) => [s.path, s.label, s.value, s.two]), [
    ["steps.0.length", "Overlap", 40, false], ["steps.0.load_out_thickness", partName(LAP, "load_out"), 3, true],
    ["steps.0.load_in_thickness", partName(LAP, "load_in"), 6, false], ["adhesives.0.thickness", "Bond", 0.2, true]]);
  assert.equal(shapeKind(LAP), "Double lap");
  assert.equal(shapeKind({ ...LAP, middle: undefined }), "Single lap");
  assert.equal(shapeKind(EXAMPLE_JOINT), "Stepped lap, 4 steps");
  assert.equal(partName({ ...LAP, adherends: { load_in: {}, load_out: {} } }, "load_out"), "Outer parts");
  assert.equal(partName({ ...LAP, middle: undefined, adherends: { load_in: {}, load_out: {} } }, "load_out"), "Load-out part");
});

test("a double lap is drawn whole: the middle once, an outer part and a bond on each of its faces, all to one scale", () => {
  const shape = jointShape(LAP, 25)!;
  assert.equal(shape.scale, 1);
  assert.deepEqual(shape.boxes.map((b) => b.part), ["load_in", "adhesive", "adhesive", "load_out", "load_out"]);
  const [middle, bond, under, outer] = shape.boxes;
  assert.deepEqual(middle.z, [-3, 3]);
  close(bond.z[1] - bond.z[0], 0.2); close(under.z[1], -3); close(outer.z[1] - outer.z[0], 3);
  assert.deepEqual(bond.x, [0, 40]); // the bond is as long as the overlap, and each part runs on past it at its own end
  assert.ok(middle.x[0] < 0 && middle.x[1] === 40 && outer.x[0] === 0 && outer.x[1] > 40);
  assert.deepEqual([shape.min[1], shape.max[1]], [0, 25]);
  const size = (path: string) => shape.sizes.find((s) => s.path === path)!;
  assert.equal(size("steps.0.length").text, "Overlap 40 mm");
  close(size("steps.0.length").to[0] - size("steps.0.length").from[0], 40);
  close(size("steps.0.load_in_thickness").to[2] - size("steps.0.load_in_thickness").from[2], 6);
  assert.equal(size("adhesives.0.thickness").text, "Bond 0.2 mm, two");
});

test("a stepped joint is drawn step by step, its parts filling each other's steps; only the ends' thicknesses are written until a row is pointed at", () => {
  const shape = jointShape(EXAMPLE_JOINT, 25)!, long = EXAMPLE_JOINT.steps.reduce((sum, s) => sum + s.length!, 0);
  assert.equal(shape.boxes.length, 3 * EXAMPLE_JOINT.steps.length);
  close(Math.max(...shape.boxes.filter((b) => b.part === "adhesive").map((b) => b.x[1])), long);
  for (const [k, step] of EXAMPLE_JOINT.steps.entries()) {
    const [low, , up] = shape.boxes.slice(3 * k, 3 * k + 3);
    assert.equal(low.part, "load_out"); assert.equal(up.part, "load_in");
    close((low.z[1] - low.z[0]) / shape.scale, step.load_out_thickness!); close((up.z[1] - up.z[0]) / shape.scale, step.load_in_thickness!);
  }
  const written = shape.sizes.filter((s) => s.path.endsWith("_thickness") && s.always).map((s) => s.path);
  assert.deepEqual(written.sort(), ["steps.0.load_in_thickness", `steps.${EXAMPLE_JOINT.steps.length - 1}.load_out_thickness`]);
});

test("a joint far longer than it is thick is drawn with its thickness a whole number of times over, and the number is told", () => {
  const thin = jointShape(withValue(LAP, "steps.0.length", 2000), 25)!;
  assert.ok(thin.scale > 1 && Number.isInteger(thin.scale));
  close((thin.boxes[0].z[1] - thin.boxes[0].z[0]) / thin.scale, 6);
  assert.equal(thin.sizes.find((s) => s.path === "steps.0.load_in_thickness")!.text, "6 mm"); // written as it is, not as drawn
});

test("nothing is drawn while a size is missing, and none is filled in", () => {
  assert.equal(jointShape(EMPTY_JOINT, 25), null);
  assert.equal(jointShape(withValue(LAP, "adhesives.0.thickness", undefined), 25), null);
  assert.equal(jointSizes(EMPTY_JOINT)[0].value, null);
});

test("the width drawn is the one stated, for the load or for the 3D check, else one of ours that is said to be", () => {
  assert.deepEqual(widthOf(LAP), { value: 25, given: false });
  assert.deepEqual(widthOf(LAP, 30), { value: 30, given: true });
  assert.deepEqual(widthOf(withValue(LAP, "applied.width", 40), 30), { value: 40, given: true });
  assert.deepEqual(widthOf({ ...LAP, units: "US" }), { value: 1, given: false });
});

test("over a change, only what the change moved is dashed", () => {
  const now = jointShape(LAP, 25)!, longer = jointShape(withValue(LAP, "steps.0.length", 50), 25, now)!, shorter = jointShape(withValue(LAP, "steps.0.length", 30), 25, now)!;
  close(longer.min[0], now.min[0]); // the parts run on as far past the bond as the joint's own do
  assert.deepEqual(goneEdges(now, now), []);
  const gone = goneEdges(now, longer);
  assert.equal(gone.length, 12); // the old end of each of the three parts, four edges each
  assert.ok(gone.every(([a, b]) => a[0] === b[0]));
  const left = goneEdges(now, shorter); // and shortened, also the stretch of each long edge that went
  assert.equal(left.filter(([a, b]) => a[0] !== b[0]).length, 12);
  assert.ok(left.filter(([a, b]) => a[0] !== b[0]).every(([a, b]) => Math.abs(b[0] - a[0] - 10) < 1e-9));
});

test("a change is told in the joint's own names, one size or several", () => {
  const longer = withValue(LAP, "steps.0.length", 50);
  assert.equal(changeSaid(changedSizes(LAP, longer), LAP), "You set the overlap to 50 mm in CAD");
  const thinner = withValue(longer, "adhesives.0.thickness", 0.15);
  assert.equal(changeSaid(changedSizes(LAP, thinner), LAP), "You set the overlap to 50 mm and the bond's thickness to 0.15 mm in CAD");
  assert.deepEqual(changedSizes(LAP, longer).map((c) => [c.path, c.was, c.value]), [["steps.0.length", 40, 50]]);
  assert.deepEqual(changedSizes(LAP, LAP), []);
  const step = withValue(EXAMPLE_JOINT, "steps.1.load_in_thickness", 1.25);
  assert.match(changeSaid(changedSizes(EXAMPLE_JOINT, step), EXAMPLE_JOINT), /thickness in step 2 to 1\.25 mm in CAD$/);
});

test("a slider runs in round steps about the size, which is one of them", () => {
  assert.deepEqual(sliderOf(40), { min: 10, max: 100, step: 1 });
  assert.deepEqual(sliderOf(0.2), { min: 0.05, max: 0.5, step: 0.005 });
  for (const value of [0.13, 0.15, 1, 3, 6, 12.7, 40, 250]) {
    const { min, max, step } = sliderOf(value);
    assert.ok(min > 0 && min < value && max > value && step > 0);
  }
});

test("a size typed is a number above zero in the joint's unit, or told why not", () => {
  assert.equal(typedSize("50", "mm"), 50);
  assert.equal(typedSize(" 0.25 mm ", "mm"), 0.25);
  assert.match(String(typedSize("0", "mm")), /above zero in mm/);
  assert.match(String(typedSize("-3", "mm")), /above zero in mm/);
  assert.match(String(typedSize("2 in", "mm")), /This joint is in mm/);
  assert.match(String(typedSize("fifty", "mm")), /above zero/);
});

test("the card's rows are the engine's own numbers: the peak, the middle of a bond in one step, the elastic limit", () => {
  assert.deepEqual(shapeRows(DOUBLE.stated.approved.report).map((r) => r.is), ["Peak shear", "Middle of the bond", "Elastic limit"]);
  assert.deepEqual(shapeRows(DOUBLE.stated.approved.report).map((r) => r.value), ["29.3 MPa", "1.18 MPa", "716.7 N/mm"]);
  const stepped = JSON.parse(readFileSync(new URL("./fixtures/joint/example-answer.json", import.meta.url), "utf8")) as { report: JointReport };
  const strong = JSON.parse(readFileSync(new URL("./fixtures/joint/double-lap-breaks.json", import.meta.url), "utf8")).report;
  assert.deepEqual(shapeRows(strong).at(-1), { is: "Expected to fail", value: "1,500 N/mm" });
  assert.deepEqual(shapeRows(stepped.report).map((r) => r.is), ["Peak shear", "Elastic limit"]); // several steps have no one middle
});

test("the next length offered is a round one, above the overlap's", () => {
  assert.equal(longerAsk(LAP), "Make the overlap 50 mm");
  assert.equal(longerAsk(withValue(LAP, "steps.0.length", 12.7)), "Make the overlap 15 mm");
  assert.equal(longerAsk({ ...withValue(LAP, "steps.0.length", 0.5), units: "US" }), "Make the overlap 0.65 in");
  assert.equal(longerAsk(EXAMPLE_JOINT), null);
});

test("a doubler is drawn on a part that runs on past both its ends, with its thickness written over it", () => {
  const joint = JSON.parse(readFileSync(new URL("./fixtures/joint/doubler.json", import.meta.url), "utf8")).joint as JointTable, shape = jointShape(joint, 1)!;
  const [under, glue, over] = shape.boxes;
  assert.deepEqual([under.part, glue.part, over.part], ["load_in", "adhesive", "load_out"]);
  assert.ok(under.x[0] < 0 && under.x[1] > 3 && over.x[0] === 0 && over.x[1] === 3);
  assert.equal(shapeKind(joint), "Doubler");
  assert.ok(shape.sizes.find((s) => s.path === "steps.0.load_out_thickness")!.always);
  assert.deepEqual(jointSizes(joint).map((s) => s.label).slice(0, 3), ["Doubler's length", "Skin", "Doubler"]);
  const two = jointShape({ ...joint, middle: "load_in" }, 1)!;
  assert.equal(two.boxes.filter((b) => b.part === "load_out").length, 2);
});
