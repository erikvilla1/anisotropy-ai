/**
 * How far a result on the coupon and plate page can be trusted, asked in the chat ("how far can I trust these values?", "has the mesh
 * converged?"), in the shape the part page's mesh study gives it (ADR-0189 amendment 2; ADR-0099 amendment 6): each value the run's own
 * study followed over its meshes, with its series, whether it settled and the error estimated left, and beside the mesh what the model
 * itself leaves out (a theory limit, what a second solver found). Nothing here computes a number of the result: every number is the
 * package's, and a verdict only compares the study's own estimate with its own mark.
 */
import type { BendStudy, Fields, HoleStudy, PlateStudy } from "./studio-api";
import { checkShownOf, firstMeshOf, offBy, shareWords, thickShellLine, verificationOf } from "./studio-copy";

/** One value followed over a study's meshes: the part page's `PartStudied` shape (ADR-0189 amendment 2). `left` is the error estimated
 * left in the last, a fraction; null where the study gives none of this value's own. */
export type StudiedValue = { name: string; where: string | null; unit: string; values: number[]; settled: boolean; singular: boolean;
  left: number | null; small?: boolean; says: string };
/** What the model itself leaves out beside the mesh: the part page's `PartModelLimit` shape. `share` is the quantity the limit is judged
 * by (a shell's transverse shear energy over its bending energy, a deflection over the thickness). */
export type ModelLimit = { kind: "theory limit" | "second solver"; says: string; share?: number; difference?: number };
/** The result's own mesh line and its verdict, as the plan's check reads it (`readQa` in plan-qa.ts). */
export type MeshLine = { verdict: "pass" | "warning" | "stop"; line: string };
/** The trust answer's facts: the meshes the study solved, the values it followed, the model's limits, and the mark a value is settled
 * under; `mesh` is the result's own line on its mesh where no study followed a value (a preview, a coupon's convergence study). */
export type Trust = { meshes: number; numbers: StudiedValue[]; model: ModelLimit[]; mark: number | null; mesh: MeshLine | null; preview: boolean;
  /** the model's own limit in a few words, said after the mesh's in the heading where the model has one: it can outweigh the mesh */
  doubt: string | null;
  /** how well shell theory itself holds on a plate thin for a shell, in the heading's words ("about 1 %"); null where it is not known */
  theory: string | null };

/** Below this share of its bending energy in the shear through its thickness, a laminate's shell answer is within about one percent of the
 * three-dimensional one (ADR-0099 amendment 16); from there to the limit a thick laminate is told from, within a few percent. */
export const CLOSE_TO_SOLID = 0.005;
/** How well shell theory holds on a pressed plate whose laminate is thin for a shell. Null on a thick one, which has its own line; on one
 * with a hole or bent over noses, where the stress that matters is local; and where the result does not say how thick it is for a shell. */
function theoryHolds(fields: Fields): string | null {
  const s = fields.summary, thickness = s.shell_thickness;
  if (!s.plate_study || !thickness || thickness.thick || s.hole_edge || fields.mesh.node_sets.Hole) return null;
  return thickness.shear_share < CLOSE_TO_SOLID ? "about 1 %" : "a few percent";
}

