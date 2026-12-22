"use client";

import { useEffect, useRef, useState } from "react";
import { hero } from "@/lib/site-content";
import { HELD, LIGHT, lightAt, OBJECT, STAGE, stageAt } from "@/lib/site-graphics";
import { fieldGround, tribarLights, tribarPhoto } from "@/lib/site-media";

const SIDES = ["left", "right", "up", "down"] as const;
/** What the script says to the stylesheet about the stage (app/site.css, the held stage). */
const SAID = ["--shut", "--lift", "--turn", "--dusk"] as const;

/** The object of the page's stage (ADR-0228 amendments 6, 8 and 9): the logo's triangle in carbon fiber, on the screen
 * the first window opens into, over the word the company is named for. Round it lies the stress round a hole of its own
 * shape, in the scale's colours (lib/site-media.ts, `fieldGround`): the screen's ground.
 *
 * It is a picture: a studio render of the logo's triangle (lib/site-media.ts, `tribarPhoto`), there from the server's own
 * page, before any script. The lead chose it on 2026-12-14 over a scene drawn live. It answers the pointer in two ways,
 * and neither can open the triangle, because nothing in the picture moves against anything else:
 *
 *   - it leans as a picture does, tilted a few degrees, the pointer's side toward the eye (`--lean-x`, `--lean-y`;
 *     app/site.css), and settles back a little after the pointer stops;
 *   - the light goes with the pointer over the carbon. Four more renders of the same picture, each with the studio's
 *     light moved one way, lie over the first, and each is shown as far as the pointer is that way (`lightAt`,
 *     lib/site-graphics.ts). While the pointer rests the light wanders a little by itself. They are fetched only where
 *     there is a pointer to follow and motion is wanted: a phone, and a visitor who asks for reduced motion, have the one
 *     picture.
 *
 * This is also the stage's own clock. On a window wide and tall enough the first window is held while the stage is
 * scrolled through, and the scroll turns it into the name's screen (app/site.css, the held stage): the first window's
 * picture draws in to a card and goes up out of the window, and the logo's mark, which stays where it was in the middle
 * of the window, becomes this triangle and grows (the lead, 2026-12-22: the logo does what the reference's does on the
 * scroll, without turning, and becomes "the 3d carbon fiber version of itself"). This reads how far the page is through
 * the stage and says so to the stylesheet: how far the picture has drawn in (`--shut`) and gone up (`--lift`), how far
 * the mark has become the triangle (`--turn`), how far the screen has gone to the next section's black (`--dusk`), and
 * whether the name's words are due (`data-frame`). It also says where the triangle's middle stands (`--object-y`), which
 * is where the mark stands, and how small the triangle is when it is the mark's size (`--mark-s`). What it says follows
 * the scroll a moment behind, eased, so a wheel's steps are not seen. */
