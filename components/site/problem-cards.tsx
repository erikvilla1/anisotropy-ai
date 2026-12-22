"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";
import { ArrowRight } from "lucide-react";
import { LoopVideo } from "@/components/site/loop-video";
import { problem } from "@/lib/site-content";
import { problemPictures } from "@/lib/site-media";

const COUNT = problem.headaches.length;
/** How long a card stands before the next takes its place, in milliseconds. */
const TURN = 7000;

const two = (n: number) => String(n).padStart(2, "0");
const css = (vars: Record<string, string | number>) => vars as CSSProperties;

/** The problem's four headaches (ADR-0228 amendments 7 and 9): each is a card, its picture beside what the client says and
 * what we do about it, and one card stands at a time (the lead's review of 2026-12-14: "theres just too much text here").
 * Under them is a dot for each, with a ring round the one that stands that fills while it has its turn, and a button for
 * the next. The cards turn by themselves while they are in the window; a pointer over them or the keyboard's focus inside
 * holds the one that stands, and a press on a dot or the button picks one.
 *
 * Without the page's script, and for a visitor who asks for reduced motion, nothing turns: the four stand one under
 * another (app/site.css). */
export function ProblemCards() {
  const box = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState(0);
  const [live, setLive] = useState(false);
  /** The card that stands, for the clock, which is not restarted each time one turns. */
  const standing = useRef(0);
  /** How long the card that stands has stood, in milliseconds. */
  const stood = useRef(0);

  useEffect(() => {
    const element = box.current;
    if (!element || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    setLive(true);
    let frame = 0, last = 0, seen = false, held = false;
    const tick = (now: number) => {
      frame = 0;
      stood.current += Math.min(Math.max(now - last, 0), 100);
      last = now;
      if (stood.current >= TURN) {
        stood.current = 0;
        standing.current = (standing.current + 1) % COUNT;
        setAt(standing.current);
      }
      element.style.setProperty("--turn-p", (stood.current / TURN).toFixed(4));
      run();
    };
    function run() {
      if (frame || !seen || held) return;
      last = performance.now();
      frame = requestAnimationFrame(tick);
    }
    const hold = (value: boolean) => {
      held = value;
      if (held) {
        cancelAnimationFrame(frame);
        frame = 0;
      } else run();
    };
    const onEnter = (event: PointerEvent) => event.pointerType === "mouse" && hold(true);
    const onLeave = () => hold(element.matches(":focus-within"));
    const onFocus = () => hold(true);
    const onBlur = (event: FocusEvent) => {
      if (!element.contains(event.relatedTarget as Node | null)) hold(element.matches(":hover"));
    };
    const watch = new IntersectionObserver(
      ([entry]) => {
        seen = entry.isIntersecting;
        if (seen) run();
        else {
          cancelAnimationFrame(frame);
          frame = 0;
        }
      },
      { threshold: 0.35 },
    );
    watch.observe(element);
    element.addEventListener("pointerenter", onEnter);
    element.addEventListener("pointerleave", onLeave);
    element.addEventListener("focusin", onFocus);
    element.addEventListener("focusout", onBlur);
    return () => {
      cancelAnimationFrame(frame);
      watch.disconnect();
      element.removeEventListener("pointerenter", onEnter);
      element.removeEventListener("pointerleave", onLeave);
      element.removeEventListener("focusin", onFocus);
      element.removeEventListener("focusout", onBlur);
    };
  }, []);

  const go = (index: number) => {
    standing.current = ((index % COUNT) + COUNT) % COUNT;
    stood.current = 0;
    box.current?.style.setProperty("--turn-p", "0");
    setAt(standing.current);
  };

  return (
    <div ref={box} className="an-cards-box" data-live={live ? "" : undefined}>
      <ol className="an-cards">
        {problem.headaches.map((item, index) => {
          const on = !live || at === index;
          return (
            <li key={item.pain} className="an-card" data-on={on ? "" : undefined} aria-hidden={on ? undefined : true}>
              <figure className="an-card-picture" data-picture={item.picture}>
                <div className="an-picture">
                  <LoopVideo render={problemPictures[item.picture]} play={on} />
                </div>
              </figure>
              <div className="an-card-words">
                <span className="an-card-n" style={css({ "--i": 0 })}>
                  {two(index + 1)} / {two(COUNT)}
                </span>
                <h3 className="an-pain" style={css({ "--i": 1 })}>
                  {item.pain}
                </h3>
                <p className="an-relief" style={css({ "--i": 2 })}>
                  <ArrowRight size={18} aria-hidden="true" />
                  <span>{item.relief}</span>
                </p>
              </div>
            </li>
          );
        })}
      </ol>
      <div className="an-cards-turn" role="group" aria-label="The four problems">
        {problem.headaches.map((item, index) => (
          <button key={item.pain} type="button" aria-label={`Problem ${index + 1} of ${COUNT}`} aria-current={at === index ? "true" : undefined} onClick={() => go(index)} />
        ))}
        <button type="button" className="an-cards-next" aria-label="Next problem" onClick={() => go(at + 1)}>
          <ArrowRight size={17} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}
