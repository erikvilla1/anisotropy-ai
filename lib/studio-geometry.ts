/**
 * The shapes the studio draws (ADR-0051): a plate from the mesh's nodes and quads, extruded by the laminate's thickness, its
 * deformed positions, and where a node set sits. Plain arrays and no three.js import, so `tsx --test` runs the checks. Every
 * number drawn comes from the fea package's preview or fields; a scale factor is a display choice, named as such.
 */

type Vec2 = number[];

/** Two triangles per quad, keeping the quad's orientation (counterclockwise seen from +z). */
export function quadsToTriangles(quads: number[][]): number[] {
  const out: number[] = [];
  for (const [a, b, c, d] of quads) out.push(a, b, c, a, c, d);
  return out;
}

/** The element a picked triangle of the top face belongs to. */
export function elementOfTriangle(triangleIndex: number): number {
  return Math.floor(triangleIndex / 2);
}

/** The edges that belong to one quad only: the plate's outline, each as [a, b] in the quad's order. */
export function boundaryEdges(quads: number[][]): [number, number][] {
  const seen = new Map<string, [number, number]>();
  const counts = new Map<string, number>();
  for (const quad of quads) {
    for (let k = 0; k < 4; k++) {
      const a = quad[k], b = quad[(k + 1) % 4];
      const key = a < b ? `${a}-${b}` : `${b}-${a}`;
      counts.set(key, (counts.get(key) ?? 0) + 1);
      if (!seen.has(key)) seen.set(key, [a, b]);
    }
  }
  return [...counts.entries()].filter(([, n]) => n === 1).map(([key]) => seen.get(key)!);
}

type PlateMesh = {
  positions: number[]; // x, y, z per vertex
  triangles: number[]; // vertex indices, three per triangle: the top face first (two per element), then the bottom, then the walls
  vertexNode: number[]; // the mesh node each vertex stands on
  vertexElement: number[]; // the element each vertex belongs to (a wall takes the element that owns its edge)
  topTriangles: number; // the first triangles: picking one of them picks an element
  elementCount: number;
};

/** The quad that owns each boundary edge, in the same order as `boundaryEdges`. */
export function boundaryOwners(quads: number[][]): number[] {
  const owner = new Map<string, number>();
  const counts = new Map<string, number>();
  quads.forEach((quad, e) => {
    for (let k = 0; k < 4; k++) {
      const a = quad[k], b = quad[(k + 1) % 4];
      const key = a < b ? `${a}-${b}` : `${b}-${a}`;
      counts.set(key, (counts.get(key) ?? 0) + 1);
      if (!owner.has(key)) owner.set(key, e);
    }
  });
  return [...counts.entries()].filter(([, n]) => n === 1).map(([key]) => owner.get(key)!);
}

/**
 * The plate as a closed surface with its own four vertices per element face, so an element can be painted flat with one colour
 * or smoothly with its nodes' colours: the top face at +thickness/2 (two triangles per element, counterclockwise seen from +z),
 * the bottom face at -thickness/2 (reversed) and a wall on every boundary edge. `xy` gives the (deformed) node positions when
 * they differ from `nodes`.
 */
export function plateMesh(nodes: number[][], quads: number[][], thickness: number, xy?: number[][], heights?: number[] | null): PlateMesh {
  const points = xy ?? nodes;
  const positions: number[] = [], triangles: number[] = [], vertexNode: number[] = [], vertexElement: number[] = [];
  const z = thickness / 2;
  const add = (node: number, element: number, height: number) => {
    positions.push(points[node][0], points[node][1], height + (heights ? heights[node] : 0));
    vertexNode.push(node);
    vertexElement.push(element);
    return vertexNode.length - 1;
  };
  quads.forEach((quad, e) => {
    const [a, b, c, d] = quad.map((node) => add(node, e, z));
    triangles.push(a, b, c, a, c, d);
  });
  const topTriangles = triangles.length / 3;
  quads.forEach((quad, e) => {
    const [a, b, c, d] = quad.map((node) => add(node, e, -z));
    triangles.push(a, c, b, a, d, c);
  });
  const edges = boundaryEdges(quads), owners = boundaryOwners(quads);
  edges.forEach(([a, b], k) => {
    const e = owners[k];
    const [at, bt, bb, ab] = [add(a, e, z), add(b, e, z), add(b, e, -z), add(a, e, -z)];
    triangles.push(at, bb, bt, at, ab, bb);
  });
  return { positions, triangles, vertexNode, vertexElement, topTriangles, elementCount: quads.length };
}

