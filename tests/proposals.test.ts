import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { blankDraft, readLayupLine, type LaminateDraft } from "../lib/laminate-chat";
import { expandLayup } from "../lib/layup";
import { parseLayup, parseWrittenLayup, readMessage } from "../lib/studio-chat";
import {
  NOT_USED_THROUGH, PLATE_LATER, PLY_THICKNESS_TAKES, TEST_TAKES, alreadySet, plateLater, couponOffer, couponRowsFrom, laminateDraftFrom, laminateOffer, laminateUnit, laminateUnitNeeded,
  leftUnanswered, NOT_USED, NOT_WORKED_OUT, notAnswered, proposalLabel, proposalNote, unreadLines,
} from "../lib/proposals";
import { readProposalAnswer, type Proposal } from "../lib/studio-api";
import { asPlate, blankForm, exampleForm, PLATE_TEST } from "../lib/studio-form";

const p = (key: string, value: string, unit: string | null = null, label = key): Proposal =>
  ({ key, label, value, unit, written_value: value, written_unit: unit, quote: `${key} ${value}` });

test("a coupon offers its choices, its numbers in its own system's units, the layup and each ply's angle, the loading, and shows the model no name or source", () => {
  const form = { ...exampleForm("2026-11-10"), filled_by: "A. Engineer", notes: "for the review", own_name: "X-Lamina", own_source: "a datasheet" };
  const { rows, form: view } = couponOffer(form);
  const byKey = Object.fromEntries(rows.map((r) => [r.key, r]));
  assert.deepEqual([byKey.length.unit, byKey.own_E1.unit, byKey.force.unit, byKey.displacement.unit], ["mm", "MPa", "N", "mm"]);
  assert.equal(byKey.own_nu12.unit, undefined);
  assert.equal(byKey.test.kind, "choice");
  assert.ok(byKey.test.choices!.some((c) => c.value === "open-hole tension" && c.label === "Open-hole tension"));
  assert.ok(byKey.library.choices!.some((c) => c.value === "im7-8552"));
  assert.equal(byKey.layup.kind, "notation");
  for (const key of ["value", "units", "filled_by", "own_name", "own_source", "notes", "ply_5", "mesh_nx", "tab_bevel", "name_part"]) assert.equal(byKey[key], undefined, key);
  // each stated ply's angle is a row of its own, so one ply can be changed by its number (ADR-0121 amendment 5)
  assert.deepEqual([byKey.ply_1.kind, byKey.ply_4.kind], ["angle", "angle"]);
  assert.equal(byKey.ply_3.label, "Ply 3 angle, counted from the bottom, its mirror with it");
  assert.deepEqual(couponRowsFrom([p("ply_3", "30")]).rows, { ply_3: "30" });
  assert.equal(view.layup, "[45/0/-45/90]s");
  for (const key of ["filled_by", "notes", "own_name", "own_source", "date", "ply_1"]) assert.equal(view[key], undefined, key);
  const inches = couponOffer({ ...blankForm("in-ksi"), units: "in-ksi" }).rows;
  assert.deepEqual(["length", "own_E1", "force"].map((k) => inches.find((r) => r.key === k)!.unit), ["in", "ksi", "lbf"]);
  // the ply thickness takes one number, or one per ply row when the plies differ (ADR-0046 amendment 10, ADR-0088 amendment 4)
  assert.deepEqual([byKey.ply_thickness.kind, byKey.ply_thickness.unit, inches.find((r) => r.key === "ply_thickness")!.unit], ["numbers", "mm", "in"]);
  // the card shows the label; what the row takes beyond one number is said to the model alone (ADR-0088 amendment 4)
  assert.deepEqual([byKey.ply_thickness.label, byKey.ply_thickness.takes], ["Ply thickness (mm)", PLY_THICKNESS_TAKES]);
  assert.deepEqual([proposalLabel(p("ply_thickness", "0.125", "mm", "Ply thickness (mm)")), proposalLabel(p("ply_thickness", "0.1, 0.1, 0.4", "mm", "Ply thickness (mm)")),
    proposalLabel(p("force", "100", "N", "Force applied (N)"))], ["Ply thickness", "Ply thickness, each ply row from the bottom", "Force applied"]);
  // an own material's symbol is said in words beside it (criterion 8)
  assert.deepEqual([proposalLabel(p("own_F1t", "2205", "MPa", "Own material: F1t (MPa)")), proposalLabel(p("own_F6", "114", "MPa", "Own material: F6 (MPa)"))],
    ["Own material: F1t, tensile strength along the fibres", "Own material: F6, in-plane shear strength"]);
  // the loading and the ply thickness are amounts: the test sets the direction (ADR-0088 amendment 5); nothing else is offered as one
  assert.deepEqual(rows.filter((r) => r.positive).map((r) => r.key).sort(), ["displacement", "force", "ply_thickness"]);
  assert.deepEqual(couponRowsFrom([p("ply_thickness", "0.1, 0.1, 0.4", "mm")]).rows, { ply_thickness: "0.1, 0.1, 0.4" });
});

