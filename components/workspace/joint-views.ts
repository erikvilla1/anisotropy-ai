"use client";

import { useCallback } from "react";
import { useRouter } from "next/navigation";
import { showChat, showModel } from "@/lib/work-view";
import { JOINT_CAD_HREF, JOINT_HREF } from "@/lib/workspaces";
import { useConversation } from "./conversation";
import { useJoint } from "./joint-context";

/** The joint shown in CAD, in FEA or as its conversation, asked for in its chat: the view this page draws, or the other page with the same
 * conversation and the same joint (ADR-0184 amendment 35). */
export function useJointViews(): (view: "cad" | "fea" | "chat") => void {
  const { here } = useJoint(), { href } = useConversation(), router = useRouter();
  return useCallback((view) => {
    if (view === "chat") showChat();
    else if (view === here) showModel();
    else router.push(href(view === "cad" ? JOINT_CAD_HREF : JOINT_HREF));
  }, [here, href, router]);
}
