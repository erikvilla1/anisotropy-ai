/** The ply an adherend takes from the material library, as the engine resolves it (`anisotropy_engine.library.library_material`), for a list of the values
 * an answer was worked with (ADR-0184 amendment 49). The engine converts the record itself; this only shows what the record holds. */
import library from "../engine/src/anisotropy_engine/data/material-library.json";
import { PSI_MPA } from "./property-numbers";

const MPA: Record<string, number> = { Pa: 1e-6, MPa: 1, GPa: 1e3, psi: PSI_MPA, ksi: PSI_MPA * 1e3, Msi: PSI_MPA * 1e6 };
const MM: Record<string, number> = { mm: 1, m: 1e3, in: 25.4 };
/** The recorded keys each strength is read from, the first one held; all five or none, as in the engine. */
const STRENGTHS = { F1t: ["F1t", "F1t-derived"], F1c: ["F1c", "F1c-derived"], F2t: ["F2t"], F2c: ["F2c"], F6: ["F12", "F12-5pct", "F12-max"] } as const;
const MODULI = ["E1", "E2", "G12", "nu12"] as const;
export type LibraryPlyKey = (typeof MODULI)[number] | keyof typeof STRENGTHS;
/** `values` holds the moduli and, where the record has all five, the strengths. */
export type LibraryPly = { name: string; dataset: string; values: Partial<Record<LibraryPlyKey, number>>; strengths: boolean; thickness: number | null };

/** The ply of a library material in the units an answer is given in; its primary data set where none is named. Null for one the library does not hold. */
export function libraryPly(material: string, dataset: string | undefined, units: { modulus: string; stress: string; length: string }): LibraryPly | null {
  const d = library.datasets.find((each) => each.materialId === material && (dataset === undefined ? each.primary : each.datasetId === dataset));
  if (!d?.elasticInputs) return null;
  const inputs = d.elasticInputs as Record<(typeof MODULI)[number], string>, held = (keys: readonly string[]) => keys.map((key) => d.properties.find((p) => p.key === key)).find((p) => p !== undefined);
  const values: LibraryPly["values"] = {};
  for (const key of MODULI) { const p = held([inputs[key]]); if (p) values[key] = key === "nu12" ? p.value : (p.value * MPA[p.unit]) / MPA[units.modulus]; }
  const found = (Object.keys(STRENGTHS) as (keyof typeof STRENGTHS)[]).map((key) => ({ key, p: held(STRENGTHS[key]) })), strengths = found.every(({ p }) => p !== undefined);
  if (strengths) for (const { key, p } of found) values[key] = (p!.value * MPA[p!.unit]) / MPA[units.stress];
  const ply = held(["tply", "tply-WT"]);
  return { name: d.name, dataset: d.dataset, values, strengths, thickness: ply && ply.unit in MM ? (ply.value * MM[ply.unit]) / MM[units.length] : null };
}
