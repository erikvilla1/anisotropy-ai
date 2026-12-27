import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { otherCase, otherCaseLines, solvedCase } from "../lib/other-case";
import { ownLoading } from "../lib/plate-loading";
import type { Fields } from "../lib/studio-api";
import { talk } from "./assistant-questions/harness";

// A plate or an imported model answers only for the loading it was solved with (ADR-0099 amendment 20; register VR-564)
const stored = (name: string): Fields => { const held = JSON.parse(readFileSync(`tests/fixtures/${name}/fields.json`, "utf8")); return held.fields ?? held; };
const ask = (words: string, page: string) => talk({ ask: words, after: [], kind: "yes-no", style: "plain", route: "plan", page } as never, true).said;
/** A result with its mean forces, its count of loads and its load's axis put in the place of its own. */
const loaded = (force: number[], loads: number, dof = 2, out: "x" | "y" | "z" = "y"): Fields => {
  const fields = stored("studio-plate-clamped");
  return { ...fields, coupon: { ...fields.coupon, title: `P-L1, plate: IM7 / 8552 [45/0/-45/90]s, 1 support, ${loads} load${loads > 1 ? "s" : ""}` }, element: { ...fields.element, section_force: [force] },
    summary: { ...fields.summary, applied: { ...fields.summary.applied, dof }, max_displacement: { ...fields.summary.max_displacement, axis: out } } } as Fields;
};

test("the loading a result holds is read from its own load and forces", () => {
  assert.deepEqual(ownLoading(stored("studio-plate-clamped")), { kinds: ["tension"], axis: "y", sign: 1, words: "tension along y" });
  assert.deepEqual(ownLoading(stored("studio-plate")), { kinds: ["bending", "a pressure", "a load across it"], axis: "z", sign: -1, words: "a pressure on its face" });
  assert.equal(ownLoading(stored("studio-import-pull"))?.words, "tension along x");
  assert.equal(ownLoading(stored("studio")), null); // a coupon's test says it
  assert.equal(ownLoading(loaded([3, -400, 0], 1))?.words, "compression along y");
  assert.equal(ownLoading(loaded([2, 5, 400], 1, 1))?.words, "shear along x");
  assert.deepEqual(ownLoading(loaded([300, -400, 5], 2))?.kinds, ["tension", "compression"]);
  assert.deepEqual(ownLoading(loaded([300, 5, 5], 2, 1, "z"))?.kinds, ["bending", "a pressure", "a load across it", "tension"]);
  const between = loaded([0, 300, 0], 1); // a strip pulled between two held ends: half of the plate is pulled and half pushed, and the mean says nothing
  assert.deepEqual(ownLoading({ ...between, element: { ...between.element, section_force: [[0, 300, 0], [0, -301, 0]] } } as Fields), { kinds: ["tension", "compression"], axis: "y", sign: 1, words: "tension and compression along y" });
  assert.equal(ownLoading({ ...loaded([0, 1, 0], 1), element: undefined } as unknown as Fields), null); // no forces kept: not guessed
});

test("a question of another kind or direction of load is told so beside a plate and an imported model, and one of its own is answered", () => {
  const pulled = { own: ["Does it hold?", "Does it hold when it is pulled?", "Does it hold in tension?", "Does it hold if I pull it along y?", "Does it fail in shear?", "Does it hold at twice the load?", "Does it hold without the bending?"],
    other: ["Does it hold when it is pushed?", "Does it hold in bending?", "Does it hold in compression?", "Is it strong enough in shear?", "Does it hold under pressure?", "Will it survive an impact?", "Does it hold if I pull it along x?", "Will it hold if the load is reversed?"] };
  const pressed = { own: ["Does it hold?", "Does it hold in bending?", "Does it hold when it is pushed?", "Does it hold under this pressure?", "Does it hold at twice the pressure?"], other: ["Does it hold when it is pulled?", "Does it hold in compression?", "Is it strong enough in shear?", "Will it hold if the pressure is reversed?"] };
  for (const [page, asks] of [["plate-results", pulled], ["imported", pulled], ["plate-settled", pressed]] as const) {
    for (const words of asks.own) assert.match(ask(words, page).heading, /\b(?:holds|fails)\b/, `${page}: ${words}`);
    for (const words of asks.other) assert.match(ask(words, page).heading, /^(?:This result is for (?:tension along y|a pressure on its face)|Impact is not checked in this result)$/, `${page}: ${words}`);
  }
});

test("with several loads, a loading the result does not hold is told so, and a way with no run says it of a plate", () => {
  const form = { test: "plate" } as never, solved = solvedCase(loaded([300, 400, 5], 2), {});
  for (const words of ["Does it hold in tension?", "Does it hold if I pull it?"]) assert.equal(otherCase(words, form, solved), null, words);
  const other = otherCase("Does it hold in compression?", form, solved)!;
  assert.deepEqual([other.named, other.held], [["compression"], ["the loads it was solved with"]]);
  assert.match(otherCaseLines(otherCase("Does it hold under an impact?", form, solved)!, false).lines[1], /^A plate is solved here once and slowly/);
});

