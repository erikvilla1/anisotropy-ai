import { SiteHome } from "@/components/site/home";

/** The home page, which is the public site (ADR-0228): one page, drawn by components/site/home.tsx from the words in
 * lib/site-content.ts. Its title and description are the site's own (app/layout.tsx). */
export default function Home() {
  return <SiteHome />;
}
