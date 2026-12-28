/** What a repair's talk does to the load, said over several messages (ADR-0136 amendment 17): every change is put on the load the talk has come
 * to, in the order said, or the page asks which load is meant. Asked through the page's own reading, on the example stated at 100 N/mm, whose
 * adhesive stays elastic to 237.1 N/mm by hand; each load below was worked by hand. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { talk } from "./assistant-questions/harness";
import { LOAD_CHANGED, readable } from "../lib/factor-words";
import { loadKept, messagesOf } from "../lib/repair-factor";
import { goesOn, unreadStep, type SaidStep } from "../lib/load-steps";

const ELASTIC = "is the adhesive still elastic?";
const ask = (...words: string[]) => {
  const { said } = talk({ page: "repair-solved", after: words.slice(0, -1), ask: words.at(-1)! } as Parameters<typeof talk>[0], false);
  return said as unknown as { heading: string; lines: string[] };
};
const whole = (said: { heading: string; lines: string[] }) => [said.heading, ...said.lines].join(" ");
/** The load the page judges at behind the talk, or "asks" where it gives no Yes and no No and asks for the load. */
const judged = (...talked: string[]): number | "asks" => {
  const said = ask(...talked, ELASTIC), at = /^(Yes|No), by hand: .* at ([\d,.]+) N\/mm$/.exec(said.heading);
  if (!at) { assert.doesNotMatch(said.heading, /^(?:Yes|No)\b/, talked.join(" / ")); assert.match(whole(said), /Give (?:the load asked for|it) as one number|at a time|Give the load it comes to/, talked.join(" / ")); return "asks"; }
  const load = Number(at[2].replace(/,/g, ""));
  assert.equal(at[1], load <= 237.1 ? "Yes" : "No", talked.join(" / "));
  return load;
};

test("every change of the load is put on the one before it, in the order said, never the last one alone", () => {
  for (const [load, ...talked] of [
    [250, "the load is 200 N/mm", "add 50 N/mm"], [250, "suppose the load is 200 N/mm", "the load goes up by 50 N/mm"], [250, "the load is 200 N/mm. Add 50 N/mm to it."],
    [260, "raise the load by 80 N/mm", "add another 80 N/mm"], [260, "the load is doubled", "then raise it by 60 N/mm"], [280, "the load goes up by 40 N/mm", "then double it"],
    [210, "the load is 120 N/mm", "add 60 N/mm", "add 30 N/mm"], [150, "the load is 400 N/mm", "halve it", "lower it by 50 N/mm"], [175, "the load is 150 N/mm", "add 25 N/mm"],
    [240, "assume 200 N/mm", "plus 20 %"], [160, "the load is 200 N/mm", "take 20 % off"], [330, "the load is 300 N/mm", "and an extra 10 %"], [220, "the load is 200 N/mm", "add 60 N/mm", "take 40 N/mm off again"],
    [150, "the load is 300 N/mm", "the load is 150 N/mm"], [290, "the load is 170 N/mm", "increase the load to 290 N/mm"], [220, "the load is 500 N/mm", "the load is 180 N/mm", "add 40 N/mm"],
  ] as [number, ...string[]][]) assert.equal(judged(...talked), load, talked.join(" / "));
  const said = ask("the load is 200 N/mm", "add 50 N/mm", ELASTIC);
  assert.equal(said.heading, "No, by hand: past its elastic limit at 250 N/mm");
  assert.match(said.lines[0], /^You said before: “the load is 200 N\/mm”, then “add 50 N\/mm”\. 250 N\/mm is the 200 N\/mm you said and 50 N\/mm more\./);
});

test("a load taken back leaves the one stated, however it was changed", () => {
  for (const [load, ...talked] of [[100, "suppose the load is doubled", "forget that"], [100, "raise the load by 200 N/mm", "back to the stated load"], [160, "raise the load by 200 N/mm", "forget that", "raise the load by 60 N/mm"]] as [number, ...string[]][])
    assert.equal(judged(...talked), load, talked.join(" / "));
});

