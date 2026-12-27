import type { BendStudy, ExtremeSet, Fields, FirstPlyFailure, HoleMesh, HoleRing, HoleStudy, OutsideEarlier, PlateStudy, PlyExtreme, PlyPeak, TestMethod } from "./studio-api";
import { summaryAnswer, summaryAsked } from "./result-summary";
import { fieldsChecked } from "./ways-of-failing";

/** The answer a coupon's result gives (ADR-0085), as the package wrote it: per criterion, whether a ply fails at the applied loading, the
 * loading at first-ply failure, which ply, by which mode and where, read in the gauge section when the coupon has one. The page computes
 * nothing (ADR-0051): every number here is the package's, picked and labelled. Null for a job solved before the package wrote it. */

export const CRITERION_NAMES: Record<string, string> = { max_stress: "Maximum stress", max_strain: "Maximum strain", tsai_hill: "Tsai-Hill", tsai_wu: "Tsai-Wu" };
export const BASIS_WORDS: Record<"gauge" | "whole", string> = { gauge: "the gauge section", whole: "the whole model" };
/** Where an earlier failure outside the basis is, first word capitalised, and whether its value grows with a finer mesh (ADR-0108). */
export function outsideWhere(o: OutsideEarlier, basisWords: string): { where: string; singular: boolean } {
  if (o.touches_grip) return { where: "At a grip edge", singular: true };
  if (o.near_tab) return { where: "Beside a tab line", singular: true };
  return { where: `Outside ${basisWords}`, singular: false };
}
/** A plate's first failure at a held edge or region, in one sentence, the words the package's explanation and report use
 * (fea/src/anisotropy_fea/explain.py held_sentence, ADR-0108 amendments 5 and 6). Where a held edge meets a free one on a plate loaded in its
 * plane (`at_held_corner`) the stress has no single value, so the number is the mesh's; elsewhere at a held edge or region it is finite but
 * read half an element in from where the support sets it, so it changes as the mesh is refined. Never "grows without limit" there. */
export const HELD_CORNER_WORDS = "where a held edge meets a free one: the stress there has no single value and keeps changing with the mesh, so this number depends on the mesh and the real support decides";
export const HELD_EDGE_WORDS = "the stress changes as the mesh is refined: solve again with a smaller element size before relying on it";
export const heldSentence = (atCorner: boolean): string =>
  atCorner ? `The first failure is ${HELD_CORNER_WORDS}.` : `The first failure is at a held edge, where ${HELD_EDGE_WORDS}.`;
/** The sentence for a first failure as the package marked it, null where it touches nothing the supports hold. */
export const heldOf = (f: Pick<FirstPlyFailure, "touches_held" | "at_held_corner"> | undefined): string | null =>
  f?.touches_held ? heldSentence(Boolean(f.at_held_corner)) : null;
/** The engine's governing modes in short words, as the explanation says them (fea/src/anisotropy_fea/explain.py MODE_WORDS). */
export const MODE_SHORT: Record<string, string> = {
  "longitudinal tension": "tension along the fibres", "longitudinal compression": "compression along the fibres",
  "transverse tension": "tension across the fibres", "transverse compression": "compression across the fibres", "in-plane shear": "in-plane shear",
  interactive: "the combined stresses", none: "no stress",
};
export const modeWords = (mode: string) => MODE_SHORT[mode] ?? mode;

