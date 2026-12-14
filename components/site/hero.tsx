"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { LoopVideo } from "@/components/site/loop-video";
import type { TribarLive } from "@/components/site/tribar";
import { hero } from "@/lib/site-content";
import { beatAt, drawsInSoftware, frameAt, HELD } from "@/lib/site-graphics";
import { tribarPhoto, tribarStill } from "@/lib/site-media";

/* The object's own code (three.js and the scene) is fetched after the page is up, and never on the server. */
const Tribar = dynamic(() => import("@/components/site/tribar"), { ssr: false });

const clamp = (x: number) => Math.min(1, Math.max(0, x));

/** Whether this browser draws WebGL with the graphics hardware. One that has no WebGL, or draws it in software, keeps the
 * still picture: in software the scene comes at two or three frames a second and the page scrolls at that rate with it
 * (a headless Chromium on SwiftShader, 2026-12-13). The browser is asked twice: for a context it would not give if it
 * came with a major cost, and for the name of what draws it, because some give the context anyway. A browser that hides
 * the name is taken at its word, and the scene's own watch on its first frames (components/site/tribar.tsx) is the last
 * check. */
function drawnByHardware(): boolean {
  try {
    const probe = document.createElement("canvas");
    const asked = { failIfMajorPerformanceCaveat: true };
    const gl = (probe.getContext("webgl2", asked) ?? probe.getContext("webgl", asked)) as WebGLRenderingContext | null;
    if (!gl) return false;
    const names = gl.getExtension("WEBGL_debug_renderer_info");
    const renderer = String(gl.getParameter(names ? names.UNMASKED_RENDERER_WEBGL : gl.RENDERER) ?? "");
    gl.getExtension("WEBGL_lose_context")?.loseContext();
    return !drawsInSoftware(renderer);
  } catch {
    return false;
  }
}

/** How the page's address asks for the photograph in the live scene's place: `?triangle=photo`. It is there so the two
 * can be looked at side by side while the lead chooses (ADR-0228 amendments 5 and 6), and goes when he has. */
const asksPhoto = () => new URLSearchParams(window.location.search).get("triangle") === "photo";

/** The object of the page's first stage (ADR-0228 amendments 1 to 6): the logo's triangle in carbon fiber. It stands
 * beside the stage's words, closed, as the logo draws it; it leans a little to the pointer and settles back, and does
 * nothing else.
 *
 * It is the scene drawn live (components/site/tribar.tsx), whose outline is the logo's own. Amendment 5 put a studio
 * photograph in its place because the lead had said of the live scene "it looks kinda cartoonish still"; he rejected
 * that photograph the same day (amendment 6; read as: a thick ring with ply edges is not the logo's mark). A picture
 * can be put in the scene's place with `?triangle=photo` (lib/site-media.ts, `tribarPhoto`); it leans as a picture
 * does, tilted a few degrees toward the pointer (`--lean-x`, `--lean-y`; app/site.css).
 *
 * This is the stage's frame for it, and the stage's own clock. It measures how far the page is through the stage and says
 * so to the stylesheet: on a wide window the stage is held and its words change in place, the hero for the problem's
 * statement and that for its lines (`data-frame` and `--beat`; lib/site-graphics.ts has the beats, app/site.css draws
 * them). It watches whether the object is in the window at all and follows the pointer. It mounts the live scene once
 * the page has been drawn; until the scene has drawn its first picture, and in a browser without WebGL or one that draws
 * it too slowly to keep the page smooth, a still of the scene stands in its place. */
