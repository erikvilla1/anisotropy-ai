"use client";

import { useEffect, useRef, useState } from "react";
import { industries, industryCaptions, type IndustryFigure } from "@/lib/site-content";
import { renders } from "@/lib/site-media";
import { LoopVideo } from "@/components/site/loop-video";
import { AircraftFigure, FinFigure, SatelliteFigure } from "@/components/site/figures/industry-figures";

const FIGURES: Record<IndustryFigure, (props: { active: boolean }) => React.ReactNode> = { aircraft: AircraftFigure, satellite: SatelliteFigure, fin: FinFigure };
/** How long each industry shows before the next, in ms, until the visitor picks one. */
const TURN_MS = 8000;
const two = (n: number) => String(n).padStart(2, "0");

/** The industries (ADR-0228), as an exhibit: the three names in a row, and under them the one that is open, twice. At the
 * left the structure itself, a studio render standing on the page's black with no frame (lib/site-media.ts); at the right
 * what we do on it, in words and in our drawing of its composite parts. The render is a still whose light moves while its
 * industry is the one shown (components/site/loop-video.tsx). The row turns by itself while the section is in
 * the window, until the visitor points at or presses a name; from then on it is theirs. Each drawing draws itself in when
 * it becomes the one shown, and a scan line crosses the render once. */
export function Industries() {
  const [active, setActive] = useState(0);
  const [seen, setSeen] = useState(false);
  const [held, setHeld] = useState(false);
  const picked = useRef(false);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = root.current;
    if (!element) return;
    let timer = 0;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (still) setHeld(true);
    const watch = new IntersectionObserver(
      ([entry]) => {
        window.clearInterval(timer);
        if (!entry.isIntersecting) return;
        setSeen(true);
        if (!still) timer = window.setInterval(() => !picked.current && setActive((now) => (now + 1) % industries.length), TURN_MS);
      },
      { threshold: 0.3 },
    );
    watch.observe(element);
    return () => {
      window.clearInterval(timer);
      watch.disconnect();
    };
  }, []);

  const pick = (index: number) => {
    picked.current = true;
    setHeld(true);
    setActive(index);
  };
  const shown = industries[active];

  return (
    <div ref={root} className="an-exhibit" data-seen={seen ? "" : undefined} data-held={held ? "" : undefined} style={{ "--turn": `${TURN_MS}ms` } as React.CSSProperties}>
      <ol className="an-industry-list">
        {industries.map((industry, index) => (
          <li key={industry.id} className="an-industry" data-on={active === index ? "" : undefined} onPointerEnter={(event) => event.pointerType === "mouse" && pick(index)}>
            <h3>
              <button type="button" aria-pressed={active === index} aria-controls="an-exhibit-stage" onClick={() => pick(index)}>
                <span className="an-mono">{two(index + 1)}</span>
                {industry.name}
              </button>
            </h3>
          </li>
        ))}
      </ol>
      <div className="an-exhibit-stage" id="an-exhibit-stage">
        <figure className="an-exhibit-render">
          <div className="an-exhibit-frame">
            {industries.map((industry, index) => {
              const render = renders[industry.figure];
              return (
                <div key={industry.id} data-on={active === index ? "" : undefined}>
                  <LoopVideo render={render} play={active === index && seen} />
                </div>
              );
            })}
            <i className="an-exhibit-scan" key={active} aria-hidden="true" />
          </div>
          <figcaption className="an-mono">
            <b>Fig. 07</b>
            <span>
              {shown.name} · {industryCaptions.render}
            </span>
          </figcaption>
        </figure>
        <div className="an-exhibit-side">
          <div className="an-exhibit-words" aria-live="polite">
            {industries.map((industry, index) => (
              <div key={industry.id} className="an-industry-more" data-on={active === index ? "" : undefined} aria-hidden={active === index ? undefined : true}>
                <p>{industry.text}</p>
                <div className="an-industry-parts an-mono">
                  {industry.parts.map((part) => (
                    <span key={part}>{part}</span>
                  ))}
                </div>
              </div>
            ))}
          </div>
          <figure className="an-plate an-industry-figures">
            <div className="an-plate-stage">
              {industries.map((industry, index) => {
                const Figure = FIGURES[industry.figure];
                return (
                  <div key={industry.id} data-on={active === index && seen ? "" : undefined} style={{ position: "absolute", inset: 0 }}>
                    <Figure active={active === index && seen} />
                  </div>
                );
              })}
            </div>
            <figcaption className="an-mono">
              <b>Fig. 08</b>
              <span>{industryCaptions.drawing}</span>
            </figcaption>
          </figure>
        </div>
      </div>
    </div>
  );
}
