"use client";

import { X } from "lucide-react";
import { clicksUnused, clickKey, clickWords, planPlaceLines, planPlaces, tagWords, type ClickedPlace } from "@/lib/part-clicks";
import { idList } from "@/lib/part-pick";
import type { Plan } from "@/lib/studio-api";
import { usePart } from "./part-context";

/** The places clicked for the message, as tags in the message box (ADR-0255), numbered when there are several since the words that point
 * take them in that order. */
export function ClickTags({ clicks, onRemove }: { clicks: readonly ClickedPlace[]; onRemove?: (place: ClickedPlace) => void }) {
  if (!clicks.length) return null;
  const words = tagWords(clicks);
  return (
    <ul className="part-tags" aria-label="Places clicked for this message" data-testid={onRemove ? "part-tags" : "part-tags-sent"}>
      {clicks.map((place, i) => (
        <li key={`${clickKey(place)}:${i}`} className="part-tag" data-testid="part-tag" data-pick={clickKey(place)}>
          {clicks.length > 1 ? <b>{i + 1}</b> : null}<span>{words[i]}</span>
          {onRemove ? (
            <button type="button" onClick={() => onRemove(place)} title="Take this place off the message" data-testid="part-tag-remove">
              <X size={12} aria-hidden="true" /><span className="sr-only">Take {words[i]} off the message</span></button>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

/** Where a waiting plan's steps go, on its card, as the model lights them now (ADR-0255), and any clicked place it does nothing at. */
export function PlanPlaces({ plan, clicks }: { plan: Plan; clicks: readonly ClickedPlace[] }) {
  const { map } = usePart();
  if (!map) return null;
  const places = planPlaces(plan, map), lines = planPlaceLines(places, map);
  const unused = clicksUnused(places, clicks, map);
  if (!lines.length && !unused.length) return null;
  return (
    <div className="part-plan-places" data-testid="part-plan-places">
      {lines.length ? <p className="part-plan-places-head"><span className="part-plan-swatch" aria-hidden="true" />Lit on the model</p> : null}
      {lines.length ? <dl>{lines.map((l) => <div key={l.does}><dt>{l.does}</dt><dd>{l.where}</dd></div>)}</dl> : null}
      {unused.length ? <p className="chat-note" data-testid="part-plan-unused">You clicked {idList(unused.map((c) => clickWords(c).replace(/^./, (x) => x.toLowerCase())))}. This plan does nothing there.</p> : null}
    </div>
  );
}
