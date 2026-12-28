/** Every value each of several bonded joints was worked with (ADR-0184 amendment 49), by name: those that differ, a column for each joint, and those that are
 * the same in all of them. Written from the joints the solver was given and never from the message, so a second joint worked with a value of the first shows it,
 * however the message was worded. Every number is the engineer's or the engine's. */
import { cap } from "./compare-view";
import type { JointTable } from "./joint";
import { NOT_NAMED, valueRows } from "./joint-card";
import { caseName, type CasesTable, type JointCase } from "./joint-cases";

export type EachJoint = { name: string; joint: JointTable };
const SIDES = { load_in: "the part the load comes in through", load_out: "the part the load leaves through" } as const;
export const EACH_HEAD = "Values each joint was worked with", SAME_HEAD = "The same in every joint", ONE_HEAD = "Values used";
const plain = (name: string | null | undefined): string => (name ?? "").trim();
const alike = (all: string[]): boolean => new Set(all.map((one) => one.toLowerCase())).size <= 1;

/** The joints under one name for each part, so that a value of it stands on one row, and what each joint calls the part where that is not one name. */
function underOneName(joints: JointTable[]): { joints: JointTable[]; named: { is: string; values: string[] }[] } {
  const named: { is: string; values: string[] }[] = [], kinds = alike(joints.map((j) => `${j.middle ?? ""}/${j.doubler ? 1 : 0}`));
  const called = (read: (j: JointTable) => string | null | undefined, place: string, twin: (j: JointTable) => boolean, has: (j: JointTable) => boolean = () => true): string | null => {
    const names = joints.map((j) => plain(read(j))), values = joints.map((j, k) => names[k] || (has(j) ? NOT_NAMED : "–"));
    if (alike(names) && !names[0] && !kinds) named.push({ is: `${cap(place)}: material`, values });
    if (alike(names) && !joints.some(twin)) return names[0] || (kinds ? null : place);
    if (alike(names) && names[0]) return `${names[0]}, ${place}`; // two parts of one name are told apart
    named.push({ is: cap(place), values });
    return place;
  };
  const side = { load_in: null, load_out: null } as Record<keyof typeof SIDES, string | null>;
  for (const which of ["load_in", "load_out"] as const)
    side[which] = called((j) => j.adherends[which].name, SIDES[which], (j) => plain(j.adherends.load_in.name) !== "" && alike([plain(j.adherends.load_in.name), plain(j.adherends.load_out.name)]));
  const most = Math.max(...joints.map((j) => j.adhesives.length));
  const glue = Array.from({ length: most }, (_, k) => called((j) => j.adhesives[k]?.name, most > 1 ? `adhesive ${k + 1}` : "the adhesive",
    (j) => j.adhesives.some((a, n) => n !== k && plain(a.name) !== "" && alike([plain(a.name), plain(j.adhesives[k]?.name)])), (j) => !!j.adhesives[k]));
  return { named, joints: joints.map((j) => ({ ...j, adherends: { load_in: { ...j.adherends.load_in, name: side.load_in ?? undefined }, load_out: { ...j.adherends.load_out, name: side.load_out ?? undefined } },
    adhesives: j.adhesives.map((a, k) => ({ ...a, name: glue[k] ?? undefined })) })) as JointTable[] };
}

/** The tables of them: one list where a single joint was worked. Up to three stand side by side, more of them a row each. */
export function eachJointTables(each: EachJoint[]): CasesTable[] {
  if (!each.length) return [];
  if (each.length === 1) return [{ caption: `The values ${each[0].name} was worked with.`, head: [ONE_HEAD, "Value"], rows: valueRows(each[0].joint).map((r) => [r.is, r.value]) }];
  const { joints, named } = underOneName(each.map((one) => one.joint)), rows = new Map<string, string[]>(named.map((row) => [row.is, row.values]));
  joints.forEach((joint, k) => valueRows(joint).forEach(({ is, value }) => {
    if (!rows.has(is)) rows.set(is, each.map(() => "–"));
    rows.get(is)![k] = value;
  }));
  const all = [...rows].map(([is, values]) => ({ is, values })), differ = all.filter((r) => new Set(r.values).size > 1), same = all.filter((r) => new Set(r.values).size === 1);
  const names = each.map((one) => one.name);
  const caption = "The values each joint was worked with, where they differ. A dash is a value the joint does not have.";
  return [
    ...(!differ.length ? [] : [each.length <= 3 ? { caption, head: [EACH_HEAD, ...names], rows: differ.map((r) => [r.is, ...r.values]) }
      : { caption, head: [EACH_HEAD, ...differ.map((r) => r.is)], rows: names.map((name, k) => [name, ...differ.map((r) => r.values[k])]) }]),
    ...(!same.length ? [] : [{ caption: "The values that are the same in every joint.", head: [SAME_HEAD, "Value"], rows: same.map((r) => [r.is, r.values[0]]) }]),
  ];
}

/** Of joints set side by side: those that were worked. */
export const eachCase = (cases: JointCase[]): EachJoint[] => cases.flatMap((c) => (c.joint && !c.refused ? [{ name: caseName(c), joint: c.joint }] : []));

/** Of a bond chosen among several materials: the best of each, as the design's step keeps them; none in one kept from before. */
export function eachOption(change: unknown): EachJoint[] {
  const each = (change as { found?: { each?: { name?: unknown; joint?: JointTable }[] } } | null)?.found?.each;
  return Array.isArray(each) ? each.flatMap((one) => (one?.joint?.adherends && Array.isArray(one.joint.steps) && Array.isArray(one.joint.adhesives) ? [{ name: cap(String(one.name || "As described")), joint: one.joint }] : [])) : [];
}
