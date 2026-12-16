"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { repair } from "@/lib/site-content";
import { repairAnalysis, repairPictures } from "@/lib/site-media";

const STEPS = repair.steps.length;
/** The share of the track's scroll over which the repair plays; the rest holds the last picture before the page moves on. */
const PLAY = 0.94;

const two = (n: number) => String(n).padStart(2, "0");

/** The repair, start to finish (ADR-0228 amendment 1): the section holds the window while the page scrolls through it, and
 * the scroll plays one step-patch repair in five photographs that fill the window, from the first scan to the last
 * calculation. The track is several windows tall and the stage inside it is sticky; how far the track has passed picks the
 * step. The steps at the left are the same progress in words: the one that plays is open, with a line that fills as it
 * plays, and a press on a step scrolls the page to it. Over the last photograph the analysis is drawn in colour, the one
 * place on the page where a picture is a calculation and says so.
 *
 * `children` is the section's head, drawn over the pictures. Without the page's script, and for a visitor who asks for
 * reduced motion, nothing is held: the steps are a plain list under the first photograph. */
export function RepairSequence({ children }: { children: ReactNode }) {
  const track = useRef<HTMLDivElement>(null);
  const [step, setStep] = useState(0);
  const [live, setLive] = useState(false);

  useEffect(() => {
    const element = track.current;
    if (!element || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    setLive(true);
    let frame = 0, shown = 0;
    const measure = () => {
      frame = 0;
      const box = element.getBoundingClientRect();
      const span = box.height - window.innerHeight;
      const through = span > 0 ? Math.min(1, Math.max(0, -box.top / span / PLAY)) : 0;
      const at = Math.min(STEPS - 1, Math.floor(through * STEPS));
      element.style.setProperty("--step-p", (through >= 1 ? 1 : through * STEPS - at).toFixed(4));
      element.style.setProperty("--through", through.toFixed(4));
      if (at !== shown) {
        shown = at;
        setStep(at);
      }
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(measure);
    };
    measure();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, []);

  /** Scrolls the page to where a step plays, a third of the way into it. */
  const go = (index: number) => {
    const element = track.current;
    if (!element || !live) return;
    const span = element.offsetHeight - window.innerHeight;
    const top = element.getBoundingClientRect().top + window.scrollY;
    window.scrollTo({ top: top + span * PLAY * ((index + 0.35) / STEPS) });
  };

  return (
    <div ref={track} className="an-repair-track" data-live={live ? "" : undefined} style={{ "--steps": STEPS } as React.CSSProperties}>
      <div className="an-repair-stage">
        <div className="an-repair-pictures" aria-hidden={live ? undefined : true}>
          {repair.steps.map((item, index) => {
            const picture = repairPictures[item.picture];
            return (
              <figure key={item.name} className="an-repair-picture" data-on={step === index ? "" : undefined} data-past={index < step ? "" : undefined}>
                <img src={picture.src} width={picture.width} height={picture.height} alt={picture.alt} loading="lazy" decoding="async" />
                {item.picture === "analysis" ? (
                  <>
                    <img className="an-repair-analysis" src={repairAnalysis.src} width={repairAnalysis.width} height={repairAnalysis.height} alt="" loading="lazy" decoding="async" />
                    <figcaption>{repair.analysisNote}</figcaption>
                  </>
                ) : null}
              </figure>
            );
          })}
        </div>
        <div className="an-repair-words">
          <header className="an-repair-head">{children}</header>
          <ol className="an-repair-steps">
            {repair.steps.map((item, index) => (
              <li key={item.name} className="an-repair-step" data-on={step === index || !live ? "" : undefined}>
                <span className="an-repair-n">{two(index + 1)}</span>
                <h3>
                  <button type="button" aria-current={step === index && live ? "step" : undefined} onClick={() => go(index)}>
                    {item.name}
                  </button>
                </h3>
                <p>
                  <span>{item.text}</span>
                </p>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </div>
  );
}
