/** What a load worked out from the message stands on, "3 rows, 12 kN on each: 3 × 12 kN = 36 kN", kept with the joint for as long as that load is the joint's (ADR-0236
 * amendment 12, ADR-0184 amendment 53). Nobody typed the whole load, so every card that gives a result from it has to say it: the card of the message itself, and every later
 * one, whether a size was changed since, a comparison was refused or a button was pressed. `fromMessage` alone writes the words. */

/** The working of one stated load: `of` is which load of the joint it is, "load", "shear" or the row of a load stated on its bolts, "rows.2". */
type Working = { of: string; worked: string };
/** `load`: the joint's loads these stand on, as text. Once they are others, changed by hand on the page, nothing kept here is said of them. */
export type LoadStands = { load: string; said: Working[] };

type Row = Record<string, unknown>;
const isRow = (value: unknown): value is Row => typeof value === "object" && value !== null && !Array.isArray(value);
const isNumber = (value: unknown): value is number => typeof value === "number";

/** The loads a bolted or a bonded joint's table states, by which load each is. */
function loadsOf(table: object): Record<string, number> {
  const { applied, rows } = table as { applied?: unknown; rows?: unknown }, on = isRow(applied) ? applied : {}, out: Record<string, number> = {};
  for (const [of, keys] of [["load", ["force", "load"]], ["shear", ["shear_force", "shear"]]] as const) for (const key of keys) if (isNumber(on[key])) out[of] = on[key];
  if (Array.isArray(rows)) rows.forEach((row, k) => { if (isRow(row) && isNumber(row.bolt_load)) out[`rows.${k + 1}`] = row.bolt_load; });
  return out;
}
/** In an order of its own: a joint read back from where it was kept may hold its values in another. */
const loadKey = (table: object): string => JSON.stringify(Object.entries(loadsOf(table)).sort(([a], [b]) => (a < b ? -1 : 1)));

/** Which load a stated path is, or null where it is no load. */
function loadAt(path: unknown): string | null {
  const text = String(path);
  if (/^applied\.(?:force|load)$/.test(text)) return "load";
  if (/^applied\.(?:shear|shear_force)$/.test(text)) return "shear";
  return /^(rows\.\w+)\.bolt_load$/.exec(text)?.[1] ?? null;
}

const once = <T>(list: readonly T[]): T[] => [...new Set(list)];
/** The workings in what was read of a message. */
const workingsIn = (lines: readonly string[]): string[] => once(lines.flatMap((line) => /Worked out from your message: (.+)$/.exec(line)?.[1].split("; ") ?? []));

type Step = { tool: string; line: string; change?: unknown };
/** What the loads of `after` stand on, once a plan's steps made it of `before`: a load stated anew stands on its own working or on none, one left alone on what it did. */
export function standsAfter(held: LoadStands | null, before: object, steps: readonly Step[], after: object): LoadStands | null {
  const changes = steps.filter((s) => s.tool === "describe").map((s) => (isRow(s.change) ? s.change : {})), loads = loadsOf(after);
  const stated = changes.flatMap((c) => (Array.isArray(c.stated) ? c.stated.filter(isRow) : [])).flatMap((e) => { const of = loadAt(e.path); return of === null ? [] : [{ of, worked: e.worked }]; });
  const anew = changes.some((c) => c.whole === true), again = (of: string) => stated.some((e) => e.of === of || e.of === "rows.all" && of.startsWith("rows."));
  let said = anew ? [] : standsOf(held, before).filter((w) => !again(w.of));
  said.push(...stated.flatMap(({ of, worked }) => (typeof worked === "string" && worked ? [{ of, worked }] : [])));
  const designs = steps.filter((s) => s.tool === "design");
  // a load the design is for, taken as the joint's: its working is in the design's own line
  if (designs.length && !stated.length && (anew || loadKey(after) !== loadKey(before))) said = workingsIn(designs.map((s) => s.line)).map((worked) => ({ of: "load", worked }));
  said = said.filter((w) => (w.of === "rows.all" ? Object.keys(loads).some((of) => of.startsWith("rows.")) : w.of in loads));
  return said.length ? { load: loadKey(after), said } : null;
}
/** What is kept, where it is of the loads the joint has. */
const standsOf = (held: LoadStands | null, table: object): Working[] => (held && held.load === loadKey(table) ? held.said : []);

/** How many of each part the joint of a card has, where that is known: what a load was worked out by may be another number by now. */
export type Parts = { row?: number | null; bolt?: number | null; strap?: number | null };

/** What a card says of the numbers worked out of a message, `read` being the lines of its own steps and `held` what the joint's load stands on from an earlier one: one line, each
 * working once, and under it, where the joint has another number of parts now than a working counts, that the load did not change with them. Empty where nothing was worked out. */
export function fromMessage(read: readonly string[], held: LoadStands | null = null, table: object = {}, parts: Parts = {}): string[] {
  const all = once([...workingsIn(read), ...standsOf(held, table).map((w) => w.worked)]);
  if (!all.length) return [];
  const moved = all.flatMap((worked) => {
    const [, count, part] = /^(\d+) (row|bolt|strap)s?, .+ on each/.exec(worked) ?? [], now = part ? parts[part as keyof Parts] : null;
    return isNumber(now) && now !== Number(count) ? [`That load was worked out for ${many(Number(count), part)}. The joint now has ${many(now, part)}, and the load has not changed with that.`] : [];
  });
  return [`From your message: ${all.join("; ")}.`, ...once(moved)];
}
const many = (n: number, part: string): string => (part === "strap" && n < 2 ? "one bond" : `${n} ${part}${n === 1 ? "" : "s"}`);

/** What a conversation kept of it, or null. */
export function keptStands(values: unknown): LoadStands | null {
  const held = isRow(values) ? values.stands : null;
  if (!isRow(held) || typeof held.load !== "string" || !Array.isArray(held.said)) return null;
  const said = held.said.filter((w): w is Working => isRow(w) && typeof w.of === "string" && typeof w.worked === "string");
  return said.length ? { load: held.load, said } : null;
}

/** What an answer was worked with that nobody but the engineer can check: `load` is the stated load with what it is on, "12 kN on the whole joint, all 4 bolts together", `width`
 * whether the lead stands on one, `strengths` each strength used. `every`: no one load is stated, or the answer goes through several, so this is what each of them is on. Written
 * from the values the solver was given and never from the message, so it is there however the message was worded. */
export type Checks = { load?: string; every?: string; width?: boolean; strengths?: readonly string[] };

/** The one line right under an answer's lead that asks the engineer to look at them: load, width, strengths, with one request for all (ADR-0236 amendment 12). Null where there is none. */
export function checkYours({ load, every, width, strengths = [] }: Checks): string | null {
  const names = [...(load ? ["this load"] : []), ...(width ? ["this width"] : []), ...(strengths.length ? ["these strengths"] : [])], said = [...(load ? [load] : []), ...strengths];
  const all = names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
  return [...(every ? [`Every load here is on ${every}.`] : []), ...(names.length ? [`Check that ${all} ${names.length > 1 || strengths.length ? "are" : "is"} yours${said.length ? `: ${said.join("; ")}` : ""}.`] : [])].join(" ") || null;
}
