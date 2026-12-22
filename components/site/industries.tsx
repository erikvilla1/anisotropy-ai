"use client";

import { useEffect, useState, type CSSProperties } from "react";
import { industries } from "@/lib/site-content";
import { renders } from "@/lib/site-media";
import { LoopVideo } from "@/components/site/loop-video";

const two = (n: number) => String(n).padStart(2, "0");
const css = (vars: Record<string, string | number>) => vars as CSSProperties;

/** The industries (ADR-0228 amendments 1 and 9): a grid on black, one plot for each kind of structure, parted by
 * hairlines. A plot is its number and name, a studio render of the structure standing whole in it (lib/site-media.ts),
 * what we do on that structure, and the parts we take on. One plot is lit: its picture is at full strength, its light
 * moves (components/site/loop-video.tsx) and its parts take the colours of the scale. Under a pointer it is the plot the
 * pointer is on; where there is no pointer to say, all three are lit. */
export function Industries() {
  const [active, setActive] = useState(0);
  /** Whether there is a pointer that hovers; without one every plot is lit. */
  const [points, setPoints] = useState(true);
  useEffect(() => {
    setPoints(window.matchMedia("(hover: hover) and (pointer: fine)").matches);
  }, []);
  return (
    <div className="an-markets">
      {industries.map((industry, index) => {
        const on = !points || active === index;
        return (
          <article
            key={industry.id}
            className="an-market"
            id={`an-industry-${industry.id}`}
            data-on={on ? "" : undefined}
            data-reveal
            style={css({ "--i": index })}
            onPointerEnter={(event) => event.pointerType === "mouse" && setActive(index)}
          >
            <header>
              <span className="an-market-n">{two(index + 1)}</span>
              <h3>{industry.name}</h3>
            </header>
            <div className="an-market-picture">
              <LoopVideo render={renders[industry.figure]} play={on} />
            </div>
            <div>
              <p className="an-market-text">{industry.text}</p>
              <ul className="an-market-parts" aria-label="Parts we take on">
                {industry.parts.map((part, at) => (
                  <li key={part} style={css({ "--k": at })}>
                    {part}
                  </li>
                ))}
              </ul>
            </div>
          </article>
        );
      })}
    </div>
  );
}
