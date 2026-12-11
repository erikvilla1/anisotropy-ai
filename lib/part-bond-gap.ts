/** The gap between sheets bonded face to face follows their layups (ADR-0206 amendment 26). A part stated as two sheets, one laid on
 * the other, is drawn before its layups are known, at the design's own gap. Once the setup bonds the walls, the setup's check says
 * how far apart their middles lie as drawn (`gap_mm`) and how far apart they lie bonded (`bonded_gap_mm`: half of each layup's
 * thickness and the adhesive's). Where the description lays its sheets at one named size and every bond asks for the same change,
 * that size becomes what the bond asks for. Pure: it reads the description and the check and answers the size to change, or null
 * when the drawing already fits, when nothing says which size the gap is, or when the bonds ask for different changes (the check's
 * own words then stand). */

export type BondRead = { gap_mm?: unknown; bonded_gap_mm?: unknown; is?: unknown };
export type GapChange = { size: string; was: number; becomes: number };

const FITS_MM = 1e-4; // a gap this near what the bond asks for is drawn right
const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);

/** The one named size the description lays its sheets at, or null: a sheet laid at a number, at a size scaled or added to, or sheets
 * laid at different sizes name no one size to change. */
export function gapSize(description: unknown): string | null {
  if (!isRecord(description) || !Array.isArray(description.moves)) return null;
  const names = new Set<string>();
  for (const move of description.moves) {
    if (!isRecord(move) || !isRecord(move.on)) continue;
    const gap = move.on.gap_mm;
    if (!isRecord(gap) || typeof gap.size !== "string" || Object.keys(gap).length !== 1) return null;
    names.add(gap.size);
  }
  return names.size === 1 ? [...names][0] : null;
}

export function gapChange(description: unknown, connections: unknown): GapChange | null {
  const size = gapSize(description);
  if (!size || !isRecord(description) || !isRecord(description.sizes) || !Array.isArray(connections)) return null;
  const was = description.sizes[size];
  if (typeof was !== "number" || !Number.isFinite(was)) return null;
  const asked: number[] = [];
  for (const bond of connections as BondRead[]) {
    if (!isRecord(bond) || bond.is !== "bonded") continue;
    if (typeof bond.gap_mm !== "number" || typeof bond.bonded_gap_mm !== "number") return null; // a bond the check could not measure
    asked.push(bond.bonded_gap_mm - bond.gap_mm);
  }
  if (!asked.length || asked.some((change) => Math.abs(change - asked[0]) > FITS_MM) || Math.abs(asked[0]) <= FITS_MM) return null;
  const becomes = Math.round((was + asked[0]) * 1e6) / 1e6;
  return becomes > 0 ? { size, was, becomes } : null;
}