test("a step that may count from another load is asked about, with both loads named and no Yes and no No", () => {
  const twice = ask("the load is 200 N/mm", "is it still elastic at twice the load?");
  assert.doesNotMatch(twice.heading, /^(?:Yes|No)\b/);
  assert.match(whole(twice), /2 times which load: the 100 N\/mm stated, which makes 200 N\/mm, or 200 N\/mm, which makes 400 N\/mm\?/);
  assert.match(whole(ask("the load rises by 50 N/mm", "the load rises by 80 N/mm", ELASTIC)), /Which load do you mean|230 N\/mm/);
  assert.match(whole(ask("the load rises by 50 N/mm", "the load rises by 50 N/mm", ELASTIC)), /Which load do you mean: 150 N\/mm \(.*\) or 200 N\/mm \(/);
  for (const talked of [["the load goes up by 50 N/mm", "sorry, by 30 N/mm"], ["double the load", "no, triple it"], ["the load is 200 N/mm", "that is half of it"], ["the load must be 300 N/mm", "the load goes up by 50 N/mm"], ["the load is 200 N/mm", "50 N/mm more in all"]])
    assert.equal(judged(...talked), "asks", talked.join(" / "));
});

test("an amount behind a load takes its place only where the sentence says that it is the load", () => {
  for (const words of ["there is also a gust of 50 N/mm", "50 N/mm in addition for the flap", "the spar passes 60 N/mm into it", "it was 300 N/mm before the redesign", "or 230 N/mm", "give or take 50 N/mm", "± 50 N/mm", "50 N/mm up or down", "± 10%", "230 N/mm at the edge"])
    assert.equal(judged("the load is 200 N/mm", words), "asks", words);
});

test("what is said right behind a load and not read is asked about, or named as not counted, and never left out in silence", () => {
  for (const words of ["go to 300", "up it to 260", "add 60", "230 perhaps?", "with a gust on top", "another sixty", "two of them act at once", "that is per bolt row", "I forgot the flap load", "crank it up", "it is higher in a climb"])
    assert.equal(judged("the load is 200 N/mm", words), "asks", words);
  for (const words of ["allow for the wind", "it is not constant", "the crew may overshoot"]) assert.match(ask("the load is 200 N/mm", words, ELASTIC).lines[0], new RegExp(`^You said before: “the load is 200 N/mm”\\. Not counted in the load: “${words}”\\.`), words);
  for (const words of ["ok, thank you", "the patch has 8 plies", "make the overlap 40 mm", "what is the peel stress?", "one more question", "that is clear", "what should I change?", "what part should I look at?"]) {
    const said = ask("the load is 200 N/mm", words, ELASTIC);
    assert.equal(said.heading, "Yes, by hand: still elastic at 200 N/mm", words);
    assert.doesNotMatch(whole(said), /Not counted/, words);
  }
});

test("a change of the load that was carried out is in the repair's own load, and is not put on it again", () => {
  const preview = (change: object, outcome?: string) => ({ id: 2, role: "assistant", said: { kind: "change", heading: "", lines: [], data: { change } }, ...(outcome ? { outcome } : {}) });
  const marked = (words: string, reply: object) => messagesOf([{ id: 1, role: "user", text: words }, reply, { id: 3, role: "user", text: "add 50 N/mm" }] as never).map((m) => m.includes(LOAD_CHANGED));
  const load = { quantity: "load", value: 200, unit: "N/mm" };
  assert.deepEqual(marked("set the load to 200 N/mm", preview(load, "applied")), [true, false]);
  assert.deepEqual(marked("set the load to 200 N/mm", preview(load)), [false, false]); // a preview not applied changed nothing
  assert.deepEqual(marked("make the steps 20 mm", preview({ quantity: "step_length", value: 20, unit: "mm" }, "applied")), [false, false]);
  assert.equal(readable(`add 50 N/mm\n${LOAD_CHANGED}`).trim(), "add 50 N/mm");
  // the page's talk: the load set to 200 N/mm holds what was said up to there
  assert.equal(judged("raise the load by 60 N/mm", `raise the load by 100 N/mm\n${LOAD_CHANGED}`), 100);
  assert.equal(judged(`raise the load by 60 N/mm\n${LOAD_CHANGED}`, "add 50 N/mm"), 150);
});

test("another way of loading than the strip's own pull gets no Yes and no No, across the width too", () => {
  for (const question of ["is it still elastic at 200 N/mm in the width direction?", "does the bond let go at 200 N/mm at right angles to the strip?"]) assert.doesNotMatch(ask(question).heading, /^(?:Yes|No)\b/, question);
  assert.equal(ask("is it still elastic at 200 N/mm per unit width?").heading, "Yes, by hand: still elastic at 200 N/mm");
});

test("the steps themselves: what goes on from the load the talk has come to", () => {
  const step = (kind: SaidStep["kind"], words: string, size: number): SaidStep => ({ kind, words, size });
  assert.equal(goesOn(step("change", "add 50 N/mm", 50), [], "the load is 200 N/mm"), true);
  assert.equal(goesOn(step("change", "suppose it goes up by 80 N/mm", 80), [step("change", "suppose it goes up by 50 N/mm", 50)], null), false);
  assert.equal(goesOn(step("times", "the load is doubled", 2), [step("change", "add 50 N/mm", 50)], null), false);
  assert.equal(goesOn(step("times", "then double it", 2), [step("change", "add 50 N/mm", 50)], null), true);
  assert.deepEqual([unreadStep("raise the load", true, false), unreadStep("add 50", true, false), unreadStep("allow for the wind", true, false), unreadStep("the patch has 8 plies", true, false), unreadStep("great, thank you", true, false)], ["bare", "some", "aside", "no", "no"]);
});

test("a stress asked at a multiple of one of two loads gets no number, and is asked which load", () => {
  const said = ask("is it still elastic at 200 N/mm?", "what is the largest shear at twice the load?");
  assert.match(said.lines[0], /^2 times which load: the 100 N\/mm stated, which makes 200 N\/mm, or 200 N\/mm, which makes 400 N\/mm\?/);
  assert.doesNotMatch(whole(said), /12\.65/);
});

test("a load said is thrown away only by a sentence that takes it back", () => {
  for (const words of ["keep the steps as before", "everything else as before", "same adhesive as before", "is the peel the same as before?", "never mind the plies", "drop the last step", "forget the step", "yes, 300 N/mm", "say that again", "also check the peel", "keep the load", "back to the plies now"]) assert.equal(judged("the load is 300 N/mm", words), 300, words);
  assert.equal(judged("the load is 300 N/mm", "remove 50 N/mm"), "asks");
  assert.equal(judged("the load is 300 N/mm", "go back to the original load", "double it"), 200);
  // what may drop the subject, or go back to either load, is asked about
  for (const words of ["never mind", "nevermind", "drop it", "back to the first one", "never mind, forget it"]) assert.equal(judged("the load is 300 N/mm", words), "asks", words);
  assert.equal(judged("raise the load by 200 N/mm", "forget it, thanks"), 100);
  assert.equal(judged("raise the load by 200 N/mm", "forget what I said"), 100);
  assert.equal(judged("the load is 300 N/mm", "what is peel?", "forget it"), "asks");
});

test("a multiple behind another thing of the repair is not taken for the load's, and a sentence that compares the load is no step on it", () => {
  for (const talked of [["the overlap is 12.5 mm", "halve it"], ["the bondline is 0.2 mm. Halve it."], ["what is the bondline?", "halve it"], ["how deep is the cut?", "halve it"], ["the taper is 1:30", "halve it"], ["can you list the plies?", "halve it"], ["peel is high", "halve it"], ["I measured the ledge", "halve it"]]) assert.equal(judged("the load is 300 N/mm", ...talked), "asks", talked.join(" / "));
  assert.equal(judged("the load is 300 N/mm", "the adhesive is 0.2 mm thick, so cut it in half"), 300);
  assert.equal(judged("the load is 300 N/mm", "that is 200 N/mm more than before"), 300); // 100 N/mm stated: the same load told again
  assert.equal(judged("the load is 300 N/mm", "i.e. 200 N/mm more"), 300);
  assert.equal(judged("the load is 300 N/mm", "that is 50 N/mm more than before"), "asks");
});

test("a load asked for and not carried out, and a change by a bare number, are asked about", () => {
  for (const talked of [["the load is 200 N/mm", "can you set the load to 300 N/mm?"], ["what about 300 N/mm?"], ["raise it to 300"], ["add 50"], ["+50 N/mm"], ["is it still elastic at 200 N/mm?", "add 50 N/mm"]]) assert.equal(judged(...talked), "asks", talked.join(" / "));
  assert.equal(judged("the load is 200 N/mm", "multiply it by 1.25"), 250);
});

test("a load changed on the page by any hand starts the talk again, also while the chat was hidden, and a card tapped late holds what was said up to it", () => {
  type E = { id: number; role: string; text?: string; said?: unknown; outcome?: string };
  const marks = (list: E[]) => messagesOf(list).map((m) => m.includes(LOAD_CHANGED));
  const sent: E[] = [{ id: 1, role: "user", text: "halve the load" }, { id: 2, role: "assistant", said: { kind: "help", heading: "", lines: [], data: {} } }];
  const at500 = loadKept(sent, "500", "mm-MPa");
  assert.deepEqual(marks(at500), [false]);
  assert.equal(loadKept(at500, "500", "mm-MPa"), at500); // the same list, so that the page comes to rest
  assert.deepEqual(marks(loadKept(at500, "2855", "US")), [false]); // other units, the same load
  assert.deepEqual(marks(loadKept(structuredClone(at500), "250", "mm-MPa")), [true]); // kept and opened again between
  assert.deepEqual(loadKept([], "500", "mm-MPa"), []);
  const card = { id: 2, role: "assistant", said: { kind: "change", heading: "", lines: [], data: { change: { quantity: "load", value: 200, unit: "N/mm" } } } };
  const late = loadKept<E>([{ id: 1, role: "user", text: "the load is 200 N/mm" }, card, { id: 3, role: "user", text: "add 50 N/mm" }], "100", "mm-MPa");
  assert.deepEqual(marks(loadKept(late.map((e) => (e.id === 2 ? { ...e, outcome: "applied" } : e)), "200", "mm-MPa")), [true, false]);
  // typed in another unit than the repair's, the card is known all the same
  const lb = { ...card, said: { ...card.said, data: { change: { quantity: "load", value: 1200, unit: "lb/in" } } } }, tapped = { ...lb, outcome: "applied" };
  const typed = loadKept<E>([{ id: 1, role: "user", text: "the load is 1200 lb/in" }, lb, { id: 3, role: "user", text: "add 50 N/mm" }], "100", "mm-MPa");
  assert.deepEqual(marks(loadKept(typed.map((e) => (e.id === 2 ? tapped : e)), "210.152", "mm-MPa")), [true, false]);
  // of two cards the first is tapped: the load offered on the second is no longer meant
  const two: E[] = [{ id: 1, role: "user", text: "set the load to 300 N/mm" }, { ...card }, { id: 3, role: "user", text: "set the load to 150 N/mm" }, { ...card, id: 4 }, { id: 5, role: "user", text: "add 50 N/mm" }];
  assert.deepEqual(marks(loadKept(loadKept(two, "100", "mm-MPa").map((e) => (e.id === 2 ? { ...e, outcome: "applied" } : e)), "300", "mm-MPa")), [false, true, false]);
  assert.deepEqual(marks(loadKept(loadKept(two.map((e) => (e.id === 4 ? { ...e, outcome: "dismissed" } : e)), "100", "mm-MPa").map((e) => (e.id === 2 ? { ...e, outcome: "applied" } : e)), "300", "mm-MPa")), [false, true, false]);
  // a talk of an older version, opened now with its first card applied before: the load said last still counts
  assert.deepEqual(marks(loadKept(two.map((e) => (e.id === 2 ? { ...e, outcome: "applied" } : e)), "300", "mm-MPa")), [true, false, false]);
  // a card that gave the load the repair had: a later change back to that load is the form's
  const again = loadKept<E>([{ id: 1, role: "user", text: "the load is 200 N/mm" }, { ...card, outcome: "applied" }], "200", "mm-MPa");
  const lower = loadKept<E>(loadKept<E>([...again, { id: 3, role: "user", text: "halve the load" }], "150", "mm-MPa"), "200", "mm-MPa");
  assert.deepEqual(marks(lower), [false, true]);
});
