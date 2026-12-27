import assert from "node:assert/strict";
import { test } from "node:test";
import { talk } from "./assistant-questions/harness";

// "If I pull it" is the case solved only where nothing but the load or the level is left after it (ADR-0099 amendment 20)
const ask = (words: string, page: string) => talk({ ask: words, after: [], kind: "yes-no", style: "plain", route: "plan", page } as never, true).said.heading as string;

test("the coupon or the plate pulled another way than solved gets no verdict from the result", () => {
  for (const how of ["if I pull it harder", "if I pull it with a notch", "if I pull it widthwise", "if I pull it at 30 degrees to the fibres", "if I pull it through a bolt", "if I pull it in a different direction", "if I pull it, with a hole in it", "if I pull it and twist it", "if I pull it to 0.5 times the load at an angle",
    "if it is loaded many times", "if it is loaded unevenly", "if the load is off centre", "if the load is higher", "if the load is applied suddenly", "if the load is moved to the corner"])
    for (const page of ["results", "plate-results"]) assert.match(ask(`Does it hold ${how}?`, page), /^This result is for /, `${page}: ${how}`);
  for (const words of ["If I pull it harder, does it hold?", "If I load it off centre does it still hold?"]) for (const page of ["results", "plate-results"]) assert.match(ask(words, page), /^This result is for /, `${page}: ${words}`);
  for (const how of ["if I pull it", "if I push it"]) assert.match(ask(`Does it hold ${how}?`, "plate-settled"), /^This result is for /, how); // pressed by a pressure
});

test("the coupon pulled as it was solved, or to a level that is read, keeps its verdict", () => {
  for (const [words, heading] of [["Does it hold if I pull it?", /^Yes, the coupon holds in tension at 1 mm/], ["Does it hold if I pull it to 1.5 times the load?", /^No, it fails in tension at 1\.5 × the load/], ["If I pull it to 0.5 times the load, does it hold?", /^Yes, the coupon holds in tension at 0\.5 × the load/],
    ["If I pull it at 10 kN does it hold?", /^Yes, the coupon holds in tension at 10 kN/], ["Does it hold if it is loaded to 20 kN?", /^No, it fails in tension at 20 kN/], ["Does it hold if the load goes up to 2 times the load?", /^No, it fails in tension at 2 × the load/]] as [string, RegExp][]) assert.match(ask(words, "results"), heading, words);
  assert.match(ask("Does it hold if I pull it to 1.5 times the load?", "plate-results"), /^Yes, the plate holds at 1\.5 × the load/);
});

test("the way a part is pulled names another case whatever word stands before it, and behind a force", () => {
  for (const words of ["Does it hold when I pull it harder?", "Does it hold once it is pulled harder?", "Does it hold pulled harder?", "Does it hold when it is pulled widthwise?", "Does it hold when loaded at 45 degrees?", "Does it hold with the load at 45 degrees?", "Does it hold with the load applied widthwise?", "When it is pulled with a notch, does it hold?", "Does it hold when pulled and twisted?",
    "Does it hold when I pull it to 0.5 times the load at an angle?", "Does it hold with a force of 12 kN sideways?", "Does it hold with 12 kN on one corner?", "Does it hold if a force of 12 kN is applied off centre?", "Does it hold 12 kN for a year?"]) assert.match(ask(words, "results"), /^This result is for /, words);
});

test("a load that is read takes its own words with it", () => {
  for (const words of ["Does it hold with a force of 12 kN?", "Does it hold with a load of 12 kN?", "Does it hold if a force of 12 kN is applied?", "Does it hold if 12 kN is applied?", "Does it hold if I put 12 kN on it?", "Does it hold if I pull it with a force of 12 kN?", "Does it hold if I pull it with 12 kN of force?", "Does it hold if I pull it in tension to 12 kN?",
    "Does it hold if I pull it lengthwise with 12 kN?", "Does it hold when it is pulled with a force of 12 kN?", "With a force of about 12 kN does it hold?"]) assert.match(ask(words, "results"), /^Yes, the coupon holds in tension at 12 kN/, words);
  for (const words of ["Does it hold when it is pulled?", "Does it hold with the load applied?", "Does it hold with the load as it is?", "Is it strong enough when it is loaded as shown?"]) assert.match(ask(words, "results"), /holds in tension at 1 mm/, words);
});
