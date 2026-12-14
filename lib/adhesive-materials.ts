import type { CitedMaterial, CitedProperty, TestEnvironment } from "./curated-materials";
import rawAdhesives from "./adhesive-shear-data.json";
import rawReferences from "./qualification-references.json";

// Structural adhesives in the library (ADR-0230): the shear modulus and apparent shear strength of 18 film and paste adhesives from the
// FAA's public report DOT/FAA/AR-02/97, "Shear Stress-Strain Data for Structural Adhesives" (Wichita State University, 2002), measured
// by ASTM D5656 thick-adherend lap shear at room temperature dry, 180 °F dry and 180 °F wet. Each adhesive is a material of its own;
// its room-temperature column is the record and its hot columns are datasets beside it, each marked with its test environment
// (ADR-0229). lib/adhesive-shear-data.json holds Tables 2 and 3 as printed; where an adhesive has more than one panel (a second bond
// line or a second cure cycle) the first row the table prints is entered and the record says how many more there are. A "**" (the
// report: excessive vibration in the extensometer data) is a modulus not given, never a zero.

type Entry = {
  id: string; name: string; form: "film" | "paste"; table: 2 | 3; page: number; printedPage: number; bondline: string;
  panel: string | null; cureCycle: string | null; RTD: [string, string]; ETD: [string, string]; ETW: [string, string]; otherRows: number;
};
export const adhesiveShearData = rawAdhesives as Entry[];

const reference = (rawReferences as unknown as Record<string, CitedMaterial["source"]>)["faa-ar-02-97"];
const reviewedOn = "2026-12-14";
const recordRevision = "2026-12-14.1";

const ENVIRONMENTS: { code: "RTD" | "ETD" | "ETW"; environment: TestEnvironment; words: string }[] = [
  { code: "RTD", environment: { code: "RTD", temperatureF: 76, moisture: "dry" }, words: "Room temperature, dry, as the report's RTD: tested at 76 °F (24.4 °C)." },
  { code: "ETD", environment: { code: "ETD", temperatureF: 180, moisture: "dry" }, words: "Hot and dry, as the report's ETD: tested at 180 °F (82.2 °C) after a 3 minute soak." },
  { code: "ETW", environment: { code: "ETW", temperatureF: 180, moisture: "wet" },
    words: "Hot and wet, as the report's ETW: held at 145 °F and 85% relative humidity for 1000 hours (about 42 days; not stated to be moisture equilibrium), then tested at 180 °F (82.2 °C)." },
];

const METHOD = "ASTM D5656 thick-adherend lap shear; 0.375 in 2024-T3 aluminium adherends, phosphoric-acid anodized and primed; shear strain by two KGR-type extensometers";

function panelWords(entry: Entry): string {
  const said = [`bond line ${entry.bondline} in`];
  if (entry.cureCycle) said.push(`cure cycle ${entry.cureCycle}`);
  if (entry.panel) said.push(`panel ${entry.panel}`);
  return said.join(", ");
}

function adhesiveDataset(entry: Entry, at: (typeof ENVIRONMENTS)[number]): CitedMaterial {
  const [strength, modulus] = entry[at.code];
  const column = `Table ${entry.table} (printed p. ${entry.printedPage}), ${at.code} column, ${panelWords(entry)}`;
  const conditions = `${at.words} ${entry.form === "film" ? "Film" : "Paste"} adhesive ${entry.name}, ${panelWords(entry)}.`;
  const property = (key: string, label: string, printed: string, unit: string, basis: string, direction: string): CitedProperty => ({
    key, label, value: Number(printed), unit, basis, direction, method: METHOD, conditions, sourcePage: entry.page, printedPage: entry.printedPage,
    evidence: `${column}; mean of the two specimens tested`, sourceValue: Number(printed), sourceUnit: unit,
    ...(String(Number(printed)) === printed ? {} : { printedFigures: printed }),
  } as CitedProperty);
  const properties: CitedProperty[] = [
    property("tau-apparent", "Apparent shear strength", strength, "ksi", "Mean of two specimens", "Adhesive shear"),
    ...(modulus === "**" ? [] : [property("G-adhesive", "Shear modulus", modulus, "Msi", "Mean of two specimens", "Adhesive shear")]),
    { ...property("bondline", "Bond-line thickness of the tested panel", entry.bondline, "in", "Reported panel property", "Through thickness"),
      evidence: `${column}; the panel's average bond line` },
  ];
  const primary = at.code === "RTD";
  return {
    id: entry.id, name: entry.name, family: "Structural adhesive", architecture: entry.form === "film" ? "Film adhesive" : "Paste adhesive",
    datasetId: `faa-ar-02-97-${entry.id}-2002-${at.code.toLowerCase()}-measured-v1`,
    dataset: primary ? "FAA 2002 · ASTM D5656 means" : `FAA 2002 · ${at.code} ${at.environment.temperatureF} °F ${at.environment.moisture} · ASTM D5656 means`,
    conditions, reviewedOn, recordRevision, environment: at.environment,
    application: "The adhesive's shear modulus and apparent shear strength for a bonded joint or repair at the stated condition: research "
      + "data from two specimens per condition, not design allowables. The thick-adherend test measures the adhesive's own shear response, "
      + "with little peel, not the strength of a bonded joint.",
    source: { ...reference, page: entry.page, printedPage: entry.printedPage },
    recordDetails: [
      `DOT/FAA/AR-02/97, Table ${entry.table}: two specimens per condition, each panel's mean printed to four decimals; ${at.code} column.`,
      ...(modulus === "**" ? ["The report gives no shear modulus here: its note says the extensometer data had excessive vibration."] : []),
      ...(entry.otherRows ? [`The table prints ${entry.otherRows} more row${entry.otherRows > 1 ? "s" : ""} for this adhesive (another bond line or cure cycle); `
        + "only the first is entered, and the values differ between rows, so a joint at another bond line should be checked against the report."] : []),
      "The report notes that thick adherends reduce peel, so the values characterise the adhesive rather than a joint (printed p. 1).",
    ],
    properties,
  };
}

/** Each adhesive of the report, its room-temperature dataset first and its two hot datasets after it. */
export const adhesiveMaterials: CitedMaterial[] = adhesiveShearData.map(entry => adhesiveDataset(entry, ENVIRONMENTS[0]));
export function adhesiveDatasets(material: CitedMaterial): CitedMaterial[] {
  const entry = adhesiveShearData.find(e => e.id === material.id && material.datasetId.startsWith("faa-ar-02-97-"));
  return entry ? ENVIRONMENTS.slice(1).map(at => adhesiveDataset(entry, at)) : [];
}
