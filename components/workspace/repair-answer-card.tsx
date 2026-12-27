"use client";

/** A stepped repair's answer in its conversation (ADR-0136 amendment 10): the words, the repair cut through its middle, the shear along its
 * bond, and the values and the working folded under them. Drawn from what was kept with the answer, so it stays as it was given. */

import { NO_FACTOR, type FactorSaid } from "@/lib/repair-safety";
import type { RepairHeld } from "@/lib/repair-chat";
import type { ReactNode } from "react";
import { CATEGORICAL } from "@/lib/studio-colors";
import { shown, statedGroups, unitText, valueAt, type RepairDescription, type RepairReport, type RepairViews, type SliceReport } from "@/lib/repair";
import { sliceWords } from "@/lib/repair";
import { fromSlice, proseUnder, repairAssumptions, repairCardWords, repairFigures, repairMethod, repairWorkingTable, sliceLines, type RepairCardAnswer, type RepairFigure, type RepairWorked, type SliceLines } from "@/lib/repair-card";
import type { PlanAnswer } from "@/lib/plan-kinds";
import { repairSolvedFor } from "@/lib/repair-other-case";
import { keepUnits } from "@/lib/number-format";
import { AnswerCard } from "./answer-card";
import { useRunFactor } from "./repair-run-factor";
import { CardFigure, CardPlot, useWidth, type PlotSeries } from "./card-plot";

const LAMINATE = "#6b7480", PATCH = "#a7aeb8", COVER = "#c9ced6", RESIN = "#8a7a5c", GLUE = "#d9a03f";
const FILL: Record<string, string> = { parent: LAMINATE, patch: PATCH, cover: COVER, resin: RESIN, adhesive: GLUE };
const angleText = (angle: number) => `${String(angle).replace("-", "\u2212")}\u00b0`;

/** The repair cut through its middle along the load, both sides of it: every ply and the adhesive between them as the engine's rectangles,
 * the thickness drawn larger than it is and said to be. */