test("ticked coupon proposals fill the ply rows from the notation and set the loading type with its value", () => {
  const { rows, notes } = couponRowsFrom([p("layup", "[0/90]2s"), p("force", "10000", "N"), p("length", "250", "mm"), p("test", "open-hole tension")]);
  assert.deepEqual(notes, []);
  assert.equal(rows.ply_1, "0");
  assert.equal(rows.ply_4, "90");
  assert.equal(rows.ply_5, "");
  assert.equal(rows.symmetric, "yes");
  assert.deepEqual([rows.control, rows.value, rows.length, rows.test], ["force", "10000", "250", "open-hole tension"]);
  assert.deepEqual(couponRowsFrom([p("displacement", "1", "mm")]).rows, { control: "displacement", value: "1" });
  const bad = couponRowsFrom([p("layup", "quasi-isotropic")]);
  assert.deepEqual(bad.rows, {});
  assert.match(bad.notes[0], /not a layup the page reads/);
});

test("a layup proposed as a plain list of plies fills the rows as listed, and its own mirror wins over a Symmetric row ticked beside it", () => {
  // the API keeps a layup only when it reads it whole (ADR-0088 amendment 7): a list of angles bottom first, brackets or none
  const listed = couponRowsFrom([p("symmetric", "yes"), p("layup", "0, 30, -30, 90, 90, -30, 30, 0")]);
  assert.deepEqual(listed.notes, []);
  assert.deepEqual(["ply_1", "ply_4", "ply_8", "ply_9", "symmetric"].map((k) => listed.rows[k]), ["0", "90", "0", "", "no"]);
  // the order of the ticks does not matter: the layup is applied last
  assert.deepEqual(couponRowsFrom([p("layup", "0/60/-60"), p("symmetric", "yes")]).rows.symmetric, "no");
  assert.deepEqual(couponRowsFrom([p("layup", "[0/60]s"), p("symmetric", "no")]).rows.symmetric, "yes");
  const tooMany = couponRowsFrom([p("layup", Array.from({ length: 40 }, () => "0").join(", "))]);
  assert.deepEqual(tooMany.rows, {});
  assert.match(tooMany.notes[0], /more plies than its \d+ rows/);
});

test("the layups the API's guard is tested on read the same on both pages: the coupon fills its rows, the laminate its stack", () => {
  // the shared table (tests/fixtures/layups/written.json), which api/tests/test_proposals.py reads with the guard's own reader
  const { layups } = JSON.parse(readFileSync("tests/fixtures/layups/written.json", "utf8")) as
    { layups: { written: string; plies: number[] | null; symmetric?: boolean }[] };
  for (const { written, plies, symmetric } of layups) {
    const read = parseWrittenLayup(written);
    // a message and a layup box are read by `parseLayup`, which looks for a layup within the text: no mark behind its bracket is lost (the review of PR 1134)
    if (written.trim().startsWith("[") && !written.includes(" with ") && !written.includes(" and ")) assert.deepEqual(parseLayup(written), plies && { plies, symmetric }, written);
    if (plies === null) {
      assert.equal(read, null, written);
      if (/\](?:[\^²]|_[_{])/.test(written)) assert.deepEqual([readLayupLine(`${written}, 0.125 mm plies`, "SI").layup, readMessage(`Use ${written}, 250 x 25 mm`).rows.ply_1], [null, undefined], written);
      assert.equal(couponRowsFrom([p("layup", written)]).notes.length, 1, written);
      continue;
    }
    assert.deepEqual(read, { plies, symmetric }, written);
    const { rows, notes } = couponRowsFrom([p("layup", written)]);
    assert.deepEqual(notes, [], written);
    assert.deepEqual([...plies.map((_, i) => Number(rows[`ply_${i + 1}`])), rows.symmetric], [...plies, symmetric ? "yes" : "no"], written);
    const whole = symmetric ? [...plies, ...[...plies].reverse()] : plies;
    assert.deepEqual(expandLayup(written).layup?.angles, whole, written);
  }
});

