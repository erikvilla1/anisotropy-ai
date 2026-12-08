import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { bannedIn } from "../lib/studio-copy";

// The part agent's tools as the API lists them (ADR-0177, `lib/part-tool-list.json`): a client's model reads every word of the list, its
// tools' words and their arguments' descriptions, so none names a program, a file or a part of this machine the product never names
// (ADR-0091). The API's own test holds the file to `api/src/anisotropy_api/part_tools.py`.

type Listed = { about: string; tools: { name: string; words: string; input: { properties: Record<string, { description?: string }> } }[] };
const listed = JSON.parse(readFileSync("lib/part-tool-list.json", "utf8")) as Listed;

test("no word of the part tools' list names what the product never names", () => {
  const found = [["about", listed.about] as const, ...listed.tools.flatMap((tool) => [
    [tool.name, tool.words] as const,
    ...Object.entries(tool.input.properties).map(([name, schema]) => [`${tool.name}.${name}`, schema.description ?? ""] as const),
  ])].flatMap(([where, text]) => bannedIn(text).map((term) => `${where}: ${term}`));
  assert.deepEqual(found, []);
  assert.equal(listed.tools.length, 8);
});
