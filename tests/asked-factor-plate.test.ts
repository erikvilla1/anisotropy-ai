import assert from "node:assert/strict";
import test from "node:test";
import { banks, talk } from "./assistant-questions/harness";

/** The coupon and the plate judged at the factor of safety or the load asked for, and a requirement of an earlier message said on the wing, the
 * coupon and the plate (ADR-0099 amendment 22). */
const ask = (page: string, words: string, after: string[] = []) => {
  const { route, said } = talk({ ask: words, after, kind: "yes-no", style: "plain", route: "plan", page } as never, true);
  return { route, heading: said.heading, first: said.lines?.[0] ?? "", all: [said.heading, ...(said.lines ?? [])].join(" | ") };
};
const PAGES = [["results", "coupon", 1.032], ["plate-results", "plate", 1.678]] as const;
const LEVELS: [string, number, string][] = [["a safety factor of three and a half", 3.5, "a factor of safety of 3.5"], ["a factor of safety of 1.2", 1.2, "a factor of safety of 1.2"], ["a 3:1 safety factor", 3, "a factor of safety of 3"],
  ["twice the load", 2, "2 × the load"], ["one and a half times the load", 1.5, "1.5 × the load"], ["half the load", 0.5, "0.5 × the load"], ["200% of the load", 2, "2 × the load"]];
const HOLDS = ["we want L, does it pass?", "We need L. Is it ok?", "we need L, is it good?", "The customer asks for L; does the N hold?", "does the N hold with L?", "is the N ok under L?", "with L, is it fine?", "Does it pass? We need L.", "can it take L?"];

test("the coupon and the plate: a verdict is the one at the level its message names, wherever it names it", () => {
  for (const [page, noun, ratio] of PAGES) for (const [level, times, words] of LEVELS) {
    for (const wording of HOLDS) {
      const text = wording.replace("L", level).replace(/\bN\b/, noun);
      assert.equal(ask(page, text).heading, ratio >= times ? `Yes, the ${noun} holds at ${words}` : `No, it fails at ${words}`, text);
    }
    assert.equal(ask(page, `${level} is required. does it fail?`).heading, ratio >= times ? `No, the ${noun} holds at ${words}` : `Yes, it fails at ${words}`);
    assert.equal(ask(page, `is it safe with ${level}?`).heading, ratio >= times ? `The ${noun} holds at ${words}` : `It fails at ${words}`);
    assert.ok(ask(page, `which ply fails first with ${level}?`).first.startsWith(`At ${words} the ${noun} ${ratio >= times ? "holds" : "fails"}: margin of safety`), level);
    assert.ok(ask(page, `what is the margin with ${level}?`).first.startsWith(`Margin of safety at ${words}: ${ratio} / ${times} - 1 = `), level);
    assert.equal(ask(page, `what is the largest stress with ${level}?`).route, "other-case", level);
  }
  assert.match(ask("results", "what is the margin at twice the load with a safety factor of 1.5?").first, /^Margin of safety at 2 × the load and a factor of safety of 1\.5: 1\.032 \/ 3 - 1/);
  for (const wording of ["does it meet a safety factor of 1.5?", "is the safety factor at least 1.5?", "do we have a safety factor of 1.5?"]) assert.equal(ask("results", wording).heading, "No, it fails at a factor of safety of 1.5", wording);
  assert.match(ask("results", "we need a safety factor between 1.5 and 2, does it hold?").all, /^Not compared at .*Which factor of safety do you mean/);
});

test("the coupon and the plate: a question of scaling, and one of the setup, are answered as before", () => {
  for (const words of ["if I double the load does the stress double?", "does it scale with the load?", "how much does the stress go up if I double the load?"]) assert.equal(ask("results", words).route, "followed", words);
  for (const words of ["is my setup ok?", "is it ready to run?", "is it ok?"]) assert.equal(ask("results", words).route, "ready", words);
});