export function StageObject() {
  const box = useRef<HTMLDivElement>(null);
  const lights = useRef<Partial<Record<(typeof SIDES)[number], HTMLImageElement | null>>>({});
  /** Whether the moved-light pictures are on the page. */
  const [lit, setLit] = useState(false);

  useEffect(() => {
    const element = box.current;
    const stage = element?.closest<HTMLElement>(".an-stage");
    const name = element?.closest<HTMLElement>(".an-name");
    const first = stage?.querySelector<HTMLElement>(".an-hero");
    if (!element || !stage || !name || !first) return;
    const held = window.matchMedia(HELD);
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    /** The light follows where there is a pointer that hovers, and motion is wanted. */
    const follows = !still && window.matchMedia("(hover: hover) and (pointer: fine)").matches;
    setLit(follows);
    let frame = 0;
    let seen = true;
    /** How far the page is through the stage, and how far what is drawn has followed it. */
    let target = 0, shown = -1;

    /** Where the triangle's middle stands, down from the top of the name's screen, and how small the triangle is when it
     * is as wide as the first window's mark. */
    const place = () => {
      const [around, at] = [name.getBoundingClientRect(), element.getBoundingClientRect()];
      stage.style.setProperty("--object-y", `${(at.top - around.top + OBJECT.down * at.height).toFixed(1)}px`);
      // the mark's own width, whatever the stage has scaled it to
      const mark = first.querySelector<HTMLElement>(".an-hero-mark")?.offsetWidth ?? 0;
      if (mark > 0 && at.width > 0) stage.style.setProperty("--mark-s", (mark / (OBJECT.wide * at.width)).toFixed(4));
    };
    const draw = () => {
      frame = 0;
      if (!held.matches) {
        delete stage.dataset.frame;
        for (const value of SAID) stage.style.removeProperty(value);
        shown = -1;
        return;
      }
      // toward where the page is, a share of the way each frame; the first frame is drawn where the page is
      shown = shown < 0 ? target : shown + (target - shown) * STAGE.follow;
      if (Math.abs(target - shown) < 0.0004) shown = target;
      const at = stageAt(shown);
      stage.style.setProperty("--shut", at.shut.toFixed(4));
      stage.style.setProperty("--lift", at.lift.toFixed(4));
      stage.style.setProperty("--turn", at.turn.toFixed(4));
      stage.style.setProperty("--dusk", at.dusk.toFixed(4));
      stage.dataset.frame = String(at.frame);
      // once the triangle is seen its light goes on (it stops by itself while the first window covers the triangle)
      wake();
      if (shown !== target) frame = requestAnimationFrame(draw);
    };
    const measure = () => {
      const around = stage.getBoundingClientRect();
      const span = around.height - window.innerHeight;
      target = span > 0 ? Math.min(1, Math.max(0, -around.top / span)) : 0;
      if (!frame) frame = requestAnimationFrame(draw);
    };
    const onResize = () => {
      place();
      shown = -1;
      measure();
    };

    // The lean and the light. Both follow the pointer while it moves and let go a little after it stops. Where the light
    // follows it also wanders while the pointer rests, so this runs for as long as the object is seen: in the window,
    // and not while the first window still covers it on the held stage; where it does not, only while there is a lean
    // to draw.
    const covered = () => stage.dataset.frame !== undefined && Number.parseFloat(stage.style.getPropertyValue("--turn") || "0") < 0.02;
    const pointer = { x: 0, y: 0, at: -1e9 };
    const lean = { x: 0, y: 0, frame: 0, last: 0 };
    const tilt = (now: number) => {
      lean.frame = 0;
      const delta = Math.min(Math.max(now - lean.last, 0) / 1000, 0.1);
      lean.last = now;
      const idle = (performance.now() - pointer.at) / 1000;
      const hold = idle < 0.7 ? 1 : Math.exp(-(idle - 0.7) * 2.4);
      const follow = 1 - Math.exp(-delta * 4.5);
      lean.x += (pointer.x * hold - lean.x) * follow;
      lean.y += (pointer.y * hold - lean.y) * follow;
      const settled = idle > 0.7 && Math.abs(lean.x) < 0.002 && Math.abs(lean.y) < 0.002;
      element.style.setProperty("--lean-x", settled ? "0" : lean.x.toFixed(4));
      element.style.setProperty("--lean-y", settled ? "0" : lean.y.toFixed(4));
      if (follows) {
        const seconds = now / 1000;
        const light = lightAt(
          lean.x * LIGHT.reach + LIGHT.drift * Math.sin(seconds * LIGHT.slow[0]),
          lean.y * LIGHT.reach + LIGHT.drift * Math.sin(seconds * LIGHT.slow[1] + 1.3),
        );
        for (const side of SIDES) {
          const picture = lights.current[side];
          // a picture that has not come yet shows nothing: the light never waits on the network
          if (picture) picture.style.opacity = picture.complete && picture.naturalWidth > 0 ? light[side].toFixed(3) : "0";
        }
      }
      if (seen && !covered() && (follows || !settled)) lean.frame = requestAnimationFrame(tilt);
    };
    function wake() {
      if (lean.frame || !seen || covered()) return;
      lean.last = performance.now();
      lean.frame = requestAnimationFrame(tilt);
    }
    const onPointer = (event: PointerEvent) => {
      if (event.pointerType !== "mouse") return;
      pointer.x = (event.clientX / window.innerWidth) * 2 - 1;
      pointer.y = (event.clientY / window.innerHeight) * 2 - 1;
      pointer.at = performance.now();
      wake();
    };
    const watch = new IntersectionObserver(([entry]) => {
      seen = entry.isIntersecting;
      if (seen && follows) wake();
    });
    watch.observe(element);
    place();
    // For a visitor who asks for reduced motion the stage is two plain screens, and the scroll plays nothing.
    if (!still) {
      measure();
      window.addEventListener("scroll", measure, { passive: true });
      window.addEventListener("resize", onResize);
      window.addEventListener("pointermove", onPointer, { passive: true });
      void document.fonts?.ready.then(place);
    }
    return () => {
      cancelAnimationFrame(frame);
      cancelAnimationFrame(lean.frame);
      watch.disconnect();
      window.removeEventListener("scroll", measure);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("pointermove", onPointer);
      delete stage.dataset.frame;
      for (const value of SAID) stage.style.removeProperty(value);
    };
  }, []);

  return (
    <div ref={box} className="an-object" role="img" aria-label={hero.object}>
      {/* the screen's ground: the stress round a hole of the triangle's shape, laid with that hole under the triangle */}
      <img className="an-object-field" src={fieldGround.src} width={fieldGround.width} height={fieldGround.height} alt="" decoding="async" fetchPriority="low" />
      <div className="an-object-frame">
        <span className="an-object-shadow" aria-hidden="true" />
        {/* what leans to the pointer: the picture, and over it the same picture with its light moved each way */}
        <div className="an-object-tilt">
          <img className="an-object-photo" src={tribarPhoto.src} width={tribarPhoto.width} height={tribarPhoto.height} alt="" decoding="async" />
          {lit
            ? SIDES.map((side) => (
                <img
                  key={side}
                  ref={(picture) => {
                    lights.current[side] = picture;
                  }}
                  className="an-object-photo an-object-light"
                  data-light={side}
                  src={tribarLights[side].src}
                  width={tribarLights[side].width}
                  height={tribarLights[side].height}
                  alt=""
                  decoding="async"
                  fetchPriority="low"
                />
              ))
            : null}
        </div>
      </div>
    </div>
  );
}
