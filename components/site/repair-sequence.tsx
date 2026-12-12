"use client";

import { useEffect, useRef, useState } from "react";
import { repair } from "@/lib/site-content";
import { StepPatchSequence, type SequenceHandle } from "@/components/site/figures/step-patch-sequence";

const STEPS = repair.steps.length;
/** The share of the track's scroll over which the repair plays; the rest holds the finished repair before the page moves on. */
const PLAY = 0.94;
/** How much of the way to the page's place the figure goes each picture: it follows the scroll with a little give. */
const FOLLOW = 0.16;

const two = (n: number) => String(n).padStart(2, "0");

/** The repair, step by step (ADR-0228): the section holds the window while the page scrolls through it, and the scroll plays
 * one step-patch repair in the figure, from the first scan to the last calculation. The track is several windows tall and
 * the stage inside it is sticky; how far the track has passed is the repair's progress, eased a little so the figure glides.
 * The steps at the left are the same progress in words: the one that plays is open, with a hairline that fills as it plays,
 * and a press on a step scrolls the page to it. A visitor who asks for reduced motion gets the steps as a plain list and
 * the finished repair. */
export function RepairSequence() {
  const track = useRef<HTMLDivElement>(null);
  const figure = useRef<SequenceHandle>(null);
  const [step, setStep] = useState(0);
  const [plain, setPlain] = useState(false);

  useEffect(() => {
    const element = track.current;
    if (!element) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setPlain(true);
      figure.current?.set(1);
      return;
    }
    let frame = 0, eased = -1, shown = -1, running = false;
    const target = () => {
      const box = element.getBoundingClientRect();
      const span = box.height - window.innerHeight;
      return span > 0 ? Math.min(1, Math.max(0, -box.top / span / PLAY)) : 0;
    };
    const tick = () => {
      const to = target();
      eased = eased < 0 || Math.abs(to - eased) < 0.0005 ? to : eased + (to - eased) * FOLLOW;
      figure.current?.set(eased);
      const at = Math.min(STEPS - 1, Math.floor(eased * STEPS));
      element.style.setProperty("--step-p", (eased >= 1 ? 1 : eased * STEPS - at).toFixed(4));
      if (at !== shown) {
        shown = at;
        setStep(at);
      }
      frame = running ? requestAnimationFrame(tick) : 0;
    };
    // The loop runs only while the track is near the window.
    const watch = new IntersectionObserver(
      ([entry]) => {
        running = entry.isIntersecting;
        if (running && !frame) frame = requestAnimationFrame(tick);
      },
      { rootMargin: "20% 0px 20% 0px" },
    );
    watch.observe(element);
    figure.current?.set(0);
    return () => {
      running = false;
      cancelAnimationFrame(frame);
      watch.disconnect();
    };
  }, []);

  /** Scrolls the page to where a step plays, a third of the way into it. */
  const go = (index: number) => {
    const element = track.current;
    if (!element || plain) return;
    const span = element.offsetHeight - window.innerHeight;
    const top = element.getBoundingClientRect().top + window.scrollY;
    window.scrollTo({ top: top + span * PLAY * ((index + 0.35) / STEPS) });
  };

  return (
    <div ref={track} className="an-repair-track" data-static={plain ? "" : undefined}>
      <div className="an-repair-stage an-wrap">
        <ol className="an-repair-steps">
          {repair.steps.map((item, index) => (
            <li key={item.name} className="an-repair-step" data-on={step === index || plain ? "" : undefined}>
              <span className="an-mono">{two(index + 1)}</span>
              <h3>
                <button type="button" aria-current={step === index && !plain ? "step" : undefined} onClick={() => go(index)}>
                  {item.name}
                </button>
              </h3>
              <p>
                <span>{item.text}</span>
              </p>
            </li>
          ))}
        </ol>
        <figure className="an-plate an-repair-figure">
          <div className="an-plate-stage">
            <StepPatchSequence ref={figure} />
          </div>
          <figcaption className="an-mono">
            <b>Fig. 06</b>
            <span>
              {plain ? (
                "The finished repair, in section"
              ) : (
                <>
                  <i>Step </i>
                  {two(step + 1)} of {two(STEPS)} · {repair.steps[step].name}
                </>
              )}
            </span>
          </figcaption>
        </figure>
      </div>
    </div>
  );
}
