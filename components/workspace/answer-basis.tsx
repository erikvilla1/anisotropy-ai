/** What the answer under it was worked with, where that is not all the engineer's (lib/worked-with.ts): a last message that changed
 * nothing, and the values that are still the example's. Nothing where neither is so. */
export function AnswerBasis({ lines, testId = "answer-basis" }: { lines: (string | null)[]; testId?: string }) {
  const said = lines.filter((line): line is string => line !== null);
  if (!said.length) return null;
  return <div className="cv-answer-basis" role="note" data-testid={testId}>{said.map((line) => <p key={line}>{line}</p>)}</div>;
}
