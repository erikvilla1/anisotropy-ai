/** Whether a figure is a load or a fracture energy, as the engineer answers it. Pure, so `tests/load-or-energy.test.ts` holds it. */
import type { UnreadPart } from "./studio-api";

const A_LOAD = "(?:(?:the|a|my|our|an)\\s+)?(?:applied\\s+|running\\s+|line\\s+)?loads?", AN_ENERGY = "(?:(?:the|a|its|an)\\s+)?(?:fracture\\s+energ(?:y|ies)|energ(?:y|ies)|(?:fracture\\s+)?toughness(?:es)?|G_?I{1,3}c?|energy\\s+release\\s+rates?)";
const EITHER = new RegExp(`^\\s*(?:(?:it|that|this)(?:['’]s|\\s+is|\\s+was)\\s+|(?:they|those|these)(?:['’]re|\\s+are)\\s+|i\\s+mean(?:t)?\\s+)?(?:(${A_LOAD})|${AN_ENERGY})(?=\\s*(?:[.,;!]|$|please\\b|thanks\\b))[\\s.,;!]*`, "i");
/** The answer to "Is 0.4 N/mm the load, or a fracture energy?" said of its figure, since the planner reads the answer after the message and not the question (ADR-0243 amendment 11, and on the joint pages ADR-0184 amendment 63 and ADR-0236 amendment 22); null for any other question or answer. */
export function loadOrEnergy(question: string, message: string): string | null {
  const asked = /^(?:Is|Are) (\S.*?) the loads?, or (?:a fracture energy|fracture energies)\?$/.exec(question.trim()), said = asked && EITHER.exec(message);
  if (!asked || !said) return null;
  const many = question.startsWith("Are"), rest = message.slice(said[0].length).trim();
  return `${asked[1]} ${many ? "are" : "is"} ${said[1] ? (many ? "loads" : "the load") : many ? "fracture energies" : "a fracture energy"}.${rest ? ` ${rest}` : ""}`;
}
/** A plan that came to nothing else than a fracture energy, which no page of a joint or a scarf uses: read whole, and nothing changed. */
export const onlyEnergies = (plan: { state: string; unread: readonly UnreadPart[] }): boolean => plan.state === "refused" && plan.unread.length > 0 && plan.unread.every((p) => p.reason === "fracture_energy");
