import type { Metadata } from "next";
import { PartWorkspace } from "@/components/workspace/part-workspace";
import "../../studio/studio.css";
import "../workspace.css";
import "../canvas.css";
import "../answer-card.css";
import "../frame.css";

export const metadata: Metadata = {
  title: "Part analysis",
  description: "Any composite part brought in as a STEP file: each wall drawn with what it is, set up and solved from one message.",
};

/** The part's page (ADR-0172): a STEP file read into its walls and drawn, planned from the engineer's sentence, solved, in layout D
 * (ADR-0134). */
export default function PartWorkspacePage() {
  return (
    <main id="main" className="studio-page ws-app cv-app">
      <PartWorkspace apiBaseUrl={process.env.NEXT_PUBLIC_ANISOTROPY_API_URL?.trim() || ""} />
    </main>
  );
}
