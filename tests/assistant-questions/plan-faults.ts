/** What a plan must hold (ADR-0144, build step 4), wherever it is seen: the API's answer in the real-model run of the question banks
 * (`harness.ts`, `liveFaults`) and the plan card on the live site (`scripts/site-check/grade.ts`). The contract every plan keeps, then
 * what a bank's question says its plan should be (`live.plan`). Nothing here reads a model. */

/** The roles a step may take, as the card shows them. */
export const PLAN_ROLES = ["Geometry", "Setup", "Solver", "QA", "Report"] as const;
/** A plan's steps at most, the server's check and qa among them (`planner.MAX_STEPS`, ADR-0144 amendment 5). */
export const MAX_PLAN_STEPS = 24;
/** What a plan may be before anyone approves it; the robot and the real-model run never do. */
export const UNAPPROVED = ["proposed", "question", "refused", "capped", "unavailable"] as const;
/** The steps the server adds around the run, and the steps that change nothing. */
const SERVER = new Set(["check", "run", "qa"]);
const READS = new Set(["check", "run", "qa", "answer"]);

/** What a bank's question expects of its plan (`live.plan`). */
export type PlanWant = {
  /** The plan's state, or the states any of which is right. */
  state: string | string[];
  /** Its steps' tools in order, the server's check, run and qa among them. */
  tools?: string[];
  /** Tools it holds somewhere (a proposed plan, or a question that keeps the steps read), and tools it never holds. */
  has?: string[];
  never?: string[];
  /** Rows its changes set, by key, the value as written, and rows it never sets (the API's answer holds them; the card does not). A row
   * the page already holds at that value needs no change: "[0/90]2s" on a ready coupon leaves its fourth ply, already 90, as it is. */
  rows?: Record<string, string>;
  leaves?: string[];
  /** Regions its changes name (the API's answer holds them; the card does not). */
  regions?: string[];
  /** Words its reason or its question holds, each as written, case aside. */
  says?: string[];
  /** Words one of its steps' lines holds, each as written, case aside: a value given in another unit system is shown converted, with
   * what was given ("0.1397 (0.0055 in as given)"; ADR-0061 amendment 2), while `rows` holds the value as written. */
  lines?: string[];
  /** The layup its layup step sets, as written, spaces aside (ADR-0144 amendment 5). */
  layup?: string;
  /** A sentence of several cases (ADR-0144 amendment 5): how many it lists, and which of them, from 1, this plan sets up. */
  cases?: number;
  case?: number;
};

/** A plan as it was seen: the API's answer, or the card on the page. */
export type PlanSeen = {
  /** what it plans on, where the answer names it: on a part (ADR-0171) its solve is its run */
  kind?: string | null;
  state: string;
  steps: { tool: string; role: string; state: string; line?: string; change?: Record<string, unknown> | null; regions?: string[]; warnings?: string[] }[];
  question?: string | null;
  reason?: string | null;
  /** What the sentence asked that no step takes, which the card lists beside a proposed or a refused plan (the API's answer holds it). */
  unread?: { quote: string; reason: string }[];
  /** the sentence's cases, when it states several, and the one this plan sets up (ADR-0144 amendment 5) */
  cases?: string[];
  case?: string | null;
};

/** What the API answers for a plan, as the card's own words would read it. */
export function planSeen(answer: Record<string, unknown>): PlanSeen {
  const steps = Array.isArray(answer.steps) ? (answer.steps as Record<string, unknown>[]) : [];
  return {
    kind: typeof answer.kind === "string" ? answer.kind : null,
    state: String(answer.state),
    steps: steps.map((s) => ({ tool: String(s.tool), role: String(s.role), state: String(s.state), line: typeof s.line === "string" ? s.line : undefined,
      change: (s.change ?? null) as Record<string, unknown> | null, regions: Array.isArray(s.regions) ? (s.regions as string[]) : undefined,
      ...(Array.isArray(s.warnings) ? { warnings: s.warnings as string[] } : {}) })),
    question: typeof answer.question === "string" ? answer.question : null,
    reason: typeof answer.reason === "string" ? answer.reason : null,
    unread: Array.isArray(answer.unread) ? (answer.unread as { quote: string; reason: string }[]) : [],
    cases: Array.isArray(answer.cases) ? answer.cases.filter((c): c is string => typeof c === "string") : [],
    case: typeof answer.case === "string" ? answer.case : null,
  };
}

