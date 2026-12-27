/** A stepped patch's sweep as the conversation shows it (ADR-0136 amendment 11): the answer in words, the graph over the values worked and a
 * row for each that matters. Every number, the pick and the place the length stops mattering are the engine's (ADR-0001). Pure, so
 * `tests/repair-compare.test.ts` holds it. */
import { pickFactorLine, type FactorSaid } from "./repair-safety";
import { cap, runsWords, withUnit, type CompareView } from "./compare-view";
import { sweepFactor, sweepHeading, sweepTable, type RepairSweepAnswer, type SweepRow } from "./repair-chat";
import { shown, unitText } from "./repair";
import { CATEGORICAL } from "./studio-colors";

const NAMES = { step_length: "step length", bondline: "bondline thickness", cover_overlap: "cover overlap", patch_overlap: "patch overlap", steps: "number of steps" } as const;
/** Rows shown under the graph before the table folds: a range is worked at up to 25. */
const ROWS = 8;
/** What the page offers after an answer. */
export const STEPS_ASK = "How long should each step be?";

export function repairCompareView(a: RepairSweepAnswer, assumed = false, factor?: FactorSaid): CompareView & { all: boolean } {
  const name = NAMES[a.quantity.name], steps = a.quantity.name === "steps", unit = steps ? "" : unitText(a.quantity.unit);
  const force = unitText(a.units.force), stress = unitText(a.units.stress);
  const worked = a.rows.filter((r) => r.refused === null);
  const limits = worked.length > 0 && worked.every((r) => typeof r.elastic_limit_load === "number");
  const measure = limits ? { what: "elastic limit load", is: force, better: "high" as const, of: (r: SweepRow) => r.elastic_limit_load! }
    : worked.length > 0 && worked.every((r) => r.peak_shear) ? { what: "largest shear stress", is: stress, better: "low" as const, of: (r: SweepRow) => r.peak_shear!.value } : null;
  const first = worked[0], last = worked[worked.length - 1], at = (r: SweepRow) => withUnit(shown(r.value, 6), unit);
  const flat = limits && a.flat_from ? { from: a.flat_from.value, every_row: a.flat_from.every_row } : null;
  const runs = !measure ? null : worked.length < 2 ? `Only one ${name} could be worked: the ${measure.what} is ${withUnit(shown(measure.of(first)), measure.is)} at ${at(first)}`
    : runsWords(name, unit, measure.what, worked.map((r) => ({ value: r.value, is: measure.of(r) })), measure.is, measure.better, flat);
  const lead = a.target !== null || !runs ? sweepHeading(a) : runs;
  const from = flat && worked.find((r) => r.value === flat.from);
  const its = measure && from && from !== last ? `It is ${withUnit(shown(measure.of(from)), measure.is)} at ${at(from)} and ${withUnit(shown(measure.of(last)), measure.is)} at ${at(last)}.` : null;
  const flatLine = (line: string) => a.flat_from !== null && / stays within /.test(line);
  const answered = a.target === null && runs ? a.answer.filter((line) => !flatLine(line)) : a.answer;
  const second = (a.target === null ? its : null) ?? answered[0] ?? null;
  const factored = pickFactorLine(factor, a.target !== null ? `${shown(a.target)} ${force}` : null, sweepFactor(a)), gives = worked.some((r) => typeof r.elastic_limit_load === "number");
  const told = factor !== undefined || sweepFactor(a) !== null;
  const rest = [...(told ? [factored] : []), ...answered.filter((line) => line !== second), ...(a.check?.words ?? []),
    ...a.words.slice(1).filter((line) => !a.answer.includes(line)), ...a.cautions, ...(gives && !told ? [factored] : [])];
  const asked = a.sweep as { start?: number | null; values?: number[] | null };
  if (!steps && a.target === null && (asked.start ?? null) === null && !asked.values?.length)
    rest.push(`You named no values, so these run from a fifth of yours to twice it. Name others and they are worked the same way.`);
  if (assumed) rest.push("You named no quantity, so the step length is compared. Name the number of steps, the bondline or the overlap to compare another.");
  // the rows an answer turns on: the ends, the repair as it stands, the pick, and where a larger value stops mattering
  const few = a.rows.length <= ROWS, key = (r: SweepRow) => few || r === a.rows[0] || r === a.rows[a.rows.length - 1] || r.current || r === from || (a.pick !== null && r === a.rows[a.pick]);
  const full = sweepTable(a), marked = a.rows.filter((r) => key(r) && r.refused === null);
  const table = { caption: `The repair worked at each ${name}.`, head: full.head.map((h) => h.replace(/ \((.+)\)$/, ", $1")),
    rows: full.rows.filter((_, k) => key(a.rows[k])).map((r) => ({ own: r.current,
      cells: [`${r.cells[0]}${r.current ? ", yours" : r.pick ? ", the pick" : ""}`, ...(r.refused !== null ? full.head.slice(1).map(() => "-") : r.cells.slice(1).map((c) => (c === "–" ? "-" : c)))] })) };
  // a load of none is no column of dashes
  const kept = table.head.map((_, k) => k === 0 || table.rows.some((r) => r.cells[k] !== "-"));
  table.head = table.head.filter((_, k) => kept[k]);
  table.rows = table.rows.map((r) => ({ ...r, cells: r.cells.filter((_, k) => kept[k]) }));
  const load = a.target ?? a.load;
  const graph: CompareView["graph"] = !measure || worked.length < 2 ? null : {
    title: `${cap(measure.what)} against the ${name}`, note: limits || a.load === null ? measure.is : `${measure.is}, at ${shown(a.load)} ${force}`, unit: measure.is, across: unit ? `${unit} of ${name}` : name,
    series: [{ name: cap(measure.what), color: CATEGORICAL[0], points: worked.map((r) => ({ x: r.value, y: measure.of(r) })) }],
    bounds: marked.map((r) => ({ x: r.value, label: shown(r.value, 6) })), marks: marked.map((r) => ({ x: r.value, y: measure.of(r), text: shown(measure.of(r)), under: true })),
    limit: limits && load !== null ? { value: Math.abs(load), label: `${a.target !== null ? sweepFactor(a) !== null ? "the load asked for times the factor" : "the load asked for" : "your load"}, ${shown(Math.abs(load))} ${force}` } : null,
    alt: `The ${measure.what} in ${measure.is} against the ${name}, from ${at(first)} to ${at(last)}`,
  };
  return { lead, second, rest, method: "Hand calculation · shear lag · each value worked on its own · peel not included", graph, table, all: few };
}
