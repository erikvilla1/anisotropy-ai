import type { Metadata } from "next";
import { JointWorkspace } from "@/components/workspace/joint-workspace";
import "../../studio/studio.css";
import "../workspace.css";
import "../canvas.css";
import "../repair.css";
import "../joint.css";
import "../answer-card.css";
import "../frame.css";

export const metadata: Metadata = {
  title: "Bonded joint",
  description: "Two parts bonded along a stepped lap: each adhesive's shear stress and the adherends' forces by hand as you change it, and what the answer leaves out.",
};

/** The bonded joint's page (ADR-0184): one joint's table, worked by the engine's hand calculation on every change, in layout D
 * (ADR-0134). */
export default function JointWorkspacePage() {
  return (
    <main id="main" className="studio-page ws-app cv-app">
      <JointWorkspace apiBaseUrl={process.env.NEXT_PUBLIC_ANISOTROPY_API_URL?.trim() || ""} />
    </main>
  );
}
