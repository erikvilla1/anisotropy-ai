/** What a bonded joint's answer in the conversation shows beside its words (ADR-0184 amendment 31): the values it was worked with, the
 * steps of the working and which drawing leads. Every number is stated by the engineer or answered by the engine (ADR-0001); this file
 * words and picks, and computes nothing. Pure, so `tests/joint-card.test.ts` holds it. */
import { JOINT_CRITERIA, JOINT_UNIT_LABELS, isDouble, wholeSaid, adherendName, adherendSaid, adhesiveName, jointLead, safetyLines, stateLoadSaid, stateOf, degreesOf, type JointAnswer, type JointBasis, type JointCheck, type JointReport, type JointTable } from "./joint";
import { basisOf, withPeel, type JointQuestion, type JointSaid } from "./joint-chat";
import { libraryPly } from "./library-ply";
import { shown, unitText } from "./repair";
import type { Uncounted } from "./safety-factor";

/** What an answer was worked with, kept with it: the joint, the engine's report on it and the engine's version. */
export type JointWorked = { joint: JointTable; report: JointReport; engine_version: string };
/** The form an answer takes, as the plan says it: the question decides it (`FORMS_OF` in the API's joint planner). */
export const JOINT_FORMS = ["number", "curve", "explanation", "comparison"] as const;
export type JointForm = (typeof JOINT_FORMS)[number];
export const formOf = (value: unknown): JointForm => (JOINT_FORMS.includes(value as JointForm) ? value as JointForm : "number");

/** The form a question asks for in its own words, where the page reads it without a plan: why it is so, how it runs along the bond, or the value. */
export const formSaid = (question: string): JointForm => (/^\s*(?:so\s+|and\s+|but\s+)?(?:why|how come|explain)\b|\bexplain (?:why|how)\b/i.test(question) ? "explanation"
  : /\b(?:plot|graph|curve|diagram|distribution)\b/i.test(question) ? "curve" : "number");

/** The answer as it is kept with the conversation: the curves to six figures, which draws the same line in a third of the room. */
export function jointWorked(answer: Pick<JointAnswer, "joint" | "report" | "engine_version">): JointWorked {
  const six = (value: unknown): unknown => (typeof value === "number" ? Number(value.toPrecision(6)) : Array.isArray(value) ? value.map(six)
    : typeof value === "object" && value !== null ? Object.fromEntries(Object.entries(value).map(([k, v]) => [k, six(v)])) : value);
  const small = (value: unknown, key = ""): unknown => (key === "curve" || key === "strain_curve" || key === "profile" ? six(value) : Array.isArray(value) ? value.map((v) => small(v))
    : typeof value === "object" && value !== null ? Object.fromEntries(Object.entries(value).map(([k, v]) => [k, small(v, k)])) : value);
  return { joint: answer.joint, report: small(answer.report) as JointReport, engine_version: answer.engine_version };
}

/** Whether the joint is still the one an answer was worked with. */
export const stillWorked = (worked: Pick<JointWorked, "joint">, joint: JointTable): boolean => JSON.stringify(worked.joint) === JSON.stringify(joint);

/** Whether the bond's largest shear stress is at its two ends alike, at the load the answer is given at. */
function sameAtBothEnds(report: JointReport): boolean {
  const state = report.adhesives[0] && stateOf(report.adhesives[0], figuresAt(report, "")), first = state?.boundaries[0], last = state?.boundaries.at(-1);
  if (!state || !first || !last) return false;
  const most = Math.abs(state.peak_shear.value), at = (x: number) => Math.max(...state.stations.filter((s) => Math.abs(s.x - x) < 1e-9 * report.length).map((s) => Math.abs(s.shear)));
  return Math.abs(at(first.x) - most) < 1e-6 * most && Math.abs(at(last.x) - most) < 1e-6 * most;
}

/** The words of an answer as its card sets them: `lead` first and large, `second` under it, then the rest. A largest stress is said with
 * whether the adhesive stays elastic, which the engine's answer holds and the question is nearly always after. */