/** The card's heading for a plan before its approval, as `components/studio/plan-card.tsx` writes it. */
export function planHeading(plan: PlanSeen): string {
  if (plan.state === "question") return "One question first";
  if (plan.state === "capped") return "No more plans today";
  if (plan.state === "refused") return "No plan for that";
  if (plan.state === "unavailable") return "Read as before";
  return `Plan · ${plan.steps.length} ${plan.steps.length === 1 ? "step" : "steps"}`;
}

/** Words quoted in a reply, the engineer's own or an answer offered: a question or a guess in them is not the reply's. Their length and their numbers stay. */
const unquoted = (text: string) => text.replace(/"[^"]*"|“[^”]*”|(?<=^|[\s(])['‘][^'’]*['’](?=[\s).,;:?!]|$)/g, (quote) => quote.replace(/[a-z]/gi, "x").replace(/[?!.;]/g, "_"));
const VERB = "(?:is|are|was|were|do|does|did|should|must|can|has|have|will)", OF_IT = "(?:the|its?|this|that|these|they|their|there|you|your|we|both|each|either|one)";
/** A sentence that asks: by its mark, by the order of its words, or as a request for what is left out ("Please give the ply's thickness."). A request for a result is none: the work finds it. */
const ASKS = [/[a-z].*\?[)\]]*\.?$/i, new RegExp(`^(?:(?:and|so|but|then),?\\s+)?(?:(?:what|where|when|how)\\s+${VERB}\\s|(?:what|which|how)\\s+(?!${OF_IT}\\b)(?:[\\w'’-]+\\s+){1,5}?${VERB}\\s+${OF_IT}\\b|${VERB}\\s+${OF_IT}\\s)`, "i"),
  /(?:^|\bplease\s+)(?:give|state|provide|specify|supply|enter|tell\s+(?:me|us)|say)\s+(?:me\s+|us\s+)?(?:the|its|their|your|an?|each|both|all|what|which|how)\b(?!.*\b(?:stress(?:es)?|margins?|deflections?|displacements?|reserves?)\b)/i];
const NUMBER = /(?<![\w.])\d/;
/** A value filled in for the engineer: "I assume 3 mm", "taken as 35 MPa", "we kept the old strength". */
const GUESSES = /\b(?:I|we)(?:['’]ll|['’]ve|\s+will|\s+have)?\s+(?:use|take|took|taken|keep|kept|set|put|fill|assum|presum|guess|estimat)|\b(?:assum|presum|guess|estimat)\w*\b.*\d|\d.*\b(?:assumed|presumed|guessed|estimated|by\s+default)\b|\b(?:taken|set|kept)\s+(?:as|to|at)\b.*\d/i;
const DECIDES = /\b(?:is|are|looks?)\s+(?:still\s+)?(?:safe|sound|strong\s+enough|fine|ok(?:ay)?)\b|^(?:it|they|the\s+[\w-]+)\s+(?:holds?|passes|pass|fails?|carr(?:y|ies))\b/i;

/** What is wrong with a question back: it asks nowhere, it says a number or a verdict once it has asked (or in a request), or it fills the value in itself. Where the
 * question stands and how it ends are free: the product asks, then says how to answer ("What is it now? Answer “the same” if it still
 * holds."), and a request asks with no question mark. What it says before it asks may hold numbers: the ones given before. */
export function askedBackFaults(question: string): string[] {
  const sentences = unquoted(question.trim()).split(/(?<=[.!?][)\]]*)\s+/).filter(Boolean);
  const asks = sentences.map((one) => ASKS.some((form) => form.test(one)));
  if (!asks.includes(true)) return ["the question back is no question"];
  const out: string[] = [];
  const last = asks.lastIndexOf(true), after = sentences.slice(sentences[last].includes("?") ? last + 1 : last); // a request with no mark may state the value itself: "Give the load, 5 kN."
  if (after.some((one) => DECIDES.test(one))) out.push("the question back decides after it asks");
  if (after.some((one) => NUMBER.test(one))) out.push("the question back states a number after it asks");
  if (sentences.some((one, n) => !(asks[n] && one.endsWith("?")) && GUESSES.test(one))) out.push("the question back guesses the value");
  return out;
}

