import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AccountKeeper } from "@/components/workspace/account";

/** The workspace's own description, which each of its pages states again or replaces with its own. No title here: a layout's title would
 * stop the root's template ("… | Anisotropy") reaching the pages under it. */
export const metadata: Metadata = {
  description: "Say what you want to work on, or pick FEA, CAD or Laminate; your projects and analyses.",
};

/** Every workspace page keeps the signed-in account's projects apart from anyone else's who used this browser (ADR-0159). */
export default function WorkspaceLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <AccountKeeper apiBaseUrl={process.env.NEXT_PUBLIC_ANISOTROPY_API_URL?.trim() || ""} />
      {children}
    </>
  );
}