export function cardWords(said: JointSaid, report: JointReport | null, alone: boolean, uncounted: Uncounted = false): { lead: string; second: string | null; rest: string[] } {
  if (said.kind !== "answer" || !report) return { lead: said.heading, second: null, rest: said.lines };
  const [first, ...rest] = said.lines;
  if (said.asks === "peak" && report.adhesives.length === 1) {
    const found = /^([\d.,]+ \S+), (.+)$/.exec(said.heading), at = /^The largest shear stress in the adhesive, (.+), by hand\.$/.exec(first ?? "");
    const second = !alone || report.adhesives[0].elastic_limit_load === null ? null : uncounted ? "Whether it stays elastic is not said, as part of what you wrote is not counted." : `${jointLead(report)}. ${safetyLines(report).filter((line) => !said.lines.includes(line)).join(" ")}${report.safety ? " The stress is at the load as stated, without the factor." : ""}`.trim();
    // the load this line adds to the answer brings what is not checked with it (amendment 57)
    const under = (lines: string[]) => (second === null ? lines : withPeel({ ...said, heading: second, lines }, report, "").lines);
    if (found && at) return { lead: `The largest shear stress is ${found[1]}, ${sameAtBothEnds(report) ? `at both ends of the ${report.adhesives[0].at_load?.boundaries.length === 2 && !report.doubler ? "overlap" : "bond"}` : found[2]}`,
      second, rest: under(second?.includes(at[1]) ? rest : said.lines) };
    return { lead: said.heading, second, rest: under(said.lines) };
  }
  return { lead: said.heading, second: first ?? null, rest };
}

/** Every answer of a card in words, a line said in one not said again in the next. */
export function cardAnswers(said: JointSaid[], report: JointReport | null, uncounted: Uncounted = false): { lead: string; second: string | null; rest: string[] }[] {
  const told = new Set<string>();
  return said.map((each) => cardWords(each, report, said.length === 1, uncounted)).map((words) => {
    const fresh = (line: string | null) => line !== null && !told.has(line) && !!told.add(line);
    told.add(`${words.lead}.`);
    return { lead: words.lead, second: fresh(words.second) ? words.second : null, rest: words.rest.filter(fresh) };
  });
}

/** The sizes the message gave indirectly, each with the working it was found by ("150 mm + 150 mm − 275 mm = 25 mm"), out of what was read (ADR-0207
 * amendment 3): said beside the answer, as nobody typed them. */
export function workedOut(read: readonly string[]): string[] {
  const each = read.flatMap((line) => /Worked out from your message: (.+)$/.exec(line)?.[1].split("; ") ?? []);
  return each.length ? [`From your message: ${[...new Set(each)].join("; ")}.`] : [];
}