const TRUST = new RegExp([
  String.raw`\bhow\s+(?:far|much|well)\s+(?:can|could|should|do|may|would)\s+(?:i|we|you|one)\s+(?:trust|rely\s+on|believe)`,
  String.raw`\b(?:can|could|should|do|may)\s+(?:i|we|you)\s+(?:trust|rely\s+on|believe)\b`,
  String.raw`\btrust(?:worthy|ed|ing)?\b`,
  String.raw`\b(?:be|is|are)\s+relied\s+(?:up)?on\b`,
  String.raw`\bhow\s+(?:accurate|reliable|exact|precise|sure|certain|confident)\b`,
  // the confidence a value deserves, asked in any words ("how much confidence does each number deserve?", "a word on the confidence
  // in each"): the same question (ADR-0099 amendment 8)
  String.raw`\bconfidence\b`,
  // how close the model's answer sits to the true one, or whether results are good enough: the same question (ADR-0099
  // amendment 9)
  String.raw`\bhow\s+(?:close|near)\b[^.?;]{0,80}?\b(?:true|exact|real|actual|three[- ]dimensional|3-?d)\b`,
  String.raw`\b(?:results?|values?|numbers?|answers?|solutions?|model|theory|analysis|approach|method)\b[^.?;]{0,60}?\b(?:good|accurate|reliable|close)\s+enough\b`,
  // whether the values could be far from the truth (ADR-0099 amendment 11)
  String.raw`\b(?:could|might|may|would|will)\s+(?:be|come\s+out)\s+(?:(?:badly|far|way)\s+(?:off|out|wrong)|very\s+wrong)\b`,
  // whether the model or its elements suit the part ("is shell theory adequate here?"; ADR-0099 amendment 15)
  String.raw`\b(?:shells?|plates?|membranes?|solids?|2-?d|3-?d|finite[- ]elements?)\s+(?:elements?|theory|models?|solutions?|analys[ie]s|assumptions?)\b[^.?;]{0,40}?\b(?:adequate|appropriate|suitable|valid|justified|sufficient|acceptable)\b`,
  String.raw`\b(?:be|is|are)\s+believed\b|\bhow\s+(?:large|big|small|great)\b[^.?;]{0,30}?\berrors?\b`,
  String.raw`\b(?:adequacy|validity|suitability)\s+of\s+(?:the\s+|a\s+|using\s+)*(?:shells?|plates?|finite[- ]elements?|2-?d|3-?d)\b`,
  String.raw`\b(?:accuracy|uncertaint(?:y|ies)|error\s+(?:bars?|left|bounds?|estimates?|margin))\b`,
  String.raw`\b(?:mesh[- ]?(?:independen\w*|converge\w*|convergence|study|sensitivit\w*))\b`,
  String.raw`\b(?:converged?|convergence)\b`,
  String.raw`\b(?:has|have|is|are|did)\s+(?:it|they|the\s+(?:mesh|answers?|results?|values?|numbers?))\s+(?:settled|converged)\b`,
].join("|"), "i");

/** A question of the mesh alone, which the shell theory is no part of the answer to. */
const OF_THE_MESH = /\b(?:mesh\w*|converge\w*|settled?|elements?\s+(?:fine|small)\b)/i;

/** Whether a message asks how far the result can be trusted: its accuracy, its mesh's convergence, the error left. */
export const asksTrust = (text: string): boolean => TRUST.test(OF_THE_RESULT.test(text) ? text : text.replace(AMOUNT_OF_IT, " "));
/** An amount of uncertainty or confidence that the part is asked to bear, "does it hold at twice the load with 1.5x uncertainty?": no question of the result. */
const NUMBER = String.raw`(?:\d+(?:[.,]\d+)?\s*(?:%|per\s?cent\b|times\b|[x×])?|half|twice|double|triple|(?:two|three|four|five|ten)\s+times|(?:an?|one|two|three)\s+(?:third|quarter|fifth|tenth)s?|(?:a\s+)?factor\s+(?:of\s+)?(?:two|three|\d+(?:\.\d+)?))`;
const AMOUNT_OF_IT = new RegExp(String.raw`(?<![\w.])${NUMBER}\s+(?:of\s+)?(?:\w+\s+){0,2}?(?:uncertaint(?:y|ies)|confidence)\b|\b(?:uncertaint(?:y|ies)|confidence)\s+(?:\w+\s+){0,2}?${NUMBER}(?![\w.])`, "gi");
const OF_THE_RESULT = /\b(?:results?|values?|numbers?|answers?|solutions?|models?|mesh\w*|analysis|calculations?|predictions?|margins?|deflections?|stress(?:es)?|strains?|accura\w*|trust\w*|rel(?:y|ied)|how|what|(?:is|are)\s+(?:the|its|their|there|any)\s+(?:\w+\s+)?(?:uncertaint\w+|confidence))\b/i;

/** A value's sentence, as the part page's `number_words` says it: its series, and settled with the error left, not settling as at a
 * singular point, or not settled. */
