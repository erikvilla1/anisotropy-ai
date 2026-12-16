"use client";

import { useState } from "react";
import { industries } from "@/lib/site-content";
import { renders } from "@/lib/site-media";
import { LoopVideo } from "@/components/site/loop-video";

const two = (n: number) => String(n).padStart(2, "0");

/** The industries (ADR-0228 amendment 1): three tall black plates side by side, one for each kind of structure, each a
 * studio render that fills its plate (lib/site-media.ts). One plate is open: it is the wide one, its light moves
 * (components/site/loop-video.tsx) and it says what we do on that structure. Pointing at a plate, pressing it or coming to
 * it with the keyboard opens it. On a narrow screen the plates stand one under another, all open. */
export function Industries() {
  const [active, setActive] = useState(0);
  return (
    <div className="an-industries" data-reveal>
      {industries.map((industry, index) => {
        const on = active === index;
        return (
          <article key={industry.id} className="an-industry" data-on={on ? "" : undefined} onPointerEnter={(event) => event.pointerType === "mouse" && setActive(index)}>
            <div className="an-industry-picture">
              <LoopVideo render={renders[industry.figure]} play={on} />
            </div>
            <div className="an-industry-words">
              <span className="an-industry-n">{two(index + 1)}</span>
              <h3>
                <button type="button" aria-expanded={on} aria-controls={`an-industry-${industry.id}`} onClick={() => setActive(index)} onFocus={() => setActive(index)}>
                  {industry.name}
                </button>
              </h3>
              <div className="an-industry-more" id={`an-industry-${industry.id}`}>
                <p>{industry.text}</p>
                <ul>
                  {industry.parts.map((part) => (
                    <li key={part}>{part}</li>
                  ))}
                </ul>
              </div>
            </div>
          </article>
        );
      })}
    </div>
  );
}
