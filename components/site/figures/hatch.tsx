/** A ply's lines as an SVG pattern: parallel strokes at the ply's angle, counted counterclockwise from the figure's x axis as
 * a layup is written. Put it in a figure's <defs> and fill a shape with `url(#id)`. Ids are a document's, so each use names
 * its own. */
export function Hatch({ id, angle, gap = 7, color = "#38c880", width = 1, opacity = 0.7 }: { id: string; angle: number; gap?: number; color?: string; width?: number; opacity?: number }) {
  return (
    <pattern id={id} width={gap} height={gap} patternUnits="userSpaceOnUse" patternTransform={`rotate(${-angle})`}>
      <line x1="0" y1={gap / 2} x2={gap} y2={gap / 2} stroke={color} strokeWidth={width} strokeOpacity={opacity} />
    </pattern>
  );
}
