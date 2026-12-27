// The Worker's pure decisions (ADR-0056): which paths are the API's and what the container gets as its environment.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

import { CONTAINER_VARIABLES, apiPath, containerEnvironment, leftOver, releaseOf, solverEnvironment } from "../worker/routing";
import { MONTH_CAP } from "../scripts/site-check/budget";

test("the API's paths lose their /api prefix and everything else is the site's", () => {
  assert.equal(apiPath("/api/v1/coupon-jobs"), "/v1/coupon-jobs");
  assert.equal(apiPath("/api/v1/coupon-jobs/abc/files/fields"), "/v1/coupon-jobs/abc/files/fields");
  assert.equal(apiPath("/api/healthz"), "/healthz");
  assert.equal(apiPath("/api/docs"), "/docs");
  assert.equal(apiPath("/api"), "/");
  assert.equal(apiPath("/api/"), "/");
  for (const site of ["/", "/studio", "/studio/", "/chat", "/calculator", "/apix", "/apix/v1", "/v1/runs", "/_next/static/x.js"]) {
    assert.equal(apiPath(site), null, site);
  }
});

test("the container receives the set, non-blank variables the API reads, and nothing else", () => {
  const env = {
    DATABASE_URL: "postgresql://u:p@h/db?sslmode=require", ANISOTROPY_R2_BUCKET: " ", ANISOTROPY_ACCESS_AUD: "",
    ANISOTROPY_ACCESS_TEAM_DOMAIN: "team.cloudflareaccess.com", API: { kind: "a binding" }, ASSETS: { kind: "a binding" },
    SOMETHING_ELSE: "not for the container", ANISOTROPY_GIT_COMMIT: "0123456789abcdef0123456789abcdef01234567",
  };
  assert.deepEqual(containerEnvironment(env), {
    DATABASE_URL: "postgresql://u:p@h/db?sslmode=require",
    ANISOTROPY_ACCESS_TEAM_DOMAIN: "team.cloudflareaccess.com",
    ANISOTROPY_GIT_COMMIT: "0123456789abcdef0123456789abcdef01234567",
  });
  assert.deepEqual(containerEnvironment({}), {});
  for (const name of ["DATABASE_URL", "ANISOTROPY_ACCESS_TEAM_DOMAIN", "ANISOTROPY_ACCESS_AUD", "ANISOTROPY_R2_BUCKET", "ANISOTROPY_R2_ENDPOINT",
                      "ANISOTROPY_R2_ACCESS_KEY_ID", "ANISOTROPY_R2_SECRET_ACCESS_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_TESTING", "ANISOTROPY_GIT_COMMIT",
                      "ANISOTROPY_SOLVER_MEMORY_GIB"]) {
    assert.ok((CONTAINER_VARIABLES as readonly string[]).includes(name), `${name} is one the API reads`);
  }
});

test("the switch that makes identical solves once reaches the API's container, which files the key, and the solvers, which read it (ADR-0234)", () => {
  const set = { ANISOTROPY_REUSE_SOLVES: "on", DATABASE_URL: "postgresql://u:p@h/db" };
  assert.equal(containerEnvironment(set).ANISOTROPY_REUSE_SOLVES, "on");
  assert.equal(solverEnvironment(set).ANISOTROPY_REUSE_SOLVES, "on");
});

test("the orchestrator's switch and its cost cap reach the API's container and never a solver's (ADR-0191 amendment 9)", () => {
  const set = { ANISOTROPY_ORCHESTRATOR: "on", ANISOTROPY_ORCHESTRATOR_COST_CAP_USD: "0.30", DATABASE_URL: "postgresql://u:p@h/db" };
  const api = containerEnvironment(set);
  assert.equal(api.ANISOTROPY_ORCHESTRATOR, "on");
  assert.equal(api.ANISOTROPY_ORCHESTRATOR_COST_CAP_USD, "0.30");
  const solver = solverEnvironment(set);
  assert.equal(solver.DATABASE_URL, "postgresql://u:p@h/db");
  assert.ok(!("ANISOTROPY_ORCHESTRATOR" in solver) && !("ANISOTROPY_ORCHESTRATOR_COST_CAP_USD" in solver));
});

test("the direct answers' switch reaches the API's container and never a solver's, and the site does not set it (ADR-0248)", () => {
  const set = { ANISOTROPY_DIRECT_ANSWERS: "on", DATABASE_URL: "postgresql://u:p@h/db" };
  assert.equal(containerEnvironment(set).ANISOTROPY_DIRECT_ANSWERS, "on");
  assert.ok(!("ANISOTROPY_DIRECT_ANSWERS" in solverEnvironment(set)), "a solver answers no question");
  assert.doesNotMatch(readFileSync("wrangler.jsonc", "utf8"), /ANISOTROPY_DIRECT_ANSWERS/, "it waits for the founder's yes");
});

