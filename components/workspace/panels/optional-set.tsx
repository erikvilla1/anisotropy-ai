"use client";

import type { ReactNode } from "react";
import { shown } from "@/lib/repair";

/** Values a table can do without, folded in the model tree with those given on the closed line, so none is out of sight unsaid (ADR-0227
 * amendment 4). */
export function OptionalSet({ title, values, unit, testId, children }: { title: string; values: readonly unknown[]; unit?: string; testId?: string; children: ReactNode }) {
  const given = values.filter((v): v is number | string => typeof v === "number" || (typeof v === "string" && v.trim() !== ""));
  return (
    <details className="ws-optional" data-testid={testId}>
      <summary><span>{title}</span><small>{given.length ? `${given.map((v) => (typeof v === "number" ? shown(v, 3) : v)).join(", ")}${unit ? ` ${unit}` : ""}` : "not given"}</small></summary>
      {children}
    </details>
  );
}
