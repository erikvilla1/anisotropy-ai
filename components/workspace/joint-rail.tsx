"use client";

import { useEffect, useRef, useState } from "react";
import { Minus, Plus } from "lucide-react";
import { anyPlies, degreesOf, hasPlies, withoutPlies, withValue, JOINT_CRITERIA, JOINT_UNIT_LABELS, JOINT_UNIT_WORDS, JOINT_UNITS, MAX_ADHESIVES, MAX_DIVISIONS, MAX_STEPS, valueAt, type JointUnits, type JointValue } from "@/lib/joint";
import { libraryOptions } from "@/lib/material-library-options";
import { readNumber } from "@/lib/wing";
import { OptionalSet } from "./panels/optional-set";
import { StepPanel } from "./panels/step-panel";
import { useJoint } from "./joint-context";

type Unit = "length" | "modulus" | "stress" | "load" | "degrees" | "expansion";
type Field = { path: string; label: string; unit?: Unit; optional?: boolean; whole?: boolean; hint?: string };

function idOf(path: string): string { return `joint-${path.replace(/[._]/g, "-")}`; }
const textOf = (value: JointValue | undefined): string => (value === undefined ? "" : String(value));

/** One value of the table: typed as text, written to the table as soon as it reads as a number; emptied, it leaves the table, and the
 * engine says what is missing. The text stays as typed while it does not read, with a note under it. */
function JointNumber({ field }: { field: Field }) {
  const { joint, revision, setValue } = useJoint();
  const [text, setText] = useState(textOf(valueAt(joint, field.path)));
  const [bad, setBad] = useState("");
  const shownRevision = useRef(revision);
  useEffect(() => { // a reshaped or replaced table shows its own values
    if (shownRevision.current === revision) return;
    shownRevision.current = revision;
    setText(textOf(valueAt(joint, field.path))); setBad("");
  }, [revision, joint, field.path]);
  const id = idOf(field.path);
  const degrees = degreesOf(joint.units);
  const unit = field.unit === "degrees" ? degrees : field.unit === "expansion" ? `per ${degrees}` : field.unit ? JOINT_UNIT_LABELS[joint.units][field.unit] : "";
  function typed(next: string) {
    setText(next);
    if (!next.trim()) {
      setBad(field.optional ? "" : "Needs a value.");
      setValue(field.path, undefined);
      return;
    }
    const read = readNumber(next);
    if (read === null) { setBad("Not a number."); return; }
    if (field.whole && !(Number.isInteger(read) && read >= 1)) { setBad("A whole number, 1 or more."); return; }
    setBad("");
    setValue(field.path, read);
  }
  return (
    <div className="studio-field wing-field">
      <label htmlFor={id}>{field.label}{field.optional ? <small> optional</small> : null}</label>
      <span className="wing-input">
        <input id={id} type="text" inputMode="decimal" autoComplete="off" value={text} onChange={(e) => typed(e.target.value)}
          aria-invalid={bad ? true : undefined} placeholder={field.optional ? "optional" : "not given"} data-needed={!field.optional} data-testid={id} />
        {unit ? <span className="wing-unit">{unit}</span> : null}
      </span>
      {bad ? <span className="studio-hint wing-bad" role="alert">{bad}</span> : field.hint ? <span className="studio-hint">{field.hint}</span> : null}
    </div>
  );
}

function JointName({ path, label }: { path: string; label: string }) {
  const { joint, setValue } = useJoint();
  const id = idOf(path);
  return (
    <div className="studio-field wing-field">
      <label htmlFor={id}>{label}<small> optional</small></label>
      <input id={id} type="text" autoComplete="off" maxLength={80} placeholder="optional" value={textOf(valueAt(joint, path))}
        onChange={(e) => setValue(path, e.target.value.trim() ? e.target.value : undefined)} data-testid={id} />
    </div>
  );
}

const Grid = ({ fields }: { fields: readonly Field[] }) => <div className="wing-grid">{fields.map((f) => <JointNumber key={f.path} field={f} />)}</div>;