function says(name: string, where: string | null, unit: string, values: number[], settled: boolean, singular: string | null, left: number | null,
  mark: number, print: (value: number) => string): string {
  const read = `${values.map(print).join(", ")}${unit ? ` ${unit}` : ""}`;
  const named = `${name}${where ? ` at ${where}` : ""}`;
  const pct = (fraction: number) => `${print(100 * fraction)} %`;
  if (settled) {
    return left !== null ? `The ${named} read ${read} and has settled: the error left in the last is estimated at ${pct(left)}, under the ${pct(mark)} taken as settled.`
      : `The ${named} read ${read} and has settled with the rest of the study.`;
  }
  if (singular) return `The ${named} read ${read} and is not settling: it keeps ${singular}, where the model's stress has no finite value, so the mesh decides it, not the part.`;
  if (left !== null) return `The ${named} read ${read} and has not settled: the error left in the last is estimated at ${pct(left)}, past the ${pct(mark)} taken as settled.`;
  return `The ${named} read ${read} and has not settled: the meshes do not move one way with shrinking steps, so the error left cannot be estimated.`;
}

/** A study's settled flag for one of its values: the study's own where both settled, else that value's own estimate under the mark. */
const own = (all: boolean, left: number | null | undefined, mark: number): boolean => all || (left !== null && left !== undefined && left < mark);

function plateNumbers(study: PlateStudy, fields: Fields, print: (value: number) => string): StudiedValue[] {
  const lab = fields.labels, peak = study.on === "peak";
  const name = peak ? "largest stress along the fibres" : "first-ply failure R";
  const where = study.where ? `x = ${print(study.where[0])}, y = ${print(study.where[1])} ${lab.length ?? ""}`.trim() : null;
  const answer = study.series.map((m) => m.factor), deflection = study.series.map((m) => m.deflection);
  const answerSettled = own(study.settled, study.left_each?.answer, study.mark);
  const deflectionSettled = own(study.settled, study.left_each?.deflection, study.mark);
  // where the answer keeps moving at a corner of the supports, the plate model's stress there has no finite value (ADR-0108 amendment 8)
  const corner = !answerSettled && study.corner ? `${peak ? "rising" : "falling"} at a corner of the supports` : null;
  const unit = peak ? lab.stress ?? "" : "";
  return [
    { name, where, unit, values: answer, settled: answerSettled, singular: corner !== null, left: study.left_each?.answer ?? null,
      says: says(name, where, unit, answer, answerSettled, corner, study.left_each?.answer ?? null, study.mark, print) },
    { name: "largest deflection", where: null, unit: lab.length ?? "", values: deflection, settled: deflectionSettled, singular: false,
      left: study.left_each?.deflection ?? null,
      says: says("largest deflection", null, lab.length ?? "", deflection, deflectionSettled, null, study.left_each?.deflection ?? null, study.mark, print) },
  ];
}

function bendNumbers(study: BendStudy, fields: Fields, print: (value: number) => string): StudiedValue[] {
  const lab = fields.labels, peak = study.on === "peak";
  const name = peak ? "largest stress along the fibres under the loading nose" : "first-ply failure R";
  const bend = study.bend === "force" ? "force on the loading nose" : "deflection under the loading nose";
  const unit = peak ? lab.stress ?? "" : "", bendUnit = study.bend === "force" ? lab.force ?? "" : lab.length ?? "";
  // the bending study estimates the larger of its two errors, not each one's: each value is said settled, or not, with the study
  const one = (named: string, values: number[], u: string): StudiedValue => {
    const read = `${values.map(print).join(", ")}${u ? ` ${u}` : ""}`;
    const larger = study.left !== null ? ` the larger error left of the two the study follows is estimated at ${print(100 * study.left)} %,` : "";
    return { name: named, where: null, unit: u, values, settled: study.settled, singular: false, left: null,
      says: study.settled ? `The ${named} read ${read} and has settled:${larger} under the ${print(100 * study.mark)} % taken as settled.`
        : larger ? `The ${named} read ${read} and has not settled with the rest of the study:${larger} past the ${print(100 * study.mark)} % taken as settled.`
          : `The ${named} read ${read} and has not settled: the meshes do not move one way with shrinking steps, so the error left cannot be estimated.` };
  };
  return [one(name, study.series.map((m) => m.factor), unit), one(bend, study.series.map((m) => m.bend_value), bendUnit)];
}

