// One small file per pull request says what changed (ADR-0097 amendment 1): scripts/change-files.mjs, tried on small repositories made
// here.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { linesOf } from "../scripts/change-files.mjs";

const SCRIPT = resolve("scripts/change-files.mjs");
const LOG = "# Changelog\n\n## [Unreleased]\n\n### Added\n- An older line (ADR-0001).\n\n### Fixed\n- An older fault (ADR-0002).\n\n## [Engine 0.1.0] - 2026-10-02\n\n### Changed\n- A released line.\n";
const record = (n: string, title: string) => `# ADR-${n}: ${title}\n\n- Status: Proposed\n- Date: 2026-10-02\n- Area: engine\n\n## Context\n\nWords.\n`;
const row = (n: string, words: string) => `| [${n}](decisions/ADR-${n}-x.md) | ${words} |`;
const TABLE = `# Documentation\n\n| ADR | Decision |\n| --- | --- |\n${row("0001", "The first")}\n${row("0002", "The second")}\n\nNew decisions use the template.\n`;

class Repo {
  at = mkdtempSync(join(tmpdir(), "change-files-"));
  constructor() {
    this.git("init", "-q", "-b", "main");
    this.write("CHANGELOG.md", LOG).write("docs/README.md", TABLE).write("changes/README.md", "How.\n");
    this.write("docs/decisions/ADR-0001-x.md", record("0001", "First")).write("docs/decisions/ADR-0002-x.md", record("0002", "Second")).commit();
    this.git("checkout", "-q", "-b", "claude/work");
  }
  git(...args: string[]): string {
    return execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", ...args], { cwd: this.at, encoding: "utf8", stdio: ["pipe", "pipe", "pipe"] }).trim();
  }
  read(path: string): string { return readFileSync(join(this.at, path), "utf8"); }
  write(path: string, text: string): this {
    mkdirSync(dirname(join(this.at, path)), { recursive: true });
    writeFileSync(join(this.at, path), text);
    return this;
  }
  edit(path: string, from: string, to: string): this {
    assert.ok(this.read(path).includes(from));
    return this.write(path, this.read(path).replace(from, () => to));
  }
  commit(): this { this.git("add", "-A"); this.git("commit", "-q", "-m", "x"); return this; }
  run(what: string, author = "someone"): { ok: boolean; out: string } {
    try {
      return { ok: true, out: execFileSync(process.execPath, [SCRIPT, what, "--base", "main"], { cwd: this.at, encoding: "utf8", env: { ...process.env, PR_AUTHOR: author }, stdio: ["pipe", "pipe", "pipe"] }) };
    } catch (error) {
      return { ok: false, out: String((error as { stdout?: string }).stdout) };
    }
  }
}

