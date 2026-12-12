"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";
import { ArrowDown, ArrowRight } from "lucide-react";
import { hero } from "@/lib/site-content";
import { CRACK, CUTOUT, PLIES, createMicrograph } from "@/components/site/micrograph";

/** How long each of the figure's four beats plays, in seconds. */
const BEAT_SECONDS = 5.2;
/** A picture of the figure every so many ms: a film's 24 a second, which the grain is drawn for. */
const PICTURE_MS = 1000 / 24;
/** After a press on a beat's word the figure stays on that beat this long, in seconds, before it plays on. */
const HELD_SECONDS = 9;

const plyLabel = (angle: number) => `${angle === 45 ? "+" : angle < 0 ? "−" : ""}${Math.abs(angle)}°`;

/** Where each beat's callout points, in shares of the strip (u across, v down), and whether its label stands above the point. */
const CALLOUTS: readonly { u: number; v: number; up?: boolean }[] = [
  { u: (CRACK.a + CRACK.b) / 2 - 0.01, v: 3 / 8 },
  { u: CRACK.c + 0.004, v: 4 / 8 },
  { u: CUTOUT.left + CUTOUT.step * 1.5, v: 2 / 8, up: true },
  { u: (CUTOUT.left + CUTOUT.right) / 2, v: 5 / 8 },
];

/** The hero (ADR-0228): the statement, the figure and the way in. The figure is the strip across the window, a laminate in
 * section drawn by a shader (components/site/micrograph.ts) that plays four beats in a loop: inspect, analyze, repair, prove.
 * The four words under it are the beats: the one that plays is lit, and a press on a word shows its beat. The pointer over
 * the strip is a probe: the scan line follows it, the ply under it is named at the strip's left and the rosette's needle
 * turns to that ply's angle. A visitor who asks for reduced motion gets one still picture of the first beat, and a browser
 * without WebGL plain bands. */