const SIDES = { load_in: "Load-in adherend's", load_out: "Load-out adherend's" } as const;
type Side = keyof typeof SIDES;

/** A layup as it is written: the engine reads it, and says in its words what it cannot read (ADR-0184 amendment 29). */
function JointLayup({ path, label, hint }: { path: string; label: string; hint: string }) {
  const { joint, setValue, replace } = useJoint();
  const id = idOf(path);
  const [table, row, key] = path.split(".");
  const held = (joint as unknown as Record<string, Record<string, Record<string, unknown>>>)[table]?.[row]?.[key];
  function typed(next: string) {
    const value = next.trim() ? next : undefined;
    // the adherend's first layup empties its modulus and strength (withValue), so their fields are read from the table again
    if (table === "adherends" && value !== undefined && held === undefined) replace(withValue(joint, path, value)); else setValue(path, value);
  }
  return (
    <div className="studio-field wing-field">
      <label htmlFor={id}>{label}<small> optional</small></label>
      <input id={id} type="text" autoComplete="off" value={Array.isArray(held) ? held.join(", ") : typeof held === "string" ? held : ""}
        onChange={(e) => typed(e.target.value)} data-testid={id} />
      <span className="studio-hint">{hint}</span>
    </div>
  );
}

const PLY_FIELDS = [["E1", "modulus"], ["E2", "modulus"], ["G12", "modulus"], ["nu12", undefined], ["F1t", "stress"], ["F1c", "stress"], ["F2t", "stress"], ["F2c", "stress"], ["F6", "stress"]] as const;
const PLY_LABELS: Record<string, string> = { nu12: "ν12", F1t: "F1t, tension along the fibres", F1c: "F1c, compression along them", F2t: "F2t, tension across them", F2c: "F2c, compression across them", F6: "F6, in-plane shear" };