test("the coupon and the plate: no Yes, No or margin of failure leaves without the load it was judged at", () => {
  let judged = 0;
  for (const q of banks().flatMap((b) => b.questions)) {
    const { route, said } = talk(q as never, false), text = [said.heading, ...(said.lines ?? [])].join(" ");
    if ((route !== "failure" && route !== "suggest") || said.kind === "none" || /[Nn]ot known from/.test(text) || !/^(?:results|plate|hole|bend|past|imported)/.test(q.page) || !/\b(?:margin|holds|fails)\b/i.test(text)) continue;
    judged++;
    assert.match(text, /(?:Judged at|the other numbers are at|at) the applied loads?, with no factor (?:of safety|added)/, q.ask);
    if (/^(?:Yes|No), /.test(said.heading)) assert.match(said.heading, / at /, q.ask);
  }
  assert.ok(judged > 25, String(judged));
});

/** Requirements in ordinary words, with and without the name of a factor of safety. */
const SAID = ["Take a knock-down of 0.8 for heat.", "We need a safety factor of 3.", "The customer requires a factor of safety of three.", "Our spec calls for a factor of 3 on everything.", "The requirement is a factor of three against failure.", "We design to a factor of 3.", "We work to three on ultimate.", "Our rule is three on failure.", "The reserve factor must be at least 3.", "It must carry three times the load.",
 "It has to take three times what it sees in service.", "The part must survive triple the load.", "Minimum FoS is 3.", "Design factor: 3", "The regulation asks for a reserve of 3 on failure.", "It should be at least three times stronger than it needs to be.", "We need a margin of safety of 2.", "Keep a 3:1 margin on strength please.", "The standard wants a threefold reserve.", "Our stress office insists on 3.0 as the factor.", "Stresses must stay under a third of the strength.",
 "They want 300% of the working load.", "This one needs three to one against breaking.", "Loads are to be factored by 3 for sign off, factor 3 that is.", "We have to show a factor between 2 and 3.", "I was told to use a design factor of three.", "The authority requires a 3x safety margin.", "Safety is important here, we want 3 on it.", "Everything we build has a factor of 3 in hand.", "It must be good for three times the applied load."];
/** Messages that state no level of the load. */
const NOT = ["what is the largest stress in ply 4?", "which ply fails first?", "The layup is [0/90]2s.", "It is 25 mm wide and 200 mm long.", "make it twice as wide", "what is the strength ratio?", "The material is IM7/8552.", "What does a factor of safety mean?", "Which failure criterion should I use, 1 or 2?", "Run the analysis", "The mesh needs elements twice as fine.", "what is the margin at ply 2?", "The hole needs to be 3 times the thickness.", "Units: mm, N, MPa", "I need two numbers from this.", "The fibre must run at 45 degrees.", "Show me the margins of 3 cases"];
const PLAIN: Record<string, string[]> = { wing: ["does it pass?", "what is the lowest margin?"], results: ["does it hold?", "is it ok?", "which ply fails first?", "what is the margin?"], "plate-results": ["does it fail?", "is it ok?", "is it safe?"] };
const TOLD = /which you named before|Not judged at what you said before/;

test("the wing, the coupon and the plate: a requirement of an earlier message is said before the answer, however it is worded", () => {
  for (const [page, asks] of Object.entries(PLAIN)) for (const words of asks) {
    for (const earlier of SAID) assert.match(ask(page, words, [earlier]).first, TOLD, `${page}: ${earlier} ${words}`);
    for (const earlier of NOT) assert.doesNotMatch(ask(page, words, [earlier]).all, TOLD, `${page}: ${earlier} ${words}`);
  }
  assert.match(ask("results", "does it hold?", ["We need a safety factor of 3."]).first, /^At a factor of safety of 3, which you named before, the coupon fails: margin of safety 1\.032 \/ 3 - 1 = /);
  assert.match(ask("results", "does it hold at 10 kN?", ["We need a safety factor of 3."]).first, /^At a factor of safety of 3, which you named before/); // a load named leaves the factor open
  for (const page of ["results", "wing"]) {
    assert.doesNotMatch(ask(page, "does it hold at a factor of safety of 1.2?", ["We need a safety factor of 3."]).all, TOLD);
    assert.doesNotMatch(ask(page, page === "wing" ? "does it pass?" : "does it hold?", ["We need a safety factor of 3.", "Forget the safety factor."]).all, TOLD);
  }
  assert.doesNotMatch(ask("results", "does it hold?", ["double the load and run it"]).all, TOLD);
});
