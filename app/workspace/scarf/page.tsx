import type { Metadata } from "next";
import { ScarfWorkspace } from "@/components/workspace/scarf-workspace";
import "../../studio/studio.css";
import "../workspace.css";
import "../canvas.css";
import "../answer-card.css";
import "../frame.css";
import "../bolted.css";
import "../scarf.css";

export const metadata: Metadata = {
  title: "Scarf repair",
  description: "A laminate cut on a shallow slope with a patch bonded along it: the load it carries, what gives out first and the scarf length a load needs, worked by hand in a conversation.",
};

/** The flush scarf's page (ADR-0243 amendment 3): a conversation in which a repair or a joint is stated, worked and asked about. */
export default function ScarfWorkspacePage() {
  return (
    <main id="main" className="studio-page ws-app cv-app">
      <ScarfWorkspace apiBaseUrl={process.env.NEXT_PUBLIC_ANISOTROPY_API_URL?.trim() || ""} />
    </main>
  );
}
