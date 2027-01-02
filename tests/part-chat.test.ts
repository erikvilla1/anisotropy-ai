import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { couponHandoff, drawnAsSolid, PART_REFERENCE_HINT, partReferenceAnswer, readPartAsk, SOLID_FIRST } from "../lib/part-chat";
import { MAX_MESSAGE, readPlanOutput } from "../lib/studio-api";
import { readReferences } from "../lib/studio-api";
import { bannedIn, customerText } from "../lib/studio-copy";

// The part's chat (ADR-0172, ADR-0127 amendment 1): which messages it answers from our reference pages and which it plans, and what it
// shows from the sections the API found. The sections are the API's own answers (tests/fixtures/part-page/part-references.json, written by
// scripts/make-part-page-fixtures.py --references from a running API).
const ANSWERS: Record<string, unknown> = JSON.parse(readFileSync("tests/fixtures/part-page/part-references.json", "utf8")).answers;
const found = (question: string) => readReferences(ANSWERS[question]);

test("a question of rules or theory is answered from our pages; a change, a run or an answer from the result is planned", () => {
  for (const asked of ["what does a strength ratio of 1.5 mean", "why are plus and minus 45 plies on the outside", "is the joint between the spar and the skin modelled",
    "does the check include buckling", "will the upper skin buckle in compression?", "whats a shell model", "explain the strength ratio",
    "should I clamp the root or pin it?", "how are the support reactions worked out from the element forces", "what is the difference between clamped and pinned",
    "are the rib and the skin glued together in the model or just touching", "should my loads be limit or ultimate",
    "is the strength ratio the same thing as a margin of safety"]) {
    assert.deepEqual(readPartAsk(asked), { route: "part-reference" }, asked);
  }
  for (const asked of ["Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0 and run the static check", "clamp the root and solve",
    "can you design the layup for this wing?", "can it repair a dent in the upper skin", "use Tsai-Hill", "what's the weather tomorrow",
    "which wall has the lowest strength ratio?", "what is the largest displacement?", "does it hold?", "is it safe?",
    "solve it and tell me why W2 has the lowest ratio", "design the layup to a strength ratio of 1.5, the skins included",
    "repair a 25 mm hole in the lower skin at x = 200 mm, y = 250 mm, z = -10 mm with 4 steps 12.5 mm long; is the repair strong enough, and what is its margin?",
    // a number of this part's buckling is planned as a solve with its buckling (ADR-0171 amendment 11)
    "what is the buckling load of the panel?", "at what load does the bay buckle?", "what compression makes the web buckle",
    "how much can I press the end before it buckles", "what are its buckling factors?"]) {
    assert.deepEqual(readPartAsk(asked), { route: "plan" }, asked);
  }
  // damage on this part by its size, and the load this part carries, are planned though they say impact or delamination (ADR-0237)
  for (const asked of ["An impact damaged a round area 30 mm across, 5 plies deep from the top, at x = 160 mm, y = 120 mm. How much pressure can it still carry, and what step patch would you suggest?",
    "there is a 3.5 in hole right through the middle", "a 20 mm delamination under the third ply near the left end", "how much load can it still carry with the damage?",
    "what load can the panel take with a step patch?", "the impact went 4 plies deep, 25 mm wide, what is the residual strength"]) {
    assert.deepEqual(readPartAsk(asked), { route: "plan" }, asked);
  }
  for (const asked of ["does the check include impact damage?", "does the check include a 30 mm delamination between plies", "why does impact damage lower the strength",
    "what is a step patch", "is delamination modelled", "what does it mean that a 20 mm hole is modelled as an ellipse"]) {
    assert.deepEqual(readPartAsk(asked), { route: "part-reference" }, asked);
  }
  // a message that answers the plan's question back is planned again with it, whatever it says
  assert.deepEqual(readPartAsk("why does it matter which end is the root?", true), { route: "plan" });
});

test("the answer opens with the first section fit to show and its first paragraph; the rest and the others found are under Details", () => {
  const ratio = partReferenceAnswer(found("what does a strength ratio of 1.5 mean"));
  assert.equal(ratio.heading, "The first-ply strength ratio of a part");
  assert.match(ratio.lead!, /^The check gives each wall its lowest strength ratio: the factor on all the loads together/);
  assert.equal(ratio.from, "From our pages: Thin-walled parts, The first-ply strength ratio of a part");
  assert.match(ratio.details.at(-1)!, /^Sources: /); // where it comes from, last
  assert.deepEqual(ratio.also, ["See also: Allowables and design values, Design values and the margin of safety",
    "See also: Allowables and design values, Mean, B-basis and A-basis"]);
  assert.equal(ratio.hint, null);
  assert.ok(![ratio.heading, ratio.lead].join(" ").includes("1.5"), "no number of the question's is said back as the page's");

  assert.equal(partReferenceAnswer(found("is the joint between the spar and the skin modelled")).heading, "Joints between walls");
  assert.equal(partReferenceAnswer(found("why are plus and minus 45 plies on the outside")).heading, "±45° plies on the outside");
  assert.equal(partReferenceAnswer(found("does the check include buckling")).heading, "When a static check is not enough");
});