/** One value the answer was worked with: what it is, and the value as typed with its unit. */
export type ValueRow = { is: string; value: string };
const PLY_VALUES = ["E1", "E2", "G12", "nu12", "F1t", "F1c", "F2t", "F2c", "F6"] as const; // as the joint's panel names them (amendment 29)
/** What stands for the material of a part nobody named: its values are listed all the same, and which material they are of is not known. */
export const NOT_NAMED = "not named";
/** Every value of the joint in words, in the order an engineer states them. */
export function valueRows(joint: JointTable): ValueRow[] {
  const unit = JOINT_UNIT_LABELS[joint.units], degrees = degreesOf(joint.units);
  const rows: ValueRow[] = [];
  const add = (is: string, value: unknown, of = "") => { if (typeof value === "number") rows.push({ is, value: `${shown(value, 6)}${of ? ` ${of}` : ""}` }); };
  const layup = (is: string, value: string | number[] | undefined) => { if (value !== undefined) rows.push({ is, value: Array.isArray(value) ? `[${value.join("/")}]` : value }); };
  const unsaid = (who: string, given: string | null | undefined, from: number) => { if (!given?.trim() && rows.length > from) rows.splice(from, 0, { is: `${who}: material`, value: NOT_NAMED }); }; // over the values it is said of
  const double = isDouble(joint), unnamed = (side: "load_in" | "load_out") => (joint.doubler ? (side === "load_in" ? "the part under the doubler" : double ? "each doubler" : "the doubler") : double ? (joint.middle === side ? "the middle part" : "each outer part") : side === "load_in" ? "the part the load comes in through" : "the part the load leaves through");
  const name = { load_in: joint.adherends.load_in.name ?? unnamed("load_in"), load_out: joint.adherends.load_out.name ?? unnamed("load_out") };
  if (joint.doubler) rows.push({ is: double ? "A doubler on each face of" : "The part that runs on under the doubler", value: name.load_in.replace(/^the /, "") });
  else if (double) rows.push({ is: "Double lap, in the middle", value: name[joint.middle!].replace(/^the /, "") });
  const cap = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
  for (const side of ["load_in", "load_out"] as const) {
    const row = joint.adherends[side], who = cap(name[side]), from = rows.length;
    add(`${who}: modulus`, row.modulus, unit.modulus); add(`${who}: in-plane shear modulus`, row.shear_modulus, unit.modulus);
    add(`${who}: strength in tension`, row.tension_strength, unit.stress); add(`${who}: strength in compression`, row.compression_strength, unit.stress);
    add(`${who}: length outside the overlap`, row.free_length, unit.length);
    const held = row.library ? libraryPly(row.library, row.dataset, unit) : null; // its name, its data set and the values the engine reads of it
    layup(`${who}: layup`, row.layup);
    if (row.library) rows.push({ is: `${who}: ply`, value: held ? `${held.name}, ${held.dataset}, from the material library` : `${row.library}, from the material library` });
    add(`${who}: ply thickness`, row.ply_thickness ?? held?.thickness, unit.length);
    for (const key of PLY_VALUES) add(`${who}: ply ${key}`, row[key] ?? held?.values[key], key === "nu12" ? "" : key.startsWith("E") || key.startsWith("G") ? unit.modulus : unit.stress);
    if (held && !held.strengths) rows.push({ is: `${who}: ply strengths`, value: "not all five in the library, so none used" });
    if (row.plies_dropped_at) rows.push({ is: `${who}: its plies end`, value: row.plies_dropped_at === "bond" ? "next to the bond" : "at the outside" });
    add(`${who}: transverse shear modulus`, row.transverse_shear_modulus, unit.modulus); add(`${who}: thermal expansion`, row.thermal_expansion, `per ${degrees}`);
    if (!row.library) unsaid(who, row.name, from); // a library ply says its material itself
  }
  joint.steps.forEach((s, k) => {
    const at = joint.steps.length > 1 ? `Step ${k + 1}` : joint.doubler ? "Doubler" : "Overlap";
    add(`${at}: length`, s.length, unit.length); add(`${at}: thickness of ${name.load_in}`, s.load_in_thickness, unit.length); add(`${at}: thickness of ${name.load_out}`, s.load_out_thickness, unit.length);
    layup(`${at}: layup of ${name.load_in} there`, s.load_in_layup); layup(`${at}: layup of ${name.load_out} there`, s.load_out_layup);
    add(`${at}: modulus of ${name.load_in} there`, s.load_in_modulus, unit.modulus); add(`${at}: modulus of ${name.load_out} there`, s.load_out_modulus, unit.modulus);
  });
  joint.adhesives.forEach((a, k) => {
    const who = cap(a.name ?? (joint.adhesives.length > 1 ? `adhesive ${k + 1}` : "adhesive")), from = rows.length;
    add(`${who}: shear modulus`, a.shear_modulus, unit.stress); add(`${who}: thickness`, a.thickness, unit.length);
    add(`${who}: shear strength`, a.shear_strength, unit.stress); add(`${who}: plastic shear strain`, a.plastic_strain); add(`${who}: peel strength`, a.peel_strength, unit.stress); add(`${who}: modulus in tension`, a.tensile_modulus, unit.stress);
    add(`${who}: shear strain its load is asked at`, a.design_strain); if (typeof a.design_share === "number") rows.push({ is: `${who}: share of its plastic strain its load is asked at`, value: `${shown(100 * a.design_share, 6)} %` });
    unsaid(who, a.name, from);
  });
  add("Load along the joint", joint.applied?.load, unit.load); add("Shear load in its plane", joint.applied?.shear, unit.load); add("Width the load acts on", joint.applied?.width, unit.length);
  joint.held?.forEach((h) => { add("Load along the joint, held", h.load, unit.load); add("Shear load, held", h.shear, unit.load); add("Load along the joint, held at a share of its elastic limit", h.load_share); add("Shear load, held at a share of its elastic limit", h.shear_share); });
  add("Share of each thickness that shears with the bond", joint.transverse?.share);
  add("Factor of safety on the load", joint.safety?.factor);
  add("Temperature change", joint.temperature?.change, degrees); add("Cure temperature", joint.temperature?.cure, degrees); add("Service temperature", joint.temperature?.service, degrees);
  if (joint.check?.criterion) rows.push({ is: "Plies checked by", value: JOINT_CRITERIA[joint.check.criterion] });
  add("Interaction term f12*", joint.check?.f12_star);
  return rows;
}

