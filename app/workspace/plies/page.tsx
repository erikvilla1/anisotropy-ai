import type { Metadata } from "next";
import { PliesWorkspace } from "@/components/workspace/plies-workspace";
import "../../studio/studio.css";
import "../workspace.css";
import "../canvas.css";
import "../answer-card.css";
import "../frame.css";
import "../bolted.css";
import "../plies.css";

export const metadata: Metadata = {
  title: "Laminate by hand",
  description: "A laminate stated in values: its stiffness, its strain, the stress in each ply and the load its first ply fails at, worked by hand in a conversation.",
};

/** The page of a laminate worked by hand (ADR-0247): a conversation in which a laminate is stated, worked and asked about. */
export default function PliesWorkspacePage() {
  return (
    <main id="main" className="studio-page ws-app cv-app">
      <PliesWorkspace apiBaseUrl={process.env.NEXT_PUBLIC_ANISOTROPY_API_URL?.trim() || ""} />
    </main>
  );
}