test("what our own checks may spend on the model reaches the API's container and never a solver's, and the site sets it (ADR-0138 amendment 7)", () => {
  const set = { ANISOTROPY_CHECKS_MODEL_USD_PER_MONTH: "5", DATABASE_URL: "postgresql://u:p@h/db" };
  assert.equal(containerEnvironment(set).ANISOTROPY_CHECKS_MODEL_USD_PER_MONTH, "5");
  assert.ok(!("ANISOTROPY_CHECKS_MODEL_USD_PER_MONTH" in solverEnvironment(set)));
  assert.match(readFileSync("wrangler.jsonc", "utf8"), new RegExp(`"ANISOTROPY_CHECKS_MODEL_USD_PER_MONTH": "${MONTH_CAP}"`), "the site holds the robot to the month its own ledger does");
});

test("what a day's sets of problems may spend on the model reaches the API's container and never a solver's (ADR-0241)", () => {
  const set = { ANISOTROPY_BATCH_MODEL_USD_PER_DAY: "4", DATABASE_URL: "postgresql://u:p@h/db" };
  assert.equal(containerEnvironment(set).ANISOTROPY_BATCH_MODEL_USD_PER_DAY, "4");
  assert.ok(!("ANISOTROPY_BATCH_MODEL_USD_PER_DAY" in solverEnvironment(set)));
});

