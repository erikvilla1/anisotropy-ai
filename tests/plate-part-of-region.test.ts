import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readPlateEdit } from "../lib/plate-edits";
import { blankForm, type StudioForm } from "../lib/studio-form";
import { emptyPlate, PLATE_TEST } from "../lib/studio-plate";

// A hold, a move, a turn or a pressure is put on the whole of its region: one said of a part of it, or changing along it, is asked about or left to
// the assistant (VR-558, ADR-0101 amendment 20). The messages are the API's too: api/tests/test_plate_part_of_region.py.
type Case = [text: string, region: string, kind: string, value: string | null, unit: string | null, dof: number, want: "part" | "whole" | "said"];
const cases = JSON.parse(readFileSync(new URL("./fixtures/plate-part-of-region.json", import.meta.url), "utf8")) as Case[];
const plate: StudioForm = { ...blankForm(), test: PLATE_TEST, width: "120", length: "350", hole_diameter: "25", tab_length: "40" };

test("a hold, a move or a pressure on a part of a region is never put on the whole of it (VR-558)", () => {
  for (const [text, region, , , , , want] of cases) {
    if (want !== "part") continue;
    const edit = readPlateEdit(text, plate, emptyPlate());
    assert.ok(!edit || !edit.done.some((line) => line.startsWith(`${region}:`)), `${text}: ${edit?.done.join("; ")}`);
  }
});

test("what is plainly on the whole region is never asked about as a part (VR-558)", () => {
  for (const [text, region, , , , , want] of cases) {
    if (want === "whole") assert.ok(!readPlateEdit(text, plate, emptyPlate())?.notes.some((note) => note.startsWith(`Is that on the whole of ${region}?`)), text);
  }
});

test("every line says where it was put, so a part this did not read is not taken in silence (VR-558)", () => {
  const boxed = { ...emptyPlate(), regions: [{ name: "Patch", x0: "10", x1: "30", y0: "10", y1: "30" }] };
  const done = (text: string) => readPlateEdit(text, plate, boxed)?.done ?? [];
  assert.match(done("clamp the left edge")[0], /, on the whole left edge \(350 mm\)$/);
  assert.match(done("move the top edge 0.5 mm along y")[0], /, on the whole top edge \(120 mm\)$/);
  assert.match(done("apply 5 kPa to the face")[0], /, on the whole face$/);
  assert.match(done("apply 5 kPa on the patch")[0], /^Patch: .*, on this box alone$/);
});

test("a drawn box takes a load only where the load's own words name it (VR-558)", () => {
  const read = (name: string, text: string) => readPlateEdit(text, plate, { ...emptyPlate(), regions: [{ name, x0: "10", x1: "30", y0: "10", y1: "30" }] });
  for (const [name, text] of [["Patch", "apply 5 kPa to the plate and find the deflection of the patch"], ["hot spot", "apply 5 kPa on the plate and show the stress at the hot spot"],
    ["A", "apply a pressure of 5 kPa"], ["Load", "apply a uniform load of 5 kPa"], ["Pressure", "apply a pressure of 5 kPa"], ["Center", "press the plate with 5 kPa and give the deflection at the center"]])
    assert.match(read(name, text)?.done[0] ?? "", /^Face: pressure/, text);
  for (const text of ["apply 5 kPa on the plate, not on the patch", "apply 5 kPa outside the patch", "apply 5 kPa around the patch", "apply 5 kPa everywhere but the patch",
    "press the patch and the plate with 5 kPa", "apply 5 kPa on the plate except the patch",
    "the patch sees no load, the plate 5 kPa", "press the patch's surroundings with 5 kPa"]) {
    const edit = read("Patch", text);
    assert.ok(!edit?.done.length, `${text}: ${edit?.done.join("; ")}`);
  }
  for (const text of ["apply 5 kPa on the patch", "press the patch with 5 kPa", "Patch: 5 kPa", "the patch carries 5 kPa", "put 5 kPa over the patch of the plate"])
    assert.match(read("Patch", text)?.done[0] ?? "", /^Patch: pressure/, text);
});