test("every layup the API may keep is one the page applies: angle lists written each way read back to the same plies", () => {
  // a property over made-up stacks, not one case: whatever the model writes in a form the API keeps, the page fills the same rows
  let seed = 7;
  const next = () => (seed = (seed * 48271) % 2147483647);
  const ANGLES = [0, 15, -15, 30, -30, 45, -45, 60, -60, 75, -75, 90];
  for (let n = 0; n < 200; n++) {
    const plies = Array.from({ length: 1 + (next() % 12) }, () => ANGLES[next() % ANGLES.length]);
    for (const written of [plies.join(", "), plies.join("/"), `[${plies.join("/")}]`, plies.join(" / "), plies.join(",")]) {
      const { rows, notes } = couponRowsFrom([p("layup", written)]);
      assert.deepEqual(notes, [], written);
      assert.deepEqual(plies.map((_, i) => Number(rows[`ply_${i + 1}`])), plies, written);
      assert.equal(rows.symmetric, "no", written);
    }
    const mirrored = couponRowsFrom([p("layup", `[${plies.join("/")}]s`)]).rows;
    assert.equal(mirrored.symmetric, "yes");
    assert.deepEqual(plies.map((_, i) => Number(mirrored[`ply_${i + 1}`])), plies);
  }
});

test("a laminate offers each number with the dimension of its units, the conditions that are off, and the problem with no name", () => {
  const draft: LaminateDraft = { ...blankDraft(), system: "SI", material: { own: { name: "X-Lamina", source: "a datasheet", E1: { value: "147", unit: "GPa" }, E2: { value: "", unit: "" },
    G12: { value: "", unit: "" }, nu12: "0.27", F1t: { value: "", unit: "" }, F1c: { value: "", unit: "" }, F2t: { value: "", unit: "" }, F2c: { value: "", unit: "" }, F6: { value: "", unit: "" } } } };
  const offer = laminateOffer(draft);
  const byKey = Object.fromEntries(offer.rows.map((r) => [r.key, r]));
  assert.deepEqual([byKey.E1.dimension, byKey.Nx.dimension, byKey.Mxy.dimension, byKey.delta_T.dimension, byKey.alpha1.dimension, byKey.ply_thickness.dimension],
    ["pressure", "force_per_length", "moment_per_length", "temperature_change", "expansion", "length"]);
  assert.equal(byKey.nu12.dimension, undefined);
  assert.equal(byKey.system.kind, "choice");
  assert.deepEqual(offer.conditions.map((c) => c.id), ["temperature"]);
  assert.deepEqual(offer.form, { system: "SI", E1: "147 GPa", nu12: "0.27" });
  assert.deepEqual(laminateOffer({ ...draft, conditions: ["temperature"] }).conditions, []);
});

test("ticked laminate proposals go in with the unit written, or the system's; a temperature change turns its condition on", () => {
  const { next, notes } = laminateDraftFrom({ ...blankDraft(), system: "SI" }, [
    p("E1", "147", "GPa"), p("E2", "10.3"), p("nu12", "0.27"), p("layup", "[0/90]s"), p("Nx", "100", "N/mm"), p("delta_T", "-270", "degF"),
    p("alpha2", "27", "1e-6/degF"),
  ], []);
  assert.deepEqual(notes, []);
  assert.ok(next.material && "own" in next.material);
  const own = (next.material as { own: Record<string, unknown> }).own;
  assert.deepEqual([own.E1, own.E2, own.nu12], [{ value: "147", unit: "GPa" }, { value: "10.3", unit: "GPa" }, "0.27"]);
  assert.deepEqual(next.layup, { notation: "[0/90]s", angles: [0, 90, 90, 0], symmetric: true });
  assert.deepEqual(next.loads!.Nx, { value: "100", unit: "N/mm" });
  assert.deepEqual(next.loads!.Ny, { value: "", unit: "N/m" });
  assert.deepEqual(next.delta_T, { value: "-270", unit: "degF" });
  assert.deepEqual(next.alphas, { alpha1: { value: "", unit: "1e-6/degC" }, alpha2: { value: "27", unit: "1e-6/degF" } });
  assert.deepEqual(next.conditions, ["temperature"]);
});