test("a solver's server shuts down within seconds of its host's stop and the API's never on that bound (ADR-0056 amendment 16)", () => {
  const set = { DATABASE_URL: "postgresql://u:p@h/db" };
  assert.equal(solverEnvironment(set).UVICORN_TIMEOUT_GRACEFUL_SHUTDOWN, "10", "uvicorn reads --timeout-graceful-shutdown from it");
  assert.ok(!("UVICORN_TIMEOUT_GRACEFUL_SHUTDOWN" in containerEnvironment(set)), "the API's own requests finish as before");
  assert.match(readFileSync("Dockerfile", "utf8"), /CMD \["\/app\/api\/\.venv\/bin\/uvicorn"/, "the server is started by uvicorn's own command, which reads the variable");
});

test("the site's model is the one wrangler.jsonc names, over a secret of the old name, and a solver gets none (ADR-0121 amendment 19)", () => {
  const secret = { ANISOTROPY_ASSISTANT_MODEL: "claude-from-the-secret", DATABASE_URL: "postgresql://u:p@h/db" };
  const set = { ...secret, ANISOTROPY_SITE_MODEL: " claude-from-the-variable " };
  assert.equal(containerEnvironment(set).ANISOTROPY_ASSISTANT_MODEL, "claude-from-the-variable");
  assert.ok(!("ANISOTROPY_SITE_MODEL" in containerEnvironment(set)), "the API reads one name");
  assert.equal(containerEnvironment(secret).ANISOTROPY_ASSISTANT_MODEL, "claude-from-the-secret");
  assert.equal(containerEnvironment({ ...secret, ANISOTROPY_SITE_MODEL: " " }).ANISOTROPY_ASSISTANT_MODEL, "claude-from-the-secret");
  assert.ok(!("ANISOTROPY_ASSISTANT_MODEL" in solverEnvironment(set)), "a solver calls no model");
  assert.match(readFileSync("wrangler.jsonc", "utf8"), /^ *"ANISOTROPY_SITE_MODEL": "claude-[a-z0-9-]+",$/m);
});

test("fast mode's switch reaches the API's container and never a solver's, with the planning model it is asked of, and the site sets the higher cap (ADR-0225 amendments 1 and 3)", () => {
  const planning = "plan_stages=claude-opus-5-5,plan_steps=claude-opus-5-5";
  const set = { ANISOTROPY_FAST_FEATURES: "plan_stages,plan_steps", ANISOTROPY_FEATURE_MODELS: planning, DATABASE_URL: "postgresql://u:p@h/db" };
  assert.equal(containerEnvironment(set).ANISOTROPY_FAST_FEATURES, "plan_stages,plan_steps");
  assert.equal(containerEnvironment(set).ANISOTROPY_FEATURE_MODELS, planning);
  for (const name of ["ANISOTROPY_FAST_FEATURES", "ANISOTROPY_FEATURE_MODELS"]) assert.ok(!(name in solverEnvironment(set)), "a solver calls no model");
  const vars = readFileSync("wrangler.jsonc", "utf8");
  assert.match(vars, /^ *"ANISOTROPY_FEATURE_MODELS": "plan_stages=claude-opus-5-5,plan_steps=claude-opus-5-5",$/m);
  assert.match(vars, /^ *"ANISOTROPY_FAST_FEATURES": "plan_stages,plan_steps",$/m);
  assert.match(vars, /"ANISOTROPY_ORCHESTRATOR_COST_CAP_USD": "0\.60"/);
});

test("the model tree's switches reach the API's container and never a solver's; the site plans a part's stages by their agents alone, starts a statement with no section on the one model and leaves plates off (ADR-0206 amendments 36 and 38)", () => {
  const set = { ANISOTROPY_AGENTS_PLAN: "on", ANISOTROPY_PLATES_ON_MODEL: "on", ANISOTROPY_START_ON_MODEL: "on", DATABASE_URL: "postgresql://u:p@h/db" };
  for (const name of ["ANISOTROPY_AGENTS_PLAN", "ANISOTROPY_PLATES_ON_MODEL", "ANISOTROPY_START_ON_MODEL"] as const) {
    assert.equal(containerEnvironment(set)[name], "on");
    assert.ok(!(name in solverEnvironment(set)), "a solver plans nothing and starts nothing");
  }
  const vars = readFileSync("wrangler.jsonc", "utf8");
  assert.match(vars, /"ANISOTROPY_AGENTS_PLAN": "on"/);
  assert.match(vars, /"ANISOTROPY_START_ON_MODEL": "on"/);
  assert.doesNotMatch(vars, /"ANISOTROPY_PLATES_ON_MODEL":/, "it waits for a plate walked end to end and the founder's word");
});

test("the API's container is told to queue jobs only when the Worker has the queue", async () => {
  const { apiEnvironment, isSolverPath, solverEnvironment } = await import("../worker/routing");
  const env = { DATABASE_URL: "postgresql://u:p@h/db", ANISOTROPY_ACCESS_AUD: "aud", ANISOTROPY_JOBS_PER_USER_PER_DAY: "20" };
  const shutdown = { UVICORN_TIMEOUT_GRACEFUL_SHUTDOWN: "10" };  // a solver's bounded shutdown (ADR-0056 amendment 16)
  assert.deepEqual(apiEnvironment(env), { DATABASE_URL: "postgresql://u:p@h/db", ANISOTROPY_ACCESS_AUD: "aud", ANISOTROPY_JOBS_PER_USER_PER_DAY: "20" });
  assert.equal(apiEnvironment({ ...env, JOB_QUEUE: { kind: "a binding" } }).ANISOTROPY_JOB_ROLE, "queue");
  // a solver gets the database, the store and the role; no sign-in, origins, assistant or per-user cap
  assert.deepEqual(solverEnvironment({ ...env, ANISOTROPY_R2_BUCKET: "b", ANTHROPIC_API_KEY: "k", ANTHROPIC_API_KEY_TESTING: "t", ANISOTROPY_ALLOWED_ORIGINS: "https://anisotropy.dev" }),
                   { DATABASE_URL: "postgresql://u:p@h/db", ANISOTROPY_R2_BUCKET: "b", ANISOTROPY_JOB_ROLE: "solver", ...shutdown });
  // who sees an upload and the connector's route (ADR-0094 step 5) reach the API's container and never a solver, which has no sign-in
  const uploads = { ANISOTROPY_FOUNDER_EMAILS: "founder@example.com", ANISOTROPY_CONNECTOR_UPLOADS: "on" };
  assert.deepEqual(apiEnvironment({ ...env, ...uploads }), { ...env, ...uploads });
  assert.deepEqual(solverEnvironment({ ...env, ...uploads }), { DATABASE_URL: "postgresql://u:p@h/db", ANISOTROPY_JOB_ROLE: "solver", ...shutdown });
  // who closes a job as verified (ADR-0222) is the API's business too: a solver has no sign-in to hold the list against
  const reviewers = { ANISOTROPY_REVIEWER_EMAILS: "engineer@example.com" };
  assert.deepEqual(apiEnvironment({ ...env, ...reviewers }), { ...env, ...reviewers });
  assert.deepEqual(solverEnvironment({ ...env, ...reviewers }), { DATABASE_URL: "postgresql://u:p@h/db", ANISOTROPY_JOB_ROLE: "solver", ...shutdown });
  for (const path of ["/v1/solver", "/v1/solver/jobs/x", "/v1/solver/jobs/x/stop"]) assert.ok(isSolverPath(path), path);
  for (const path of ["/v1/coupon-jobs", "/v1/solvers", "/v1/coupon-jobs/v1/solver/"]) assert.ok(!isSolverPath(path), path);
});

test("the hosted container never gets the switch that shows every coupon test (ADR-0089): the hosted tier offers tension only", () => {
  assert.ok(!(CONTAINER_VARIABLES as readonly string[]).includes("ANISOTROPY_ALL_TESTS"));
  assert.deepEqual(containerEnvironment({ ANISOTROPY_ALL_TESTS: "on", ANISOTROPY_RUN_RECORDS: "off" }), { ANISOTROPY_RUN_RECORDS: "off" });
});

test("the pages that moved are sent to the workspace with a 301 that keeps the query (ADR-0058 amendment 2)", async () => {
  const { MOVED_PAGES, movedLocation, movedPath } = await import("../worker/routing");
  for (const [from, to] of [["/chat", "/workspace/fea"], ["/studio", "/workspace/fea"], ["/chat/view", "/workspace/fea/view"], ["/studio/view", "/workspace/fea/view"]]) {
    assert.equal(movedPath(from), to, from);
    assert.equal(movedPath(`${from}/`), to, `${from}/`);
  }
  for (const path of ["/", "/workspace/fea", "/workspace/fea/view", "/chatroom", "/chat.txt", "/studio/x", "/studio/view/more", "/api/v1/chat", "/constructor", "/__proto__"]) {
    assert.equal(movedPath(path), null, path);
  }
  assert.equal(movedLocation("https://anisotropy.dev/chat?material=im7-8552"), "https://anisotropy.dev/workspace/fea?material=im7-8552");
  assert.equal(movedLocation("https://anisotropy.dev/studio/view/?job=0f3a2c9e"), "https://anisotropy.dev/workspace/fea/view?job=0f3a2c9e");
  assert.equal(movedLocation("https://anisotropy.dev/studio"), "https://anisotropy.dev/workspace/fea");
  assert.equal(movedLocation("https://anisotropy.dev/about?x=1"), null);
  // the new addresses are pages, and the Worker runs first for every old one (wrangler.jsonc), or the assets would answer instead
  const wrangler = readFileSync("wrangler.jsonc", "utf8");
  const first = JSON.parse(/"run_worker_first":\s*(\[[^\]]*\])/.exec(wrangler)?.[1] ?? "[]") as string[];
  const runsFirst = (path: string) => first.some((p) => p === path || (p.endsWith("/*") && path.startsWith(p.slice(0, -1))));
  assert.ok(runsFirst("/api/v1/coupon-jobs"));
  for (const [from, to] of Object.entries(MOVED_PAGES)) {
    assert.ok(runsFirst(from) && runsFirst(`${from}/`), `the Worker runs first for ${from}`);
    assert.ok(existsSync(join("app", to, "page.tsx")), `${to} has a page`);
    assert.ok(existsSync(join("app", from, "page.tsx")), `${from} keeps its fallback page`);
  }
});