export function Hero() {
  const figure = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [beat, setBeat] = useState(0);
  const [ply, setPly] = useState<number | null>(null);
  /** What the loop reads each picture: the pointer's place, and a beat the visitor asked for and until when it holds. */
  const live = useRef({ probe: -1, held: -1, heldUntil: 0, clock: 0 });

  useEffect(() => {
    const element = canvas.current, box = figure.current;
    if (!element || !box) return;
    let end = () => {};
    const start = () => {
      const picture = createMicrograph(element);
      if (!picture) {
        box.dataset.gl = "none";
        return;
      }
      const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      let frame = 0, drawnAt = -PICTURE_MS, last = performance.now(), seen = true, shownBeat = 0;
      const state = live.current;
      const tick = (now: number) => {
        frame = requestAnimationFrame(tick);
        if (!seen || now - drawnAt < PICTURE_MS) return;
        const step = Math.min(0.1, (now - last) / 1000);
        last = now;
        drawnAt = now;
        // A held beat plays through once and rests near its end; otherwise the clock runs through the four.
        if (state.held >= 0 && now < state.heldUntil) {
          const into = Math.min(0.86, (state.clock % BEAT_SECONDS) / BEAT_SECONDS + step / BEAT_SECONDS);
          state.clock = state.held * BEAT_SECONDS + into * BEAT_SECONDS;
        } else {
          state.held = -1;
          state.clock = (state.clock + step) % (BEAT_SECONDS * 4);
        }
        const stage = state.clock / BEAT_SECONDS;
        const at = Math.floor(stage) % 4;
        if (at !== shownBeat) {
          shownBeat = at;
          setBeat(at);
        }
        picture.draw(now / 1000, stage, state.probe);
      };
      const onResize = () => {
        picture.resize();
        if (still) picture.draw(0, 0.62, -1);
      };
      // Nothing is drawn while the strip is out of the window or the tab is hidden.
      const watch = new IntersectionObserver(([entry]) => {
        seen = entry.isIntersecting;
        last = performance.now();
      });
      watch.observe(box);
      window.addEventListener("resize", onResize);
      if (still) picture.draw(0, 0.62, -1);
      else frame = requestAnimationFrame(tick);
      end = () => {
        cancelAnimationFrame(frame);
        watch.disconnect();
        window.removeEventListener("resize", onResize);
        picture.dispose();
      };
    };
    // The picture is set up once the page has been drawn a first time, so that making the WebGL context and its program,
    // which measures the page first, never stands between the page and its first picture. (In WebKit's run of
    // tests/browser/intro.spec.ts on 2026-12-12 a page coming out of the veil was first read about 0.3 s into the lift.
    // That this work was the cause is likely and was not measured in WebKit.) The strip is black until then.
    let timer = 0;
    const first = requestAnimationFrame(() => {
      timer = window.setTimeout(start, 0);
    });
    return () => {
      cancelAnimationFrame(first);
      window.clearTimeout(timer);
      end();
    };
  }, []);

  const probe = (event: React.PointerEvent<HTMLDivElement>) => {
    if (event.pointerType === "touch") return;
    const box = event.currentTarget.getBoundingClientRect();
    live.current.probe = Math.min(1, Math.max(0, (event.clientX - box.left) / box.width));
    setPly(Math.min(PLIES.length - 1, Math.max(0, Math.floor(((event.clientY - box.top) / box.height) * PLIES.length))));
  };
  const leave = () => {
    live.current.probe = -1;
    setPly(null);
  };
  const show = (index: number) => {
    const state = live.current;
    state.held = index;
    state.clock = index * BEAT_SECONDS;
    state.heldUntil = performance.now() + HELD_SECONDS * 1000;
    setBeat(index);
  };

  return (
    <section className="an-hero" id="top" aria-labelledby="an-hero-title">
      <div className="an-wrap">
        <div className="an-hero-top">
          <div>
            <p className="an-mono an-hero-eyebrow">{hero.eyebrow}</p>
            <h1 className="an-hero-title" id="an-hero-title">
              {hero.title.map((line) => (
                <span key={line}>{line}</span>
              ))}
            </h1>
          </div>
          {/* The ply rosette of a composite drawing: the four directions a ply is laid in. */}
          <svg className="an-rosette" viewBox="0 0 120 120" aria-hidden="true" style={{ "--needle": ply === null ? PLIES[beat] : PLIES[ply] } as CSSProperties}>
            <circle cx="60" cy="60" r="38" fill="none" stroke="currentColor" strokeWidth="0.75" />
            <circle cx="60" cy="60" r="1.5" fill="currentColor" />
            {[0, 45, 90, 135].map((angle) => (
              <line key={angle} x1="22" y1="60" x2="98" y2="60" stroke="currentColor" strokeWidth="0.75" strokeDasharray="2 3" transform={`rotate(${-angle} 60 60)`} />
            ))}
            <text x="104" y="63">0°</text>
            <text x="90" y="27">+45°</text>
            <text x="52" y="14">90°</text>
            <text x="90" y="100">−45°</text>
            <g className="an-rosette-needle">
              <line x1="22" y1="60" x2="98" y2="60" stroke="#38c880" strokeWidth="1.75" />
              <path d="M98 60 l-7 -3.5 v7 z" fill="#38c880" />
            </g>
          </svg>
        </div>
      </div>

      <div ref={figure} className="an-hero-figure" data-beat={beat} onPointerMove={probe} onPointerLeave={leave}>
        <canvas ref={canvas} className="an-micro" role="img" aria-label="An animated drawing of a composite laminate in section: eight plies, a delamination between two of them, a scan that finds it, the stress around it, a stepped repair and a second scan." />
        <div className="an-micro-plies an-mono" aria-hidden="true">
          {PLIES.map((angle, index) => (
            <span key={index} data-on={ply === index ? "" : undefined}>
              {plyLabel(angle)}
            </span>
          ))}
        </div>
        {hero.beats.map((item, index) => (
          <div
            key={item.word}
            className="an-callout an-mono"
            aria-hidden="true"
            data-on={beat === index && ply === null ? "" : undefined}
            data-up={CALLOUTS[index].up ? "" : undefined}
            style={{ "--u": CALLOUTS[index].u, "--v": CALLOUTS[index].v } as CSSProperties}
          >
            <span>{item.caption}</span>
          </div>
        ))}
        <i className="an-pull is-left" aria-hidden="true" />
        <i className="an-pull is-right" aria-hidden="true" />
      </div>

      <div className="an-wrap">
        <div className="an-hero-legend">
          <p className="an-mono">
            <b>Fig. 01</b> {hero.figure}, [0/+45/90/−45]s
          </p>
          <div className="an-beats" role="group" aria-label="What the figure shows">
            {hero.beats.map((item, index) => (
              <button key={item.word} type="button" aria-pressed={beat === index} onClick={() => show(index)}>
                {item.word}.
              </button>
            ))}
          </div>
        </div>
        <div className="an-hero-foot">
          <p className="an-hero-lede">{hero.lede}</p>
          <div className="an-hero-actions">
            <a className="an-button" href={hero.primary.href}>
              {hero.primary.label} <ArrowRight size={18} aria-hidden="true" />
            </a>
            <a className="an-link" href={hero.secondary.href}>
              {hero.secondary.label} <ArrowDown size={16} aria-hidden="true" />
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}