export type AnswerRow = {
  criterion: string; name: string; fails: boolean; factor: number; index: number; ply: number; angle: number; face: string | null; tied: number[];
  mode: string; element: number; label: string; xy: number[]; place: string; applied: number | null; reaction: number | null; earliest: boolean;
  /** With nonlinear geometry (ADR-0142), for a ply that reaches its limit before the applied loading: the share of that loading where it
   * does, and the two load levels it lies between. Null otherwise. */
  fraction: number | null; between: [number, number] | null;
  /** On a plate held by its supports, this criterion's own first failure at a held edge or region in one sentence (`heldOf`), null
   * otherwise: a failure card of any criterion says it, the governing one or not (ADR-0108 amendment 6). */
  held: string | null;
  /** This criterion's stress at first-ply failure as the coupon's test quantities give it (ADR-0072, ADR-0085 amendment 3): its R times the
   * applied stress over the standard's area, in the stress unit, with the net-section stress of an open hole. Null where the coupon has no
   * test quantities, they are read on another basis than the answer or for another R, or the result has nonlinear geometry. */
  stress: AnswerStress | null;
};
export type AnswerStress = { value: number; net: number | null; unit: string; area: string };
export type Answer = {
  /** The width of a straight coupon in mm, which a load per width is worked over; the page sets it from the mesh (ADR-0099 amendment 20). */
  widthMm?: number;
  basis: "gauge" | "whole"; basisWords: string; rows: AnswerRow[]; earliest: AnswerRow;
  /** The earlier failure outside the basis, with its failure index as the whole model's table holds it (`summary.fpf`), which a result with
   * nonlinear geometry is worded by; null where that table has none. */
  outside: (OutsideEarlier & { name: string; index: number | null }) | null;
  /** A plate's answer in an element at a held edge or region (the package's `touches_held` and `at_held_corner`): its sentence (`heldSentence`),
   * never a grip's. Null for any other answer. */
  held: string | null;
  control: string; appliedUnit: string; forceUnit: string; reactionSet: string; everyLoad: boolean;
  /** The loading as it is applied, beside the loading at first-ply failure: the applied quantity and the reaction with it, as the package
   * wrote them. Null where several loads are scaled together, since no one number is "the applied load" then. */
  appliedNow: { applied: number; reaction: number } | null;
  /** The plate was solved with nonlinear geometry (ADR-0142): the answer does not scale with the load, so R is one over the failure index
   * at the applied loading and no multiple of it, and a load at failure is given only for a ply that reached its limit on the way. */
  followed: boolean;
  /** What the verdict is said of: "plate" for a plate's result (`coupon.kind`), "coupon" for any other. */
  noun: "coupon" | "plate";
  /** A quick solve of an open-hole coupon whose laminate's peak beside the hole is past what its rows are measured for (ADR-0030
   * amendment 12): the peak and the largest measured; null otherwise, and on a run, whose study of the hole's rows decides. */
  holePeak: { peak: number; measured_to: number } | null;
  /** A run's study of the hole's rows (ADR-0030 amendment 13); null otherwise. */
  holeStudy: HoleStudy | null;
  /** A run's study of a bending coupon's mesh (ADR-0030 amendment 16); null otherwise. */
  bendStudy: BendStudy | null;
  /** A run's study of a plate's mesh (ADR-0030 amendment 17); null otherwise. */
  plateStudy: PlateStudy | null;
  /** Whether the answer is not known from this mesh (`holeNotKnown`, `bendNotKnown`), or on a plate from this model (`plateNotKnown`). */
  notKnown: boolean;
  /** What the result checked of the ways a part can fail, and that no other was (ADR-0099 amendment 23): said with every verdict and margin. */
  checked: string;
};

/** The test quantities' stress at first-ply failure for one criterion, where they were read for the same R as the answer's row. */
function stressOf(criterion: string, factor: number, tm: TestMethod | null): AnswerStress | null {
  const t = tm?.fpf[criterion];
  if (!tm || !t || Math.abs(t.factor - factor) > 1e-9 * Math.abs(factor)) return null;
  return { value: t.stress, net: t.net_stress ?? null, unit: tm.units.stress, area: tm.reduction?.area ?? "gross area" };
}

/** `studied`: the run refined the plate's mesh (ADR-0030 amendment 17), so a held edge's "solve again with a smaller element size" is not
 * said; the study's own line says how the answer settled, or why it is not known. */
