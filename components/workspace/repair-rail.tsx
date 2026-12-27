"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import {
  ADHESIVE_FIELDS, type MaterialTable, bondNeedsWords, bondWords, COVER_FIELDS, ENERGY_FIELDS, isWoven, SHEAR_FIELDS, THROUGH_FIELDS, WEAVES, withWeave, WOVEN_ENERGY_FIELDS, EXAMPLE_REPAIR, EXTERNAL_PATCH_FIELDS, EXTERNAL_REPAIR, FLUSH_PATCH_FIELD, kindOf, layupText,
  DELAMINATION_FIELDS, DELAMINATION_PLACES, delaminationPlace, withDelamination, materialMode, needsWords, POCKET_FIELDS, POCKET_FILLS, pocketFill, withPocket, GAUGE_FACES, GAUGE_FIELD, PANEL_FIELDS, PANEL_HOLDS, panelGauge, panelHeld, PART_WORDS, rangeAt, RANGED_PATHS, rangeProblem, pliesFinerLine, pliesLine, pliesSettleLine, SETTLE_OFFER, pliesNeedsWords, REPAIR_KINDS, REPAIR_MATERIALS, REPAIR_UNIT_LABELS, REPAIR_UNIT_WORDS, repairFileName, repairToml, shown,
  STRENGTH_FIELDS, TYPED_MATERIAL_FIELDS, stepLengths, unitsOf, unitText, valueAt, withLaminateMaterial, withLibraryMaterial, withTypedMaterial,
  type RegionKind, type RepairField, type RepairKind, type RepairShape, type RepairUnitKind, type RepairValue, loadSpan, meshGives,
} from "@/lib/repair";
import type { RepairMark, RepairSubject } from "@/lib/repair-chat";
import { plyRows, type PlyRow } from "@/lib/repair-links";
import type { RepairPart } from "@/lib/repair-model";
import { shapeRepair, StudioError } from "@/lib/studio-api";
import { readNumber, readNumbers } from "@/lib/wing";
import { REPAIR_CAD_HREF, REPAIR_HREF } from "@/lib/workspaces";
import { OptionalSet } from "./panels/optional-set";
import { StepPanel } from "./panels/step-panel";
import { useConversation } from "./conversation";
import { useHover, useModelMarks } from "./model-mark";
import { pliesUnderWay, useRepair } from "./repair-context";

function idOf(path: string): string { return `repair-${path.replace(/[._]/g, "-")}`; }

function textOf(value: RepairValue | undefined): string {
  if (value === undefined) return "";
  if (Array.isArray(value)) return value.map((v) => String(v)).join(", ");
  return String(value);
}

/** The low and the high of a value nobody measured (ADR-0141 amendment 14), folded behind one line until asked for or stated. The range is
 * written once both read as numbers and is out of the description while either does not; a pair the engine would refuse is said here. */
function RangeInputs({ field, value, unit }: { field: RepairField; value: RepairValue | undefined; unit: string }) {
  const { repair, revision, setRange } = useRepair();
  const stated = rangeAt(repair, field.path), id = idOf(field.path);
  const [texts, setTexts] = useState<[string, string]>([textOf(stated?.[0]), textOf(stated?.[1])]);
  const [open, setOpen] = useState(stated !== null);
  const shownRevision = useRef(revision);
  useEffect(() => { // a replaced description shows its own low and high
    if (shownRevision.current === revision) return;
    shownRevision.current = revision;
    const ends = rangeAt(repair, field.path);
    setTexts([textOf(ends?.[0]), textOf(ends?.[1])]); setOpen(ends !== null);
  }, [revision, repair, field.path]);
  const low = readNumber(texts[0]), high = readNumber(texts[1]);
  function typed(end: 0 | 1, next: string) {
    const now: [string, string] = end === 0 ? [next, texts[1]] : [texts[0], next];
    setTexts(now);
    const [a, b] = [readNumber(now[0]), readNumber(now[1])];
    setRange(field.path, a === null || b === null ? null : [a, b]);
  }
  if (!open) return typeof value === "number" ? (
    <button type="button" className="studio-text-button repair-range-open" title="For a value nobody measured: state the least and the most it may be" onClick={() => setOpen(true)} data-testid={`${id}-range`}>+ low and high</button>
  ) : null;
  const empty = !texts[0].trim() && !texts[1].trim();
  const wrong = empty ? "" : low === null || high === null ? "Give both, as numbers. Until then no low and high is used." : rangeProblem(low, high, value);
  return (
    <div className="repair-range" role="group" aria-label={`Low and high of ${field.label}`} data-testid={`${id}-range`}>
      {(["Low", "High"] as const).map((name, end) => (
        <label key={name}><span>{name}</span>
          <span className="wing-input">
            <input type="text" inputMode="decimal" autoComplete="off" value={texts[end]} placeholder="not given" onChange={(e) => typed(end as 0 | 1, e.target.value)}
              aria-invalid={wrong ? true : undefined} aria-label={`${field.label}, ${name.toLowerCase()}`} data-testid={`${id}-${name.toLowerCase()}`} />
            {unit ? <span className="wing-unit">{unit}</span> : null}
          </span>
        </label>
      ))}
      {wrong ? <span className="studio-hint wing-bad" role="alert">{wrong}</span>
        : <span className="studio-hint">Carrying the repair then gives its load at the low and at the high too.</span>}
    </div>
  );
}

/** One value of the description: typed as text, written to the description as soon as it reads as a number (a whole one for a count,
 * a list of them for ply angles); emptied, an optional value leaves the description. The text stays as typed while it does not read,
 * with a note under it. */
