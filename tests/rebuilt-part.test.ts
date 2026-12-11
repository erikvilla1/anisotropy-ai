import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { REBUILT_DESIGN, REBUILT_NAME, rebuiltAxes, sizeRole, sizeUnit } from "../lib/rebuilt-part";
import { designRows, designWords, sizeSources } from "../lib/one-tree";
import { readPartMatch } from "../lib/studio-api";

// A part rebuilt from its own file as named sizes (ADR-0226): the page says each size from its name in the API's own words
// (tests/fixtures/rebuilt-size-words.json holds both to one list), shows the sizes as the agent's proposal until taken, and reads the
// match's source and notes.
const words = JSON.parse(readFileSync("tests/fixtures/rebuilt-size-words.json", "utf8")) as {
  design: string; name: string; sizes: { name: string; beside?: string[]; role: string; unit: string }[];
};

test("each size of a rebuilt part is said from its name and the part's other names in the API's words", () => {
  assert.equal(REBUILT_DESIGN, words.design);
  assert.equal(REBUILT_NAME, words.name);
  for (const size of words.sizes) {
    assert.equal(sizeRole(size.name, [size.name, ...(size.beside ?? [])]), size.role, size.name);
    assert.equal(sizeUnit(size.name), size.unit, size.name);
  }
});

const rebuilt = {
  design: REBUILT_DESIGN, name: REBUILT_NAME, kind: "plate", source: "file",
  notes: ["The file's wall is 3 mm thick. The sizes are its mid-surface's: the layup gives the thickness."],
  drawn: { schema: "anisotropy.drawn-part.v2", sizes: { width_mm: 80, hole_count: 3 }, moves: [] },
  sizes: [{ name: "width_mm", role: "the part's width, across it (x)", value: 80, unit: "mm", measured: true },
    { name: "hole_count", role: "how many holes in a row", value: 3, unit: "count", measured: true }],
};

test("the match says where it came from: a library design's, or the part rebuilt from its file with its notes", () => {
  const match = readPartMatch({ state: "matched", match: rebuilt })!;
  assert.equal(match.source, "file");
  assert.deepEqual(match.notes, rebuilt.notes);
  const library = readPartMatch({ state: "matched", match: { ...rebuilt, source: undefined, notes: undefined, design: "lightened-plate" } })!;
  assert.deepEqual([library.source, library.notes], ["library", []]);
  assert.equal(readPartMatch({ state: "none", match: null, why_not: ["Its outline has curved edges"] }), null);
});

test("a rebuilt part's sizes are the agent's proposal until taken, then the file's, and the words say how near its drawing lay", () => {
  const proposed = { name: REBUILT_NAME, proposed: true, sizes: rebuilt.sizes, from: "file" as const, notes: rebuilt.notes };
  assert.equal(designWords(proposed), "No design of the library is this part, so the CAD agent rebuilt it from your file as 2 named sizes and drew it "
    + "again: the drawing is your part to within 0.01 mm. The file's wall is 3 mm thick. The sizes are its mid-surface's: the layup gives the thickness. "
    + "Use them and the part is that drawing from here on, in its own axes: x across it, y along it.");
  assert.deepEqual(designRows(proposed).map((r) => [r.id, r.label, r.value, r.source, r.proposed]), [
    ["design", "This part is", REBUILT_NAME, "agent", true],
    ["width_mm", "The part's width, across it (x)", "80 mm", "agent", true],
    ["hole_count", "How many holes in a row", "3", "agent", true]]);
  const taken = { ...proposed, proposed: false };
  assert.equal(designWords(taken), "This part is your file, rebuilt as 2 named sizes. Name a size and its new value to change it: the part is drawn "
    + "again, and what you set up on it is carried over or said where it cannot be.");
  assert.deepEqual(designRows(taken, sizeSources(taken)).map((r) => [r.source, r.proposed]), [["agent", false], ["file", false], ["file", false]]);
});

test("a part of one section swept along its length is said across, up and along its section (ADR-0226 amendment 15)", () => {
  const names = ["width_mm", "height_mm", "length_mm", "step_x1_mm"];
  assert.equal(rebuiltAxes(names), "x across its section, y along it, z up its section");
  assert.equal(sizeRole("height_mm", names), "the height of the part's section (z), from its bottom to its top: z points from the wall most of its walls stand on toward them, or square to a closed box's widest side");
  assert.equal(rebuiltAxes(["width_mm", "length_mm"]), "x across it, y along it");
});