function rowOf(criterion: string, f: FirstPlyFailure, earliest: string, tm: TestMethod | null, studied = false): AnswerRow | null {
  if (f.fails === undefined || f.at_failure === undefined) return null;
  return {
    criterion, name: CRITERION_NAMES[criterion] ?? criterion, fails: f.fails, factor: f.factor, index: f.index, ply: f.ply, angle: f.angle,
    face: f.face ?? null, tied: f.tied_plies.filter((p) => p !== f.ply), mode: f.mode, element: f.element, label: f.label, xy: f.xy, place: f.place,
    applied: f.at_failure ? f.at_failure.applied : null, reaction: f.at_failure ? f.at_failure.reaction : null, earliest: criterion === earliest,
    fraction: f.at_failure?.fraction ?? null, between: f.at_failure?.between ?? null, held: studied ? null : heldOf(f), stress: stressOf(criterion, f.factor, tm),
  };
}

export function answerOf(fields: Fields): Answer | null {
  const s = fields.summary;
  const verdict = s.verdict;
  if (!verdict) return null;
  const table = verdict.basis === "gauge" ? s.fpf_gauge ?? {} : s.fpf;
  // the test quantities' stresses at failure, where they are read on the answer's own basis and the result scales with its load
  const tm = s.test_method && !s.followed && s.test_method.fpf_basis === BASIS_WORDS[verdict.basis] ? s.test_method : null;
  const rows = Object.entries(table).map(([c, f]) => rowOf(c, f, verdict.earliest, tm, Boolean(s.plate_study))).filter((r): r is AnswerRow => r !== null)
    .sort((a, b) => a.factor - b.factor);
  const earliest = rows.find((r) => r.earliest);
  if (!earliest) return null;
  const first = Object.values(table)[0]?.at_failure;
  const outside = verdict.outside_earlier ? { ...verdict.outside_earlier, name: CRITERION_NAMES[verdict.outside_earlier.criterion] ?? verdict.outside_earlier.criterion,
    index: s.fpf[verdict.outside_earlier.criterion]?.index ?? null } : null;
  return {
    basis: verdict.basis, basisWords: BASIS_WORDS[verdict.basis], rows, earliest, outside, control: s.applied.control,
    held: earliest.held,
    appliedUnit: first?.unit ?? s.applied.unit, forceUnit: first?.reaction_unit ?? fields.labels.force ?? "", reactionSet: s.reaction.set,
    everyLoad: Boolean(first?.every_load),
    appliedNow: first?.every_load && !s.followed ? null : { applied: s.applied.value, reaction: s.reaction.value },
    followed: Boolean(s.followed), noun: fields.coupon?.kind === "plate" ? "plate" : "coupon",
    holePeak: !s.hole_study && s.hole_peak?.beyond ? { peak: s.hole_peak.peak, measured_to: s.hole_peak.measured_to } : null,
    holeStudy: s.hole_study ?? null, bendStudy: s.bend_study ?? null, plateStudy: s.plate_study ?? null,
    notKnown: holeNotKnown(s) || bendNotKnown(s) || plateNotKnown(s),
    checked: fieldsChecked(fields, BASIS_WORDS[verdict.basis]),
  };
}

/** The verdict a coupon's answer leads with: "Not known yet" where no ply fails at the applied loading but the mesh round its hole is not
 * measured for its laminate's peak there (ADR-0030 amendment 12), since the factor can then read high; a ply that fails still fails. */
export type Verdict = "Holds" | "Fails" | "Not known yet";
export const verdictOf = (fails: boolean, notKnown: boolean): Verdict => (notKnown ? "Not known yet" : fails ? "Fails" : "Holds");

/** Whether the answer beside an open-hole coupon's hole is not known from its mesh, as `fields.hole_not_known` says it. With the run's
 * study of the hole's rows (ADR-0030 amendment 13): when it did not settle, except where a ply fails and every step of the series lowered
 * the factor, since a finer mesh fails it all the same, and where the rows settled but a wider ring moved the answer (amendment 15) every
 * step and the wider ring lowered it. Without one (a quick solve): when no ply fails and the laminate's peak beside the hole is past the
 * largest its rows are measured for (amendment 12). */