function RepairNumber({ field }: { field: RepairField }) {
  const { repair, revision, setValue } = useRepair();
  const [text, setText] = useState(textOf(valueAt(repair, field.path)));
  const [bad, setBad] = useState("");
  const shownRevision = useRef(revision);
  useEffect(() => { // a replaced description (a file, an example, the other kind) shows its own values
    if (shownRevision.current === revision) return;
    shownRevision.current = revision;
    setText(textOf(valueAt(repair, field.path))); setBad("");
  }, [revision, repair, field.path]);
  const value = valueAt(repair, field.path);
  useEffect(() => { // the same value moved elsewhere, as the load by its slider
    if (typeof value === "number") setText((was) => (readNumber(was) === value ? was : textOf(value)));
  }, [value]);
  const id = idOf(field.path);
  const unit = field.unit === "deg" ? "°" : field.unit ? REPAIR_UNIT_LABELS[unitsOf(repair)][field.unit] : "";
  function typed(next: string) {
    setText(next);
    if (!next.trim()) {
      setBad(field.optional ? "" : "Needs a value.");
      if (field.optional) setValue(field.path, undefined);
      return;
    }
    const read = field.list ? readNumbers(next) : readNumber(next);
    if (read === null) { setBad(field.list ? "Angles separated by commas." : "Not a number."); return; }
    if (field.whole && !(Number.isInteger(read) && (read as number) >= 1)) { setBad("A whole number, 1 or more."); return; }
    setBad("");
    setValue(field.path, read);
  }
  return (
    <div className="studio-field wing-field">
      <label htmlFor={id}>{field.label}{field.optional ? <small> optional</small> : null}</label>
      <span className="wing-input">
        <input id={id} type="text" inputMode={field.list ? "text" : "decimal"} autoComplete="off" value={text} onChange={(e) => typed(e.target.value)}
          aria-invalid={bad ? true : undefined} placeholder={field.optional ? "optional" : "not given"} data-needed={!field.optional} data-testid={id} />
        {unit ? <span className="wing-unit">{unit}</span> : null}
      </span>
      {bad ? <span className="studio-hint wing-bad" role="alert">{bad}</span> : field.hint ? <span className="studio-hint">{field.hint}</span> : null}
      {RANGED_PATHS.has(field.path) ? <RangeInputs field={field} value={value} unit={unit} /> : null}
    </div>
  );
}

function Fields({ fields }: { fields: readonly RepairField[] }) {
  return <div className="wing-grid">{fields.map((f) => <RepairNumber key={f.path} field={f} />)}</div>;
}

function RepairText({ path, label }: { path: string; label: string }) {
  const { repair, setValue } = useRepair();
  const id = idOf(path);
  return (
    <div className="studio-field wing-field">
      <label htmlFor={id}>{label}</label>
      <input id={id} type="text" autoComplete="off" value={textOf(valueAt(repair, path))} onChange={(e) => setValue(path, e.target.value)} data-testid={id} />
    </div>
  );
}

/** The load on a slider under its number (step 3 of the workspace's look): the hand calculation and a slice held flat follow it. */
function LoadSlider() {
  const { repair, answer, setValue } = useRepair();
  const load = valueAt(repair, "applied.load"), limit = answer?.report.lap.answer?.elastic_limit_load ?? null, unit = REPAIR_UNIT_LABELS[unitsOf(repair)].load;
  const span = useRef<{ max: number; step: number; limit: number | null } | null>(null);
  if (typeof load !== "number" || !Number.isFinite(load) || load === 0) return null;
  const { max, step } = (span.current = { ...loadSpan(load, limit, span.current?.limit === limit ? span.current : null), limit }), way = load < 0 ? -1 : 1;
  return <input className="st-range" type="range" aria-label="Load per unit width" aria-valuetext={`${shown(load)} ${unit}`} min={step} max={max} step={step} value={Math.abs(load)}
    onChange={(e) => setValue("applied.load", way * Number(e.target.value))} data-testid="repair-load-slider" />;
}

/** A ply's angle as its fibres lie, the load across the tile. */
function AngleTile({ angle }: { angle: number | null }) {
  return (
    <svg width="16" height="16" viewBox="-8 -8 16 16" aria-hidden="true" className="ply-tile">
      {angle === null ? null : <g transform={`rotate(${-angle})`}>{[-9, -5.4, -1.8, 1.8, 5.4, 9].map((y) => <path key={y} d={`M-12 ${y}H12`} />)}</g>}
    </svg>
  );
}

function PlyLine({ row, first, load }: { row: PlyRow; first: boolean; load: string }) {
  const { hover, picked, pick } = useModelMarks<RepairMark, RepairSubject, RepairPart>();
  const over = useHover(hover, (h) => h?.part.region === row.region), on = picked?.part.region === row.region;
  const bar = (from: number, to: number) => ({ left: `${50 + 50 * from}%`, right: `${50 - 50 * to}%` });
  return (
    <button type="button" className="ply-row" aria-pressed={on} data-over={over || undefined} data-kind={row.kind} data-region={row.region} title={first ? `${row.title}: the first ply to reach a strength, at ${load}` : row.title}
      onPointerEnter={(e) => { if (e.pointerType !== "touch") hover.set({ part: { region: row.region, point: null } }); }} onPointerLeave={() => { if (over) hover.set(null); }}
      onClick={() => pick(on ? null : { part: { region: row.region, point: null } })}>
      <AngleTile angle={row.angle} />
      <span>{row.name}{row.angle === null ? "" : ` ${String(row.angle).replace("-", "−")}°`}{first ? <i className="ply-first">first</i> : null}</span>
      <span className="ply-reach" aria-hidden="true">{row.from > 0 ? <><b style={bar(-row.to, -row.from)} /><b style={bar(row.from, row.to)} /></> : <b style={bar(-row.to, row.to)} />}</span>
    </button>
  );
}