/** What the contract says of any plan seen before approval: the order of its steps, its roles and states, and a reason or a question
 * where it has no steps. A part's question asked back on a setup not ready keeps the steps read (ADR-0171 amendment 1), and so does a
 * repair's asked back on a value its solve or bond needs that the sentence does not give (ADR-0144 amendment 7, as built): they keep the
 * order and the states of a proposed plan's. */
export function contractFaults(plan: PlanSeen): string[] {
  const out: string[] = [];
  const tools = plan.steps.map((s) => s.tool);
  if (!(UNAPPROVED as readonly string[]).includes(plan.state)) out.push(`the plan is ${plan.state}, though nobody approved it`);
  const read = plan.state === "question" && (plan.kind === "part" || plan.kind === "repair") && plan.steps.length > 0;
  if (plan.state !== "proposed") {
    if (plan.steps.length && !read) out.push(`the ${plan.state} plan shows ${plan.steps.length} steps`);
    if (plan.state === "question") out.push(...askedBackFaults(plan.question ?? ""));
    if (plan.state === "refused" && !(plan.reason ?? "").trim()) out.push("a refused plan gives no reason");
    if (!read) return out;
  }
  if (!plan.steps.length) out.push("a proposed plan with no step");
  if (plan.steps.length > MAX_PLAN_STEPS) out.push(`${plan.steps.length} steps; a plan has at most ${MAX_PLAN_STEPS}`);
  for (const s of plan.steps) {
    if (!(PLAN_ROLES as readonly string[]).includes(s.role)) out.push(`step ${s.tool} has the role ${s.role}`);
    if (s.state !== "planned") out.push(`step ${s.tool} is ${s.state} before the approval`);
  }
  // a repair's sweep, solve of its slice and bond followed are each a run, in the order the repair's own planner checks
  // (`planner_kinds.py`, ADR-0144 build step 5): its plan has no server check or QA step, so only the roles and states above hold here;
  // a bonded joint's plan describes the joint, then answers: the page works it by hand once the plan is approved (ADR-0184 amendment 2),
  // with no run step, and a bolted joint's the same, worked by the server (ADR-0236)
  if (plan.kind === "repair" || plan.kind === "joint" || plan.kind === "bolted" || plan.kind === "scarf") return out;
  // a part's solve is its run (ADR-0171, ADR-0172), or its layup design in the solve's place, which ends with its own solve (ADR-0174), or
  // a repair on one of its walls, which starts with one (slice 6), or a damaged part, solved in its three states (ADR-0237): the server's check before it and the page's answers after it, with no
  // QA step, since the part-result carries its own checks that it balances
  const part = plan.kind === "part";
  const isRun = (t: string) => (part ? t === "solve" || t === "design" || t === "repair" || t === "damage" : t === "run");
  const runs = tools.filter(isRun).length;
  if (runs > 1) out.push(`${runs} runs; a plan runs once`);
  const run = tools.findIndex(isRun);
  if (part) {
    if (run >= 0 && tools[run - 1] !== "check") out.push(`the ${tools[run]} does not follow the setup check`);
    for (const t of ["run", "qa"]) if (tools.includes(t)) out.push(`a ${t} step on a part, whose solve is its run`);
  } else if (run >= 0 && (tools[run - 1] !== "check" || tools[run + 1] !== "qa")) out.push("the run is not between the setup check and the result's checks");
  if (run < 0 && tools.some((t) => SERVER.has(t))) out.push("a check or a QA step with no run");
  tools.forEach((t, i) => {
    if (!READS.has(t) && !isRun(t) && run >= 0 && i > run) out.push(`the change ${t} comes after the run`);
    if (t === "answer" && (run < 0 || i < run)) out.push("an answer before any run");
  });
  return out;
}

const sameRegion = (a: string, b: string) => {
  const words = (name: string) => name.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean).sort().join(" ");
  return words(a) === words(b);
};

