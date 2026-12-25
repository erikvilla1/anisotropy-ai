"use client";

import { useSyncExternalStore } from "react";
import { modelGround, onModelGround, setModelGround, type ModelGround } from "@/lib/model-ground";

/** The ground the models stand on, and what changes it. */
export function useModelGround(): [ModelGround, (ground: ModelGround) => void] {
  return [useSyncExternalStore(onModelGround, modelGround, () => "light" as const), setModelGround];
}
