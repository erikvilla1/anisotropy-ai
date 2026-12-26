"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import {
  AERO_FIELDS, AILERON_FIELDS, DESIGN_RULE_FIELDS, ENVELOPE_FIELDS, EXAMPLE_WING, GUST_FACTOR_FIELDS, GUST_SPEED_FIELDS, OWN_MATERIAL_FIELDS, OWN_MATERIAL_KEYS,
  feProgress, hasRibs, newSparCaps, newZone, readNumber, readNumbers, ruleTitle, shown, SPAR_CAP_FIELDS, spanWords, SPEED_FIELDS, unitLabel, unitsOf, unitText, valueAt,
  WING_CORES, WING_MATERIALS, wingFileName, wingToml, withZones, zonesOf, type WingDescription, type WingField, type WingPart, type WingRule, type WingShape,
  type WingValue, type WingZone, type ZonedPart, STRENGTH_LABELS, strengthWords, type WingMaterialShown,
} from "@/lib/wing";
import { shapeWing, StudioError } from "@/lib/studio-api";
import { WING_CAD_HREF } from "@/lib/workspaces";
import { useWing } from "./wing-context";
import { WingHistoryPanel } from "./wing-history";
import { ReportPanel } from "./report-row";
import { StepPanel } from "./panels/step-panel";
import { stretchWords } from "@/lib/wing-proposal";

const CRITERIA = [
  { id: "max_stress", label: "Maximum stress" }, { id: "max_strain", label: "Maximum strain" },
  { id: "tsai_hill", label: "Tsai-Hill" }, { id: "tsai_wu", label: "Tsai-Wu" },
];

function idOf(path: string): string { return `wing-${path.replace(/\./g, "-")}`; }

function textOf(value: WingValue | undefined): string {
  if (value === undefined) return "";
  if (Array.isArray(value)) return value.map((v) => String(v)).join(", ");
  return String(value);
}

/** One value of the description: typed as text, written to the description as soon as it reads as a number (or a list of them);
 * emptied, an optional value leaves the description. The text stays as typed while it does not read, with a note under it. */
function WingNumber({ field }: { field: WingField }) {
  const { wing, revision, setValue } = useWing();
  const value = valueAt(wing, field.path);
  const [text, setText] = useState(textOf(value));
  const [bad, setBad] = useState("");
  const shownRevision = useRef(revision);
  useEffect(() => { // a replaced description (a file, the example) shows its own values
    if (shownRevision.current === revision) return;
    shownRevision.current = revision;
    setText(textOf(valueAt(wing, field.path))); setBad("");
  }, [revision, wing, field.path]);
  const id = idOf(field.path);
  const unit = unitLabel(wing, field.unit);
  function typed(next: string) {
    setText(next);
    if (!next.trim()) {
      setBad(field.optional ? "" : "Needs a value.");
      if (field.optional) setValue(field.path, undefined);
      return;
    }
    const read = field.list ? readNumbers(next) : readNumber(next);
    if (read === null) { setBad(field.list ? "Numbers separated by commas." : "Not a number."); return; }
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
    </div>
  );
}

/** Fields two to a row: a value, its unit and its hint stay together in one cell. */
function Fields({ fields }: { fields: readonly WingField[] }) {
  return <div className="wing-grid">{fields.map((f) => <WingNumber key={f.path} field={f} />)}</div>;
}

/** A plain text value, such as the wing's title or a typed material's name. */
function WingText({ path, label }: { path: string; label: string }) {
  const { wing, setValue } = useWing();
  const id = idOf(path);
  return (
    <div className="studio-field wing-field">
      <label htmlFor={id}>{label}</label>
      <input id={id} type="text" autoComplete="off" value={textOf(valueAt(wing, path))} onChange={(e) => setValue(path, e.target.value)} data-testid={id} />
    </div>
  );
}

