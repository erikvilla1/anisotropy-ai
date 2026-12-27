import { test } from "node:test";
import assert from "node:assert/strict";
import { inchesFirst, writtenInInches } from "../lib/part-inches";

// Sizes said in the engineer's own unit (ADR-0237 amendment 8), on the server's own lines.
const PANEL = "A flat panel 1016 x 609.6 mm (a surface: its layup gives its thickness)";
const DAMAGE = "Damage in W1: 88.9 mm across, right through the wall, centred at x = 304.8, y = 508, z = 0 mm. Work the load the part carries with a step patch (kept from before: 330.2 mm across at its widest cut)";

test("an engineer in inches reads them first, the millimetres after, and a coordinate stays as it is", () => {
  assert.equal(inchesFirst(PANEL, true), "A flat panel 40 x 24 in (1016 x 609.6 mm) (a surface: its layup gives its thickness)");
  assert.equal(inchesFirst("from side A, 3.6779 mm thick before and 4.065 mm now", true), "from side A, 0.1448 in (3.6779 mm) thick before and 0.16004 in (4.065 mm) now");
  assert.equal(inchesFirst(DAMAGE, true), DAMAGE.replace("88.9 mm across", "3.5 in (88.9 mm) across").replace("330.2 mm across", "13 in (330.2 mm) across"));
  assert.equal(inchesFirst("A force of 100 kN pulling (+y) on the end at y = 1016 mm: 1 edge of W1", true), "A force of 100 kN pulling (+y) on the end at y = 1016 mm: 1 edge of W1");
  assert.equal(inchesFirst("A panel 1,016 x 609.6 x 3.2 mm", true), "A panel 40 x 24 x 0.126 in (1,016 x 609.6 x 3.2 mm)");
});

test("inches already written are not written twice, and an engineer in millimetres reads every line unchanged", () => {
  for (const line of ["Damage in W1: 3.5 in (88.9 mm) across", "Draw a flat panel 40 in (1016 mm) long and 24 in (609.6 mm) wide", "a patch (12 in (304.8 mm) across at its widest cut)"]) assert.equal(inchesFirst(line, true), line);
  assert.equal(inchesFirst(inchesFirst(PANEL, true), true), inchesFirst(PANEL, true));
  for (const line of [PANEL, DAMAGE]) assert.equal(inchesFirst(line, false), line);
});

test("each inch value times 25.4 is the printed millimetres, to the digits printed", () => {
  for (let tenths = 5; tenths < 40000; tenths += 7) {
    const mm = `${tenths / 10}`, said = inchesFirst(`Damage ${mm} mm across`, true).match(/^Damage ([\d.,]+) in \(([\d.]+) mm\) across$/)!;
    assert.equal(said[2], mm);
    assert.equal((Number(said[1].replaceAll(",", "")) * 25.4).toFixed(mm.includes(".") ? 1 : 0), mm, `${mm} mm said as ${said[1]} in`);
  }
});

test("the unit is the one the part's words give: inches and no metric length", () => {
  const said = (quote: string) => ({ source: "said" as const, quote });
  assert.equal(writtenInInches({ geometry: said("Draw a flat panel 24 in wide and 40 in long") }), true);
  assert.equal(writtenInInches({ geometry: said("Draw a flat panel 24 in wide and 40 in long"), L1: said("pull the other end with 100 kN along the length") }), true);
  assert.equal(writtenInInches({ geometry: said("Draw a flat panel 600 mm wide and 1 m long") }), false);
  assert.equal(writtenInInches({ geometry: said("Draw a flat panel 24 in wide"), R1: said("plies 0.19 mm thick") }), false);
  assert.equal(writtenInInches({ R1: { source: "file", quote: null } }), false);
  assert.equal(writtenInInches({}), false);
});