/** How the answer was worked, a line each and a row for each step: the method's one equation, then the engine's own numbers in the order it
 * works them. Null where the answer says no average or transfer length (two loads at once, or an answer from before they were given). */
export type JointWorking = { lines: string[]; head: string[]; rows: string[][] };
export function jointWorking(report: JointReport, basis: JointBasis, index = 0): JointWorking | null {
  const answer = report.adhesives[index], state = answer && stateOf(answer, basis), steps = state?.step_loads;
  if (state?.doubler_load && state.transfer_lengths) return doublerWorking(report, answer, state, index);
  if (!state || !steps?.length || steps.some((s) => typeof s.average_shear !== "number" || typeof s.transfer_length !== "number")) return null;
  const force = unitText(report.units.force), stress = unitText(report.units.stress), length = unitText(report.units.length);
  const at = (step: number, fraction: number) => state.stations.find((s) => s.step === step && s.fraction === fraction) ?? (fraction === 0 ? state.stations.find((s) => s.step === step - 1 && s.fraction === 1) : undefined);
  const several = report.adhesives.length > 1, stretch = report.loading === "shear" ? "1/(G₁t₁) + 1/(G₂t₂)" : "1/(E₁t₁) + 1/(E₂t₂)", own = report.loading === "shear" ? "G₁, G₂ and t each part's in-plane shear modulus and thickness" : "E and t each part's modulus and thickness";
  return {
    lines: [
      `${several ? `${adhesiveName(answer, index)}, at` : "At"} ${stateLoadSaid(state, report)}, the adhesive hands the load from ${adherendName(report, "load_in").replace(/^The /, "the ")} to ${adherendName(report, "load_out").replace(/^The /, "the ")}.`,
      `In each step it does so over a transfer length 1/λ from the ends, with ${answer.transverse
        ? `λ² = K · (${stretch}): K is how stiff in shear the adhesive and each part's share of its thickness are together, ${own}.`
        : `λ² = G/η · (${stretch}): G and η are the adhesive's shear modulus and thickness, ${own}.`}`,
      ...(wholeSaid(report) ? [`${wholeSaid(report)} The middle part's thickness counts by half on each side.`] : []),
      "The shorter 1/λ is beside the step, the more the stress crowds to its ends and the less the middle carries.",
    ],
    head: ["Step", `Load passed (${force})`, `Average shear (${stress})`, `1/λ (${length})`, `At its start (${stress})`, `At its end (${stress})`],
    rows: steps.map((s) => [String(s.step), shown(Math.abs(s.load)), shown(Math.abs(s.average_shear!)), shown(s.transfer_length!), shown(Math.abs(at(s.step, 0)?.shear ?? NaN)), shown(Math.abs(at(s.step, 1)?.shear ?? NaN))]),
  };
}