test("an axis or the other side names another load only where it is said of the load", () => {
  for (const words of ["Is it safe with the bottom edge clamped in x, y and z?", "The plate is clamped at the bottom in x and y and pulled along y. Is it strong enough?", "The left edge is free in x. Is it safe?", "Is the plate, 25 mm along x, strong enough for this pull?", "What is the displacement in the x direction under this load?", "What is the reaction force in x?", "Does it hold with no load along x?",
    "It is loaded along y, not along x. Does it hold?", "Does it hold with the opposite side clamped?", "Does it hold with the load across the top edge?", "Does it hold with a load along y?", "Does it hold if I pull it along y?"]) assert.doesNotMatch(ask(words, "plate-results").heading, /^This result is for /, words);
  for (const words of ["Does it hold when it is pulled in the x direction?", "Does it hold with a load along x?", "Does it hold if it is loaded along y and x?", "Does it hold if the force is along z?", "Does it hold if I reverse the load?", "Does it hold if I pull it the other way?", "Does it hold when loaded in the opposite direction?", "Does it hold in the transverse direction?"]) assert.match(ask(words, "plate-results").heading, /^This result is for tension along y/, words);
});

test("the mean says which way a plate is loaded, and both ways are its own only where the mean is nought beside them", () => {
  const rows = (section_force: number[][], dof = 2, value = 8000, title = "1 load", control = "force") => {
    const plate = loaded([0, 0, 0], 1, dof);
    return ownLoading({ ...plate, coupon: { ...plate.coupon, title: `P-L1, plate: IM7 / 8552 [45/0/-45/90]s, 1 support, ${title}` }, element: { ...plate.element, section_force }, summary: { ...plate.summary, applied: { ...plate.summary.applied, dof, value, control } } } as Fields);
  };
  assert.deepEqual(rows([[0, 139, 0], [0, -57, 0]])?.kinds, ["tension"]); // pulled at a hole: pressed beside it, 41 on the whole
  assert.deepEqual(rows([[0, -139, 0], [0, 57, 0]], 2, -8000)?.kinds, ["compression"]);
  assert.deepEqual(rows([[0, 139, 0], [0, -138, 0]])?.kinds, ["tension", "compression"]); // between two held ends
  assert.deepEqual(rows([[0, 276, 100], [0, -76, 100]], 1, 20000, "2 loads")?.kinds, ["tension", "shear"]); // pulled and swayed
  assert.deepEqual(rows([[0, 31, 44], [0, -31, 44]], 1, 0.4, "0 loads", "displacement"), { kinds: ["shear"], axis: "x", sign: 1, words: "shear along x" }); // a swayed edge
  assert.deepEqual(rows([[8, 177, 0]], 2, 0.4, "0 loads", "displacement"), { kinds: ["tension"], axis: "y", sign: 1, words: "tension along y" }); // a moved edge has an axis
  assert.equal(rows([[50, 100, 0]], 2, 20000, "2 loads")?.sign, 0);
});

test("an axis is plain only beside the one load it belongs to, with its sign, and only with nothing left behind it", () => {
  for (const words of ["with a load along y", "with a load along +y", "with a load along y and no load along x", "if I pull it along +y", "if I apply the load along y"]) assert.doesNotMatch(ask(`Does it hold ${words}?`, "plate-results").heading, /^This result is for/, words);
  for (const words of ["What load does the bottom edge carry in x?", "Does the support push in x?", "Why does it carry load in x?", "Does it fail in tension, compression or shear?"]) assert.doesNotMatch(ask(words, "plate-results").heading, /^This result is for/, words);
  for (const words of ["with a load along y and one along x", "with a load along y off centre", "with a load along y harder than this", "with a load along y for a year", "with no load along x and a load at 45 degrees", "if I apply the load along x", "if I pull it along -y", "with a load along -y"])
    for (const page of ["plate-results", "imported"]) assert.match(ask(`Does it hold ${words}?`, page).heading, /^This result is for|^Failure over time is not checked/, `${page}: ${words}`);
  const form = { test: "plate" } as never, several = solvedCase(loaded([-15, 100, 0], 2), {}), face = solvedCase(stored("studio-plate"), {});
  for (const words of ["Does it hold if I pull it along x?", "Does it hold if I push it along y?", "Does it hold if I apply the load along x?"]) assert.ok(otherCase(words, form, several), words); // several loads: no axis is its own
  assert.ok(otherCase("Does it hold if I push it along y?", form, face)); // a plate loaded on its face
});