export function holeNotKnown(s: Pick<Fields["summary"], "verdict" | "hole_study" | "hole_peak">): boolean {
  const fails = Boolean(s.verdict?.fails), study = s.hole_study;
  if (study) {
    if (study.settled) return false;
    const f = study.series.map((m) => m.factor);
    let falling = f.length > 1 && f.every((v, i) => i === 0 || v < f[i - 1]);
    const ring = study.ring; // the rows settled but a wider ring moved the answer, or could not be solved within the limit (amendment 15)
    if (ring && ring.checks && ring.held === false) falling = falling && (ring.moved ?? 0) < 0;
    else if (ring && ring.checks && ring.held === null) falling = false;
    return !(fails && falling);
  }
  return !fails && Boolean(s.hole_peak?.beyond);
}

/** What a run's study of the hole's rows says, in one plain line: how many meshes were tried and that the answer settled to within the
 * estimate, or that it did not settle within the element limit and so whether the coupon holds is not known (or, where a ply fails
 * and each finer mesh lowered the factor, that it fails all the same). Numbers are the package's, printed by `print`. */
export function holeStudyWords(study: HoleStudy, notKnown: boolean, print: (value: number) => string): string {
  const meshes = `${study.meshes} meshes, from ${study.first.nodes} to ${study.rows.nodes} nodes round it`;
  const ring = holeRingWords(study.ring, print);
  const what = study.on === "peak" ? "the peak stress at the hole" : "the answer";
  if (!study.settled && study.ring && study.ring.held !== true && study.ring.checks) { // the rows settled, a wider ring did not let them (amendment 15)
    return `The mesh round the hole was refined until ${what} settled (${meshes}), but ${ring}, so `
      + (study.on === "peak" ? "it is not known from this mesh." : notKnown ? "whether the coupon holds is not known from this mesh." : "it fails all the same.");
  }
  if (study.on === "peak") { // no criterion: the study settled the peak stress at the hole (ADR-0030 amendment 14), a stress, not a strength
    return study.settled ? `The mesh round the hole was refined until the peak stress at the hole settled: ${meshes}, within an estimated ${print(100 * (study.left ?? 0))} %${ring ? `; ${ring}` : ""}.`
      : `The mesh round the hole was refined to the finest the element limit allows (${meshes}) and the peak stress at the hole did not settle, so it is not known from this mesh.`;
  }
  if (study.settled) return `The mesh round the hole was refined until the answer settled: ${meshes}, within an estimated ${print(100 * (study.left ?? 0))} %${ring ? `; ${ring}` : ""}.`;
  return `The mesh round the hole was refined to the finest the element limit allows (${meshes}) and the answer did not settle, `
    + (notKnown ? "so whether the coupon holds is not known from this mesh." : "but a ply fails and each finer mesh lowered R, so it fails all the same.");
}
/** How the refined ring round an open-hole coupon's hole was checked (ADR-0030 amendment 15), as a clause: widened and held, held as
 * built, moved past the mark, or not checked within the element limit. Null where the run made no check of it (a result solved before). */
export function holeRingWords(ring: HoleRing | undefined, print: (value: number) => string): string | null {
  if (!ring || !ring.checks) return null;
  const moved = ring.moved === null ? "" : print(100 * Math.abs(ring.moved));
  if (ring.held === null) return `a refined ring round it of ${print(ring.checked ?? 0)} radii, to check the one of ${print(ring.used)}, would pass the element limit`;
  const widened = ring.built !== ring.used ? `its refined ring widened from ${print(ring.built)} to ${print(ring.used)} hole radii` : null;
  if (ring.checked === null) return `${widened ? `${widened}, ` : ""}the refined ring round it reaches the plate's sides, so no wider ring could check it`;
  if (!ring.held) return `a refined ring round it of ${print(ring.checked)} radii, not ${print(ring.used)}, still moved it ${moved} %`;
  return widened ? `${widened}, since a wider ring moved it, and one of ${print(ring.checked)} radii moved it ${moved} %`
    : `a refined ring round it of ${print(ring.checked)} radii, not ${print(ring.used)}, moved it ${moved} %`;
}

/** Whether a bending coupon's answer is not known from its mesh, as `fields.bend_not_known` says it (ADR-0030 amendment 16): its run's
 * study of the mesh did not settle, except where a ply fails and every step of the series lowered the factor, since a finer mesh fails it
 * all the same. False without such a study (a quick solve). */
