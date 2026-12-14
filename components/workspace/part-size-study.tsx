"use client";

import { useMemo, useState } from "react";
import { MOST_SAMPLES, readSizeStudy, rulesWords, studyAsk, studyChart, studyRows, studyValues, studyWords, valueWords,
  type SizeStudy, type StudyRow, type StudyRules } from "@/lib/part-size-study";
import { StudioError } from "@/lib/studio-api";
import { shown } from "@/lib/wing";
import { usePart } from "./part-context";
import { heldBack, studiable } from "@/lib/size-limits";

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
const RESULT_WORDS: Record<StudyRow["result"], string> = { pass: "Passes", fail: "Fails a rule", "not drawn": "Not drawn", "not solved": "Not solved" };

/** The study beside the result shown (ADR-0224): the solve's own, once done; null for a design's or a repair's result, or a solve that
 * was no study. */
export function useSizeStudy(): SizeStudy | null {
  const { solve, shownResult } = usePart();
  return useMemo(() => (solve?.state === "done" && shownResult !== null && shownResult === solve.result ? readSizeStudy(shownResult.size_study) : null),
    [solve, shownResult]);
}

/** What each named size of the model's design is, by its name: its role and unit, as the tree lists it. */
function useSizeNames(): Map<string, { role: string; unit: string; value: number }> {
  const { libraryDesign } = usePart();
  return useMemo(() => new Map((libraryDesign && !libraryDesign.proposed ? libraryDesign.sizes : []).map((s) => [s.name, { role: s.role, unit: s.unit, value: s.value }])),
    [libraryDesign]);
}

/** The size a study is of, in the design's own words. */
export function useSizeRole(study: SizeStudy | null): string | null {
  const names = useSizeNames();
  return study ? names.get(study.size)?.role ?? study.size : null;
}

/** A study of one of the model's named sizes started by hand (ADR-0224): offered once the model names a design and its setup is ready to
 * solve. The size, the values from first to last a step apart, and the rules each size must reach; the part's solve does the rest. Only
 * sizes the engineer lets change are offered, from the range they gave (ADR-0224 amendment 1). */
