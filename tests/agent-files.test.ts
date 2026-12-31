// The development agents' documents stay whole (ADR-0047 amendment 2): every role and loop in docs/agents is a file Claude Code can
// read and has its row in the map, the links between them resolve, the public files name no benchmark and no session, and nothing the
// product's own AI reads names a benchmark (the rule that nothing is hard-coded, docs/agents/loops/benchmark-to-general-fix.md).
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

const AGENTS = "docs/agents";
const ROLES = join(AGENTS, "subagents");
const LOOPS = join(AGENTS, "loops");
const SKILLS = join(AGENTS, "skills");
const MODELS = ["inherit", "opus", "sonnet", "haiku", "fable"];
const EFFORTS = ["low", "medium", "high", "xhigh", "max"];
// A benchmark's id as the private briefs write it. A laminate's B matrix is B11 to B66, so it never reads as one.
const BENCHMARK_ID = /\bB0[1-9]\b/;

const read = (path: string) => readFileSync(path, "utf8");
function must<T>(value: T | null | undefined, why: string): T {
  if (value === null || value === undefined) assert.fail(why);
  return value as T;
}
const markdown = (folder: string) => readdirSync(folder).filter((name) => name.endsWith(".md")).sort();

type Front = { name: string; description: string; model?: string; effort?: string; tools?: string; skills: string[]; body: string };

function front(path: string): Front {
  const text = read(path);
  const match = must(text.match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/), `${path} does not open with a frontmatter between two lines of ---`);
  const out: Record<string, string> = {};
  const skills: string[] = [];
  let list = "";
  for (const line of match[1].split("\n")) {
    const item = line.match(/^\s+-\s+(.+)$/);
    if (item) {
      assert.equal(list, "skills", `${path}: a list under ${list || "nothing"}, and only skills is a list`);
      skills.push(item[1].trim());
      continue;
    }
    const pair = must(line.match(/^([a-z]+):\s*(.*)$/), `${path}: the frontmatter line "${line}" is not "key: value"`);
    out[pair[1]] = pair[2].trim();
    list = pair[2].trim() === "" ? pair[1] : "";
  }
  return { name: out.name ?? "", description: out.description ?? "", model: out.model, effort: out.effort, tools: out.tools, skills, body: match[2] };
}

function files(folder: string, keep: (name: string) => boolean): string[] {
  if (!existsSync(folder)) return [];
  return readdirSync(folder).flatMap((name) => {
    const path = join(folder, name);
    if (statSync(path).isDirectory()) return name === "__pycache__" || name === "node_modules" ? [] : files(path, keep);
    return keep(name) ? [path] : [];
  });
}

test("every role is a subagent file Claude Code can read: its name is its file's, and its model, effort and skills exist", () => {
  const roles = markdown(ROLES);
  assert.ok(roles.length >= 9, "the development roles and the document reviewer");
  for (const file of roles) {
    const path = join(ROLES, file);
    const role = front(path);
    assert.equal(role.name, file.replace(/\.md$/, ""), `${path}: name`);
    assert.match(role.name, /^[a-z][a-z-]+$/, `${path}: a name is lower-case words joined by hyphens`);
    assert.ok(role.description.length >= 80, `${path}: the description says what the role does and when to use it`);
    assert.ok(MODELS.includes(role.model ?? ""), `${path}: model is one of ${MODELS.join(", ")}`);
    if (role.effort !== undefined) assert.ok(EFFORTS.includes(role.effort), `${path}: effort is one of ${EFFORTS.join(", ")}`);
    for (const skill of role.skills) assert.ok(existsSync(join(SKILLS, skill, "SKILL.md")), `${path}: the skill ${skill} is not in ${SKILLS}`);
    assert.ok(role.skills.includes("project-rules"), `${path}: every role loads project-rules first`);
  }
});

test("a development role states its job the same way: what to read first, its rules, and what it does not do, with AGENTS.md read first", () => {
  for (const file of markdown(ROLES)) {
    const path = join(ROLES, file);
    const role = front(path);
    if (!role.description.startsWith("Development role.")) continue;
    assert.ok(role.effort, `${path}: a development role states its effort`);
    for (const heading of ["## Read first", "## Rules", "## What you do not do"]) assert.ok(role.body.includes(`\n${heading}\n`), `${path}: no "${heading}"`);
    const first = role.body.slice(role.body.indexOf("## Read first")).split("\n").find((line) => line.startsWith("1. ")) ?? "";
    assert.ok(first.includes("`AGENTS.md`"), `${path}: the first thing read is AGENTS.md`);
    assert.match(role.description, /Use it when/, `${path}: the description says when to use the role`);
  }
});

