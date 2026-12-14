import type { Metadata, Viewport } from "next";
import "@fontsource-variable/inter/opsz.css";
import "@fontsource-variable/geist-mono/wght.css";
import "./globals.css";
import "./expansion.css";
import "./research.css";
import "./provenance.css";
import "./sections.css";
import "./brand.css";
import { SiteHeader, SiteFooter } from "@/components/site-shell";
import { PageTransition } from "@/components/page-transition";
import { SiteNote } from "@/components/site-note";
import { SEEN_KEY } from "@/lib/site-opening";

/* Every page's title is its bare name, which the template follows with the site's (ADR-0058 amendment 2); a page without one
 * takes the default, which says what the company is (ADR-0228). The shared image is app/opengraph-image.jpg, the approved
 * logo on black cut to 1200 x 630, and app/favicon.ico is the tab icon below at 16, 32 and 48 px, for the clients that ask
 * for /favicon.ico. */
export const metadata: Metadata = {
  metadataBase: new URL("https://anisotropy.dev"),
  title: { default: "Anisotropy | Composites engineering", template: "%s | Anisotropy" },
  description:
    "Anisotropy is a composites engineering team in San Diego. Step-patch repair design, wing and structural repair, and nondestructive evaluation for aerospace and defense structures, with the analysis shown.",
  openGraph: { type: "website", siteName: "Anisotropy" },
  twitter: { card: "summary_large_image" },
  icons: {
    icon: { url: "/assets/brand/anisotropy-icon.svg", type: "image/svg+xml" },
    apple: "/assets/brand/anisotropy-touch-icon.png",
  },
};
/* Run before the page is drawn: a tab that has played the home page's opening once (components/site/opening.tsx) is marked,
 * and app/site.css then shows the page at once. The attribute is the script's, so React is told not to mind it. */
const seenScript = `try{if(sessionStorage.getItem(${JSON.stringify(SEEN_KEY)}))document.documentElement.setAttribute("data-an-seen","")}catch(e){}`;
/* Also run before the page is drawn: the public page's entrances are armed (`an-js`, components/site/motion.tsx; app/site.css
 * hides what waits to come in only under that mark). Armed after the first paint, as it was, the page drew every word,
 * took the waiting ones away again and brought them back, and on a wide window drew the problem's words over the hero's
 * for a moment (the lead's recording of 2026-12-14). If the page's own script has not taken the mark over in ARM_WAIT ms,
 * because it failed or never came, the mark is taken off and every word stands. Without scripting this never runs. */
const ARM_WAIT = 8000;
const armScript = `(function(){var d=document.documentElement;d.classList.add("an-js");setTimeout(function(){if(!d.hasAttribute("data-an-live"))d.classList.remove("an-js")},${ARM_WAIT})})()`;
/** The browser's own bar on a phone takes the header's colour. */
export const viewport: Viewport = { themeColor: "#0d0d0d" };
export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" data-scroll-behavior="smooth" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: seenScript }} />
        <script dangerouslySetInnerHTML={{ __html: armScript }} />
      </head>
      <body>
        <a className="skip-link" href="#main">
          Skip to content
        </a>
        <SiteHeader />
        {children}
        <SiteFooter />
        <SiteNote />
        <PageTransition />
      </body>
    </html>
  );
}
