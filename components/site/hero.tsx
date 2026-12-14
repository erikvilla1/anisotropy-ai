"use client";

import { useEffect, useRef, useState } from "react";
import { hero } from "@/lib/site-content";
import { beatAt, frameAt, HELD, LIGHT, lightAt } from "@/lib/site-graphics";
import { tribarLights, tribarPhoto } from "@/lib/site-media";

const clamp = (x: number) => Math.min(1, Math.max(0, x));
const SIDES = ["left", "right", "up", "down"] as const;

/** The object of the page's first stage (ADR-0228 amendments 1 to 6): the logo's triangle in carbon fiber. It stands
 * beside the stage's words, closed, as the logo draws it.
 *
 * It is a picture: a studio render of the logo's triangle (lib/site-media.ts, `tribarPhoto`), there from the server's own
 * page, before any script. The lead chose it on 2026-12-14 over the scene drawn live, of which he had said "it looks
 * kinda cartoonish still"; the live scene is gone (amendment 6). It answers the pointer in two ways, and neither can open
 * the triangle, because nothing in the picture moves against anything else:
 *
 *   - it leans as a picture does, tilted a few degrees, the pointer's side toward the eye (`--lean-x`, `--lean-y`;
 *     app/site.css), and settles back a little after the pointer stops;
 *   - the light goes with the pointer over the carbon. Four more renders of the same picture, each with the studio's
 *     light moved one way, lie over the first, and each is shown as far as the pointer is that way (`lightAt`,
 *     lib/site-graphics.ts). While the pointer rests the light wanders a little by itself. They are fetched only where
 *     there is a pointer to follow and motion is wanted: a phone, and a visitor who asks for reduced motion, have the one
 *     picture.
 *
 * This is also the stage's own clock. It measures how far the page is through the stage and says so to the stylesheet:
 * on a wide window the stage is held and its words change in place, the hero for the problem's statement and that for
 * its lines (`data-frame` and `--beat`; lib/site-graphics.ts has the beats, app/site.css draws them). */
export function StageObject() {
  const box = useRef<HTMLDivElement>(null);
  const lights = useRef<Partial<Record<(typeof SIDES)[number], HTMLImageElement | null>>>({});
  /** Whether the moved-light pictures are on the page. */
  const [lit, setLit] = useState(false);

  useEffect(() => {
    const element = box.current;
    const stage = element?.closest<HTMLElement>(".an-stage");
    if (!element || !stage) return;
    const wide = window.matchMedia("(min-width: 900px)");
    const held = window.matchMedia(HELD);
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    /** The light follows where there is a pointer that hovers, and motion is wanted. */
    const follows = !still && window.matchMedia("(hover: hover) and (pointer: fine)").matches;
    setLit(follows);
    let frame = 0;
    let seen = true;
    const measure = () => {
      frame = 0;
      let progress = 0;
      if (wide.matches) {
        // Beside the text: the object is held in the window for the whole stage.
        const at = stage.getBoundingClientRect();
        const span = at.height - window.innerHeight;
        progress = span > 0 ? clamp(-at.top / span) : 0;
      } else {
        // Under the title: from when all of it is in the window until it has left by the top.
        const at = element.getBoundingClientRect();
        progress = clamp((window.innerHeight * 0.09 - at.top) / (at.height * 0.8));
      }
      if (held.matches) {
        // The window is held and the stage's words change in place.
        const beat = beatAt(progress);
        const was = stage.dataset.frame;
        stage.dataset.frame = String(frameAt(beat));
        stage.style.setProperty("--beat", String(beat));
        // back at the hero, the object is seen again: its light goes on
        if (was !== "0" && stage.dataset.frame === "0") wake();
      } else {
        delete stage.dataset.frame;
        stage.style.removeProperty("--beat");
      }
      stage.style.setProperty("--stage-p", progress.toFixed(4));
    };
    // The hero's button is the one thing in the stage that the keyboard reaches. When it is reached while another frame
    // stands in the hero's place, the page goes back to the hero, so what has the focus is what is seen.
    const onFocus = (event: FocusEvent) => {
      if (!held.matches || stage.dataset.frame === "0" || !(event.target instanceof Element) || !event.target.closest(".an-hero")) return;
      window.scrollTo({ top: stage.getBoundingClientRect().top + window.scrollY, behavior: "instant" });
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(measure);
    };

    // The lean and the light. Both follow the pointer while it moves and let go a little after it stops. Where the light
    // follows it also wanders while the pointer rests, so this runs for as long as the object is seen: in the window,
    // and not under the black of the held stage's later frames (app/site.css); where it does not, only while there is a
    // lean to draw.
    const covered = () => stage.dataset.frame !== undefined && stage.dataset.frame !== "0";
    const pointer = { x: 0, y: 0, at: -1e9 };
    const lean = { x: 0, y: 0, frame: 0, last: 0 };
    const draw = (now: number) => {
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
      if (seen && !covered() && (follows || !settled)) lean.frame = requestAnimationFrame(draw);
    };
    function wake() {
      if (lean.frame || !seen || covered()) return;
      lean.last = performance.now();
      lean.frame = requestAnimationFrame(draw);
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
    // For a visitor who asks for reduced motion the object stands as the logo draws it, and the scroll plays nothing.
    if (!still) {
      measure();
      window.addEventListener("scroll", onScroll, { passive: true });
      window.addEventListener("resize", onScroll);
      window.addEventListener("pointermove", onPointer, { passive: true });
      stage.addEventListener("focusin", onFocus);
    }
    return () => {
      cancelAnimationFrame(frame);
      cancelAnimationFrame(lean.frame);
      watch.disconnect();
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      window.removeEventListener("pointermove", onPointer);
      stage.removeEventListener("focusin", onFocus);
      delete stage.dataset.frame;
      stage.style.removeProperty("--beat");
    };
  }, []);

  return (
    <div ref={box} className="an-object" role="img" aria-label={hero.object}>
      {/* the object's own frame: app/site.css says where in the object's room it stands and how large */}
      <div className="an-object-frame">
        <span className="an-object-shadow" aria-hidden="true" />
        {/* what leans to the pointer: the picture, and over it the same picture with its light moved each way */}
        <div className="an-object-tilt">
          <img className="an-object-photo" src={tribarPhoto.src} width={tribarPhoto.width} height={tribarPhoto.height} alt="" decoding="async" fetchPriority="high" />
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
