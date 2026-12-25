/** The ground the workspace's models stand on (ADR-0063 amendment 6): light, as an engineer's own programs draw it, or dark, kept in this
 * browser for every model. */
export type ModelGround = "light" | "dark";
const KEY = "anisotropy.model-ground.v1";
const told = new Set<() => void>();
let now: ModelGround | null = null;

const kept = (): ModelGround => { try { return window.localStorage.getItem(KEY) === "dark" ? "dark" : "light"; } catch { return "light"; } };
export const modelGround = (): ModelGround => (now ??= kept());
export function setModelGround(ground: ModelGround): void {
  now = ground;
  try { window.localStorage.setItem(KEY, ground); } catch { /* it then holds until the page is closed */ }
  told.forEach((tell) => tell());
}
export const onModelGround = (tell: () => void): (() => void) => { told.add(tell); return () => { told.delete(tell); }; };
