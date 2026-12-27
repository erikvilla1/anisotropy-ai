import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { HELD_WORDS } from "../lib/load-units";
import { readPlateEdit } from "../lib/plate-edits";
import { blankForm, type StudioForm } from "../lib/studio-form";
import { emptyPlate, PLATE_TEST } from "../lib/studio-plate";

// A hold, a move, a turn or a pressure is put on the whole of its region: one said of a part of it, or changing along it, is asked about or left to
// the assistant (VR-558, ADR-0101 amendment 20). The messages are the API's too: api/tests/test_plate_part_of_region.py.
type Case = [text: string, region: string, kind: string, value: string | null, unit: string | null, dof: number, want: "part" | "whole"];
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

test("the page knows the words the API knows (VR-558)", () => {
  const api = JSON.parse(readFileSync(new URL("./fixtures/plate-held-words.json", import.meta.url), "utf8")) as string[];
  assert.deepEqual([...HELD_WORDS].sort(), [...api].sort());
});