export function SizeStudyOffer() {
  const { modelDesign, check, setup, solve, startSolve, limits } = usePart();
  const names = useSizeNames();
  const sizes = useMemo(() => {
    const free = new Set(studiable([...names.entries()].map(([name, s]) => ({ name, ...s })), limits).map((s) => s.name));
    return [...names.entries()].filter(([name]) => free.has(name));
  }, [names, limits]);
  const [open, setOpen] = useState(false);
  const [size, setSize] = useState<string | null>(null);
  const [range, setRange] = useState<{ from: string; to: string; step: string } | null>(null);
  const [rules, setRules] = useState({ ratio: "1", buckling: "", web: "" });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  // offered on a setup that holds what a solve needs; one its check found not ready is not, and the solve's own check has the last word
  const solvable = check ? check.state === "ready" : setup.regions.length > 0 && setup.supports.length > 0 && setup.loads.length > 0;
  if (!modelDesign || !sizes.length || !solvable) return null;
  const running = solve !== null && (solve.state === "queued" || solve.state === "running");
  const chosen = size && names.has(size) ? size : sizes[0][0];
  const about = names.get(chosen)!;
  const now = modelDesign.sizes[chosen] ?? about.value;
  const limit = limits?.[chosen];
  const span = range ?? (limit ? { from: String(limit.from), to: String(limit.to), step: String(Number(((limit.to - limit.from) / 5).toPrecision(1))) }
    : { from: String(Number((now * 0.7).toPrecision(3))), to: String(Number((now * 1.3).toPrecision(3))), step: String(Number((now * 0.1).toPrecision(2))) });
  const counted = studyValues(Number(span.from), Number(span.to), Number(span.step));
  const held = "values" in counted ? heldBack(limits, { name: chosen, ...about }, counted.values) : null;
  const asked = held ? { problem: held } : counted;
  const stated: StudyRules = {
    ...(Number(rules.ratio) > 0 ? { least_strength_ratio: Number(rules.ratio) } : {}),
    ...(Number(rules.buckling) > 0 ? { least_buckling_factor: Number(rules.buckling) } : {}),
    ...(Number(rules.web) > 0 ? { least_web_mm: Number(rules.web) } : {}),
  };
  const go = async () => {
    if (!("values" in asked)) return;
    setBusy(true); setProblem(null);
    try {
      await startSolve(setup, false, studyAsk(modelDesign.description, chosen, asked.values, stated));
      setOpen(false);
    } catch (error) {
      setProblem(error instanceof StudioError ? error.message : "The study could not be started. Try again.");
    } finally {
      setBusy(false);
    }
  };
  if (!open) {
    return (
      <p className="cv-answer-note part-study-offer" data-testid="part-study-offer">
        Try other sizes of this part.{" "}
        <button type="button" className="studio-text-button" disabled={running} onClick={() => setOpen(true)} data-testid="part-study-open">Study a size</button>
      </p>
    );
  }
  const unit = about.unit === "degrees" ? "°" : about.unit === "percent" ? "%" : about.unit;
  return (
    <form className="part-study-form" data-testid="part-study-form" onSubmit={(e) => { e.preventDefault(); void go(); }}>
      <label className="part-study-field part-study-wide">
        <span>Size</span>
        <select value={chosen} onChange={(e) => { setSize(e.target.value); setRange(null); }} data-testid="part-study-size">
          {sizes.map(([name, s]) => <option key={name} value={name}>{capital(s.role)}</option>)}
        </select>
      </label>
      <p className="cv-answer-note">Now {valueWords(now, about.unit)}.</p>
      <div className="part-study-row">
        {(["from", "to", "step"] as const).map((key) => (
          <label key={key} className="part-study-field">
            <span>{key === "from" ? "From" : key === "to" ? "To" : "Step"}{unit ? `, ${unit}` : ""}</span>
            <input inputMode="decimal" value={span[key]} onChange={(e) => setRange({ ...span, [key]: e.target.value })} data-testid={`part-study-${key}`} />
          </label>
        ))}
      </div>
      <p className="cv-answer-note" data-testid="part-study-values" role={"problem" in asked ? "alert" : undefined}>
        {"values" in asked ? `${asked.values.length} sizes: ${asked.values.map((v) => shown(v, 4)).join(", ")}${unit ? ` ${unit}` : ""}` : asked.problem}</p>
      <div className="part-study-row">
        <label className="part-study-field"><span>Least strength ratio</span>
          <input inputMode="decimal" value={rules.ratio} onChange={(e) => setRules({ ...rules, ratio: e.target.value })} data-testid="part-study-ratio" /></label>
        <label className="part-study-field"><span>Least buckling factor</span>
          <input inputMode="decimal" value={rules.buckling} placeholder="not judged" onChange={(e) => setRules({ ...rules, buckling: e.target.value })} data-testid="part-study-buckling" /></label>
        <label className="part-study-field"><span>Least web round holes, mm</span>
          <input inputMode="decimal" value={rules.web} placeholder="not judged" onChange={(e) => setRules({ ...rules, web: e.target.value })} data-testid="part-study-web" /></label>
      </div>
      <p className="cv-answer-note">Each size is drawn again from the design, your setup carried over, solved and weighed. Up to {MOST_SAMPLES} sizes; a buckling factor is judged only where the setup asks for buckling.</p>
      <div className="part-study-actions">
        <button type="submit" className="chat-primary" disabled={busy || running || !("values" in asked)} data-testid="part-study-run">{busy ? "Starting…" : "Run the study"}</button>
        <button type="button" className="studio-text-button" onClick={() => setOpen(false)}>Cancel</button>
      </div>
      {problem ? <p className="cv-answer-note studio-alert" role="alert" data-testid="part-study-problem">{problem}</p> : null}
    </form>
  );
}

/** The study in the answer's place (ADR-0224): how many sizes pass and the pick; a button for each size, which shows that size's part and
 * its values by element on the model; the picked size's numbers; and Take, which draws the model at that size. */
