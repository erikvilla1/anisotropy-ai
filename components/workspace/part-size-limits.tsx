"use client";

import { useState } from "react";
import { limitsSummary, proposedRange, type SizeLimit, type SizeLimits } from "@/lib/size-limits";
import { usePart } from "./part-context";

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);
const UNIT: Record<string, string> = { mm: "mm", degrees: "°", count: "" };
type Draft = Record<string, { free: boolean; from: string; to: string }>;

/** Which named sizes of the model's design may change (ADR-0224 amendment 1), asked once the engineer takes the design: each size fixed
 * or free within a range. A study and a change in words then move only the free ones, within their range; anything else is asked
 * back. Until it is answered every size may change, as before. */
export function SizeLimitsCard() {
  const { libraryDesign, limits, setLimits } = usePart();
  const [draft, setDraft] = useState<Draft | null>(null);
  if (!libraryDesign || libraryDesign.proposed) return null;
  const sizes = libraryDesign.sizes;
  const begin = () => setDraft(Object.fromEntries(sizes.map((s) => {
    const kept: SizeLimit | undefined = limits?.[s.name];
    const range = kept ? kept : proposedRange(s);
    return [s.name, { free: kept !== false, from: String(range.from), to: String(range.to) }];
  })));
  if (!draft) {
    return (
      <div className="part-limits" data-testid="part-limits">
        <p className="studio-hint" data-testid="part-limits-summary">
          {limits ? limitsSummary(sizes, limits) : "Which sizes may change? A study or a change in words then moves only those, within their range."}
        </p>
        <div className="studio-buttons">
          <button type="button" className="studio-text-button" onClick={begin} data-testid="part-limits-open">{limits ? "Change what may change" : "Choose what may change"}</button>
        </div>
      </div>
    );
  }
  const problems = sizes.flatMap((s) => {
    const row = draft[s.name];
    if (!row.free) return [];
    const from = Number(row.from), to = Number(row.to);
    if (!row.from.trim() || !row.to.trim() || !Number.isFinite(from) || !Number.isFinite(to)) return [`${capital(s.role)}: give the range as two numbers.`];
    if (!(from < to)) return [`${capital(s.role)}: the range's first value is below its last.`];
    if (s.unit === "count" && (!Number.isInteger(from) || !Number.isInteger(to) || from < 1)) return [`${capital(s.role)}: a count's range is whole numbers from 1.`];
    return [];
  });
  const keep = () => {
    if (problems.length) return;
    const next: SizeLimits = Object.fromEntries(sizes.map((s) => {
      const row = draft[s.name];
      return [s.name, row.free ? { from: Number(row.from), to: Number(row.to) } : false];
    }));
    setLimits(next);
    setDraft(null);
  };
  const set = (name: string, change: Partial<Draft[string]>) => setDraft({ ...draft, [name]: { ...draft[name], ...change } });
  return (
    <form className="part-limits part-limits-open" data-testid="part-limits-form" onSubmit={(e) => { e.preventDefault(); keep(); }}>
      <p className="part-limits-question">Which sizes may change?</p>
      <dl className="part-limits-meaning">
        <div><dt>Fixed</dt><dd>No study and no change in words moves it.</dd></div>
        <div><dt>May change</dt><dd>Moved only within the range you give.</dd></div>
      </dl>
      <ul className="part-limits-list">
        {sizes.map((s) => {
          const row = draft[s.name], unit = UNIT[s.unit] ?? s.unit;
          return (
            <li key={s.name} className="part-limits-row" data-limit={s.name}>
              <span className="part-limits-name">{capital(s.role)}</span>
              <span className="part-limits-choice" role="radiogroup" aria-label={capital(s.role)}>
                <button type="button" role="radio" aria-checked={!row.free} className={!row.free ? "part-limits-on" : undefined}
                  onClick={() => set(s.name, { free: false })} data-testid="part-limits-fixed">Fixed</button>
                <button type="button" role="radio" aria-checked={row.free} className={row.free ? "part-limits-on" : undefined}
                  onClick={() => set(s.name, { free: true })} data-testid="part-limits-free">May change</button>
              </span>
              {row.free ? (
                <span className="part-limits-range">
                  <input inputMode="decimal" aria-label={`${capital(s.role)} from`} value={row.from} onChange={(e) => set(s.name, { from: e.target.value })} data-testid="part-limits-from" />
                  <span>to</span>
                  <input inputMode="decimal" aria-label={`${capital(s.role)} to`} value={row.to} onChange={(e) => set(s.name, { to: e.target.value })} data-testid="part-limits-to" />
                  {unit ? <span>{unit}</span> : null}
                </span>
              ) : <span className="part-limits-range part-limits-now">stays {Number(s.value.toFixed(4))}{unit === "°" ? "°" : unit ? ` ${unit}` : ""}</span>}
            </li>
          );
        })}
      </ul>
      {problems.length ? <p className="studio-hint studio-alert" role="alert" data-testid="part-limits-problem">{problems[0]}</p> : null}
      <div className="studio-buttons">
        <button type="submit" className="studio-text-button" disabled={problems.length > 0} data-testid="part-limits-keep">Keep these</button>
        <button type="button" className="studio-text-button" onClick={() => setDraft(null)}>Cancel</button>
      </div>
    </form>
  );
}
