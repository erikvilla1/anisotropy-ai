"use client";

import { useEffect, useRef, useState } from "react";
import { Minus, Plus } from "lucide-react";
import { JOINT_UNIT_LABELS, JOINT_UNIT_WORDS, JOINT_UNITS, MAX_ADHESIVES, MAX_DIVISIONS, MAX_STEPS, valueAt, type JointUnits, type JointValue } from "@/lib/joint";
import { readNumber } from "@/lib/wing";
import { StepPanel } from "./panels/step-panel";
import { useJoint } from "./joint-context";

type Unit = "length" | "modulus" | "stress" | "load";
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
  const unit = field.unit ? JOINT_UNIT_LABELS[joint.units][field.unit] : "";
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
          aria-invalid={bad ? true : undefined} data-testid={id} />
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
      <input id={id} type="text" autoComplete="off" maxLength={80} value={textOf(valueAt(joint, path))}
        onChange={(e) => setValue(path, e.target.value.trim() ? e.target.value : undefined)} data-testid={id} />
    </div>
  );
}

const Grid = ({ fields }: { fields: readonly Field[] }) => <div className="wing-grid">{fields.map((f) => <JointNumber key={f.path} field={f} />)}</div>;

function Steps() {
  const { joint, addStep, removeStep } = useJoint();
  const thick = [joint.adherends.load_in, joint.adherends.load_out].every((a) => a.transverse_shear_modulus !== undefined);
  const sheared = joint.adherends.load_in.shear_modulus !== undefined && joint.adherends.load_out.shear_modulus !== undefined;
  return (
    <>
      <p className="studio-hint">Listed from the joint&apos;s start, where the load-out adherend&apos;s tip is. A step&apos;s own modulus replaces its adherend&apos;s there.</p>
      {joint.steps.map((_, k) => (
        <fieldset key={k} className="ws-question joint-step" data-testid="joint-step">
          <legend>Step {k + 1}</legend>
          <Grid fields={[
            { path: `steps.${k}.length`, label: "Length", unit: "length" },
            { path: `steps.${k}.load_in_thickness`, label: "Load-in adherend's thickness", unit: "length" },
            { path: `steps.${k}.load_out_thickness`, label: "Load-out adherend's thickness", unit: "length" },
          ]} />
          <details className="joint-own-moduli">
            <summary>Moduli of its own</summary>
            <Grid fields={[
              { path: `steps.${k}.load_in_modulus`, label: "Load-in adherend's modulus", unit: "modulus", optional: true },
              { path: `steps.${k}.load_out_modulus`, label: "Load-out adherend's modulus", unit: "modulus", optional: true },
              ...(sheared ? [{ path: `steps.${k}.load_in_shear_modulus`, label: "Load-in adherend's in-plane shear modulus", unit: "modulus" as const, optional: true },
                { path: `steps.${k}.load_out_shear_modulus`, label: "Load-out adherend's in-plane shear modulus", unit: "modulus" as const, optional: true }] : []),
              ...(thick ? [{ path: `steps.${k}.load_in_transverse_shear_modulus`, label: "Load-in adherend's transverse shear modulus", unit: "modulus" as const, optional: true },
                { path: `steps.${k}.load_out_transverse_shear_modulus`, label: "Load-out adherend's transverse shear modulus", unit: "modulus" as const, optional: true }] : []),
            ]} />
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

/** The joint's model tree (ADR-0184): its units, its two adherends, its steps, its adhesives, the load and the places reported, each a
 * panel of the tree. Every change is worked by hand at once. */
export function JointRail() {
  const { joint, setValue, restart } = useJoint();
  const units = JOINT_UNIT_LABELS[joint.units];
  const load = valueAt(joint, "applied.load");
  const shear = valueAt(joint, "applied.shear");
  const loads = [...(load !== undefined ? [textOf(load)] : []), ...(shear !== undefined ? [`${textOf(shear)} shear`] : [])];
  const divisions = valueAt(joint, "stations.divisions");
  const thick = [joint.adherends.load_in, joint.adherends.load_out].every((a) => a.transverse_shear_modulus !== undefined);
  return (
    <div className="studio-form ws-rail-panels" data-testid="joint-rail">
      <StepPanel id="joint-units" step={1} title="Units" note={JOINT_UNIT_WORDS[joint.units]}>
        <div className="studio-field wing-field">
          <label htmlFor="joint-units-select">Units of every value</label>
          <select id="joint-units-select" value={joint.units} onChange={(e) => setValue("units", e.target.value as JointUnits)} data-testid="joint-units">
            {JOINT_UNITS.map((u) => <option key={u} value={u}>{JOINT_UNIT_WORDS[u]}</option>)}
          </select>
        </div>
        <p className="studio-hint">The values stay as typed: changing the units reads them in the new ones.</p>
        <button type="button" className="studio-text-button" onClick={restart} data-testid="joint-restart">Start again from the example</button>
      </StepPanel>
      <StepPanel id="joint-adherends" step={2} title="Adherends" note={`${textOf(valueAt(joint, "adherends.load_in.modulus"))} · ${textOf(valueAt(joint, "adherends.load_out.modulus"))} ${units.modulus}`}>
        <p className="studio-hint">The load comes in through one adherend and leaves through the other. A modulus is along the joint: a metal&apos;s Young&apos;s modulus, or a laminate&apos;s in-plane modulus as a whole. A shear load in the joint&apos;s plane needs both in-plane shear moduli. With both transverse shear moduli, the adherends shear through their thickness too.</p>
        <fieldset className="ws-question">
          <legend>Load in</legend>
          <JointName path="adherends.load_in.name" label="Name" />
          <Grid fields={[{ path: "adherends.load_in.modulus", label: "Modulus", unit: "modulus" }, { path: "adherends.load_in.shear_modulus", label: "In-plane shear modulus", unit: "modulus", optional: true },
            { path: "adherends.load_in.transverse_shear_modulus", label: "Transverse shear modulus", unit: "modulus", optional: true }]} />
        </fieldset>
        <fieldset className="ws-question">
          <legend>Load out</legend>
          <JointName path="adherends.load_out.name" label="Name" />
          <Grid fields={[{ path: "adherends.load_out.modulus", label: "Modulus", unit: "modulus" }, { path: "adherends.load_out.shear_modulus", label: "In-plane shear modulus", unit: "modulus", optional: true },
            { path: "adherends.load_out.transverse_shear_modulus", label: "Transverse shear modulus", unit: "modulus", optional: true }]} />
        </fieldset>
        {thick ? <Grid fields={[{ path: "transverse.share", label: "Share of each thickness that shears with the bond", optional: true, hint: "Left empty: a third, for a stress even through the adherend. Some texts take 0.25." }]} /> : null}
      </StepPanel>
      <StepPanel id="joint-steps" step={3} title="Steps" note={`${joint.steps.length} step${joint.steps.length === 1 ? "" : "s"}`}>
        <Steps />
      </StepPanel>
      <StepPanel id="joint-adhesives" step={4} title="Adhesives" note={`${joint.adhesives.length}`}>
        <Adhesives />
      </StepPanel>
      <StepPanel id="joint-load" step={5} title="Load" note={loads.length ? `${loads.join(" · ")} ${units.load}` : "Each adhesive's limit"}>
        <Grid fields={[{ path: "applied.load", label: "Load per unit width", unit: "load", optional: true,
          hint: "Tension positive. Left empty, each adhesive is answered at its own elastic limit load." },
          { path: "applied.shear", label: "In-plane shear load per unit width", unit: "load", optional: true,
            hint: "Along the bond's own length. It needs both adherends' in-plane shear moduli." },
          ...(load !== undefined ? [{ path: "applied.width", label: "Width the load acts on", unit: "length" as const, optional: true,
            hint: "Left empty, loads are per unit width only. With a width, each load is also given as a total on it." }] : [])]} />
      </StepPanel>
      <StepPanel id="joint-stations" step={6} title="Places reported" open={false} note={divisions !== undefined ? `${textOf(divisions)} a step` : "Steps' ends"}>
        <Grid fields={[{ path: "stations.divisions", label: "Equal parts of each step", whole: true, optional: true,
          hint: `The shear stress is reported at both ends of every step and where these parts meet, up to ${MAX_DIVISIONS}. Left empty: the steps' ends.` }]} />
      </StepPanel>
    </div>
  );
}