test("a container left over from before a deploy is told by what it was started with: a digest of its variables, never a value (ADR-0056 amendment 10)", async () => {
  const variables = { DATABASE_URL: "postgresql://u:p@h/db", ANISOTROPY_GIT_COMMIT: "0123456789abcdef0123456789abcdef01234567", ANISOTROPY_FOUNDER_EMAILS: "a@example.com" };
  const release = await releaseOf(variables);
  assert.match(release, /^[0-9a-f]{64}$/);
  for (const value of Object.values(variables)) assert.equal(release.includes(value), false);
  // the same variables in another order are the same start; a new commit, a changed secret, a secret added or taken away are not
  assert.equal(await releaseOf({ ANISOTROPY_FOUNDER_EMAILS: "a@example.com", ANISOTROPY_GIT_COMMIT: variables.ANISOTROPY_GIT_COMMIT, DATABASE_URL: variables.DATABASE_URL }), release);
  const { ANISOTROPY_FOUNDER_EMAILS: _, ...fewer } = variables;
  for (const other of [{ ...variables, ANISOTROPY_GIT_COMMIT: "f".repeat(40) }, { ...variables, ANISOTROPY_FOUNDER_EMAILS: "a@example.com,b@example.com" }, fewer,
    { ...variables, ANISOTROPY_ASSISTANT_MODEL: "m" }]) {
    assert.notEqual(await releaseOf(other), release);
  }
  // a name and a value cannot be run together into another set's digest
  assert.notEqual(await releaseOf({ A: "B", C: "D" }), await releaseOf({ A: "B\",\"C", D: "" }));

  assert.equal(leftOver(true, release, release), false);  // started with what is deployed
  assert.equal(leftOver(true, await releaseOf({ ...variables, ANISOTROPY_GIT_COMMIT: "f".repeat(40) }), release), true);
  assert.equal(leftOver(true, null, release), true);  // started before a word was kept
  assert.equal(leftOver(false, null, release), false);  // nothing runs: the next request starts it on what is deployed
  assert.equal(leftOver(false, "another", release), false);
  // the API's container looks once per object and goes on to the container whatever happens
  const worker = readFileSync("worker/index.ts", "utf8");
  assert.match(worker, /this\.current \?\?= this\.stopIfLeftOver\(\)/);
  assert.match(worker, /catch \(error\) \{\s*console\.log\(`the API's container could not be checked/);
});
