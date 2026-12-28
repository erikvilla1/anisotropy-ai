/** The gaps of a pasted message are shortened the same way on the page and on the server (ADR-0144 amendment 48). */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { gapsShortened, typedMessage } from "../lib/message-text";

type Part = [string, number];
const { cases } = JSON.parse(readFileSync("tests/fixtures/message-gaps.json", "utf8")) as { cases: { name: string; text: Part[]; kept: Part[] }[] };
const whole = (parts: Part[]): string => parts.map(([part, times]) => part.repeat(times)).join("");

for (const { name, text, kept } of cases) test(`gaps: ${name}`, () => {
  assert.equal(gapsShortened(whole(text)), whole(kept));
  assert.equal(gapsShortened(whole(kept)), whole(kept)); // a shortened message is left alone, so the server changes nothing the page has sent
});

test("what is sent has nothing round it, and its number, its unit and its words are the ones typed", () => {
  assert.equal(typedMessage(`   Pull it with 12${" ".repeat(900)}kN  \n\n`), `Pull it with 12${" ".repeat(40)}kN`);
  const typed = `a ${" ".repeat(500)} 1.5\t\t\n${"\n".repeat(90)} mm`;
  assert.deepEqual(typedMessage(typed).split(/\s+/), typed.trim().split(/\s+/));
});