export function RepairSection({ report, load }: { report: RepairReport; load?: number }) {
  const [box, W] = useWidth();
  const length = unitText(report.units.length), sizes = report.sizes, H = 184, top = 34, tall = 74;
  const edge = Math.max(...report.regions.filter((g) => g.kind !== "parent").map((g) => g.r1)), reach = edge * 1.22;
  const zLow = Math.min(...report.regions.map((g) => g.z0)), zHigh = Math.max(...report.regions.map((g) => g.z1));
  const side = load ? 44 : 8, half = (W - 2 * side) / 2, X = (r: number) => W / 2 + (r / reach) * half, Y = (z: number) => top + ((zHigh - z) / (zHigh - zLow)) * tall;
  const stretch = (tall / (zHigh - zLow)) / (half / reach), pull = (load ?? 0) >= 0;
  const parts = report.regions.filter((g) => g.r0 < reach).flatMap((g) => {
    const end = Math.min(g.r1, reach);
    return g.r0 === 0 ? [{ g, from: -end, to: end }] : [{ g, from: -end, to: -g.r0 }, { g, from: g.r0, to: end }];
  });
  const steps = [...new Set(report.kind === "external" ? report.regions.filter((g) => g.kind === "patch").map((g) => g.r1) : sizes.cut_radii)].sort((a, b) => a - b);
  const plies = report.patch_layup.length, laminate = report.regions.filter((g) => g.kind === "parent").length;
  const middle = Y((zLow + (report.kind === "external" ? sizes.thickness : zHigh)) / 2);
  const arrow = (x: number, way: 1 | -1) => <path d={`M${x} ${middle}h${way * 24}m${way * -7} -4l${way * 7} 4l${way * -7} 4`} className="ac-arrow" />;
  const name = report.kind === "external" ? "patch on top" : "patch";
  return (
    <div className="ac-plot" ref={box}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" data-testid="repair-section"
        aria-label={`The repair cut through its middle, along the load: a ${laminate}-ply laminate and a ${plies}-ply patch, ${shown(2 * edge)} ${length} across; the thickness is drawn about ${shown(stretch, 2)} times larger than the length`}>
        {parts.map(({ g, from, to }, k) => {
          const thin = g.kind === "adhesive", y = Y(g.z1), h = Math.max(Y(g.z0) - y, thin ? 2 : 0.8), x = X(from), w = Math.max(X(to) - x, thin ? 2 : 0.8);
          return <rect key={k} x={x} y={y} width={w} height={h} fill={FILL[g.kind]} stroke={thin ? "none" : "#141414"} strokeWidth={0.6} data-kind={g.kind}>
            <title>{`${g.name}: ${shown(g.z1 - g.z0, 3)} ${length} thick`}</title></rect>;
        })}
        {/* each ply's angle where its rectangle holds the figure: the patch's in the middle, the laminate's at its right end */}
        {parts.filter(({ g, from, to }) => g.kind !== "adhesive" && g.angle !== null && Y(g.z0) - Y(g.z1) >= 9.4 && X(to) - X(from) > 30 && to > 0).map(({ g, to }, k) => (
          <text key={k} x={g.kind === "parent" ? X(to) - 5 : X(0)} y={(Y(g.z0) + Y(g.z1)) / 2 + 3.4} textAnchor={g.kind === "parent" ? "end" : "middle"} style={{ fontSize: 9.5, fill: g.kind === "parent" ? "#f2f2f2" : "#141414" }}>{angleText(g.angle as number)}</text>
        ))}
        {load ? <>{arrow(pull ? X(-reach) - 8 : X(-reach) - 34, pull ? -1 : 1)}{arrow(pull ? X(reach) + 8 : X(reach) + 34, pull ? 1 : -1)}
          <text x={X(reach) + 22} y={middle + 19} textAnchor="middle">{shown(Math.abs(load))}</text><text x={X(-reach) - 22} y={middle + 19} textAnchor="middle">{shown(Math.abs(load))}</text></> : null}
        <text x={X(-reach)} y={top - 13} className="ac-strong">{name}, {plies} {plies === 1 ? "ply" : "plies"}{W > 380 ? `, ${shown(sizes.patch_thickness, 3)} ${length}` : ""}</text>
        <text x={X(reach)} y={top - 13} textAnchor="end" style={{ fill: GLUE }}>adhesive</text>
        <text x={X(-reach)} y={top + tall + 17} className="ac-strong">laminate, {laminate} {laminate === 1 ? "ply" : "plies"}, {shown(sizes.thickness, 3)} {length}</text>
        {steps.map((r) => <path key={r} d={`M${X(r).toFixed(1)} ${H - 45}v8M${X(-r).toFixed(1)} ${H - 45}v8`} className="ac-size" />)}
        <path d={`M${X(-steps[steps.length - 1]).toFixed(1)} ${H - 41}H${X(steps[steps.length - 1]).toFixed(1)}`} className="ac-size" />
        <text x={W / 2} y={H - 21} textAnchor="middle" className="ac-strong">{steps.length} {steps.length === 1 ? "step" : "steps"}, {shown(2 * steps[steps.length - 1])} {length} across</text>
        <text x={W / 2} y={H - 4} textAnchor="middle">thickness drawn {shown(stretch, 2)} times larger</text>
      </svg>
    </div>
  );
}

const boundsOf = (views: RepairViews) => [...views.boundaries].sort((a, b) => a.r - b.r).map((b) => ({ x: b.r, label: shown(b.r, 3) }));
const along = (r: readonly number[], v: readonly number[]) => r.map((x, i) => ({ x, y: v[i] })).sort((a, b) => a.x - b.x);

/** The adhesive's stresses along the bond, from the repair's middle to its edge: by hand, and the solved slice's shear and peel where the
 * answer is read from it. One curve alone has its ends and its largest marked, and stands under the adhesive's strength. */