/** Red, green, blue per vertex from one colour per node (smooth) or one per element (flat), each as flat RGB triples. */
export function vertexColors(mesh: PlateMesh, by: "node" | "element", colors: number[]): number[] {
  const out: number[] = [];
  const source = by === "node" ? mesh.vertexNode : mesh.vertexElement;
  for (const index of source) out.push(colors[3 * index], colors[3 * index + 1], colors[3 * index + 2]);
  return out;
}

/** One float per vertex from one value per node (smooth) or per element (flat), for the results material (ADR-0063); a value the
 * package did not write is `missing`, a float below every real value. Every vertex of an element in `held` (clamped inside a grip) is
 * `grip`, so the whole element is drawn as the grip and no value of the clamp's is blended into its neighbours (ADR-0063 amendment 4). */
export function fieldAttribute(mesh: PlateMesh, by: "node" | "element", values: (number | null)[], missing: number,
  held: readonly number[] = [], grip = missing): Float32Array {
  const source = by === "node" ? mesh.vertexNode : mesh.vertexElement;
  const clamped = new Set(held);
  const out = new Float32Array(source.length);
  source.forEach((index, i) => {
    if (clamped.size && clamped.has(mesh.vertexElement[i])) { out[i] = grip; return; }
    const v = values[index]; out[i] = v === null || v === undefined || !Number.isFinite(v) ? missing : v;
  });
  return out;
}

/** The outline of one element on the top face, as a closed loop of x, y, z, for the critical element's frame; `heights` lifts each node (a deflection). */
export function elementLoop(nodes: number[][], quad: number[], height: number, heights?: number[] | null): number[][] {
  return quad.map((node) => [nodes[node][0], nodes[node][1], height + (heights ? heights[node] : 0)]);
}

/** Every element edge once, on the top face: the wireframe. Returns pairs of points. */
export function elementEdges(nodes: number[][], quads: number[][], height: number, heights?: number[] | null): number[][][] {
  const seen = new Set<string>();
  const out: number[][][] = [];
  const lift = (node: number) => height + (heights ? heights[node] : 0);
  for (const quad of quads) {
    for (let k = 0; k < 4; k++) {
      const a = quad[k], b = quad[(k + 1) % 4];
      const key = a < b ? `${a}-${b}` : `${b}-${a}`;
      if (seen.has(key)) continue;
      seen.add(key);
      out.push([[nodes[a][0], nodes[a][1], lift(a)], [nodes[b][0], nodes[b][1], lift(b)]]);
    }
  }
  return out;
}

/** The middle of the lengths of some lines, given as pairs of points: how long an element's side is, about. At most five hundred are read. */
export function middleLength(points: ArrayLike<number>): number {
  const count = Math.floor(points.length / 6), every = Math.max(1, Math.ceil(count / 500)), lengths: number[] = [];
  for (let i = 0; i < count; i += every) lengths.push(Math.hypot(points[6 * i + 3] - points[6 * i], points[6 * i + 4] - points[6 * i + 1], points[6 * i + 5] - points[6 * i + 2]));
  return lengths.sort((a, b) => a - b)[Math.floor(lengths.length / 2)] ?? 0;
}

/** A plate's own edges, as pairs of points: the outline of its top and bottom faces, round its holes too, and an upright where the outline
 * turns a corner. A line between two elements is no edge of the part. */