function WingChoice({ path, label, options, hint }: { path: string; label: string; options: { id: string; label: string }[]; hint?: string }) {
  const { wing, setValue } = useWing();
  const id = idOf(path);
  return (
    <div className="studio-field wing-field">
      <label htmlFor={id}>{label}</label>
      <select id={id} value={textOf(valueAt(wing, path))} onChange={(e) => setValue(path, e.target.value)} data-testid={id}>
        {options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
      </select>
      {hint ? <span className="studio-hint">{hint}</span> : null}
    </div>
  );
}

/** The wing as a whole: where it comes from, its name, and its file. */
/** Hands the browser a file to save, made from text. */
function download(text: string, name: string, type: string) {
  const blob = new Blob([text], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url; link.download = name;
  document.body.appendChild(link); link.click(); link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function WingFilePanel() {
  const { wing, replace, openFile } = useWing();
  const [note, setNote] = useState("");
  const input = useRef<HTMLInputElement>(null);
  async function opened(file: File | undefined) {
    if (!file) return;
    setNote(`Reading ${file.name}…`);
    const refused = await openFile(await file.text());
    setNote(refused ? `${file.name} was not opened: ${refused}` : `${file.name} opened.`);
    if (input.current) input.current.value = "";
  }
  function save() { download(wingToml(wing), wingFileName(wing), "application/toml"); }
  const units = unitsOf(wing);
  return (
    <StepPanel id="wing" step={1} title="Wing" open={false} note={units === "US" ? "in · lb" : "m · N"}>
      <WingText path="title" label="Name" />
      <p className="studio-hint">Values are in {units === "US" ? "inches, pounds and feet of altitude" : "metres, newtons and millimetres for thicknesses"}, as the wing file states them. Speeds are in {textOf(valueAt(wing, "envelope.speed_unit"))}.</p>
      <div className="studio-buttons">
        <button type="button" className="studio-button" onClick={() => { replace(EXAMPLE_WING); setNote("The example wing."); }} data-testid="wing-example">Start from the example</button>
        <button type="button" className="studio-button" onClick={() => input.current?.click()} data-testid="wing-open">Open a wing file</button>
        <button type="button" className="studio-button" onClick={save} data-testid="wing-save">Save the wing file</button>
        <input ref={input} type="file" accept=".toml,text/plain" hidden onChange={(e) => void opened(e.target.files?.[0])} data-testid="wing-file" />
      </div>
      {note ? <p className="studio-status" role="status" data-testid="wing-file-note">{note}</p> : null}
    </StepPanel>
  );
}

function MaterialPanel() {
  const { wing, replace, setValue, answer } = useWing();
  const library = valueAt(wing, "material.library");
  const own = library === undefined;
  const bases = WING_MATERIALS.find((m) => m.id === library)?.bases ?? ["mean"];
  const basis = String(valueAt(wing, "material.strengths") ?? "mean");
  // a library material is picked with its B-basis strengths where the library holds them (ADR-0126)
  function pick(id: string) {
    const offers = WING_MATERIALS.find((m) => m.id === id)?.bases ?? [];
    const material: WingDescription = id ? { library: id, ...(offers.includes("B-basis") ? { strengths: "B-basis" } : {}) }
      : Object.fromEntries(OWN_MATERIAL_KEYS.map((k) => [k, k === "name" ? "My material" : 0])) as WingDescription;
    replace({ ...wing, material });
  }
  const used = answer?.report.material;
  return (
    <StepPanel id="wing-material" step={3} title="Material" open={false} note={own ? String(valueAt(wing, "material.name") ?? "typed") : WING_MATERIALS.find((m) => m.id === library)?.name ?? String(library)}>
      <div className="studio-field wing-field">
        <label htmlFor="wing-material-library">Ply material</label>
        <select id="wing-material-library" value={own ? "" : String(library)} onChange={(e) => pick(e.target.value)} data-testid="wing-material-library">
          {WING_MATERIALS.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          <option value="">My own values</option>
        </select>
        <span className="studio-hint">A library material brings its ply thickness, density and strengths with their sources.</span>
      </div>
      {!own && bases.length > 1 ? (
        <div className="studio-field wing-field">
          <label htmlFor="wing-material-strengths">Strengths</label>
          <select id="wing-material-strengths" value={basis} data-testid="wing-material-strengths"
            onChange={(e) => setValue("material.strengths", e.target.value === "mean" ? undefined : e.target.value)}>
            {bases.includes("B-basis") ? <option value="B-basis">B-basis, for design</option> : null}
            <option value="mean">Test means</option>
          </select>
          <span className="studio-hint">B-basis: a value 90 % of the material exceeds, with 95 % confidence. The margins use the strengths chosen here.</span>
        </div>
      ) : null}
      {!own && used && used.strength_basis !== "typed" ? <StrengthsUsed material={used} unit={unitText(answer!.report.units.stress)} /> : null}
      {own ? <><WingText path="material.name" label="Material name" /><Fields fields={OWN_MATERIAL_FIELDS} /></> : null}
    </StepPanel>
  );
}

/** The strengths the last answer's margins used, each with its basis and the page of its report (ADR-0126). */
function StrengthsUsed({ material, unit }: { material: WingMaterialShown; unit: string }) {
  return (
    <div className="wing-strengths" data-testid="wing-strengths">
      <p className="studio-muted">The margins use {strengthWords(material)}{material.source ? <>, from {material.source}</> : null}.</p>
      <table className="wing-table">
        <thead><tr><th>Strength</th><th>{unit}</th><th>Basis</th><th>Page</th></tr></thead>
        <tbody>
          {material.strengths.map((row) => (
            <tr key={row.role} data-role={row.role}>
              <td>{STRENGTH_LABELS[row.role] ?? row.role}</td><td>{shown(row.value, 4)}</td><td style={{ whiteSpace: "nowrap" }}>{row.basis ?? "–"}</td>
              <td>{row.url && row.page ? <a href={row.url} target="_blank" rel="noreferrer">p. {row.page}</a> : "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {material.estimates.length ? <p className="studio-hint">{material.estimates.map((r) => STRENGTH_LABELS[r] ?? r).join(" and ")}: B-estimates. The report recommends no B-basis value for {material.estimates.length === 1 ? "it" : "them"}, so the estimate from its own table is used.</p> : null}
    </div>
  );
}

/** The changes of plies proposed on a part and not approved (ADR-0191 amendment 3), dashed in the part's own rows: who proposes what,
 * over which stretch. They change nothing here: the stage's card in the chat approves them. */
function ProposedRows({ part }: { part: string }) {
  const { proposals } = useWing();
  const mine = proposals.filter((p) => p.part === part);
  if (!mine.length) return null;
  return (
    <div className="wing-proposed" data-testid={`wing-proposed-${part}`}>
      {mine.map((p, k) => (
        <p key={k}><span className="wing-proposed-agent">{p.agent}</span> <span>{stretchWords(p.start, p.end).replace(/^./, (c) => c.toUpperCase())}</span>
          <strong>{p.change}</strong><em>Proposed, not applied</em></p>
      ))}
    </div>
  );
}

/** A layup: the half stack and, for a sandwich, the core between its halves. */
function LayupFields({ member, title }: { member: "skin" | "spar" | "rib"; title: string }) {
  const { wing, setValue, replace } = useWing();
  const core = valueAt(wing, `${member}.core`);
  const density = valueAt(wing, `${member}.core_density`);
  const thickness = valueAt(wing, `${member}.core_thickness`);
  const choice = typeof core === "string" ? core : density !== undefined ? "own" : "";
  function pickCore(id: string) {
    const table = { ...(valueAt(wing, member) as WingDescription) };
    for (const key of ["core", "core_density", "core_modulus", "core_shear_modulus", "core_shear_strength"]) delete table[key];
    if (id === "") delete table.core_thickness;
    else {
      if (table.core_thickness === undefined) table.core_thickness = unitsOf(wing) === "US" ? 0.25 : 6;
      if (id === "own") table.core_density = 0;
      else table.core = id;
    }
    replace({ ...wing, [member]: table });
  }
  return (
    <fieldset className="wing-fieldset" data-testid={`wing-${member}`}>
      <legend>{title}</legend>
      <WingNumber field={{ path: `${member}.half_stack`, label: "Half stack", hint: "Degrees from the span, outside ply first; the other half mirrors it", list: true, unit: "deg" }} />
      <div className="studio-field wing-field">
        <label htmlFor={idOf(`${member}.core-choice`)}>Core</label>
        <select id={idOf(`${member}.core-choice`)} value={choice} onChange={(e) => pickCore(e.target.value)}>
          <option value="">None: plies only</option>
          {WING_CORES.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          <option value="own">My own core</option>
        </select>
      </div>
      {choice ? <WingNumber field={{ path: `${member}.core_thickness`, label: "Core thickness", unit: "thickness" }} /> : null}
      {choice === "own" ? <WingNumber field={{ path: `${member}.core_density`, label: "Core density", unit: "density", hint: "For its weight" }} /> : null}
      {choice === "own" ? (
        <>
          <WingNumber field={{ path: `${member}.core_shear_modulus`, label: "Core shear modulus", unit: "stress", optional: true, hint: "Its softness lowers the panels' buckling load; give it with the modulus below" }} />
          <WingNumber field={{ path: `${member}.core_modulus`, label: "Core modulus through the thickness", unit: "stress", optional: true }} />
          <WingNumber field={{ path: `${member}.core_shear_strength`, label: "Core shear strength", unit: "stress", optional: true, hint: "For the finite element check of the core" }} />
        </>
      ) : null}
      {thickness !== undefined && !choice ? <button type="button" className="studio-text-button" onClick={() => setValue(`${member}.core_thickness`, undefined)}>Remove the core thickness</button> : null}
      {member === "rib" ? null : <ZonesFields part={member} />}
      <ProposedRows part={member} />
      <LayupRules member={member} />
    </fieldset>
  );
}

/** The spar caps (ADR-0125): a strip of each skin centred on each web, its width per spar and its own half stack, which may change
 * along the span in zones. A wing without caps offers to add them. */
function SparCapFields() {
  const { wing, replace } = useWing();
  const caps = valueAt(wing, "spar_caps");
  if (caps === undefined) {
    return (
      <fieldset className="wing-fieldset" data-testid="wing-spar_caps">
        <legend>Spar caps</legend>
        <p className="studio-hint">A strip of each skin over each web with plies of its own, usually more at 0°, to carry the bending.</p>
        <button type="button" className="studio-text-button" onClick={() => replace({ ...wing, spar_caps: newSparCaps(wing) })} data-testid="wing-add-caps">
          Add spar caps
        </button>
      </fieldset>
    );
  }
  function remove() {
    const next = { ...wing };
    delete next.spar_caps;
    replace(next);
  }
  return (
    <fieldset className="wing-fieldset" data-testid="wing-spar_caps">
      <legend>Spar caps</legend>
      <div className="wing-grid">{SPAR_CAP_FIELDS.map((f) => <WingNumber key={f.path} field={f} />)}</div>
      <WingNumber field={{ path: "spar_caps.half_stack", label: "Half stack", hint: "The cap's plies in place of the skin's, outside ply first; solid, no core", list: true, unit: "deg" }} />
      <ZonesFields part="spar_caps" />
      <ProposedRows part="spar_caps" />
      <button type="button" className="studio-text-button" onClick={remove} data-testid="wing-remove-caps">Remove the spar caps</button>
      <LayupRules member="cap" />
    </fieldset>
  );
}

/** A part's zones along the span (ADR-0125): each a stretch from root to tip, in % of the half span, with its own half stack. Outside
 * its zones the part has its own half stack. Where a zone starts or ends, plies end: a ply drop, judged by the design rules. */
function ZonesFields({ part }: { part: ZonedPart }) {
  const { wing, replace } = useWing();
  const zones = zonesOf(wing, part);
  return (
    <div className="wing-zones" data-testid={`wing-zones-${part}`}>
      {zones.map((zone, k) => <ZoneRow key={k} part={part} index={k} zone={zone} />)}
      <button type="button" className="studio-text-button" data-testid={`wing-add-zone-${part}`}
        onClick={() => replace(withZones(wing, part, [...zones, newZone(wing, part)]))}>
        {zones.length ? "Add another zone" : "Change the plies along the span"}
      </button>
    </div>
  );
}

function ZoneRow({ part, index, zone }: { part: ZonedPart; index: number; zone: WingZone }) {
  const { wing, revision, setValue, replace } = useWing();
  const textsOf = (z: WingZone) => ({ start: String(Number((100 * z.start).toFixed(2))), end: String(Number((100 * z.end).toFixed(2))), half_stack: z.half_stack.join(", ") });
  const [texts, setTexts] = useState(textsOf(zone));
  const [bad, setBad] = useState("");
  const shownRevision = useRef(revision);
  useEffect(() => {
    if (shownRevision.current === revision) return;
    shownRevision.current = revision;
    setTexts(textsOf(zone)); setBad("");
  }, [revision, zone]);
  const id = `wing-${part}-zone-${index}`;
  function typed(key: "start" | "end" | "half_stack", text: string) {
    const next = { ...texts, [key]: text };
    setTexts(next);
    const start = readNumber(next.start), end = readNumber(next.end), stack = readNumbers(next.half_stack);
    if (start === null || end === null) { setBad("From and to are percentages of the half span."); return; }
    if (stack === null) { setBad("Numbers separated by commas."); return; }
    setBad("");
    const zones = zonesOf(wing, part).map((z, k) => (k === index ? { start: start / 100, end: end / 100, half_stack: stack } : z));
    setValue(`${part}.zones`, zones as unknown as WingValue);
  }
  function remove() {
    replace(withZones(wing, part, zonesOf(wing, part).filter((_, k) => k !== index)));
  }
  return (
    <div className="wing-zone" data-testid={id}>
      <span className="wing-zone-head">Zone {index + 1}<button type="button" className="studio-text-button" onClick={remove} data-testid={`${id}-remove`}>Remove</button></span>
      <div className="wing-grid">
        {(["start", "end"] as const).map((key) => (
          <div key={key} className="studio-field wing-field">
            <label htmlFor={`${id}-${key}`}>{key === "start" ? "From" : "To"}</label>
            <span className="wing-input">
              <input id={`${id}-${key}`} type="text" inputMode="decimal" autoComplete="off" value={texts[key]} onChange={(e) => typed(key, e.target.value)} data-testid={`${id}-${key}`} />
              <span className="wing-unit">{unitLabel(wing, "span")}</span>
            </span>
          </div>
        ))}
      </div>
      <div className="studio-field wing-field">
        <label htmlFor={`${id}-half_stack`}>Half stack</label>
        <span className="wing-input">
          <input id={`${id}-half_stack`} type="text" autoComplete="off" value={texts.half_stack} onChange={(e) => typed("half_stack", e.target.value)} data-testid={`${id}-half_stack`} />
          <span className="wing-unit">°</span>
        </span>
        {bad ? <span className="studio-hint wing-bad" role="alert">{bad}</span> : <span className="studio-hint">0 % is the root, 100 % the tip</span>}
      </div>
    </div>
  );
}

/** The design rules of one part as the engine judged them (ADR-0123): each rule met or a warning, the sentence that says why, and
 * where the rule comes from. A warning changes no margin. A part whose plies change along the span has its rules for each stretch
 * and at each change, a ply drop (ADR-0125), each group under where it holds. */
function LayupRules({ member }: { member: WingPart }) {
  const { answer } = useWing();
  if (!answer?.report.rules) return null;
  const rules = answer.report.rules.filter((r) => r.part === member);
  if (!rules.length) return null;
  const pct = (v: number) => `${Number((100 * v).toFixed(1))}`;
  const groups: { key: string; heading: string; rules: WingRule[] }[] = [];
  for (const r of rules) {
    const key = r.span ? `${pct(r.span[0])}-${pct(r.span[1])}` : `at-${pct(r.at ?? 0)}`;
    const heading = r.span ? `From ${spanWords(r.span[0], r.span[1])}` : `Ply drop at ${pct(r.at ?? 0)} % of the span`;
    const group = groups.find((g) => g.key === key);
    if (group) group.rules.push(r);
    else groups.push({ key, heading, rules: [r] });
  }
  const single = groups.length === 1;
  return (
    <div className="wing-rule-groups" data-testid={`wing-rules-${member}`}>
      {groups.map((g) => (
        <div key={g.key} data-testid={single ? undefined : `wing-rules-${member}-${g.key}`}>
          {single ? null : <p className="wing-rules-where">{g.heading}</p>}
          <ul className="wing-rules">
            {g.rules.map((r) => (
              <li key={r.rule} data-testid={single ? `wing-rule-${member}-${r.rule}` : `wing-rule-${member}-${g.key}-${r.rule}`} data-met={r.met}>
                <span className="wing-rule-head">
                  <span className={`studio-badge studio-badge-${r.met ? "pass" : "warn"}`}>{r.met ? "met" : "warning"}</span>
                  <span className="wing-rule-title">{ruleTitle(r.rule, answer.report.rule_limits)}</span>
                </span>
                <span className="wing-rule-words">{r.words}</span>
                <span className="wing-rule-source">{r.source}</span>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

/** The Layup step's badge: a warning while any rule is not met, "rules met" once every one is. */
function useRulesState(): { state: "pass" | "warn" | "none"; note: string } {
  const { answer, stale } = useWing();
  const rules = answer?.report.rules;
  if (!rules?.length || stale) return { state: "none", note: "" };
  const unmet = rules.filter((r) => !r.met).length;
  return unmet ? { state: "warn", note: `${unmet} design rule${unmet === 1 ? "" : "s"} not met` } : { state: "pass", note: "" };
}

function LoadsPanel() {
  const { wing, replace } = useWing();
  const gust = valueAt(wing, "envelope.gust");
  const gustKind = gust === undefined ? "" : valueAt(wing, "envelope.gust.cruise_gust_speed") !== undefined || valueAt(wing, "envelope.gust.dive_gust_speed") !== undefined ? "speeds" : "factors";
  const aileron = valueAt(wing, "envelope.aileron");
  const envelope = valueAt(wing, "envelope") as WingDescription;
  function setEnvelope(next: WingDescription) { replace({ ...wing, envelope: next }); }
  function pickGust(kind: string) {
    const next = { ...envelope };
    delete next.gust;
    const blank = (fields: readonly WingField[]) => Object.fromEntries(fields.map((f) => [f.path.split(".").pop() as string, 0]));
    if (kind === "speeds") next.gust = blank(GUST_SPEED_FIELDS);
    if (kind === "factors") next.gust = blank(GUST_FACTOR_FIELDS);
    setEnvelope(next);
  }
  function toggleAileron() {
    const next = { ...envelope };
    if (aileron !== undefined) delete next.aileron;
    else next.aileron = Object.fromEntries(AILERON_FIELDS.map((f) => [f.path.split(".").pop() as string, 0]));
    setEnvelope(next);
  }
  return (
    <StepPanel id="wing-loads" step={6} title="Loads" note="17 flight cases at each altitude">
      <p className="studio-hint">Level flight, the four maneuver corners, gusts and rolls, from these values. A case whose speed or gust is missing is left out and listed with what it needs.</p>
      <Fields fields={ENVELOPE_FIELDS} />
      <WingChoice path="envelope.criterion" label="Failure criterion" options={CRITERIA} />
      <WingChoice path="envelope.airspeed" label="Speeds are" options={[{ id: "equivalent", label: "Equivalent airspeeds" }, { id: "true", label: "True airspeeds" }]} />
      <fieldset className="wing-fieldset"><legend>Speeds</legend><Fields fields={SPEED_FIELDS} /></fieldset>
      <fieldset className="wing-fieldset" data-testid="wing-gust">
        <legend>Gusts</legend>
        <div className="studio-field wing-field">
          <label htmlFor="wing-gust-kind">Given as</label>
          <select id="wing-gust-kind" value={gustKind} onChange={(e) => pickGust(e.target.value)}>
            <option value="">No gust cases</option>
            <option value="speeds">Gust speeds (the formula finds the load factors)</option>
            <option value="factors">Load factors</option>
          </select>
        </div>
        {gustKind === "speeds" ? <Fields fields={GUST_SPEED_FIELDS} /> : gustKind === "factors" ? <Fields fields={GUST_FACTOR_FIELDS} /> : null}
      </fieldset>
      <fieldset className="wing-fieldset" data-testid="wing-aileron">
        <legend>Aileron</legend>
        {aileron !== undefined ? <Fields fields={AILERON_FIELDS} /> : <p className="studio-hint">Without one the roll cases and aileron reversal are left out.</p>}
        <button type="button" className="studio-text-button" onClick={toggleAileron} data-testid="wing-aileron-toggle">{aileron !== undefined ? "Remove the aileron" : "+ Add an aileron"}</button>
      </fieldset>
    </StepPanel>
  );
}

/** The left column of the wing workspace (ADR-0118): the description's tables as the steps of an FEA setup, in the general words of
 * the model tree (ADR-0111). Every change is worked at once; the Solve step says how the last calculation went. */
/** The wing's finite element check (ADR-0117, ADR-0119): started on request, in the background like a coupon run, from the description as
 * it stands; its stage shows here and its answer in the centre. Opening the panel starts a machine on the hosted tier, so the check does
 * not wait for one. */
function FeCheckPanel() {
  const { feCheck, feCheckStale, feProblem, startFeCheck, wakeChecks, problem, apiBaseUrl } = useWing();
  const [starting, setStarting] = useState(false);
  const running = feCheck !== null && (feCheck.state === "queued" || feCheck.state === "running");
  const done = feCheck?.state === "done" && feCheck.report !== null;
  async function start() {
    setStarting(true);
    try { await startFeCheck(); } finally { setStarting(false); }
  }
  const status = feProblem || (feCheck ? feProgress(feCheck) + (done && feCheckStale ? " The wing has changed since; check it again to see the change." : "") : "");
  return (
    <StepPanel id="wing-fe" step={9} title="Finite element check" open={false}
      state={done && !feCheckStale ? "pass" : "none"} word="checked" onToggle={(open) => { if (open) wakeChecks(); }}>
      <p className="studio-hint">Solves the wing&apos;s finite element model under every flight case that runs and for its first vibration modes, and sets it
        beside the hand calculation. The skins count between the spars, as the hand calculation counts them. It runs in the background; keep working meanwhile.</p>
      <div className="studio-buttons">
        <button type="button" className="studio-button" onClick={() => void start()} disabled={starting || running || Boolean(problem) || !apiBaseUrl}
          data-testid="wing-fe-start">{done || feCheck?.state === "stopped" || feCheck?.state === "refused" ? "Check again" : "Check with the finite element model"}</button>
      </div>
      {status ? <p className={feProblem || feCheck?.state === "refused" || feCheck?.state === "stopped" ? "studio-alert" : "studio-status"}
        role={feProblem ? "alert" : "status"} data-testid="wing-fe-status">{status}</p> : null}
    </StepPanel>
  );
}

/** The wing's shape for a CAD program (ADR-0116, ADR-0118): built on request, from the description as it stands, by the engine's
 * reading and the fea package's shape builder; the page saves the STEP file and lists each part's thickness, which a STEP file
 * cannot hold. */
function ShapePanel() {
  const { apiBaseUrl, wing } = useWing();
  const [building, setBuilding] = useState(false);
  const [note, setNote] = useState("");
  const [shape, setShape] = useState<WingShape | null>(null);
  async function build() {
    setBuilding(true); setNote("Building the shape…"); setShape(null);
    try {
      const found = await shapeWing(apiBaseUrl, { wing });
      const name = wingFileName(wing, "step");
      download(found.step, name, "application/step");
      setShape(found);
      setNote(`${name} saved: ${found.parts.parts.length} parts, in millimetres.`);
    } catch (error) {
      setNote(error instanceof StudioError ? error.message : "The shape could not be built.");
    } finally {
      setBuilding(false);
    }
  }
  const table = shape?.parts;
  const offsets = table ? table.parts.some((p) => (p.offset ?? 0) !== 0) : false;
  return (
    <StepPanel id="wing-shape" step={10} title="Shape for CAD" note="STEP" open={false}>
      <p className="studio-hint">The skins, spar caps, spar webs and ribs as surfaces, every part named and cut where its layup changes, in millimetres. Any CAD program that reads STEP files opens it.</p>
      <div className="studio-buttons">
        <button type="button" className="studio-button" onClick={() => void build()} disabled={building || !apiBaseUrl} data-testid="wing-step">Download STEP</button>
      </div>
      {note ? <p className="studio-status" role="status" data-testid="wing-step-note">{note}</p> : null}
      {table ? (
        <>
          <p className="studio-hint" data-testid="wing-parts-hint">{offsets
            ? "A STEP file holds no thickness. The skin and cap faces lie on one surface: in the CAD program, move each part inward by its offset (outward when it is negative), then thicken it on both sides, half on each side, to the whole thickness below."
            : "A STEP file holds no thickness. In the CAD program, thicken each part on both sides of its surface, half on each side, to the whole thickness below."}</p>
          <table className="studio-table" data-testid="wing-parts">
            <thead><tr><th>Part</th><th>Thickness, {unitText(table.units.thickness)}</th>{offsets ? <th>Offset inward, {unitText(table.units.thickness)}</th> : null}<th>Mass, {unitText(table.units.mass)}</th></tr></thead>
            <tbody>{table.parts.map((p) => <tr key={p.name}><td>{p.name}</td><td>{p.thickness === null ? "not given" : shown(p.thickness, 4)}</td>{offsets ? <td>{shown(p.offset ?? 0, 3)}</td> : null}<td>{shown(p.mass, 3)}</td></tr>)}</tbody>
            {table.mass !== null ? <tfoot><tr><td>Whole wing, one side</td><td />{offsets ? <td /> : null}<td>{shown(table.mass, 3)}</td></tr></tfoot> : null}
          </table>
          <p className="studio-hint">The skins here run round the whole airfoil, so this mass is more than the hand calculation&apos;s, which counts the box between the spars.</p>
        </>
      ) : null}
    </StepPanel>
  );
}

/** The wing's Geometry on its FEA page once its shape is CAD's (ADR-0156): the sizes as the wing file holds them, read here, and Edit in
 * CAD, which opens CAD on this same wing. Nothing here changes a size: a shape is changed in CAD, shown over the wing and applied there. */
function WingFromCad() {
  const { wing } = useWing();
  const unit = unitLabel(wing, "length");
  const airfoil = valueAt(wing, "geometry.airfoil");
  const ribs = valueAt(wing, "geometry.ribs");
  const spacing = valueAt(wing, "geometry.rib_spacing");
  const rows: [string, string, string][] = [
    ["half_span", "Half span", `${textOf(valueAt(wing, "geometry.half_span"))} ${unit}`],
    ["chord", "Chord", `${textOf(valueAt(wing, "geometry.chord"))} ${unit}`],
    ["airfoil", "Airfoil", typeof airfoil === "string" ? airfoil.toUpperCase().replace("-", " ")
      : airfoil && typeof airfoil === "object" && !Array.isArray(airfoil) ? `${String(airfoil.name ?? "points")}, points from the wing file` : "–"],
    ["front_spar", "Front spar", `${textOf(valueAt(wing, "geometry.front_spar"))} of the chord`],
    ["rear_spar", "Rear spar", `${textOf(valueAt(wing, "geometry.rear_spar"))} of the chord`],
    ["ribs", "Ribs", spacing !== undefined ? `every ${textOf(spacing)} ${unit}` : Array.isArray(ribs) ? `${ribs.length}, placed one by one` : "none"],
  ];
  return (
    <div className="ws-from-cad" data-testid="wing-geometry-from-cad">
      <div className="ws-from-cad-head">
        <p className="ws-tree-caption">From CAD</p>
        <Link href={WING_CAD_HREF} className="studio-text-button" data-testid="edit-in-cad">Edit in CAD <ArrowUpRight size={13} aria-hidden="true" /></Link>
      </div>
      <dl className="ws-tree-values" aria-label="The wing's shape from CAD">
        {rows.map(([key, label, text]) => <div key={key} data-key={key}><dt>{label}</dt><dd>{text}</dd></div>)}
      </dl>
      <p className="studio-hint">The span, chord, airfoil, spars and ribs are changed in CAD. FEA fills the skins, spar webs and ribs with plies below.</p>
    </div>
  );
}

export function WingRail() {
  const { wing, answer, stale, working, problem, proposals } = useWing();
  const rules = useRulesState();
  const status = problem ? "" : working || stale ? "Working the wing…"
    : answer ? `Worked ${answer.report.cases.length} case${answer.report.cases.length === 1 ? "" : "s"} in ${Math.max(answer.report.seconds, 0.001).toFixed(3)} s.` : "";
  const ribs = hasRibs(wing);
  return (
    <div className="studio-form ws-rail-panels" data-testid="wing-rail">
      <WingFilePanel />
      <StepPanel id="wing-geometry" step={2} title="Geometry" open={false} note={`${textOf(valueAt(wing, "geometry.half_span"))} × ${textOf(valueAt(wing, "geometry.chord"))} ${unitLabel(wing, "length")}`}>
        <WingFromCad />
      </StepPanel>
      <MaterialPanel />
      <StepPanel id="wing-layup" step={4} title="Layup" state={rules.state} word="rules met"
        note={proposals.length ? <span className="wing-proposed-badge" data-testid="wing-proposed-badge">{proposals[0].agent} · {proposals.length} {proposals.length === 1 ? "change" : "changes"}</span> : rules.note}>
        <LayupFields member="skin" title="Skins" />
        <SparCapFields />
        <LayupFields member="spar" title="Spar webs" />
        {ribs ? <LayupFields member="rib" title="Ribs" /> : null}
        <fieldset className="wing-fieldset" data-testid="wing-design-rules">
          <legend>Design rules</legend>
          <p className="studio-hint">Each layup is checked against these. A rule not met is a warning: it changes no margin.</p>
          {DESIGN_RULE_FIELDS.map((f) => <WingNumber key={f.path} field={f} />)}
        </fieldset>
      </StepPanel>
      <StepPanel id="wing-aero" step={5} title="Aerodynamics" open={false} note={`moment coefficient ${textOf(valueAt(wing, "aerodynamics.pitching_moment_coefficient"))}`}><Fields fields={AERO_FIELDS} /></StepPanel>
      <LoadsPanel />
      <StepPanel id="wing-supports" step={7} title="Boundary conditions" note="Root fixed" open={false}>
        <p className="studio-hint">The wing is a cantilever clamped at the root. The hand calculation works it as a beam with a thin-walled box section between the spars.</p>
      </StepPanel>
      <StepPanel id="wing-solve" step={8} title="Solve" open={Boolean(problem)} note="Hand calculation" state={answer && !stale && !problem ? "pass" : "none"} word="solved">
        <p className="studio-hint">Worked again on every change, in a fraction of a second.</p>
        {problem ? <p className="studio-alert" role="alert" data-testid="wing-problem">{problem}</p> : null}
        <p className="studio-status" role="status" data-testid="wing-status">{status}</p>
      </StepPanel>
      <FeCheckPanel />
      <ShapePanel />
      <ReportPanel id="wing-report" step={11} />
      <WingHistoryPanel step={12} />
    </div>
  );
}