export function RepairBond({ worked, slice, hand = true, testId = "repair-card-bond", tall, only, ...link }: { worked: Pick<RepairWorked, "report" | "views" | "repair">; slice: SliceLines | null; hand?: boolean; testId?: string; tall?: number;
  /** one stress of the two, as the model beside it shows */ only?: "shear" | "peel" } & Pick<Parameters<typeof CardPlot>[0], "cursor" | "onCursor" | "onPick">) {
  const { report, views, repair } = worked, stress = unitText(report.units.stress), length = unitText(report.units.length);
  const lap = views.lap, series: PlotSeries[] = [];
  const all = slice?.lines.flatMap((l) => l.shear) ?? lap?.shear ?? [], down = all.length > 0 && all.every((v) => v <= 1e-9);
  const up = (v: number) => (down ? -v : v);
  if (lap && hand && only !== "peel") series.push({ name: "Shear by hand", color: slice ? "#e6e6e6" : CATEGORICAL[0], ...(slice ? { dash: "5 4" } : {}), points: along(lap.r, lap.shear.map(up)) });
  if (slice) {
    const joined = (key: "shear" | "peel") => slice.lines.flatMap((l) => along(l.r, l[key])).sort((a, b) => a.x - b.x);
    if (only !== "peel") series.push({ name: "Shear, finite elements", color: CATEGORICAL[0], points: joined("shear").map((p) => ({ x: p.x, y: up(p.y) })) });
    if (only !== "shear") series.push({ name: "Peel, finite elements", color: CATEGORICAL[1], points: joined("peel") });
  }
  if (!series.length) return null;
  const points = series[0].points, most = points.reduce((best, p) => (Math.abs(p.y) > Math.abs(best.y) * (1 + 1e-9) ? p : best)), outer = points[points.length - 1];
  const strength = valueAt(repair, "adhesive.shear_strength");
  return (
    <CardPlot testId={testId} tall={tall} {...link} cursor={link.cursor && link.cursor.y !== null && only !== "peel" ? { ...link.cursor, y: up(link.cursor.y) } : link.cursor} series={series} bounds={boundsOf(views)} unit={stress} across={`${length} from the middle`}
      alt={`The adhesive's ${only ? `${only} stress` : slice ? "shear and peel stress" : "shear stress"} along the bond in ${stress}, from the repair's middle to its edge`}
      limit={!slice && typeof strength === "number" ? { value: strength, label: `adhesive yields, ${shown(strength, 6)} ${stress}` } : null}
      marks={slice ? [] : [most, ...(outer.x - most.x > 0.12 * outer.x ? [outer] : [])].map((p) => ({ x: p.x, y: p.y, text: shown(Math.abs(p.y)) }))} />
  );
}

/** What the patch carries along the slice, by hand: the load enters it ledge by ledge. */
function PatchForce({ worked }: { worked: RepairWorked }) {
  const { report, views } = worked, lap = views.lap, force = unitText(report.units.force);
  if (!lap) return null;
  return <CardPlot testId="repair-card-forces" series={[{ name: "Patch", color: PATCH, points: along(lap.r, lap.patch_force) }]} bounds={boundsOf(views)} unit={force} across={`${unitText(report.units.length)} from the middle`}
    alt={`The load the patch carries along the slice in ${force}, from the repair's middle to its edge`} />;
}

function Values({ worked, read }: { worked: RepairWorked; read?: string[] }) {
  return (
    <>
      {read?.length ? <><p>As read from your message:</p><ul data-testid="repair-card-read">{read.map((line) => <li key={line}>{keepUnits(line)}</li>)}</ul></> : null}
      {statedGroups(worked.repair).map((g) => (
        <dl key={g.title} className="ac-values" data-testid="repair-card-values">{g.rows.map(([is, value]) => <div key={is}><dt>{g.title === "Repair" ? is : `${g.title}: ${is.charAt(0).toLowerCase()}${is.slice(1)}`}</dt><dd>{keepUnits(value)}</dd></div>)}</dl>
      ))}
      <p>Worked by our solver, version {worked.engine_version}.</p>
    </>
  );
}