/** An adherend stated by its plies (amendment 29): its layup, its ply from the library or typed, and where its plies end. */
function AdherendPlies({ side }: { side: Side }) {
  const { joint, setValue, replace } = useJoint();
  const held = joint.adherends[side], at = `adherends.${side}`, id = idOf(`${at}.library`), dropped = idOf(`${at}.plies_dropped_at`);
  const chosen = held.library ? `${held.library}::${held.dataset ?? libraryOptions.find((o) => o.materialId === held.library)?.datasetId ?? ""}` : "";
  function pick(value: string) {
    const option = libraryOptions.find((o) => o.value === value);
    setValue(`${at}.library`, option?.materialId);
    setValue(`${at}.dataset`, option?.datasetId);
    if (option) for (const [key] of PLY_FIELDS) setValue(`${at}.${key}`, undefined);
  }
  return (
    <details className="joint-own-moduli" open={anyPlies(joint, side) || undefined} data-testid={`joint-${side.replace("_", "-")}-plies`}>
      <summary>Its plies, in place of one modulus and strength</summary>
      <JointLayup path={`${at}.layup`} label="Layup, the whole adherend" hint={'Degrees from the load, bottom face first: [0/45/-45/90]s, or 0 for every ply along it.'} />
      <Grid fields={[{ path: `${at}.ply_thickness`, label: "Ply thickness", unit: "length", optional: Boolean(held.library), hint: held.library ? "Left empty: the material's own." : undefined }]} />
      <div className="studio-field wing-field">
        <label htmlFor={dropped}>Where its plies end from step to step</label>
        <select id={dropped} value={held.plies_dropped_at ?? ""} onChange={(e) => setValue(`${at}.plies_dropped_at`, e.target.value || undefined)} data-testid={dropped}>
          <option value="">Not stated</option><option value="bond">Next to the bond</option><option value="outside">At its outer face</option>
        </select>
        <span className="studio-hint">Needed where a step holds part of a layup of several angles.</span>
      </div>
      <div className="studio-field wing-field">
        <label htmlFor={id}>Ply material</label>
        <select id={id} value={chosen} onChange={(e) => pick(e.target.value)} data-testid={id}>
          <option value="">Typed below</option>
          {libraryOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      </div>
      {held.library ? null : <Grid fields={PLY_FIELDS.map(([key, unit], i) => ({ path: `${at}.${key}`, label: PLY_LABELS[key] ?? key, unit, optional: i > 3 }))} />}
      {anyPlies(joint, side) ? (
        <button type="button" className="studio-text-button" onClick={() => replace(withoutPlies(joint, side))} data-testid={`joint-${side.replace("_", "-")}-no-plies`}>
          <Minus size={14} aria-hidden="true" /> State one modulus instead</button>
      ) : null}
    </details>
  );
}

/** How the plies are checked (amendment 29): the criterion, and Tsai-Wu's interaction term. */
function PlyCheck() {
  const { joint, setValue } = useJoint();
  const criterion = joint.check?.criterion ?? "max_stress";
  return (
    <>
      <div className="studio-field wing-field">
        <label htmlFor="joint-check-criterion">Plies checked by</label>
        <select id="joint-check-criterion" value={criterion} onChange={(e) => setValue("check.criterion", e.target.value === "max_stress" ? undefined : e.target.value)} data-testid="joint-check-criterion">
          {Object.entries(JOINT_CRITERIA).map(([key, words]) => <option key={key} value={key}>{words.charAt(0).toUpperCase() + words.slice(1)}</option>)}
        </select>
      </div>
      {criterion === "tsai_wu" ? <Grid fields={[{ path: "check.f12_star", label: "Interaction term f12*", hint: "Measured or assumed: −0.5 is a common choice." }]} /> : null}
    </>
  );
}

function Steps() {
  const { joint, addStep, removeStep } = useJoint();
  const thick = [joint.adherends.load_in, joint.adherends.load_out].every((a) => a.transverse_shear_modulus !== undefined);
  const expands = [joint.adherends.load_in, joint.adherends.load_out].every((a) => a.thermal_expansion !== undefined);
  const sheared = joint.adherends.load_in.shear_modulus !== undefined && joint.adherends.load_out.shear_modulus !== undefined;
  const thickness = (side: "load_in" | "load_out") => (joint.doubler ? `${side === "load_in" ? "Adherend under the doubler, its" : joint.middle ? "Each doubler's" : "Doubler's"} thickness` : !joint.middle ? `${side === "load_in" ? "Load-in" : "Load-out"} adherend's thickness` : joint.middle === side ? "Middle adherend's thickness" : "Each outer adherend's thickness");
  return (
    <>
      <p className="studio-hint">Listed from the joint&apos;s start, where the load-out adherend&apos;s tip is. A step&apos;s own modulus replaces its adherend&apos;s there.</p>
      {joint.steps.map((_, k) => (
        <fieldset key={k} className="ws-question joint-step" data-testid="joint-step">
          <legend>Step {k + 1}</legend>
          <Grid fields={[
            { path: `steps.${k}.length`, label: "Length", unit: "length" },
            { path: `steps.${k}.load_in_thickness`, label: thickness("load_in"), unit: "length" },
            { path: `steps.${k}.load_out_thickness`, label: thickness("load_out"), unit: "length" },
          ]} />
          <details className="joint-own-moduli">
            <summary>{hasPlies(joint, "load_in") || hasPlies(joint, "load_out") ? "Moduli and layups of its own" : "Moduli of its own"}</summary>
            <Grid fields={[
              { path: `steps.${k}.load_in_modulus`, label: "Load-in adherend's modulus", unit: "modulus", optional: true },
              { path: `steps.${k}.load_out_modulus`, label: "Load-out adherend's modulus", unit: "modulus", optional: true },
              ...(sheared ? [{ path: `steps.${k}.load_in_shear_modulus`, label: "Load-in adherend's in-plane shear modulus", unit: "modulus" as const, optional: true },
                { path: `steps.${k}.load_out_shear_modulus`, label: "Load-out adherend's in-plane shear modulus", unit: "modulus" as const, optional: true }] : []),
              ...(thick ? [{ path: `steps.${k}.load_in_transverse_shear_modulus`, label: "Load-in adherend's transverse shear modulus", unit: "modulus" as const, optional: true },
                { path: `steps.${k}.load_out_transverse_shear_modulus`, label: "Load-out adherend's transverse shear modulus", unit: "modulus" as const, optional: true }] : []),
              ...(expands ? [{ path: `steps.${k}.load_in_thermal_expansion`, label: "Load-in adherend's thermal expansion", unit: "expansion" as const, optional: true },
                { path: `steps.${k}.load_out_thermal_expansion`, label: "Load-out adherend's thermal expansion", unit: "expansion" as const, optional: true }] : []),
            ]} />
            {(["load_in", "load_out"] as const).filter((side) => hasPlies(joint, side)).map((side) => (
              <JointLayup key={side} path={`steps.${k}.${side}_layup`} label={`${SIDES[side]} layup here`} hint="Left empty: as much of the whole layup as its thickness holds." />
            ))}
          </details>
          {joint.steps.length > 1 ? (
            <button type="button" className="studio-text-button" onClick={() => removeStep(k)} data-testid="joint-step-remove"><Minus size={14} aria-hidden="true" /> Remove step {k + 1}</button>
          ) : null}
        </fieldset>
      ))}
      {joint.steps.length < MAX_STEPS ? (
        <button type="button" className="studio-text-button" onClick={addStep} data-testid="joint-step-add"><Plus size={14} aria-hidden="true" /> Add a step</button>
      ) : null}
    </>
  );
}

function Adhesives() {
  const { joint, addAdhesive, removeAdhesive } = useJoint();
  return (
    <>
      <p className="studio-hint">Each adhesive is worked on its own, on the same joint. With its shear strength, its elastic limit load is worked out; with its plastic strain too, the load it fails at.</p>
      {joint.adhesives.map((_, k) => (
        <fieldset key={k} className="ws-question joint-adhesive" data-testid="joint-adhesive">
          <legend>Adhesive {k + 1}</legend>
          <JointName path={`adhesives.${k}.name`} label="Name" />
          <Grid fields={[
            { path: `adhesives.${k}.shear_modulus`, label: "Shear modulus", unit: "stress" },
            { path: `adhesives.${k}.thickness`, label: "Bondline thickness", unit: "length" },
            { path: `adhesives.${k}.shear_strength`, label: "Shear strength", unit: "stress", optional: true },
            { path: `adhesives.${k}.plastic_strain`, label: "Plastic shear strain", optional: true,
              hint: "What it takes past its elastic limit before it fails, as a ratio: 0.5 is 50 %." },
            { path: `adhesives.${k}.peel_strength`, label: "Peel strength", unit: "stress", optional: true, hint: "The stress across the bondline it takes. Used in a pulled single lap, which bends." },
            { path: `adhesives.${k}.tensile_modulus`, label: "Modulus in tension", unit: "stress", optional: true, hint: "Three times the shear modulus where it is not stated." },
            joint.adhesives[k].design_share !== undefined // the strain its load is asked at is stated once: whole, or as a share of the plastic one
              ? { path: `adhesives.${k}.design_share`, label: "Its load at this share of the plastic strain", optional: true, hint: "Past its elastic strain, as a ratio: 0.25 is a quarter." }
              : { path: `adhesives.${k}.design_strain`, label: "Its load at this shear strain", optional: true, hint: "The whole shear strain, as a ratio. The load that brings the adhesive to it is worked out." },
          ]} />
          {joint.adhesives.length > 1 ? (
            <button type="button" className="studio-text-button" onClick={() => removeAdhesive(k)} data-testid="joint-adhesive-remove"><Minus size={14} aria-hidden="true" /> Remove adhesive {k + 1}</button>
          ) : null}
        </fieldset>
      ))}
      <Grid fields={[{ path: "bondline.from", label: "Thinnest bondline to work", unit: "length", optional: true },
        { path: "bondline.to", label: "Thickest bondline to work", unit: "length", optional: true, hint: "With both, each adhesive is also worked over that range." }]} />
      {joint.adhesives.length < MAX_ADHESIVES ? (
        <button type="button" className="studio-text-button" onClick={addAdhesive} data-testid="joint-adhesive-add"><Plus size={14} aria-hidden="true" /> Add an adhesive</button>
      ) : null}
    </>
  );
}

/** An adherend's name and the values it can do without, folded with those given on the line. */
function MoreOfAdherend({ side }: { side: Side }) {
  const { joint } = useJoint();
  const at = `adherends.${side}`, units = JOINT_UNIT_LABELS[joint.units], of = (key: string) => valueAt(joint, `${at}.${key}`), name = side === "load_in" ? "load-in" : "load-out";
  return (
    <>
      <OptionalSet title="In-plane shear" unit={units.modulus} values={[of("shear_modulus")]} testId={`joint-${name}-in-plane`}><Grid fields={[{ path: `${at}.shear_modulus`, label: "In-plane shear modulus", unit: "modulus", optional: true, hint: "Both adherends' are needed for a shear load in the joint's plane." }]} /></OptionalSet>
      <OptionalSet title="Shear through it" unit={units.modulus} values={[of("transverse_shear_modulus")]} testId={`joint-${name}-through`}><Grid fields={[{ path: `${at}.transverse_shear_modulus`, label: "Transverse shear modulus", unit: "modulus", optional: true, hint: "With both adherends', they shear through their thickness too." }]} /></OptionalSet>
      <OptionalSet title="Expansion" unit={`per ${degreesOf(joint.units)}`} values={[of("thermal_expansion")].map((v) => (v === undefined ? v : textOf(v)))} testId={`joint-${name}-expansion`}><Grid fields={[{ path: `${at}.thermal_expansion`, label: "Thermal expansion along the joint", unit: "expansion", optional: true, hint: "Both adherends' are needed for a temperature change. Typed as 23e-6." }]} /></OptionalSet>
      {/* one strength along the load, where the adherend is not held against its plies' */}
      {hasPlies(joint, side) ? null : <OptionalSet title="Strengths" unit={units.stress} values={[of("tension_strength"), of("compression_strength")]} testId={`joint-${name}-strengths`}>
        <Grid fields={[{ path: `${at}.tension_strength`, label: "Strength in tension", unit: "stress", optional: true }, { path: `${at}.compression_strength`, label: "Strength in compression", unit: "stress", optional: true, hint: "With them, the load the joint is expected to fail at is worked out, and what breaks first." }]} /></OptionalSet>}
      <OptionalSet title="Outside the overlap" unit={units.length} values={[of("free_length")]} testId={`joint-${name}-free`}><Grid fields={[{ path: `${at}.free_length`, label: "Length outside the overlap", unit: "length", optional: true, hint: "How far it runs on alone to where it is held. A pulled single lap bends with it." }]} /></OptionalSet>
    </>
  );
}

/** The joint's model tree (ADR-0184): its units, the load, its steps, its two adherends, its adhesives and the places reported, each a
 * panel of the tree. The load and the steps are open, the others folded with their values on the closed line (ADR-0227 amendment 4).
 * Every change is worked by hand at once. */
export function JointRail() {
  const { joint, setValue, restart } = useJoint();
  const units = JOINT_UNIT_LABELS[joint.units];
  const load = valueAt(joint, "applied.load");
  const shear = valueAt(joint, "applied.shear");
  const forces = [...(load !== undefined ? [textOf(load)] : []), ...(shear !== undefined ? [`${textOf(shear)} shear`] : [])];
  const loads = forces.length ? [`${forces.join(" · ")} ${units.load}`] : [];
  const divisions = valueAt(joint, "stations.divisions");
  const change = valueAt(joint, "temperature.change"), cured = valueAt(joint, "temperature.cure") !== undefined || valueAt(joint, "temperature.service") !== undefined;
  if (change !== undefined) loads.push(`${textOf(change)} ${degreesOf(joint.units)}`);
  else if (cured) loads.push(`${textOf(valueAt(joint, "temperature.cure"))} to ${textOf(valueAt(joint, "temperature.service"))} ${degreesOf(joint.units)}`);
  const thick = [joint.adherends.load_in, joint.adherends.load_out].every((a) => a.transverse_shear_modulus !== undefined);
  const fromPlies = (side: Side) => (hasPlies(joint, side) ? { optional: true, hint: "Left empty: each step's from its plies." } : {});
  const modulusSaid = (side: Side) => (hasPlies(joint, side) && joint.adherends[side].modulus === undefined ? "plies" : textOf(valueAt(joint, `adherends.${side}.modulus`)));
  const missing = <span className="ws-missing">not given</span>, moduli = [modulusSaid("load_in"), modulusSaid("load_out")];
  const adherendsSaid = moduli.every(Boolean) ? `${moduli.join(" · ")}${moduli.every((m) => m === "plies") ? "" : ` ${units.modulus}`}` : missing;
  const whole = joint.steps.every((s) => [s.length, s.load_in_thickness, s.load_out_thickness].every((v) => v !== undefined));
  const stepsSaid = whole ? `${joint.steps.length}` : missing;
  const glue = joint.adhesives[0], adhesivesSaid = joint.adhesives.some((a) => a.shear_modulus === undefined || a.thickness === undefined) ? missing
    : joint.adhesives.length > 1 ? `${joint.adhesives.length}` : `${textOf(glue.thickness)} ${units.length}, G ${textOf(glue.shear_modulus)} ${units.stress}`;
  return (
    <div className="studio-form ws-rail-panels" data-testid="joint-rail">
      <StepPanel id="joint-units" step={1} title="Units" open={false} note={JOINT_UNIT_WORDS[joint.units]}>
        <div className="studio-field wing-field">
          <label htmlFor="joint-units-select">Units</label>
          <select id="joint-units-select" value={joint.units} onChange={(e) => setValue("units", e.target.value as JointUnits)} data-testid="joint-units">
            {JOINT_UNITS.map((u) => <option key={u} value={u}>{JOINT_UNIT_WORDS[u]}</option>)}
          </select>
        </div>
        <p className="studio-hint">The values stay as typed: changing the units reads them in the new ones.</p>
        <button type="button" className="studio-text-button" onClick={restart} data-testid="joint-restart">Start again from the example</button>
      </StepPanel>
      <StepPanel id="joint-load" step={2} title="Load" note={loads.length ? loads.join(" · ") : "Each adhesive's limit"}>
        <Grid fields={[{ path: "applied.load", label: "Load per unit width", unit: "load", optional: true,
          hint: "Tension positive. Left empty, each adhesive is answered at its own elastic limit load." }]} />
        <OptionalSet title="In-plane shear load" unit={units.load} values={[shear]} testId="joint-shear-load">
          <Grid fields={[{ path: "applied.shear", label: "In-plane shear load per unit width", unit: "load", optional: true,
            hint: "Along the bond's own length. It needs both adherends' in-plane shear moduli." }]} /></OptionalSet>
        {load !== undefined ? <OptionalSet title="Width" unit={units.length} values={[valueAt(joint, "applied.width")]} testId="joint-width">
          <Grid fields={[{ path: "applied.width", label: "Width the load acts on", unit: "length", optional: true,
            hint: "Left empty, loads are per unit width only. With a width, each load is also given as a total on it." }]} /></OptionalSet> : null}
        <OptionalSet title="Factor of safety" values={[valueAt(joint, "safety.factor")]} testId="joint-safety">
          <Grid fields={[{ path: "safety.factor", label: "Factor of safety on the load", optional: true,
            hint: "From 1 to 20. Left empty, none is applied. A temperature change is not multiplied." }]} /></OptionalSet>
        <OptionalSet title="Temperature" unit={degreesOf(joint.units)} testId="joint-temperature-set"
          values={[change ?? (cured ? `${textOf(valueAt(joint, "temperature.cure"))} to ${textOf(valueAt(joint, "temperature.service"))}` : undefined)]}>
          <Grid fields={[...(change === undefined ? [{ path: "temperature.cure", label: "Cure temperature", unit: "degrees" as const, optional: true, hint: "Where the adhesive sets, with no stress in it." },
            { path: "temperature.service", label: "Service temperature", unit: "degrees" as const, optional: true, hint: "The stress of the change between the two adds to the load's." }] : []),
            ...(cured ? [] : [{ path: "temperature.change", label: "Or the temperature change itself", unit: "degrees" as const, optional: true, hint: "Service less cure: negative for cooling." }])]} /></OptionalSet>
      </StepPanel>
      <StepPanel id="joint-steps" step={3} title="Steps" note={stepsSaid}>
        <Steps />
      </StepPanel>
      <StepPanel id="joint-adherends" step={4} title="Adherends" open={false} note={adherendsSaid}>
        <p className="studio-hint">The load comes in through one adherend and leaves through the other. A modulus is along the joint: a metal&apos;s Young&apos;s modulus, or a laminate&apos;s in-plane modulus as a whole.</p>
        <div className="studio-field wing-field">
          <label htmlFor="joint-middle">In the middle</label>
          <select id="joint-middle" value={joint.middle ?? "none"} onChange={(e) => setValue("middle", e.target.value === "none" ? undefined : e.target.value)} data-testid="joint-middle">
            <option value="none">None, one bond</option>
            <option value="load_in">Load in</option>
            <option value="load_out">Load out</option>
          </select>
          <span className="studio-hint">{joint.doubler && joint.middle ? "The adherend that runs on, with a doubler on each face. Its thickness is the whole of it, and the load is the whole joint's." : joint.middle ? "One adherend between two of the other, with a bond on each face. Its thickness is the whole of it, the other's is each one's, and the load is the whole joint's." : "One adherend bonded to the other on one face."}</span>
        </div>
        <div className="studio-field wing-field">
          <label htmlFor="joint-doubler">Where they end</label>
          <select id="joint-doubler" value={joint.doubler ?? "none"} onChange={(e) => setValue("doubler", e.target.value === "none" ? undefined : e.target.value)} data-testid="joint-doubler">
            <option value="none">Each at the bond, a lap</option>
            <option value="load_out">Load out is a doubler</option>
          </select>
          <span className="studio-hint">{joint.doubler ? "The load-in adherend runs on past both ends of the doubler and carries the load at each. The steps are the whole doubler's, from one end to the other." : "The load comes in through one adherend and leaves through the other."}</span>
        </div>
        <fieldset className="ws-question">
          <legend>Load in</legend>
          <JointName path="adherends.load_in.name" label="Name" />
          <Grid fields={[{ path: "adherends.load_in.modulus", label: "Modulus", unit: "modulus", ...fromPlies("load_in") }]} />
          <MoreOfAdherend side="load_in" />
          <AdherendPlies side="load_in" />
        </fieldset>
        <fieldset className="ws-question">
          <legend>Load out</legend>
          <JointName path="adherends.load_out.name" label="Name" />
          <Grid fields={[{ path: "adherends.load_out.modulus", label: "Modulus", unit: "modulus", ...fromPlies("load_out") }]} />
          <MoreOfAdherend side="load_out" />
          <AdherendPlies side="load_out" />
        </fieldset>
        {hasPlies(joint, "load_in") || hasPlies(joint, "load_out") ? <PlyCheck /> : null}
        {thick ? <Grid fields={[{ path: "transverse.share", label: "Share of each thickness that shears with the bond", optional: true, hint: "Left empty: a third, for a stress even through the adherend. Some texts take 0.25." }]} /> : null}
      </StepPanel>
      <StepPanel id="joint-adhesives" step={5} title="Adhesives" open={false} note={adhesivesSaid}>
        <Adhesives />
      </StepPanel>
      <StepPanel id="joint-stations" step={6} title="Places reported" open={false} note={divisions !== undefined ? `${textOf(divisions)} a step` : "Steps' ends"}>
        <Grid fields={[{ path: "stations.divisions", label: "Equal parts of each step", whole: true, optional: true,
          hint: `The shear stress is reported at both ends of every step and where these parts meet, up to ${MAX_DIVISIONS}. Left empty: the steps' ends.` }]} />
      </StepPanel>
    </div>
  );
}