/** The same of a doubler (ADR-0184 amendment 40), whose bond passes load in over one end and back out over the other. */
function doublerWorking(report: JointReport, answer: JointReport["adhesives"][number], state: NonNullable<ReturnType<typeof stateOf>>, index: number): JointWorking {
  const force = unitText(report.units.force), stress = unitText(report.units.stress), length = unitText(report.units.length), into = adherendSaid(report, "load_out");
  const at = (step: number, fraction: number) => state.stations.find((s) => s.step === step && s.fraction === fraction) ?? (fraction === 0 ? state.stations.find((s) => s.step === step - 1 && s.fraction === 1) : undefined);
  const own = report.loading === "shear" ? "G₁, G₂ and t each part's in-plane shear modulus and thickness" : "E and t each part's modulus and thickness", stretch = report.loading === "shear" ? "1/(G₁t₁) + 1/(G₂t₂)" : "1/(E₁t₁) + 1/(E₂t₂)";
  return {
    lines: [
      `${report.adhesives.length > 1 ? `${adhesiveName(answer, index)}, at` : "At"} ${stateLoadSaid(state, report)}, both ends of ${into} are free, and ${adherendSaid(report, "load_in")} carries the whole load at each.`,
      `The adhesive passes load in over one end and back out over the other, each over about a transfer length 1/λ, with ${answer.transverse
        ? `λ² = K · (${stretch}): K is how stiff in shear the adhesive and each part's share of its thickness are together, ${own}.` : `λ² = G/η · (${stretch}): G and η are the adhesive's shear modulus and thickness, ${own}.`}`,
      `Far from its ends both parts stretch alike, so the doubler takes its share of the load by stiffness. Here it takes ${shown(Math.abs(state.doubler_load!.load))} ${force} at most, ${shown(state.doubler_load!.at ?? state.doubler_load!.x)} ${length} along.`,
      ...(wholeSaid(report) ? [wholeSaid(report)!] : []),
    ],
    head: ["Step", `1/λ (${length})`, `Shear at its start (${stress})`, `At its end (${stress})`, `Carried at its end (${force})`],
    rows: state.transfer_lengths!.map((l, k) => [String(k + 1), shown(l), shown(Math.abs(at(k + 1, 0)?.shear ?? NaN)), shown(Math.abs(at(k + 1, 1)?.shear ?? NaN)), shown(Math.abs(state.boundaries[k + 1]?.load_out_force ?? NaN))]),
  };
}

/** The drawings of an answer, the one that answers the question first. */
export type JointFigure = "sketch" | "shear" | "strain" | "forces" | "envelope" | "thickness" | "equations" | "transverse";
export function jointFigures(asks: JointQuestion | undefined, form: JointForm, report: JointReport): JointFigure[] {
  if (asks === "outside") return [];
  if (asks === "combined" && report.adhesives.some((a) => a.interaction)) return ["sketch", "envelope"];
  if (asks === "bondline" && report.adhesives.some((a) => a.bondline)) return ["thickness", "sketch"];
  if (asks === "yielded" && report.adhesives.some((a) => a.at_load?.strain_curve ?? a.at_limit?.strain_curve)) return ["sketch", "shear", "strain"];
  if (asks === "equations" && report.adhesives.some((a) => a.equations)) return ["equations", "forces", "sketch"];
  if (asks === "design" && report.adhesives.some((a) => a.design?.state)) return ["sketch", "shear", ...(report.adhesives.some((a) => a.design?.state?.strain_curve) ? ["strain" as const] : [])];
  if (asks === "failure" && report.adhesives.some((a) => a.at_failure)) return ["sketch", "shear", "strain"];
  if (asks === "transverse" && report.adhesives.some((a) => a.transverse?.profile)) return ["transverse", "sketch"];
  if (asks === "forces" || asks === "steps") return ["sketch", "forces"];
  if (form === "explanation") return ["shear", "forces"];
  if (form === "curve" || asks === "stations") return ["shear", "sketch"];
  return ["sketch", "shear"];
}
export const figuresAt = (report: JointReport, question: string, asks?: JointQuestion): JointBasis => basisOf(report, question, asks);