function holeNumbers(study: HoleStudy, fields: Fields, print: (value: number) => string): StudiedValue[] {
  const peak = study.on === "peak";
  const name = peak ? "peak stress at the hole" : "first-ply failure R";
  const unit = peak ? fields.labels.stress ?? "" : "";
  const values = study.series.map((m) => m.factor);
  return [{ name, where: null, unit, values, settled: study.settled, singular: false, left: study.left,
    says: says(name, null, unit, values, study.settled, null, study.left, study.mark, print) }];
}

/** What the model leaves out beside the mesh, from the facts the result holds: a laminate thick for a shell (ADR-0053 amendment 5), a
 * linear solve past where it holds (ADR-0142), and what the second solver found, in the words the results card says them. */
function limitsOf(fields: Fields, result: string | null, print: (value: number) => string): ModelLimit[] {
  const s = fields.summary, out: ModelLimit[] = [];
  const thick = thickShellLine(s.shell_thickness);
  if (thick && s.shell_thickness) out.push({ kind: "theory limit", says: thick, share: s.shell_thickness.shear_share });
  const d = s.deflection;
  if (d?.past_linear && !s.followed) {
    out.push({ kind: "theory limit", share: d.ratio,
      says: `The largest deflection is ${print(d.ratio)} times the thickness, past about half the thickness where a linear solve holds: the `
        + "stretch of the plate's middle carries part of the load, and a linear solve overstates the deflection. Solving it with nonlinear "
        + "geometry says by how much." });
  }
  const holds = theoryHolds(fields);
  if (holds && s.shell_thickness) {
    out.push({ kind: "theory limit", share: s.shell_thickness.shear_share,
      says: `Thin for a shell: the shear through the laminate's thickness stores ${shareWords(s.shell_thickness.shear_share)} as much energy as its `
        + `bending, so shell theory gives the deflection and the largest ply stresses within ${holds} of a solid model, away from edges, corners `
        + "and concentrated loads. This says nothing of the material constants or the supports it was given." });
  }
  const check = verificationOf(result, s.calculix ?? null, true, firstMeshOf(s));
  if (check) {
    const shown = checkShownOf(check, thick);
    out.push({ kind: "second solver", says: shown.differences ? `${shown.line} ${shown.differences}` : `${shown.line.replace(/[.\s]*$/, "")}.` });
  }
  return out;
}

/** The facts of how far the result on the page can be trusted. `result` is the run's result line (the second solver's counts), null for
 * a preview, an imported model or a past run that has none; `preview` the page's first solve, which no study refines. `meshLine` is the
 * result's own mesh line where no run study followed a value (the plan's QA line, `readQa`), null otherwise. */
export function trustOf(fields: Fields, result: string | null, preview: boolean, meshLine: MeshLine | null, print: (value: number) => string): Trust {
  const s = fields.summary;
  const study = s.plate_study ?? s.bend_study ?? s.hole_study ?? null;
  const numbers = preview || !study ? [] : s.plate_study ? plateNumbers(s.plate_study, fields, print)
    : s.bend_study ? bendNumbers(s.bend_study, fields, print) : holeNumbers(s.hole_study!, fields, print);
  const doubts = [s.shell_thickness?.thick ? `the laminate is thick for a shell, so its ply stresses can be off by ${offBy(s.shell_thickness.shear_share)}` : null,
    s.deflection?.past_linear && !s.followed ? "it deflects past where a linear solve holds" : null].filter((d): d is string => d !== null);
  return { meshes: study && !preview ? study.meshes : 1, numbers, model: limitsOf(fields, preview ? null : result, print),
    mark: study && !preview ? study.mark : null, mesh: numbers.length ? null : meshLine, preview,
    doubt: doubts.length ? doubts.join(", and ") : null, theory: preview || doubts.length ? null : theoryHolds(fields) };
}

