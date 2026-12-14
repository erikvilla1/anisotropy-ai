"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { TribarLive } from "@/components/site/tribar";
import { hero } from "@/lib/site-content";
import { beatAt, drawsInSoftware, frameAt, HELD } from "@/lib/site-graphics";
import { tribarStill } from "@/lib/site-media";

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

/** The object of the page's first stage (ADR-0228 amendments 1 to 4): the logo's triangle, built as three beams of woven
 * carbon fiber and drawn live (components/site/tribar.tsx). It stands beside the hero, closed, as the logo draws it; a
 * nudge of the pointer tips it a little, and it settles back. Once the page has gone on to the section after the hero it
 * turns, flat to the screen and whole, a third of the way round at a time.
 *
 * This is the stage's frame for it, and the stage's own clock. It measures how far the page is through the stage and says
 * so to the stylesheet: on a wide window the stage is held and its words change in place, the hero for the problem's
 * statement and that for its lines (`data-frame` and `--beat`; lib/site-graphics.ts has the beats, app/site.css draws
 * them). It watches whether the object is in the window at all, follows the pointer, and mounts the scene once the page
 * has been drawn. Until the scene has drawn its first picture, and in a browser without WebGL or one that draws it too
 * slowly to keep the page smooth, a still picture of the closed triangle stands in its place. */
export function StageObject() {
  const box = useRef<HTMLDivElement>(null);
  const live = useMemo<TribarLive>(() => ({ progress: 0, engaged: false, seen: true, pointer: { x: 0, y: 0, at: -1e9 } }), []);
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
    const next = stage.querySelector<HTMLElement>(".an-problem");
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
        // The window is held and the stage's words change in place: the object turns from the first change on.
        const beat = beatAt(live.progress);
        live.engaged = beat > 0;
        stage.dataset.frame = String(frameAt(beat));
        stage.style.setProperty("--beat", String(beat));
      } else {
        delete stage.dataset.frame;
        stage.style.removeProperty("--beat");
        if (wide.matches) {
          // A wide window too short to hold: the object turns once the next section is well up beside it.
          live.engaged = next ? next.getBoundingClientRect().top <= window.innerHeight * 0.55 : false;
        } else {
          // It is what comes after the hero here: it turns while nearly all of it is in the window.
          const at = element.getBoundingClientRect();
          live.engaged = at.top <= window.innerHeight - at.height * 0.9 && at.bottom >= at.height * 0.5;
        }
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
    const onPointer = (event: PointerEvent) => {
      if (event.pointerType !== "mouse") return;
      live.pointer = { x: (event.clientX / window.innerWidth) * 2 - 1, y: (event.clientY / window.innerHeight) * 2 - 1, at: performance.now() };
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

    // The scene is mounted after the page's first pictures, and only where the graphics hardware draws WebGL.
    let wait = 0;
    if (drawnByHardware()) wait = window.setTimeout(() => setMount(true), 60);
    return () => {
      cancelAnimationFrame(frame);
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
    <div ref={box} className="an-object" data-ready={ready ? "" : undefined} role="img" aria-label={hero.object}>
      <span className="an-object-shadow" aria-hidden="true" />
      <img className="an-object-still" src={tribarStill.src} width={tribarStill.width} height={tribarStill.height} alt="" decoding="async" />
      {mount ? <Tribar live={live} onReady={() => setReady(true)} onSlow={giveUp} /> : null}
    </div>
  );
}
