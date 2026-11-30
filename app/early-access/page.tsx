import type { Metadata } from "next";
import { ArrowRight } from "lucide-react";
import { EarlyAccessForm } from "@/components/early-access-form";
import "./early-access.css";

export const metadata: Metadata = {
  title: "Early access",
  description: "Anisotropy is one engineering platform for composite theory and real test data. Leave your email to get early access when it opens.",
  alternates: { canonical: "/early-access" },
};

/** The public page of the hosted site (ADR-0145): all that a visitor who has not signed in sees of anisotropy.dev while the
 * product is built. The logo, what Anisotropy is in a sentence, one field for an email, and the team's way in. It stands
 * alone: no header, no footer and no link into the site, every other page being behind the sign-in. Cloudflare Access lets
 * this path through without a sign-in, and a redirect rule sends a visitor without a session here from every other page
 * (docs/walkthroughs/early-access.md). */
export default function EarlyAccess() {
  return (
    <main id="main" className="early-page">
      <header className="early-top">
        <span className="wordmark">
          <span className="brand-mark" aria-hidden="true" />
          <span className="brand-name">Anisotropy</span>
        </span>
        {/* The team's way in: an address behind the sign-in, which passes on to the workspace (app/login). A plain link, so
            the browser loads it and Cloudflare Access can ask for the sign-in. */}
        <a className="early-login" href="/login">
          Team log in <ArrowRight size={16} aria-hidden="true" />
        </a>
      </header>
      <section className="early-body" aria-labelledby="early-title">
        <p className="early-stage">Closed beta</p>
        <h1 id="early-title">
          One engineering platform
          <br />
          for composite theory
          <br />
          and real test data
        </h1>
        <p className="early-what">
          Composite structures are designed, analyzed, tested and built by different people with different tools. Anisotropy
          keeps those steps on one record, so every answer comes with its assumptions and references.
        </p>
        <EarlyAccessForm />
      </section>
      <footer className="early-foot">
        <span>The Basement, UC San Diego</span>
        <span>Fall 2026 Launchpad cohort</span>
      </footer>
    </main>
  );
}