/** The plies from the top down, as the model has them (ADR-0227 amendment 4): how each one's fibres lie and how far it reaches along the
 * load. The pointer on one lights it on the model, and a press picks it. */
function PlyList() {
  const { answer, stale, solve, solveStale } = useRepair();
  const report = answer?.report;
  const rows = useMemo(() => (report ? plyRows(report) : null), [report]);
  if (!report || !rows) return null;
  const first = solve && !solveStale ? solve.report.first_ply : null;
  const line = (row: PlyRow) => { const its = first !== null && report.regions[row.region].name === first.name; return <PlyLine key={row.region} row={row} first={its} load={its ? `${shown(first.load)} ${unitText(report.units.force)}` : ""} />; };
  return (
    <div className="ply-list" data-testid="repair-ply-list" data-stale={stale || undefined}>
      {rows.repair.map(line)}
      {rows.repair.length ? <hr title="The bond between the patch and the laminate" /> : null}
      {rows.laminate.map(line)}
    </div>
  );
}

/** Hands the browser a file to save, made from text. */
function download(text: string, name: string, type: string) {
  const blob = new Blob([text], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url; link.download = name;
  document.body.appendChild(link); link.click(); link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** The repair as a whole: its name, its kind, and its file. */
function RepairFilePanel() {
  const { repair, empty, answer, replace, changeKind, openFile } = useRepair();
  const [note, setNote] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const kind = kindOf(repair), unstated = repair.kind === undefined && !("parent" in repair);
  async function opened(file: File | undefined) {
    if (!file) return;
    setNote(`Reading ${file.name}…`);
    const refused = await openFile(await file.text());
    setNote(refused ? `${file.name} was not opened: ${refused}` : `${file.name} opened.`);
    if (input.current) input.current.value = "";
  }
  return (
    <StepPanel id="repair" step={1} title="Repair" open={answer === null} note={unstated ? undefined : kind === "external" ? "On top" : "Flush"}>
      {empty ? <p className="studio-hint">Nothing is stated yet. Fill in the steps, say it in the chat, or start from an example.</p> : null}
      <RepairText path="title" label="Name" />
      <div className="studio-field wing-field">
        <label htmlFor="repair-kind">Kind of repair</label>
        <select id="repair-kind" value={unstated ? "" : kind} onChange={(e) => { changeKind(e.target.value as RepairKind); setNote(""); }} data-testid="repair-kind">
          {unstated ? <option value="" disabled>Choose the kind</option> : null}
          {REPAIR_KINDS.map((k) => <option key={k.id} value={k.id}>{k.label}</option>)}
        </select>
        <span className="studio-hint">{unstated ? "How the patch sits on the laminate." : REPAIR_KINDS.find((k) => k.id === kind)?.detail}</span>
      </div>
      <p className="studio-hint">Values are in {REPAIR_UNIT_WORDS[unitsOf(repair)]}, as the repair file states them. Angles are in degrees from the load.</p>
      <div className="studio-buttons repair-buttons">
        <button type="button" className="studio-button" onClick={() => { replace(EXAMPLE_REPAIR); setNote("The flush example."); }} data-testid="repair-example">Flush example</button>
        <button type="button" className="studio-button" onClick={() => { replace(EXTERNAL_REPAIR); setNote("The example bonded on top."); }} data-testid="repair-example-external">On-top example</button>
        <button type="button" className="studio-button" onClick={() => input.current?.click()} data-testid="repair-open">Open a repair file</button>
        <button type="button" className="studio-button" onClick={() => download(repairToml(repair), repairFileName(repair), "application/toml")} data-testid="repair-save">Save the repair file</button>
        <input ref={input} type="file" accept=".toml,text/plain" hidden onChange={(e) => void opened(e.target.files?.[0])} data-testid="repair-file" />
      </div>
      {note ? <p className="studio-status" role="status" data-testid="repair-file-note">{note}</p> : null}
    </StepPanel>
  );
}

/** A table's ply material: one of the library's, typed in full, or (a patch) the laminate's own; and what the solve of the slice
 * needs of it through the thickness. */
function MaterialFields({ table }: { table: MaterialTable }) {
  const { repair, replace } = useRepair();
  const mode = materialMode(repair, table);
  const library = valueAt(repair, `${table}.library`);
  const units = REPAIR_UNIT_LABELS[unitsOf(repair)];
  const unstated = table === "parent" && mode === "typed" && !TYPED_MATERIAL_FIELDS.some((f) => valueAt(repair, `parent.${f.key}`) !== undefined);
  const picked = unstated ? "" : mode === "library" ? String(library) : mode === "typed" ? "typed" : "laminate";
  function pick(id: string) {
    replace(id === "laminate" && table !== "parent" ? withLaminateMaterial(repair, table) : id === "typed" ? withTypedMaterial(repair, table) : withLibraryMaterial(repair, table, id));
  }
  const material = REPAIR_MATERIALS.find((m) => m.id === library);
  const woven = isWoven(repair, table);
  const field = (key: string, label: string, unit?: RepairUnitKind, optional = false): RepairField => ({ path: `${table}.${key}`, label, unit, optional });
  return (
    <>
      <div className="studio-field wing-field">
        <label htmlFor={`repair-${table}-material`}>Ply material</label>
        <select id={`repair-${table}-material`} value={picked} onChange={(e) => pick(e.target.value)} data-testid={`repair-${table}-material`}>
          {unstated ? <option value="" disabled>Choose a material</option> : null}
          {table === "patch" ? <option value="laminate">The laminate&apos;s material</option> : null}
          {table === "cover" ? <option value="laminate">The patch&apos;s material</option> : null}
          {REPAIR_MATERIALS.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          <option value="typed">My own values</option>
        </select>
        <span className="studio-hint">{mode === "library"
          ? `A library material brings its stiffness, its cured ply thickness and${material?.strengths === false ? " no ply strengths: its plies are not checked" : " its ply strengths"}.`
          : mode === "typed" ? `Every value in ${units.modulus} and ${units.length}, as the repair file states them.`
          : table === "cover" ? "The cover plies are the patch's own ply." : "The patch is made of the laminate's own ply."}</span>
      </div>
      {mode === "typed" ? (
        <>
          <RepairText path={`${table}.name`} label="Material name" />
          <Fields fields={TYPED_MATERIAL_FIELDS.filter((f) => !f.text).map((f) => field(f.key, f.label, f.unit))} />
          <fieldset className="wing-fieldset">
            <legend>Ply strengths, {units.stress}</legend>
            <p className="studio-hint">All five or none. With them the solve of the slice checks which ply reaches a strength first.</p>
            <div className="wing-grid">{STRENGTH_FIELDS.map((f) => <RepairNumber key={f.key} field={field(f.key, f.label, "stress", true)} />)}</div>
          </fieldset>
        </>
      ) : null}
      {mode === "typed" ? (
        <div className="studio-field wing-field">
          <label htmlFor={`repair-${table}-weave`}>How its fibres run</label>
          <select id={`repair-${table}-weave`} value={woven ? "woven" : "tape"} onChange={(e) => replace(withWeave(repair, table, e.target.value === "woven" ? "woven" : "tape"))}
            data-testid={`repair-${table}-weave`}>
            {WEAVES.map((w) => <option key={w.value} value={w.value}>{w.label}</option>)}
          </select>
          {woven ? <span className="studio-hint">A woven ply&apos;s F2t and F2c are its weft&apos;s strengths, and it breaks across its weft as across its warp.</span> : null}
        </div>
      ) : null}
      {mode !== "laminate" && woven ? (
        <fieldset className="wing-fieldset" data-testid={`repair-${table}-through`}>
          <legend>Through the thickness</legend>
          <p className="studio-hint">For the solve of the slice. A woven ply&apos;s constants through the thickness do not follow from its plane&apos;s: all five or none.</p>
          <div className="wing-grid">{THROUGH_FIELDS.map((f) => <RepairNumber key={f.key} field={field(f.key, f.label, f.unit, true)} />)}</div>
        </fieldset>
      ) : mode !== "laminate" ? (
        <RepairNumber field={{ path: `${table}.nu23`, label: "ν23, across the fibres", optional: true,
          hint: "For the solve of the slice. A unidirectional ply's constants through the thickness follow from it; a fabric states all five in its repair file." }} />
      ) : null}
      {mode !== "laminate" ? (
        <OptionalSet title="Fracture energies" unit={units.energy} testId={`repair-${table}-energies`} values={(woven ? WOVEN_ENERGY_FIELDS : ENERGY_FIELDS).map((f) => valueAt(repair, `${table}.${f.key}`))}>
          <p className="studio-hint">{woven ? "All five or none" : "All four or none"}: the energy to part a unit area of each crack a ply can hold. With them, and the ply&apos;s strengths, the repair can be carried until its plies and its bond cannot hold the load.</p>
          <div className="wing-grid">{(woven ? WOVEN_ENERGY_FIELDS : ENERGY_FIELDS).map((f) => <RepairNumber key={f.key} field={field(f.key, f.label, "energy", true)} />)}</div>
        </OptionalSet>
      ) : null}
      {mode !== "laminate" ? (
        <OptionalSet title="Shear damage" testId={`repair-${table}-shear`} values={SHEAR_FIELDS.map((f) => valueAt(repair, `${table}.${f.key}`))}>
          <p className="studio-hint">The first three, the last three, or all six, as a fabric&apos;s resin is measured: its effective shear stress yields at the yield stress and hardens as yield + C e<sup>n</sup>, and its shear damage begins at S and grows as α ln(stress / S) up to the largest. Stresses in {units.stress}. Only the run that carries the repair until its plies cannot hold the load uses it; without them the ply&apos;s shear stays straight.</p>
          <div className="wing-grid">{SHEAR_FIELDS.map((f) => <RepairNumber key={f.key} field={field(f.key, f.label, f.unit, true)} />)}</div>
        </OptionalSet>
      ) : null}
    </>
  );
}

/** The cover plies' angles: their reach past the widest cut, and whether there are any, are shaped in CAD (ADR-0157). */
function CoverFields() {
  const { repair } = useRepair();
  const { href } = useConversation();
  if (valueAt(repair, "cover") === undefined) {
    return <p className="studio-hint" data-testid="repair-cover-none">No cover plies: the patch ends level with the laminate at the widest cut. <Link href={href(REPAIR_CAD_HREF)}>Add them in CAD</Link>, with their angles and their reach.</p>;
  }
  return (
    <>
      <Fields fields={COVER_FIELDS.filter((f) => f.path === "cover.layup")} />
      <MaterialFields table="cover" />
      {materialMode(repair, "cover") !== "laminate" ? <p className="studio-hint">Cover plies of their own material may be thinner or thicker than the patch&apos;s: they lie over the filled cut.</p> : null}
    </>
  );
}

/** The repair's shape as CAD holds it (ADR-0157): the panel, the damage or hole, the steps, the overlap, the outline and the bondline, as
 * the repair file states them, read only here; Edit in CAD opens the same repair there, where each change is shown before it is kept. */
export function RepairFromCad() {
  const { repair } = useRepair();
  const { href } = useConversation();
  const kind = kindOf(repair);
  const unit = REPAIR_UNIT_LABELS[unitsOf(repair)].length;
  const length = (path: string) => { const v = valueAt(repair, path); return typeof v === "number" ? `${shown(v, 6)} ${unit}` : "–"; };
  const ledges = stepLengths(repair); // one length for every step, or each ledge its own (ADR-0131 amendment 3)
  const count = (path: string, unless?: string) => { const v = valueAt(repair, path); return typeof v === "number" ? String(v) : unless ?? "–"; };
  const panel = [valueAt(repair, "panel.length"), valueAt(repair, "panel.width")];
  const rows: [string, string, string][] = [
    ["panel", "Panel", typeof panel[0] === "number" && typeof panel[1] === "number" ? `${shown(panel[0], 6)} × ${shown(panel[1], 6)} ${unit}` : "–"],
    ["damage", kind === "external" ? "Hole diameter" : "Deepest cut, diameter", length("damage.diameter")],
    ["steps", "Steps", count("steps.count")],
    Array.isArray(ledges) ? ["step_length", "Step lengths, widest first", `${ledges.map((v) => shown(v, 6)).join(", ")} ${unit}`] : ["step_length", "Step length", length("steps.length")],
    ["plies_per_step", kind === "external" ? "Patch plies in each step" : "Plies in each step", count("steps.plies", "1 unless said")],
    kind === "external" ? ["patch_overlap", "Overlap past the hole", length("patch.overlap")]
      : ["cover_overlap", "Cover plies past the widest cut", valueAt(repair, "cover") === undefined ? "No cover plies" : length("cover.overlap")],
    ["outline", "Outline", valueAt(repair, "patch.shape") === "strip" ? (kind === "external" ? "A strip across the panel" : "A strip cut straight across the panel") : "Round"],
    ["bondline", "Bondline thickness", length("adhesive.thickness")],
  ];
  return (
    <div className="ws-from-cad" data-testid="repair-from-cad">
      <div className="ws-from-cad-head">
        <p className="ws-tree-caption">From CAD</p>
        <Link href={href(REPAIR_CAD_HREF)} className="studio-text-button" data-testid="edit-in-cad">Edit in CAD <ArrowUpRight size={13} aria-hidden="true" /></Link>
      </div>
      <dl className="ws-tree-values" aria-label="The repair's shape from CAD">
        {rows.map(([key, label, value]) => <div key={key} data-key={key}><dt>{label}</dt><dd>{value}</dd></div>)}
      </dl>
      <p className="studio-hint">The panel, the {kind === "external" ? "hole" : "cut"}, the steps, the overlap and the bondline are changed in CAD. FEA gives the plies, the adhesive and the load below.</p>
    </div>
  );
}

/** The solve of the slice (ADR-0132): what it still needs, the one choice it has, and the button; under it the bond followed
 * until it lets go (ADR-0140): what that still needs, and its button; and under that the repair carried until its plies and its
 * bond cannot hold the load (ADR-0141): a job the page starts and follows, with a second run on a finer mesh once it is done. */
function SolvePanel() {
  const { repair, answer, stale, working, problem, solve, solveStale, solveFollows, solving, solveProblem, cutFaces, setCutFaces, solveSlice, apiBaseUrl,
    bond, bondStale, following, bondProblem, bondNeeds, followBond, plies, pliesFiner, pliesSettle, pliesSettleAsked, pliesStale, carrying, pliesProblem, pliesNeeds, carryPlies,
    settlePlies } = useRepair();
  const canCarry = answer !== null && !stale && !problem && pliesNeeds !== null && pliesNeeds.length === 0;
  const carried = plies ? pliesLine(plies, pliesStale) : null;
  const finerSaid = plies && pliesFiner && !pliesStale ? pliesFinerLine(plies, pliesFiner) : null;
  const canCheck = canCarry && plies !== null && plies.state === "done" && plies.report !== null && !pliesStale && !pliesUnderWay(pliesFiner)
    && !pliesUnderWay(pliesSettle) && !pliesSettleAsked;
  // a break set the load (ADR-0141 amendment 6), or the mesh is coarse for the bond's crack (amendment 10): it can be settled on three meshes, the run one step finer and one two steps finer (amendment 7)
  const settling = pliesSettleAsked || pliesUnderWay(pliesSettle);
  const canSettle = canCarry && plies?.state === "done" && meshGives(plies.report) && !pliesStale;
  const settleSaid = pliesSettle && !pliesStale ? pliesSettleLine(pliesSettle) : null;
  const canFollow = answer !== null && !stale && !problem && bondNeeds !== null && bondNeeds.length === 0;
  const needs = answer && !stale ? answer.needs : [];
  const ready = answer !== null && !stale && !problem && needs.length === 0;
  const hand = problem ? "" : working || stale ? "Working the repair…" : answer?.report.lap.answer ? "Worked by hand." : answer ? "Described; no load is stated." : "";
  return (
    <StepPanel id="repair-solve" step={kindOf(repair) === "external" ? 7 : 8} title="Solve" open={false} note={solve && !solveStale ? "By hand and as a slice" : "By hand"}
      state={solve && !solveStale ? "pass" : answer && !stale && !problem ? "pass" : "none"} word="solved">
      <p className="studio-hint">The hand calculation is worked again on every change. The slice through the repair&apos;s middle is solved when you ask, in a few seconds.</p>
      {problem ? <p className="studio-alert" role="alert" data-testid="repair-problem">{problem}</p> : null}
      <p className="studio-status" role="status" data-testid="repair-status">{hand}</p>
      {kindOf(repair) === "flush" ? (
        <div className="studio-field wing-field">
          <label htmlFor="repair-cut-faces">Adhesive on the cut faces</label>
          <select id="repair-cut-faces" value={cutFaces} onChange={(e) => setCutFaces(e.target.value as "open" | "bonded")} data-testid="repair-cut-faces">
            <option value="open">Carries nothing</option>
            <option value="bonded">Bonded</option>
          </select>
          <span className="studio-hint">The upright faces of the cut are hard to bond well. Left carrying nothing, the ledges take all the load.</span>
        </div>
      ) : null}
      {needs.length ? <p className="studio-hint" data-testid="repair-needs">{needsWords(needs)}</p> : null}
      <div className="studio-buttons">
        <button type="button" className="studio-button studio-button-primary" disabled={!ready || solving || !apiBaseUrl} onClick={() => void solveSlice()} data-testid="repair-solve-button">
          {solving ? "Solving the slice…" : solve ? "Solve the slice again" : "Solve the slice"}
        </button>
      </div>
      {solveProblem ? <p className="studio-alert" role="alert" data-testid="repair-solve-problem">{solveProblem}</p> : null}
      {solve ? <p className="studio-status" role="status" data-testid="repair-solve-status">{solveFollows ? "Working the slice for this load…" : solveStale ? "The slice was solved for the repair as it was; it has changed since." : solve.headline}</p> : null}
      {bondNeeds !== null ? (
        <>
          <p className="studio-hint">Past the adhesive&apos;s elastic limit, the bond can be followed as it softens and parts, until it lets go: about ten seconds. It needs the bond&apos;s two strengths and two fracture energies, on the Adhesive step, and no load.</p>
          {bondNeeds.length && !stale ? <p className="studio-hint" data-testid="repair-bond-needs">{bondNeedsWords(bondNeeds)}</p> : null}
          <div className="studio-buttons">
            <button type="button" className="studio-button" disabled={!canFollow || following || !apiBaseUrl} onClick={() => void followBond()} data-testid="repair-bond-button">
              {following ? "Following the bond…" : bond ? "Follow the bond again" : "Follow the bond until it lets go"}
            </button>
          </div>
          {bondProblem ? <p className="studio-alert" role="alert" data-testid="repair-bond-problem">{bondProblem}</p> : null}
          {bond ? <p className="studio-status" role="status" data-testid="repair-bond-status">{bondStale ? "The bond was followed for the repair as it was; it has changed since."
            : `${bondWords(bond.report).headline}. ${bondWords(bond.report).short}`}</p> : null}
        </>
      ) : null}
      {pliesNeeds !== null ? (
        <>
          <p className="studio-hint">With the plies able to crack and break as well, the repair can be carried until its plies and its bond cannot hold the load: a few minutes, nine at most, and it goes on if you leave the page. It needs what following the bond needs and, for each ply material, its five strengths and four fracture energies.</p>
          {pliesNeeds.length && !stale ? <p className="studio-hint" data-testid="repair-plies-needs">{pliesNeedsWords(pliesNeeds)}</p> : null}
          <div className="studio-buttons">
            <button type="button" className="studio-button" disabled={!canCarry || carrying || pliesUnderWay(plies) || !apiBaseUrl} onClick={() => void carryPlies()} data-testid="repair-plies-button">
              {carrying || pliesUnderWay(plies) ? "Carrying the repair…" : plies ? "Carry the repair again" : "Carry the repair until it cannot hold the load"}
            </button>
            {canCheck ? (
              <button type="button" className="studio-button" disabled={carrying} onClick={() => void carryPlies(1)} data-testid="repair-plies-finer-button">
                {pliesFiner ? "Carry it on the finer mesh again" : "Carry it on a finer mesh"}
              </button>
            ) : null}
            {canSettle ? (
              <button type="button" className="studio-button" disabled={carrying || settling} onClick={() => void settlePlies()}
                data-testid="repair-plies-settle-button">
                {settling ? "Settling on three meshes…" : pliesSettle ? "Settle on three meshes again" : "Settle on three meshes"}
              </button>
            ) : null}
          </div>
          {canSettle && !pliesSettle && !settling ? <p className="studio-hint" data-testid="repair-plies-settle-offer">{SETTLE_OFFER}</p> : null}
          {pliesProblem ? <p className="studio-alert" role="alert" data-testid="repair-plies-problem">{pliesProblem}</p> : null}
          {carried ? <p className={carried.alert ? "studio-alert" : "studio-status"} role={carried.alert ? "alert" : "status"} data-testid="repair-plies-status" data-state={plies?.state}>{carried.text}</p> : null}
          {finerSaid ? <p className={finerSaid.alert ? "studio-alert" : "studio-status"} role={finerSaid.alert ? "alert" : "status"} data-testid="repair-plies-finer-status" data-state={pliesFiner?.state}>{finerSaid.text}</p> : null}
          {settleSaid ? <p className={settleSaid.alert ? "studio-alert" : "studio-status"} role={settleSaid.alert ? "alert" : "status"} data-testid="repair-plies-settle-status" data-state={pliesSettle?.state}>{settleSaid.text}</p>
            : pliesSettleAsked && !pliesStale ? <p className="studio-status" role="status" data-testid="repair-plies-settle-status" data-state="waiting">Settling on three meshes: the run on the finer mesh comes first…</p> : null}
        </>
      ) : null}
    </StepPanel>
  );
}

const SOLID_KINDS: readonly RegionKind[] = ["parent", "patch", "cover", "adhesive", "resin"];

/** The report and the solids for a CAD program: the report opens as a page laid out for paper; the STEP file is built on request,
 * from the description as it stands, by the fea package's shape builder. */
function OutputPanel() {
  const { apiBaseUrl, repair, answer, stale, problem } = useRepair();
  const { href } = useConversation();
  const [building, setBuilding] = useState(false);
  const [note, setNote] = useState("");
  const [shape, setShape] = useState<RepairShape | null>(null);
  async function build() {
    setBuilding(true); setNote("Building the solids…"); setShape(null);
    try {
      const found = await shapeRepair(apiBaseUrl, repair);
      const name = repairFileName(repair, "step");
      download(found.step, name, "application/step");
      setShape(found);
      setNote(`${name} saved: ${found.parts.parts.length} solids, in millimetres.`);
    } catch (error) {
      setNote(error instanceof StudioError ? error.message : "The solids could not be built.");
    } finally {
      setBuilding(false);
    }
  }
  const ready = answer !== null && !stale && !problem;
  return (
    <StepPanel id="repair-report" step={kindOf(repair) === "external" ? 8 : 9} title="Report and shape" note="PDF · STEP" open={false}>
      <p className="studio-hint">The report lays this repair out for paper: what it is, its slice, the hand calculation, the solved slice when there is one, and what the analysis is not. Print it or save it as a PDF from there.</p>
      <div className="studio-buttons">
        {ready ? <Link className="studio-button" href={href(`${REPAIR_HREF}/report`)} target="_blank" rel="noopener" data-testid="repair-report-link">Open the report</Link>
          : <button type="button" className="studio-button" disabled data-testid="repair-report-link">Open the report</button>}
        <button type="button" className="studio-button" onClick={() => void build()} disabled={!ready || building || !apiBaseUrl} data-testid="repair-step">Download STEP</button>
      </div>
      <p className="studio-hint">The STEP file holds every ply and the adhesive as a named solid, in millimetres. Any CAD program that reads STEP files opens it.</p>
      {note ? <p className="studio-status" role="status" data-testid="repair-step-note">{note}</p> : null}
      {shape ? (
        <table className="studio-table" data-testid="repair-solids">
          <thead><tr><th>Solids</th><th>Count</th><th>Volume, {unitText(shape.parts.units.volume)}</th></tr></thead>
          <tbody>{SOLID_KINDS.filter((kind) => shape.parts.volumes[kind] > 0).map((kind) => (
            <tr key={kind}><th scope="row">{PART_WORDS[kind]}</th><td>{shape.parts.parts.filter((p) => p.kind === kind).length}</td><td>{shown(shape.parts.volumes[kind], 5)}</td></tr>
          ))}</tbody>
        </table>
      ) : null}
    </StepPanel>
  );
}

/** How the panel is held under its load (ADR-0195): offered for a strip, the only repair a slice can follow as it bends, and kept in view
 * while a repair says it is gripped, so that a strip made round again can be held flat again. */
function PanelHeld() {
  const { repair, setValue } = useRepair();
  const held = panelHeld(repair);
  if (valueAt(repair, "patch.shape") !== "strip" && held === "flat") return null;
  return (
    <div className="studio-field wing-field">
      <label htmlFor="repair-panel-held">How the panel is held</label>
      <select id="repair-panel-held" value={held} onChange={(e) => {
        const ends = e.target.value === "ends";
        setValue("panel.held", ends ? "ends" : undefined);
        if (!ends) { setValue("panel.gauge", undefined); setValue("panel.gauge_face", undefined); } // a gauge reads a gripped strip only
      }} data-testid="repair-panel-held">
        {PANEL_HOLDS.map((h) => <option key={h.id} value={h.id}>{h.label}</option>)}
      </select>
      <span className="studio-hint">{PANEL_HOLDS.find((h) => h.id === held)?.detail}</span>
      {held === "ends" ? <PanelGauge /> : null}
    </div>
  );
}

/** A gripped strip's gauge (ADR-0196): its length, centred on the repair, and the face it reads, offered once a length is stated. */
function PanelGauge() {
  const { repair, setValue } = useRepair();
  const gauge = panelGauge(repair);
  return (
    <>
      <RepairNumber field={GAUGE_FIELD} />
      {gauge.length !== null ? (
        <div className="studio-field wing-field">
          <label htmlFor="repair-panel-gauge-face">Gauge face</label>
          <select id="repair-panel-gauge-face" value={gauge.face} onChange={(e) => setValue("panel.gauge_face", e.target.value === "front" ? "front" : undefined)}
            data-testid="repair-panel-gauge-face">
            {GAUGE_FACES.map((f) => <option key={f.id} value={f.id}>{f.label}</option>)}
          </select>
        </div>
      ) : null}
    </>
  );
}

/** What fills a flush repair's deepest step (ADR-0199): its patch plies, or a resin stated by its Young's modulus and Poisson's ratio. */
function PocketFields() {
  const { repair, replace } = useRepair();
  const fill = pocketFill(repair);
  return (
    <>
      <div className="studio-field wing-field">
        <label htmlFor="repair-pocket-fill">Deepest step filled with</label>
        <select id="repair-pocket-fill" value={fill} onChange={(e) => replace(withPocket(repair, e.target.value === "resin" ? "resin" : "patch"))}
          data-testid="repair-pocket-fill">
          {POCKET_FILLS.map((f) => <option key={f.id} value={f.id}>{f.label}</option>)}
        </select>
        <span className="studio-hint">{POCKET_FILLS.find((f) => f.id === fill)?.detail}</span>
      </div>
      {fill === "resin" ? <Fields fields={POCKET_FIELDS} /> : null}
    </>
  );
}

/** Where the patch's plies may part from each other when the repair is carried until it cannot hold the load (ADR-0200), and the law
 * between them, stated in full. */
function DelaminationFields() {
  const { repair, replace } = useRepair();
  const between = delaminationPlace(repair);
  return (
    <>
      <div className="studio-field wing-field">
        <label htmlFor="repair-delamination">Plies may part from each other</label>
        <select id="repair-delamination" value={between}
          onChange={(e) => replace(withDelamination(repair, e.target.value === "plies" ? "plies" : e.target.value === "groups" ? "groups" : "none"))}
          data-testid="repair-delamination">
          {DELAMINATION_PLACES.map((d) => <option key={d.id} value={d.id}>{d.label}</option>)}
        </select>
        <span className="studio-hint">{DELAMINATION_PLACES.find((d) => d.id === between)?.detail}</span>
      </div>
      {between !== "none" ? <Fields fields={DELAMINATION_FIELDS} /> : null}
    </>
  );
}

/** The model tree of the repair's page (ADR-0135), short enough to read at once (ADR-0227 amendment 4): the load and the plies stay open, and
 * every other step is folded under a line that keeps its value in view, or says what is still to be given. */
export function RepairRail() {
  const { repair, answer } = useRepair();
  const kind = kindOf(repair);
  const units = REPAIR_UNIT_LABELS[unitsOf(repair)];
  const patchMode = materialMode(repair, "patch");
  const next = kind === "external" ? 5 : 6; // the adhesive's step: a patch bonded on top has no cover plies
  const at = (path: string) => valueAt(repair, path);
  const sized = (path: string) => { const v = at(path); return typeof v === "number" ? shown(v, 6) : null; };
  const [long, wide, count] = [sized("panel.length"), sized("panel.width"), at("steps.count")];
  const shape = [long && wide ? `${long} × ${wide} ${units.length}` : null, typeof count === "number" ? `${count} ${count === 1 ? "step" : "steps"}` : null].filter(Boolean).join(", ");
  const missing = <span className="ws-missing">not given</span>;
  const thick = sized("adhesive.thickness"), yields = sized("adhesive.shear_strength");
  return (
    <div className="studio-form ws-rail-panels" data-testid="repair-rail">
      <RepairFilePanel />
      <StepPanel id="repair-loads" step={2} title="Load" note={at("applied.load") !== undefined ? `${textOf(at("applied.load"))} ${units.load}` : "No load"}>
        <Fields fields={PANEL_FIELDS.filter((f) => f.path === "applied.load")} />
        <LoadSlider />
        <p className="studio-hint">The load is tension along the panel&apos;s length, per unit of its width, far from the repair.</p>
        <PanelHeld />
      </StepPanel>
      <StepPanel id="repair-laminate" step={3} title="Plies" note={answer ? String(answer.report.regions.filter((g) => g.angle !== null).length) : layupText(at("parent.layup"))}>
        <PlyList />
        <RepairNumber field={{ path: "parent.layup", label: "Layup", unit: "deg", list: true, hint: "From the bottom face up. The repair is made from the top face." }} />
        <MaterialFields table="parent" />
      </StepPanel>
      <StepPanel id="repair-damage" step={4} title="Shape" open={false} note={shape || missing}>
        <RepairFromCad />
      </StepPanel>
      <StepPanel id="repair-patch" step={5} title="Patch" open={false}
        note={at("patch.layup") !== undefined ? layupText(at("patch.layup")) : kind === "external" ? missing : "The plies removed"}>
        {kind === "external" ? <Fields fields={EXTERNAL_PATCH_FIELDS.filter((f) => f.path === "patch.layup")} /> : <RepairNumber field={FLUSH_PATCH_FIELD} />}
        <MaterialFields table="patch" />
        {kind === "flush" ? <PocketFields /> : null}
        <DelaminationFields />
        {kind === "flush" && patchMode !== "laminate" ? <p className="studio-hint">A flush patch&apos;s plies must be as thick as the laminate&apos;s: each group fills the step cut for it.</p> : null}
      </StepPanel>
      {kind === "flush" ? (
        <StepPanel id="repair-cover" step={6} title="Cover plies" open={false} note={at("cover.layup") !== undefined ? layupText(at("cover.layup")) : "None"}>
          <CoverFields />
        </StepPanel>
      ) : null}
      <StepPanel id="repair-adhesive" step={next + 1} title="Adhesive" open={false} note={yields ? `Yields at ${yields} ${units.stress}` : thick ? `${thick} ${units.length}` : missing}>
        <Fields fields={ADHESIVE_FIELDS.filter((f) => f.path !== "adhesive.thickness")} />
        <p className="studio-hint">The bondline&apos;s thickness is a size of the shape, set in CAD.</p>
      </StepPanel>
      <SolvePanel />
      <OutputPanel />
    </div>
  );
}