test("with no system and no unit written a laminate value is held back, and a ticked condition comes on without a value", () => {
  const { next, notes } = laminateDraftFrom(blankDraft(), [p("E2", "10.3", null, "E2")], ["temperature"]);
  assert.equal(next.material, null);
  assert.match(notes[0], /^E2: no unit written; pick the units/);
  assert.deepEqual(next.conditions, ["temperature"]);
  assert.equal(laminateUnit(p("E2", "10.3"), ""), null);
  assert.equal(laminateUnit(p("E2", "10.3"), "US"), "Msi");
  assert.equal(laminateUnitNeeded("nu12"), false);
  assert.equal(laminateUnitNeeded("Mx"), true);
  const picked = laminateDraftFrom(blankDraft(), [p("system", "mm-MPa"), p("E2", "10300")], []).next;
  assert.equal(picked.system, "mm-MPa");
  assert.deepEqual((picked.material as { own: Record<string, unknown> }).own.E2, { value: "10300", unit: "MPa" });
});

test("the proposals' answer is read only in the shape the API gives", () => {
  const good = { run_id: null, writer: "anthropic", model: "m", proposals: [p("length", "250", "mm")], conditions: [{ id: "temperature", title: "Temperature change", quote: "cooled" }],
    question: null, dropped: [{ key: "width", reason: "not a row on offer" }], reason: null };
  assert.deepEqual(readProposalAnswer(good), { ...good, unread: [], supports: [], loads: [] }); // an older API sends no unread parts and no plate lists
  assert.throws(() => readProposalAnswer({ ...good, proposals: [{ key: "length", value: 250 }] }), /could not be read/); // the reason to the console only
  assert.throws(() => readProposalAnswer({ ...good, dropped: null }), /could not be read/);
});

test("what the model could not use is read with a reason by name, and the page writes the words (ADR-0088 amendment 1)", () => {
  const good = { run_id: null, writer: "anthropic", model: "m", proposals: [], conditions: [], question: null, dropped: [], reason: null,
    unread: [{ quote: "same thing", reason: "refers_back" }, { quote: "compresion", reason: "not_offered" }, { quote: "16 plys", reason: "no_value" }] };
  const read = readProposalAnswer(good);
  assert.deepEqual(read.unread, good.unread);
  assert.deepEqual(unreadLines(read.unread), [
    { quote: "same thing", words: "each message is read on its own, so say the whole change" },
    { quote: "compresion", words: "not something you can set here yet" },
    { quote: "16 plys", words: "says what to change but not what to set it to; say that too" },
  ]);
  // a reason the model phrased, or a part with no words, is not an answer the page shows
  assert.throws(() => readProposalAnswer({ ...good, unread: [{ quote: "compresion", reason: "the workspace is limited" }] }), /could not be read/);
  assert.throws(() => readProposalAnswer({ ...good, unread: [{ reason: "not_offered" }] }), /could not be read/);
  assert.throws(() => readProposalAnswer({ ...good, unread: "compresion" }), /could not be read/);
});

test("a total thickness split over the plies and angles turned from x say how they were written; a converted unit still does (ADR-0088 amendment 9)", () => {
  const split: Proposal = { ...p("ply_thickness", "0.25", "mm"), written_value: "2", written_unit: "mm", over_plies: 8 };
  assert.equal(proposalNote(split), "written 2 mm, the total over 8 plies of equal thickness");
  const turned: Proposal = { ...p("layup", "[90/-45/0]"), written_value: "[0/45/90]", from_axis: "x" };
  assert.equal(proposalNote(turned),
    "your angles count from x (written [0/45/90]); this page counts them from y, along the length, so each turns by 90°: 0 becomes 90");
  assert.equal(proposalNote({ ...p("force", "120", "N"), written_value: "4", written_unit: "N/mm", across: "30 mm" }), "written 4 N/mm across the 30 mm width");
  assert.equal(proposalNote(p("width", "25", "mm")), undefined);
  const answer = { writer: "anthropic", model: "m", question: null, reason: null, conditions: [], dropped: [], proposals: [split, turned] };
  assert.deepEqual(readProposalAnswer(answer).proposals.map((q) => [q.over_plies, q.from_axis]), [[8, undefined], [undefined, "x"]]);
  assert.throws(() => readProposalAnswer({ ...answer, proposals: [{ ...split, over_plies: 2.5 }] }));
  assert.throws(() => readProposalAnswer({ ...answer, proposals: [{ ...turned, from_axis: "z" }] }));
  assert.match(PLY_THICKNESS_TAKES, /total thickness is proposed as written/);
});