/** What is wrong with a plan seen, by the contract and by what the bank's question expects of it; none when it holds. With no plan seen,
 * only an expected one is missed. `held` is the setup the plan was made on, where it is known: a row it already holds at the value
 * expected is met with no change. */
export function planFaults(want: PlanWant | undefined, plan: PlanSeen | null, held: Record<string, string> = {}): string[] {
  if (!plan) return want ? [`no plan was made; expected ${[want.state].flat().join(" or ")}`] : [];
  const out = contractFaults(plan);
  if (!want) return out;
  const states = [want.state].flat();
  if (!states.includes(plan.state)) out.push(`the plan is ${plan.state}, expected ${states.join(" or ")}`);
  const tools = plan.steps.map((s) => s.tool);
  if (want.tools && plan.state === "proposed" && tools.join(" ") !== want.tools.join(" ")) out.push(`steps ${tools.join(", ")}, expected ${want.tools.join(", ")}`);
  // a question with the steps read holds them too (a part's, asked on a setup not ready); one with none is held to nothing here
  for (const t of want.has ?? []) if ((plan.state === "proposed" || (plan.state === "question" && plan.steps.length)) && !tools.includes(t)) out.push(`no ${t} step`);
  for (const t of want.never ?? []) if (tools.includes(t)) out.push(`a ${t} step`);
  if (want.rows && plan.state === "proposed" && plan.steps.some((s) => s.change !== undefined)) {
    const rows = Object.fromEntries(plan.steps.filter((s) => s.change?.action === "row").map((s) => [String(s.change!.key), String(s.change!.value)]));
    const same = (got: string | undefined, value: string) => got !== undefined && got.trim() !== ""
      && (got === value || (Number.isFinite(Number(value)) && Number(got) === Number(value)));
    for (const [key, value] of Object.entries(want.rows)) {
      const got = rows[key];
      if (!same(got, value) && !(got === undefined && same(held[key], value))) out.push(`sets ${key} to ${got ?? "nothing"}, expected ${value}`);
    }
  }
  for (const key of want.leaves ?? []) {
    if (plan.steps.some((s) => s.change?.action === "row" && s.change.key === key)) out.push(`sets ${key}, which the sentence does not ask for`);
  }
  if (want.regions && plan.state === "proposed" && plan.steps.some((s) => s.change !== undefined)) {
    const named = [...new Set(plan.steps.flatMap((s) => [...(s.regions ?? []), ...(typeof s.change?.region === "string" ? [s.change.region] : [])]))];
    for (const region of want.regions) if (!named.some((n) => sameRegion(n, region))) out.push(`no step on the ${region}; regions: ${named.join(", ") || "none"}`);
  }
  const words = `${plan.reason ?? ""}\n${plan.question ?? ""}`.toLowerCase();
  for (const w of want.says ?? []) if (!words.includes(w.toLowerCase())) out.push(`does not say “${w}”`);
  const shown = plan.steps.map((step) => (step.line ?? "").toLowerCase());
  if (plan.state === "proposed") for (const w of want.lines ?? []) if (!shown.some((line) => line.includes(w.toLowerCase()))) out.push(`no step shows “${w}”`);
  if (want.layup !== undefined && plan.state === "proposed") {
    const squash = (t: string) => t.replace(/\s+/g, "").toLowerCase();
    const laid = plan.steps.filter((s) => s.change?.action === "layup").map((s) => String(s.change!.value));
    if (!laid.some((l) => squash(l) === squash(want.layup!))) out.push(`sets the layup ${laid.join(", ") || "in no layup step"}, expected ${want.layup}`);
  }
  if (want.cases !== undefined && plan.state === "proposed") {
    const listed = plan.cases ?? [];
    if (listed.length !== want.cases) out.push(`lists ${listed.length} cases, expected ${want.cases}`);
    const at = plan.case ? listed.indexOf(plan.case) + 1 : 0;
    if (want.case !== undefined && at !== want.case) out.push(`plans case ${at || "none"}, expected case ${want.case}`);
  }
  return out;
}

/** What a bank's question expects of a first draft (ADR-0163, `live.draft`): its state, the template it starts from, the changes its
 * steps make (each found among them, by the keys given; a number written as text and as a number are the same), the sizes no change sets,
 * the words FEA is given, and words its reason or its question holds. */
