import type { ReactNode } from "react";
import { AccountKeeper } from "@/components/workspace/account";

/** Every workspace page keeps the signed-in account's projects apart from anyone else's who used this browser (ADR-0159). */
export default function WorkspaceLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <AccountKeeper apiBaseUrl={process.env.NEXT_PUBLIC_ANISOTROPY_API_URL?.trim() || ""} />
      {children}
    </>
  );
}