export function SizeStudyCard({ study, picked, onPick, details }: { study: SizeStudy; picked: number; onPick: (n: number) => void; details: React.ReactNode }) {
  const { modelDesign, takeSize } = usePart();
  const role = useSizeRole(study) ?? study.size;
  const rows = studyRows(study);
  const words = studyWords(study);
  const row = rows[picked - 1];
  const sample = study.samples[picked - 1];
  const [taking, setTaking] = useState(false);
  const [said, setSaid] = useState<string | null>(null);
  const now = modelDesign?.sizes[study.size];
  const isNow = now !== undefined && Math.abs(now - sample.value) < 1e-9;
  const take = async () => {
    setTaking(true); setSaid(null);
    const problem = await takeSize(study.size, sample.value);
    setTaking(false);
    setSaid(problem);
  };
  return (
    <section className="cv-answer-short part-study" data-testid="part-study" data-picked={picked}>
      <p className="cv-eyebrow part-study-head">{capital(role)}</p>
      <p className="cv-answer-note" data-testid="part-study-counts">{capital(words.counts)}. {words.pick}.</p>
      <div className="part-study-sizes" role="radiogroup" aria-label={capital(role)}>
        {rows.map((r) => (
          <button key={r.n} type="button" role="radio" aria-checked={r.n === picked} className="part-study-size" data-result={r.result}
            data-best={r.best ? "true" : undefined} title={`${r.value}: ${r.words}`} onClick={() => onPick(r.n)} data-testid="part-study-pick">
            <span className="part-study-dot" aria-hidden="true" />{r.value}
          </button>
        ))}
      </div>
      <dl className="part-answer-rows" data-testid="part-study-numbers">
        <div><dt>{capital(role.replace(/^the /, ""))}</dt><dd>{row.value}{row.best ? " · the lightest that passes" : isNow ? " · as drawn now" : ""}</dd></div>
        {row.result === "pass" || row.result === "fail" ? (
          <>
            <div><dt>Mass</dt><dd>{row.mass === "–" ? "not known" : `${row.mass} g`}</dd></div>
            <div><dt>Lowest strength ratio</dt><dd>{row.ratio}{sample.numbers?.wall ? ` on ${sample.numbers.wall}${sample.numbers.ply === null ? "" : `, ply ${sample.numbers.ply}`}` : ""}</dd></div>
            {sample.numbers?.buckling_factor !== null ? <div><dt>Lowest buckling factor</dt><dd>{row.buckling}</dd></div> : null}
            {sample.numbers?.web_mm !== null ? <div><dt>Narrowest web</dt><dd>{row.web} mm</dd></div> : null}
          </>
        ) : null}
        <div data-testid="part-study-result" data-result={row.result}><dt>Result</dt><dd>{row.words}</dd></div>
      </dl>
      <div className="cv-answer-actions part-study-take">
        {sample.solved && !isNow ? (
          <button type="button" className="studio-text-button" disabled={taking} onClick={() => void take()} data-testid="part-study-take">
            {taking ? "Drawing…" : `Take ${row.value}`}</button>
        ) : null}
        {details}
      </div>
      {said ? <p className="cv-answer-note studio-alert" role="alert" data-testid="part-study-said">{said}</p> : null}
    </section>
  );
}

/** The whole study in the details (ADR-0224): every size's numbers in a table, mass against the size on a chart, the rules, and the
 * picked size marked in both; a row or a point picks a size as the card's buttons do. */
export function SizeStudyDetails({ study, picked, onPick }: { study: SizeStudy; picked: number; onPick: (n: number) => void }) {
  const role = useSizeRole(study) ?? study.size;
  const rows = studyRows(study);
  const buckling = study.samples.some((s) => s.numbers?.buckling_factor !== null && s.numbers?.buckling_factor !== undefined);
  const web = study.samples.some((s) => s.numbers?.web_mm !== null && s.numbers?.web_mm !== undefined);
  const unit = study.unit === "degrees" ? "°" : study.unit === "percent" ? "%" : study.unit;
  return (
    <section className="studio-panel part-study-details" data-testid="part-study-details">
      <p className="cv-eyebrow">Study · {role}</p>
      <p className="studio-muted" data-testid="part-study-rules">{rulesWords(study.rules)} The lightest that passes is picked; mass is each wall&apos;s area times its layup&apos;s mass per area.</p>
      <div className="part-study-grid">
        <div className="studio-table-scroll">
          <table className="studio-table studio-table-compact" data-testid="part-study-table">
            <thead><tr><th scope="col">{unit ? `Size, ${unit}` : "Size"}</th><th scope="col" className="studio-num-head">Mass, g</th>
              <th scope="col" className="studio-num-head">Strength ratio</th>{buckling ? <th scope="col" className="studio-num-head">Buckling</th> : null}
              {web ? <th scope="col" className="studio-num-head">Web, mm</th> : null}<th scope="col">Result</th></tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.n} data-testid="part-study-row" data-result={r.result} aria-selected={r.n === picked} tabIndex={0} className={r.n === picked ? "part-study-picked" : undefined}
                onClick={() => onPick(r.n)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(r.n); } }}>
                <th scope="row" className="studio-text-cell">{shown(study.samples[r.n - 1].value, 4)}</th>
                <td className="studio-num">{r.mass}</td><td className="studio-num">{r.ratio}</td>
                {buckling ? <td className="studio-num">{r.buckling}</td> : null}{web ? <td className="studio-num">{r.web}</td> : null}
                <td className="part-study-result-cell"><span className="part-study-dot" data-result={r.result} aria-hidden="true" />{r.result === "pass" ? (r.best ? "Lightest pass" : "Passes") : r.result === "fail" ? r.words : RESULT_WORDS[r.result]}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <StudyChart study={study} role={role} picked={picked} onPick={onPick} />
      </div>
      {study.samples.filter((s) => !s.solved).map((s) => (
        <p key={s.value} className="studio-muted" data-testid="part-study-not-solved">{valueWords(s.value, study.unit)}: {s.problem}</p>
      ))}
    </section>
  );
}