/** The drawings of a card's answers, each at the load its own answer is given at, and none drawn twice: with several loads asked for, the curve at each. */
export type JointDrawn = { figure: JointFigure; basis: JointBasis };
export function figuresOf(report: JointReport, answers: { asks: JointQuestion | undefined; form: JointForm; question: string }[]): JointDrawn[] {
  const placeless = new Set<JointFigure>(["sketch", "envelope", "thickness", "equations", "transverse"]), found = new Map<string, JointDrawn>();
  for (const { asks, form, question } of answers) {
    const basis = figuresAt(report, question, asks);
    for (const figure of jointFigures(asks, form, report)) { const key = placeless.has(figure) ? figure : `${figure} ${basis}`; if (!found.has(key)) found.set(key, { figure, basis }); }
  }
  // a plot asked for is drawn for every load asked about, and each more thing asked has room for two of its own; else the first four say it
  return [...found.values()].slice(0, answers.some((a) => a.form === "curve") ? 8 : Math.min(8, 4 + 2 * (answers.length - 1)));
}

/** A step's equations as the card typesets them (ADR-0238): what each letter is, the matrix with its numbers, and the loads it gives. */
export type EquationsShown = { constants: { head: string[]; rows: string[][] }; latex: string[]; notes: string[] };
export function equationsShown(report: JointReport, index: number): EquationsShown | null {
  const e = report.adhesives[index]?.equations;
  if (!e) return null;
  const force = unitText(report.units.force), length = unitText(report.units.length), out = adherendSaid(report, "load_out"), n = e.loads.length, tex = (value: number) => shown(value).replace("\u2212", "-").replace(/ × 10([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)/, (_, power: string) => `\\times 10^{${[...power].map((c) => (c === "⁻" ? "-" : String("⁰¹²³⁴⁵⁶⁷⁸⁹".indexOf(c)))).join("")}}`);
  const constants = { head: ["Step", `λ, 1/${length}`, `C, ${force}`], rows: e.constants.map((c) => [String(c.step), shown(c.lambda), shown(c.long_load)]) };
  const notes = [`N₁ to N${sub(n)} are the loads in ${out}, from where the load comes in to the end of step ${n - 1}: N₁ = ${shown(e.loads[0])} and N${sub(n)} = ${shown(e.loads[n - 1])} ${force}, the ends of the bond.`,
    `C is what ${out} would carry far from the ends of a long step, and 2c is the step's length.`];
  if (!e.rows.length) return { constants, latex: [], notes };
  const times = (row: JointEquationRow, number: number) => row.terms.find((t) => t.number === number)?.times ?? 0, unknown = e.rows.map((r) => r.after_step + 1);
  // up to six places the whole matrix stands on the card; more are a line each
  const solved = unknown.map((number, k) => `N_{${number}} = ${tex(e.loads[k + 1])}`);
  const small = unknown.length <= 6, column = (rows: string[]) => `\\begin{Bmatrix} ${rows.join(" \\\\ ")} \\end{Bmatrix}`;
  const numbers = small ? [`\\begin{bmatrix} ${e.rows.map((r) => unknown.map((number) => tex(times(r, number))).join(" & ")).join(" \\\\ ")} \\end{bmatrix} ${column(unknown.map((number) => `N_{${number}}`))} = ${column(e.rows.map((r) => tex(r.value)))}`]
    : e.rows.map((r) => `${r.terms.map((t, k) => `${k && t.times >= 0 ? "+ " : ""}${tex(t.times)}\\,N_{${t.number}}`).join(" ")} = ${tex(r.value)}`);
  return { constants, notes, latex: [
    // an operator goes with the term after it, so a narrow page breaks before a minus and never cuts it off
    [`-\\frac{\\lambda_{k}}{\\sinh 2\\lambda_{k}c_{k}}\\,N_{k}`, `+(\\lambda_{k}\\coth 2\\lambda_{k}c_{k}`, `+\\lambda_{k+1}\\coth 2\\lambda_{k+1}c_{k+1})\\,N_{k+1}`, `-\\frac{\\lambda_{k+1}}{\\sinh 2\\lambda_{k+1}c_{k+1}}\\,N_{k+2}`,
      `=\\lambda_{k}C_{k}\\tanh\\lambda_{k}c_{k}`, `+\\lambda_{k+1}C_{k+1}\\tanh\\lambda_{k+1}c_{k+1}`].map((term, t) => (t ? `\\;\\mathord{${term[0]}}\\;${term.slice(1)}` : term)).join("\\allowbreak "),
    ...numbers, ...(small ? [solved.join(", \\quad ")] : [])] };
}
type JointEquationRow = NonNullable<JointReport["adhesives"][number]["equations"]>["rows"][number];
const sub = (n: number): string => [...String(n)].map((d) => "₀₁₂₃₄₅₆₇₈₉"[Number(d)]).join("");

/** What the hand calculation is, in the small line under the answer. */
export function cardMethod(report: JointReport): string {
  return ["Hand calculation", "shear lag", ...(report.middle ? ["loads of the whole double lap"] : []), ...(report.temperature ? ["temperature change included"] : []), "peel not included"].join(" · ");
}

/** The hand answer's shear along the bond beside the solid model's, from a check's report (ADR-0231 amendment 5): every column of the model's
 * bricks, and the hand answer's own curve where `worked` holds it for the load the check was run at, else the few places the report sets
 * side by side. Null where the check gives no such answer. */
export function besideOf(check: JointCheck, worked?: JointReport | null): { unit: string; length: string; hand: { x: number; y: number }[]; solid: { x: number; y: number }[]; ends: number[] } | null {
  const { solid, beside, units } = check.report;
  if (!solid || !beside) return null;
  const adhesive = worked?.adhesives[check.report.adhesive.number - 1], state = adhesive ? stateOf(adhesive, check.report.load_is === "the load stated" ? "load" : "limit") : null;
  const same = state && Math.abs(Math.abs(state.load) - Math.abs(check.report.load)) <= 1e-6 * Math.abs(check.report.load);
  return { unit: unitText(units.stress), length: unitText(units.length), hand: same ? state.curve.map((c) => ({ x: Number(c.x.toPrecision(6)), y: Number(c.shear.toPrecision(6)) })) : beside.places.map((p) => ({ x: p.x, y: p.hand })), solid: solid.along.map((p) => ({ x: p.x, y: p.shear })),
    ends: [0, ...beside.places.filter((p) => p.at === "end").map((p) => p.x)] };
}

/** What a check of the hand answer by a 3D model needs beside the joint, asked for by code when the button is tapped (ADR-0231 amendment 4). */
export function checkNeeds(joint: JointTable): string {
  const needs = [...(joint.adhesives.length > 1 ? ["which adhesive to check"] : []), ...(joint.applied?.width === undefined ? ["the joint's width"] : []),
    "the Poisson's ratio of each part and of the adhesive"];
  return `The 3D model also needs ${needs.length > 1 ? `${needs.slice(0, -1).join(", ")} and ${needs[needs.length - 1]}` : needs[0]}. What are they?`;
}
/** The sentence the button stands for: planned with the values the engineer then gives. */
export const CHECK_ASK = "Check the hand answer with a 3D solid model";

/** What a joint still to be stated is asked for: every value one needs, none of them filled in. */
export const STATE_IT = ["State the joint in one message: each part's modulus and thickness, the length of the overlap or of each step, the adhesive's thickness and shear modulus, and the load.",
  "With the adhesive's shear strength, you also get the load at which it yields. A value you leave out is asked for, never filled in."];
/** What the conversation offers beside a joint that nothing has been said of yet, as one opened from the example. */
export const JOINT_BEGIN = "Every answer is worked by our solver on this joint, and a change you ask for is made on it.";
export const JOINT_ASKS = "What is the largest shear stress in the adhesive?";
/** What a question of the result is told while no joint is stated. */
export const NO_JOINT: JointSaid = { kind: "help", heading: "No joint is stated yet", lines: STATE_IT };

/** Whether the bond's largest shear stress is at one of its two ends, at the load the answer is given at. */
export function peaksAtEnd(worked: JointWorked): boolean {
  const { report } = worked, state = report.adhesives[0] && stateOf(report.adhesives[0], figuresAt(report, ""));
  return !!state && state.stations.length > 0 && [0, report.length].some((end) => Math.abs(state.peak_shear.x - end) < 1e-6 * report.length);
}