/** The answer as the chat says it: how many of the values followed settled, and the model's own limit where it has one, as the heading,
 * opening with Yes or No where `question` asks one; each value's sentence, the model's limits, what the study does not follow, and the
 * rule it is judged by under it. */
/** What a question of trust is told with no result on the page. */
export const NO_RESULT_TRUST = { title: "No result to judge yet", line: "How far a result can be trusted is said from its run: the run refines its mesh until its answer settles and says what the model leaves out. Run the analysis, then ask again." };

const YES_NO = /^\s*(?:(?:and|so|ok|okay|but)[,.]?\s+)?(?:can|could|should|may|is|are|has|have|did|does|do|was|were|will|would)\b/i;

export function trustAnswer(trust: Trust, print: (value: number) => string, question = ""): { title: string; lines: string[] } {
  const limits = trust.model.map((m) => `${m.kind === "second solver" ? "Second solver" : "Model"}: ${m.says}`);
  // the model's own limit can outweigh the mesh's: said first under the heading, which stays short (criterion 8)
  const beyond = trust.doubt ? [`But the model itself limits it: ${trust.doubt}.`] : [];
  const asked = YES_NO.test(question);
  if (trust.preview) {
    return { title: "Not known from a preview", lines: ["A preview is solved on one mesh, so how far that mesh is from its limit is not known. Run the analysis: the run studies its mesh and says what has settled.", ...limits] };
  }
  if (!trust.numbers.length) { // no run study followed a value: the result's own mesh line, as the plan's check says it (`readQa`)
    const mesh = trust.mesh ?? { verdict: "warning" as const, line: "Mesh study: not run for this result" };
    const none = /\bnot (?:run|studied)\b/.test(mesh.line);
    const title = none ? (asked ? "Not known: no mesh study of this result." : "No mesh study of this result.")
      : mesh.verdict === "pass" ? `${asked ? "Yes: the" : "The"} mesh study settled what it follows.`
        : `${asked ? "No: the" : "The"} mesh study has not settled everything.`;
    return { title, lines: [...beyond, `${mesh.line.replace(/[.\s]*$/, "")}.`, ...limits] };
  }
  const weighed = trust.numbers.filter((n) => !n.small), held = weighed.filter((n) => n.settled).length;
  const over = ` over ${trust.meshes} meshes`;
  // a question of yes or no opens with Yes or No (criterion 1), of the mesh; with the model's own limit it is "Yes for the mesh". The
  // meshes are named where the heading stays within 60 characters, and in the lines anyway
  const all = held === weighed.length;
  const lead = !asked ? "" : all ? (trust.doubt ? "Yes for the mesh: " : "Yes: ") : "No: ";
  const body = weighed.length === 1 ? `the one value followed has ${held ? "" : "not "}settled`
    : all ? "every value followed has settled" : held === 0 ? `none of the ${weighed.length} values followed has settled`
      : `${held} of the ${weighed.length} values followed ${held === 1 ? "has" : "have"} settled`;
  const short = lead ? `${lead}${body}` : `${body.charAt(0).toUpperCase()}${body.slice(1)}`;
  // on a plate thin for a shell the theory's own error is known too, and said with the mesh's unless the mesh alone is asked about
  // (ADR-0099 amendment 16)
  const both = all && trust.theory && !OF_THE_MESH.test(question);
  const title = both ? `${asked ? "Yes: shell" : "Shell"} theory holds to ${trust.theory}; the mesh settled.`
    : `${short}${short.length + over.length < 60 ? over : ""}.`;
  const names = trust.numbers.map((n) => `the ${n.name}`);
  const followed = names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
  return { title, lines: [
    ...beyond, ...trust.numbers.map((n) => n.says), ...limits,
    `Every other value on the page is read on the same mesh, the last of the ${trust.meshes} the study solved, which follows ${followed} only: a value read elsewhere carries no estimate of its own.`,
    ...(trust.mark !== null ? [`Each value is judged by the one settle rule: settled when the meshes move one way and the error estimated left is under ${print(100 * trust.mark)} %.`] : []),
  ] };
}
