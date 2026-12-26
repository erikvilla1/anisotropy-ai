"use client";

import { CHECK_WORDS, marginText, whereWords, type WingCheckName, type WingReport } from "@/lib/wing";
import { openPanel } from "./panels/step-panel";

/** What raises each check's margin, in general words: no number, and not a design for this wing. */
const WHAT_RAISES: Record<WingCheckName, { why: string; raise: string[]; panel: string }> = {
  "skin plies": {
    why: "A skin ply reaches its strength first. Bending stretches one skin and squeezes the other, most where the box is deepest; the shear flow adds its share at the spar corners.",
    raise: ["More 0° plies in the skins for bending, more ±45° plies where shear governs", "A deeper box: the spars where the airfoil is thicker", "A stronger ply material"],
    panel: "wing-layup",
  },
  "spar plies": {
    why: "A spar web ply reaches its strength first. The webs carry most of the lift's shear, the taller front web the larger share.",
    raise: ["More ±45° plies in the webs", "A taller web: the spar where the airfoil is thicker"],
    panel: "wing-layup",
  },
  "skin buckling": {
    why: "A skin panel buckles under the spanwise compression before its plies fail.",
    raise: ["Ribs closer together: a shorter panel", "A thicker core in the skins, or one stiffer in shear", "Spars closer together: a narrower panel"],
    panel: "wing-geometry",
  },
  "web buckling": {
    why: "A spar web buckles in shear between two ribs before its plies fail: it is thin for the shear it carries.",
    raise: ["More ±45° plies in the webs", "Ribs closer together: a shorter bay", "A core in the webs"],
    panel: "wing-layup",
  },
};

/** The check that governs the wing, why, and what usually raises it: under Details, with the answer in full. */
export function Governing({ report }: { report: WingReport }) {
  const g = report.governing;
  if (!g) return null;
  const check = report.cases.find((c) => c.number === g.case && c.altitude === g.altitude)?.checks[g.check];
  const advice = WHAT_RAISES[g.check];
  return (
    <div className="wing-explain" data-testid="wing-explain">
      <h3>{CHECK_WORDS[g.check]} governs</h3>
      <p><strong>{marginText(g.margin_ultimate)}</strong> at ultimate load, case {g.case} ({g.label}){check ? `: ${whereWords(check, report.units)}` : ""}.</p>
      <p>{advice.why}</p>
      <p className="studio-hint">What usually raises it:</p>
      <ul>{advice.raise.map((r) => <li key={r}>{r}</li>)}</ul>
      <button type="button" className="studio-text-button" onClick={() => openPanel(advice.panel)}>Open {advice.panel === "wing-layup" ? "Layup" : "Geometry"}</button>
    </div>
  );
}