test("a ply's properties through the thickness are said to be unused, not missing; the transverse shear moduli are not among them", () => {
  assert.deepEqual(unreadLines([{ quote: "E3 = 9 GPa", reason: "not_offered" }, { quote: "nu13 = 0.3, nu23 = 0.45", reason: "not_offered" },
    { quote: "G23 = 3 GPa", reason: "not_offered" }, { quote: "E3 = 9 GPa", reason: "no_value" }]).map((l) => l.words), [
    NOT_USED_THROUGH, NOT_USED_THROUGH, "not something you can set here yet", "says what to change but not what to set it to; say that too"]);
});

test("words a step could not read as written are said so in the engineer's own words, and that nothing runs without them (ADR-0144 amendment 12)", () => {
  const [line] = unreadLines([{ quote: "a line load of 4 N per millimetre of width", reason: "not_read" }]);
  assert.equal(line.quote, "a line load of 4 N per millimetre of width");
  assert.match(line.words, /could not read it as written/);
  assert.match(line.words, /nothing runs without it/);
});

test("a result asked for that a plan does not answer is said, stays on the card once approved, and a long quote is cut (ADR-0144 amendment 33)", () => {
  const long = `Give the ${"average shear stress in the bond line and ".repeat(8)}the peak`;
  const parts = [{ quote: long, reason: "not_planned" as const }, { quote: "E3 = 9 GPa", reason: "not_offered" as const }];
  const [line] = unreadLines(leftUnanswered(parts));
  assert.equal(leftUnanswered(parts).length, 1);
  assert.match(line.words, /this plan does not answer it/);
  assert.ok(line.quote.length <= 165 && line.quote.endsWith(" …") && long.startsWith(line.quote.slice(0, -2)));
});