export function bendNotKnown(s: Pick<Fields["summary"], "verdict" | "bend_study">): boolean {
  const study = s.bend_study;
  if (!study || study.settled) return false;
  const f = study.series.map((m) => m.factor);
  return !(Boolean(s.verdict?.fails) && f.length > 1 && f.every((v, i) => i === 0 || v < f[i - 1]));
}

/** What a run's study of a bending coupon's mesh says, in one plain line, as `holeStudyWords` says it of a hole's rows: how many meshes
 * were tried and that the answer and the deflection under the nose (or, under a set travel, the force the nose carries) settled to within
 * the estimate, or that they did not within the element limit and so whether the coupon holds is not known (or, where a ply fails and each
 * finer mesh lowered the factor, that it fails all the same). Numbers are the package's, printed by `print`. */
export function bendStudyWords(study: BendStudy, notKnown: boolean, print: (value: number) => string): string {
  const meshes = `${study.meshes} meshes, from ${study.first.elements} to ${study.mesh.elements} elements`;
  const bend = study.bend === "force" ? "the force on the loading nose" : "the deflection under the loading nose";
  if (study.on === "peak") { // no criterion: the study settled the largest sigma_1 on the nose's line, a stress, not a strength
    return study.settled ? `The mesh was refined until the largest stress along the fibres under the loading nose and ${bend} settled: ${meshes}, within an estimated ${print(100 * (study.left ?? 0))} %.`
      : `The mesh was refined to the finest the element limit allows (${meshes}) and the largest stress along the fibres under the loading nose and ${bend} did not both settle, so it is not known from this mesh.`;
  }
  if (study.settled) return `The mesh was refined until the answer and ${bend} settled: ${meshes}, within an estimated ${print(100 * (study.left ?? 0))} %.`;
  return `The mesh was refined to the finest the element limit allows (${meshes}) and the answer and ${bend} did not both settle, `
    + (notKnown ? "so whether the coupon holds is not known from this mesh." : "but a ply fails and each finer mesh lowered R, so it fails all the same.");
}

/** Whether a plate's answer is not known, as `fields.plate_not_known` says it (ADR-0030 amendment 17): its run's study of the mesh did not
 * settle it. Where it grows at a corner of the supports it is not known from this model, failing or not, since the plate model's stress
 * there has no finite value (ADR-0108 amendment 8); elsewhere as a bending coupon's (`bendNotKnown`). False without such a study. */
export function plateNotKnown(s: Pick<Fields["summary"], "verdict" | "plate_study">): boolean {
  const study = s.plate_study;
  if (!study || study.settled) return false;
  if (study.corner) return true;
  const f = study.series.map((m) => m.factor);
  return !(Boolean(s.verdict?.fails) && f.length > 1 && f.every((v, i) => i === 0 || v < f[i - 1]));
}

/** What a run's study of a plate's mesh says, in one plain line, as `bendStudyWords` says it of a strip's: how many meshes were tried and
 * that the answer (with no criterion, the largest stress along the fibres) and the plate's largest deflection settled to within the
 * estimate; that the deflection settled but the answer keeps moving at a corner of the supports, so it is not known from this model; or
 * that they did not settle within the element limit and so whether the plate holds is not known (or, where a ply fails and each finer mesh
 * lowered the factor, that it fails all the same). Numbers are the package's, printed by `print`. */
