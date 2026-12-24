import type { Metadata } from "next";
import { WingCadWorkspace } from "@/components/workspace/cad-wing";
import "../../../studio/studio.css";
import "../../workspace.css";
import "../../canvas.css";
import "../../answer-card.css";
import "../../frame.css";

export const metadata: Metadata = {
  title: "Wing in CAD",
  description: "Change a wing's shape by hand or by asking: its span, chord, airfoil, spars and ribs, each change shown over the wing before it is kept. Then analyse it in FEA.",
};

/** The wing on the CAD page (ADR-0156) in layout D (ADR-0134): the same wing project the wing's FEA page opens, its shape read and changed
 * through the API's shape map and typed shape changes (ADR-0150). */
export default function WingCadPage() {
  return (
    <main id="main" className="studio-page ws-app cv-app">
      <WingCadWorkspace apiBaseUrl={process.env.NEXT_PUBLIC_ANISOTROPY_API_URL?.trim() || ""} />
    </main>
  );
}
