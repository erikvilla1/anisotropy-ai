import type { CitedMaterial, CitedProperty } from "./curated-materials";
import { propertySymbol } from "./property-symbols";
import rawReferences from "./qualification-references.json";

// Two older systems that published repairs and joints are written with, each read from one page of a public NASA report (ADR-0240):
// T300 / 5208 tape and Metlbond 329 film adhesive. Neither page is a qualification record, so each value's basis says what the page
// is: properties an analysis used, or an adhesive test's reported result.

const references = rawReferences as unknown as Record<string, CitedMaterial["source"]>;
const reviewedOn = "2026-12-25";
const recordRevision = "2026-12-25.1";

type Row = [key: string, label: string, printed: string, unit: string, direction: string, evidence: string];
const properties = (rows: Row[], shared: Pick<CitedProperty, "basis" | "method" | "conditions" | "sourcePage" | "printedPage">): CitedProperty[] =>
  rows.map(([key, label, printed, unit, direction, evidence]) => ({
    key, label, value: Number(printed), unit, symbol: propertySymbol(key), direction, evidence, ...shared,
    ...(String(Number(printed)) === printed ? {} : { printedFigures: printed }),
  }));

const t300Conditions = "Test temperature and moisture are not stated on the page. Unidirectional Thornel 300 graphite-fibre tape preimpregnated "
  + "with 450 K cure Narmco 5208 epoxy resin; a 24-ply panel tested in compression.";
export const nasaT300: CitedMaterial = {
  id: "t300-5208", name: "T300 / 5208", family: "Carbon / epoxy", architecture: "Unidirectional",
  datasetId: "nasa-tp-1999-209107-t300-5208-analysis-v1", dataset: "NASA TP 1999 · properties used in analysis",
  conditions: t300Conditions, reviewedOn, recordRevision, elasticInputs: { E1: "E1", E2: "E2", G12: "G12", nu12: "nu12" },
  application: "Elastic ply and laminate analysis, and a first strength estimate, of a system many older aircraft reports use. The values are "
    + "those one NASA study used for one panel, not qualification means and not design allowables; T300 / 5208 values differ between reports.",
  source: references["t300-5208-nasa-1999"],
  recordDetails: [
    "Table 13 (printed p. 35) lists the lamina properties of a 24-ply T300 / 5208 panel and cites its references 49 and 27 for them; the report does not describe the ply tests behind them.",
    "The ply thickness, 0.00535 in, is stated on the same page as the thickness of each ply of that panel. Other reports use a nominal 0.0055 in or 0.0050 in.",
    "The transverse tensile strength, 11.74 ksi, is high for this system: NASA CR-173616 (Milkovich and Herakovich, 1984, Table 2, printed p. 33) measured 4.107 ksi (28.3 MPa) at room temperature on unidirectional specimens. Use a measured value where transverse cracking decides.",
    "The same study measured E1 21.42 Msi and E2 1.614 Msi at room temperature (its Table 1, printed p. 32), against 19.0 Msi and 1.89 Msi here.",
  ],
  properties: properties([
    ["E1", "Longitudinal modulus", "19.0", "Msi", "Fibre direction", "Table 13, longitudinal Young's modulus"],
    ["E2", "Transverse modulus", "1.89", "Msi", "Transverse direction", "Table 13, transverse Young's modulus"],
    ["nu12", "Poisson ratio", "0.38", "—", "Longitudinal–transverse", "Table 13, Poisson's ratio"],
    ["G12", "In-plane shear modulus", "0.93", "Msi", "1–2 plane", "Table 13, in-plane shear modulus"],
    ["F1t", "Longitudinal tensile strength", "200.0", "ksi", "Fibre direction", "Table 13, longitudinal tensile strength"],
    ["F1c", "Longitudinal compressive strength", "165.0", "ksi", "Fibre direction", "Table 13, longitudinal compression strength"],
    ["F2t", "Transverse tensile strength", "11.74", "ksi", "Transverse direction", "Table 13, transverse tensile strength"],
    ["F2c", "Transverse compressive strength", "27.41", "ksi", "Transverse direction", "Table 13, transverse compression strength"],
    ["F12", "In-plane shear strength", "10.0", "ksi", "1–2 plane", "Table 13, in-plane shear strength"],
    ["tply", "Ply thickness", "0.00535", "in", "Through thickness", "Text above Table 13, thickness of each ply"],
  ], { basis: "Value used in the report's analysis", method: "Table 13; ply test method not stated", conditions: t300Conditions, sourcePage: 41, printedPage: 35 }),
};

const metlbondConditions = "Room temperature, as the table's heading says; moisture not stated. Film adhesive tested in butt joints at a bond line like a joint's.";
const metlbondMethod = "Torsion of a bonded thin-wall cylinder for shear, tension of a bonded round specimen for the normal stress (paper p. 3)";
export const nasaMetlbond329: CitedMaterial = {
  id: "metlbond-329", name: "Metlbond 329", family: "Structural adhesive", architecture: "Film adhesive",
  datasetId: "nasa-19740022823-metlbond-329-1972-rt-reported-v1", dataset: "NASA symposium 1972 · reported test values",
  conditions: metlbondConditions, reviewedOn, recordRevision,
  application: "The adhesive's shear modulus and shear strength for a bonded joint or repair at room temperature: one paper's reported test "
    + "values, not design allowables. The modulus is the initial tangent, so a linear calculation reads the peak shear stress high near failure.",
  source: references["metlbond-329-nasa-1972"],
  recordDetails: [
    "Table 1 (paper p. 3, proceedings p. 299) gives the adhesive's ultimate stresses, initial tangent moduli and the ratio of the secant modulus at failure to them. The number of specimens and the scatter are not given.",
    "At failure the secant shear modulus is 0.29 of the initial tangent and the secant tensile modulus 0.64 of its tangent: the adhesive yields well before it breaks.",
    "The bond line, 0.008, is printed without a unit; the paper's lengths are in inches, so it is entered in inches.",
  ],
  properties: properties([
    ["tau-ultimate", "Ultimate shear stress", "9400", "psi", "Adhesive shear", "Table 1, ultimate shear stress"],
    ["G-adhesive", "Shear modulus · initial tangent", "0.34", "Msi", "Adhesive shear", "Table 1, initial tangent shear modulus, 0.34 × 10⁶ psi"],
    ["sigma-ultimate", "Ultimate tensile stress", "7700", "psi", "Across the bond line", "Table 1, ultimate tensile stress"],
    ["E-adhesive", "Tensile modulus · initial tangent", "1.43", "Msi", "Across the bond line", "Table 1, initial tangent tensile modulus, 1.43 × 10⁶ psi"],
    ["bondline", "Bond-line thickness of the tested joint", "0.008", "in", "Through thickness", "Table 1, bond-line thickness; no unit printed"],
  ], { basis: "Reported test value", method: metlbondMethod, conditions: metlbondConditions, sourcePage: 3, printedPage: 299 }),
};
