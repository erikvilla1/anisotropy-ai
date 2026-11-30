import type { Metadata } from "next";
import { ArrowRight } from "lucide-react";
import { EarlyAccessBackdrop } from "@/components/early-access-backdrop";
import { EarlyAccessForm } from "@/components/early-access-form";
import "./early-access.css";

export const metadata: Metadata = {
  title: "Early access",
  description: "Powering a new era of composite structures development: one engineering platform for composite theory and real test data. Leave your email to get early access when it opens.",
  alternates: { canonical: "/early-access" },
};

/** The public page of the hosted site (ADR-0145): all that a visitor who has not signed in sees of anisotropy.dev while the
 * product is built. The logo, the team's line, what Anisotropy is in a sentence, one field for an email, and the team's way
 * in, set in the middle of the window over a moving ground drawn after the team's banner (amendment 1). It stands
 * alone: no header, no footer and no link into the site, every other page being behind the sign-in. Cloudflare Access lets
 * this path through without a sign-in, and a redirect rule sends a visitor without a session here from every other page
 * (docs/walkthroughs/early-access.md). */
export default function EarlyAccess() {
  return (
    <main id="main" className="early-page">
      {/* The ground (amendment 1): the banner's streaks, drifting, under a shade so the words read. */}
      <EarlyAccessBackdrop />
      {/* The opening (amendment 1): the mark turns in and the name fades in, large and in the middle; both fade out, and the
          page's words fade in after them. A picture only: the name is said by the header's logo. */}
      <div className="early-opening" aria-hidden="true">
        <span className="early-opening-mark" />
        <span className="early-opening-name">Anisotropy</span>
      </div>
      {/* The switch-off (amendments 6 to 8): while the logo fades, two hairlines close from the window's top and bottom,
          meet in its middle just after the logo has gone, and the line they make draws in and goes out, before the
          page's words come in. A picture only. */}
      <div className="early-off" aria-hidden="true" />
      <header className="early-top">
        <span className="wordmark">
          <span className="brand-mark" aria-hidden="true" />
          <span className="brand-name">Anisotropy</span>
        </span>
        {/* The team's way in: an address behind the sign-in, which passes on to the workspace (app/login). A plain link, so
            the browser loads it and Cloudflare Access can ask for the sign-in. */}
        <a className="early-login" href="/login">
          Developer <ArrowRight size={16} aria-hidden="true" />
        </a>
      </header>
      <section className="early-body" aria-labelledby="early-title">
        <p className="early-stage">Closed beta</p>
        <h1 id="early-title">Powering a new era of composite structures development.</h1>
        <p className="early-what">One engineering platform for composite theory and real test data.</p>
        <EarlyAccessForm />
      </section>
    </main>
  );
}