export function plateStudyWords(study: PlateStudy, notKnown: boolean, print: (value: number) => string): string {
  const meshes = `${study.meshes} meshes, from ${study.first.elements} to ${study.mesh.elements} elements`;
  const peak = study.on === "peak";
  const what = peak ? "the largest stress along the fibres" : "the answer";
  if (study.settled) return `The mesh was refined until ${what} and the plate's largest deflection settled: ${meshes}, within an estimated ${print(100 * (study.left ?? 0))} %.`;
  if (study.corner) {
    return `The mesh was refined to the finest the element limit allows (${meshes}): the plate's largest deflection settled, but ${what} keeps `
      + `${peak ? "rising" : "falling"} at a corner of the supports, where a plate model's stress has no finite value, so ${peak ? "it" : "whether the plate holds"} `
      + "is not known from this model: the real support at that corner decides it.";
  }
  if (peak) return `The mesh was refined to the finest the element limit allows (${meshes}) and ${what} and the plate's largest deflection did not both settle, so it is not known from this mesh.`;
  return `The mesh was refined to the finest the element limit allows (${meshes}) and the answer and the plate's largest deflection did not both settle, `
    + (notKnown ? "so whether the plate holds is not known from this mesh." : "but a ply fails and each finer mesh lowered R, so it fails all the same.");
}

/** An open-hole coupon's peak stress at its hole (ADR-0030 amendments 14 and 18): the package's value, read at the hole's edge, its unit,
 * and whether that stress is not known from this mesh. Where no criterion gives an answer it is the answer, with the run's study of the
 * hole's rows in one line (`holeStudyWords`; null on a quick solve, which has none). Beside a verdict (amendment 18) the verdict leads and
 * carries the study's words, so `line` is null and `beside` says the mesh it was read on: the one the answer settled on, or one that did
 * not settle (null on a quick solve). Null where the result has no such stress. */
export type HoleEdgeStat = { value: string; unit: string; line: string | null; notKnown: boolean; beside?: string | null };
export function holeEdgeStat(fields: Fields, print: (value: number) => string): HoleEdgeStat | null {
  const s = fields.summary, edge = s.hole_edge;
  if (!edge) return null;
  const study = s.hole_study ?? null, notKnown = Boolean(study && !study.settled);
  if (s.verdict) return { value: print(edge.value), unit: fields.labels.stress ?? "", line: null, notKnown,
    beside: study ? (notKnown ? "on a mesh round the hole that did not settle" : "on the mesh its answer settled on") : null };
  return { value: print(edge.value), unit: fields.labels.stress ?? "", line: study ? holeStudyWords(study, notKnown, print) : null, notKnown };
}

/** Why a coupon's answer is not known yet, in one sentence: its laminate's peak beside the hole is past the largest its hole mesh is
 * measured for. The numbers are the package's, printed by `print`. */
export const holePeakWords = (peak: { peak: number; measured_to: number }, print: (value: number) => string): string =>
  `Beside the hole this laminate's stress peaks at ${print(peak.peak)} times the far stress, past the ${print(peak.measured_to)} the mesh round the hole is measured for: a peak this sharp is read low, so R can read high.`;

/** The first-ply stat of the chat's Results card: the answer the page and the list of past analyses lead with (ADR-0085), read where the
 * package read it, and the earlier failure outside it in one short line. Null for a result without the package's answer. */
export type AnswerStat = { checked: string; fails: boolean; verdict: Verdict; factor: string; facts: string; outside: string | null;
  /** Why the verdict is not known yet (`holePeakWords`, or `holeStudyWords` where the hole's rows did not settle), null otherwise. */
  notKnown: string | null;
  /** A run's study of the hole's rows in one line (`holeStudyWords`) where it is no reason the verdict is not known, null otherwise; the
   * series under Details. */
  hole: string | null; holeSeries: (HoleMesh & { factor: number })[];
  /** A run's study of a bending coupon's mesh in one line (`bendStudyWords`) where it is no reason the verdict is not known, null
   * otherwise; the series under Details (ADR-0030 amendment 16). */
  bend: string | null; bendSeries: BendStudy["series"];
  /** A run's study of a plate's mesh in one line (`plateStudyWords`) where it is no reason the verdict is not known, null otherwise; the
   * series under Details (ADR-0030 amendment 17). */
  plate: string | null; plateSeries: PlateStudy["series"];
  /** The answer's sentence at a plate's held edge or region (`Answer.held`), null otherwise. */
  held: string | null;
  /** The number beside the verdict: "R = 1.033", or with nonlinear geometry "failure index 0.2143", since R is no multiple of the load then. */
  measure: string; followed: boolean };