/** One or more answers on one repair, as the talk shows them. `old` where the repair has changed since. */
export function RepairAnswerCard({ worked, answers, prose, old, read, actions }: {
  worked: RepairWorked; answers: RepairCardAnswer[]; prose?: PlanAnswer["prose"]; old?: ReactNode; read?: string[]; actions?: ReactNode;
}) {
  const { report } = worked, stress = unitText(report.units.stress), force = unitText(report.units.force);
  const slice = worked.slice && answers.some((a) => fromSlice(a.asks)) ? worked.slice : null;
  const figures = [...new Set(answers.flatMap((a) => repairFigures(a.asks, a.form, worked)))];
  const draw = (figure: RepairFigure): ReactNode => {
    switch (figure) {
      case "section": return <CardFigure key={figure} title="The repair, cut through its middle" note={report.lap.load === undefined ? undefined : `${shown(report.lap.load)} ${force}`}><RepairSection report={report} load={report.lap.load} /></CardFigure>;
      case "bond": return <CardFigure key={figure} title={slice ? "Shear and peel in the bond" : "Shear in the bond"} note={stress}><RepairBond worked={worked} slice={slice} /></CardFigure>;
      case "forces": return <CardFigure key={figure} title="Load the patch carries" note={force}><PatchForce worked={worked} /></CardFigure>;
    }
  };
  const said = answers.map((a) => repairCardWords(a, report, answers.length === 1));
  if (prose?.lines.length && said[0]) said[0] = proseUnder(said[0], prose);
  const table = repairWorkingTable(report), taken = repairAssumptions(worked);
  return (
    <AnswerCard testId="repair-card" answers={said} method={repairMethod(answers[0]?.asks ?? "shear", worked)} solvedFor={repairSolvedFor(worked.repair)} figures={figures.map(draw)} old={old} actions={actions} folds={[
      { title: "Values", testId: "repair-card-fold-values", body: <Values worked={worked} read={read} /> },
      ...(table ? [{ title: "Steps", testId: "repair-card-fold-steps", body: (
        <div className="ac-working">
          {table.lines.map((line) => <p key={line}>{keepUnits(line)}</p>)}
          <table className="studio-table studio-table-num studio-table-compact" data-testid="repair-card-working">
            <thead><tr>{table.head.map((h, k) => <th key={h} scope="col" className={k ? "studio-num-head" : undefined}>{h}</th>)}</tr></thead>
            <tbody>{table.rows.map((row) => <tr key={row[0]}><th scope="row" className="studio-text-cell">{row[0]}</th>{row.slice(1).map((cell, k) => <td key={k} className="studio-num">{cell}</td>)}</tr>)}</tbody>
          </table>
        </div>
      ) }] : []),
      { title: "Assumptions", testId: "repair-card-fold-assumptions", body: <><ul>{taken.is.map((line) => <li key={line}>{line}</li>)}</ul><p>Not in it:</p><ul>{taken.not.map((line) => <li key={line}>{line}</li>)}</ul></> }]} />
  );
}

/** The slice solved with finite elements, as an answer: what reaches its limit first, the shear and the peel along the bond beside the
 * hand calculation's shear. */
export function SliceCard({ solve, of, worked, check, actions, factor, held }: { /** the repair the slice was solved for */ of?: RepairDescription | null; /** the factor of safety stated up to it (ADR-0136 amendment 14) */ factor?: FactorSaid; /** what the page holds with this slice in it, null once its repair has changed */ held: RepairHeld | null; solve: { report: SliceReport; headline: string }; worked: RepairWorked | null; check?: { words: string[]; holds: boolean | null; close?: boolean } | null; actions?: ReactNode }) {
  const words = sliceWords(solve.report), stress = unitText(solve.report.units.stress);
  const lead = (words.first || solve.headline).replace(/\.$/, ""), rest = [...(check?.words.length ? [words.shear] : []), words.peel, ...(solve.report.first_ply ? [words.ply] : [])].slice(0, 4);
  const line = useRunFactor(factor, held, lead, [...rest, words.limit]);
  return (
    <AnswerCard testId="repair-slice-card" answers={[{ lead, second: check?.words.join(" ") || words.shear, rest: [...rest, line] }]}
      method="Finite element slice along the load · linear elastic" solvedFor={of ? repairSolvedFor(of) : null} actions={actions}
      figures={worked ? <CardFigure title="Shear and peel in the bond" note={stress} wide><RepairBond worked={worked} slice={sliceLines(solve.report)} testId="repair-slice-plot" /></CardFigure> : null}
      folds={[{ title: "What this is not", body: <p>{words.limit.replace(` ${NO_FACTOR}`, "")} It is one slice along the load through the middle of the repair, not the whole panel.</p> }]} />
  );
}