export function outlineOf(nodes: number[][], quads: number[][], thickness: number, heights?: number[] | null): number[] {
  const out: number[] = [], way = new Map<number, [number, number]>(), corners = new Set<number>(), at = (n: number, side: number) => [nodes[n][0], nodes[n][1], (heights ? heights[n] : 0) + (side * thickness) / 2];
  for (const [a, b] of boundaryEdges(quads)) {
    for (const side of [1, -1]) out.push(...at(a, side), ...at(b, side));
    const x = nodes[b][0] - nodes[a][0], y = nodes[b][1] - nodes[a][1], long = Math.hypot(x, y) || 1, now: [number, number] = [x / long, y / long];
    for (const n of [a, b]) {
      const was = way.get(n);
      if (was && Math.abs(was[0] * now[0] + was[1] * now[1]) < 0.87) corners.add(n); // more than 30 degrees
      way.set(n, now);
    }
  }
  for (const n of corners) out.push(...at(n, 1), ...at(n, -1));
  return out;
}

/** Node coordinates moved by their in-plane displacement times a display scale. */
export function deformedPositions(nodes: number[][], displacement: number[][], scale: number): number[][] {
  return nodes.map(([x, y], i) => [x + scale * displacement[i][0], y + scale * displacement[i][1]]);
}

/** The deflection of every node times a display scale, when the package wrote a third component (a shell solve, ADR-0053); else null. */
export function deformedHeights(displacement: number[][], scale: number): number[] | null {
  if (!displacement.length || displacement[0].length < 3) return null;
  return displacement.map((u) => scale * u[2]);
}

/** The mean lift of a node set, so a frame drawn on the deformed plate sits on it. */
export function meanHeight(heights: number[] | null, indices: number[]): number {
  if (!heights || !indices.length) return 0;
  return indices.reduce((sum, i) => sum + (heights[i] ?? 0), 0) / indices.length;
}

/** A display scale that makes the largest displacement about a tenth of the plate's longest side, rounded to one significant digit. */
export function suggestedScale(nodes: number[][], magnitude: number[]): number {
  const largest = Math.max(...magnitude, 0);
  if (largest <= 0) return 1;
  const xs = nodes.map((p) => p[0]), ys = nodes.map((p) => p[1]);
  const size = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
  const raw = 0.1 * size / largest;
  const power = 10 ** Math.floor(Math.log10(raw));
  return Math.max(1, Math.round(raw / power) * power);
}

export function centroid(nodes: number[][], indices: number[]): Vec2 {
  if (!indices.length) return [0, 0];
  let x = 0, y = 0;
  for (const i of indices) { x += nodes[i][0]; y += nodes[i][1]; }
  return [x / indices.length, y / indices.length];
}

export function bounds(nodes: number[][]): { min: Vec2; max: Vec2; size: Vec2 } {
  const xs = nodes.map((p) => p[0]), ys = nodes.map((p) => p[1]);
  const min = [Math.min(...xs), Math.min(...ys)], max = [Math.max(...xs), Math.max(...ys)];
  return { min, max, size: [max[0] - min[0], max[1] - min[1]] };
}

/** A region as it can be drawn on a mesh of `count` nodes: its node numbers that are on the mesh. A number past the end belongs to
 * another mesh (regions read from a setup changed since the results shown); drawing it would read a node that is not there. The same
 * object comes back when every number is on the mesh. */
export function onMesh<T extends { nodes: number[] }>(region: T, count: number): T {
  const on = (i: number) => Number.isInteger(i) && i >= 0 && i < count;
  return region.nodes.every(on) ? region : { ...region, nodes: region.nodes.filter(on) };
}

/** The outline of a node set as the bounding box of its nodes: how a held or loaded tab is framed. */
export function setBox(nodes: number[][], indices: number[]): { min: Vec2; max: Vec2 } | null {
  if (!indices.length) return null;
  const { min, max } = bounds(indices.map((i) => nodes[i]));
  return { min, max };
}