test("a part rebuilt as a base wall and its flanges is said on its base wall (ADR-0226 amendment 4)", () => {
  const names = ["width_mm", "length_mm", "flanges_a_height_mm", "flanges_a_angle_degrees", "flanges_b_height_mm", "flanges_b_angle_degrees"];
  assert.equal(rebuiltAxes(names), "x across its base wall, y along it, z square to it");
  assert.equal(sizeRole("width_mm", names), "the base wall's width, across it (x)");
  assert.equal(sizeRole("flanges_b_height_mm", names), "the height of each of the flanges B, from the side each stands on");
  assert.equal(sizeRole("width_mm", ["width_mm", "hole_count"]), "the part's width, across it (x)");
});

test("a bent part's bend radius is said at the middle of its wall's thickness (ADR-0226 amendment 5)", () => {
  const names = ["width_mm", "length_mm", "flanges_height_mm", "flanges_angle_degrees", "bend_a_radius_mm", "bend_b_radius_mm"];
  assert.equal(rebuiltAxes(names), "x across its base wall, y along it, z square to it");
  assert.equal(sizeRole("bend_a_radius_mm", names), "the radius of bends A, at the middle of the wall's thickness (half the thickness more "
    + "than inside each bend): the 1st radius met building the flanges out from the base wall");
  assert.equal(sizeUnit("bend_a_radius_mm"), "mm");
});

test("a flange's holes are said along it and up it (ADR-0226 amendment 6)", () => {
  const names = ["width_mm", "length_mm", "flange_height_mm", "flange_angle_degrees", "hole_diameter_mm", "hole_2_along_mm", "hole_2_count"];
  assert.equal(sizeRole("hole_2_along_mm", names), "where the first hole 2's centre is along its flange, from the end of the edge the flange stands on");
  assert.equal(sizeRole("cutout_height_mm", names), "the height of the cutout: along the base wall (y), or up from the edge in a flange");
  assert.equal(sizeRole("cutout_height_mm", ["cutout_height_mm"]), "the height of the cutout, along the part (y)");
  assert.equal(sizeUnit("hole_2_along_mm"), "mm");
});

test("a tab is said by its length and where its middle is along its side (ADR-0226 amendment 7)", () => {
  const names = ["width_mm", "length_mm", "flanges_height_mm", "flanges_angle_degrees", "flanges_length_mm", "flanges_along_mm", "flanges_along_2_mm"];
  assert.equal(sizeRole("flanges_length_mm", names), "the length of each of the flanges along the side each stands on (a tab, along part of it)");
  assert.equal(sizeRole("flanges_along_2_mm", names), "where the middle of a flange is along the side it stands on, from the end of that side (the 2nd such place)");
  assert.equal(sizeRole("flange_b_along_mm", ["flange_b_height_mm"]), "where the middle of flange B is along the side it stands on, from the end of that side");
  assert.equal(sizeRole("length_mm", names), "the base wall's length, along it (y)");
  assert.equal(sizeUnit("flanges_along_2_mm"), "mm");
});

test("a part rebuilt as its NACA airfoil is said in its chord's axes, from the nose (ADR-0226 amendment 3)", () => {
  const names = ["chord_mm", "hole_a_diameter_mm", "hole_a_x_mm", "hole_a_count", "hole_a_pitch_mm"];
  const sizes = names.map((name, k) => ({ name, role: sizeRole(name, names), value: [450, 30, 160, 3, 42.5][k], unit: sizeUnit(name), measured: true }));
  const rib = { name: REBUILT_NAME, proposed: true, sizes, from: "file" as const,
    notes: ["Its outline is the NACA 0012 airfoil, 450 mm chord, as the four-digit formula draws it."] };
  assert.equal(designWords(rib), "No design of the library is this part, so the CAD agent rebuilt it from your file as 5 named sizes and drew it "
    + "again: the drawing is your part to within 0.01 mm. Its outline is the NACA 0012 airfoil, 450 mm chord, as the four-digit formula draws it. "
    + "Use them and the part is that drawing from here on, in its own axes: x along its chord from the nose, y toward its upper surface.");
  assert.deepEqual(designRows(rib).slice(1, 4).map((r) => [r.label, r.value]), [
    ["The chord of the part's airfoil outline, from its nose to its trailing edge (x)", "450 mm"],
    ["The diameter of each hole A", "30 mm"],
    ["Where the first hole A's centre is, along the chord from the nose (x)", "160 mm"]]);
});

test("a match's motion is read when it is a rotation and a shift, and left out when it is not", () => {
  const motion = { rotation: [[0, 1, 0], [-1, 0, 0], [0, 0, 1]], shift_mm: [0, 125, -1.5] };
  const read = readPartMatch({ state: "matched", match: { ...rebuilt, motion } })!;
  assert.deepEqual(read.motion, motion);
  for (const bad of [null, { rotation: [[1, 0, 0]], shift_mm: [0, 0, 0] }, { ...motion, shift_mm: [0, Number.NaN, 0] }, { rotation: motion.rotation }]) {
    assert.equal(readPartMatch({ state: "matched", match: { ...rebuilt, motion: bad } })!.motion, null);
  }
});