const W = 420, H = 220, M = { l: 44, r: 12, t: 22, b: 36 };

/** Mass against the size: one line through the sizes solved, each a dot (filled where it passes, hollow where it fails a rule), a cross on
 * the baseline where a size could not be drawn or solved, and a ring on the size picked. One axis; the numbers are the table's. */
function StudyChart({ study, role, picked, onPick }: { study: SizeStudy; role: string; picked: number; onPick: (n: number) => void }) {
  const chart = studyChart(study);
  if (!chart) return null;
  const x = (f: number) => M.l + f * (W - M.l - M.r);
  const y = (f: number) => H - M.b - f * (H - M.t - M.b);
  const rows = studyRows(study);
  const solved = chart.points.filter((p) => p.y !== null);
  const line = solved.map((p, i) => `${i ? "L" : "M"}${x(p.x).toFixed(1)},${y(p.y!).toFixed(1)}`).join("");
  const unit = study.unit === "degrees" ? "°" : study.unit === "percent" ? "%" : study.unit;
  const best = study.best === null ? null : study.samples[study.best];
  return (
    <svg className="part-study-chart" viewBox={`0 0 ${W} ${H}`} role="img" data-testid="part-study-chart"
      aria-label={`Mass against ${role}: ${rows.filter((r) => r.mass !== "–").map((r) => `${r.value}, ${r.mass} g`).join("; ")}${best ? `. The lightest that passes is ${valueWords(best.value, study.unit)}` : ""}`}>
      <text x={4} y={12} className="part-study-axis">Mass, g</text>
      {chart.ticks.map((t) => {
        const f = (t - chart.low) / (chart.high - chart.low);
        return <g key={t}><line x1={M.l} x2={W - M.r} y1={y(f)} y2={y(f)} className="part-study-grid-line" /><text x={M.l - 6} y={y(f) + 4} textAnchor="end" className="part-study-axis">{shown(t, 4)}</text></g>;
      })}
      {chart.points.map((p) => <text key={p.n} x={x(p.x)} y={H - M.b + 15} textAnchor="middle" className="part-study-axis">{shown(study.samples[p.n - 1].value, 4)}</text>)}
      <text x={W - M.r} y={H - 3} textAnchor="end" className="part-study-axis">{capital(role.replace(/^the /, ""))}{unit ? `, ${unit}` : ""}</text>
      <path d={line} className="part-study-series" />
      {chart.points.map((p) => {
        const cx = x(p.x), cy = p.y === null ? y(0) : y(p.y), on = p.n === picked;
        return (
          <g key={p.n} className="part-study-point" onClick={() => onPick(p.n)} data-testid="part-study-point" data-result={p.result}>
            <title>{`${rows[p.n - 1].value}: ${rows[p.n - 1].mass === "–" ? "" : `${rows[p.n - 1].mass} g, `}${rows[p.n - 1].words}`}</title>
            <circle cx={cx} cy={cy} r={11} fill="transparent" />
            {p.y === null ? <path d={`M${cx - 4},${cy - 4}L${cx + 4},${cy + 4}M${cx - 4},${cy + 4}L${cx + 4},${cy - 4}`} className="part-study-cross" />
              : <circle cx={cx} cy={cy} r={4.5} className={p.result === "pass" ? "part-study-dot-pass" : "part-study-dot-fail"} />}
            {on ? <circle cx={cx} cy={cy} r={8.5} className="part-study-ring" /> : null}
          </g>
        );
      })}
    </svg>
  );
}
