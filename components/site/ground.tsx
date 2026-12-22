/** The stress ground (ADR-0228 amendment 11; app/site.css, the stress ground): a stress plot's blue under a faint mesh,
 * with two bands of the scale's colours that go across it from the top left corner to the bottom right. It is the ground
 * of the opening and of the screen the first window opens into (the lead, 2026-12-22: "animated stress cureves with some
 * of the super faint grid style like shown in the old pic", and of the second screen "the same type of dynamic stress
 * background from intro loading"). The stylesheet draws and moves all of it; this is only what it is drawn on. A
 * decoration, hidden from assistive technology. */
export function StressGround() {
  return (
    <span className="an-ground" aria-hidden="true">
      <i />
      <i />
    </span>
  );
}
