/** The one line under every answer read from a result that says which case it was solved for (ADR-0099 amendment 19). It is made by code from
 * the stored result, never from the form and never by whoever words the answer, so an answer a model chose or wrote carries it too, and no
 * number of a result can stand for another case unsaid. A page gives the parts it knows; `solvedForFields` gives those of a coupon, a plate
 * or an imported model. */
import { formatNumber } from "./number-format";
import { appliedLoading, loadingOf, loadWords } from "./result-failure";
import { answerOf } from "./studio-answer";
import type { Fields } from "./studio-api";

/** The line of the parts known, in the order given; null where nothing is. */
export function solvedForLine(parts: (string | null | undefined)[]): string | null {
  const known = parts.filter((part): part is string => !!part?.trim());
  return known.length ? `Solved for: ${known.join(", ")}.` : null;
}

const said = (value: number): string => formatNumber(Number(value.toPrecision(4)), { zeros: false });

/** What a stored result was solved with: the material, layup, hole, grips and load as the package titled it, then the size of its own mesh
 * and its thickness. A result with no title says its plies and its load. */
export function solvedForFields(fields: Fields): string | null {
  const { mesh, summary, labels, coupon } = fields, length = labels.length ?? "";
  const titled = /^[^:]*:\s+(.+)$/.exec(coupon?.title ?? "")?.[1] ?? null;
  const across = (axis: number): number => mesh.nodes.reduce(([low, high], n) => [Math.min(low, n[axis]), Math.max(high, n[axis])], [Infinity, -Infinity]).reduce((low, high) => high - low);
  const flat = mesh.nodes.every((n) => n.length < 3 || n[2] === mesh.nodes[0][2]); // a model bent in space has no width and length to say
  const thick = mesh.ply_thickness?.reduce((a, b) => a + b, 0);
  // a coupon lies along y; a plate and an imported model lie as they were drawn. Only a coupon's title says its load, a plate's how many
  const strip = !!titled && coupon?.kind !== "plate", size = mesh.nodes.length && flat ? [said(across(0)), said(across(1))] : null;
  const load = !strip && !/, (?:0|[2-9]|\d\d+) loads$/.test(titled ?? "") && summary.applied;
  return solvedForLine([
    titled ?? (coupon?.layup || (mesh.angles?.length ? `[${mesh.angles.join("/")}]` : null)),
    size && (strip ? `${size[0]} ${length} wide, ${size[1]} ${length} long` : `${size.join(" x ")} ${length}`),
    thick ? `${said(thick)} ${length} thick` : null,
    load ? `${said(Math.abs(load.value))} ${load.unit} applied` : null,
  ]);
}

/** A heading that says itself what was judged and at what load, as `failureVerdict` words it. */
const JUDGES = /^(?:(?:Yes|No), )?(?:it|the \w+) (?:fails|holds)\b.* at /i;

/** The first sentence of every answer read from a result: the loading and the load of the result itself, whatever the question named and
 * however it was said, so no value stands for another case (ADR-0099 amendment 20): "In tension at 1 mm, 16,220 N." Null under a heading
 * that says it already, and for a result that holds no load. */
export function caseSentence(fields: Fields, print: (value: number) => string = said, heading: string | null = null): string | null {
  if (heading && JUDGES.test(heading)) return null;
  const answer = answerOf(fields), { applied } = fields.summary, loading = loadingOf(fields);
  const several = /, (?:[2-9]|\d\d+) loads$/.test(fields.coupon?.title ?? "");
  const load = answer ? appliedLoading(answer, print) ?? loadWords(answer) : several ? "the applied loads" : applied ? `${print(Math.abs(applied.value))} ${applied.unit}` : null;
  return load && `${loading ? `In ${loading} at` : "At"} ${load}.`;
}
