#!/usr/bin/env node
// What changed, one small file per pull request (ADR-0097 amendment 1). The changelog and the table of decision records are built from
// them, so two pull requests never edit the same list and never clash there:
//
//   changes/<day>-<short-name>.md      its lines: "Added: ...", "Changed: ..." or "Fixed: ...", one sentence and its record each
//   docs/decisions/ADR-NNNN-*.md       its header line "- Index: ...", the sentence of the record's row in docs/README.md
//
//   node scripts/change-files.mjs check --base origin/main   what a pull request into main must hold; run on every one
//   node scripts/change-files.mjs move --base origin/main    takes a branch written the old way to this one: its lines of CHANGELOG.md
//                                                            into a file of changes/, its rows of docs/README.md into the records
//   node scripts/change-files.mjs gather                     the files into CHANGELOG.md and the Index lines into docs/README.md; the
//                                                            merge desk's, about once a week, as a pull request of its own
//
// It reads git and the files only; it needs no install.
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const LOG = "CHANGELOG.md", TABLE = "docs/README.md", DIR = "changes", RECORDS = "docs/decisions";
const KINDS = ["Added", "Changed", "Fixed"];
const LINE = /^(Added|Changed|Fixed): (\S.*)$/;
const ROW = /^\| \[(\d{4})\]\(([^)]+)\) \| (.*) \|$/;
const INDEX = /^- Index:[ \t]*(.*)$/m;

const git = (...args) => execFileSync("git", args, { encoding: "utf8", maxBuffer: 1 << 28, stdio: ["pipe", "pipe", "pipe"] });
const read = (path) => readFileSync(path, "utf8");
const at = (commit, path) => { try { return git("show", `${commit}:${path}`); } catch { return ""; } };
const isChangeFile = (path) => path.startsWith(`${DIR}/`) && path.endsWith(".md") && path !== `${DIR}/README.md`;
const bullets = (text) => text.split("\n").filter((l) => l.startsWith("- ")).join("\n"); // the page's own words are free
const rows = (text) => new Map(text.split("\n").map((line) => line.match(ROW)).filter(Boolean).map((m) => [m[1], { line: m[0], file: m[2], words: m[3] }]));

// The lines of one change file, or what is wrong with it.
export function linesOf(text) {
  const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
  const bad = lines.filter((l) => !LINE.test(l));
  return { lines: lines.filter((l) => LINE.test(l)).map((l) => { const m = l.match(LINE); return { kind: m[1], words: m[2] }; }), bad };
}