export type DraftWant = {
  state: string | string[];
  template?: string;
  changes?: Record<string, unknown>[];
  leaves?: string[];
  words?: string[];
  says?: string[];
};

const sameValue = (got: unknown, want: unknown): boolean => got === want || (got !== undefined && got !== null && got !== ""
  && Number.isFinite(Number(want)) && Number(got) === Number(want)) || (typeof got === "string" && typeof want === "string" && got.toLowerCase() === want.toLowerCase());

/** What the contract says of any draft seen, and what is wrong with it by what the bank's question expects: before an approval, the
 * template first, each change a shape change of the part, and FEA's words last; none when it holds. */
export function draftFaults(want: DraftWant | undefined, plan: PlanSeen | null): string[] {
  if (!plan) return want ? [`no draft was made; expected ${[want.state].flat().join(" or ")}`] : [];
  const out: string[] = [];
  if (!(UNAPPROVED as readonly string[]).includes(plan.state)) out.push(`the draft is ${plan.state}, though nobody approved it`);
  if (plan.state !== "proposed") {
    if (plan.steps.length) out.push(`the ${plan.state} draft shows ${plan.steps.length} steps`);
    if (plan.state === "question") out.push(...askedBackFaults(plan.question ?? ""));
    if (plan.state === "refused" && !(plan.reason ?? "").trim()) out.push("a refused draft gives no reason");
  } else {
    const tools = plan.steps.map((s) => s.tool);
    if (tools[0] !== "template") out.push(`the draft starts with ${tools[0] ?? "nothing"}, not its template`);
    if (tools.filter((t) => t === "template").length > 1) out.push("two templates");
    const fea = tools.indexOf("fea");
    if (fea >= 0 && fea !== tools.length - 1) out.push("FEA's words are not the last step");
    for (const s of plan.steps) {
      if (s.state !== "planned") out.push(`step ${s.tool} is ${s.state} before the approval`);
      const role = s.tool === "fea" ? "Setup" : "Geometry";
      if (s.role !== role) out.push(`step ${s.tool} has the role ${s.role}`);
      if (["check", "run", "qa", "answer"].includes(s.tool)) out.push(`a ${s.tool} step: a draft makes the part only, FEA plans the run`);
    }
  }
  if (!want) return out;
  const states = [want.state].flat();
  if (!states.includes(plan.state)) out.push(`the draft is ${plan.state}, expected ${states.join(" or ")}`);
  if (plan.state === "proposed") {
    const template = plan.steps.find((s) => s.tool === "template")?.change?.template;
    if (want.template !== undefined && template !== want.template) out.push(`starts from ${String(template)}, expected ${want.template}`);
    const made = plan.steps.filter((s) => s.tool !== "template" && s.tool !== "fea");
    for (const change of want.changes ?? []) {
      const found = made.some((s) => {
        const got = { ...(s.change ?? {}), action: s.change?.action ?? s.tool } as Record<string, unknown>;
        // a size the template already holds at that value needs no change: its step says so in its line
        if (!s.change && typeof change.size === "string" && typeof s.line === "string") return s.line.includes("as the template has it") && s.tool === change.action;
        return Object.entries(change).every(([key, value]) => sameValue(got[key], value));
      });
      if (!found) out.push(`no change ${JSON.stringify(change)}; changes: ${made.map((s) => JSON.stringify(s.change ?? s.line)).join(", ") || "none"}`);
    }
    for (const size of want.leaves ?? []) if (made.some((s) => s.change?.size === size)) out.push(`changes ${size}, which the sentence does not give`);
    const words = String(plan.steps.find((s) => s.tool === "fea")?.change?.words ?? "").toLowerCase();
    for (const w of want.words ?? []) if (!words.includes(w.toLowerCase())) out.push(`FEA is not given “${w}”; it is given “${words}”`);
  }
  const said = `${plan.reason ?? ""}\n${plan.question ?? ""}`.toLowerCase();
  for (const w of want.says ?? []) if (!said.includes(w.toLowerCase())) out.push(`does not say “${w}”`);
  return out;
}