test("the map lists every role and every loop, and lists none that is not there", () => {
  const map = read(join(AGENTS, "README.md"));
  for (const [folder, at] of [[ROLES, "subagents"], [LOOPS, "loops"]] as const) {
    const there = markdown(folder).map((file) => `${at}/${file}`);
    for (const path of there) assert.ok(map.includes(`\`${path}\``), `docs/agents/README.md has no row for ${path}`);
    for (const named of map.match(new RegExp(`${at}/[a-z-]+\\.md`, "g")) ?? []) assert.ok(there.includes(named), `docs/agents/README.md names ${named}, which is not there`);
  }
  // The table of models repeats each role's frontmatter, so it cannot say another model than the file.
  for (const file of markdown(ROLES)) {
    const role = front(join(ROLES, file));
    const row = must(map.split("\n").find((line) => line.startsWith(`| \`${role.name}\` |`)), `docs/agents/README.md's table of models has no row for ${role.name}`);
    assert.ok(row.includes(`\`${role.model}\``), `${role.name}: the map's model is not the file's (${role.model})`);
    if (role.effort) assert.ok(row.includes(`\`${role.effort}\``), `${role.name}: the map's effort is not the file's (${role.effort})`);
  }
});

test("a role, a loop or a rule file that names another file of the repository names one that exists", () => {
  const docs = [...markdown(ROLES).map((f) => join(ROLES, f)), ...markdown(LOOPS).map((f) => join(LOOPS, f)), join(AGENTS, "README.md"), join(AGENTS, "threads.md"), "AGENTS.md"];
  for (const path of docs) {
    const text = read(path);
    for (const [, named] of text.matchAll(/`((?:docs|tests|scripts|engine|fea|api|lib|components|mcp-server)\/[\w./-]+\.(?:md|ts|tsx|py|sh|ps1|json))`/g)) {
      // The product's agents' own folder arrives with the agent plan's branch; its README is named before it is on main.
      if (named.startsWith("api/specialists/")) continue;
      assert.ok(existsSync(named), `${path} names ${named}, which is not in the repository`);
    }
    // Inside docs/agents a role or a loop is named from the folder: subagents/<name>.md, loops/<name>.md.
    if (path.startsWith(AGENTS)) for (const [, named] of text.matchAll(/`((?:subagents|loops)\/[a-z-]+\.md)`/g)) assert.ok(existsSync(join(AGENTS, named)), `${path} names ${named}, which is not there`);
    for (const [, n] of text.matchAll(/\bADR-(\d{4})\b/g)) {
      // The records of the agent plan (the one tool list, the agents as files, the orchestrator) arrive with its branch.
      if (["0183", "0185", "0191", "0192"].includes(n)) continue;
      assert.ok(readdirSync("docs/decisions").some((file) => file.startsWith(`ADR-${n}-`)), `${path} names ADR-${n}, which docs/decisions does not hold`);
    }
  }
});

test("the agents' documents are public: they name no benchmark, no session and no private value", () => {
  const docs = [...files(ROLES, (n) => n.endsWith(".md")), ...files(LOOPS, (n) => n.endsWith(".md")), join(AGENTS, "README.md"), join(AGENTS, "threads.md")];
  for (const path of docs) {
    const text = read(path);
    assert.doesNotMatch(text, BENCHMARK_ID, `${path} names a benchmark by its id; the benchmarks' files are private`);
    assert.doesNotMatch(text, /\b(?:cmsg|chan|session|env)_[0-9A-Za-z]{8,}/, `${path} holds a session's or a channel's id (ADR-0028)`);
    assert.doesNotMatch(text, /[\w.+-]+@[\w-]+\.[a-z]{2,}/i, `${path} holds an address`);
  }
});

test("nothing the product's own AI reads names a benchmark", () => {
  // The agents' words and tools, the MCP server, and the banks their answers are held to. A fix is a general ability: a reference
  // value, a pass mark or a hint for one benchmark never goes here. If a customer's own word needs this one, change this test with
  // the founder's yes.
  const read_by_the_ai = [
    ...files("api/src/anisotropy_api", (n) => n.endsWith(".py")),
    ...files("api/specialists", (n) => n.endsWith(".md") || n.endsWith(".json")),
    ...files("mcp-server/src", (n) => n.endsWith(".py")),
    ...files("tests/assistant-questions", (n) => n.endsWith(".json")),
    ...["lib/tool-list.json"].filter((path) => existsSync(path)),
  ];
  assert.ok(read_by_the_ai.length > 40, "the API's modules, the MCP server and the banks are found");
  for (const path of read_by_the_ai) {
    const text = read(path);
    assert.doesNotMatch(text, BENCHMARK_ID, `${path} names a benchmark by its id`);
    assert.doesNotMatch(text, /benchmark/i, `${path} speaks of a benchmark`);
  }
});
