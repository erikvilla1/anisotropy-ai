/** What the Worker decides without the Cloudflare runtime (ADR-0056): which paths are the API's and what the container gets, and
 * which of the Worker's secrets and variables the container receives as its environment. Pure, so `tests/worker-routing.test.ts`
 * runs it in Node. */

export const API_PREFIX = "/api";

/** The container's path for a request to the site, or null when the request is not the API's. The site is built with
 * `NEXT_PUBLIC_ANISOTROPY_API_URL=/api`, so it calls `/api/v1/...`; the container's FastAPI listens at `/v1/...` and `/healthz`. */
export function apiPath(pathname: string): string | null {
  if (pathname === API_PREFIX) return "/";
  if (!pathname.startsWith(`${API_PREFIX}/`)) return null;
  return pathname.slice(API_PREFIX.length);
}

/** The pages that moved (ADR-0058 amendments 1 and 2): the chat and the studio are the coupon FEA workspace, their viewers its viewer.
 * wrangler.jsonc runs the Worker first for these paths, and it answers each with a 301 to the new address. */
export const MOVED_PAGES: Readonly<Record<string, string>> = {
  "/chat": "/workspace/fea",
  "/studio": "/workspace/fea",
  "/chat/view": "/workspace/fea/view",
  "/studio/view": "/workspace/fea/view",
};

/** The new address of a page that moved, with or without its trailing slash, or null for every other path. */
export function movedPath(pathname: string): string | null {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  return Object.hasOwn(MOVED_PAGES, path) ? MOVED_PAGES[path] : null;
}

/** Where a request to a page that moved is sent: the new address on the same origin, with the request's query; the browser keeps the
 * fragment itself. Null when the page did not move. */
export function movedLocation(requestUrl: string): string | null {
  const url = new URL(requestUrl);
  const moved = movedPath(url.pathname);
  return moved === null ? null : new URL(`${moved}${url.search}`, url.origin).toString();
}

/** The settings the API reads (api/src/anisotropy_api/settings.py), each a Worker secret or variable of the same name. The
 * container gets only the ones that are set and non-blank; the API refuses an inconsistent set itself (ADR-0003). */
export const CONTAINER_VARIABLES = [
  "DATABASE_URL", "DATABASE_URL_UNPOOLED", "ANISOTROPY_RUN_RECORDS",
  "ANISOTROPY_ACCESS_TEAM_DOMAIN", "ANISOTROPY_ACCESS_AUD", "ANISOTROPY_ALLOWED_ORIGINS",
  "ANISOTROPY_R2_BUCKET", "ANISOTROPY_R2_ENDPOINT", "ANISOTROPY_R2_ACCESS_KEY_ID", "ANISOTROPY_R2_SECRET_ACCESS_KEY",
  "ANISOTROPY_ASSISTANT_PROVIDER", "ANISOTROPY_ASSISTANT_MODEL", "ANTHROPIC_API_KEY",
  "ANTHROPIC_API_KEY_TESTING", // what our own testing on the site asks the model with, a key with its own monthly limit (ADR-0138 amendment 8)
  "ANISOTROPY_JOBS_PER_USER_PER_DAY", "ANISOTROPY_MODEL_CALLS_PER_USER_PER_DAY", "ANISOTROPY_AGENT_REQUESTS_PER_DAY",
  "ANISOTROPY_BATCH_MODEL_USD_PER_DAY", // what the sets of problems we solve at once may spend on the model a day (ADR-0241)
  "ANISOTROPY_CHECKS_MODEL_USD_PER_MONTH", // what our own checks may spend on the model on the site a month (ADR-0138 amendment 7)
  "ANISOTROPY_FOUNDER_EMAILS", "ANISOTROPY_CONNECTOR_UPLOADS",
  "ANISOTROPY_REVIEWER_EMAILS", // the team's engineers who close a job as verified, beside the founders (ADR-0222)
  "ANISOTROPY_ORCHESTRATOR", "ANISOTROPY_ORCHESTRATOR_COST_CAP_USD", // a sentence worked as stages of agents, and the most one request may cost (ADR-0191)
  "ANISOTROPY_FEATURE_MODELS", // the kinds of model call asked of another model than the site's (ADR-0225 amendment 3)
  "ANISOTROPY_FAST_FEATURES", // the kinds of model call that ask for fast mode, at twice the price (ADR-0225)
  // the model tree's settings (ADR-0206): a part's working stage planned by its agents alone (amendment 11), a plate with its sizes
  // started on the one model (amendment 16), a statement that names no section started there with no pick (amendment 33)
  "ANISOTROPY_AGENTS_PLAN", "ANISOTROPY_PLATES_ON_MODEL", "ANISOTROPY_START_ON_MODEL",
  "ANISOTROPY_REPAIR_READINGS", // a whole repair message read into fields to confirm: off until its test passes (ADR-0254 amendment 1)
  "ANISOTROPY_GIT_COMMIT",
  "ANISOTROPY_SOLVER_MEMORY_GIB", // the memory of a solver container: the setup check and the run both bound the second solver by it (ADR-0064 amendment 5)
  "ANISOTROPY_REUSE_SOLVES", // "on": an identical solve is made once; the API files the key and the solvers keep and take solves by it (ADR-0234)
] as const;

export type ContainerVariable = (typeof CONTAINER_VARIABLES)[number];

/** The site's language model (`wrangler.jsonc` "vars", ADR-0121 amendment 19). A name of its own, because a variable may not share a
 * secret's name: the model was the secret `ANISOTROPY_ASSISTANT_MODEL` before, and may still be set. The variable wins. */
