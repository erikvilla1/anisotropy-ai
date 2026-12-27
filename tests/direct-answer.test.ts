import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { directBlocks, type DirectAnswer } from "../lib/direct-answer";
import { askDirect } from "../lib/studio-api";

const kept = (name: string): DirectAnswer & { answered: boolean } => JSON.parse(readFileSync(`tests/fixtures/planner/direct-${name}.json`, "utf-8"));
const words = (text: string) => text.replace(/\*\*/g, "").replace(/\s+/g, " ").trim();

test("each thing asked is set apart with its results, and no word of the answer is lost", () => {
  for (const name of ["bonded", "rivets", "asks"]) {
    const { text } = kept(name), blocks = directBlocks(text);
    const said = blocks.flatMap((b) => [b.asked ?? "", ...b.lines.map((l) => (l.value === null ? l.name : `${l.name}: ${l.value}`))]).join(" ");
    assert.equal(words(said), words(text), name);
  }
  const [peak] = directBlocks(kept("bonded").text);
  assert.deepEqual(peak.lines.map((l) => l.value).filter((value) => value !== null), ["25.44 MPa", "37.31 MPa"], "the lower and the higher result stand side by side");
  const rivets = directBlocks(kept("rivets").text);
  assert.equal(rivets[0].lines[0].value, "12");
  for (const name of ["bonded", "rivets"]) {
    const used = directBlocks(kept(name).text).filter((b) => b.used);
    assert.ok(used.length === 1 && used[0].lines.length > 1 && used[0].lines.every((l) => l.value !== null), `${name}: the values used are a list of their own, and no result`);
  }
  const left = rivets.find((b) => b.lines[0]?.name.startsWith("Not checked: "))!;
  assert.ok(left.asked === null && left.lines[0].value === null);
  for (const name of ["bonded", "rivets"]) {
    const assumed = directBlocks(kept(name).text).filter((b) => b.lines[0]?.name.startsWith("Assumed here, as your message does not say: "));
    assert.ok(assumed.length === 1 && assumed[0].asked === null && assumed[0].lines[0].value === null, `${name}: what was assumed is a line of its own, and no result`);
    const granted = directBlocks(kept(name).text).filter((b) => b.lines[0]?.name.startsWith("Taken for granted: "));
    assert.ok(granted.length === 1 && granted[0].asked === null && granted[0].lines[0].value === null, `${name}: what every answer takes for granted is a line of its own, and no result`);
  }
  assert.equal(directBlocks(kept("asks").text)[0].lines[0].value, null, "what is still needed is no result");
});

test("a heading that holds a blank line, and an answer on two joints, are read whole", () => {
  const blocks = directBlocks("A: a bonded joint with applied force 6 kN\nB: a bonded joint with applied force 8 kN\n\n**Find\n\nthe peak**\nA. Peak: 1 MPa\nB. Peak: 2 MPa\n\nIn your message and not used here: “3 mm”.");
  assert.deepEqual(blocks.map((b) => [b.asked, b.lines.map((l) => l.value)]), [[null, [null]], [null, [null]], ["Find the peak", ["1 MPa", "2 MPa"]], [null, [null]]]);
});

test("whatever goes wrong there is no answer, and never an error", async () => {
  const real = globalThis.fetch;
  const answers = (status: number, body: string) => { globalThis.fetch = async () => new Response(body, { status, headers: { "content-type": "application/json" } }); };
  try {
    for (const [status, body] of [[200, JSON.stringify({ answered: false, text: null })], [200, JSON.stringify({ answered: true, text: "" })], [200, "not json"], [503, "{}"], [524, "<html>"]] as const) {
      answers(status, body);
      assert.equal(await askDirect("http://api", "a joint"), null, `${status} ${body}`);
    }
    globalThis.fetch = async () => { throw new TypeError("offline"); };
    assert.equal(await askDirect("http://api", "a joint"), null);
    answers(200, JSON.stringify(kept("bonded")));
    assert.equal((await askDirect("http://api", "a joint"))!.text, kept("bonded").text);
  } finally { globalThis.fetch = real; }
});