test("asked why a strength is less certain at a clamp, or not known from this model at a root, the page answers it in plain words (ADR-0182 amendment 21)", () => {
  for (const asked of ["why is the strength less certain at a clamped edge?", "why is the lowest strength ratio at the root not known from this model?"]) {
    const shown = partReferenceAnswer(found(asked));
    assert.equal(shown.from, "From our pages: Thin-walled parts, The strength at a clamped edge or hole", asked);
    assert.match(shown.lead!, /^A strength ratio read right at a clamped edge or hole is less certain .* The model's clamp is perfectly rigid, and a real support gives a little/);
    assert.match(shown.details[0], /the stress has no finite value in the model.* not known from this model, and the lowest read away from it is given beside it\.$/);
  }
});

test("a section that names a tool of ours is left out and the next one shown; a question the pages do not cover says so and what to ask", () => {
  const sections = found("how are the support reactions worked out from the element forces");
  assert.match(sections[0].title, /CalculiX/); // the finite element page's own section, found first
  const reactions = partReferenceAnswer(sections);
  assert.equal(reactions.heading, "Supports and loads on a part");
  assert.deepEqual(reactions.also, []); // the third names the tool too
  const none = partReferenceAnswer(found("why is the sky blue?"));
  assert.deepEqual(none, { heading: "Our pages do not cover that yet", lead: null, from: null, details: [], also: [], hint: PART_REFERENCE_HINT });
  assert.equal(partReferenceAnswer(null).heading, "Looking in our reference pages…");
  for (const question of Object.keys(ANSWERS)) {
    const shown = partReferenceAnswer(found(question));
    const words = [shown.heading, shown.lead ?? "", shown.from ?? "", ...shown.details, ...shown.also, shown.hint ?? ""].join("\n");
    assert.deepEqual(bannedIn(words), [], question);
    assert.ok(!words.includes("<!--") && !words.includes("$"), question); // no other words line, no equation
  }
});

test("a part opened as the open-hole coupon carries the coupon's sizes and every message said on the part to the coupon's chat (ADR-0171 amendment 6, ADR-0172 amendment 7)", () => {
  // the API's own answer: tests/fixtures/planner/part-plan-coupon.json, written by api/tests/test_part_plans_api.py
  const plan = readPlanOutput(JSON.parse(readFileSync("tests/fixtures/planner/part-plan-coupon.json", "utf8")));
  const [step] = plan.steps;
  assert.equal(step.tool, "coupon");
  const carried = couponHandoff(step, ["Pull the panel along its length to 50 MPa and give me the stress concentration factor at the hole", "  "]);
  const prompt = "An open-hole tension coupon 300 mm long and 60 mm wide, with a 10 mm diameter hole at its centre, pulled along its length, with no tabs and no test standard.\n\n"
    + "Pull the panel along its length to 50 MPa and give me the stress concentration factor at the hole";
  assert.deepEqual(carried, { setUp: prompt, prompt, rows: { units: "mm-MPa", test: "open-hole tension", standard: "none", length: "300", width: "60",
    tab_length: "0", hole_diameter: "10" } }, "shown once in the coupon's chat, as the message its assistant reads, with the sizes as rows (amendment 10)");
  const many = couponHandoff(step, ["the first message, " + "x".repeat(3000), "the second, " + "y".repeat(3000), "the last: what is Kt?"])!;
  assert.ok(many.prompt.length <= MAX_MESSAGE && many.prompt.startsWith("An open-hole tension coupon"), "one message's length at most");
  assert.ok(!many.prompt.includes("the first message") && many.prompt.includes("the second") && many.prompt.endsWith("the last: what is Kt?"),
    "the earliest message left out whole, never the last one's end");
  // a size the server did not give, or gave as no length, carries the words alone: the coupon's chat reads them as it did before
  const unsized = couponHandoff({ change: { ...step.change, width_mm: null } }, ["what is Kt?"])!;
  assert.deepEqual(unsized.rows, {});
  assert.ok(unsized.prompt.startsWith("An open-hole tension coupon 300 mm long"));
  assert.deepEqual(couponHandoff({ change: { ...step.change, length_mm: 1.23456789e3, hole_diameter_mm: 0 } }, ["x"])!.rows, {});
  assert.equal(couponHandoff({ change: { ...step.change, length_mm: 1234.56789 } }, ["x"])!.rows.length, "1234.57");
  assert.equal(couponHandoff({ change: null }, ["anything"]), null);
  assert.equal(couponHandoff({ change: { action: "layup" } }, ["anything"]), null);
});

test("a part drawn as a solid is told from every other refusal by the solve's own sentence, and the chat says what to take first (ADR-0237)", () => {
  const source = readFileSync("fea/src/anisotropy_fea/part_solve.py", "utf8");
  const said = /f"(This part is drawn as solids \(\{named\}\)[^"]*)"\s*"([^"]*)"/.exec(source);
  assert.ok(said, "the solve's sentence is where the page's rule reads it from");
  assert.ok(drawnAsSolid(`${said[1].replace("{named}", "W1")}${said[2]}.`));
  for (const other of [null, undefined, "", "The part has no support.", "The wall is not one this solve takes."]) assert.ok(!drawnAsSolid(other), String(other));
  assert.equal(customerText(SOLID_FIRST), SOLID_FIRST);
});