export function check(base, author = "") {
  const start = git("merge-base", base, "HEAD").trim();
  const changed = git("diff", "--name-status", "--no-renames", start, "HEAD").split("\n").filter(Boolean).map((l) => ({ how: l[0], path: l.split("\t")[1] }));
  const wrong = [];
  if (changed.some(({ how, path }) => how === "D" && isChangeFile(path))) return ["", []]; // the gathering itself
  const files = changed.filter(({ how, path }) => how !== "D" && isChangeFile(path)).map(({ path }) => path);
  const exempt = author === "dependabot[bot]" || changed.every(({ path }) => path.startsWith("docs/brain/"));
  if (bullets(at(start, LOG)) !== bullets(at("HEAD", LOG))) wrong.push(`${LOG} is no longer edited by hand: its lines come from the files in ${DIR}/.`);
  const before = rows(at(start, TABLE)), after = rows(at("HEAD", TABLE));
  const edited = [...new Set([...before.keys(), ...after.keys()])].filter((n) => before.get(n)?.line !== after.get(n)?.line);
  if (edited.length) wrong.push(`The rows of the decision records in ${TABLE} are no longer edited by hand (${edited.join(", ")}): a row comes from the record's "- Index:" line.`);
  if (wrong.length) wrong.push(`To move what this branch wrote there: node scripts/change-files.mjs move --base ${base}, then commit.`);
  if (!files.length && !exempt && !wrong.length) wrong.push(`No file in ${DIR}/ says what changed. Add one: ${DIR}/README.md shows how.`);
  for (const path of files) {
    const { lines, bad } = linesOf(at("HEAD", path));
    if (!lines.length || bad.length) wrong.push(`${path}: each line starts "Added: ", "Changed: " or "Fixed: "${bad.length ? `; this one does not: ${bad[0].slice(0, 90)}` : ", and it has none"}.`);
  }
  for (const { how, path } of changed) {
    if (how === "D" || !/^docs\/decisions\/ADR-\d{4}-.*\.md$/.test(path)) continue;
    const text = at("HEAD", path);
    const amendments = (t) => (t.match(/^## Amendment \d+/gm) ?? []).length;
    if (amendments(text) <= amendments(at(start, path)) && how !== "A") continue;
    if (!text.match(INDEX)?.[1].trim()) wrong.push(`${path}: the record is new or amended and has no "- Index: <one sentence>" line in its header.`);
  }
  return [exempt ? "This pull request needs no line." : `What changed is said in ${files.join(", ")}.`, wrong];
}

// The record's sentence, set in its header: after the Area line, or in place of the sentence it had.
export function withIndex(record, words) {
  if (INDEX.test(record)) return record.replace(INDEX, () => `- Index: ${words}`);
  const header = [...record.matchAll(/^- (?:Status|Date|Decided by|Related|Area):.*$/gm)].filter((m) => m.index < (record.search(/^## /m) + 1 || Infinity));
  if (!header.length) throw new Error("the record has no header lines");
  const last = header.at(-1), end = last.index + last[0].length;
  return `${record.slice(0, end)}\n- Index: ${words}${record.slice(end)}`;
}

export function move(base, name) {
  const start = git("merge-base", base, "HEAD").trim();
  const old = new Set(at(start, LOG).split("\n"));
  const found = [];
  let kind = "Changed";
  for (const line of read(LOG).split("\n")) {
    const heading = line.match(/^### (Added|Changed|Fixed)/);
    if (heading) kind = heading[1];
    else if (line.startsWith("- ") && !old.has(line)) found.push(`${kind}: ${line.slice(2)}`);
  }
  const done = [];
  if (found.length) {
    mkdirSync(DIR, { recursive: true });
    const path = `${DIR}/${name}.md`;
    writeFileSync(path, `${existsSync(path) ? read(path).trimEnd() + "\n" : ""}${found.join("\n")}\n`);
    done.push(`${found.length} line${found.length > 1 ? "s" : ""} of ${LOG} moved to ${path}`);
  }
  const was = at(start, LOG);
  const gone = was.split("\n").filter((l) => l.startsWith("- ") && !read(LOG).split("\n").includes(l));
  if (gone.length) done.push(`${gone.length} older line${gone.length > 1 ? "s" : ""} of ${LOG} this branch had changed or removed ${gone.length > 1 ? "are" : "is"} back as on ${base}; look whether what was moved repeats it`);
  if (bullets(was) !== bullets(read(LOG))) writeFileSync(LOG, was);
  const before = rows(at(start, TABLE)), text = read(TABLE);
  writeFileSync(TABLE, text.split("\n").flatMap((line) => {
    const m = line.match(ROW);
    if (!m || before.get(m[1])?.line === line) return [line];
    const path = `docs/${m[2]}`;
    writeFileSync(path, withIndex(read(path), m[3]));
    done.push(`the row of ADR-${m[1]} moved to its record's Index line`);
    return before.has(m[1]) ? [before.get(m[1]).line] : [];
  }).join("\n"));
  return done;
}

export function gather() {
  const files = existsSync(DIR) ? readdirSync(DIR).filter((f) => isChangeFile(`${DIR}/${f}`)).sort().reverse() : []; // newest day first
  const found = [];
  for (const file of files) {
    const { lines, bad } = linesOf(read(`${DIR}/${file}`));
    if (bad.length) throw new Error(`${DIR}/${file} has a line that is not "Added: ", "Changed: " or "Fixed: ": ${bad[0].slice(0, 90)}`);
    found.push(...lines);
  }
  const log = read(LOG).split("\n");
  for (const kind of KINDS) {
    const lines = found.filter((l) => l.kind === kind).map((l) => `- ${l.words}`);
    if (!lines.length) continue;
    const top = log.indexOf("## [Unreleased]");
    if (top < 0) throw new Error(`${LOG} has no "## [Unreleased]" section`);
    const next = log.findIndex((l, i) => i > top && l.startsWith("## "));
    const block = log.findIndex((l, i) => i > top && (next < 0 || i < next) && l === `### ${kind}`);
    if (block >= 0) log.splice(block + 1, 0, ...lines);
    else log.splice(top + 1, 0, "", `### ${kind}`, ...lines);
  }
  writeFileSync(LOG, log.join("\n"));
  for (const file of files) rmSync(`${DIR}/${file}`);

  const table = read(TABLE).split("\n");
  const now = rows(read(TABLE));
  const made = readdirSync(RECORDS).filter((f) => /^ADR-\d{4}-.*\.md$/.test(f)).sort().map((file) => {
    const n = file.slice(4, 8), record = read(`${RECORDS}/${file}`);
    const words = record.match(INDEX)?.[1].trim() || now.get(n)?.words || record.match(/^# ADR-\d{4}: (.*)$/m)?.[1];
    if (!words) throw new Error(`${file} has no title`);
    return `| [${n}](decisions/${file}) | ${words} |`;
  });
  const first = table.findIndex((l) => ROW.test(l)), last = table.findLastIndex((l) => ROW.test(l));
  if (first < 0) throw new Error(`${TABLE} has no table of decision records`);
  const other = table.slice(first, last + 1).find((l) => !ROW.test(l));
  if (other !== undefined) throw new Error(`the table of decision records in ${TABLE} has a line that is not a row: ${other.slice(0, 90)}`);
  const changed = made.filter((l) => !table.includes(l)).length;
  table.splice(first, last + 1 - first, ...made);
  writeFileSync(TABLE, table.join("\n"));
  return [`${found.length} lines of ${files.length} files gathered into ${LOG}`, `${changed} rows of the decision records written`];
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [what, ...rest] = process.argv.slice(2);
  const option = (name, otherwise) => (rest.includes(name) ? rest[rest.indexOf(name) + 1] : otherwise);
  const base = option("--base", "origin/main");
  process.chdir(git("rev-parse", "--show-toplevel").trim());
  if (what === "check") {
    const [said, wrong] = check(base, process.env.PR_AUTHOR);
    console.log(wrong.length ? wrong.join("\n") : said || "The files are gathered into the lists.");
    process.exit(wrong.length ? 1 : 0);
  } else if (what === "move") {
    const branch = git("rev-parse", "--abbrev-ref", "HEAD").trim().split("/").at(-1);
    const done = move(base, option("--name", `${new Date().toISOString().slice(0, 10)}-${branch}`));
    console.log(done.length ? done.join("\n") : "This branch wrote nothing into the two lists.");
  } else if (what === "gather") {
    console.log(gather().join("\n"));
  } else {
    console.log("node scripts/change-files.mjs check|move|gather [--base origin/main] [--name 2026-01-31-short-name]");
    process.exit(2);
  }
}