test("a finite element check that lacks a value is said to need it, and stays on the card once approved (ADR-0184 amendment 39)", () => {
  const [line] = unreadLines(leftUnanswered([{ quote: "a finite element check of the same numbers", reason: "check_values" }]));
  assert.match(line.words, /not made yet.*width.*Poisson's ratio/);
});

test("a value the message gives and no step uses is listed, and stays with the answer once approved (ADR-0236 amendment 7)", () => {
  const parts = [{ quote: "With a factor of safety of 2", reason: "not_used" as const }], line = [{ quote: "With a factor of safety of 2", words: "not used in this answer" }];
  assert.deepEqual(unreadLines(parts), line);
  assert.deepEqual(unreadLines(leftUnanswered(parts)), line);
  assert.deepEqual(notAnswered(parts), line);
});

test("a question no page answers yet is said so, and stays on the card once approved; a value not taken does not (ADR-0144 amendment 35)", () => {
  const parts = [{ quote: "(c) What load does the panel fail at, and how?", reason: "not_offered" as const }, { quote: "the failure mode", reason: "not_offered" as const },
    { quote: "Xt = 700 MPa", reason: "not_offered" as const }, { quote: "a bit thicker", reason: "no_value" as const }];
  assert.deepEqual(unreadLines(leftUnanswered(parts)), [{ quote: "(c) What load does the panel fail at, and how?", words: NOT_WORKED_OUT },
    { quote: "the failure mode", words: "not something you can set here yet" }]);
});

test("a plate is offered to a message wherever plates are, with what the Test row takes; a row the plate already holds is not proposed again", () => {
  const form = exampleForm("2026-12-09");
  const closed = Object.fromEntries(couponOffer(form, false).rows.map((r) => [r.key, r]));
  assert.ok(!closed.test.choices!.some((c) => c.value === PLATE_TEST));
  assert.equal(closed.test.takes, undefined);
  const open = Object.fromEntries(couponOffer(form, false, true).rows.map((r) => [r.key, r]));
  assert.ok(open.test.choices!.some((c) => c.value === PLATE_TEST && c.label === "Plate, held and loaded on the edges or the face you name"));
  assert.equal(open.test.takes, TEST_TAKES);
  assert.equal(couponOffer(form, true, true).rows.find((r) => r.key === "test")!.choices!.filter((c) => c.value === PLATE_TEST).length, 1);
  const plate = asPlate({ ...form, element_size: "" });
  assert.equal(plate.test, PLATE_TEST);
  assert.ok(alreadySet({ ...plate, width: "25" }, p("width", "25", "mm")));
  assert.ok(!alreadySet({ ...plate, width: "25" }, p("width", "30", "mm")));
  assert.ok(alreadySet(plate, p("layup", "[45/0/-45/90]s")));
  assert.ok(!alreadySet(plate, p("layup", "[0/90]2s")));
});

test("every row offered to the model fits the API's limits on its words, for every test a coupon can be and on a laminate (ADR-0088)", () => {
  // the API refuses the whole request when one row's words are over its limit (ShortText in api/src/anisotropy_api/schemas.py), so a
  // longer `takes` would break every message the model reads
  const schemas = readFileSync("api/src/anisotropy_api/schemas.py", "utf8");
  const limit = Number(/^ShortText = Annotated\[str, Field\(min_length=1, max_length=(\d+)\)\]/m.exec(schemas)![1]);
  const keyLimit = Number(/^Key = Annotated\[str, Field\(min_length=1, max_length=(\d+),/m.exec(schemas)![1]);
  assert.ok(limit > 0 && keyLimit > 0);
  const over: string[] = [];
  const check = (where: string, rows: ReturnType<typeof couponOffer>["rows"]) => {
    for (const row of rows) {
      if (row.key.length > keyLimit) over.push(`${where} ${row.key}: key`);
      for (const [name, words] of [["label", row.label], ["takes", row.takes ?? ""]] as const) {
        if (words.length > limit) over.push(`${where} ${row.key}: ${name} has ${words.length} characters`);
      }
      for (const c of row.choices ?? []) if (c.value.length > limit || c.label.length > limit) over.push(`${where} ${row.key}: choice ${c.value}`);
    }
  };
  for (const start of [blankForm(), exampleForm("2026-12-09"), asPlate(exampleForm("2026-12-09"))]) {
    const tests = couponOffer(start, true, true).rows.find((r) => r.key === "test")!.choices!.map((c) => c.value);
    for (const test of tests) for (const all of [true, false]) for (const plates of [true, false]) {
      check(`${test} (all ${all}, plates ${plates})`, couponOffer({ ...start, test }, all, plates).rows);
    }
  }
  check("laminate", laminateOffer(blankDraft()).rows);
  assert.deepEqual(over, []);
  assert.ok(TEST_TAKES.length <= limit && PLY_THICKNESS_TAKES.length <= limit);
});

test("a card that makes the coupon a plate says that what it cannot set yet is read again on the plate; another card does not (ADR-0088 amendment 9)", () => {
  const lines = unreadLines([{ quote: "all four edges simply supported", reason: "not_offered" }, { quote: "E3 = 9 GPa", reason: "not_offered" },
    { quote: "make it thicker", reason: "no_value" }]);
  const making = { proposals: [p("test", PLATE_TEST)] };
  assert.deepEqual(plateLater(lines, making, { test: "unnotched tension" }).map((l) => l.words),
    [PLATE_LATER, NOT_USED_THROUGH, "says what to change but not what to set it to; say that too"]);
  assert.deepEqual(plateLater(lines, making, { test: PLATE_TEST }), lines); // already a plate: its regions were offered
  assert.deepEqual(plateLater(lines, { proposals: [p("width", "25", "mm")] }, { test: "unnotched tension" }), lines);
});

test("words that lean on a past job are said to copy nothing, not to lean on an earlier message (ADR-0222 amendment 8)", () => {
  const [line, earlier] = unreadLines([{ quote: "same supports as the vent cover", reason: "past_job" }, { quote: "same thing", reason: "refers_back" }]);
  assert.equal(line.quote, "same supports as the vent cover");
  assert.equal(line.words, "nothing is copied from a past job, so write out what you want here");
  assert.match(earlier.words, /each message is read on its own/);
});

test("a conversation's answer names every part of the message it leaves out: a result not worked out yet, and a value not used (ADR-0144 amendment 38)", () => {
  assert.deepEqual(notAnswered([{ quote: "What does the joint weigh?", reason: "not_offered" }, { quote: "the plain joint is 3 mm by 40 mm", reason: "not_offered" },
    { quote: "nu23 = 0.45", reason: "not_offered" }, { quote: "what limits it", reason: "not_planned" }]).map((line) => line.words),
  [NOT_WORKED_OUT, NOT_USED, NOT_USED_THROUGH, unreadLines([{ quote: "what limits it", reason: "not_planned" }])[0].words]);
});
