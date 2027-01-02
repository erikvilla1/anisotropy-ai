import assert from "node:assert/strict";
import test from "node:test";
import { readLayupLine } from "../lib/laminate-chat";
import { expandLayup } from "../lib/layup";
import { caseLayups, parseLayup, readMessage } from "../lib/studio-chat";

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

test("what stands behind a layup is its repeat or its mirror only where it is written as one", () => {
  const line = (text: string) => readLayupLine(text, "SI");
  for (const layup of ["[45/-45/0/90]", "[+45/-45/0/90]"]) {
    // a word that starts with s, a size, a load or a glass behind the bracket is not the layup's
    for (const behind of [" skin with 0.125 mm plies", " stack, 0.125 mm plies", " specimen", " S-glass", " S2-glass", " s glass", " S-2 glass", " S‑2 glass", " S 2-glass", " S/epoxy", " S-type carbon", " S-shaped panel", " S = 80 MPa", "\n2. width 25 mm", "\n2) width 25 mm", "\n3: width 25 mm", "\nS-glass", " 2 mm thick", " 0.125 mm plies", " 36 x 250 mm", " 10 kN", "", ", symmetry about y"]) {
      assert.deepEqual(line(layup + behind).layup?.angles, [45, -45, 0, 90], layup + behind);
      assert.deepEqual(parseLayup(layup + behind), { plies: [45, -45, 0, 90], symmetric: false }, layup + behind);
    }
    assert.equal(line(`${layup} 0.125 mm plies`).thickness?.value, line("0.125 mm plies").thickness?.value);
    for (const behind of [" s - 0.125 mm plies", " s – 0.125 mm plies", " s / 0.125 mm plies", " s/0.125 mm plies", " s/2 mm thick", " S - IM7/8552", "s glass/epoxy", "s S-2 glass", "s\n2. width 25 mm", "s skin", " s, 0.125 mm plies", "_s skin", "s-laminate"]) assert.equal(line(layup + behind).layup?.angles.length, 8, layup + behind);
    for (const behind of [" 2", " 2, 0.125 mm plies", " 2\nwidth 25 mm", " 2.", "2 laminate"]) assert.equal(line(layup + behind).layup?.angles.length, 8, layup + behind);
    assert.equal(line(`${layup} 2s skin`).layup?.angles.length, 16);
    // neither read as the whole nor as half: the engineer is asked to write which
    for (const behind of [" symmetric", ", symmetric, 0.125 mm plies", " (symmetric)", " sym.", " symmetrical laminate", " mirrored", " 2 symmetric", " 2 panels", " 2 S-2 glass panels", " 2. width 25 mm", " 2) width 25 mm", " 8 plies", "sym", "_T"]) {
      assert.equal(line(layup + behind).layup, null, layup + behind);
      assert.equal(line(layup + behind).refused.length, 1, layup + behind);
      assert.equal(parseLayup(layup + behind), null, layup + behind);
      assert.equal(readMessage(`IM7/8552 ${layup}${behind}`).rows.ply_1, undefined, layup + behind);
    }
    assert.ok(readMessage(`IM7/8552, ${layup} symmetric`).understood.some((said) => said.startsWith(`layup: ${layup} not set: write ${layup}s`)));
  }
  assert.deepEqual(line("[0/90/90/0] symmetric").layup?.angles, [0, 90, 90, 0]);
  assert.equal(line("[0/90]s symmetric").layup?.angles.length, 4);
});
