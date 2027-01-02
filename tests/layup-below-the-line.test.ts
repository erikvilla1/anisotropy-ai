import assert from "node:assert/strict";
import test from "node:test";
import { readLayupLine } from "../lib/laminate-chat";
import { expandLayup } from "../lib/layup";
import { caseLayups, readMessage } from "../lib/studio-chat";

test("a layup whose repeat is written below the line keeps it on every page that reads a message", () => {
  const half = [45, -45, 0, 90, 45, -45, 0, 90], whole = [...half, ...[...half].reverse()];
  for (const written of ["[45/-45/0/90]_2s", "[+45/-45/0/90]_2s", "[45/-45/0/90]₂s", "[+45/-45/0/90]₂ₛ", "[45/-45/0/90]_2_s"]) {
    assert.deepEqual(expandLayup(written).layup?.angles, whole, written);
    const line = readLayupLine(`${written}, 0.125 mm plies`, "SI");
    assert.deepEqual([line.layup?.angles, line.understood[0]], [whole, `layup ${written} (16 plies)`], written);
    assert.ok(line.thickness, written);
    const { rows, understood } = readMessage(`IM7/8552, ${written}, 250 x 25 mm`);
    assert.deepEqual([rows.ply_8, rows.ply_9, rows.symmetric], ["90", "", "yes"], written);
    assert.ok(understood.includes(`layup: ${written} (16 plies)`), written);
  }
  assert.deepEqual(caseLayups("Compare [0/90]_s and [+45/-45]_2s"), ["[0/90]_s", "[+45/-45]_2s"]);
});