test("a change says what it changed in a file of its own", () => {
  const repo = new Repo().write("engine/a.py", "a = 1\n").commit();
  const none = repo.run("check");
  assert.equal(none.ok, false);
  assert.match(none.out, /No file in changes\//);
  assert.ok(repo.run("check", "dependabot[bot]").ok);
  repo.write("changes/2026-12-26-a.md", "A line of no kind.\n").commit();
  assert.match(repo.run("check").out, /starts "Added: "/);
  repo.write("changes/2026-12-26-a.md", "").commit();
  assert.match(repo.run("check").out, /it has none/);
  repo.write("changes/2026-12-26-a.md", "Added: a number (ADR-0001).\n").commit();
  assert.ok(repo.run("check").ok);
  assert.ok(new Repo().write("docs/brain/a.md", "x\n").commit().run("check").ok, "the shared brain asks for no line");
});

test("the two lists are not edited by hand, and a new or amended record carries its row", () => {
  const log = new Repo().write("changes/2026-12-26-a.md", "Added: a.\n").edit("CHANGELOG.md", "### Added\n", "### Added\n- Mine (ADR-0003).\n").commit().run("check");
  assert.equal(log.ok, false);
  assert.match(log.out, /change-files\.mjs move/);
  const table = new Repo().write("changes/2026-12-26-a.md", "Added: a.\n").edit("docs/README.md", "| The second |", "| The second, changed |").commit().run("check");
  assert.match(table.out, /by hand \(0002\)/);
  const words = new Repo().write("changes/2026-12-26-a.md", "Added: a.\n").edit("docs/README.md", "New decisions use", "Every new decision uses").edit("CHANGELOG.md", "# Changelog\n", "# Changelog\n\nNewest first.\n").commit();
  assert.ok(words.run("check").ok, "the pages' other words are free");

  const repo = new Repo().write("changes/2026-12-26-a.md", "Added: a.\n").write("docs/decisions/ADR-0003-x.md", record("0003", "Third")).edit("docs/decisions/ADR-0001-x.md", "Words.", "Other words.").commit();
  const bare = repo.run("check");
  assert.match(bare.out, /ADR-0003-x\.md: the record is new or amended/);
  assert.doesNotMatch(bare.out, /ADR-0001/);
  repo.edit("docs/decisions/ADR-0003-x.md", "- Area: engine\n", "- Area: engine\n- Index: The third (proposed)\n").commit();
  assert.ok(repo.run("check").ok);
  repo.write("docs/decisions/ADR-0001-x.md", `${repo.read("docs/decisions/ADR-0001-x.md")}\n## Amendment 1, 2026-12-26 (x)\n\nWords.\n`).commit();
  assert.match(repo.run("check").out, /ADR-0001-x\.md: the record is new or amended/);
});

test("a branch written the old way is moved, and then takes main in without a clash", () => {
  const repo = new Repo().edit("CHANGELOG.md", "### Fixed\n", "### Fixed\n- Mine (ADR-0002 amendment 1).\n").edit("docs/README.md", "| The second |", "| The second, and $& (amendment 1) |")
    .edit("docs/README.md", "\n\nNew", `\n${row("0003", "Mine too")}\n\nNew`).write("docs/decisions/ADR-0003-x.md", record("0003", "Third")).commit();
  repo.git("checkout", "-q", "main");
  repo.edit("CHANGELOG.md", "### Fixed\n", "### Fixed\n- Theirs.\n").edit("docs/README.md", "| The second |", "| The second, theirs |").commit();
  repo.git("checkout", "-q", "claude/work");
  assert.throws(() => repo.git("merge", "-q", "main"), "written the old way it clashes");
  repo.git("merge", "--abort");
  assert.ok(repo.run("move").ok);
  repo.commit().git("merge", "-q", "--no-edit", "main");
  const file = readdirSync(join(repo.at, "changes")).find((f) => f.endsWith("-work.md"));
  assert.equal(repo.read(`changes/${file}`), "Fixed: Mine (ADR-0002 amendment 1).\n");
  assert.match(repo.read("docs/decisions/ADR-0002-x.md"), /- Area: engine\n- Index: The second, and \$& \(amendment 1\)\n\n## Context/);
  assert.match(repo.read("docs/decisions/ADR-0003-x.md"), /- Index: Mine too\n/);
  assert.equal(repo.git("diff", "--name-only", "main", "--", "CHANGELOG.md", "docs/README.md"), "");
  assert.ok(repo.run("check").ok, repo.run("check").out);
  assert.match(repo.run("move").out, /wrote nothing/);
});

test("the files are gathered into the two lists, newest first, and nothing else moves", () => {
  const repo = new Repo().write("changes/2026-12-25-a.md", "Fixed: the older one.\nAdded: with it.\n").write("changes/2026-12-26-b.md", "Fixed: the newer one.\nChanged: a habit.\n")
    .edit("docs/decisions/ADR-0002-x.md", "- Area: engine\n", "- Area: engine\n- Index: The second, again\n").write("docs/decisions/ADR-0003-x.md", record("0003", "Third")).commit();
  repo.git("checkout", "-q", "main");
  repo.git("merge", "-q", "claude/work");
  repo.git("checkout", "-q", "-b", "gather");
  assert.ok(repo.run("gather").ok);
  const log = repo.read("CHANGELOG.md");
  assert.match(log, /### Fixed\n- the newer one\.\n- the older one\.\n- An older fault/);
  assert.match(log, /### Added\n- with it\.\n- An older line/);
  assert.match(log, /## \[Unreleased\]\n\n### Changed\n- a habit\.\n\n### Added/);
  assert.match(log, /### Changed\n- A released line\.\n$/);
  assert.equal(repo.read("docs/README.md"), TABLE.replace("| The second |", `| The second, again |\n${row("0003", "Third")}`));
  assert.deepEqual(readdirSync(join(repo.at, "changes")), ["README.md"]);
  repo.commit();
  assert.ok(repo.run("check").ok, repo.run("check").out);
  const once = repo.read("CHANGELOG.md") + repo.read("docs/README.md");
  assert.ok(repo.run("gather").ok);
  assert.equal(repo.read("CHANGELOG.md") + repo.read("docs/README.md"), once);
});

test("every change file here can be read, and the changelog has the section they go to", () => {
  for (const file of readdirSync("changes")) if (file !== "README.md") assert.deepEqual(linesOf(readFileSync(join("changes", file), "utf8")).bad, [], file);
  assert.ok(existsSync("CHANGELOG.md") && readFileSync("CHANGELOG.md", "utf8").includes("## [Unreleased]"));
});
