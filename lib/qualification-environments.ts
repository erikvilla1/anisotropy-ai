import type { CitedMaterial, CitedProperty, TestEnvironment } from "./curated-materials";
import rawEnvironments from "./qualification-environments.json";
import { propertySymbol } from "./property-symbols";

// The cold, hot and hot-wet columns of the NCAMP reports whose room-temperature column the library already holds (ADR-0229).
// Each environment is a dataset of its own beside the room-temperature record, from the same report: its values are the measured
// means of the report's Table 2-1 for that environment, each cited to the individual test summary page that prints the same value
// in the same environment's column (a longitudinal strength back-calculated from cross-ply tests, printed only in Table 2-1, is
// cited there).
// lib/qualification-environments.json holds the values exactly as printed; tests/qualification-environments.test.ts holds every
// environment to its room-temperature record (labels, units, methods, the source) so the two cannot drift apart.

type Value = [key: string, printed: string, page: number];
type Environment = { code: string; temperatureF: number; moisture: TestEnvironment["moisture"]; values: Value[] };
type Report = { base: string; summaryPage: number; definitionsPage: number; environments: Environment[] };
export const qualificationEnvironments = rawEnvironments as Report[];

const reviewedOn = "2026-12-14";
const recordRevision = "2026-12-14.1";

/** °F to °C as the records print it: one decimal, a minus sign. */
function celsius(fahrenheit: number): string {
  const c = Math.round((fahrenheit - 32) * 5 / 9 * 10) / 10;
  return `${c < 0 ? "−" : ""}${Math.abs(c).toFixed(1)} °C`;
}
function fahrenheit(value: number): string {
  return `${value < 0 ? "−" : ""}${Math.abs(value)} °F`;
}

/** The environment in words first, then its numbers, so the reference shelf (which keeps words only) still says what it is. */
function environmentWords(environment: Environment, definitionsPage: number): string {
  const heat = environment.temperatureF < 32 ? "Cold" : "Hot";
  const at = `${fahrenheit(environment.temperatureF)} (${celsius(environment.temperatureF)})`;
  const said = environment.moisture === "wet"
    ? `Hot and wet, as the report's ${environment.code}: conditioned to moisture equilibrium at 160 °F and 85% relative humidity before the test.`
    : environment.moisture === "ambient"
      ? `${heat}, in ambient moisture, as the report's ${environment.code}: kept in laboratory air, not dried, before the test.`
      : `${heat} and dry, as the report's ${environment.code}.`;
  return `${said} Tested at ${at}. The report defines its test environments on p. ${definitionsPage}.`;
}

/** The environment in a short label: "ETW 250 °F wet". */
export function environmentLabel(environment: TestEnvironment): string {
  return `${environment.code} ${fahrenheit(environment.temperatureF)} ${environment.moisture}`;
}

const shearMax = { label: "Shear strength · maximum, before 5% strain", basis: "Measured mean" };

function environmentDataset(base: CitedMaterial, report: Report, environment: Environment): CitedMaterial {
  const byKey = new Map(base.properties.map(p => [p.key, p]));
  const shear = byKey.get("F12-offset") ?? byKey.get("F12-5pct");
  const said = base.conditions.split(". ").slice(1).join(". ");
  const conditions = environmentWords(environment, report.definitionsPage) + (said ? ` ${said}` : "");
  const values: CitedProperty[] = environment.values.map(([key, printed, page]) => {
    const like = key === "F12-max" ? shear : byKey.get(key);
    if (!like) throw new Error(`${base.datasetId}: no room-temperature property to take ${key}'s label from`);
    const value = Number(printed);
    const derived = key === "F1c-derived" || key === "F1t-derived";
    return {
      key, value, unit: like.unit, symbol: key === "F12-max" ? propertySymbol("F12") : like.symbol ?? propertySymbol(key),
      label: key === "F12-max" ? shearMax.label : like.label, basis: key === "F12-max" ? shearMax.basis : like.basis,
      direction: like.direction, method: like.method, conditions, sourcePage: page,
      evidence: derived
        ? `Table 2-1 (p. ${report.summaryPage}), measured ${environment.code} column; derived from cross-ply tests with a back-out factor`
        : `Table 2-1 (p. ${report.summaryPage}), measured ${environment.code} column; the same mean in the ${environment.code} column of the individual test summary`,
      ...(String(value) === printed ? {} : { printedFigures: printed }),
    };
  });
  // The ply's nominal thickness and the resin's glass transition come from the same report and hold in every environment.
  const shared = ["tply", "Tg-dry", "Tg-wet"].flatMap(key => byKey.get(key) ?? []).map(p => ({ ...p, conditions }));
  const has = new Set(values.map(p => p.key));
  const elastic = ["E1t", "E2t", "G12", "nu12"].every(key => has.has(key));
  const code = environment.code.toLowerCase();
  const datasetId = base.datasetId.replace(/-(rtd|rta)-measured-v\d+$/, `-${code}-measured-v1`);
  if (datasetId === base.datasetId) throw new Error(`${base.datasetId}: not a room-temperature measured dataset id`);
  return {
    id: base.id, name: base.name, family: base.family, architecture: base.architecture,
    datasetId, dataset: `${base.dataset.replace(/ · measured means$/, "")} · ${environmentLabel(environment)} · measured means`,
    conditions, reviewedOn, recordRevision,
    environment: { code: environment.code, temperatureF: environment.temperatureF, moisture: environment.moisture },
    ...(elastic ? { elasticInputs: base.elasticInputs } : {}),
    application: `The same material tested ${environment.moisture === "wet" ? "hot and wet" : environment.temperatureF < 32 ? "cold" : "hot"}, `
      + `for checking a part at ${fahrenheit(environment.temperatureF)} ${environment.moisture === "dry" ? "dry" : environment.moisture === "wet" ? "after moisture uptake" : "in ambient moisture"}. `
      + (elastic ? "" : "The report tested only some properties here, so this set gives no elastic ply input. ")
      + "Strengths are test means, not design allowables.",
    source: { ...base.source, page: report.summaryPage },
    supportingReferences: base.supportingReferences,
    recordDetails: [
      `${environment.code} column of the same NCAMP report as the room-temperature record (${base.dataset}): Table 2-1 on p. ${report.summaryPage}, `
        + `each value also read on its individual test summary page.`,
      "Measured means only; the report's normalized columns and statistical B-basis values are not entered here.",
    ],
    properties: [...values, ...shared],
  };
}

/** Every environment dataset taken from a room-temperature record, in the report's order; none for a record without them. */
export function environmentDatasets(base: CitedMaterial): CitedMaterial[] {
  const report = qualificationEnvironments.find(r => r.base === base.datasetId);
  return report ? report.environments.map(environment => environmentDataset(base, report, environment)) : [];
}
