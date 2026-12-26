// A change to what computes a result carries its solver review (ADR-0047 amendment 4): scripts/solver-review-check.mjs, tried on small
// repositories made here.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { computes, NOT_COMPUTING, said } from "../scripts/solver-review-check.mjs";

const SCRIPT = resolve("scripts/solver-review-check.mjs");
const SOLVER = "fea/src/anisotropy_fea/shell.py";
const LINES = Array.from({ length: 40 }, (_, i) => `row_${i} = ${i}`);

class Repo {
  at = mkdtempSync(join(tmpdir(), "solver-review-"));
  constructor() {
    this.git("init", "-q", "-b", "main");
    this.write(SOLVER, LINES.join("\n") + "\n").write("README.md", "one\n").commit("base");
  }
  git(...args: string[]): string {
    return execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", ...args], { cwd: this.at, encoding: "utf8" }).trim();
  }
  write(path: string, text: string): this {
    mkdirSync(dirname(join(this.at, path)), { recursive: true });
    writeFileSync(join(this.at, path), text);
    return this;
  }
  commit(message: string): string {
    this.git("add", "-A");
    this.git("commit", "-q", "-m", message);
    return this.git("rev-parse", "HEAD");
  }
  row(n: number, text: string): this {
    const now = readFileSync(join(this.at, SOLVER), "utf8").split("\n");
    now[n] = text;
    return this.write(SOLVER, now.join("\n"));
  }
  check(body: string): { ok: boolean; out: string } {
    try {
      return { ok: true, out: execFileSync(process.execPath, [SCRIPT, "--base", "main"], { cwd: this.at, encoding: "utf8", env: { ...process.env, PR_BODY: body } }) };
    } catch (error) {
      return { ok: false, out: String((error as { stdout?: string }).stdout) };
    }
  }
}

test("a change that computes nothing asks for no review, and one that does asks for it", () => {
  const repo = new Repo();
  repo.git("checkout", "-q", "-b", "work");
  repo.write("README.md", "two\n").commit("words");
  assert.ok(repo.check("").ok);
  repo.row(30, "row_30 = 31").commit("a number");
  const asked = repo.check("What changed: a number.");
  assert.equal(asked.ok, false);
  assert.match(asked.out, /shell\.py/);
  assert.match(asked.out, /No solver review yet/);
});

test("a review holds for the change it saw: main merged in keeps it, one more changed line ends it", () => {
  const repo = new Repo();
  repo.git("checkout", "-q", "-b", "work");
  const seen = repo.row(30, "row_30 = 31").commit("a number");
  const body = `Text.\n\nSolver review: clear at ${seen.slice(0, 10)}\n`;
  assert.ok(repo.check(body).ok);
  repo.write("README.md", "two\n").commit("words after the review");
  assert.ok(repo.check(body).ok, "a file that computes nothing changed");
  repo.git("checkout", "-q", "main");
  repo.row(2, "row_2 = 2\nadded_above = 1").commit("another change, above");
  repo.git("checkout", "-q", "work");
  repo.git("merge", "-q", "--no-edit", "main");
  assert.ok(repo.check(body).ok, "main merged in, the change itself as reviewed");
  repo.row(31, "    row_30 = 31").commit("only its indent");
  const late = repo.check(body);
  assert.equal(late.ok, false);
  assert.match(late.out, /changed after the review/);
});

test("in a stack, a review holds after the pull request below is merged as one commit, and not where main then changed the same file", () => {
  const repo = new Repo();
  repo.git("checkout", "-q", "-b", "below");
  repo.row(5, "row_5 = 6").commit("the pull request below");
  repo.git("checkout", "-q", "-b", "work");
  const body = `Solver review: clear at ${repo.row(30, "row_30 = 31").commit("a number")}`;
  repo.git("checkout", "-q", "main");
  repo.git("merge", "-q", "--squash", "below");
  repo.commit("the pull request below, as one commit");
  repo.write("fea/src/anisotropy_fea/plate.py", "x = 1\n").commit("another solver file, by someone else");
  repo.git("checkout", "-q", "work");
  repo.git("merge", "-q", "--no-edit", "main");
  assert.ok(repo.check(body).ok, "the files changed here are as they were reviewed");
  repo.git("checkout", "-q", "main");
  repo.row(12, "row_12 = 13").commit("the same file, by someone else");
  repo.git("checkout", "-q", "work");
  repo.git("merge", "-q", "--no-edit", "main");
  assert.equal(repo.check(body).ok, false, "the file is no longer the one reviewed: say it again at the new commit");
});

test("a commit that is not in the pull request reviews nothing", () => {
  const repo = new Repo();
  repo.git("checkout", "-q", "-b", "other");
  const elsewhere = repo.row(5, "row_5 = 6").commit("elsewhere");
  repo.git("checkout", "-q", "-b", "work", "main");
  repo.row(30, "row_30 = 31").commit("a number");
  for (const commit of [elsewhere, "0123456789abcdef"]) {
    const out = repo.check(`Solver review: clear at ${commit}`);
    assert.equal(out.ok, false);
    assert.match(out.out, /not in this pull request/);
  }
});

test("no review needed is said with its reason, and the last line is the one that counts", () => {
  assert.deepEqual(said("Solver review: not needed - renames a variable, outputs byte for byte the same"), { kind: "excused", reason: "renames a variable, outputs byte for byte the same" });
  assert.equal(said("Solver review: not needed").kind, "unreadable");
  assert.equal(said("Solver review: not needed - trust me").kind, "unreadable");
  assert.equal(said("Solver review: pending").kind, "unreadable");
  assert.equal(said("Solver review: clear at abc1234 (but for one case)").kind, "unreadable");
  assert.equal(said("Solver review: clear at abc1234\nthen\nSolver review: blocked, see the case").kind, "unreadable");
  assert.equal(said("<!-- Solver review: clear at abc1234 -->").kind, "nothing");
  assert.deepEqual(said("- Solver review: clear at `abc1234`."), { kind: "clear", commit: "abc1234" });
});

test("a file that computes counts unless it is named as one that does not, and every name is a file that is there", () => {
  assert.ok(computes("fea/src/anisotropy_fea/a_new_solver.py"));
  assert.ok(computes("engine/src/anisotropy_engine/repair/step_lap.py"));
  assert.equal(computes("fea/tests/test_shell.py"), false);
  assert.equal(computes("fea/src/anisotropy_fea/explain.py"), false);
  for (const path of NOT_COMPUTING as string[]) assert.ok(existsSync(path), `${path} is named in scripts/solver-review-check.mjs and is not there`);
});
