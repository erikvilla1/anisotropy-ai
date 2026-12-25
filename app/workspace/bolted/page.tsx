import type { Metadata } from "next";
import { BoltedWorkspace } from "@/components/workspace/bolted-workspace";
import "../../studio/studio.css";
import "../workspace.css";
import "../canvas.css";
import "../answer-card.css";
import "../frame.css";
import "../bolted.css";

export const metadata: Metadata = {
  title: "Bolted joint",
  description: "Plates or a patch held by rows of bolts: the load it fails at, what fails first and how the bolts share the load, worked by hand in a conversation.",
};

/** The bolted joint's page (ADR-0236): a conversation in which a joint or a patch is stated, worked and asked about. */
export default function BoltedWorkspacePage() {
  return (
    <main id="main" className="studio-page ws-app cv-app">
      <BoltedWorkspace apiBaseUrl={process.env.NEXT_PUBLIC_ANISOTROPY_API_URL?.trim() || ""} />
    </main>
  );
}
