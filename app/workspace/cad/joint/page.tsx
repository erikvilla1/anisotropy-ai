import type { Metadata } from "next";
import { JointCadWorkspace } from "@/components/workspace/cad-joint";
import "../../../studio/studio.css";
import "../../workspace.css";
import "../../canvas.css";
import "../../repair.css";
import "../../joint.css";
import "../../answer-card.css";
import "../../frame.css";

export const metadata: Metadata = {
  title: "Bonded joint in CAD",
  description: "A bonded joint in 3D with its sizes written on it: change the overlap, a part's thickness or the bondline and see the bond's stress before you keep it.",
};

/** The bonded joint on the CAD page (ADR-0184 amendment 35): the same joint its FEA page holds, its sizes changed on its drawing. */
export default function JointCadPage() {
  return (
    <main id="main" className="studio-page ws-app cv-app">
      <JointCadWorkspace apiBaseUrl={process.env.NEXT_PUBLIC_ANISOTROPY_API_URL?.trim() || ""} />
    </main>
  );
}
