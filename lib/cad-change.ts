/**
 * A change the CAD assistant shows over a part (the coupon's, the wing's and the repair's CAD pages, ADR-0149): its card's heading, and
 * the line it adds when the part's check fails with the change. Such a change cannot be applied, so the card says that in its heading and
 * names the next step, as every refusal does (the `chat-answer-quality` skill, criterion 11); Ignore stays, to put the change away.
 */

/** Whether a change shown can be made: the part's check, with the change, is not "fail". */
export const changeFails = (judged: { state: string } | null): boolean => judged?.state === "fail";

/** The card's heading: "Shown over the repair", or, when the part cannot be made with the change, says so. */
export function shownHeading(part: string, fails: boolean): string {
  return fails ? `Shown, but the ${part} can't be made with it` : `Shown over the ${part}`;
}

/** The next step under a change the part cannot be made with. */
export const FAILS_NEXT = "Say a further change that makes it fit, or Ignore it to put it away.";