/** A share of the load in percent, as the page prints it: "78.4 %". */
export const percentOf = (fraction: number): string => `${Number((100 * fraction).toPrecision(3))} %`;

export function answerStat(fields: Fields, print: (value: number) => string): AnswerStat | null {
  const a = answerOf(fields);
  if (!a) return null;
  const e = a.earliest, o = a.outside;
  const at = o ? outsideWhere(o, a.basisWords) : null;
  return {
    checked: a.checked, fails: e.fails, verdict: verdictOf(e.fails, a.notKnown), factor: print(e.factor),
    notKnown: !a.notKnown ? null : a.holeStudy ? holeStudyWords(a.holeStudy, true, print) : a.bendStudy ? bendStudyWords(a.bendStudy, true, print)
      : a.plateStudy ? plateStudyWords(a.plateStudy, true, print) : a.holePeak ? holePeakWords(a.holePeak, print) : null,
    hole: a.holeStudy && !a.notKnown ? holeStudyWords(a.holeStudy, false, print) : null, holeSeries: a.holeStudy?.series ?? [],
    bend: a.bendStudy && !a.notKnown ? bendStudyWords(a.bendStudy, false, print) : null, bendSeries: a.bendStudy?.series ?? [],
    plate: a.plateStudy && !a.notKnown ? plateStudyWords(a.plateStudy, false, print) : null, plateSeries: a.plateStudy?.series ?? [],
    facts: `${e.name}, ply ${e.ply} · ${e.angle}°, ${a.basisWords}${a.followed ? ", nonlinear geometry" : ""}`,
    measure: a.followed ? `failure index ${print(e.index)}` : `R = ${print(e.factor)}`, followed: a.followed, held: a.held,
    outside: o && at ? `${at.where} ${a.followed && o.index !== null ? `failure index ${print(o.index)}` : `R = ${print(o.factor)}`}${at.singular ? ", reported apart: stress there grows with a finer mesh." : ", reported apart."}` : null,
  };
}

/** The line of what the result checked, under an answer a model worded from it that speaks of failing, holding or a margin; null under any
 * other, and for a result with no verdict. */
const OF_FAILING = /\b(?:fail\w*|holds?|safe\w*|strong|margins?|break\w*|crack\w*|buckl\w*|delaminat\w*|peel\w*|surviv\w*|strength\s+ratio)\b/i;
export const checkedBeside = (fields: Fields, words: readonly string[]): string | null => (words.some((said) => OF_FAILING.test(said)) ? answerOf(fields)?.checked ?? null : null);

/** A plan's answer step answered from the run's own result when its answer in words does not come (ADR-0144 amendment 16): a question of
 * the whole result (the reaction, a displacement, the modulus, `summaryAsked`) by the page's own reading of it, as the chat gives it, a
 * bending coupon's deflection by its reading at the loading nose, with its sign and place; the verdict beside its number for any other
 * question of a result that has one, as before; else no answer. The verdict never answers a question of a displacement or a force. Every
 * number is the result's, printed as the page prints it. */
export function plannedAnswer(question: string, fields: Fields, print: (value: number) => string): { state: "done" | "failed"; heading: string; more: string[]; note: string | null } {
  const asked = summaryAsked(question);
  if (asked) {
    const said = summaryAnswer(fields, asked, print);
    if (!said.found) return { state: "failed", heading: said.title, more: said.lines, note: null };
    const note = "Read from the run's stored result.";
    if (asked !== "displacement") return { state: "done", heading: said.title, more: said.lines, note };
    const unit = fields.labels.length ?? "";
    const d = fields.summary.max_displacement;
    const axis = d.axis ?? "xyz"[d.components.reduce((at, v, i, all) => (Math.abs(v) > Math.abs(all[at]) ? i : at), 0)];
    const signed = d.components["xyz".indexOf(axis)];
    const where = `at node ${d.label.split(".").pop()} (${d.xy.map(print).join(", ")}) ${unit}, along ${axis}: ${print(signed)} ${unit}`.replace(/\s+,/g, ",");
    const bend = fields.summary.flexure;
    if (bend) {
      return { state: "done", heading: `Deflection ${bend.place}: ${print(bend.deflection)} ${unit}`.trim(),
        more: [`At (${print(bend.x)}, ${print(bend.y)}) ${unit}, out of the plane (z); negative is down.`,
          `${said.title.replace(":", "")}, ${where}.`, ...said.lines.slice(1)], note };
    }
    return { state: "done", heading: said.title, more: [`${where[0].toUpperCase()}${where.slice(1)}.`, ...said.lines.slice(1)], note };
  }
  const stat = answerStat(fields, print);
  if (stat) return { state: "done", heading: statHeading(stat), more: [stat.checked], note: stat.facts };
  return { state: "failed", heading: "No answer to read in this result", more: [], note: null };
}

