import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { bannedIn } from "../lib/studio-copy";

// Every tool a model may be offered, each defined once (ADR-0183, `lib/tool-list.json`): a planner's model and a client's model read every
// word of it, each tool's words, a door's own words, what a step takes and each argument's description, so none names a program, a file or
// a part of this machine the product never names (ADR-0091). A hand-written MCP tool keeps the terms it already said on main, each where it
// stands (`tests/fixtures/tool-list/allowed-words/`). The API's own test holds the file to `api/src/anisotropy_api/tool_list.py`.

type Schema = { description?: string; properties?: Record<string, Schema>; items?: Schema; anyOf?: Schema[]; $defs?: Record<string, Schema> };
type Tool = {
  id: string; words: string; takes: Record<string, string>; input: Schema | null;
  words_for: Record<string, string>; takes_for: Record<string, Record<string, string>>;
};
type Listed = { about: string; tools: Tool[] };
const listed = JSON.parse(readFileSync("lib/tool-list.json", "utf8")) as Listed;
const ALLOWED_DIR = "tests/fixtures/tool-list/allowed-words";
const allowed: Record<string, string[]> = Object.assign({}, ...readdirSync(ALLOWED_DIR).filter((name) => name.endsWith(".json"))
  .map((name) => JSON.parse(readFileSync(`${ALLOWED_DIR}/${name}`, "utf8")) as Record<string, string[]>));

function described(where: string, schema: Schema | null | undefined): (readonly [string, string])[] {
  if (!schema) return [];
  return [
    ...(schema.description ? [[where, schema.description] as const] : []),
    ...Object.entries(schema.properties ?? {}).flatMap(([name, inner]) => described(`${where}.${name}`, inner)),
    ...described(`${where}[]`, schema.items),
    ...(schema.anyOf ?? []).flatMap((inner) => described(where, inner)),
    ...Object.entries(schema.$defs ?? {}).flatMap(([name, inner]) => described(`${where}.$defs.${name}`, inner)),
  ];
}

function placed(): (readonly [string, string])[] {
  return [["about", listed.about] as const, ...listed.tools.flatMap((tool) => [
    [tool.id, tool.words] as const,
    ...Object.entries(tool.words_for).map(([door, words]) => [`${tool.id}@${door}`, words] as const),
    ...Object.entries(tool.takes).map(([name, words]) => [`${tool.id}.${name}`, words] as const),
    ...Object.entries(tool.takes_for).flatMap(([door, takes]) =>
      Object.entries(takes).map(([name, words]) => [`${tool.id}@${door}.${name}`, words] as const)),
    ...described(tool.id, tool.input),
  ])];
}

test("no word of the tool list names what the product never names, but where a hand-written MCP tool already did", () => {
  const found = placed().flatMap(([where, text]) =>
    bannedIn(text).filter((term) => !(allowed[where] ?? []).includes(term)).map((term) => `${where}: ${term}`));
  assert.deepEqual(found, []);
  assert.ok(listed.tools.length >= 7);
});

test("every word allowed is still said where it is allowed, so the allowances only shrink", () => {
  const said = new Map<string, Set<string>>();
  for (const [where, text] of placed()) {
    for (const term of bannedIn(text)) said.set(where, new Set([...(said.get(where) ?? []), term]));
  }
  const stale = Object.entries(allowed).flatMap(([where, terms]) =>
    terms.filter((term) => !said.get(where)?.has(term)).map((term) => `${where}: ${term}`));
  assert.deepEqual(stale, []);
});