export const SITE_MODEL_VARIABLE = "ANISOTROPY_SITE_MODEL";

export function containerEnvironment(env: object): Record<string, string> {
  const out: Record<string, string> = {};
  for (const name of CONTAINER_VARIABLES) {
    const value: unknown = Reflect.get(env, name);
    if (typeof value === "string" && value.trim() !== "") out[name] = value;
  }
  const model: unknown = Reflect.get(env, SITE_MODEL_VARIABLE);
  if (typeof model === "string" && model.trim() !== "") out.ANISOTROPY_ASSISTANT_MODEL = model.trim();
  return out;
}

/** The job queue (ADR-0056 amendment 3). The API's own container files a job and answers with its id in this header; the Worker sends
 * the id to the queue and drops the header. */
export const ENQUEUE_HEADER = "X-Anisotropy-Enqueue";
export const JOB_ROLE_VARIABLE = "ANISOTROPY_JOB_ROLE";

/** The wake-up (ADR-0056 amendment 11). The page asks the API's container (`POST /v1/wake`), which checks the sign-in as it does for
 * every request and answers with this header when it files jobs for the queue; the Worker then starts the pool's first free solver
 * and drops the header. Its value is 1, or the number of solvers a set of problems solved at once asked for (ADR-0241 amendment 2). */
export const WAKE_HEADER = "X-Anisotropy-Wake";

/** The solver containers' routes, which only the queue's consumer reaches: never forwarded from the site. */
export function isSolverPath(path: string): boolean {
  return path === "/v1/solver" || path.startsWith("/v1/solver/");
}

/** The API's own container: its variables, and the role `queue` when the Worker has the queue to hand jobs to (its binding). Without
 * the binding the API runs each job itself, one at a time, as before. */
export function apiEnvironment(env: object): Record<string, string> {
  const out = containerEnvironment(env);
  if (Reflect.get(env, "JOB_QUEUE") != null) out[JOB_ROLE_VARIABLE] = "queue";
  return out;
}

/** What a solver container does not get: the sign-in (no browser reaches it; the consumer's requests carry no token), the browser's
 * origins, the assistant, the per-user caps, and who sees an upload, who closes a job and how the connector's route is opened (ADR-0094
 * step 5, ADR-0222: all three are refused by the API without the sign-in), which are the API container's business. */
const NOT_FOR_SOLVERS: readonly ContainerVariable[] = [
  "ANISOTROPY_ACCESS_TEAM_DOMAIN", "ANISOTROPY_ACCESS_AUD", "ANISOTROPY_ALLOWED_ORIGINS",
  "ANISOTROPY_ASSISTANT_PROVIDER", "ANISOTROPY_ASSISTANT_MODEL", "ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_TESTING",
  "ANISOTROPY_JOBS_PER_USER_PER_DAY", "ANISOTROPY_MODEL_CALLS_PER_USER_PER_DAY", "ANISOTROPY_AGENT_REQUESTS_PER_DAY",
  "ANISOTROPY_BATCH_MODEL_USD_PER_DAY", "ANISOTROPY_CHECKS_MODEL_USD_PER_MONTH",
  "ANISOTROPY_FOUNDER_EMAILS", "ANISOTROPY_CONNECTOR_UPLOADS",
  "ANISOTROPY_ORCHESTRATOR", "ANISOTROPY_ORCHESTRATOR_COST_CAP_USD", "ANISOTROPY_FEATURE_MODELS", "ANISOTROPY_FAST_FEATURES",
  "ANISOTROPY_REVIEWER_EMAILS",
  "ANISOTROPY_AGENTS_PLAN", "ANISOTROPY_PLATES_ON_MODEL", "ANISOTROPY_START_ON_MODEL",
  "ANISOTROPY_REPAIR_READINGS",
];

/** How long a solver's server waits for its open connections once its host stops it, before it shuts down anyway (uvicorn reads
 * `--timeout-graceful-shutdown` from this variable): its shutdown stops the job it runs and says so on the job's row, and a connection
 * held open must not keep it running for the minutes the host allows before it kills the container (ADR-0056 amendment 16). */
export const SOLVER_SHUTDOWN_VARIABLE = "UVICORN_TIMEOUT_GRACEFUL_SHUTDOWN";
export const SOLVER_SHUTDOWN_S = "10";

/** A solver container: the database, the store and the commit, the role `solver`, and a bounded shutdown. */
export function solverEnvironment(env: object): Record<string, string> {
  const out = containerEnvironment(env);
  for (const name of NOT_FOR_SOLVERS) delete out[name];
  out[JOB_ROLE_VARIABLE] = "solver";
  out[SOLVER_SHUTDOWN_VARIABLE] = SOLVER_SHUTDOWN_S;
  return out;
}

/** What a container was started with, as one word: a SHA-256 of its variables, among them the commit the deploy names
 * (`ANISOTROPY_GIT_COMMIT`), so a deploy or a changed secret gives another word. Only the digest is kept in the container's storage,
 * never a value (ADR-0056 amendment 10). */
export async function releaseOf(variables: Record<string, string>): Promise<string> {
  const text = JSON.stringify(Object.keys(variables).sort().map((name) => [name, variables[name]]));
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** Whether a running container is left over from before a deploy: it runs, and what it was started with is not what it would be
 * started with now. A container whose start left no word (one started before this was written) counts as left over. */
export const leftOver = (running: boolean, startedWith: string | null, release: string): boolean => running && startedWith !== release;
