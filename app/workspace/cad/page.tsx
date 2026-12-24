import type { Metadata } from "next";
import { CadWorkspace } from "@/components/workspace/cad-workspace";
import "../../studio/studio.css";
import "../workspace.css";
import "../canvas.css";
import "../answer-card.css";
import "../frame.css";

export const metadata: Metadata = {
  title: "CAD",
  description: "Make a part from a template, a coupon or a flat plate, and change its sizes by hand or by asking. Then analyse it in FEA.",
};

/** The CAD section (ADR-0124, ADR-0149) in layout D (ADR-0134): the part from a template, its sizes and features, a change shown over it
 * and applied as a version, and the CAD assistant; the same project FEA opens. */
export default function CadWorkspacePage() {
  return (
    <main id="main" className="studio-page ws-app cv-app">
      <CadWorkspace apiBaseUrl={process.env.NEXT_PUBLIC_ANISOTROPY_API_URL?.trim() || ""} />
    </main>
  );
}