/** A support drawn as a grip (ADR-0063 amendment 4): a region that covers an area and holds it across the coupon or along it and out
 * of its plane is a tab clamped between jaws, so the model draws the jaws, not a symbol per held direction. Returns the region's box,
 * the model's long axis and which end of the box faces away from the model's middle (where a fixed grip's hatching and a moving grip's
 * arrows go), or null for any other support (an edge, a point, a face held out of plane only). */
export function gripOf(nodes: number[][], indices: number[], dofs: readonly number[] | undefined, model: { min: Vec2; size: Vec2 }):
  { box: { min: Vec2; max: Vec2 }; axis: 0 | 1; outer: -1 | 1 } | null {
  const box = setBox(nodes, indices);
  if (!box || !dofs?.includes(3) || !(dofs.includes(1) || dofs.includes(2))) return null;
  const span = [box.max[0] - box.min[0], box.max[1] - box.min[1]];
  const long = Math.max(span[0], span[1]);
  if (long === 0 || Math.min(span[0], span[1]) <= 0.02 * long) return null; // a line, not an area
  const axis: 0 | 1 = model.size[1] >= model.size[0] ? 1 : 0;
  const middle = model.min[axis] + model.size[axis] / 2;
  return { box, axis, outer: (box.min[axis] + box.max[axis]) / 2 < middle ? -1 : 1 };
}

/** One value per node from one value per element: the mean over the elements sharing the node, for a smooth display only. The fea
 * package writes these averages for every field it reports; this helper exists for the checks of the page's own drawing code. */
export function nodeMeans(quads: number[][], nodeCount: number, elementValues: number[]): (number | null)[] {
  const totals = new Array<number>(nodeCount).fill(0), counts = new Array<number>(nodeCount).fill(0);
  quads.forEach((quad, e) => { for (const i of quad) { totals[i] += elementValues[e]; counts[i] += 1; } });
  return totals.map((t, i) => (counts[i] ? t / counts[i] : null));
}

/** A few nodes of a set, spread over it, where the model draws a boundary condition's symbols or a load's arrows (ADR-0110): along a
 * line (an edge, or a set whose box is thin) up to `perLine` nodes from end to end, over an area a `perSide` by `perSide` grid. Each
 * grid point takes the set's nearest node, once; the result is in grid order. An empty set gives none. `inset` keeps an area's grid
 * that share of the box in from its edges, so the symbols sit on a grip's face and leave its edge, where the field changes, in view
 * (ADR-0063 amendment 3); a line still runs end to end. */
export function sampleNodes(nodes: number[][], indices: number[], perSide = 3, perLine = 5, inset = 0): number[] {
  const box = setBox(nodes, indices);
  if (!box) return [];
  const span = [box.max[0] - box.min[0], box.max[1] - box.min[1]];
  const long = Math.max(span[0], span[1]);
  if (long === 0) return [indices[0]];
  const thin = Math.min(span[0], span[1]) <= 0.02 * long;
  const at = (k: number, n: number) => (n === 1 ? 0.5 : k / (n - 1));
  const targets: Vec2[] = [];
  if (thin) {
    const along = span[0] >= span[1] ? 0 : 1;
    for (let k = 0; k < perLine; k += 1) {
      const t: Vec2 = [(box.min[0] + box.max[0]) / 2, (box.min[1] + box.max[1]) / 2];
      t[along] = box.min[along] + at(k, perLine) * span[along];
      targets.push(t);
    }
  } else {
    const inside = (k: number) => inset + (1 - 2 * inset) * at(k, perSide);
    for (let j = 0; j < perSide; j += 1) for (let i = 0; i < perSide; i += 1) targets.push([box.min[0] + inside(i) * span[0], box.min[1] + inside(j) * span[1]]);
  }
  const picked: number[] = [];
  for (const [tx, ty] of targets) {
    let best = -1, bestDistance = Infinity;
    for (const i of indices) {
      const d = (nodes[i][0] - tx) ** 2 + (nodes[i][1] - ty) ** 2;
      if (d < bestDistance) { best = i; bestDistance = d; }
    }
    if (best >= 0 && !picked.includes(best)) picked.push(best);
  }
  return picked;
}
