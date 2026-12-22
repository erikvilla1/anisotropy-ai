import type { Metadata } from "next";
import { SiteHome } from "@/components/site/home";
import { PassToHome } from "@/components/site/pass-to-home";

export const metadata: Metadata = {
  alternates: { canonical: "/" },
  robots: { index: false },
};

/** The address the hosted site sent every visitor to while it was closed (ADR-0145). The email list is gone and the site is
 * open (ADR-0228), so this address shows the home page itself: a visitor whom the old redirect rule still brings here sees
 * the site, not a page that is gone. Once the home page's own address is open to them, the page passes them on to it
 * (components/site/pass-to-home.tsx), so the rule can be turned off in Cloudflare at any time after the deploy
 * (docs/walkthroughs/public-site.md) and nothing has to be done in step with it. */
export default function EarlyAccess() {
  return (
    <>
      <SiteHome />
      <PassToHome />
    </>
  );
}