export function StageObject() {
  const box = useRef<HTMLDivElement>(null);
  const live = useMemo<TribarLive>(() => ({ progress: 0, seen: true, pointer: { x: 0, y: 0, at: -1e9 } }), []);
  const [kind, setKind] = useState<"photo" | "live">("live");
  const [mount, setMount] = useState(false);
  const [ready, setReady] = useState(false);
  /** The scene drew too slowly for the page to stay smooth: it is taken away, and the still stands again. */
  const giveUp = useCallback(() => {
    setReady(false);
    setMount(false);
  }, []);

  useEffect(() => {
    const element = box.current;
    const stage = element?.closest<HTMLElement>(".an-stage");
    if (!element || !stage) return;
    const wide = window.matchMedia("(min-width: 900px)");
    const held = window.matchMedia(HELD);
    let frame = 0;
    const measure = () => {
      frame = 0;
      if (wide.matches) {
        // Beside the text: the object is held in the window for the whole stage.
        const at = stage.getBoundingClientRect();
        const span = at.height - window.innerHeight;
        live.progress = span > 0 ? clamp(-at.top / span) : 0;
      } else {
        // Under the title: from when all of it is in the window until it has left by the top.
        const at = element.getBoundingClientRect();
        live.progress = clamp((window.innerHeight * 0.09 - at.top) / (at.height * 0.8));
      }
      if (held.matches) {
        // The window is held and the stage's words change in place.
        const beat = beatAt(live.progress);
        stage.dataset.frame = String(frameAt(beat));
        stage.style.setProperty("--beat", String(beat));
      } else {
        delete stage.dataset.frame;
        stage.style.removeProperty("--beat");
      }
      stage.style.setProperty("--stage-p", live.progress.toFixed(4));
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
    // The photograph's lean, where the photograph is asked for: it follows the pointer while the pointer moves and lets
    // go a little after it stops, as the live scene does by itself (components/site/tribar.tsx). It runs only while
    // there is a lean to draw.
    const lean = { x: 0, y: 0, frame: 0, last: 0 };
    const leanOn = (now: number) => {
      lean.frame = 0;
      const pointer = live.pointer;
      if (!pointer) return;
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
      if (!settled && live.seen) lean.frame = requestAnimationFrame(leanOn);
    };
    const onPointer = (event: PointerEvent) => {
      if (event.pointerType !== "mouse") return;
      live.pointer = { x: (event.clientX / window.innerWidth) * 2 - 1, y: (event.clientY / window.innerHeight) * 2 - 1, at: performance.now() };
      if (!lean.frame && live.seen) {
        lean.last = performance.now();
        lean.frame = requestAnimationFrame(leanOn);
      }
    };
    const watch = new IntersectionObserver(([entry]) => {
      live.seen = entry.isIntersecting;
    });
    watch.observe(element);
    // For a visitor who asks for reduced motion the object stands closed, as the logo draws it: the scroll plays nothing.
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      measure();
      window.addEventListener("scroll", onScroll, { passive: true });
      window.addEventListener("resize", onScroll);
      window.addEventListener("pointermove", onPointer, { passive: true });
      stage.addEventListener("focusin", onFocus);
    }

    // The live scene is mounted after the page's first pictures, and only where the graphics hardware draws WebGL. Where
    // the address asks for the photograph, that stands instead and the scene is never fetched.
    let wait = 0;
    if (asksPhoto()) setKind("photo");
    else if (drawnByHardware()) wait = window.setTimeout(() => setMount(true), 60);
    return () => {
      cancelAnimationFrame(frame);
      cancelAnimationFrame(lean.frame);
      window.clearTimeout(wait);
      watch.disconnect();
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      window.removeEventListener("pointermove", onPointer);
      stage.removeEventListener("focusin", onFocus);
      delete stage.dataset.frame;
      stage.style.removeProperty("--beat");
    };
  }, [live]);

  return (
    <div ref={box} className="an-object" data-kind={kind} data-ready={ready ? "" : undefined} role="img" aria-label={hero.object}>
      {/* the object's own frame: app/site.css says where in the object's room it stands and how large */}
      <div className="an-object-frame">
        {kind === "photo" ? (
          // the loop is shown through the still's own outline, so its ground can never be told from the page's
          <span className="an-object-photo" style={{ maskImage: `url(${tribarPhoto.src})`, WebkitMaskImage: `url(${tribarPhoto.src})` }}>
            <LoopVideo render={tribarPhoto} />
          </span>
        ) : (
          <>
            <span className="an-object-shadow" aria-hidden="true" />
            <img className="an-object-still" src={tribarStill.src} width={tribarStill.width} height={tribarStill.height} alt="" decoding="async" />
            {mount ? <Tribar live={live} onReady={() => setReady(true)} onSlow={giveUp} /> : null}
          </>
        )}
      </div>
    </div>
  );
}
