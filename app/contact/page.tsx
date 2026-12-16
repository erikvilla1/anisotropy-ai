import type { Metadata } from "next";
import { PassToSection } from "@/components/site/pass-to-section";

export const metadata: Metadata = {
  title: "Contact",
  description: "Write to Anisotropy about a composite part, its damage or a question.",
  alternates: { canonical: "/" },
};

/** The contact page is the home page's last section now (ADR-0228). This address is kept for anyone who types it or kept
 * a link to it: it passes on to that section. */
export default function Contact() {
  return (
    <main id="main" style={{ minHeight: "100svh", display: "grid", placeItems: "center", background: "#000000", color: "#ffffff" }}>
      <p>
        Opening <a href="/#contact" style={{ color: "#ffffff", textDecoration: "underline" }}>the contact form</a>…
      </p>
      <PassToSection href="/#contact" />
    </main>
  );
}
