import type { Metadata } from "next";
import { WorkspaceOpening } from "@/components/workspace/opening";
import "../studio/studio.css";
import "./workspace.css";
import "./canvas.css";
import "./repair.css";
import "./answer-card.css";
import "./frame.css";
import "./bolted.css";
import "./scarf.css";

export const metadata: Metadata = {
  title: "Workspace",
  description: "Ask a question, state a problem or attach a part, and go on with it in CAD and FEA; your earlier conversations, projects and analyses.",
};

/** The workspace's front door (ADR-0062, ADR-0124 and its amendment 4): a conversation, with the earlier ones, the projects and the
 * finished analyses on its left. */
export default function WorkspacePage() {
  return (
    <main id="main" className="studio-page ws-app cv-app">
      <WorkspaceOpening apiBaseUrl={process.env.NEXT_PUBLIC_ANISOTROPY_API_URL?.trim() || ""} />
    </main>
  );
}
