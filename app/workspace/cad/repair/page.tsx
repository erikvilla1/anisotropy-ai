import type { Metadata } from "next";
import { RepairCadWorkspace } from "@/components/workspace/cad-repair";
import "../../../studio/studio.css";
import "../../workspace.css";
import "../../canvas.css";
import "../../repair.css";
import "../../frame.css";

export const metadata: Metadata = {
  title: "Patch repair in CAD",
  description: "Change a stepped patch repair's shape by hand or by asking: the panel, the hole, the steps, the overlap and the bondline, each change shown over the repair before it is kept. Then work it in FEA.",
};

/** The patch repair on the CAD page (ADR-0157) in layout D (ADR-0134): the same repair the repair's FEA page holds, its shape read and
 * changed through the API's shape map and typed shape changes (ADR-0151). */
export default function RepairCadPage() {
  return (
    <main id="main" className="studio-page ws-app cv-app">
      <RepairCadWorkspace apiBaseUrl={process.env.NEXT_PUBLIC_ANISOTROPY_API_URL?.trim() || ""} />
    </main>
  );
}