/** The plan card's one line for a result whose question got no worded answer: the verdict and the number beside it, the failure index at
 * the applied loading for a plate solved with nonlinear geometry (ADR-0142), never R as if it were a multiple of that plate's load. */
export const statHeading = (stat: Pick<AnswerStat, "verdict" | "measure">): string => `${stat.verdict}, ${stat.measure}`;

/** A failure card's table of criteria under "Details": the heading of its number column, each row's number, and the note that says what
 * the number is. A linear answer gives the factor R on the load. A plate solved with nonlinear geometry (ADR-0142) gives the failure
 * index at the applied loading: its answer does not scale, so a factor on the load is not shown. */
export function criterionMeasure(a: Pick<Answer, "followed">, print: (value: number) => string): { head: string; of: (row: Pick<AnswerRow, "factor" | "index">) => string; note: string } {
  if (a.followed) return { head: "Failure index", of: (row) => print(row.index),
    note: "The failure index is at the applied loading, 1 or more fails; with nonlinear geometry the answer does not scale with the load, so no load factor is given." };
  return { head: "R", of: (row) => print(row.factor), note: "R is the load factor at first-ply failure, the onset of damage." };
}

/** The largest ply stresses on the answer's basis, one row per component and sign, in the order an engineer reads them; a sign never reached
 * is left out. Each row names its ply, as the package found it over every ply. */
export type ExtremeRow = { key: string; words: string; extreme: NonNullable<PlyExtreme> };
const EXTREME_ROWS: [keyof ExtremeSet, "tension" | "compression" | "largest", string][] = [
  ["S11", "tension", "σ₁ tension along the fibres"], ["S11", "compression", "σ₁ compression along the fibres"],
  ["S22", "tension", "σ₂ tension across the fibres"], ["S22", "compression", "σ₂ compression across the fibres"],
  ["S12", "largest", "τ₁₂ in-plane shear, largest"],
];

export function extremeRows(set: ExtremeSet): ExtremeRow[] {
  const out: ExtremeRow[] = [];
  for (const [name, pick, words] of EXTREME_ROWS) {
    const extreme = (set[name] as Record<string, PlyExtreme>)[pick];
    if (extreme) out.push({ key: `${name}-${pick}`, words, extreme });
  }
  return out;
}

/** Where a ply's peak sits, as the peaks table says it after its element: at a grip edge, or on a plate held by its supports beside a held
 * corner or at a held edge, as the package marked it (ADR-0066; ADR-0108 amendment 6); nothing elsewhere. */
export function peakWhere(peak: PlyPeak["S11"]): string {
  return peak.touches_grip ? ", grip edge" : peak.at_held_corner ? ", held corner" : peak.touches_held ? ", held edge" : "";
}

/** The peaks table's line on why its values are not compared, by the most singular place a peak sits; null where none sits at one. */
export function peaksNote(peaks: PlyPeak[]): string | null {
  if (peaks.some((p) => p.S11.touches_grip)) return "At a grip's free edge the stress is singular: it grows as the mesh is refined, so these values are not compared.";
  if (peaks.some((p) => p.S11.at_held_corner)) return "Where a held edge meets a free one the stress has no single value: it keeps changing with the mesh, so these values are not compared.";
  if (peaks.some((p) => p.S11.touches_held)) return "At a held edge the stress changes as the mesh is refined, so these values are not compared.";
  return null;
}
